"""Revisión completa de un archivo de KiCad: lo que usan la línea de comandos, el plugin de KiCad y el bot.

revisar_archivo(.kicad_sch | .kicad_pcb | .kicad_pro | netlist .xml) → Resultado con hallazgos y reportes.
"""
import html
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from core.card_index import buscar, sincronizar
from core.kicad import (NIVELES, Hallazgo, _es_chip, buscar_kicad_cli, exportar_netlist, leer_netlist, numero_de_parte,
                        reporte_md, revisar)
from core.sugerencias import sugerencia
from core.kicad_pcb import leer_pcb
from core.simbolos import Indice

TIPOS = (".kicad_sch", ".kicad_pcb", ".kicad_pro", ".xml", ".net")


@dataclass
class Resultado:
    entrada: Path
    origen: str
    hallazgos: list[Hallazgo]
    usadas: dict
    simbolos_oficiales: int
    markdown: str
    reporte: Path | None = None
    evidencias: dict | None = None  # id(hallazgo) → core.evidencia.Evidencia
    intencion: object = None         # core.intencion.Intencion si el proyecto tiene chip555.toml
    kicad_chequeos: list | None = None  # ERC/DRC de KiCad (None = no se corrió: sin kicad-cli 8+)
    kicad5: tuple = ()               # (chips con nombres de pin completados, chips en total) si es un PCB de KiCad 5
    explicacion: str = ""            # opcional (--explicar): texto de IA a partir de los hallazgos
    modelo_explicacion: str = ""

    @property
    def alertas(self) -> int:
        return sum(h.nivel == "CONFIRMADO" for h in self.hallazgos)


def netlist_de(entrada: Path, avisar=print):
    """Devuelve (netlist, de_dónde_salió). Sin kicad-cli usa el PCB del mismo proyecto."""
    if entrada.suffix == ".kicad_pro":
        sch, pcb = entrada.with_suffix(".kicad_sch"), entrada.with_suffix(".kicad_pcb")
        entrada = sch if sch.exists() or not pcb.exists() else pcb
    if entrada.suffix == ".kicad_sch":
        try:  # lector propio: KiCad 6 a 10, con hojas y buses, sin kicad-cli
            from core.kicad_sch import leer_esquematico
            net = leer_esquematico(entrada)
            if net.componentes:
                return net, "esquemático"
        except Exception as e:
            avisar(f"No pude leer el esquemático por mi cuenta ({type(e).__name__}: {e}); pruebo con kicad-cli.")
        if buscar_kicad_cli():
            import subprocess
            try:
                xml = exportar_netlist(entrada, Path(tempfile.gettempdir()) / f"{entrada.stem}_netlist.xml")
            except subprocess.CalledProcessError:
                raise ValueError(f"Ni Chip555 ni kicad-cli pudieron leer {entrada.name}: ¿está vacío, dañado o es de "
                                 "una versión de KiCad más nueva que la instalada?") from None
            return leer_netlist(xml), "esquemático"
        pcb = entrada.with_suffix(".kicad_pcb")
        if pcb.exists():
            avisar("No encontré kicad-cli: reviso el PCB (tiene las mismas conexiones si lo actualizaste con F8).")
            return leer_pcb(pcb), "PCB, sin kicad-cli"
        exportar_netlist(entrada, Path("x"))  # lanza el error con las instrucciones
    if entrada.suffix == ".kicad_pcb":
        return leer_pcb(entrada), "PCB"
    return leer_netlist(entrada), "netlist exportada"


def partes_y_datasheets(net, oficial) -> dict:
    """ref → (número de parte, [links de datasheet]): de la Chip Card y del símbolo oficial de KiCad."""
    out = {}
    for ref, c in net.componentes.items():
        if not _es_chip(ref, c):
            continue
        parte = c["mpn"] or numero_de_parte(c["value"])
        urls = []
        res = buscar(parte, k=1) if parte else []
        if res:
            urls.append(((res[0]["data"].get("source") or {}).get("url") or "").split("?")[0])
        o = oficial.buscar(parte) if oficial is not None else None
        if o and o.props.get("Datasheet", "~") not in ("", "~"):
            urls.append(o.props["Datasheet"])
        out[ref] = (parte, [u for u in urls if u])
    return out


def revisar_archivo(entrada: Path, avisar=print, guardar: bool = True, datasheets: bool = True,
                    carpeta_informe: Path | None = None, kicad_erc: bool | None = None) -> Resultado:
    """kicad_erc: sumar el ERC/DRC de KiCad (con kicad-cli 8+). Por defecto, cuando se guarda el informe."""
    """carpeta_informe: dónde dejar el .md/.html (por defecto, junto al proyecto). El modo pendrive los deja en el
    pendrive, sin escribir nada en las carpetas de la otra PC."""
    entrada = Path(entrada)
    if entrada.is_dir():
        raise ValueError(f"{entrada} es una carpeta: para revisar todos sus proyectos usa  chip555 revisar-todo \"{entrada}\"")
    if entrada.suffix not in TIPOS:
        raise ValueError(f"No sé leer {entrada.suffix}. Usa uno de: {', '.join(TIPOS)}")
    if not entrada.exists():
        raise FileNotFoundError(f"No existe: {entrada}")
    sincronizar()
    net, origen = netlist_de(entrada, avisar)
    if not net.componentes:  # un archivo vacío o dañado no puede salir como "sin errores"
        raise ValueError(f"No encontré componentes en {entrada.name}: ¿está vacío, dañado o es de otra versión?")
    oficial = Indice.oficial()
    n = len(oficial)
    if not n:
        avisar("No encontré las librerías de símbolos de KiCad (KICAD8_SYMBOL_DIR en el .env): no se comparan tus "
               "símbolos contra los oficiales.")
    kicad5 = ()
    if origen.startswith("PCB") and not any(f for nodos in net.redes.values() for _, _, f in nodos):
        from core.kicad_pcb import completar_pines
        chips = sum(_es_chip(ref, c) for ref, c in net.componentes.items())
        kicad5 = (completar_pines(net, oficial if n else None), chips)
    from core import intencion as intencion_mod
    intencion = intencion_mod.leer(entrada)  # chip555.toml junto al proyecto (opcional)
    token = intencion_mod.usar(intencion)
    try:
        hallazgos, usadas = revisar(net, oficial if n else None)
    finally:
        intencion_mod.soltar(token)
    pcb = entrada.with_suffix(".kicad_pcb")
    if pcb.exists():  # ruteo: ancho contra la corriente declarada, pares USB
        from core.pistas import revisar_pistas
        orden = {nv: i for i, nv in enumerate(NIVELES)}
        hallazgos = sorted(intencion_mod.aplicar(revisar_pistas(pcb, intencion, net), intencion) + hallazgos,
                           key=lambda h: (orden[h.nivel], h.ref, h.pin))
    if intencion:
        avisar(f"Usando {intencion.archivo}")
    from core.traduccion import T
    chequeos = None
    if (guardar if kicad_erc is None else kicad_erc) and entrada.suffix in (".kicad_pro", ".kicad_sch", ".kicad_pcb"):
        from core import kicad_erc as erc
        chequeos = erc.correr(entrada)
        if chequeos is not None:
            chequeos = erc.sin_repetir(chequeos, hallazgos)
    texto = reporte_md(hallazgos, usadas, f"{entrada.name} ({T(origen) if origen in _ORIGENES else origen})",
                       aviso=T("kicad5", c=kicad5[0], t=kicad5[1]) if kicad5 else "")
    texto += _md_kicad(chequeos)
    r = Resultado(entrada, origen, hallazgos, usadas, n, texto, kicad5=kicad5, kicad_chequeos=chequeos,
                  intencion=intencion)
    base = Path(carpeta_informe) / entrada.name if carpeta_informe else entrada
    if guardar and not _se_puede_escribir(base.parent):
        # los demos de KiCad en Archivos de programa, un pendrive bloqueado, una carpeta compartida de solo lectura
        alternativa = Path.home() / "Chip555 informes"
        avisar(f"No puedo escribir en {base.parent}: dejo el informe en {alternativa}")
        base = alternativa / entrada.name
    if guardar and datasheets:
        from core.evidencia import evidencias
        carpeta = base.with_name(f"{entrada.stem}_revision_archivos")
        r.evidencias = evidencias(hallazgos, partes_y_datasheets(net, oficial if n else None), carpeta, avisar=avisar)
        r.markdown = texto = _md_con_evidencias(texto, r)
    if guardar:
        base.parent.mkdir(parents=True, exist_ok=True)
        r.reporte = base.with_name(f"{entrada.stem}_revision.md")
        r.reporte.write_text(texto, encoding="utf-8")
        base.with_name(f"{entrada.stem}_revision.html").write_text(reporte_html(r), encoding="utf-8")
    return r


def _md_kicad(chequeos) -> str:
    if not chequeos:
        return ""
    from core.kicad_erc import resumen
    from core.traduccion import T
    c = resumen(chequeos)
    lineas = [f"\n## {T('kicad_chequeos', e=c['errores'], a=c['advertencias'])}", "", T("kicad_chequeos_texto"), ""]
    lineas += [f"- **{x.origen}** {x.severidad} · `{x.tipo}`: {x.texto}" + (f" — {'; '.join(x.items[:3])}" if x.items else "")
               for x in sorted(chequeos, key=lambda x: (x.severidad != "error", x.origen, x.tipo))]
    return "\n".join(lineas) + "\n"


def _se_puede_escribir(carpeta: Path) -> bool:
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        prueba = carpeta / ".chip555_prueba"
        prueba.write_text("", encoding="utf-8")
        prueba.unlink()
        return True
    except OSError:
        return False


_ORIGENES = ("esquemático", "PCB", "PCB, sin kicad-cli", "netlist exportada")


def _md_con_evidencias(texto: str, r: Resultado) -> str:
    from core.traduccion import T, traducir
    extra, pin = [], T("pin")
    for h in r.hallazgos:
        ev = (r.evidencias or {}).get(id(h))
        su = sugerencia(h)
        if h.nivel != "INFO" and (ev or su):
            extra.append(f"- **{h.ref}**{f' {pin} {h.pin}' if h.pin else ''}: {traducir(su)}"
                         + (f"  \n  _{T('datasheet_pag', p=ev.parte, n=ev.pagina)}:_ «{ev.frase}»" if ev else ""))
    return texto + (f"\n## {T('sugerencias_evidencia')}\n\n" + "\n".join(extra) + "\n" if extra else "")


_COLOR = {"CONFIRMADO": "#c62828", "PROBABLE": "#ef6c00", "INFO": "#546e7a"}


def reporte_html(r: Resultado) -> str:
    """El informe para abrir con doble clic, en un solo archivo y sin internet: filtros por nivel, búsqueda, "ya lo
    miré" por hallazgo (queda guardado en ese navegador), la página del datasheet que lo justifica con el texto
    resaltado (clic para agrandar) y por qué algunos chips no tienen datasheet."""
    import hashlib
    from core.traduccion import T, idioma, traducir
    lang = idioma()
    tr = lambda x: traducir(x, lang)  # noqa: E731
    e = html.escape
    pin, alt_pagina = T("pin", lang), T("pagina_datasheet", lang)
    tarjetas, sin_card, verificados = [], {}, []
    for h in r.hallazgos:
        if h.nivel == "INFO" and "sin Chip Card" in h.mensaje:
            sin_card.setdefault(h.mensaje.split(":")[0], []).append(h.ref)
            continue
        if h.nivel == "INFO" and h.mensaje.startswith("símbolo verificado"):
            verificados.append(h)
            continue
        ev = (r.evidencias or {}).get(id(h))
        su = sugerencia(h)
        bloque = ""
        if h.evidencia:
            bloque += f"<div class=ev>{e('; '.join(tr(x) for x in h.evidencia))}</div>"
        if su:
            bloque += f"<div class=su><b>{T('que_hacer', lang)}</b> {e(tr(su))}</div>"
        if ev:
            img = (f"<img loading=lazy src='{e(ev.imagen.parent.name + '/' + ev.imagen.name)}' alt='{alt_pagina}'>"
                   if ev.imagen else "")
            fuente = f"<a href='{e(ev.url)}'>{e(ev.parte)}</a>" if ev.url else e(ev.parte)
            bloque += (f"<details class=ds{' open' if h.nivel == 'CONFIRMADO' else ''}><summary>"
                       f"{T('datasheet_pag', lang, p=fuente, n=ev.pagina)}: <span class=cita>«{e(ev.frase)}»</span>"
                       f"</summary>{img}</details>")
        clave = hashlib.sha1(f"{h.ref}|{h.pin}|{h.mensaje}".encode("utf-8")).hexdigest()[:10]
        busqueda = e(f"{h.ref} {h.pin} {tr(h.mensaje)} {h.mensaje}".lower())
        tarjetas.append(
            f"<article class='h {h.nivel}' data-nivel={h.nivel} data-id={clave} data-q=\"{busqueda}\">"
            f"<div class=cab><span class=n>{T(h.nivel, lang)}</span>"
            f"<button class=ref title='{e(T('ui_copiar', lang))}'>{e(h.ref)}</button>"
            f"{f'<span class=pin>{pin} {e(h.pin)}</span>' if h.pin else ''}"
            f"<label class=ok><input type=checkbox> {T('ui_revisado', lang)}</label></div>"
            f"<div class=msg>{e(tr(h.mensaje))}</div>{bloque}</article>")
    cuenta = {n: sum(1 for h in r.hallazgos if h.nivel == n and not (n == "INFO" and (
        "sin Chip Card" in h.mensaje or h.mensaje.startswith("símbolo verificado")))) for n in NIVELES}
    probables = cuenta["PROBABLE"]
    if r.alertas:
        veredicto = T("ver_errores", lang, n=r.alertas) + (T("ver_ademas", lang, n=probables) if probables else "")
        tono = "CONFIRMADO"
    elif probables:
        veredicto, tono = T("ver_probables", lang, n=probables), "PROBABLE"
    else:
        veredicto, tono = T("ver_ok", lang), "OK"
    origen = T(r.origen, lang) if r.origen in _ORIGENES else r.origen
    nota = f"<p class=sub><i>{T('nota_traduccion', lang)}</i></p>" if lang not in ("es", "en") else ""
    if r.kicad5:
        aviso = e(T("kicad5", lang, c=r.kicad5[0], t=r.kicad5[1]))
        nota += "<div class=su>" + re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", aviso) + "</div>"
    explicacion = ""
    if r.explicacion:
        parrafos = "".join(f"<p>{e(x)}</p>" for x in r.explicacion.split("\n") if x.strip())
        explicacion = (f"<div class=su><b>{T('explicacion', lang)}</b>{parrafos}"
                       f"<p class=sub>{e(T('explicacion_aviso', lang, m=r.modelo_explicacion))}</p></div>")
    con_ev = sum(1 for h in r.hallazgos if (r.evidencias or {}).get(id(h)))
    # la leyenda sin la frase "no reemplaza el ERC", que ya está en el pie
    leyenda = " ".join(x for x in re.split(r"(?<=[.。])\s*", T("leyenda", lang)) if x and "ERC" not in x)
    filtros = "".join(f"<button data-f={n} class='f {n}'>{T(k, lang)} <b>{cuenta[n]}</b></button>"
                      for n, k in (("CONFIRMADO", "confirmadas"), ("PROBABLE", "para_revisar"), ("INFO", "INFO"))
                      if cuenta[n])
    extra = ""
    if sin_card:
        extra += (f"<details class=sec><summary>{T('ui_sin_datos', lang)} ({len(sin_card)})</summary>"
                  f"<p>{T('ui_sin_datos_texto', lang)}</p><ul>"
                  + "".join(f"<li><code>{e(p)}</code> ({e(', '.join(refs))})</li>" for p, refs in sorted(sin_card.items()))
                  + f"</ul><p class=sub>{e(T('generar_cards', lang))}</p></details>")
    if r.kicad_chequeos:
        from core.kicad_erc import resumen
        c = resumen(r.kicad_chequeos)
        filas_k = "".join(
            f"<li><span class='kk {x.severidad}'>{x.origen} · {e(x.severidad)}</span> <code>{e(x.tipo)}</code> "
            f"{e(x.texto)}{('<div class=ev>' + e('; '.join(x.items[:4])) + '</div>') if x.items else ''}</li>"
            for x in sorted(r.kicad_chequeos, key=lambda x: (x.severidad != "error", x.origen, x.tipo)))
        extra += (f"<details class=sec{' open' if c['errores'] else ''}><summary>"
                  f"{e(T('kicad_chequeos', lang, e=c['errores'], a=c['advertencias']))}</summary>"
                  f"<p class=sub>{e(T('kicad_chequeos_texto', lang))}</p><ul class=kicad>{filas_k}</ul></details>")
    if verificados:
        extra += (f"<details class=sec><summary>{T('verificados', lang)} ({len(verificados)})</summary><ul>"
                  + "".join(f"<li><b>{e(h.ref)}</b>: {e(tr(h.mensaje).split(': ', 1)[-1])}</li>" for h in verificados)
                  + "</ul></details>")
    return f"""<!DOCTYPE html><html lang={lang}><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Chip555 · {e(r.entrada.name)}</title>
<style>
:root{{--fondo:#fff;--texto:#1b1b1b;--suave:#666;--linea:#e6e6e6;--tarjeta:#fafafa;--su:#f1f8e9;--cita:#fff3b0}}
@media(prefers-color-scheme:dark){{:root{{--fondo:#16181b;--texto:#e8e8e8;--suave:#9aa0a6;--linea:#2c3035;
--tarjeta:#1e2125;--su:#1f2a1c;--cita:#5c4f00}}}}
body{{font:15px/1.5 system-ui,sans-serif;max-width:1100px;margin:28px auto;padding:0 16px;background:var(--fondo);
color:var(--texto)}}a{{color:inherit}}h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:17px;margin:28px 0 8px}}
.sub{{color:var(--suave)}}.ver{{font-size:18px;font-weight:600;padding:12px 14px;border-radius:8px;margin:16px 0}}
.ver.CONFIRMADO{{background:#c6282818;color:#c62828}}.ver.PROBABLE{{background:#ef6c0018;color:#ef6c00}}
.ver.OK{{background:#2e7d3218;color:#2e7d32}}
.barra{{position:sticky;top:0;background:var(--fondo);padding:10px 0;display:flex;flex-wrap:wrap;gap:8px;
align-items:center;border-bottom:1px solid var(--linea);z-index:2}}
.barra input{{flex:1;min-width:220px;padding:7px 10px;border:1px solid var(--linea);border-radius:6px;
background:var(--tarjeta);color:var(--texto)}}
button{{font:inherit;cursor:pointer;border:1px solid var(--linea);background:var(--tarjeta);color:var(--texto);
border-radius:6px;padding:5px 10px}}button.activo{{outline:2px solid currentColor}}
.f.CONFIRMADO{{color:#c62828}}.f.PROBABLE{{color:#ef6c00}}.f.INFO{{color:#546e7a}}
.prog{{flex-basis:100%;height:5px;background:var(--linea);border-radius:3px;overflow:hidden}}
.prog i{{display:block;height:100%;width:0;background:#2e7d32;transition:width .2s}}
.h{{border:1px solid var(--linea);border-left:4px solid;border-radius:8px;padding:10px 12px;margin:10px 0;
background:var(--tarjeta)}}.h.CONFIRMADO{{border-left-color:#c62828}}.h.PROBABLE{{border-left-color:#ef6c00}}
.h.INFO{{border-left-color:#546e7a}}.h.hecho{{opacity:.45}}.h.hecho .msg{{text-decoration:line-through}}
.cab{{display:flex;gap:10px;align-items:center;flex-wrap:wrap}}
.n{{color:#fff;border-radius:4px;padding:1px 7px;font-size:12px;font-weight:600}}
.CONFIRMADO .n{{background:#c62828}}.PROBABLE .n{{background:#ef6c00}}.INFO .n{{background:#546e7a}}
.ref{{font-weight:700;padding:1px 8px}}.pin{{color:var(--suave)}}.ok{{margin-left:auto;font-size:13px;color:var(--suave)}}
.msg{{margin-top:6px}}.ev{{color:var(--suave);font-size:13px;margin-top:4px}}
.su{{margin-top:8px;padding:6px 9px;background:var(--su);border-left:3px solid #7cb342;font-size:14px}}
.ds{{margin-top:8px;font-size:13px}}.ds img{{display:block;max-width:100%;margin-top:6px;border:1px solid var(--linea);
cursor:zoom-in}}.cita{{background:var(--cita);text-decoration:underline;text-decoration-color:#d32f2f;
text-underline-offset:3px}}.sec{{margin:14px 0}}.sec summary{{cursor:pointer;font-weight:600}}
#zoom{{position:fixed;inset:0;background:#000c;display:none;align-items:center;justify-content:center;z-index:9;
cursor:zoom-out}}#zoom img{{max-width:96vw;max-height:94vh;background:#fff}}
.oculto{{display:none}}ol li{{margin:4px 0}}.kicad li{{margin:6px 0}}
.kk{{font-size:12px;font-weight:600;border-radius:4px;padding:1px 6px;color:#fff;background:#546e7a}}
.kk.error{{background:#c62828}}
@media print{{.barra,.ok,#zoom{{display:none!important}}.h{{break-inside:avoid}}details{{display:block}}}}
</style>
<h1>{e(T("titulo", lang, n=r.entrada.name))}</h1>
<div class=sub>{T("fuente", lang)}: {e(origen)} · {T("simbolos_oficiales", lang)}: {r.simbolos_oficiales} ·
{T("con_evidencia", lang)}: {con_ev}{" · chip555.toml ✓" if r.intencion else ""}</div>{nota}
<div class='ver {tono}'>{e(veredicto)}</div>{explicacion}
<div class=barra data-progreso="{e(T('ui_progreso', lang, a='{a}', b='{b}'))}">
<button data-f=todos class='f activo'>{T("ui_todos", lang)}</button>{filtros}
<input type=search placeholder="{e(T('ui_buscar', lang))}"><span class=sub id=cuantos></span>
<div class=prog><i></i></div></div>
<main>{"".join(tarjetas) or f"<p>{T('sin_hallazgos', lang)}</p>"}</main>
{extra}
<p class=sub>{e(leyenda)}
{T("pie", lang)}</p>
<div id=zoom><img alt=""></div>
<script>
(function(){{
var tarjetas=[].slice.call(document.querySelectorAll('.h')),barra=document.querySelector('.barra'),
    busca=barra.querySelector('input'),filtro='todos',clave='chip555:'+{json.dumps(r.entrada.name)}+':';
function leer(k){{try{{return localStorage.getItem(clave+k)}}catch(e){{return null}}}}
function guardar(k,v){{try{{v?localStorage.setItem(clave+k,'1'):localStorage.removeItem(clave+k)}}catch(e){{}}}}
function progreso(){{
  var importantes=tarjetas.filter(function(t){{return t.dataset.nivel!=='INFO'}}),
      hechos=importantes.filter(function(t){{return t.classList.contains('hecho')}}).length;
  document.getElementById('cuantos').textContent=importantes.length?
    barra.dataset.progreso.replace('{{a}}',hechos).replace('{{b}}',importantes.length):'';
  barra.querySelector('.prog i').style.width=importantes.length?(100*hechos/importantes.length)+'%':'0';
}}
function aplicar(){{
  var q=busca.value.trim().toLowerCase();
  tarjetas.forEach(function(t){{
    var ok=(filtro==='todos'||t.dataset.nivel===filtro)&&(!q||t.dataset.q.indexOf(q)>=0);
    t.classList.toggle('oculto',!ok);
  }});
}}
tarjetas.forEach(function(t){{
  var c=t.querySelector('input');
  if(leer(t.dataset.id)){{c.checked=true;t.classList.add('hecho')}}
  c.addEventListener('change',function(){{t.classList.toggle('hecho',c.checked);guardar(t.dataset.id,c.checked);progreso()}});
  t.querySelector('.ref').addEventListener('click',function(){{
    var b=this,texto=b.textContent;
    try{{navigator.clipboard.writeText(texto).then(function(){{b.textContent='✓ '+texto;
      setTimeout(function(){{b.textContent=texto}},1200)}})}}catch(e){{}}
  }});
}});
[].forEach.call(barra.querySelectorAll('button'),function(b){{
  b.addEventListener('click',function(){{
    [].forEach.call(barra.querySelectorAll('button'),function(x){{x.classList.remove('activo')}});
    b.classList.add('activo');filtro=b.dataset.f;aplicar();
  }});
}});
busca.addEventListener('input',aplicar);
var zoom=document.getElementById('zoom');
[].forEach.call(document.querySelectorAll('.ds img'),function(i){{
  i.addEventListener('click',function(){{zoom.querySelector('img').src=i.src;zoom.style.display='flex'}});
}});
zoom.addEventListener('click',function(){{zoom.style.display='none'}});
document.addEventListener('keydown',function(ev){{if(ev.key==='Escape')zoom.style.display='none'}});
progreso();
}})();
</script></html>"""


EXT_KICAD = (".kicad_pcb", ".kicad_sch", ".kicad_pro", ".zip", ".xml", ".net")


def agregar_explicacion(r: Resultado, avisar=print) -> bool:
    """--explicar: pide la explicación y la suma al .md y al .html ya escritos. False si no hubo modelo."""
    from core.explicacion import ExplicacionError, explicar
    from core.traduccion import T
    try:
        r.explicacion, r.modelo_explicacion = explicar(r.hallazgos, r.entrada.name)
    except ExplicacionError as e:
        avisar(T("explicacion_error", e=str(e)[:160]))
        return False
    if r.explicacion and r.reporte:
        r.markdown += (f"\n## {T('explicacion')}\n\n{r.explicacion}\n\n"
                       f"_{T('explicacion_aviso', m=r.modelo_explicacion)}_\n")
        r.reporte.write_text(r.markdown, encoding="utf-8")
        r.reporte.with_suffix(".html").write_text(reporte_html(r), encoding="utf-8")
    return bool(r.explicacion)


def entrada_de_archivos(archivos: list[Path], carpeta: Path) -> Path | None:
    """De lo que alguien subió (un .kicad_pcb, un .kicad_sch, o el proyecto en .zip) elige qué revisar.
    Prioridad: .kicad_pro (esquemático completo con sus hojas) > .kicad_pcb > .kicad_sch > netlist."""
    import zipfile
    candidatos = []
    for a in archivos:
        if a.suffix.lower() == ".zip":
            destino = carpeta / a.stem
            with zipfile.ZipFile(a) as z:
                for m in z.infolist():  # sin rutas raras (../) adentro del zip
                    dentro = (destino / m.filename).resolve()
                    if destino.resolve() in dentro.parents and not m.is_dir():
                        dentro.parent.mkdir(parents=True, exist_ok=True)
                        dentro.write_bytes(z.read(m))
            candidatos += [p for p in destino.rglob("*") if p.suffix in EXT_KICAD[:3] and "backup" not in str(p).lower()]
        else:
            candidatos.append(a)
    orden = {".kicad_pro": 0, ".kicad_pcb": 1, ".kicad_sch": 2, ".xml": 3, ".net": 4}
    candidatos = [c for c in candidatos if c.suffix in orden]
    return min(candidatos, key=lambda c: (orden[c.suffix], len(c.parts))) if candidatos else None


def resumen_chat(r: Resultado, maximo: int = 8) -> str:
    """Resumen corto para Slack o un chat: conteos, lo más grave con su sugerencia, y de dónde salió."""
    importantes = [h for h in r.hallazgos if h.nivel in ("CONFIRMADO", "PROBABLE")]
    lineas = [f"*Revisión de {r.entrada.name}* ({r.origen}): *confirmados: {r.alertas}* · "
              f"para revisar: {sum(h.nivel == 'PROBABLE' for h in r.hallazgos)}"]
    for h in importantes[:maximo]:
        icono = ":rotating_light:" if h.nivel == "CONFIRMADO" else ":warning:"
        lineas.append(f"{icono} *{h.ref}*{f' pin {h.pin}' if h.pin else ''}: {h.mensaje}")
        su = sugerencia(h)
        if su:
            lineas.append(f"      → {su}")
        ev = (r.evidencias or {}).get(id(h))
        if ev:
            lineas.append(f"      _Datasheet {ev.parte}, pág. {ev.pagina}: «{ev.frase}»_")
    if len(importantes) > maximo:
        lineas.append(f"… y {len(importantes) - maximo} más en el reporte.")
    if not importantes:
        lineas.append(":white_check_mark: Nada para marcar en lo que Chip555 revisa (conexiones, símbolos, datasheets).")
    return "\n".join(lineas)

