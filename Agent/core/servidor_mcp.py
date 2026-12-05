"""Servidor MCP de Chip555: para que un agente de IA (Claude, Cursor, los generadores de placas) revise un diseño
antes de darlo por terminado. Corre local, por stdio, sin internet y sin modelo de IA: las respuestas salen de las
reglas y de los símbolos oficiales de KiCad, así que son las mismas cada vez.

    chip555 mcp            (instalado)      ·      python chip555.py mcp      (desde el código)

Herramientas (en inglés, porque las usan agentes de todo el mundo):
- review_kicad_project: un .kicad_sch / .kicad_pro / .kicad_pcb / netlist .xml del disco.
- review_design: un diseño en JSON (componentes + redes), para el que genera placas sin escribir archivos de KiCad.
- check_symbol: el pinout de un chip contra el símbolo oficial de KiCad.
- trace_net: a qué pines va una red (o un pin): "¿a dónde va el I2C_SDA del STM32?".
"""
from pathlib import Path

from core.kicad import revisar
from core.netlist_json import desde_json, simbolo_oficial
from core.simbolos import Indice, comparar
from core.sugerencias import sugerencia
from core.traduccion import traducir

INSTRUCCIONES = """Chip555 checks electronics designs (KiCad schematics, boards, or a JSON netlist) for wiring mistakes
that make a board fail: reversed diodes, unconnected power or control pins, ground pins on a supply, shorted outputs,
missing pull-ups, missing decoupling, USB-C CC wiring, regulator feedback dividers, symbols whose pinout does not match
the official KiCad library, and more. It is deterministic (rules + official KiCad symbols, no AI), runs locally and
works offline.

Use it after you create or edit a schematic or a netlist, and before you call a design finished or send it to
fabrication. Levels: CONFIRMED = fix it (the connections prove it); LIKELY = very probably wrong, check it or explain
why it is fine; INFO = context. Fix CONFIRMED and LIKELY findings, run the review again, and tell the user what
remains and why. Chip555 does not replace KiCad's ERC/DRC or a human review."""

_NIVEL = {"CONFIRMADO": "CONFIRMED", "PROBABLE": "LIKELY", "INFO": "INFO"}
_indice = None


def _oficial():
    global _indice
    if _indice is None:
        _indice = Indice.oficial()
    return _indice if len(_indice) else None


def _salida(hallazgos, usadas, avisos=(), idioma="en", incluir_info=False) -> dict:
    lista = []
    for h in hallazgos:
        if h.nivel == "INFO" and not incluir_info:
            continue
        item = {"level": _NIVEL.get(h.nivel, h.nivel), "ref": h.ref, "pin": h.pin,
                "message": traducir(h.mensaje, idioma)}
        if h.evidencia:
            item["evidence"] = [traducir(e, idioma) for e in h.evidencia]
        su = sugerencia(h)
        if su:
            item["fix"] = traducir(su, idioma)
        lista.append(item)
    cuenta = {n: sum(1 for h in hallazgos if h.nivel == k) for k, n in _NIVEL.items()}
    if cuenta["CONFIRMED"]:
        veredicto = f"{cuenta['CONFIRMED']} confirmed error(s): do not fabricate until they are fixed."
    elif cuenta["LIKELY"]:
        veredicto = f"No confirmed errors; {cuenta['LIKELY']} finding(s) to check."
    else:
        veredicto = "No wiring errors found."
    out = {"verdict": veredicto, "counts": cuenta, "findings": lista}
    if usadas:
        out["data_used"] = {r: traducir(c, idioma) for r, c in sorted(usadas.items())}
    if avisos:
        out["warnings"] = list(avisos)
    if _oficial() is None:
        out.setdefault("warnings", []).append("Official KiCad symbol libraries not found: symbols were not checked "
                                              "(set KICAD8_SYMBOL_DIR or install KiCad).")
    return out


def review_kicad_project(path: str, language: str = "en", include_info: bool = False,
                         write_report: bool = False, kicad_checks: bool = False) -> dict:
    """Review a KiCad design on disk for wiring errors before fabrication.

    path: a .kicad_sch, .kicad_pro, .kicad_pcb or exported netlist .xml file (absolute path).
    language: en, es, pt, fr, de, ru, zh or ja (findings are in English or Spanish; the rest is translated).
    include_info: also return informational findings (verified symbols, parts without data).
    write_report: also write <name>_revision.md and .html next to the file, for the user to open.
    kicad_checks: also run KiCad's own ERC and DRC through kicad-cli 8+ (slower on big boards); findings Chip555
    already reports on the same pin are not repeated.
    """
    import os
    from core.revision import revisar_archivo
    avisos, antes = [], os.environ.get("CHIP555_LANG")
    os.environ["CHIP555_LANG"] = language  # el informe .md/.html, si se escribe, en el idioma pedido
    try:
        r = revisar_archivo(Path(path), avisar=avisos.append, guardar=write_report, datasheets=write_report,
                            kicad_erc=kicad_checks)
    finally:
        if antes is None:
            os.environ.pop("CHIP555_LANG", None)
        else:
            os.environ["CHIP555_LANG"] = antes
    out = _salida(r.hallazgos, r.usadas, avisos, language, include_info)
    out["source"] = r.origen
    if kicad_checks:
        if r.kicad_chequeos is None:
            out.setdefault("warnings", []).append("KiCad ERC/DRC not run: kicad-cli 8 or later was not found.")
        else:
            out["kicad_checks"] = [{"tool": c.origen, "severity": c.severidad, "type": c.tipo, "message": c.texto,
                                    "items": c.items[:6]} for c in r.kicad_chequeos]
    if r.reporte:
        out["report"] = str(Path(r.reporte).with_suffix(".html"))
    return out


def review_design(design: dict, language: str = "en", include_info: bool = False) -> dict:
    """Review a design given as JSON, for agents that generate circuits without KiCad files.

    design = {
      "components": [{"ref": "U1", "symbol": "MCU_ST_STM32F0:STM32F030F4Px", "value": "STM32F030F4P6"},
                     {"ref": "R1", "value": "10k"},
                     {"ref": "U2", "value": "MYCHIP", "pins": {"1": "VDD", "2": {"name": "GND", "type": "power_in"}}}],
      "nets": {"+3V3": ["U1.16", "R1.1"], "GND": ["U1.15", "U2.2"]}
    }
    symbol is "Library:Name" from the official KiCad libraries (pin names and types come from there). Without it,
    give "pins" (number -> name, optionally with the KiCad electrical type), or Chip555 looks up the official symbol
    by part number. Symbol pins that appear in no net count as unconnected, as in KiCad. Name supply nets by voltage
    (+3V3, +5V, VBUS, GND) so voltage rules can apply.
    """
    oficial = _oficial()
    net, avisos = desde_json(design, oficial)
    hallazgos, usadas = revisar(net, oficial)
    return _salida(hallazgos, usadas, avisos, language, include_info)


def check_symbol(pins: dict, part_number: str = "", symbol: str = "") -> dict:
    """Compare a chip's pinout against the official KiCad symbol (catches swapped or misnumbered pins).

    pins: {"1": "VDD", "2": "PA0", ...} as you have it in your design.
    part_number: e.g. "STM32F030F4P6" (used to find the official symbol), or
    symbol: the official "Library:Name" to compare against.
    """
    oficial = _oficial()
    o = simbolo_oficial(symbol) if symbol else (oficial.buscar(part_number) if oficial and part_number else None)
    if not o:
        return {"found": False, "message": "No official KiCad symbol found for that part: check the pinout against "
                                           "the datasheet by hand."}
    mio = {str(k): ((v.get("name", "") if isinstance(v, dict) else str(v)), "") for k, v in pins.items()}
    dif = comparar(mio, {k: v for k, v in o.pines.items() if k in mio})  # solo los pines que pasó el agente
    faltan = sorted((k for k in o.pines if k not in mio), key=lambda x: (len(x), x))
    return {"found": True, "official_symbol": f"{o.libreria}:{o.nombre}", "pins_compared": len(mio),
            "matches": not dif, "differences": [traducir(d, "en") for d in dif],
            "pins_not_given": faltan,
            "official_pins": {k: {"name": n, "type": t} for k, (n, t) in sorted(o.pines.items(),
                                                                               key=lambda x: (len(x[0]), x[0]))}}


def trace_net(path: str, net: str = "", pin: str = "") -> dict:
    """Follow a net in a KiCad design on disk: which component pins it connects.

    path: a .kicad_sch, .kicad_pro, .kicad_pcb or exported netlist .xml file (absolute path).
    net: the net name, e.g. "I2C_SDA", "/MCU/SDA" or "+3V3" (case-insensitive; the sheet path is optional), or
    pin: a component pin as "REF.PIN", e.g. "U1.21", to get the net it is on and everything else on it.
    """
    import difflib
    from core.revision import netlist_de
    red_netlist, _ = netlist_de(Path(path), avisar=lambda *_: None)
    redes = red_netlist.redes
    elegida = ""
    if pin:
        ref, _, numero = pin.partition(".")
        elegida = next((r for r, nodos in redes.items() if any(x[0] == ref and str(x[1]) == numero for x in nodos)), "")
        if not elegida:
            return {"error": f"Pin {pin} not found (use REF.PIN, e.g. U1.21)."}
    else:
        buscado = net.strip().lower()
        candidatas = [r for r in redes if r.lower() == buscado] or \
                     [r for r in redes if r.split("/")[-1].lower() == buscado.split("/")[-1]]
        if len(candidatas) > 1:
            return {"error": f"'{net}' matches several nets: {candidatas[:10]}. Use the full name."}
        if not candidatas:
            parecidas = difflib.get_close_matches(net, list(redes), n=8, cutoff=0.5)
            return {"error": f"Net '{net}' not found.", "similar_nets": parecidas}
        elegida = candidatas[0]
    comps = red_netlist.componentes
    pines = [{"ref": r, "pin": str(p), "pin_name": f or "", "value": comps.get(r, {}).get("value", "")}
             for r, p, f in sorted(redes[elegida], key=lambda x: (x[0], str(x[1])))]
    return {"net": elegida, "connections": len(pines), "pins": pines}


def _sin_stdout(f):
    """En stdio, stdout es el canal del protocolo: cualquier print de una regla o de kicad-cli lo rompería."""
    import contextlib
    import functools
    import sys

    @functools.wraps(f)
    def envuelta(*a, **kw):
        with contextlib.redirect_stdout(sys.stderr):
            try:
                return f(*a, **kw)
            except (ValueError, OSError) as e:  # archivo que no existe, dañado o de otro tipo: que el agente lo lea
                return {"error": str(e)}
    return envuelta


def crear_servidor():
    try:  # SDK de MCP 2.x
        from mcp.server.mcpserver import MCPServer as Servidor
    except ImportError:  # 1.x
        from mcp.server.fastmcp import FastMCP as Servidor
    servidor = Servidor("chip555", instructions=INSTRUCCIONES)
    for f in (review_kicad_project, review_design, check_symbol, trace_net):
        servidor.tool()(_sin_stdout(f))
    return servidor


def comando() -> list[str]:
    """Cómo se lanza este servidor en esta PC: el .exe instalado o Python con chip555.py."""
    import sys
    if getattr(sys, "frozen", False):
        return [sys.executable, "mcp"]
    return [sys.executable, str(Path(__file__).resolve().parents[2] / "chip555.py"), "mcp"]


def configuracion() -> str:
    """El bloque para pegar en Claude Desktop, Claude Code o Cursor."""
    import json
    cmd = comando()
    bloque = json.dumps({"mcpServers": {"chip555": {"command": cmd[0], "args": cmd[1:]}}}, indent=2)
    return (f"Claude Desktop (claude_desktop_config.json) / Cursor (.cursor/mcp.json):\n{bloque}\n\n"
            f"Claude Code:\n  claude mcp add chip555 -- {' '.join(json.dumps(c) if ' ' in c else c for c in cmd)}\n")


def main():
    from core.card_index import sincronizar
    try:
        sincronizar()  # las Chip Cards del disco, una vez al arrancar
    except Exception:
        pass
    crear_servidor().run()  # stdio


if __name__ == "__main__":
    main()
