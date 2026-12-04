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

from core.netlist_json import desde_heypcb, desde_json  # noqa: E402
from core.reglas import revisar_reglas  # noqa: E402
from core.simbolos import Indice  # noqa: E402


def netlist(b: dict):
    net, avisos = desde_json(desde_heypcb(b))
    return net, [a.split(":")[0] for a in avisos if "sin símbolo" in a]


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
