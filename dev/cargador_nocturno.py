"""Cargador nocturno de Chip Cards (CHIP-555).

Uso:
  python dev/cargador_nocturno.py --estado            ← qué proveedores están activos y cómo va la cola
  python dev/cargador_nocturno.py --dry-run           ← prueba tus API keys: busca y muestra, no guarda nada
  python dev/cargador_nocturno.py --max 5             ← prueba corta: genera 5 cards
  python dev/cargador_nocturno.py --horas 6           ← corrida nocturna (lo que lanza cargador_nocturno.bat)

Opciones: --solo-buscar · --solo-procesar · --proveedores digikey,mouser · --refrescar
Configuración (.env): keys de cada distribuidor (ver .env.example), LLM_MODE, CARGADOR_CTX, CARGADOR_MAX_CHARS.
"""
import argparse
import csv
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # dev/ → raíz del proyecto
sys.path.insert(0, str(ROOT / "Agent"))

from core.env import cargar_env

cargar_env()

from core import cargador
from core.card_index import total_cards
from core.llm import modo_actual
from core.proveedores import instanciar

LOGS = ROOT / "logs"


def logger():
    LOGS.mkdir(exist_ok=True)
    archivo = LOGS / f"cargador_{datetime.now():%Y-%m-%d}.log"

    def log(msg: str):
        linea = f"[{datetime.now():%H:%M:%S}] {msg}"
        print(linea, flush=True)
        with open(archivo, "a", encoding="utf-8") as f:
            f.write(linea + "\n")
    return log


def consultas_iniciales() -> list[tuple[int, str]]:
    consultas = []
    bom = ROOT / "bom.csv"
    if bom.exists():
        with open(bom, encoding="utf-8", errors="ignore", newline="") as f:
            for fila in csv.DictReader(f):
                for col, val in fila.items():
                    if col and val and any(k in col.lower() for k in ("mpn", "part", "manufacturer p", "value")):
                        val = val.strip()
                        if val and any(ch.isdigit() for ch in val) and any(ch.isalpha() for ch in val):
                            consultas.append((0, val))
    sem = ROOT / "semillas.txt"
    if not sem.exists():  # la lista propia no está en git: sin ella, el ejemplo
        sem = ROOT / "semillas.ejemplo.txt"
    if sem.exists():
        for linea in sem.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if not linea or linea.startswith("#"):
                continue
            if "|" in linea:
                p, texto = linea.split("|", 1)
                consultas.append((int(p.strip() or 5), texto.strip()))
            else:
                consultas.append((5, linea))
    vistos, salida = set(), []
    for p, t in sorted(consultas):
        if t.lower() not in vistos:
            vistos.add(t.lower())
            salida.append((p, t))
    return salida


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--horas", type=float, default=0, help="tiempo máximo total (0 = sin límite)")
    ap.add_argument("--max", type=int, default=0, help="máximo de cards a generar (0 = sin límite)")
    ap.add_argument("--dry-run", action="store_true", help="solo buscar y mostrar, sin guardar")
    ap.add_argument("--solo-buscar", action="store_true")
    ap.add_argument("--solo-procesar", action="store_true")
    ap.add_argument("--refrescar", action="store_true", help="volver a buscar consultas ya hechas")
    ap.add_argument("--proveedores", default="", help="ej: digikey,mouser (por defecto: todos los activos)")
    ap.add_argument("--estado", action="store_true")
    a = ap.parse_args()

    log = logger()
    todos = instanciar()
    elegidos = {x.strip().lower() for x in a.proveedores.split(",") if x.strip()}
    activos = [p for p in todos if p.activo() and (not elegidos or p.nombre in elegidos)]

    if a.estado or not activos:
        print("Proveedores:")
        for p in todos:
            marca = "✓ activo  " if p.activo() else "· sin key "
            print(f"  {marca} {p.nombre:8} → {', '.join(p.env_vars):40} {'' if p.activo() else p.como_obtener}")
        r = cargador.resumen()
        print(f"\nÍndice: {total_cards()} cards · Cola: {r['cola'] or 'vacía'} · Consultas hoy: {r['uso_hoy'] or 0}")
        print(f"Modelo: LLM_MODE={modo_actual()}")
        if not activos:
            print("\nNingún proveedor activo: poné al menos una key en el .env (ver .env.example).")
        return

    hasta = time.time() + a.horas * 3600 if a.horas else None
    log(f"=== Cargador · {', '.join(p.nombre for p in activos)} · LLM_MODE={modo_actual()} · "
        f"índice {total_cards()} cards ===")

    if not a.solo_procesar:
        consultas = consultas_iniciales()
        # la búsqueda usa como mucho el 15% del tiempo: el resto es para generar cards
        hasta_busqueda = time.time() + a.horas * 3600 * 0.15 if a.horas else None
        log(f"1) Buscando {len(consultas)} consultas en distribuidores...")
        t = cargador.llenar_cola(activos, consultas, log, refrescar=a.refrescar, dry_run=a.dry_run,
                                 hasta=hasta_busqueda)
        log(f"   → {t}")
    if a.dry_run or a.solo_buscar:
        log(f"Cola: {cargador.resumen()['cola']}")
        return

    log("2) Generando Chip Cards...")
    from core.modo_juego import mantener_despierta
    if mantener_despierta(True):
        log("   Windows no se va a suspender mientras genero (la pantalla sí puede apagarse)")
    try:
        r = cargador.procesar_cola(log, max_cards=a.max, hasta=hasta,
                                   max_chars=int(os.environ.get("CARGADOR_MAX_CHARS", 20000)),
                                   num_ctx=int(os.environ.get("CARGADOR_CTX", 12288)))
    finally:
        mantener_despierta(False)
    res = cargador.resumen()
    log(f"=== Fin: {r['hechas']} cards nuevas, {r['variantes']} variantes sumadas, {r['fallos']} fallos, {r['descartadas']} descartadas · índice {total_cards()} · cola {res['cola']} ===")


if __name__ == "__main__":
    main()
