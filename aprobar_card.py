"""Aprueba cards de chip_cards_revisar/: las pasa a chip_cards/auto/ y las indexa.

Uso:  python aprobar_card.py              (lista las pendientes de revisión)
      python aprobar_card.py ATMEGA328PB-AU   (la aprueba; antes abrila y compará con el datasheet)
"""
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Agent"))
from core.cargador import AUTO_DIR, ESTADO_DB, REVISAR_DIR, _rel
from core.card_index import indexar_archivo

pendientes = sorted(REVISAR_DIR.rglob("*.json")) if REVISAR_DIR.exists() else []
if len(sys.argv) < 2:
    print(f"{len(pendientes)} cards para revisar:")
    for p in pendientes:
        print("  ", p.relative_to(ROOT))
    sys.exit(0)
objetivo = sys.argv[1].upper()
for p in pendientes:
    if p.stem.upper() == objetivo:
        destino = AUTO_DIR / p.parent.name / p.name
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), destino)
        indexar_archivo(destino)
        con = sqlite3.connect(ESTADO_DB)
        con.execute("UPDATE cola SET estado='hecha', ruta=?, error='aprobada a mano' WHERE ruta LIKE ?",
                    (_rel(destino), f"%{p.name}"))
        con.execute("UPDATE datasheets SET ruta=? WHERE ruta LIKE ?", (_rel(destino), f"%{p.name}"))
        con.commit()
        print(f"✓ aprobada: {destino.relative_to(ROOT)} (indexada)")
        break
else:
    print(f"No encontré {objetivo} en chip_cards_revisar/")
