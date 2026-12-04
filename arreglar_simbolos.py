"""Corrige tu librería de símbolos de KiCad contra los oficiales (tipos de pin; nombres con --nombres).

Uso:  chip555 arreglar MiLibreria.kicad_sym              muestra qué cambiaría (no toca nada)
      chip555 arreglar MiLibreria.kicad_sym --nombres    también corrige nombres de pin (ej. el MAX-M10S)
      chip555 arreglar MiLibreria.kicad_sym --aplicar    lo hace, dejando un respaldo al lado
Cierra el editor de símbolos de KiCad antes de aplicar, y después actualiza el esquemático
(Herramientas → Actualizar símbolos desde la librería).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Agent"))

from core.arreglar import aplicar, planear  # noqa: E402
from core.env import cargar_env  # noqa: E402
from core.simbolos import Indice  # noqa: E402


def main(argv) -> int:
    cargar_env()
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    ruta = Path(args[0])
    if ruta.suffix != ".kicad_sym" or not ruta.exists():
        print(f"Necesito un archivo .kicad_sym que exista: {ruta}")
        return 2
    oficial = Indice.oficial()
    if not len(oficial):
        print("No encontré las librerías oficiales de KiCad (KICAD8_SYMBOL_DIR en el .env).")
        return 2
    plan = planear(ruta, oficial, nombres="--nombres" in argv)
    por_simbolo = {}
    for c in plan.cambios:
        por_simbolo.setdefault((c.simbolo, c.oficial), []).append(c)
    for (s, o), cambios in sorted(por_simbolo.items()):
        print(f"\n{s}  (según {o})")
        for c in cambios:
            print(f"   pin {c.pin:>4}: {c.antes} → {c.despues}")
    for s, motivo in plan.salteados:
        print(f"\n{s}: no se toca, {motivo}")
    if not plan.cambios:
        print("\nNo hay nada para corregir.")
        return 0
    print(f"\n{len(plan.cambios)} cambios en {len(por_simbolo)} símbolos.")
    if "--aplicar" not in argv:
        print("Es una vista previa: no cambié nada. Para hacerlo: agrega --aplicar (deja un respaldo).")
        return 0
    respaldo = aplicar(ruta, plan)
    print(f"✓ Listo. Respaldo: {respaldo.name}. En KiCad: Herramientas → Actualizar símbolos desde la librería.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
