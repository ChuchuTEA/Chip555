"""chip555 rutear: rutea lo que falta en una copia de tu placa. El original no se toca.

  chip555 rutear placa.kicad_pcb               rutea todo lo que falta → placa-chip555.kicad_pcb
  chip555 rutear placa.kicad_pcb --plan        solo muestra lo que falta conectar (el ratsnest)
  chip555 rutear placa.kicad_pcb --redes "SDA,SCL,LED*"     solo esas redes
  chip555 rutear placa.kicad_pcb --no-tocar "USB_D*,XTAL*"  esas las ruteás vos

También se puede escribir en chip555.toml, junto al proyecto:

  [ruteo]
  no_tocar = ["USB_D+", "USB_D-", "/RF/*"]
  solo     = []
  capas    = ["F.Cu", "B.Cu"]
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from core.ruteo import escribir, modelo, rutear


def _lista(texto: str) -> list[str]:
    return [p.strip() for p in (texto or "").split(",") if p.strip()]


def _drc(cli: str, pcb: Path) -> dict | None:
    """DRC de KiCad (8+) con las zonas rellenadas de nuevo. None si no se pudo."""
    with tempfile.TemporaryDirectory() as carpeta:
        salida = Path(carpeta) / "drc.json"
        for extra in (["--refill-zones"], []):
            try:
                subprocess.run([cli, "pcb", "drc", "--format", "json", "--severity-error", *extra, "-o", str(salida),
                                str(pcb)], capture_output=True, text=True, timeout=600)
                return json.loads(salida.read_text(encoding="utf-8"))
            except (OSError, ValueError, subprocess.TimeoutExpired):
                continue
    return None


def _contar(drc: dict) -> tuple[dict, int]:
    tipos = {}
    for v in drc.get("violations", []):
        if not v.get("excluded"):
            tipos[v.get("type", "?")] = tipos.get(v.get("type", "?"), 0) + 1
    return tipos, len(drc.get("unconnected_items", []))


def comparar_drc(original: Path, copia: Path) -> str:
    """Lo que el DRC de KiCad dice de la copia que no decía del original."""
    from core.kicad import buscar_kicad_cli
    cli = buscar_kicad_cli()
    if not cli:
        return "DRC de KiCad: no encontré kicad-cli (abrí la copia en KiCad y corré el DRC)."
    a, b = _drc(cli, original), _drc(cli, copia)
    if a is None or b is None:
        return "DRC de KiCad: no se pudo correr (hace falta KiCad 8 o posterior)."
    (ta, ua), (tb, ub) = _contar(a), _contar(b)
    nuevos = {t: n - ta.get(t, 0) for t, n in tb.items() if n > ta.get(t, 0)}
    linea = f"DRC de KiCad (zonas rellenadas de nuevo): sin conectar {ua} → {ub}; "
    if not nuevos:
        return linea + "ningún error nuevo."
    return linea + "errores NUEVOS: " + ", ".join(f"{t} ×{n}" for t, n in sorted(nuevos.items())) + \
        ". Revisalos antes de usar la copia (y contame: es un error de Chip555)."


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="chip555 rutear", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("placa", help=".kicad_pcb o .kicad_pro")
    ap.add_argument("--plan", action="store_true", help="solo mostrar lo que falta conectar")
    ap.add_argument("--redes", default="", help="solo estas redes (separadas por coma, valen *)")
    ap.add_argument("--no-tocar", default="", help="estas redes nunca (separadas por coma, valen *)")
    ap.add_argument("--capas", default="", help="capas de ruteo (por defecto F.Cu,B.Cu)")
    ap.add_argument("--paso", type=float, default=rutear.PASO, help="tamaño de celda en mm (más chico = más fino y "
                                                                     "más lento; por defecto 0.1)")
    ap.add_argument("--salida", default="", help="archivo de salida (por defecto <placa>-chip555.kicad_pcb)")
    ap.add_argument("--sin-drc", action="store_true", help="no correr el DRC de KiCad al final")
    a = ap.parse_args(argv)

    ruta = Path(a.placa)
    if ruta.suffix == ".kicad_pro":
        ruta = ruta.with_suffix(".kicad_pcb")
    if not ruta.is_file():
        print(f"No encuentro {ruta}")
        return 2
    try:
        placa = modelo.leer(ruta)
    except modelo.FormatoNoSoportado as e:
        print(e)
        return 2
    from core import intencion
    try:
        intento = intencion.leer(ruta.parent)
    except ValueError as e:
        print(e)
        return 2
    cfg = (intento.ruteo if intento else {}) or {}
    no_tocar = _lista(a.no_tocar) + [str(x) for x in cfg.get("no_tocar", [])]
    redes = _lista(a.redes) or [str(x) for x in cfg.get("solo", [])]
    capas = _lista(a.capas) or [str(x) for x in cfg.get("capas", [])] or None

    faltan = placa.ratsnest()
    if a.plan or not faltan:
        if not faltan:
            print(f"{ruta.name}: no falta conectar nada.")
            return 0
        print(f"{ruta.name}: faltan {len(faltan)} conexiones en {len({c.red for c in faltan})} redes.")
        for c in sorted(faltan, key=lambda c: (c.red, c.largo)):
            print(f"  {c.red}: ({c.desde[0]:.2f}, {c.desde[1]:.2f}) → ({c.hasta[0]:.2f}, {c.hasta[1]:.2f}) mm, "
                  f"{c.largo:.1f} mm")
        return 0

    def progreso(hechas, total, c):
        print(f"\r  ruteando {hechas}/{total} ({c.red[:30]})" + " " * 20, end="", flush=True)

    r = rutear.rutear(placa, redes=redes or None, no_tocar=no_tocar, capas=capas, paso=a.paso,
                      progreso=progreso if sys.stdout.isatty() else None)
    if sys.stdout.isatty():
        print("\r" + " " * 70 + "\r", end="")
    print(r.resumen())
    if not r.nuevos:
        print("No escribí nada: no hubo rutas nuevas.")
        return 1 if r.fallidas else 0
    salida = escribir.escribir_copia(placa, r.nuevos, Path(a.salida) if a.salida else None)
    print(f"\nCopia: {salida}\nTu placa original no se tocó. Todo lo nuevo está en el grupo "
          f"\"{escribir.GRUPO}\": en KiCad lo seleccionás o lo borrás de una vez.\n"
          "Abrí la copia, apretá B para rellenar las zonas y corré el DRC.")
    if not a.sin_drc:
        print(comparar_drc(ruta, salida))
    return 0 if not r.fallidas else 1


if __name__ == "__main__":
    sys.exit(main())
