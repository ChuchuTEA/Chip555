"""Baja las placas de evals/placas.txt a evals/placas/ (solo los archivos de KiCad del proyecto, clon parcial).
Necesita git. Cada línea: grupo  dueño/repo  ruta/al/archivo.kicad_pcb  (la ruta puede tener espacios)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESTINO = ROOT / "evals" / "placas"


def main():
    DESTINO.mkdir(parents=True, exist_ok=True)
    for linea in (ROOT / "evals" / "placas.txt").read_text(encoding="utf-8").splitlines():
        if not linea.strip() or linea.startswith("#"):
            continue
        grupo, repo, ruta = linea.split(None, 2)
        ruta = ruta.strip()
        carpeta_pcb = str(Path(ruta).parent).replace("\\", "/")
        base = "" if carpeta_pcb == "." else carpeta_pcb + "/"
        carpeta = DESTINO / repo.replace("/", "_")
        if not (carpeta / ruta).exists():
            subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout",
                            f"https://github.com/{repo}", str(carpeta)], check=False)
            # el PCB y el esquemático con todas sus hojas (para el lector propio de esquemáticos)
            subprocess.run(["git", "-C", str(carpeta), "sparse-checkout", "set", "--no-cone", f"/{ruta}",
                            f"/{base}*.kicad_sch", f"/{base}*.kicad_pro", f"/{base}**/*.kicad_sch"], check=False)
            subprocess.run(["git", "-C", str(carpeta), "checkout", "-q"], check=False)
        print(("✓ " if (carpeta / ruta).exists() else "✗ ") + f"{grupo:8} {repo}")


if __name__ == "__main__":
    sys.exit(main())
