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
from core.card_schema import nivel_confianza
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
    libparts: dict = field(default_factory=dict)  # (lib, part) → {número: (nombre, tipo)}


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
        try:
            existe = base.is_dir()
        except OSError:
            existe = False
        if existe:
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
        raise RuntimeError("No encontré kicad-cli. Búscalo con:  where /r C:\\ kicad-cli.exe  y pon la ruta en el .env "
                           "como KICAD_CLI=..., o exporta la netlist a mano: "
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
        src = c.find("libsource")
        comps[c.get("ref")] = {"value": (c.findtext("value") or "").strip(), "mpn": mpn,
                               "footprint": (c.findtext("footprint") or "").strip(),
                               "lib": src.get("lib", "") if src is not None else "",
                               "part": src.get("part", "") if src is not None else ""}
    redes = {}
    for n in raiz.iter("net"):
        redes[n.get("name", "")] = [(nd.get("ref"), nd.get("pin"), nd.get("pinfunction") or "")
                                    for nd in n.iter("node")]
    libparts = {}
    for lp in raiz.iter("libpart"):
        libparts[(lp.get("lib", ""), lp.get("part", ""))] = {
            p.get("num"): (p.get("name", ""), p.get("type", "")) for p in lp.iter("pin") if p.get("num")}
    return Netlist(comps, redes, libparts)


# ---------------- reglas ----------------
def voltaje_de_red(nombre: str) -> float | None:
    """'+3V3' → 3.3, '/+5V' → 5, 'VCC_3.3V' → 3.3, '12V_IN' → 12, '+5VA' (analógica) → 5. 'GND'/'SDA' → None.
    Si el proyecto tiene chip555.toml y declara ese riel, manda lo declarado."""
    from core.intencion import actual
    declarada = actual().tension(nombre) if actual() else None
    if declarada is not None:
        return declarada
    n = nombre.upper().split("/")[-1]
    m = re.search(r"(?<![A-Z0-9])\+?(\d{1,2})V(\d{1,2})(?![0-9])", n) or re.search(r"(?<![A-Z0-9.])\+?(\d{1,2}(?:\.\d{1,2})?)V[AD]?(?![A-Z0-9])", n)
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


def _es_chip(ref: str, comp: dict) -> bool:
    """U/IC/Q/D con un número de parte de verdad: 'Verde' (un LED) o 'D' genérico no cuentan."""
    if not re.match(r"^(U|IC|Q|D)\d", ref):
        return False
    if re.search(r"(?i)(\bled\b|^led|[:_]led)", comp.get("part", "") + " " + comp.get("footprint", "")):
        return False
    parte = comp["mpn"] or numero_de_parte(comp["value"])
    return bool(re.search(r"\d", parte)) and bool(re.search(r"[A-Za-z]", parte))


def revisar_simbolos(net: Netlist, oficial) -> list[Hallazgo]:
    """Tus símbolos contra los oficiales de KiCad, pin por pin. Un símbolo mal hecho = placa mal fabricada."""
    from core.simbolos import comparar
    por_simbolo = {}
    for ref, comp in sorted(net.componentes.items()):
        if not _es_chip(ref, comp) or not comp.get("part"):
            continue
        por_simbolo.setdefault((comp["lib"], comp["part"], comp["mpn"] or numero_de_parte(comp["value"])), []).append(ref)
    hallazgos = []
    for (lib, part, parte), refs in por_simbolo.items():
        o = oficial.buscar(parte) or (oficial.buscar(part) if re.search(r"\d", part) else None)
        mio = net.libparts.get((lib, part))
        if not o or not mio or (o.libreria == lib and o.nombre == part):
            continue
        dif = comparar(mio, o.pines)
        if dif:
            hallazgos.append(Hallazgo("PROBABLE", ", ".join(refs),
                                      f"el símbolo {lib}:{part} no coincide con el oficial {o.libreria}:{o.nombre} "
                                      f"en {len(dif)} pin(es): revísalo contra el datasheet antes de fabricar",
                                      evidencia=dif[:10]))
        else:
            hallazgos.append(Hallazgo("INFO", ", ".join(refs), f"símbolo verificado: {lib}:{part} = "
                                      f"{o.libreria}:{o.nombre} ({len(mio)} pines)"))
    return hallazgos


def revisar(net: Netlist, oficial=None) -> tuple[list[Hallazgo], dict]:
    """oficial: core.simbolos.Indice con las librerías de KiCad (opcional). Si un chip no tiene card, su pinout
    sale del símbolo oficial y igual se revisan pines flotantes, alimentación y desacoplo."""
    from core.simbolos import card_desde_simbolo
    hallazgos: list[Hallazgo] = revisar_simbolos(net, oficial) if oficial is not None else []
    por_pin = {}  # (ref, pin) → nombre de red
    for nombre, nodos in net.redes.items():
        for ref, pin, _ in nodos:
            por_pin[(ref, str(pin))] = nombre
    usadas = {}
    for ref, comp in sorted(net.componentes.items()):
        if not _es_chip(ref, comp):
            continue  # pasivos, conectores y LEDs no tienen card
        encontrada = _card_para(comp)
        parte = comp["mpn"] or numero_de_parte(comp["value"])
        desde_kicad = False
        if encontrada:
            card = encontrada["data"]
            de_kicad = str((card.get("source") or {}).get("pinout_de", ""))
            if not card.get("pinout") and de_kicad.startswith("KiCad") and oficial is not None:
                o = oficial.buscar(de_kicad.split(":")[-1]) or oficial.buscar(parte)
                if o:  # los packs no traen pinouts de KiCad: sale de tu instalación
                    card = dict(card, pinout=card_desde_simbolo(o, parte)["pinout"])
            confianza = nivel_confianza(card)
            usadas[ref] = f"{card['part_number']} ({confianza})"
        else:
            o = oficial.buscar(parte) if oficial is not None else None
            if not o:
                hallazgos.append(Hallazgo("INFO", ref, f"{parte}: sin Chip Card"))
                continue
            usadas[ref] = f"{o.libreria}:{o.nombre} (pinout de KiCad, sin voltajes)"
            continue  # sin datos del datasheet: lo revisan las reglas generales con los tipos del símbolo oficial
        desde = len(hallazgos)
        # una card que hizo la IA y nadie revisó no alcanza para decir que TU símbolo está mal: se avisa una vez
        pinout_ia = (nivel_confianza(card) == "generada"
                     and not str((card.get("source") or {}).get("pinout_de", "")).startswith("KiCad"))
        dudosos = []
        am = (card.get("abs_max_ratings") or {}).get("vcc_max_v")
        op = card.get("operating_conditions") or {}
        for p in card.get("pinout") or []:
            num, nombre = str(p.get("pin")), str(p.get("name", ""))
            red = por_pin.get((ref, num))
            nodos = net.redes.get(red, []) if red else []
            simbolo = next((f for r, pn, f in nodos if r == ref and str(pn) == num), "")
            base = nombre.split("/")[0].split("(")[0].strip()
            # 1) el símbolo de KiCad no coincide con el datasheet (símbolo o footprint equivocado)
            if not desde_kicad and simbolo and not mismo_nombre(nombre, simbolo) and not mismo_nombre(simbolo, nombre) and not _NC.match(simbolo):
                if pinout_ia or not nombre.strip():
                    dudosos.append(f"pin {num}: símbolo '{simbolo}', card '{nombre}'")
                else:
                    hallazgos.append(Hallazgo("PROBABLE", ref, f"el símbolo dice '{simbolo}' pero la card dice "
                                              f"'{nombre}'", num, [f"red {red}"]))
            # 2) pines sin conectar
            if _NC.match(base):
                continue
            flotante = not red or len(nodos) <= 1 or red.lower().startswith("unconnected")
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
        if dudosos:  # el pinout de la card no coincide con tu símbolo y nadie lo revisó: no se usa para nada
            del hallazgos[desde:]
            hallazgos.append(Hallazgo("INFO", ref, f"la card de {card['part_number']} (generada por IA, sin revisar) "
                                      f"no coincide con tu símbolo en {len(dudosos)} pin(es); reviso con las reglas "
                                      "generales. Revisa la card contra el datasheet.", "", dudosos[:6]))
            usadas[ref] += " · pinout de KiCad"  # que lo cubran las reglas generales con tu símbolo
            continue
        if confianza == "generada":  # lo que dice una card que nadie revisó no puede ser una alerta confirmada
            for h in hallazgos[desde:]:
                if h.nivel == "CONFIRMADO":
                    h.nivel = "PROBABLE"
                    h.mensaje = h.mensaje.replace("[ALERTA] ", "")
                h.mensaje += " [según una card generada por IA sin revisar: confírmalo en el datasheet]"
    from core.reglas import revisar_reglas
    cubiertos = {r for r, u in usadas.items() if "pinout de KiCad" not in u}
    vistos = {(h.ref, h.pin, h.mensaje) for h in hallazgos}
    hallazgos += [h for h in revisar_reglas(net, oficial, cubiertos) if (h.ref, h.pin, h.mensaje) not in vistos]
    orden = {n: i for i, n in enumerate(NIVELES)}
    hallazgos.sort(key=lambda h: (orden[h.nivel], h.ref, h.pin))
    from core.intencion import actual, aplicar
    return aplicar(hallazgos, actual()), usadas


def reporte_md(hallazgos: list[Hallazgo], usadas: dict, nombre: str, lang: str | None = None,
              aviso: str = "") -> str:
    """aviso: una limitación de esta revisión en particular (p. ej. PCB de KiCad 5), va arriba de los hallazgos."""
    from core.traduccion import T, idioma, traducir
    lang = lang or idioma()
    tr = lambda x: traducir(x, lang)  # noqa: E731
    sin_card, verificados, resto = {}, [], []
    for h in hallazgos:
        if h.nivel == "INFO" and "sin Chip Card" in h.mensaje:
            sin_card.setdefault(h.mensaje.split(":")[0], []).append(h.ref)
        elif h.nivel == "INFO" and h.mensaje.startswith("símbolo verificado"):
            verificados.append(h)
        else:
            resto.append(h)
    cuenta = {n: sum(h.nivel == n for h in resto) for n in NIVELES}
    pin = T("pin", lang)
    lineas = [f"# {T('titulo', lang, n=nombre)}", "",
              f"**{T('conteo', lang, c=cuenta['CONFIRMADO'], p=cuenta['PROBABLE'], i=cuenta['INFO'])}**", "",
              T("leyenda", lang), ""]
    if aviso:
        lineas += [f"> {aviso}", ""]
    if lang not in ("es", "en"):
        lineas += [f"_{T('nota_traduccion', lang)}_", ""]
    for nivel in NIVELES:
        grupo = [h for h in resto if h.nivel == nivel]
        if grupo:
            lineas += [f"## {T(nivel, lang)} ({len(grupo)})", ""]
            lineas += [f"- **{h.ref}**{f' {pin} {h.pin}' if h.pin else ''}: {tr(h.mensaje)}"
                       + (f" _({'; '.join(tr(e) for e in h.evidencia)})_" if h.evidencia else "") for h in grupo]
            lineas.append("")
    if not resto:
        lineas += [T("sin_hallazgos", lang), ""]
    if usadas:
        lineas += [f"## {T('datos_usados', lang)}", ""] + [f"- {r}: {tr(c)}" for r, c in sorted(usadas.items())] + [""]
    if verificados:
        lineas += [f"## {T('verificados', lang)} ({len(verificados)})", ""]
        lineas += [f"- {h.ref}: {tr(h.mensaje).split(': ', 1)[1]}" for h in verificados] + [""]
    if sin_card:
        lineas += [f"## {T('sin_card', lang)} ({len(sin_card)} {T('numeros_parte', lang)})", "",
                   T("sin_card_texto", lang), ""]
        lineas += [f"- `{p}` ({', '.join(refs)})" for p, refs in sorted(sin_card.items())]
        lineas += ["", T("generar_cards", lang), ""]
    return "\n".join(lineas)
