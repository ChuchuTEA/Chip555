"""Revisión completa de un archivo de KiCad: lo que usan la línea de comandos, el plugin de KiCad y el bot.

revisar_archivo(.kicad_sch | .kicad_pcb | .kicad_pro | netlist .xml) → Resultado con hallazgos y reportes.
"""
import html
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
            xml = exportar_netlist(entrada, Path(tempfile.gettempdir()) / f"{entrada.stem}_netlist.xml")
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


def revisar_archivo(entrada: Path, avisar=print, guardar: bool = True, datasheets: bool = True) -> Resultado:
    entrada = Path(entrada)
    if entrada.suffix not in TIPOS:
        raise ValueError(f"No sé leer {entrada.suffix}. Usá uno de: {', '.join(TIPOS)}")
    if not entrada.exists():
        raise FileNotFoundError(f"No existe: {entrada}")
    sincronizar()
    net, origen = netlist_de(entrada, avisar)
    oficial = Indice.oficial()
    n = len(oficial)
    if not n:
        avisar("No encontré las librerías de símbolos de KiCad (KICAD8_SYMBOL_DIR en el .env): no se comparan tus "
               "símbolos contra los oficiales.")
    hallazgos, usadas = revisar(net, oficial if n else None)
    texto = reporte_md(hallazgos, usadas, f"{entrada.name} ({origen})")
    r = Resultado(entrada, origen, hallazgos, usadas, n, texto)
    if guardar and datasheets:
        from core.evidencia import evidencias
        carpeta = entrada.with_name(f"{entrada.stem}_revision_archivos")
        r.evidencias = evidencias(hallazgos, partes_y_datasheets(net, oficial if n else None), carpeta, avisar=avisar)
        r.markdown = texto = _md_con_evidencias(texto, r)
    if guardar:
        r.reporte = entrada.with_name(f"{entrada.stem}_revision.md")
        r.reporte.write_text(texto, encoding="utf-8")
        entrada.with_name(f"{entrada.stem}_revision.html").write_text(reporte_html(r), encoding="utf-8")
    return r


def _md_con_evidencias(texto: str, r: Resultado) -> str:
    extra = []
    for h in r.hallazgos:
        ev = (r.evidencias or {}).get(id(h))
        su = sugerencia(h)
        if h.nivel != "INFO" and (ev or su):
            extra.append(f"- **{h.ref}**{f' pin {h.pin}' if h.pin else ''}: {su}"
                         + (f"  \n  _Datasheet de {ev.parte}, pág. {ev.pagina}:_ «{ev.frase}»" if ev else ""))
    return texto + ("\n## Sugerencias y evidencia\n\n" + "\n".join(extra) + "\n" if extra else "")


_COLOR = {"CONFIRMADO": "#c62828", "PROBABLE": "#ef6c00", "INFO": "#546e7a"}


def reporte_html(r: Resultado) -> str:
    """El mismo reporte para leer con doble clic: cada hallazgo con su sugerencia y, si se encontró, la página del
    datasheet que lo justifica con el texto resaltado y subrayado."""
    filas, sugerencias = [], []
    for h in r.hallazgos:
        if h.nivel == "INFO" and ("sin Chip Card" in h.mensaje or h.mensaje.startswith("símbolo verificado")):
            continue
        ev = (r.evidencias or {}).get(id(h))
        su = sugerencia(h)
        bloque = ""
        if h.evidencia:
            bloque += f"<div class=ev>{html.escape('; '.join(h.evidencia))}</div>"
        if su:
            bloque += f"<div class=su><b>Qué hacer:</b> {html.escape(su)}</div>"
            if h.nivel != "INFO":
                sugerencias.append((h, su))
        if ev:
            img = (f"<img src='{html.escape(ev.imagen.parent.name + '/' + ev.imagen.name)}' alt='página del datasheet'>"
                   if ev.imagen else "")
            fuente = (f"<a href='{html.escape(ev.url)}'>{html.escape(ev.parte)}</a>" if ev.url else html.escape(ev.parte))
            bloque += (f"<details class=ds open><summary>Datasheet de {fuente}, página {ev.pagina}: "
                       f"<span class=cita>«{html.escape(ev.frase)}»</span></summary>{img}</details>")
        filas.append(f"<tr><td><span class=n style='background:{_COLOR[h.nivel]}'>{h.nivel}</span></td>"
                     f"<td><b>{html.escape(h.ref)}</b></td><td>{html.escape(h.pin)}</td>"
                     f"<td>{html.escape(h.mensaje)}{bloque}</td></tr>")
    cuenta = {n: sum(h.nivel == n for h in r.hallazgos) for n in NIVELES}
    lista_sug = "".join(f"<li><b>{html.escape(h.ref)}</b>{f' pin {html.escape(h.pin)}' if h.pin else ''}: "
                        f"{html.escape(s)}</li>" for h, s in sugerencias)
    con_ev = sum(1 for h in r.hallazgos if (r.evidencias or {}).get(id(h)))
    return f"""<!DOCTYPE html><html lang=es><meta charset=utf-8><title>Chip555 · {html.escape(r.entrada.name)}</title>
<style>body{{font:15px/1.45 system-ui,sans-serif;max-width:1150px;margin:32px auto;padding:0 16px;color:#1b1b1b}}
h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:17px;margin:28px 0 8px}}.sub{{color:#666;margin-bottom:20px}}
table{{border-collapse:collapse;width:100%}}td{{border-bottom:1px solid #eee;padding:9px 6px;vertical-align:top}}
.n{{color:#fff;border-radius:4px;padding:2px 6px;font-size:12px;font-weight:600}}.ev{{color:#666;font-size:13px;margin-top:4px}}
.su{{margin-top:6px;padding:6px 9px;background:#f1f8e9;border-left:3px solid #7cb342;font-size:14px}}
.ds{{margin-top:8px;font-size:13px}}.ds img{{display:block;max-width:100%;margin-top:6px;border:1px solid #ddd}}
.cita{{background:#fff3b0;text-decoration:underline;text-decoration-color:#d32f2f;text-underline-offset:3px}}
.k{{display:inline-block;margin-right:18px}}ol li{{margin:4px 0}}</style>
<h1>Revisión de {html.escape(r.entrada.name)}</h1>
<div class=sub>Fuente: {html.escape(r.origen)} · símbolos oficiales de KiCad: {r.simbolos_oficiales} ·
hallazgos con evidencia del datasheet: {con_ev}</div>
<p><span class=k><b style='color:{_COLOR["CONFIRMADO"]}'>{cuenta["CONFIRMADO"]}</b> alertas confirmadas</span>
<span class=k><b style='color:{_COLOR["PROBABLE"]}'>{cuenta["PROBABLE"]}</b> para revisar</span></p>
<table>{"".join(filas) or "<tr><td>Sin hallazgos.</td></tr>"}</table>
{f"<h2>Sugerencias</h2><ol>{lista_sug}</ol>" if lista_sug else ""}
<p class=sub>CONFIRMADO = lo dicen las conexiones (y una card revisada). PROBABLE = muy posible, pero puede estar resuelto
de otra forma. Las páginas del datasheet son del fabricante y se muestran solo como referencia. Chip555 no reemplaza
tu revisión ni el ERC/DRC de KiCad. Detalle completo en el .md.</p></html>"""


EXT_KICAD = (".kicad_pcb", ".kicad_sch", ".kicad_pro", ".zip", ".xml", ".net")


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
    lineas = [f"*Revisión de {r.entrada.name}* ({r.origen}): *{r.alertas} alertas confirmadas* · "
              f"{sum(h.nivel == 'PROBABLE' for h in r.hallazgos)} para revisar"]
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

