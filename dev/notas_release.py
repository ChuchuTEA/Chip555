"""Imprime las notas del Release de una versión, sacadas de CHANGELOG.md.  Uso: python dev/notas_release.py v1.0.0"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def notas(version: str, changelog: str) -> str:
    version = version.lstrip("v")
    m = None
    for v in (version, version.split("-")[0]):  # un candidato (1.0.0-rc1) usa la sección de su versión (1.0.0)
        m = m or re.search(rf"^## \[?{re.escape(v)}\]?.*?$(.*?)(?=^## |\Z)", changelog, re.M | re.S)
    if not m:
        raise SystemExit(f"CHANGELOG.md no tiene una sección para {version}")
    previa = "> **Release candidate**: for testing before the final release.\n\n" if "-" in version else ""
    return previa + m.group(1).strip() + (
        "\n\n---\n**Install (Windows):** download `Chip555-instalador-" + version + ".exe` and run it.  \n"
        "**KiCad Plugin and Content Manager:** `chip555-pcm-" + version + ".zip` → *Install from file*.  \n"
        "**What it is measured against:** `Chip555_Validation_Report.pdf`.\n")


if __name__ == "__main__":
    print(notas(sys.argv[1], (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")))
