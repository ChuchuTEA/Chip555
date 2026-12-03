"""Eval de la revisión con placas reales: ¿cuántas falsas alarmas da y cuántos errores encuentra?

1. Placas limpias (diseños de código abierto ya fabricados): todo CONFIRMADO es casi seguro una falsa alarma.
2. Errores sembrados: a cada placa se le mete un error conocido por vez (RESET flotante, VDD a masa, diodo al
   revés, I2C sin pull-up...) y se mide si Chip555 lo encuentra.

Uso:  python dev/eval_revision.py placa1.kicad_pcb placa2.kicad_pcb ...   (o una carpeta: busca *.kicad_pcb)
      python dev/eval_revision.py --carpeta evals/placas --semillas 3 --detalle
Las placas no se suben al repo (licencias de cada proyecto): se bajan a evals/placas/ (está en .gitignore).
"""
import argparse
import copy
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Agent"))

from core.kicad import _es_chip  # noqa: E402
from core.kicad_pcb import leer_pcb  # noqa: E402
from core.reglas import _ALIM, _CONTROL_DURO, _I2C, _MASA, _es_masa, _positiva, _red_base, base, revisar_reglas  # noqa: E402


def _nodo(net, ref, pin):
    for red, nodos in net.redes.items():
        for n in nodos:
            if n[0] == ref and str(n[1]) == str(pin):
                return red, n
    return None, None


def _mover(net, ref, pin, nueva):
    red, n = _nodo(net, ref, pin)
    if n:
        net.redes[red].remove(n)
        net.redes.setdefault(nueva, []).append(n)


def _pines_chip(net):
    for ref, c in net.componentes.items():
        if _es_chip(ref, c):
            for num, (nombre, _) in (net.libparts.get((c["lib"], c["part"])) or {}).items():
                red, _n = _nodo(net, ref, num)
                if red and not red.lower().startswith("unconnected"):
                    yield ref, num, nombre, red


# Cada siembra devuelve (descripción, ref esperada, pin esperado o "", red) o None si no aplica en esa placa.
def sembrar_reset(net, rnd):
    op = [(r, p, n, red) for r, p, n, red in _pines_chip(net) if _CONTROL_DURO.match(base(n)) and len(net.redes[red]) >= 2]
    if not op:
        return None
    r, p, n, red = rnd.choice(op)
    _mover(net, r, p, f"unconnected-({r}-{n}-Pad{p})")
    return f"{r}.{n} flotante", r, p


def sembrar_vdd_flotante(net, rnd):
    op = [(r, p, n, red) for r, p, n, red in _pines_chip(net)
          if _ALIM.match(base(n)) and not _MASA.match(base(n)) and not re.search(r"(RF|OUT)", base(n))]
    if not op:
        return None
    r, p, n, red = rnd.choice(op)
    _mover(net, r, p, f"unconnected-({r}-{n}-Pad{p})")
    return f"{r}.{n} sin conectar", r, p


def sembrar_vdd_a_masa(net, rnd):
    masa = next((k for k in net.redes if _es_masa(k)), None)
    op = [(r, p, n, red) for r, p, n, red in _pines_chip(net)
          if _ALIM.match(base(n)) and not _MASA.match(base(n)) and not re.search(r"(RF|OUT)", base(n))]
    if not op or not masa:
        return None
    r, p, n, red = rnd.choice(op)
    _mover(net, r, p, masa)
    return f"{r}.{n} a {masa}", r, p


def sembrar_masa_a_vcc(net, rnd):
    vcc = [k for k in net.redes if _positiva(k) and not _es_masa(k) and len(net.redes[k]) >= 3]
    op = [(r, p, n, red) for r, p, n, red in _pines_chip(net) if base(n) in ("GND", "VSS", "AGND", "DGND", "PGND")]
    if not op or not vcc:
        return None
    r, p, n, red = rnd.choice(op)
    destino = rnd.choice(vcc)
    _mover(net, r, p, destino)
    return f"{r}.{n} a {destino}", r, p


def sembrar_diodo_al_reves(net, rnd):
    op = []
    for ref, c in net.componentes.items():
        if not re.match(r"^D\d", ref) or re.search(r"(?i)led", c["footprint"] + c["value"]):
            continue
        pines = net.libparts.get((c["lib"], c["part"])) or {}
        k = [p for p, (n, _) in pines.items() if base(n) in ("K", "C", "CATHODE")]
        a = [p for p, (n, _) in pines.items() if base(n).startswith("A")]
        if len(k) == 1 and len(a) == 1:
            rk, ra = _nodo(net, ref, k[0])[0], _nodo(net, ref, a[0])[0]
            if rk and ra and _positiva(rk) and _es_masa(ra):
                op.append((ref, k[0], a[0], rk, ra))
    if not op:
        return None
    ref, k, a, rk, ra = rnd.choice(op)
    _mover(net, ref, k, ra)
    _mover(net, ref, a, rk)
    return f"{ref} al revés", ref, a


def sembrar_sin_pullup(net, rnd):
    op = [red for red, nodos in net.redes.items() if _I2C.search(_red_base(red)) and any(r.startswith("R") for r, _, _ in nodos)
          and any(_es_chip(r, net.componentes[r]) for r, _, _ in nodos if r in net.componentes)]
    if not op:
        return None
    red = rnd.choice(op)
    net.redes[red] = [n for n in net.redes[red] if not n[0].startswith("R")]
    chip = next(r for r, _, _ in net.redes[red] if r in net.componentes and _es_chip(r, net.componentes[r]))
    return f"{red} sin pull-up", chip, ""


def sembrar_huerfana(net, rnd):
    op = [(r, p, n, red) for r, p, n, red in _pines_chip(net) if len(net.redes[red]) >= 2 and not _es_masa(red)
          and not _positiva(red) and n]
    if not op:
        return None
    r, p, n, red = rnd.choice(op)
    _mover(net, r, p, f"/{n}_ETIQUETA_SOLA")
    return f"{r}.{n} a una etiqueta sola", r, p


SIEMBRAS = {"reset flotante": sembrar_reset, "VDD sin conectar": sembrar_vdd_flotante, "VDD a masa": sembrar_vdd_a_masa,
            "masa a VCC": sembrar_masa_a_vcc, "diodo al revés": sembrar_diodo_al_reves,
            "I2C sin pull-up": sembrar_sin_pullup, "etiqueta sola": sembrar_huerfana}


def clave(h):
    return (h.nivel, h.ref, h.pin, h.mensaje)


def evaluar(placas, semillas=3, oficial=None, detalle=False, log=print):
    tabla, limpias = defaultdict(lambda: [0, 0]), {}
    for ruta in placas:
        net = leer_pcb(ruta)
        base_h = revisar_reglas(net, oficial)
        limpias[ruta] = Counter(h.nivel for h in base_h)
        if detalle:
            for h in base_h:
                if h.nivel != "INFO":
                    log(f"   [{ruta.stem}] {h.nivel} {h.ref} {h.pin}: {h.mensaje[:110]}")
        vistos = {clave(h) for h in base_h}
        for nombre, f in SIEMBRAS.items():
            for s in range(semillas):
                n2 = copy.deepcopy(net)
                hecho = f(n2, random.Random(f"{ruta.name}{nombre}{s}"))
                if not hecho:
                    continue
                desc, ref, pin = hecho
                nuevos = [h for h in revisar_reglas(n2, oficial) if clave(h) not in vistos]
                ok = any(ref in h.ref.split(", ") and (not pin or h.pin in ("", str(pin))) for h in nuevos)
                tabla[nombre][0] += 1
                tabla[nombre][1] += ok
                if detalle and not ok:
                    log(f"   ✗ [{ruta.stem}] {desc}: no detectado")
    return limpias, tabla


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("placas", nargs="*")
    ap.add_argument("--carpeta", default="")
    ap.add_argument("--semillas", type=int, default=3)
    ap.add_argument("--detalle", action="store_true")
    a = ap.parse_args()
    placas = [Path(p) for p in a.placas]
    if a.carpeta:
        placas += sorted(Path(a.carpeta).rglob("*.kicad_pcb"))
    placas = [p for p in placas if "pinfunction" in p.read_text(encoding="utf-8", errors="ignore")[:5_000_000]]
    if not placas:
        sys.exit("No hay placas KiCad 6+ (con pinfunction) para evaluar.")
    from core.simbolos import Indice
    ind = Indice.oficial()
    limpias, tabla = evaluar(placas, a.semillas, ind if len(ind) else None, a.detalle)
    print(f"\n{len(placas)} placas · símbolos oficiales: {len(ind)}\n")
    print("Placas limpias (diseños fabricados): CONFIRMADO = falsa alarma casi segura")
    for p, c in limpias.items():
        print(f"  {p.stem[:40]:40} CONFIRMADO {c['CONFIRMADO']:3}  PROBABLE {c['PROBABLE']:3}")
    total_conf = sum(c["CONFIRMADO"] for c in limpias.values())
    print(f"\nErrores sembrados (detectados / sembrados):")
    det = sem = 0
    for nombre, (n, ok) in tabla.items():
        print(f"  {nombre:18} {ok:3}/{n:<3} {100 * ok / n:5.1f}%" if n else f"  {nombre:18}   sin casos")
        det, sem = det + ok, sem + n
    print(f"\nRESULTADO: detección {100 * det / max(sem, 1):.1f}% ({det}/{sem}) · falsas alarmas confirmadas en placas "
          f"limpias: {total_conf} ({total_conf / len(placas):.1f} por placa)")


if __name__ == "__main__":
    main()
