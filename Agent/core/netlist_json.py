"""Un diseño en JSON → Netlist de Chip555. Es el formato que usan los agentes de IA (servidor MCP) y el que
convierte las placas de HeyPCB.

    {
      "components": [
        {"ref": "U1", "symbol": "MCU_ST_STM32F0:STM32F030F4Px", "value": "STM32F030F4P6", "mpn": "STM32F030F4P6"},
        {"ref": "R1", "value": "10k"},
        {"ref": "U2", "value": "MYCHIP", "pins": {"1": "VDD", "2": {"name": "GND", "type": "power_in"}}}
      ],
      "nets": {"+3V3": ["U1.16", "R1.1"], "GND": ["U1.15", "U2.2"]}
    }

- `symbol` es un símbolo de las librerías oficiales de KiCad ("Librería:Nombre"); de ahí salen los nombres y tipos
  de los pines. Si no lo hay, `pins` da los nombres (y opcionalmente el tipo eléctrico de KiCad). Si no hay ninguno,
  se busca un símbolo oficial por número de parte; si tampoco, el chip se revisa solo por sus conexiones.
- `nets` puede ser {nombre: [pines]} o [{"name": ..., "pins": [...]}]. Un pin es "REF.NÚMERO" (o "REF-NÚMERO").
- Los pines de un símbolo que no aparecen en ninguna red quedan como "sin conectar", igual que en KiCad.
- También acepta las claves en español: componentes/ref/simbolo/valor/pines/redes.
"""
import re
from pathlib import Path

from core.kicad import Netlist, numero_de_parte
from core.simbolos import carpetas_oficiales, leer_libreria

_cache: dict = {}
_PASIVOS = {"R": "Device:R", "C": "Device:C", "L": "Device:L", "D": "Device:D", "LED": "Device:LED",
            "FB": "Device:FerriteBead"}


def simbolo_oficial(lib_id: str, carpetas=None):
    """El símbolo "Librería:Nombre" de las librerías oficiales de KiCad (5 a 10), o None."""
    if ":" not in (lib_id or ""):
        return None
    lib, nombre = lib_id.split(":", 1)
    for carpeta in carpetas if carpetas is not None else carpetas_oficiales():
        for f in (Path(carpeta) / f"{lib}.kicad_symdir" / f"{nombre}.kicad_sym", Path(carpeta) / f"{lib}.kicad_sym",
                  Path(carpeta) / f"{lib}.lib"):
            if not f.exists():
                continue
            if f not in _cache:
                try:
                    _cache[f] = leer_libreria(f)
                except Exception:
                    _cache[f] = {}
            s = _cache[f].get(nombre)
            if s and s.extends and not s.pines:
                hermano = f.parent / f"{s.extends}.kicad_sym"
                padre = _cache[f].get(s.extends) or (leer_libreria(hermano).get(s.extends) if hermano.exists() else None)
                if padre:
                    s.pines = padre.pines
            if s:
                return s
    return None


def _g(d: dict, *claves, defecto=None):
    for c in claves:
        if c in d and d[c] not in (None, ""):
            return d[c]
    return defecto


def _pines_propios(pins) -> dict:
    """{"1": "VDD"} o {"1": {"name": "VDD", "type": "power_in"}} o [{"number", "name", "type"}] → {num: (nombre, tipo)}"""
    out = {}
    if isinstance(pins, list):
        pins = {str(_g(p, "number", "numero", "num")): p for p in pins if isinstance(p, dict)}
    for num, v in (pins or {}).items():
        if isinstance(v, dict):
            out[str(num)] = (str(_g(v, "name", "nombre", defecto="")), str(_g(v, "type", "tipo", defecto="")))
        else:
            out[str(num)] = (str(v), "")
    return out


def _partir_pin(p: str):
    m = re.match(r"^(.+?)[.\-:](\w+)$", str(p).strip())
    if not m:
        raise ValueError(f"pin '{p}': tiene que ser REF.NÚMERO, por ejemplo U1.3")
    return m.group(1), m.group(2)


def desde_json(diseno: dict, oficial=None, carpetas=None) -> tuple[Netlist, list[str]]:
    """Devuelve la Netlist y avisos (componentes sin pinout conocido, pines a componentes que no existen)."""
    comps, libparts, redes, avisos = {}, {}, {}, []
    for c in _g(diseno, "components", "componentes", defecto=[]):
        ref = str(_g(c, "ref", "reference", "designator"))
        lib_id = str(_g(c, "symbol", "simbolo", "lib_id", defecto=""))
        valor = str(_g(c, "value", "valor", defecto=""))
        mpn = str(_g(c, "mpn", "part_number", defecto=""))
        if not lib_id:
            lib_id = _PASIVOS.get(ref.rstrip("0123456789"), "")
        lib, part = lib_id.split(":", 1) if ":" in lib_id else ("chip555", ref)
        comps[ref] = {"value": valor, "mpn": mpn, "footprint": str(_g(c, "footprint", defecto="")),
                      "lib": lib, "part": part}
        pines = _pines_propios(_g(c, "pins", "pines"))
        s = None if pines else simbolo_oficial(lib_id, carpetas)
        if not pines and not s and oficial is not None:
            s = oficial.buscar(mpn or numero_de_parte(valor))
            if s:
                comps[ref].update(lib=s.libreria, part=s.nombre)
        if pines:
            libparts[(comps[ref]["lib"], comps[ref]["part"])] = pines
        elif s:
            libparts[(comps[ref]["lib"], comps[ref]["part"])] = dict(s.pines)
        elif not lib_id.startswith("Device:"):
            avisos.append(f"{ref}: sin símbolo ni pines conocidos ({lib_id or valor}); se revisa solo por conexiones")
    lista = _g(diseno, "nets", "redes", defecto={})
    if isinstance(lista, list):
        lista = {str(_g(n, "name", "nombre")): _g(n, "pins", "pines", defecto=[]) for n in lista}
    for nombre, pins in lista.items():
        for p in pins:
            ref, num = _partir_pin(p)
            if ref not in comps:
                avisos.append(f"la red {nombre} usa {ref}.{num}, pero {ref} no está en components")
                comps[ref] = {"value": "", "mpn": "", "footprint": "", "lib": "chip555", "part": ref}
            c = comps[ref]
            fn = libparts.get((c["lib"], c["part"]), {}).get(num, ("", ""))[0]
            redes.setdefault(str(nombre), []).append((ref, num, fn))
    usados = {(r, p) for ns in redes.values() for r, p, _ in ns}
    for ref, c in comps.items():  # como en KiCad: pin del símbolo que no está en ninguna red = sin conectar
        for num, (fn, _) in libparts.get((c["lib"], c["part"]), {}).items():
            if (ref, num) not in usados:
                redes[f"unconnected-({ref}-{fn or num}-Pad{num})"] = [(ref, num, fn)]
    return Netlist(comps, redes, libparts), avisos


def desde_heypcb(b: dict) -> dict:
    """Formato compacto de HeyPCB ({"c": ["REF|Lib:Sim|valor|mpn"], "n": ["RED=REF.PIN,..."]}) → formato JSON."""
    comps = []
    for c in b["c"]:
        ref, lib_id, val, mpn = (c.split("|") + ["", "", ""])[:4]
        comps.append({"ref": ref, "symbol": lib_id, "value": val, "mpn": mpn})
    redes = {}
    for n in b["n"]:
        nombre, pins = n.split("=", 1)
        redes[nombre] = pins.split(",")
    return {"components": comps, "nets": redes}
