"""Separa las placas de evals/placas.txt en práctica y examen, una sola vez y con semilla fija.

Práctica: con esas se ajustan las reglas. Examen: no se miran al ajustar; se miden antes de cada release y el
informe publica las dos cifras. Si el examen da bastante peor que la práctica, las reglas se están ajustando de más
a las placas conocidas.

Uso:  python dev/separar_examen.py     (escribe evals/examen.txt; si ya existe no lo toca: el examen no se re-sortea)
"""
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEMILLA = "chip555-examen-2026-12-05"
PROPORCION = 0.3


def main():
    destino = ROOT / "evals" / "examen.txt"
    if destino.exists() and "--forzar" not in sys.argv:
        sys.exit(f"{destino} ya existe: el examen no se vuelve a sortear (usa --forzar solo si sabes por qué).")
    por_grupo = defaultdict(list)
    for linea in (ROOT / "evals" / "placas.txt").read_text(encoding="utf-8").splitlines():
        if linea.strip() and not linea.startswith("#"):
            grupo, repo, _ = linea.split(None, 2)
            por_grupo[grupo.split("-")[0].rstrip("0123456789")].append(repo)
    rnd = random.Random(SEMILLA)
    examen = []
    for grupo, repos in sorted(por_grupo.items()):  # por grupo, así el examen tiene de todo un poco
        repos = sorted(set(repos))
        examen += rnd.sample(repos, round(len(repos) * PROPORCION))
    destino.write_text(f"# Placas de examen (semilla {SEMILLA}). No mirarlas al ajustar reglas.\n"
                       + "\n".join(sorted(examen)) + "\n", encoding="utf-8")
    print(f"{len(examen)} placas de examen → {destino}")


if __name__ == "__main__":
    main()
