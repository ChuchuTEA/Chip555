"""Chequeo antes de un release: lo que no se puede olvidar el día del lanzamiento.

Uso:  python dev/chequeo_lanzamiento.py            (sale con 1 si algo falla)

- tests y check_arch pasan, y el número de tests del README es el real;
- VERSION tiene su sección en CHANGELOG.md;
- las cifras del README (inglés y español) son las del informe de validación;
- están los archivos de comunidad y licencias;
- git no sigue ningún archivo prohibido (.env, config.json, bases, PDFs de datasheets, semillas personales) ni
  textos con forma de clave o token.
El benchmark (dev/eval_revision.py) se corre aparte: tarda y necesita las placas bajadas.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CIFRAS = {"placas": "109", "detectados": ("98.4%", "98,4 %"), "alarmas": ("0.07", "0,07"), "reales": "6"}
OBLIGATORIOS = ["LICENSE", "LICENSING.md", "README.md", "README.es.md", "CHANGELOG.md", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md",
                "SECURITY.md", "docs/THIRD_PARTY.md", "docs/MCP.md", "docs/Chip555_Validation_Report.pdf",
                ".github/pull_request_template.md"]
PROHIBIDOS = re.compile(r"(^|/)(\.env|config\.json|semillas\.txt)$|\.(db|sqlite)$|^datasheets/.+\.pdf$|^logs/")
PDF_PERMITIDOS = {"docs/Chip555_Validation_Report.pdf", "tests/fixtures/gps_inventado.pdf",
                  "tests/fixtures/xldo_datasheet.pdf"}
SECRETOS = re.compile(r"xox[abpr]-[0-9A-Za-z-]{10,}|AIza[0-9A-Za-z_-]{30,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}"
                      r"|github_pat_[A-Za-z0-9_]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY")


def correr(cmd) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")


def chequeos():
    r = correr([sys.executable, "-m", "pytest", "-q", "tests"])
    m = re.search(r"(\d+) passed", r.stdout)
    yield "tests pasan", r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    if m:  # los salteados (por ejemplo, sin el SDK de MCP instalado) también cuentan como tests del repo
        saltados = re.search(r"(\d+) skipped", r.stdout)
        n = str(int(m.group(1)) + (int(saltados.group(1)) if saltados else 0))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        yield f"el README dice {n} tests", f"runs {n} tests" in readme, "actualizá el número en README.md"
    r = correr([sys.executable, "check_arch.py"])
    yield "check_arch pasa", r.returncode == 0, r.stdout.strip()[-300:]

    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8") if (ROOT / "CHANGELOG.md").exists() else ""
    base = version.split("-")[0]  # 1.0.0-rc1 usa la sección de 1.0.0
    yield f"CHANGELOG tiene {version}", re.search(rf"^## \[?{re.escape(base)}\]?", changelog, re.M) is not None, \
        "agregá la sección o subí VERSION"

    for nombre in ("README.md", "README.es.md"):
        texto = (ROOT / nombre).read_text(encoding="utf-8") if (ROOT / nombre).exists() else ""
        faltan = [k for k, v in CIFRAS.items() if not any(x in texto for x in (v if isinstance(v, tuple) else (v,)))]
        yield f"cifras del informe en {nombre}", not faltan, f"no encuentro: {', '.join(faltan)}"

    faltan = [f for f in OBLIGATORIOS if not (ROOT / f).exists()]
    yield "archivos de comunidad y licencias", not faltan, ", ".join(faltan)

    seguidos = correr(["git", "ls-files"]).stdout.splitlines()
    malos = [f for f in seguidos if PROHIBIDOS.search(f) or (f.endswith(".pdf") and f not in PDF_PERMITIDOS)]
    yield "git no sigue archivos prohibidos", not malos, ", ".join(malos[:10])

    r = correr(["git", "grep", "-nIE", SECRETOS.pattern])
    yield "sin claves ni tokens en el árbol", not r.stdout.strip(), r.stdout.strip()[:300]


def main() -> int:
    mal = 0
    for nombre, ok, detalle in chequeos():
        print(("✓ " if ok else "✗ ") + nombre + ("" if ok else f"  → {detalle}"))
        mal += not ok
    print("\nListo para el release." if not mal else f"\n{mal} cosa(s) para arreglar antes del release.")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
