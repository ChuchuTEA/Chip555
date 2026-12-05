"""El ERC y el DRC del propio KiCad, en el mismo informe que Chip555.

Con kicad-cli 8 o posterior: `kicad-cli sch erc` y `kicad-cli pcb drc` en JSON (formato erc.v1 / drc.v1 de KiCad).
Lo que Chip555 ya marca en el mismo pin no se repite; lo que el diseñador excluyó en KiCad no se muestra.
Sin kicad-cli, o con KiCad 7 (no tiene esos comandos), no pasa nada: el informe sale sin esta parte.
"""
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from core.kicad import buscar_kicad_cli

TIEMPO_MAX = 180  # s: el DRC de una placa grande tarda


@dataclass
class Chequeo:
    origen: str          # "ERC" o "DRC"
    tipo: str            # el nombre de KiCad: pin_not_connected, clearance, unconnected_items...
    severidad: str       # error / warning
    texto: str           # la descripción de KiCad (en inglés)
    items: list[str] = field(default_factory=list)  # "Symbol U1 Pin 4 [RESET, Input, Line]", "Pad 2 [GND] of C1"

    @property
    def refs(self) -> set[str]:
        # kicad-cli escribe en el idioma de KiCad: "Symbol U1 Pin 4" / "Símbolo U1 Pin 4", "Pad 2 of C1" / "Pad 2 de C1"
        return {m.group(1) for i in self.items
                for m in re.finditer(r"(?:Symbol|Símbolo|Symbole|Symbol|of|de|von|Footprint|Huella)\s+([A-Za-z_#]*\d+\w*)", i)}

    @property
    def pines(self) -> set[tuple[str, str]]:
        return {(m.group(1), m.group(2)) for i in self.items
                for m in re.finditer(r"(?:Symbol|Símbolo|Symbole)\s+(\S+)\s+(?:Pin|Pino|Broche)\s+(\S+)", i)}


def apagado() -> bool:
    return os.environ.get("CHIP555_SIN_ERC", "").lower() in ("1", "true", "si", "sí")


def _correr(cli: str, args: list[str]) -> dict | None:
    with tempfile.TemporaryDirectory() as carpeta:
        salida = Path(carpeta) / "r.json"
        try:
            subprocess.run([cli, *args[:2], "--format", "json", "--severity-error", "--severity-warning",
                            *args[2:-1], "-o", str(salida), args[-1]],
                           capture_output=True, text=True, timeout=TIEMPO_MAX)
        except (OSError, subprocess.TimeoutExpired):
            return None
        try:  # kicad-cli sale con código distinto de 0 cuando encuentra violaciones: lo que cuenta es el JSON
            return json.loads(salida.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None  # KiCad 7 (sin erc/drc), archivo de otra versión, etc.


def _de_json(origen: str, violaciones: list) -> list[Chequeo]:
    out = []
    for v in violaciones or []:
        if v.get("excluded"):
            continue  # el diseñador ya lo vio y lo excluyó en KiCad
        out.append(Chequeo(origen, v.get("type", ""), v.get("severity", "warning"), v.get("description", ""),
                           [i.get("description", "") for i in v.get("items", [])]))
    return out


def leer_resultados(erc: dict | None, drc: dict | None) -> list[Chequeo]:
    """Los JSON de kicad-cli → chequeos. Separado de la corrida para poder probarlo sin KiCad."""
    out = []
    if erc:
        for hoja in erc.get("sheets", []):
            out += _de_json("ERC", hoja.get("violations", []))
    if drc:
        out += _de_json("DRC", drc.get("violations", []))
        out += _de_json("DRC", drc.get("unconnected_items", []))
        out += _de_json("DRC", drc.get("schematic_parity", []))
    return out


def correr(entrada: Path) -> list[Chequeo] | None:
    """ERC del esquemático y DRC del PCB del mismo proyecto. None si no se pudo (sin kicad-cli o KiCad 7)."""
    cli = buscar_kicad_cli()
    if not cli or apagado():
        return None
    sch, pcb = entrada.with_suffix(".kicad_sch"), entrada.with_suffix(".kicad_pcb")
    if not entrada.with_suffix(".kicad_pro").exists():
        # las reglas de diseño (márgenes, anchos) viven en el .kicad_pro: sin él KiCad usa las de fábrica y llena el
        # informe de "infracciones de margen" que en el proyecto real no existen
        return None
    erc = _correr(cli, ["sch", "erc", str(sch)]) if sch.exists() else None
    drc = _correr(cli, ["pcb", "drc", "--schematic-parity", str(pcb)]) if pcb.exists() else None
    if erc is None and drc is None:
        return None
    return leer_resultados(erc, drc)


def sin_repetir(chequeos: list[Chequeo], hallazgos) -> list[Chequeo]:
    """Saca los avisos de KiCad sobre un pin que Chip555 ya explica (con más contexto y la sugerencia)."""
    ya = {(h.ref, str(h.pin)) for h in hallazgos if h.pin}
    return [c for c in chequeos if not (c.pines and c.pines <= ya)]


def resumen(chequeos: list[Chequeo]) -> dict[str, int]:
    return {"errores": sum(c.severidad == "error" for c in chequeos),
            "advertencias": sum(c.severidad != "error" for c in chequeos)}
