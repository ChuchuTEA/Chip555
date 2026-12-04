"""Arma chip555-packs: las Chip Cards generadas, agrupadas por categoría, listas para publicar.

Uso:  python dev/publicar_packs.py                         → genera packs_out/
      python dev/publicar_packs.py --destino ../chip555-packs   → actualiza un clon del repo de packs
Después: cd <destino> && git add -A && git commit -m "packs" && git push

En el destino solo se tocan pack-*/, index.json y README.md: CONTRIBUTING, tools/, .github/ y LICENSE quedan.
Las revisiones de la comunidad mandan: una card que alguien revisó en el repo no la pisa una card regenerada por
IA; si las dos tienen revisores, se juntan.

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

from core.card_schema import nivel_confianza, nombre_seguro, validar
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


DESCRIPCION_EN = {
    "basics": "Classics, checked by hand (LM555 and friends)", "mcu": "Microcontrollers",
    "power": "Regulators, DC-DC converters, chargers", "sensors": "Sensors (pressure, IMU, temperature, current, GNSS)",
    "rf": "Radio (LoRa, Wi-Fi, BLE)", "interface": "RS-485/CAN transceivers, USB-UART, level shifters",
    "analog": "Op-amps, comparators, ADC/DAC", "logic": "Logic, shift registers, timers",
    "discretes": "MOSFETs, diodes, ESD/TVS protection", "memory": "EEPROM, Flash", "otros": "Uncategorized",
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


def combinar(local: dict, publicada: dict | None) -> dict:
    """La card que queda en el repo. Lo que revisó una persona no se pierde por regenerar con IA."""
    if not publicada:
        return local
    rev_pub = (publicada.get("confianza") or {}).get("revisores") or []
    rev_loc = (local.get("confianza") or {}).get("revisores") or []
    if rev_pub and not rev_loc:
        return publicada  # la comunidad la revisó (y quizás corrigió): queda la del repo
    if rev_pub and rev_loc:  # revisada en los dos lados: queda la del repo, con todos los revisores
        conf = dict(publicada.get("confianza") or {})
        vistos = {r.lower() for r in rev_pub}
        conf["revisores"] = rev_pub + [r for r in rev_loc if r.lower() not in vistos]
        conf["historial"] = (conf.get("historial") or []) + [
            h for h in (local.get("confianza") or {}).get("historial") or [] if h not in (conf.get("historial") or [])]
        return dict(publicada, confianza=conf)
    return local


def _limpiar(salida: Path):
    """Borra solo lo que este script genera; el resto del repo (guías, herramientas, CI, licencia) queda."""
    for hijo in salida.iterdir():
        if hijo.name.startswith("pack-") and hijo.is_dir():
            shutil.rmtree(hijo)
        elif hijo.name in ("index.json", "README.md"):
            hijo.unlink()


def main():
    global SALIDA
    if "--destino" in sys.argv:
        SALIDA = Path(sys.argv[sys.argv.index("--destino") + 1]).resolve()
    SALIDA.mkdir(exist_ok=True)
    publicadas = {}  # nombre de archivo → card que ya está en el repo (con sus revisiones)
    for f in SALIDA.glob("pack-*/*.json"):
        if f.name != "pack.json":
            try:
                publicadas[f.name] = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                pass
    _limpiar(SALIDA)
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
        card = combinar(para_publicar(card), publicadas.pop(destino.name, None))
        destino.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
        packs.setdefault(pack, []).append(card)
    for nombre, card in publicadas.items():  # cards que solo están en el repo (aportadas por la comunidad)
        pack = pack_de(card)
        destino = SALIDA / f"pack-{pack}" / nombre
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
        packs.setdefault(pack, []).append(card)
    indice = {}
    for pack, cards in sorted(packs.items()):
        archivos = sorted(f"{nombre_seguro(c['part_number'])}.json" for c in cards)
        niveles = [nivel_confianza(c) for c in cards]
        meta = {"desc": DESCRIPCION.get(pack, pack), "files": archivos, "cards": len(archivos),
                "revisadas": niveles.count("revisada"), "verificadas": niveles.count("verificada"),
                "actualizado": date.today().isoformat()}
        (SALIDA / f"pack-{pack}" / "pack.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                                         encoding="utf-8")
        indice[pack] = meta
    (SALIDA / "index.json").write_text(json.dumps({"schema_version": "1.0", "packs": indice}, indent=2,
                                                  ensure_ascii=False), encoding="utf-8")
    total = sum(m["cards"] for m in indice.values())
    (SALIDA / "README.md").write_text(f"""# chip555-packs

Chip Cards for [Chip555](https://github.com/ChuchuTEA/Chip555): one JSON file per part with its absolute maximum
ratings, operating range, decoupling notes and common mistakes, plus a link to the manufacturer's datasheet. Chip555
uses them to check every net against the limits of the chips connected to it.

**{total} cards** in {len(indice)} packs · updated {date.today().isoformat()}

| Pack | Cards | Reviewed | Verified | Contents |
|---|---|---|---|---|
""" + "\n".join(f"| `{p}` | {m['cards']} | {m['revisadas']} | {m['verificadas']} | {DESCRIPCION_EN.get(p, p)} |"
                for p, m in indice.items()) + """

## Trust levels

| Level | Meaning | What Chip555 does with it |
|---|---|---|
| generated | Read from the datasheet by an AI model and checked by rules. Nobody has looked at it. | Uses it, but never raises a CONFIRMED finding from it alone |
| reviewed | One person compared it with the datasheet | Full use |
| verified | Two different people compared it with the datasheet | Full use |

Most cards are **generated**. Reviewing one takes about ten minutes and is the most useful thing you can do for this
project: see [CONTRIBUTING.md](CONTRIBUTING.md).

## What is not here

- Datasheets: they belong to their manufacturers. Cards keep facts and a link (`source.url`).
- Pinouts taken from the KiCad libraries (CC-BY-SA): those cards carry an empty `pinout`, and Chip555 fills it in
  from each user's own KiCad installation.

Data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Use from Chip555: `chip555 actualizar`.
""", encoding="utf-8")
    resumen = ", ".join(f"{p} ({m['cards']})" for p, m in indice.items())
    print(f"✓ {SALIDA.name}/: {total} cards en {len(indice)} packs → {resumen}")
    if rechazadas:
        print(f"  {len(rechazadas)} cards no entraron (no pasan los controles):")
        for r in rechazadas[:10]:
            print("   -", r)


if __name__ == "__main__":
    main()
