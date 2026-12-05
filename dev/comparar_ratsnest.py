"""Criterio del capítulo 9.1: el ratsnest que calcula Chip555 tiene que coincidir con el de KiCad.

Para cada placa de práctica de evals/placas.txt (KiCad 6+) compara dos casos:
1. la placa como está (ruteada a mano: casi siempre 0 conexiones pendientes),
2. la misma placa sin las pistas de las redes chicas (escrita en evals/resultados/ratsnest/),
contando las conexiones que faltan según Chip555 y según el DRC de kicad-cli (unconnected_items). Necesita KiCad 8+.

  python dev/comparar_ratsnest.py
"""
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Agent"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.ruteo import modelo  # noqa: E402
from eval_ruteo import placas_de_lista, quitar_pistas, redes_a_quitar  # noqa: E402


def sin_conectar_kicad(cli: str, pcb: Path) -> int | None:
    import json
    import subprocess
    with tempfile.TemporaryDirectory() as carpeta:
        salida = Path(carpeta) / "drc.json"
        try:
            subprocess.run([cli, "pcb", "drc", "--format", "json", "-o", str(salida), str(pcb)],
                           capture_output=True, text=True, timeout=600)
            return len(json.loads(salida.read_text(encoding="utf-8")).get("unconnected_items", []))
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None


def main():
    from core.kicad import buscar_kicad_cli
    cli = buscar_kicad_cli()
    if not cli:
        sys.exit("Hace falta kicad-cli (KiCad 8 o posterior).")
    carpeta = ROOT / "evals" / "resultados" / "ratsnest"
    carpeta.mkdir(parents=True, exist_ok=True)
    iguales = total = 0
    for ruta, de_examen, _ in placas_de_lista():
        if de_examen:
            continue
        try:
            placa = modelo.leer(ruta)
        except modelo.FormatoNoSoportado:
            continue
        casos = [("completa", ruta)]
        quitar = redes_a_quitar(placa, 6)
        if quitar:
            with open(ruta, encoding="utf-8", newline="") as f:
                texto = f.read()
            sin = carpeta / f"{ruta.stem}-sin-pistas.kicad_pcb"
            with open(sin, "w", encoding="utf-8", newline="") as f:
                f.write(quitar_pistas(texto, quitar, placa.nets_numeradas))
            if ruta.with_suffix(".kicad_pro").exists():
                shutil.copyfile(ruta.with_suffix(".kicad_pro"), sin.with_suffix(".kicad_pro"))
            casos.append(("sin pistas", sin))
        for nombre, pcb in casos:
            nuestro = len(modelo.leer(pcb).ratsnest())
            suyo = sin_conectar_kicad(cli, pcb)
            if suyo is None:
                print(f"  {ruta.name[:36]:36} {nombre:10} KiCad no pudo")
                continue
            total += 1
            iguales += nuestro == suyo
            print(f"  {ruta.name[:36]:36} {nombre:10} Chip555 {nuestro:4}  KiCad {suyo:4}  "
                  + ("✓" if nuestro == suyo else "✗"))
    print(f"RESULTADO: {iguales} de {total} casos iguales")


if __name__ == "__main__":
    main()
