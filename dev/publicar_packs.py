"""Arma chip555-packs: las Chip Cards generadas, agrupadas por categoría, listas para publicar.

Uso:  python dev/publicar_packs.py            → genera packs_out/ (no toca nada más)
Después (una vez): crear el repo vacío ChuchuTEA/Chip555-packs en GitHub y
      cd packs_out && git init -b main && git add -A && git commit -m "packs" &&
      git remote add origin https://github.com/ChuchuTEA/Chip555-packs.git && git push -u origin main
Las siguientes veces: python dev/publicar_packs.py && cd packs_out && git add -A && git commit -m "packs" && git push

Solo entran cards que pasan el schema y el control de completitud (nunca las de chip_cards_revisar/).
Las cards guardan datos técnicos + link al datasheet original: los PDFs NO se publican.
"""
import json
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # dev/ → raíz del proyecto
sys.path.insert(0, str(ROOT / "Agent"))

from core.card_schema import nombre_seguro, validar
from core.cargador import chequear_completitud

SALIDA = ROOT / "packs_out"
# categoría (texto libre del fabricante) → pack. El primero que coincide gana.
REGLAS = [
    ("mcu", ("microcontroller", "mcu", "microcontrolador", "soc", "processor")),
    ("power", ("regulator", "ldo", "buck", "boost", "converter", "charger", "load switch", "ideal diode",
               "power", "pmic", "battery", "regulador")),
    ("sensors", ("sensor", "imu", "accelerometer", "gyroscope", "pressure", "temperature", "humidity",
                 "gnss", "gps", "magnetometer", "current/power monitor", "current sense")),
    ("rf", ("lora", "rf", "transceiver module", "wireless", "bluetooth", "wifi", "radio")),
    ("interface", ("rs-485", "rs485", "can", "transceiver", "usb", "uart", "level shift", "level translator",
                   "isolator", "interface")),
    ("analog", ("op-amp", "op amp", "operational", "comparator", "adc", "dac", "amplifier", "analog")),
    ("logic", ("shift register", "logic", "gate", "flip", "buffer", "multiplexer", "decoder", "timer")),
    ("discretes", ("mosfet", "transistor", "diode", "tvs", "esd", "bjt")),
    ("memory", ("eeprom", "flash", "sram", "memory", "fram")),
]
DESCRIPCION = {
    "basics": "Clásicos verificados a mano (LM555 y compañía)",
    "mcu": "Microcontroladores", "power": "Reguladores, convertidores DC-DC, cargadores",
    "sensors": "Sensores (presión, IMU, temperatura, corriente, GNSS)", "rf": "Radio (LoRa, Wi-Fi, BLE)",
    "interface": "Transceptores RS-485/CAN, USB-UART, level shifters", "analog": "Op-amps, comparadores, ADC/DAC",
    "logic": "Lógica, shift registers, timers", "discretes": "MOSFETs, diodos, protección ESD/TVS",
    "memory": "EEPROM, Flash", "otros": "Sin categoría",
}


def pack_de(card: dict) -> str:
    cat = f"{card.get('category', '')} {card.get('part_number', '')}".lower()
    return next((pack for pack, claves in REGLAS if any(c in cat for c in claves)), "otros")


def para_publicar(card: dict) -> dict:
    """El pinout que salió de las librerías de KiCad no se redistribuye (licencia CC-BY-SA de KiCad): el pack
    lleva solo qué símbolo es, y Chip555 lo completa con el KiCad de cada usuario."""
    if str((card.get("source") or {}).get("pinout_de", "")).startswith("KiCad"):
        card = dict(card, pinout=[])
        card.pop("pinout_otros_encapsulados", None)
    return card


def main():
    if SALIDA.exists():
        for hijo in SALIDA.iterdir():   # conserva .git si ya es un repo
            if hijo.name != ".git":
                shutil.rmtree(hijo) if hijo.is_dir() else hijo.unlink()
    SALIDA.mkdir(exist_ok=True)
    packs, rechazadas = {}, []
    fuentes = sorted((ROOT / "chip_cards").rglob("*.json"))
    for f in fuentes:
        if f.name == "pack.json":
            continue
        card = json.loads(f.read_text(encoding="utf-8"))
        errores, _ = validar(card, f.stem)
        errores += chequear_completitud(card)
        if errores:
            rechazadas.append(f"{f.relative_to(ROOT)}: {'; '.join(errores)}")
            continue
        pack = "basics" if "pack-basics" in f.parts else pack_de(card)
        destino = SALIDA / f"pack-{pack}" / f"{nombre_seguro(card['part_number'])}.json"
        if destino.exists():
            continue  # mismo número de parte de otro fabricante: queda la primera
        destino.parent.mkdir(parents=True, exist_ok=True)
        card = para_publicar(card)
        destino.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
        packs.setdefault(pack, []).append(card)
    indice = {}
    for pack, cards in sorted(packs.items()):
        archivos = sorted(f"{nombre_seguro(c['part_number'])}.json" for c in cards)
        verificadas = sum(1 for c in cards if c.get("verified"))
        meta = {"desc": DESCRIPCION.get(pack, pack), "files": archivos, "cards": len(archivos),
                "verificadas": verificadas, "actualizado": date.today().isoformat()}
        (SALIDA / f"pack-{pack}" / "pack.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                                         encoding="utf-8")
        indice[pack] = meta
    (SALIDA / "index.json").write_text(json.dumps({"schema_version": "1.0", "packs": indice}, indent=2,
                                                  ensure_ascii=False), encoding="utf-8")
    total = sum(m["cards"] for m in indice.values())
    (SALIDA / "README.md").write_text(f"""# chip555-packs

Chip Cards de [CHIP-555](https://github.com/ChuchuTEA/Chip555): fichas JSON con pinout, máximos absolutos,
condiciones de operación y errores típicos de cada componente, con el link al datasheet original.

**{total} cards** en {len(indice)} packs · actualizado {date.today().isoformat()}

| Pack | Cards | Verificadas a mano | Contenido |
|---|---|---|---|
""" + "\n".join(f"| `{p}` | {m['cards']} | {m['verificadas']} | {m['desc']} |" for p, m in indice.items()) + """

- `verified: false` = generada automáticamente desde el datasheet y validada por reglas, **no** revisada por una
  persona. Antes de fabricar, confirmá contra el datasheet (link en `source.url`).
- ¿Encontraste un error? Abrí un issue o un PR: la card pasa a `verified: true` con tu revisión.
- Los datasheets son de sus fabricantes y **no** se redistribuyen acá.

Uso desde CHIP-555: `/pack list` · `/pack install power`

Datos bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
""", encoding="utf-8")
    resumen = ", ".join(f"{p} ({m['cards']})" for p, m in indice.items())
    print(f"✓ packs_out/: {total} cards en {len(indice)} packs → {resumen}")
    if rechazadas:
        print(f"  {len(rechazadas)} cards no entraron (no pasan los controles):")
        for r in rechazadas[:10]:
            print("   -", r)


if __name__ == "__main__":
    main()
