"""Revisión de esquemáticos KiCad contra Chip Cards (sin IA: reglas sobre conexiones REALES del proyecto).

Entrada: netlist XML de KiCad (`kicad-cli sch export netlist --format kicadxml`). Cada hallazgo lleva un
nivel de evidencia (idea tomada de ADtoKeil, sin su código):
  CONFIRMADO → lo dicen la netlist y la card juntas (ej. RESET sin conectar)
  PROBABLE   → muy posible, pero puede estar resuelto fuera del esquema (ej. pull-up en otra placa)
  INFO       → para revisar (ej. componente sin card)
"""
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from core.card_index import buscar
from core.pines import mismo_nombre

NIVELES = ("CONFIRMADO", "PROBABLE", "INFO")
_CONTROL = re.compile(r"(?i)^(n?reset|n?rst|rst_?n|en|enable|ce|n?shdn|shutdown|n?cs|csb|nmclr|mclr|boot0?)$")
_ALIMENTACION = re.compile(r"(?i)^(\+?vcc\+?|vdd|vdda|avcc|avdd|vddio|vin|vs|v\+|vbat|pvin|vio)$")
_I2C = re.compile(r"(?i)^(sda|scl|sdi/sda|sck/scl)$")
_NC = re.compile(r"(?i)^(nc|n\.c\.|dnc|no connect)$")


@dataclass
class Hallazgo:
    nivel: str
    ref: str
    mensaje: str
    pin: str = ""
    evidencia: list[str] = field(default_factory=list)


@dataclass
class Netlist:
    componentes: dict  # ref → {"value", "mpn", "footprint"}
    redes: dict        # nombre → [(ref, pin, pinfunction)]


# ---------------- leer ----------------
def buscar_kicad_cli() -> str | None:
    """KICAD_CLI del .env > PATH > instalaciones típicas de Windows (para todos, por usuario, x86)."""
    import os
    if os.environ.get("KICAD_CLI") and Path(os.environ["KICAD_CLI"]).exists():
        return os.environ["KICAD_CLI"]
    if shutil.which("kicad-cli"):
        return shutil.which("kicad-cli")
    bases = [Path(os.environ[v]) / "KiCad" for v in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432") if os.environ.get(v)]
    bases += [Path(r"C:\Program Files\KiCad")]
    if os.environ.get("LOCALAPPDATA"):
        bases.append(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "KiCad")
    candidatos = []
    for base in bases:
        if base.exists():
            candidatos += list(base.glob("kicad-cli.exe")) + list(base.glob("bin/kicad-cli.exe"))
            candidatos += list(base.glob("*/bin/kicad-cli.exe"))
    if not candidatos:
        return None
    # la versión más nueva (10.0 > 9.0 > 8.0)
    version = lambda e: [int(x) for x in re.findall(r"\d+", str(e.relative_to(e.anchor)))] or [0]
    return str(max(candidatos, key=version))


def exportar_netlist(esquematico: Path, destino: Path) -> Path:
    cli = buscar_kicad_cli()
    if not cli:
        raise RuntimeError("No encontré kicad-cli. Buscalo con:  where /r C:\\ kicad-cli.exe  y poné la ruta en el .env "
                           "como KICAD_CLI=..., o exportá la netlist a mano: "
                           "Eeschema → File → Export → Netlist → KiCad (XML).")
    subprocess.run([cli, "sch", "export", "netlist", "--format", "kicadxml", "-o", str(destino), str(esquematico)],
                   check=True, capture_output=True, text=True)
    return destino


def leer_netlist(xml: Path) -> Netlist:
    raiz = ET.parse(xml).getroot()
    comps = {}
    for c in raiz.iter("comp"):
        campos = {f.get("name", "").lower(): (f.text or "").strip() for f in c.iter("field")}
        mpn = next((campos[k] for k in ("mpn", "manufacturer part number", "mfr part", "part number", "lcsc")
                    if campos.get(k)), "")
        comps[c.get("ref")] = {"value": (c.findtext("value") or "").strip(), "mpn": mpn,
                               "footprint": (c.findtext("footprint") or "").strip()}
    redes = {}
    for n in raiz.iter("net"):
        redes[n.get("name", "")] = [(nd.get("ref"), nd.get("pin"), nd.get("pinfunction") or "")
                                    for nd in n.iter("node")]
    return Netlist(comps, redes)


# ---------------- reglas ----------------
def voltaje_de_red(nombre: str) -> float | None:
    """'+3V3' → 3.3, '/+5V' → 5, 'VCC_3.3V' → 3.3, '12V_IN' → 12. 'GND'/'SDA' → None."""
    n = nombre.upper().split("/")[-1]
    m = re.search(r"(?<![A-Z0-9])\+?(\d{1,2})V(\d{1,2})(?![0-9])", n) or re.search(r"(?<![A-Z0-9.])\+?(\d{1,2}(?:\.\d{1,2})?)V(?![A-Z0-9])", n)
    if not m:
        return None
    return float(f"{m.group(1)}.{m.group(2)}") if m.lastindex == 2 else float(m.group(1))


def numero_de_parte(valor: str) -> str:
    """'LMR33630ADDAR (5 V)' → 'LMR33630ADDAR'. Muchos ponen una descripción en el Value."""
    return re.split(r"\s*[(\[]", (valor or "").strip(), maxsplit=1)[0].strip()


def _card_para(comp: dict) -> dict | None:
    for clave in (comp["mpn"], numero_de_parte(comp["value"])):
        if clave and len(clave) >= 3:
            res = buscar(clave, k=1)
            if res:
                return res[0]
    return None


def revisar(net: Netlist) -> tuple[list[Hallazgo], dict]:
    hallazgos: list[Hallazgo] = []
    por_pin = {}  # (ref, pin) → nombre de red
    for nombre, nodos in net.redes.items():
        for ref, pin, _ in nodos:
            por_pin[(ref, str(pin))] = nombre
    usadas = {}
    for ref, comp in sorted(net.componentes.items()):
        if not re.match(r"^(U|IC|Q|D)\d", ref):
            continue  # pasivos y conectores no tienen card
        encontrada = _card_para(comp)
        if not encontrada:
            parte = comp["mpn"] or numero_de_parte(comp["value"])
            hallazgos.append(Hallazgo("INFO", ref, f"{parte}: sin Chip Card, no se revisó"))
            continue
        card = encontrada["data"]
        usadas[ref] = f"{card['part_number']}{'' if encontrada['verified'] else ' (sin verificar)'}"
        am = (card.get("abs_max_ratings") or {}).get("vcc_max_v")
        op = card.get("operating_conditions") or {}
        for p in card.get("pinout") or []:
            num, nombre = str(p.get("pin")), str(p.get("name", ""))
            red = por_pin.get((ref, num))
            nodos = net.redes.get(red, []) if red else []
            simbolo = next((f for r, pn, f in nodos if r == ref and str(pn) == num), "")
            base = nombre.split("/")[0].split("(")[0].strip()
            # 1) el símbolo de KiCad no coincide con el datasheet (símbolo o footprint equivocado)
            if simbolo and not mismo_nombre(nombre, simbolo) and not mismo_nombre(simbolo, nombre) and not _NC.match(simbolo):
                hallazgos.append(Hallazgo("PROBABLE", ref, f"el símbolo dice '{simbolo}' pero la card dice '{nombre}'",
                                          num, [f"red {red}"]))
            # 2) pines sin conectar
            if _NC.match(base):
                continue
            es_i2c = bool(_I2C.match(base) or (red and re.search(r"(?i)(^|[/_])(i2c_?)?(sda|scl)\d?$", red)))
            flotante = not red or len(nodos) <= 1 or red.lower().startswith("unconnected")
            if flotante and red and not red.lower().startswith("unconnected") and len(nodos) == 1:
                hallazgos.append(Hallazgo("PROBABLE", ref, f"{nombre} solo está en la etiqueta {red}: no llega a ningún "
                                                           "otro componente (¿falta un cable o la otra etiqueta?)", num))
            if es_i2c and red and not any(r.startswith("R") for r, _, _ in nodos):
                hallazgos.append(Hallazgo("PROBABLE", ref, f"{nombre} ({red}) sin resistencia de pull-up en este "
                                                           "esquema (¿está en otra placa?)", num))
            if flotante:
                if _CONTROL.match(base):
                    hallazgos.append(Hallazgo("CONFIRMADO", ref, f"[ALERTA] {nombre} sin conectar: un pin de control "
                                                                 "flotante causa reinicios o apagados aleatorios", num))
                elif _ALIMENTACION.match(base) or base.upper() in ("GND", "VSS", "AGND"):
                    hallazgos.append(Hallazgo("CONFIRMADO", ref, f"[ALERTA] pin de alimentación {nombre} sin conectar", num))
                continue
            # 3) tensión de la red contra la card
            v = voltaje_de_red(red)
            if v is not None and _ALIMENTACION.match(base):
                if isinstance(am, (int, float)) and v > am:
                    hallazgos.append(Hallazgo("CONFIRMADO", ref, f"[ALERTA] {nombre} en {red} ({v} V) supera el máximo "
                                                                 f"absoluto de {am} V: daño permanente", num))
                elif isinstance(op.get("vcc_max_v"), (int, float)) and v > op["vcc_max_v"]:
                    hallazgos.append(Hallazgo("PROBABLE", ref, f"{nombre} en {red} ({v} V) está por encima del rango de "
                                                               f"operación ({op.get('vcc_min_v')}–{op['vcc_max_v']} V)", num))
                elif isinstance(op.get("vcc_min_v"), (int, float)) and v < op["vcc_min_v"]:
                    hallazgos.append(Hallazgo("PROBABLE", ref, f"{nombre} en {red} ({v} V) está por debajo del mínimo "
                                                               f"de operación ({op['vcc_min_v']} V)", num))
            # 4) desacoplo
            if _ALIMENTACION.match(base) and not any(r.startswith("C") for r, _, _ in nodos):
                hallazgos.append(Hallazgo("PROBABLE", ref, f"la red de {nombre} ({red}) no tiene ningún capacitor: "
                                                           "falta desacoplo", num))
    orden = {n: i for i, n in enumerate(NIVELES)}
    hallazgos.sort(key=lambda h: (orden[h.nivel], h.ref, h.pin))
    return hallazgos, usadas


def reporte_md(hallazgos: list[Hallazgo], usadas: dict, nombre: str) -> str:
    lineas = [f"# Revisión de {nombre}", "",
              f"Cards usadas: {', '.join(f'{r} → {c}' for r, c in usadas.items()) or 'ninguna'}", ""]
    if not hallazgos:
        lineas.append("Sin hallazgos. (Solo se revisa lo que cubren las Chip Cards.)")
    sin_card = {}
    for h in hallazgos:
        if h.nivel == "INFO" and "sin Chip Card" in h.mensaje:
            sin_card.setdefault(h.mensaje.split(":")[0], []).append(h.ref)
    hallazgos = [h for h in hallazgos if not (h.nivel == "INFO" and "sin Chip Card" in h.mensaje)]
    if sin_card:
        lineas += [f"## Sin Chip Card ({len(sin_card)} números de parte, no se revisaron)", ""]
        lineas += [f"- `{p}` ({', '.join(refs)})" for p, refs in sorted(sin_card.items())]
        lineas += ["", "Agregalos a `semillas.txt` con prioridad 0 para que el cargador los genere primero.", ""]
    for nivel in NIVELES:
        grupo = [h for h in hallazgos if h.nivel == nivel]
        if grupo:
            lineas += [f"## {nivel} ({len(grupo)})", ""]
            lineas += [f"- **{h.ref}**{f' pin {h.pin}' if h.pin else ''}: {h.mensaje}"
                       + (f" _({'; '.join(h.evidencia)})_" if h.evidencia else "") for h in grupo]
            lineas.append("")
    return "\n".join(lineas)
