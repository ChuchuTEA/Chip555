"""Netlist desde el .kicad_pcb (o desde pcbnew en vivo): no hace falta kicad-cli ni exportar nada.

El PCB guarda, por cada pad, la red, el nombre del pin (pinfunction) y su tipo eléctrico (pintype): alcanza
para todas las reglas. Sirve con cualquier versión de KiCad 6+ (red como (net 5 "x") o como (net "x")).
"""
import re
from pathlib import Path

from core.kicad import Netlist
from core.simbolos import _sexpr

_CAMPOS_MPN = ("mpn", "manufacturer part number", "mfr part", "part number", "lcsc")


def _hijos(nodo, nombre):
    return [h for h in nodo if isinstance(h, list) and h[:1] == [nombre]]


def _uno(nodo, nombre, i=1, defecto=""):
    for h in _hijos(nodo, nombre):
        return h[i] if len(h) > i else defecto
    return defecto


def nombre_de_pin(pinfunction: str, pad: str) -> str:
    """Algunos generadores guardan 'PE2_1' (nombre_número): se saca el sufijo si es el número del pad."""
    if pad and pinfunction.endswith(f"_{pad}"):
        return pinfunction[: -len(pad) - 1]
    return pinfunction


def armar_netlist(huellas) -> Netlist:
    """huellas: [{"ref", "value", "campos": {..}, "footprint", "pads": [(número, red, pinfunction, pintype)]}]"""
    comps, redes, libparts = {}, {}, {}
    for h in huellas:
        ref = h["ref"]
        if not ref or ref.startswith("#"):
            continue
        campos = {k.lower(): v for k, v in (h.get("campos") or {}).items()}
        mpn = next((campos[k] for k in _CAMPOS_MPN if campos.get(k)), "")
        comps[ref] = {"value": h.get("value", ""), "mpn": mpn, "footprint": h.get("footprint", ""),
                      "lib": "pcb", "part": ref}
        pines = {}
        vistos = set()
        for num, red, funcion, tipo in h.get("pads") or []:
            if not num:
                continue  # pads mecánicos / térmicos sin número
            nombre = nombre_de_pin(funcion or "", num)
            pines.setdefault(num, (nombre, (tipo or "").replace("+no_connect", "")))
            if red and (num, red) not in vistos:  # un pin con varios pads (EP) cuenta una vez
                vistos.add((num, red))
                redes.setdefault(red, []).append((ref, num, nombre))
        libparts[("pcb", ref)] = pines
    _convencion_diodos(comps, redes, libparts)
    return Netlist(comps, redes, libparts)


_LED = re.compile(r"(?i)led")


def _convencion_diodos(comps, redes, libparts):
    """Placas sin nombres de pin (KiCad 5 o generadas por script): en las librerías de KiCad el pad 1 de un diodo
    es el cátodo (convención KLC). Así se puede revisar la polaridad igual."""
    for ref, c in comps.items():
        pines = libparts.get(("pcb", ref)) or {}
        if not re.match(r"^D\d", ref) or set(pines) != {"1", "2"} or any(n for n, _ in pines.values()):
            continue
        if not re.search(r"(?i)(^|[:_])(D_|Diode|SOD|SMA|SMB|SMC|DO-|MELF|PowerDI)", c.get("footprint", "")) \
                and not _LED.search(c.get("footprint", "")):
            continue
        libparts[("pcb", ref)] = {"1": ("K", "passive"), "2": ("A", "passive")}
        for red, nodos in redes.items():
            redes[red] = [(r, p, {"1": "K", "2": "A"}[p] if r == ref and p in ("1", "2") and not f else f)
                          for r, p, f in nodos]


def leer_pcb(ruta: Path) -> Netlist:
    arbol = _sexpr(Path(ruta).read_text(encoding="utf-8", errors="replace"))
    raiz = arbol[0] if arbol and isinstance(arbol[0], list) else arbol
    nombres_red = {h[1]: h[2] for h in _hijos(raiz, "net") if len(h) > 2}  # formato viejo: (net 5 "nombre")
    huellas = []
    for fp in _hijos(raiz, "footprint") + _hijos(raiz, "module"):
        props = {p[1]: p[2] for p in _hijos(fp, "property") if len(p) > 2}
        for t in _hijos(fp, "fp_text"):  # KiCad 6: reference/value como fp_text
            if len(t) > 2 and t[1] in ("reference", "value"):
                props.setdefault(t[1].capitalize(), t[2])
        pads = []
        for pad in _hijos(fp, "pad"):
            red = ""
            for n in _hijos(pad, "net"):
                red = n[2] if len(n) > 2 else (nombres_red.get(n[1], n[1]) if len(n) > 1 else "")
            pads.append((pad[1] if len(pad) > 1 else "", red, _uno(pad, "pinfunction"), _uno(pad, "pintype")))
        huellas.append({"ref": props.get("Reference", ""), "value": props.get("Value", ""),
                        "campos": props, "footprint": fp[1] if len(fp) > 1 else "", "pads": pads})
    return armar_netlist(huellas)


def completar_pines(net: Netlist, oficial) -> int:
    """KiCad 5 no guarda en el PCB el nombre de cada pin. Si el chip está en las librerías oficiales y sus pads
    coinciden con los pines del símbolo, los nombres y tipos salen de ahí. Devuelve cuántos chips completó."""
    from core.kicad import _es_chip, numero_de_parte
    if oficial is None:
        return 0
    completados = 0
    for ref, c in net.componentes.items():
        clave = (c.get("lib", ""), c.get("part", ""))
        pines = net.libparts.get(clave) or {}
        if not pines or any(nombre for nombre, _ in pines.values()) or not _es_chip(ref, c):
            continue
        o = oficial.buscar(c["mpn"] or numero_de_parte(c["value"]))
        if not o or not set(pines) <= set(o.pines) or len(pines) < len(o.pines) * 0.8:
            continue
        net.libparts[clave] = {n: o.pines[n] for n in pines}
        for red, nodos in net.redes.items():
            net.redes[red] = [(r, p, o.pines[p][0] if r == ref and p in o.pines and not f else f) for r, p, f in nodos]
        completados += 1
    return completados

