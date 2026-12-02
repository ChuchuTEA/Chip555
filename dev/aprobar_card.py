"""Revisión humana de cards: cada persona que la compara con el datasheet suma confianza.

    generada (IA) → revisada (1 persona) → verificada (2 personas distintas)

Uso:  python dev/aprobar_card.py                       lista las que esperan revisión y cuántas hay sin revisar
      python dev/aprobar_card.py ATMEGA328PB-AU        la aprueba con tu nombre (CHIP555_REVISOR, git o Windows)
      python dev/aprobar_card.py ATMEGA328PB-AU --revisor david
Antes de aprobar: abrí el JSON y el datasheet, y compará pinout, máximos absolutos y rango de operación.
"""
import datetime
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # dev/ → raíz del proyecto
sys.path.insert(0, str(ROOT / "Agent"))
from core.card_index import indexar_archivo  # noqa: E402
from core.card_schema import nivel_confianza, sumar_revisor  # noqa: E402
from core.cargador import AUTO_DIR, ESTADO_DB, REVISAR_DIR, _rel  # noqa: E402

CARDS_DIR = ROOT / "chip_cards"


def revisor_por_defecto() -> str:
    if os.environ.get("CHIP555_REVISOR"):
        return os.environ["CHIP555_REVISOR"]
    try:
        nombre = subprocess.run(["git", "config", "user.name"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
        if nombre:
            return nombre
    except OSError:
        pass
    return os.environ.get("USERNAME") or os.environ.get("USER") or "anónimo"


def todas() -> list[Path]:
    out = sorted(REVISAR_DIR.rglob("*.json")) if REVISAR_DIR.exists() else []
    return out + sorted(CARDS_DIR.rglob("*.json")) if CARDS_DIR.exists() else out


def main(argv) -> int:
    args = [a for a in argv if not a.startswith("--")]
    revisor = argv[argv.index("--revisor") + 1] if "--revisor" in argv else revisor_por_defecto()
    if "--revisor" in argv:
        args.remove(revisor)
    if not args:
        pendientes = sorted(REVISAR_DIR.rglob("*.json")) if REVISAR_DIR.exists() else []
        print(f"{len(pendientes)} cards esperando revisión (no se usan hasta aprobarlas):")
        for p in pendientes:
            print("  ", p.relative_to(ROOT))
        niveles = {}
        for p in CARDS_DIR.rglob("*.json") if CARDS_DIR.exists() else []:
            try:
                niveles.setdefault(nivel_confianza(json.loads(p.read_text(encoding="utf-8"))), []).append(p.stem)
            except (OSError, ValueError):
                continue
        print("En la base: " + " · ".join(f"{n}: {len(niveles.get(n, []))}" for n in ("generada", "revisada", "verificada")))
        if niveles.get("generada"):
            print("Sin revisar (las alertas que salen de estas se muestran como PROBABLE):",
                  ", ".join(sorted(niveles["generada"])[:30]) + (" ..." if len(niveles["generada"]) > 30 else ""))
        return 0
    objetivo = args[0].upper()
    for p in todas():
        if p.stem.upper() != objetivo:
            continue
        card = json.loads(p.read_text(encoding="utf-8"))
        antes = nivel_confianza(card)
        despues = sumar_revisor(card, revisor, datetime.date.today().isoformat())
        destino = p
        if REVISAR_DIR in p.resolve().parents:
            destino = AUTO_DIR / p.parent.name / p.name
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), destino)
        destino.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
        indexar_archivo(destino)
        if ESTADO_DB.exists():
            con = sqlite3.connect(ESTADO_DB)
            con.execute("UPDATE cola SET estado='hecha', ruta=?, error=? WHERE ruta LIKE ?",
                        (_rel(destino), f"aprobada por {revisor}", f"%{p.name}"))
            con.execute("UPDATE datasheets SET ruta=? WHERE ruta LIKE ?", (_rel(destino), f"%{p.name}"))
            con.commit()
            con.close()
        print(f"✓ {destino.relative_to(ROOT)}: {antes} → {despues} (revisor: {revisor})")
        return 0
    print(f"No encontré {objetivo} en chip_cards_revisar/ ni en chip_cards/")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
