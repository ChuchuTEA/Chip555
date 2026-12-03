import re
import json
from pathlib import Path

CARDS_DIR = Path(__file__).resolve().parents[2] / "chip_cards"  # agente-hw/chip_cards

CARD_EXTRACT_PROMPT = """
Extract a strict JSON Chip Card for the component "{part}" using ONLY the loaded datasheets.
Return ONLY a valid JSON block (wrapped in ```json ... ```), with NO extra text before or after.
If a value is not in the datasheet, use null or []. Never invent specs.
Voltages are plain numbers in volts (e.g. 16, not "16 V"). Use these exact keys:
- abs_max_ratings.vcc_max_v: absolute maximum supply voltage (for regulators: maximum INPUT voltage).
- operating_conditions.vcc_min_v / vcc_max_v: recommended operating supply range (for regulators: input range).
Extra keys are allowed (e.g. "input_max_v", "notes"), but those three must always be present (null if absent).
"packages" is a plain list of package names (e.g. ["SOT-223", "TO-252"]), never objects.
"pinout" is ALWAYS a top-level list for the FIRST package: one entry per physical pin, pin names exactly as printed.
Keep "desc" short (max ~12 words) so the JSON stays compact. For parts with more than 16 pins use "desc": "" and
"type": "" in the pinout: listing EVERY pin is more important than describing them.

Use this exact structure:
{{
  "schema_version": "1.0",
  "part_number": "{part}",
  "manufacturer": "",
  "category": "",
  "packages": [],
  "verified": false,
  "source": {{
    "datasheet_rev": "",
    "url": ""
  }},
  "abs_max_ratings": {{ "vcc_max_v": null }},
  "operating_conditions": {{ "vcc_min_v": null, "vcc_max_v": null }},
  "interfaces": {{
    "i2c_addresses": [],
    "spi": false,
    "uart": false
  }},
  "decoupling_and_layout": [],
  "pinout": [
    {{ "pin": 1, "name": "", "type": "", "desc": "" }}
  ],
  "common_pitfalls": []
}}
"""


def cargar_chip_cards() -> tuple[str, list[str]]:
    """OBSOLETO para prompts (no escala): usar core.card_index.bloque_cards. Lee todos los .json de chip_cards/ en milisegundos y devuelve (bloque_texto, lista_nombres)."""
    CARDS_DIR.mkdir(exist_ok=True)
    nombres = []
    bloques = []

    for ruta in sorted(CARDS_DIR.rglob("*.json")):
        if ruta.name == "pack.json":
            continue
        try:
            data = json.loads(ruta.read_text(encoding="utf-8"))
            part = data.get("part_number", ruta.stem)
            estado = "VERIFIED" if data.get("verified") else "UNVERIFIED"
            nombres.append(f"{part}.json")
            bloques.append(f"### CHIP CARD: {part} [{estado}]\n```json\n{json.dumps(data, ensure_ascii=False)}\n```")
        except Exception:
            continue

    return ("\n\n".join(bloques), nombres)


def guardar_chip_card_desde_respuesta(part_number: str, respuesta_md: str) -> tuple[Path | None, str]:
    """Extrae el bloque JSON de la respuesta de la IA, lo valida y lo guarda en chip_cards/."""
    CARDS_DIR.mkdir(exist_ok=True)
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", respuesta_md, re.DOTALL)
    raw = match.group(1) if match else respuesta_md.strip()

    try:
        data = json.loads(raw)
    except Exception as e:
        return None, f"No se pudo parsear el JSON generado: {e}"

    nombre_limpio = re.sub(r"[^A-Za-z0-9._-]", "_", data.get("part_number") or part_number)
    destino = CARDS_DIR / f"{nombre_limpio}.json"
    destino.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    from core.card_index import marcar_sucio  # import tardío: card_index importa este módulo
    marcar_sucio()
    return destino, ""


# Cuando KiCad ya tiene el símbolo, el pinout sale de ahí: el modelo solo lee voltajes y notas.
# Pedir menos = menos texto para leer y, sobre todo, mucho menos para escribir (un STM32 son 100 pines de JSON).
CARD_DATOS_PROMPT = """
Extract ONLY the electrical data of "{part}" from the datasheet text below. The pinout is NOT needed (it comes
from another source): do not list pins. Return ONLY a valid JSON block (```json ... ```), no other text.
If a value is not in the datasheet, use null or []. Never invent specs. Voltages are plain numbers in volts.
- abs_max_ratings.vcc_max_v: absolute maximum supply voltage (for regulators: maximum INPUT voltage)
- operating_conditions.vcc_min_v / vcc_max_v: recommended operating supply range
- interfaces.i2c_addresses: 7-bit addresses as strings like "0x76", only if the datasheet gives them
- decoupling_and_layout and common_pitfalls: at most 4 short items each, from the datasheet

{{
  "part_number": "{part}",
  "manufacturer": "",
  "category": "",
  "packages": [],
  "abs_max_ratings": {{ "vcc_max_v": null }},
  "operating_conditions": {{ "vcc_min_v": null, "vcc_max_v": null }},
  "interfaces": {{ "i2c_addresses": [], "spi": false, "uart": false }},
  "decoupling_and_layout": [],
  "common_pitfalls": []
}}
"""

