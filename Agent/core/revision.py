"""Revisión completa de un archivo de KiCad: lo que usan la línea de comandos, el plugin de KiCad y el bot.

revisar_archivo(.kicad_sch | .kicad_pcb | .kicad_pro | netlist .xml) → Resultado con hallazgos y reportes.
"""
import html
import tempfile
from dataclasses import dataclass
from pathlib import Path

from core.card_index import sincronizar
from core.kicad import NIVELES, Hallazgo, buscar_kicad_cli, exportar_netlist, leer_netlist, reporte_md, revisar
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

    @property
    def alertas(self) -> int:
        return sum(h.nivel == "CONFIRMADO" for h in self.hallazgos)


def netlist_de(entrada: Path, avisar=print):
    """Devuelve (netlist, de_dónde_salió). Sin kicad-cli usa el PCB del mismo proyecto."""
    if entrada.suffix == ".kicad_pro":
        sch, pcb = entrada.with_suffix(".kicad_sch"), entrada.with_suffix(".kicad_pcb")
        entrada = sch if (sch.exists() and buscar_kicad_cli()) or not pcb.exists() else pcb
    if entrada.suffix == ".kicad_sch":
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


def revisar_archivo(entrada: Path, avisar=print, guardar: bool = True) -> Resultado:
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
    if guardar:
        r.reporte = entrada.with_name(f"{entrada.stem}_revision.md")
        r.reporte.write_text(texto, encoding="utf-8")
        entrada.with_name(f"{entrada.stem}_revision.html").write_text(reporte_html(r), encoding="utf-8")
    return r


_COLOR = {"CONFIRMADO": "#c62828", "PROBABLE": "#ef6c00", "INFO": "#546e7a"}


def reporte_html(r: Resultado) -> str:
    """El mismo reporte, para abrir con doble clic (el usuario normal no abre .md)."""
    filas = []
    for h in r.hallazgos:
        if h.nivel == "INFO" and ("sin Chip Card" in h.mensaje or h.mensaje.startswith("símbolo verificado")):
            continue
        ev = f"<div class=ev>{html.escape('; '.join(h.evidencia))}</div>" if h.evidencia else ""
        filas.append(f"<tr><td><span class=n style='background:{_COLOR[h.nivel]}'>{h.nivel}</span></td>"
                     f"<td><b>{html.escape(h.ref)}</b></td><td>{html.escape(h.pin)}</td>"
                     f"<td>{html.escape(h.mensaje)}{ev}</td></tr>")
    cuenta = {n: sum(h.nivel == n for h in r.hallazgos) for n in NIVELES}
    return f"""<!DOCTYPE html><html lang=es><meta charset=utf-8><title>Chip555 · {html.escape(r.entrada.name)}</title>
<style>body{{font:15px/1.45 system-ui,sans-serif;max-width:1100px;margin:32px auto;padding:0 16px;color:#1b1b1b}}
h1{{font-size:22px;margin:0 0 4px}}.sub{{color:#666;margin-bottom:20px}}table{{border-collapse:collapse;width:100%}}
td{{border-bottom:1px solid #eee;padding:8px 6px;vertical-align:top}}.n{{color:#fff;border-radius:4px;padding:2px 6px;
font-size:12px;font-weight:600}}.ev{{color:#666;font-size:13px;margin-top:4px}}.k{{display:inline-block;margin-right:18px}}
</style><h1>Revisión de {html.escape(r.entrada.name)}</h1>
<div class=sub>Fuente: {html.escape(r.origen)} · símbolos oficiales de KiCad: {r.simbolos_oficiales}</div>
<p><span class=k><b style='color:{_COLOR["CONFIRMADO"]}'>{cuenta["CONFIRMADO"]}</b> alertas confirmadas</span>
<span class=k><b style='color:{_COLOR["PROBABLE"]}'>{cuenta["PROBABLE"]}</b> para revisar</span></p>
<table>{"".join(filas) or "<tr><td>Sin hallazgos.</td></tr>"}</table>
<p class=sub>CONFIRMADO = lo dicen las conexiones (y una card revisada). PROBABLE = muy posible, pero puede estar resuelto
de otra forma. Chip555 no reemplaza tu revisión ni el ERC/DRC de KiCad. El detalle completo está en el .md.</p></html>"""
