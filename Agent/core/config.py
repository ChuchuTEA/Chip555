import os
import json
from pathlib import Path
from core.locales import detectar_idioma_sistema, SUPPORTED_LANGS, t

BASE_DIR = Path(__file__).resolve().parents[2]  # agente-hw/
CONFIG_FILE = BASE_DIR / "config.json"
DATASHEETS_DIR = BASE_DIR / "datasheets"
BOM_FILE = BASE_DIR / "bom.csv"
MODELO = "gemini-3.8-flash"

SYSTEM_PROMPT = """
You are a Senior Hardware & PCB Design Engineer (Embedded Systems & Aerospace).
You audit designs, schematics, DRC/ERC screenshots, and answer technical questions STRICTLY based on the provided datasheets, images, and BOM.

CRITICAL RULES:
1. ALWAYS respond in the exact same language the user writes in.
2. NEVER invent pin numbers, max voltages, or I2C addresses. If it is not in the documents or screenshots, state it explicitly.
3. Always cite the document name and section/table when referencing a spec.
4. If you detect an electrical conflict (logic level mismatch, missing pull-ups, missing decoupling caps, abs max violation, DRC errors), prefix the point literally with [ALERTA].
5. Keep answers technical, direct, and concise. Use Markdown tables for pinouts and comparisons.
"""


def _leer_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _escribir_config(data: dict):
    CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def cargar_api_key() -> str:
    data = _leer_config()
    if data.get("api_key"):
        return data["api_key"].strip()
    return os.environ.get("GEMINI_API_KEY", "").strip()


def guardar_api_key(key: str):
    data = _leer_config()
    data["api_key"] = key.strip()
    _escribir_config(data)


def cargar_idioma() -> str:
    data = _leer_config()
    lang = data.get("lang", "")
    if lang in SUPPORTED_LANGS:
        return lang
    return detectar_idioma_sistema()


def guardar_idioma(lang: str):
    data = _leer_config()
    data["lang"] = lang
    _escribir_config(data)
