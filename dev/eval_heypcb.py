"""Revisa con Chip555 placas de HeyPCB (formato heypcb.design: componentes con su símbolo oficial de KiCad + redes).

Uso:  python dev/eval_heypcb.py evals/cache/heypcb_muestra.json
El JSON: {id: {"t": título, "c": ["REF|Lib:Simbolo|valor|mpn", ...], "n": ["RED=REF.PIN,REF.PIN", ...]}}.
Los diseños NO se guardan en el repo (cada uno tiene la licencia de su autor): van a evals/cache/.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Agent"))

from core.kicad import Netlist  # noqa: E402
from core.reglas import revisar_reglas  # noqa: E402
from core.simbolos import Indice, carpetas_oficiales, leer_libreria  # noqa: E402

_cache = {}


def simbolo(lib_id: str):
    if ":" not in lib_id:
        return None
    lib, nombre = lib_id.split(":", 1)
    for carpeta in carpetas_oficiales():
        for f in (Path(carpeta) / f"{lib}.kicad_symdir" / f"{nombre}.kicad_sym", Path(carpeta) / f"{lib}.kicad_sym",
                  Path(carpeta) / f"{lib}.lib"):
            if f.exists():
                if f not in _cache:
                    _cache[f] = leer_libreria(f)
                s = _cache[f].get(nombre)
                if s and s.extends and not s.pines:
                    padre = (_cache[f].get(s.extends) or
                             (leer_libreria(f.parent / f"{s.extends}.kicad_sym").get(s.extends)
                              if (f.parent / f"{s.extends}.kicad_sym").exists() else None))
                    if padre:
                        s.pines = padre.pines
                if s:
                    return s
    return None


def netlist(b: dict):
    comps, libparts, redes, sin = {}, {}, {}, []
    for c in b["c"]:
        ref, lib_id, val, mpn = (c.split("|") + ["", "", ""])[:4]
        if not lib_id:
            lib_id = {"R": "Device:R", "C": "Device:C", "L": "Device:L"}.get(ref.rstrip("0123456789"), "")
        lib, part = (lib_id.split(":", 1) if ":" in lib_id else ("", ref))
        comps[ref] = {"value": val, "mpn": mpn, "footprint": "", "lib": lib, "part": part}
        s = simbolo(lib_id)
        if s:
            libparts[(lib, part)] = dict(s.pines)
        elif lib_id and not lib_id.startswith("Device:"):
            sin.append(f"{ref}={lib_id}")
    for n in b["n"]:
        nombre, pins = n.split("=", 1)
        for p in pins.split(","):
            ref, num = p.rsplit(".", 1)
            c = comps.get(ref, {})
            fn = libparts.get((c.get("lib"), c.get("part")), {}).get(num, ("", ""))[0]
            redes.setdefault(nombre, []).append((ref, num, fn))
    usados = {(r, p) for ns in redes.values() for r, p, _ in ns}
    for ref, c in comps.items():  # pines del símbolo que no están en ninguna red: sin conectar
        for num, (fn, _) in libparts.get((c["lib"], c["part"]), {}).items():
            if (ref, num) not in usados:
                redes[f"unconnected-({ref}-{fn or num}-Pad{num})"] = [(ref, num, fn)]
    return Netlist(comps, redes, libparts), sin


def main():
    d = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    ind = Indice.oficial()
    tot = Counter()
    for pid, b in d.items():
        net, sin = netlist(b)
        hs = [h for h in revisar_reglas(net, ind) if h.nivel != "INFO"]
        tot.update(h.nivel for h in hs)
        print(f"\n== {b['t']} ({pid}) · {len(net.componentes)} componentes · sin símbolo: {', '.join(sin) or 'ninguno'}")
        for h in hs:
            print(f"   {h.nivel:10} {h.ref:5} {h.pin:4} {h.mensaje[:160]}")
    print("\nTOTAL", dict(tot))


if __name__ == "__main__":
    sys.exit(main())
