"""Baja las placas de evals/placas.txt a evals/placas/ (solo los .kicad_pcb, clon parcial). Necesita git."""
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
        grupo, repo, ruta = linea.split()
        carpeta = DESTINO / repo.replace("/", "_")
        if not (carpeta / ruta).exists():
            subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout",
                            f"https://github.com/{repo}", str(carpeta)], check=False)
            subprocess.run(["git", "-C", str(carpeta), "sparse-checkout", "set", "--no-cone", ruta], check=False)
            subprocess.run(["git", "-C", str(carpeta), "checkout", "-q"], check=False)
        print(("✓ " if (carpeta / ruta).exists() else "✗ ") + f"{grupo:8} {repo}")


if __name__ == "__main__":
    sys.exit(main())
