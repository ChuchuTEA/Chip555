"""Eval del autorruteador con placas reales (capítulo 9): a cada placa ruteada a mano le saca las pistas y vías de las
redes chicas (de 2 a --max-pads pads, sin zona de relleno), las vuelve a rutear y mide:

- qué porcentaje de las conexiones completó,
- cuántos problemas de separación encuentra la verificación exacta (tiene que dar 0),
- vías y largo comparados con lo que había ruteado la persona,
- el tiempo.

Con --kicad, además escribe la placa sin esas pistas y la copia ruteada en evals/resultados/ruteo/ y corre el DRC de
kicad-cli sobre las dos (hace falta KiCad 8+): "errores nuevos" tiene que dar 0.

Usa las placas de evals/placas.txt (bajarlas con `chip555 --dev dev bajar-placas`). Igual que eval_revision: las del
examen no se miran al ajustar (--grupo examen solo muestra los totales).

  python dev/eval_ruteo.py                 # práctica
  python dev/eval_ruteo.py --grupo ambos --kicad
"""
import argparse
import math
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Agent"))

from core.ruteo import escribir, modelo, rutear, verificar  # noqa: E402

TIPOS = ("segment", "arc", "via")


def bloques_de_nivel_uno(texto: str):
    """(inicio, fin, nombre) de cada bloque hijo directo de (kicad_pcb ...), respetando los textos entre comillas."""
    nivel, i, n = 0, 0, len(texto)
    inicio = None
    en_texto = False
    while i < n:
        c = texto[i]
        if en_texto:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                en_texto = False
        elif c == '"':
            en_texto = True
        elif c == "(":
            nivel += 1
            if nivel == 2:
                inicio = i
        elif c == ")":
            if nivel == 2 and inicio is not None:
                j = inicio + 1
                while j < n and texto[j] not in " \t\r\n()":
                    j += 1
                yield inicio, i + 1, texto[inicio + 1:j]
                inicio = None
            nivel -= 1
        i += 1


def quitar_pistas(texto: str, redes: set, numeradas: dict) -> str:
    """Saca del texto las pistas, arcos y vías de esas redes (lo demás queda byte por byte)."""
    claves = set()
    for r in redes:
        claves.add(f'(net "{r}")')
        if r in numeradas:
            claves.add(f"(net {numeradas[r]})")
    partes, ultimo = [], 0
    for a, b, nombre in bloques_de_nivel_uno(texto):
        if nombre not in TIPOS:
            continue
        bloque = texto[a:b]
        compacto = " ".join(bloque.split())
        if any(k in compacto for k in claves):
            k = a
            while k > ultimo and texto[k - 1] in " \t":
                k -= 1
            if k > ultimo and texto[k - 1] == "\n":
                k -= 1
                if k > ultimo and texto[k - 1] == "\r":
                    k -= 1
            partes.append(texto[ultimo:k])
            ultimo = b
    partes.append(texto[ultimo:])
    return "".join(partes)


def redes_a_quitar(placa, max_pads: int) -> set:
    zonas = set(placa.zonas_redes)
    pads = Counter(i.red for i in placa.items if i.tipo == "pad" and i.red)
    return {r for r, n in pads.items() if r not in zonas and 2 <= n <= max_pads}


def examen() -> set:
    f = ROOT / "evals" / "examen.txt"
    if not f.exists():
        return set()
    return {ln.strip() for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")}


def placas_de_lista():
    """[(ruta, de_examen, grupo)]: grupo es la primera columna de placas.txt ("ia" = hechas por una IA)."""
    ex = examen()
    out = []
    for linea in (ROOT / "evals" / "placas.txt").read_text(encoding="utf-8").splitlines():
        if not linea.strip() or linea.startswith("#"):
            continue
        partes = linea.split(None, 2)
        if len(partes) < 3:
            continue
        grupo, repo, ruta = partes
        placa = ROOT / "evals" / "placas" / repo.replace("/", "_") / ruta.strip()
        if placa.exists():
            out.append((placa, repo in ex, grupo))
    return out


def evaluar_placa(ruta: Path, max_pads: int, paso: float, kicad: bool, carpeta: Path | None, costos=None,
                  tiempo_max=None):
    placa = modelo.leer(ruta)
    if len(placa.capas) > 4:
        return None
    quitar = redes_a_quitar(placa, max_pads)
    if not quitar:
        return None
    humano = [i for i in placa.items if i.tipo in ("pista", "arco", "via") and i.red in quitar]
    largo_humano = sum(math.dist(i.forma.a, i.forma.b) for i in humano if i.tipo != "via")
    vias_humano = sum(1 for i in humano if i.tipo == "via")
    if kicad and carpeta:
        destino = carpeta / ruta.parent.name
        destino.mkdir(parents=True, exist_ok=True)
        with open(ruta, encoding="utf-8", newline="") as f:
            texto = f.read()
        base = destino / ruta.name
        with open(base, "w", encoding="utf-8", newline="") as f:
            f.write(quitar_pistas(texto, quitar, placa.nets_numeradas))
        if ruta.with_suffix(".kicad_pro").exists():
            shutil.copyfile(ruta.with_suffix(".kicad_pro"), base.with_suffix(".kicad_pro"))
        placa = modelo.leer(base)
    else:
        placa.items = [i for i in placa.items if not (i.tipo in ("pista", "arco", "via") and i.red in quitar)]
        placa.invalidar()
    t = time.time()
    r = rutear.rutear(placa, redes=sorted(quitar), paso=paso, costos=costos, tiempo_max=tiempo_max)
    segundos = time.time() - t
    # verificación independiente de todo lo nuevo contra la placa final
    viejos = [i for i in placa.items if all(i is not n for n in r.nuevos)]
    problemas = 0
    indice = verificar.Indice(viejos)
    for n in r.nuevos:
        problemas += len(verificar.problemas([n], placa, indice))
        indice.agregar(n)
    drc = ""
    if kicad and carpeta and r.nuevos:
        from core.ruteo.cli import comparar_drc
        copia = escribir.escribir_copia(placa, r.nuevos)
        drc = comparar_drc(placa.ruta, copia)
    return {"placa": ruta.name, "pedidas": r.pedidas, "ruteadas": r.pedidas - len(r.fallidas),
            "arrancadas": r.arrancadas,
            "problemas": problemas, "vias": len(r.vias), "vias_humano": vias_humano,
            "largo": sum(math.dist(n.forma.a, n.forma.b) for n in r.pistas), "largo_humano": largo_humano,
            "segundos": segundos, "drc": drc}


def fila(f):
    print(f"  {f['placa'][:34]:34} {f['ruteadas']:4}/{f['pedidas']:<4} vías {f['vias']:3} (original "
          f"{f['vias_humano']:3}) largo {f['largo']:6.0f}/{f['largo_humano']:<6.0f} mm "
          f"arrancó {f['arrancadas']:3}  probl {f['problemas']}  {f['segundos']:5.1f} s", flush=True)
    if f["drc"]:
        print("      " + f["drc"], flush=True)


def informar(nombre, filas, mostrar_placas=True):
    if not filas:
        print(f"{nombre}: sin placas")
        return
    ped, rut = sum(f["pedidas"] for f in filas), sum(f["ruteadas"] for f in filas)
    print(f"RESULTADO {nombre}: {len(filas)} placas · completó {100 * rut / max(ped, 1):.1f}% ({rut}/{ped}) · "
          f"problemas de separación {sum(f['problemas'] for f in filas)} · vías {sum(f['vias'] for f in filas)} "
          f"(original {sum(f['vias_humano'] for f in filas)}) · {sum(f['segundos'] for f in filas):.0f} s")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("placas", nargs="*")
    ap.add_argument("--max-pads", type=int, default=6)
    ap.add_argument("--paso", type=float, default=rutear.PASO)
    ap.add_argument("--grupo", choices=("practica", "examen", "ambos"), default="practica")
    ap.add_argument("--kicad", action="store_true", help="escribir las copias y correr el DRC de kicad-cli")
    ap.add_argument("--costo-via", type=float, default=None, help="probar otro costo de vía (en celdas)")
    ap.add_argument("--parte", default="1/1", help="repartir entre procesos: 1/2 y 2/2 corren cada una la mitad")
    ap.add_argument("--max-segundos", type=float, default=180, help="tiempo máximo por placa (lo que no llega "
                                                                     "cuenta como no ruteado)")
    a = ap.parse_args()
    lista = [(Path(p), False, "") for p in a.placas] or placas_de_lista()
    k, n = (int(x) for x in a.parte.split("/"))
    lista = lista[k - 1::n]
    if not lista:
        sys.exit("No hay placas: bajalas con `chip555 --dev dev bajar-placas`.")
    carpeta = ROOT / "evals" / "resultados" / "ruteo" if a.kicad else None
    from core.ruteo.busqueda import Costos
    costos = Costos(via=a.costo_via) if a.costo_via is not None else None
    grupos = {"práctica, hechas por personas": [p for p, ex, g in lista if not ex and g != "ia"],
              "práctica, hechas por IA": [p for p, ex, g in lista if not ex and g == "ia"],
              "examen": [p for p, ex, _ in lista if ex]}
    for nombre, placas in grupos.items():
        es_examen = nombre == "examen"
        if (es_examen and a.grupo == "practica") or (not es_examen and a.grupo == "examen"):
            continue
        filas = []
        if not es_examen and placas:
            print(f"{nombre}: {len(placas)} placas", flush=True)
        for p in placas:
            try:
                f = evaluar_placa(p, a.max_pads, a.paso, a.kicad, carpeta, costos, a.max_segundos)
            except modelo.FormatoNoSoportado:
                continue
            if f:
                filas.append(f)
                if not es_examen:
                    fila(f)
        informar(nombre, filas, mostrar_placas=not es_examen)


if __name__ == "__main__":
    main()
