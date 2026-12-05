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


def _sacar_de_red(net, red, prefijo):
    antes = len(net.redes[red])
    net.redes[red] = [n for n in net.redes[red] if not n[0].startswith(prefijo)]
    return len(net.redes[red]) < antes


def sembrar_cristal_sin_c(net, rnd):
    from core.reglas import _OSCILADOR
    op = []
    for ref, c in net.componentes.items():
        if re.match(r"^(Y|X)\d", ref) and not _OSCILADOR.search(c["value"] + c["footprint"]):
            for p, (n, _) in (net.libparts.get((c["lib"], c["part"])) or {}).items():
                red, _n = _nodo(net, ref, p)
                if red and not _es_masa(red) and any(r.startswith("C") for r, _, _ in net.redes[red]) \
                        and any(_es_chip(r, net.componentes[r]) for r, _, _ in net.redes[red] if r in net.componentes):
                    op.append((ref, p, red))
    if not op:
        return None
    ref, p, red = rnd.choice(op)
    _sacar_de_red(net, red, "C")
    return f"{ref} sin capacitor de carga", ref, p


def sembrar_usbc_sin_rd(net, rnd):
    op = []
    for ref, c in net.componentes.items():
        for p, (n, _) in (net.libparts.get((c["lib"], c["part"])) or {}).items():
            red, _n = _nodo(net, ref, p)
            if re.match(r"^CC[12]?$", base(n)) and red and any(r.startswith("R") for r, _, _ in net.redes[red]) \
                    and not any(_es_chip(r, net.componentes[r]) for r, _, _ in net.redes[red] if r in net.componentes):
                op.append((ref, p, red))
    if not op:
        return None
    ref, p, red = rnd.choice(op)
    _sacar_de_red(net, red, "R")
    return f"{ref}.CC sin Rd", ref, p


def sembrar_boot0_sin_pulldown(net, rnd):
    op = [(r, p, red) for r, p, n, red in _pines_chip(net)
          if base(n) == "BOOT0" and re.match(r"(?i)^STM32", net.componentes[r]["mpn"] or net.componentes[r]["value"])
          and not _es_masa(red) and any(x.startswith("R") for x, _, _ in net.redes[red])]
    if not op:
        return None
    r, p, red = rnd.choice(op)
    _sacar_de_red(net, red, "R")
    if len(net.redes[red]) <= 1:  # que no quede como "flotante" (eso es otra regla): un pulsador sin resistencia
        net.redes[red].append(("SW99", "1", ""))
        net.componentes["SW99"] = {"value": "SW", "mpn": "", "footprint": "", "lib": "pcb", "part": "SW99"}
    return f"{r}.BOOT0 sin pull-down", r, p


def sembrar_5v_a_3v3(net, rnd):
    from core.reglas import _voltaje_chip
    from core.kicad import voltaje_de_red
    pines = lambda r: net.libparts.get((net.componentes[r]["lib"], net.componentes[r]["part"])) or {}
    pp = {(r, str(p)): red for red, nodos in net.redes.items() for r, p, _ in nodos}
    chips = [r for r, c in net.componentes.items() if _es_chip(r, c)]
    v = {r: _voltaje_chip(r, pines(r), pp) for r in chips}
    cinco = next((k for k in net.redes if (voltaje_de_red(k) or 0) >= 4.5), None)
    op = []
    for red, nodos in net.redes.items():
        if _es_masa(red) or _positiva(red) or _I2C.search(_red_base(red)) or red.lower().startswith("unconnected"):
            continue
        en = [r for r, _, _ in nodos if v.get(r) and v[r] <= 3.6]
        if len(set(en)) >= 2 and not any(r.startswith(("R", "Q")) for r, _, _ in nodos):
            op.append((red, sorted(set(en))))
    if not op or not cinco:
        return None
    red, (a, b, *_) = rnd.choice(op)
    for p, (n, _) in pines(a).items():  # el chip "a" pasa a alimentarse con 5 V
        if re.match(r"^(VDD|VCC|VIO|VDDIO|VCCIO|DVDD)", base(n)) and pp.get((a, p)) and voltaje_de_red(pp[(a, p)]):
            _mover(net, a, p, cinco)
    return f"{a} a 5 V hablando con {b} por {red}", b, ""


SIEMBRAS = {"reset flotante": sembrar_reset, "VDD sin conectar": sembrar_vdd_flotante, "VDD a masa": sembrar_vdd_a_masa,
            "masa a VCC": sembrar_masa_a_vcc, "diodo al revés": sembrar_diodo_al_reves,
            "I2C sin pull-up": sembrar_sin_pullup, "etiqueta sola": sembrar_huerfana,
            "cristal sin C": sembrar_cristal_sin_c, "USB-C sin Rd": sembrar_usbc_sin_rd,
            "BOOT0 sin pull-down": sembrar_boot0_sin_pulldown, "5 V → 3,3 V": sembrar_5v_a_3v3}


def clave(h):
    return (h.nivel, h.ref, h.pin, h.mensaje)


def cargar(ruta: Path, oficial=None, fuente: str = "pcb"):
    """Netlist de la placa. fuente='auto': el esquemático con el lector propio si es KiCad 6+, si no el PCB (con los
    nombres de pin del símbolo oficial cuando el PCB no los tiene, KiCad 5)."""
    sch = ruta.with_suffix(".kicad_sch")
    if fuente == "auto" and sch.exists():
        from core.kicad_sch import leer_esquematico
        net = leer_esquematico(sch)
        if net.componentes:
            return net, "esquemático"
    net = leer_pcb(ruta)
    if fuente == "auto" and oficial is not None and "pinfunction" not in ruta.read_text(encoding="utf-8", errors="ignore"):
        from core.kicad_pcb import completar_pines
        completar_pines(net, oficial)
        return net, "PCB + símbolos oficiales"
    return net, "PCB"


def evaluar(placas, semillas=3, oficial=None, detalle=False, log=print, fuente="pcb"):
    tabla, limpias = defaultdict(lambda: [0, 0]), {}
    for ruta in placas:
        net, _ = cargar(ruta, oficial, fuente)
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


def examen() -> set[str]:
    """Los repos de evals/examen.txt (dev/separar_examen.py): no se miran al ajustar reglas."""
    f = ROOT / "evals" / "examen.txt"
    if not f.exists():
        return set()
    return {x.strip() for x in f.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")}


def informar(nombre, placas, limpias, tabla, mostrar_placas=True):
    print(f"\n== {nombre}: {len(placas)} placas")
    if mostrar_placas:
        print("Placas limpias (diseños fabricados): CONFIRMADO = falsa alarma casi segura")
        for p, c in limpias.items():
            print(f"  {p.stem[:40]:40} CONFIRMADO {c['CONFIRMADO']:3}  PROBABLE {c['PROBABLE']:3}")
    total_conf = sum(c["CONFIRMADO"] for c in limpias.values())
    print("Errores sembrados (detectados / sembrados):")
    det = sem = 0
    for n_regla, (n, ok) in tabla.items():
        print(f"  {n_regla:18} {ok:3}/{n:<3} {100 * ok / n:5.1f}%" if n else f"  {n_regla:18}   sin casos")
        det, sem = det + ok, sem + n
    print(f"RESULTADO {nombre}: detección {100 * det / max(sem, 1):.1f}% ({det}/{sem}) · falsas alarmas confirmadas "
          f"en placas limpias: {total_conf} ({total_conf / max(len(placas), 1):.2f} por placa)")
    return det, sem, total_conf


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("placas", nargs="*")
    ap.add_argument("--carpeta", default="")
    ap.add_argument("--semillas", type=int, default=3)
    ap.add_argument("--detalle", action="store_true")
    ap.add_argument("--fuente", choices=("pcb", "auto"), default="pcb",
                    help="auto: esquemático con el lector propio si existe; KiCad 5 con símbolos oficiales")
    ap.add_argument("--grupo", choices=("practica", "examen", "ambos"), default="practica",
                    help="practica (por defecto): para ajustar reglas. examen/ambos: antes de un release; del examen "
                         "solo se muestran los totales, nunca placa por placa")
    a = ap.parse_args()
    placas, de_examen = [Path(p) for p in a.placas], set()
    if not placas and not a.carpeta:  # sin argumentos: las de evals/placas.txt (bajadas con dev/bajar_placas.py)
        ex = examen()
        for linea in (ROOT / "evals" / "placas.txt").read_text(encoding="utf-8").splitlines():
            if linea.strip() and not linea.startswith("#"):
                _, repo, ruta = linea.split(None, 2)
                placa = ROOT / "evals" / "placas" / repo.replace("/", "_") / ruta.strip()
                if placa.exists():
                    placas.append(placa)
                    if repo in ex:
                        de_examen.add(placa)
    if a.carpeta:
        placas += sorted(Path(a.carpeta).rglob("*.kicad_pcb"))
    if a.fuente == "pcb":
        placas = [p for p in placas if "pinfunction" in p.read_text(encoding="utf-8", errors="ignore")[:5_000_000]]
    if not placas:
        sys.exit("No hay placas KiCad 6+ (con pinfunction) para evaluar.")
    from core.simbolos import Indice
    ind = Indice.oficial()
    print(f"símbolos oficiales: {len(ind)}")
    practica = [p for p in placas if p not in de_examen]
    prueba = [p for p in placas if p in de_examen]
    resultados = {}
    if a.grupo in ("practica", "ambos"):
        limpias, tabla = evaluar(practica, a.semillas, ind if len(ind) else None, a.detalle, fuente=a.fuente)
        resultados["práctica"] = informar("práctica", practica, limpias, tabla)
    if a.grupo in ("examen", "ambos") and prueba:
        limpias, tabla = evaluar(prueba, a.semillas, ind if len(ind) else None, False, fuente=a.fuente)
        resultados["examen"] = informar("examen", prueba, limpias, tabla, mostrar_placas=False)
    if len(resultados) == 2:
        (dp, sp, cp), (de, se, ce) = resultados["práctica"], resultados["examen"]
        brecha = 100 * dp / max(sp, 1) - 100 * de / max(se, 1)
        fa_p, fa_e = cp / max(len(practica), 1), ce / max(len(prueba), 1)
        print(f"\nBrecha práctica − examen: detección {brecha:+.1f} puntos · falsas alarmas por placa "
              f"{fa_p:.2f} vs {fa_e:.2f}"
              + ("  ⚠ el examen da peor: las reglas se están ajustando de más a las placas conocidas"
                 if brecha > 3 or fa_e > 2 * fa_p + 0.05 else ""))


if __name__ == "__main__":
    main()
