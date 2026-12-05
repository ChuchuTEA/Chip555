"""Arma el paquete de Chip555 para el Plugin and Content Manager (PCM) de KiCad: dist/chip555-pcm-<versión>.zip

El paquete es autocontenido (trae Agent/core y el pack básico de cards): quien lo instala desde KiCad no necesita
clonar nada. Se valida contra el schema oficial del PCM si está jsonschema + kicad-python.

Uso:  python dev/empaquetar_pcm.py
Para publicarlo en el repositorio oficial de KiCad: subir el zip a un Release de GitHub y abrir un merge request en
gitlab.com/kicad/addons/metadata con el metadata.json + download_url/sha256/tamaños (los imprime este script).
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IDENT = "com.github.chuchutea.chip555"


def metadata(version: str) -> dict:
    return {
        "$schema": "https://go.kicad.org/pcm/schemas/v1",
        "name": "Chip555 - design review",
        "description": "Checks your board before fabrication: reversed diodes, floating reset and power pins, "
                       "missing pull-ups and decoupling, symbols against the official KiCad library.",
        "description_full": "Chip555 reviews the board open in the PCB editor and lists wiring mistakes that make "
                            "a board fail: reset/boot and power pins left floating or crossed, reversed diodes, "
                            "I2C without pull-ups, missing decoupling, USB-C CC wiring, regulator feedback dividers, "
                            "labels that go nowhere, and your symbols against the official KiCad ones, pin by pin. "
                            "Each finding says whether it is confirmed or likely and what to do; click it to select "
                            "the part. It runs offline and the review uses no AI.\n\n"
                            "Measured on 122 open-source boards: 97-98% of seeded errors found, under 0.1 confirmed "
                            "false alarms per board. Validation report: https://github.com/ChuchuTEA/Chip555",
        "identifier": IDENT,
        "type": "plugin",
        "author": {"name": "Tomás Arancibia",
                   "contact": {"web": "https://github.com/ChuchuTEA/Chip555"}},
        "license": "GPL-3.0",
        "resources": {"homepage": "https://github.com/ChuchuTEA/Chip555"},
        "tags": ["review", "erc", "schematic", "datasheet"],
        "keep_on_update": ["^plugins/chip_cards/auto/", "^plugins/cards_index\\.db$", "^plugins/datasheets/"],
        # el PCM solo acepta números (1.0.0); un candidato 1.0.0-rc1 va como 1.0.0 en estado "testing"
        "versions": [{"version": version.split("-")[0], "status": "testing" if "-" in version else "stable", "kicad_version": "7.0", "kicad_version_max": "10.99",
                      "runtime": "swig"}],
    }


def armar(destino: Path | None = None) -> Path:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    destino = destino or ROOT / "dist" / f"chip555-pcm-{version}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    meta = metadata(version)
    archivos = [(p, Path("plugins") / p.name) for p in (ROOT / "kicad_plugin" / "chip555_clasico").iterdir()
                if p.is_file() and p.name not in ("chip555_home.txt", "ultimo_error.txt")]
    for carpeta in ("Agent/core", "chip_cards/pack-basics"):
        archivos += [(p, Path("plugins") / p.relative_to(ROOT)) for p in sorted((ROOT / carpeta).rglob("*"))
                     if p.is_file() and "__pycache__" not in p.parts]
    archivos.append((ROOT / "kicad_plugin" / "chip555" / "icono@2x.png", Path("resources") / "icon.png"))
    archivos += [(ROOT / "LICENSE", Path("plugins") / "LICENSE"),  # la GPL viaja con el código
                 (ROOT / "LICENSING.md", Path("plugins") / "LICENSING.md")]
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("metadata.json", json.dumps(meta, indent=2, ensure_ascii=False))
        for origen, dentro in archivos:
            z.write(origen, dentro.as_posix())
    return destino


def validar(meta: dict) -> str:
    try:
        import importlib.resources as ir
        import jsonschema
        import kipy.packaging.schemas as esquemas
        esquema = json.loads((ir.files(esquemas) / "pcm.v1.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(meta, esquema)
        return "válido contra el schema oficial del PCM"
    except ImportError:
        return "sin validar (pip install jsonschema kicad-python)"


def main():
    zipf = armar()
    datos = zipf.read_bytes()
    with zipfile.ZipFile(zipf) as z:
        meta = json.loads(z.read("metadata.json"))
        instalado = sum(i.file_size for i in z.infolist())
    print(f"✓ {zipf.relative_to(ROOT)}  ({len(datos) // 1024} KB) · metadata {validar(meta)}")
    print(f"  download_sha256: {hashlib.sha256(datos).hexdigest()}")
    print(f"  download_size: {len(datos)}  install_size: {instalado}")
    print("  Para probarlo: KiCad → Plugin and Content Manager → Instalar desde archivo…")


if __name__ == "__main__":
    sys.exit(main())
