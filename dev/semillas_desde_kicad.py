"""Pone primero en la cola los chips que usás de verdad: lee tus esquemáticos de KiCad y los agrega a semillas.txt.

Uso:  python dev/semillas_desde_kicad.py "C:\\Users\\tomas\\Desktop\\Computadora de Vuelo" [otra carpeta ...]
      python dev/semillas_desde_kicad.py --dry-run <carpetas>     (muestra qué agregaría, sin tocar nada)
Ignora respaldos (.history, *-backups, carpetas con 'respaldo'), pasivos, conectores y LEDs.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # dev/ → raíz del proyecto
sys.path.insert(0, str(ROOT / "Agent"))

from core.kicad import _es_chip, numero_de_parte  # noqa: E402

_IGNORAR = re.compile(r"(?i)(\.history|-backups|respaldo|backup)")
_PROP = re.compile(r'\(property "([^"]+)" "([^"]*)"')
CABECERA = "# Desde tus proyectos de KiCad (semillas_desde_kicad.py)"


def chips_de(esquematico: Path) -> dict[str, list[str]]:
    texto = esquematico.read_text(encoding="utf-8", errors="replace")
    sin_libs = re.sub(r"\(lib_symbols.*?\n  \)", "", texto, flags=re.S)  # las definiciones no son componentes
    partes = {}
    for bloque in re.split(r"\(symbol\s*\(lib_id ", sin_libs)[1:]:
        lib_id = bloque.split('"')[1] if '"' in bloque else ""
        props = dict(_PROP.findall(bloque[:6000]))
        ref = props.get("Reference", "")
        mpn = next((props[k] for k in props if k.lower() in ("mpn", "manufacturer part number", "mfr part",
                                                             "part number")), "")
        comp = {"value": props.get("Value", ""), "mpn": mpn, "part": lib_id.split(":")[-1]}
        if ref.startswith("#") or not _es_chip(ref, comp):
            continue
        parte = mpn or numero_de_parte(comp["value"])
        partes.setdefault(parte, []).append(ref)
    return partes


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    todas = {}
    for carpeta in args:
        for sch in sorted(Path(carpeta).rglob("*.kicad_sch")):
            if _IGNORAR.search(str(sch.relative_to(carpeta))):
                continue
            for parte, refs in chips_de(sch).items():
                todas.setdefault(parte, set()).update(refs)
    semillas = ROOT / "semillas.txt"
    texto = semillas.read_text(encoding="utf-8") if semillas.exists() else ""
    ya = {l.split("|")[-1].strip().upper() for l in texto.splitlines() if l.strip() and not l.startswith("#")}
    nuevas = sorted(p for p in todas if p.upper() not in ya)
    print(f"{len(todas)} números de parte en tus esquemáticos, {len(nuevas)} nuevos para semillas.txt")
    for p in nuevas:
        print(f"  + {p:24} ({', '.join(sorted(todas[p]))})")
    if "--dry-run" in sys.argv or not nuevas:
        return
    bloque = "\n".join(f"0 | {p}" for p in nuevas) + "\n"
    if CABECERA in texto:
        texto = texto.replace(CABECERA + "\n", CABECERA + "\n" + bloque, 1)
    else:
        corte = texto.find("\n# ", texto.find("\n") + 1)  # después del encabezado de instrucciones
        corte = len(texto) if corte < 0 else corte + 1
        texto = texto[:corte] + CABECERA + "\n" + bloque + texto[corte:]
    semillas.write_text(texto, encoding="utf-8")
    print("→ semillas.txt actualizado (prioridad 0). Corré el cargador y van primero.")


if __name__ == "__main__":
    main()
