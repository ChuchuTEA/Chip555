"""Revisión completa de un archivo de KiCad: lo que usan la línea de comandos, el plugin de KiCad y el bot.

revisar_archivo(.kicad_sch | .kicad_pcb | .kicad_pro | netlist .xml) → Resultado con hallazgos y reportes.
"""
import html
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
                    carpeta_informe: Path | None = None) -> Resultado:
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
    hallazgos, usadas = revisar(net, oficial if n else None)
    from core.traduccion import T
    texto = reporte_md(hallazgos, usadas, f"{entrada.name} ({T(origen) if origen in _ORIGENES else origen})",
                       aviso=T("kicad5", c=kicad5[0], t=kicad5[1]) if kicad5 else "")
    r = Resultado(entrada, origen, hallazgos, usadas, n, texto, kicad5=kicad5)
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
    """El mismo reporte para leer con doble clic: cada hallazgo con su sugerencia y, si se encontró, la página del
    datasheet que lo justifica con el texto resaltado y subrayado."""
    from core.traduccion import T, idioma, traducir
    lang = idioma()
    tr = lambda x: traducir(x, lang)  # noqa: E731
    pin, alt_pagina = T("pin", lang), T("pagina_datasheet", lang)
    filas, sugerencias = [], []
    for h in r.hallazgos:
        if h.nivel == "INFO" and ("sin Chip Card" in h.mensaje or h.mensaje.startswith("símbolo verificado")):
            continue
        ev = (r.evidencias or {}).get(id(h))
        su = sugerencia(h)
        bloque = ""
        if h.evidencia:
            bloque += f"<div class=ev>{html.escape('; '.join(tr(e) for e in h.evidencia))}</div>"
        if su:
            bloque += f"<div class=su><b>{T('que_hacer', lang)}</b> {html.escape(tr(su))}</div>"
            if h.nivel != "INFO":
                sugerencias.append((h, su))
        if ev:
            img = (f"<img src='{html.escape(ev.imagen.parent.name + '/' + ev.imagen.name)}' alt='{alt_pagina}'>"
                   if ev.imagen else "")
            fuente = (f"<a href='{html.escape(ev.url)}'>{html.escape(ev.parte)}</a>" if ev.url else html.escape(ev.parte))
            bloque += (f"<details class=ds open><summary>{T('datasheet_pag', lang, p=fuente, n=ev.pagina)}: "
                       f"<span class=cita>«{html.escape(ev.frase)}»</span></summary>{img}</details>")
        filas.append(f"<tr><td><span class=n style='background:{_COLOR[h.nivel]}'>{T(h.nivel, lang)}</span></td>"
                     f"<td><b>{html.escape(h.ref)}</b></td><td>{html.escape(h.pin)}</td>"
                     f"<td>{html.escape(tr(h.mensaje))}{bloque}</td></tr>")
    cuenta = {n: sum(h.nivel == n for h in r.hallazgos) for n in NIVELES}
    lista_sug = "".join(f"<li><b>{html.escape(h.ref)}</b>{f' {pin} {html.escape(h.pin)}' if h.pin else ''}: "
                        f"{html.escape(tr(s))}</li>" for h, s in sugerencias)
    origen = T(r.origen, lang) if r.origen in _ORIGENES else r.origen
    nota = f"<p class=sub><i>{T('nota_traduccion', lang)}</i></p>" if lang not in ("es", "en") else ""
    if r.kicad5:
        aviso = html.escape(T("kicad5", lang, c=r.kicad5[0], t=r.kicad5[1]))
        nota += "<div class=su>" + re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", aviso) + "</div>"
    explicacion = ""
    if r.explicacion:
        parrafos = "".join(f"<p>{html.escape(p)}</p>" for p in r.explicacion.split("\n") if p.strip())
        explicacion = (f"<div class=su><b>{T('explicacion', lang)}</b>{parrafos}"
                       f"<p class=sub>{html.escape(T('explicacion_aviso', lang, m=r.modelo_explicacion))}</p></div>")
    con_ev = sum(1 for h in r.hallazgos if (r.evidencias or {}).get(id(h)))
    return f"""<!DOCTYPE html><html lang={lang}><meta charset=utf-8><title>Chip555 · {html.escape(r.entrada.name)}</title>
<style>body{{font:15px/1.45 system-ui,sans-serif;max-width:1150px;margin:32px auto;padding:0 16px;color:#1b1b1b}}
h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:17px;margin:28px 0 8px}}.sub{{color:#666;margin-bottom:20px}}
table{{border-collapse:collapse;width:100%}}td{{border-bottom:1px solid #eee;padding:9px 6px;vertical-align:top}}
.n{{color:#fff;border-radius:4px;padding:2px 6px;font-size:12px;font-weight:600}}.ev{{color:#666;font-size:13px;margin-top:4px}}
.su{{margin-top:6px;padding:6px 9px;background:#f1f8e9;border-left:3px solid #7cb342;font-size:14px}}
.ds{{margin-top:8px;font-size:13px}}.ds img{{display:block;max-width:100%;margin-top:6px;border:1px solid #ddd}}
.cita{{background:#fff3b0;text-decoration:underline;text-decoration-color:#d32f2f;text-underline-offset:3px}}
.k{{display:inline-block;margin-right:18px}}ol li{{margin:4px 0}}</style>
<h1>{html.escape(T("titulo", lang, n=r.entrada.name))}</h1>
<div class=sub>{T("fuente", lang)}: {html.escape(origen)} · {T("simbolos_oficiales", lang)}: {r.simbolos_oficiales} ·
{T("con_evidencia", lang)}: {con_ev}</div>{nota}
<p><span class=k>{T("confirmadas", lang)}: <b style='color:{_COLOR["CONFIRMADO"]}'>{cuenta["CONFIRMADO"]}</b></span>
<span class=k>{T("para_revisar", lang)}: <b style='color:{_COLOR["PROBABLE"]}'>{cuenta["PROBABLE"]}</b></span></p>
{explicacion}
<table>{"".join(filas) or f"<tr><td>{T('sin_hallazgos', lang)}</td></tr>"}</table>
{f"<h2>{T('sugerencias', lang)}</h2><ol>{lista_sug}</ol>" if lista_sug else ""}
<p class=sub>{T("leyenda", lang)} {T("pie", lang)}</p></html>"""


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

