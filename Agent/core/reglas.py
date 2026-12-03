"""Reglas sin IA y sin Chip Cards: solo la netlist (y los tipos de pin del símbolo oficial de KiCad, si hay).

Cada regla mira algo que en una placa real cuesta caro: un RESET flotante, un diodo al revés, un I2C sin
pull-up, dos salidas peleándose, un pin de alimentación sin conectar. Si el chip tiene card, `kicad.revisar`
hace además las reglas que necesitan datos del datasheet (máximos absolutos, pinout contra datasheet).
"""
import re

from core.kicad import Hallazgo, Netlist, _es_chip, numero_de_parte, voltaje_de_red

_CONTROL_DURO = re.compile(r"^(N?RESET(B|_N|N|_B)?|N?RST(B|_N|N|_B)?|MCLR|NMCLR|BOOT0?|N?MR)$")
_CONTROL_BLANDO = re.compile(r"^(EN|ENABLE|CE|N?SHDN|SHUTDOWN|N?CS|CSB|NSS|PWDN|N?OE)$")  # muchos traen pull interno
_ALIM = re.compile(r"^(\+?VCC\w*|VDD\w*|VIN|AVCC|AVDD|PVIN|VBAT|VIO|VS|V\+|VBUS)$")
_NO_ES_ENTRADA = re.compile(r"(RF|OUT|_O$|ANT)")  # VCC_RF del GPS, VDD_OUT: alimentan a otro, no al chip
_PROTECCION = re.compile(r"(?i)^(USBLC|TPD\d|PESD|ESD|SP0\d|TVS|SMAJ|SMBJ|PRTR|RCLAMP|IP4|SRV|CDSOT|TPD)")
_MASA = re.compile(r"^(GND\w*|AGND|PGND|DGND|V_?SS\w*|V-|EP|EPAD|PAD|THERMAL\w*|PP|TM|PAD\d*)$")
_TERMICO = re.compile(r"^(EP|EPAD|PAD\d*|THERMAL\w*|PP|TM|POWERPAD)$")  # pad térmico: no es alimentación
_RED_MASA = re.compile(r"(?i)(^|[-_/(])[adp]?gnd(\d|[-_)]|$)|^(vss|0v)$")
_I2C = re.compile(r"(?i)(^|[_\-])(i2c\d?_)?(sda|scl)\d?$")
_NO_I2C = re.compile(r"(?i)i2s")  # el "SDA" del I2S es audio, no I2C
_ALIM_PRINCIPAL = re.compile(r"^(\+?VCC|VDD|VIN|VBAT|AVDD|DVDD|VDDIO|VCCIO|AVCC|DVCC|PVIN|VS)$")
_OPEN_DRAIN = re.compile(r"(FLG|FAULT|FLT|PG|PGOOD|INT|IRQ|ALERT|RDY|OD|READY|NFAULT)")
_SALIDA_REG = re.compile(r"^(VOUT|VO|OUT)$")
# TVS/ESD bidireccionales (sin polaridad). Ojo: "ESD9X5.0S" es unidireccional y sí se revisa.
_BIDIRECCIONAL = re.compile(r"(?i)(BI|CA$|CA\b|C-|BA$|USBLC|TPD\d|SP0\d)")
_TIPOS_SALIDA = {"output", "power_out"}


def _es_alim(b: str, tipo: str = "") -> bool:
    """¿Es un pin de alimentación? Por nombre; 'IN' solo si el símbolo dice power_in (reguladores: IN/OUT)."""
    return bool(_ALIM.match(b)) or (tipo == "power_in" and b in ("IN", "VI", "PWR", "SUPPLY"))


def base(nombre: str) -> str:
    """'~{RESET}' → 'RESET', 'SCLK/SCL' → 'SCLK', 'PA13 (SWDIO)' → 'PA13'."""
    n = re.sub(r"[~{}]", "", nombre or "").strip()
    n = re.split(r"[/(\s]", n, maxsplit=1)[0]
    return n.upper()


def _red_base(red: str) -> str:
    return (red or "").split("/")[-1]


def _flotante(red: str, nodos: list) -> bool:
    return not red or red.lower().startswith("unconnected") or len(nodos) <= 1


def _es_masa(red: str) -> bool:
    return bool(_RED_MASA.search(_red_base(red)))


def _positiva(red: str) -> bool:
    v = voltaje_de_red(red)
    return (v is not None and v > 0) or bool(re.search(r"(?i)(^|[_/+])(vbat|vin|vbus|vcc|vdd)", _red_base(red)))


class _Pines:
    """Nombre y tipo de cada pin: el tipo sale del símbolo oficial si se conoce (los símbolos caseros suelen
    tener todo 'passive', y así el ERC de KiCad no ve nada)."""

    def __init__(self, net: Netlist, oficial):
        self.net, self.oficial = net, oficial
        self._ofi = {}

    def simbolo_oficial(self, ref):
        if ref not in self._ofi:
            c = self.net.componentes[ref]
            parte = c["mpn"] or numero_de_parte(c["value"])
            self._ofi[ref] = self.oficial.buscar(parte) if (self.oficial is not None and _es_chip(ref, c)) else None
        return self._ofi[ref]

    def tipo(self, ref, num) -> str:
        o = self.simbolo_oficial(ref)
        if o and num in o.pines and o.pines[num][1]:
            return o.pines[num][1]
        c = self.net.componentes.get(ref, {})
        return (self.net.libparts.get((c.get("lib", ""), c.get("part", ""))) or {}).get(num, ("", ""))[1]


def revisar_reglas(net: Netlist, oficial=None, cubiertos: set | None = None) -> list[Hallazgo]:
    """cubiertos: refs que ya revisó `kicad.revisar` con su card (no se repiten pines flotantes ni desacoplo)."""
    cubiertos = cubiertos or set()
    pines = _Pines(net, oficial)
    h: list[Hallazgo] = []
    chips = {r for r, c in net.componentes.items() if _es_chip(r, c)}
    por_pin, funciones = {}, {}
    for red, nodos in net.redes.items():
        for ref, num, funcion in nodos:
            por_pin[(ref, str(num))] = red
            funciones.setdefault(ref, {})[str(num)] = (funcion or "", "")

    def pines_de(ref):
        """Nombre y tipo de cada pin. Si el símbolo oficial de la parte tiene exactamente los mismos números de pin,
        sus nombres mandan: un símbolo casero que llama 'VCCA' al ~OE no debe disparar 'alimentación a masa' (la
        diferencia ya la informa la comparación de símbolos)."""
        c = net.componentes[ref]
        mios = net.libparts.get((c.get("lib", ""), c.get("part", ""))) or funciones.get(ref, {})
        o = pines.simbolo_oficial(ref) if ref in chips else None
        if o and mios and set(mios) == set(o.pines):
            def combinar(n):
                nombre_of, tipo_of = o.pines[n]
                nombre, tipo = mios[n]
                # el oficial no tiene nombre (dibujo de compuerta) pero dice que no es alimentación: no confiar en
                # un nombre casero de alimentación
                if not nombre_of and tipo_of and tipo_of not in ("power_in", "power_out") and _ALIM.match(base(nombre)):
                    nombre = ""
                return nombre_of or nombre, tipo_of or tipo
            return {n: combinar(n) for n in mios}
        return mios

    # ---- por pin, chips sin card ----
    redes_sin_cap = {}
    for ref in sorted(chips - cubiertos):
        c = net.componentes[ref]
        mios = pines_de(ref)
        o = pines.simbolo_oficial(ref)
        nombres = dict(mios) or ({k: v for k, v in o.pines.items()} if o else {})
        for num, (nombre, _) in sorted(nombres.items(), key=lambda x: (len(x[0]), x[0])):
            b = base(nombre)
            red = por_pin.get((ref, num), "")
            nodos = net.redes.get(red, [])
            tipo = pines.tipo(ref, num)
            if tipo == "no_connect" or re.match(r"^(NC|DNC|N\.C\.)$", b):
                continue
            if _flotante(red, nodos):
                if _CONTROL_DURO.match(b):  # muchos (STM32, u-blox) traen pull-up interno: sin card no se sabe
                    h.append(Hallazgo("PROBABLE", ref, f"{nombre} sin conectar: si el chip no trae pull-up/pull-down "
                                                       "interno, causa reinicios o que no arranque", num))
                elif _CONTROL_BLANDO.match(b):
                    h.append(Hallazgo("PROBABLE", ref, f"{nombre} sin conectar: revisá si el chip trae pull interno; "
                                                       "si no, queda indefinido", num))
                elif _TERMICO.match(b):
                    h.append(Hallazgo("PROBABLE", ref, f"pad térmico {nombre} sin conectar (suele ir a masa)", num))
                elif _es_alim(b, tipo) or _MASA.match(b):
                    # si otro pin con el mismo nombre está conectado, este quedó olvidado; si están todos sueltos
                    # puede ser a propósito (regulador interno, pin de programación): sin card no se sabe
                    gemelos = [n for n, (nom, _) in mios.items() if base(nom) == b and n != num]
                    olvidado = any(not _flotante(por_pin.get((ref, n), ""), net.redes.get(por_pin.get((ref, n), ""), []))
                                   for n in gemelos)
                    if olvidado or _ALIM_PRINCIPAL.match(b) or b in ("GND", "VSS"):
                        h.append(Hallazgo("CONFIRMADO", ref, f"[ALERTA] pin de alimentación {nombre} sin conectar", num))
                    else:
                        h.append(Hallazgo("PROBABLE", ref, f"pin de alimentación {nombre} sin conectar: si el chip no lo "
                                                           "genera internamente o es opcional, no se alimenta", num))
                continue
            es_entrada = _es_alim(b, tipo) and not _NO_ES_ENTRADA.search(b) and b != "VBUS" \
                and (not o or tipo in ("power_in", ""))  # VBUS suele ser solo detección
            proteccion = bool(_PROTECCION.match(c["mpn"] or numero_de_parte(c["value"])))
            if es_entrada and not proteccion and not _MASA.match(b) and not any(r.startswith("C") for r, _, _ in nodos):
                if not _es_masa(red):
                    redes_sin_cap.setdefault(red, []).append(f"{ref}.{nombre}")
            tiene_entrada = any(base(nom) in ("VIN", "IN", "PVIN", "VI", "VDD", "VCC") for nom, _ in mios.values())
            if ref.startswith("U") and tiene_entrada and _SALIDA_REG.match(b) and not any(r.startswith("C") for r, _, _ in nodos):
                h.append(Hallazgo("PROBABLE", ref, f"salida {nombre} ({red}) sin capacitor: la mayoría de los "
                                                   "reguladores necesita uno para ser estable", num))

    for red, quienes in sorted(redes_sin_cap.items()):
        ref, pin = quienes[0].split(".", 1)
        h.append(Hallazgo("PROBABLE", ref, f"la red {red} alimenta {', '.join(quienes)} y no tiene ningún capacitor: "
                                           "falta desacoplo", "", []))

    # ---- por pin, todos los chips ----
    for ref in sorted(chips):
        c = net.componentes[ref]
        for num, (nombre, tipo_pin) in pines_de(ref).items():
            red = por_pin.get((ref, num), "")
            if not red or red.lower().startswith("unconnected"):
                continue
            b = base(nombre)
            if _MASA.match(b) and not _TERMICO.match(b) and _positiva(red) and not _es_masa(red):
                h.append(Hallazgo("CONFIRMADO", ref, f"[ALERTA] el pin de masa {nombre} está en {red}: cortocircuito "
                                                     "de esa alimentación", num))
            elif (_es_alim(b, tipo_pin or pines.tipo(ref, num)) and not _MASA.match(b) and not _TERMICO.match(b)
                  and not re.search(r"(-$|NEG|VEE|VSS|GND)", re.sub(r"[~{}]", "", nombre or "").upper()) and _es_masa(red)):
                h.append(Hallazgo("CONFIRMADO", ref, f"[ALERTA] el pin de alimentación {nombre} está en {red}: el chip "
                                                     "no se alimenta", num))
            if re.match(r"^DNC$", b) and len(net.redes.get(red, [])) > 1:
                h.append(Hallazgo("PROBABLE", ref, f"{nombre} es 'no conectar' según el símbolo y está en {red}", num))

    # ---- por red ----
    etiquetas_sueltas = {}
    for red, nodos in sorted(net.redes.items()):
        if red.lower().startswith("unconnected"):
            continue
        refs_chip = [(r, p, f) for r, p, f in nodos if r in chips]
        # etiqueta que no llega a ningún lado (en conectores suele ser documentación: se agrupa al final)
        # "Net-(U8-Pad15)" lo inventa KiCad para un pin con un cablecito sin etiqueta: no hay etiqueta que buscar
        if len(nodos) == 1 and not nodos[0][0].startswith(("H", "MH", "TP")) and not red.startswith("Net-("):
            r, p, f = nodos[0]
            if r in chips:
                h.append(Hallazgo("PROBABLE", r, f"{f or 'el pin'} solo está en la etiqueta {red}: no llega a ningún "
                                                 "otro componente (¿falta un cable o la otra etiqueta?)", p))
            else:
                etiquetas_sueltas.setdefault(r, []).append(_red_base(red))
        # I2C sin pull-up
        if _I2C.search(_red_base(red)) and not _NO_I2C.search(red) and refs_chip and not any(r.startswith("R") for r, _, _ in nodos):
            r, p, f = refs_chip[0]
            via = [x for x, _, _ in nodos if x.startswith("J")]
            h.append(Hallazgo("PROBABLE", r, f"{f or red} ({red}) sin resistencia de pull-up en este esquema"
                                             + (f" (¿está del otro lado de {via[0]}?)" if via else ""), p))
        # dos salidas en la misma red
        salidas = sorted({r for r, p, f in nodos if r in chips and pines.tipo(r, str(p)) == "output"
                          and not _OPEN_DRAIN.search(base(pines_de(r).get(str(p), (f, ""))[0] or f))})  # flags open-drain y eFuses en paralelo: válido
        if len(salidas) >= 2:
            h.append(Hallazgo("PROBABLE", salidas[0], f"la red {red} tiene dos salidas ({', '.join(salidas)}): "
                                                      "se pelean (usá diodos, un OR-ing o un mux)", ""))

    for ref, redes in sorted(etiquetas_sueltas.items()):
        h.append(Hallazgo("INFO", ref, f"{len(redes)} pin(es) con etiqueta que no va a ningún otro componente "
                                       f"({', '.join(redes[:6])}{'...' if len(redes) > 6 else ''}): si son señales "
                                       "sin usar, está bien"))

    # ---- diodos al revés ----
    for ref, c in sorted(net.componentes.items()):
        if not re.match(r"^D\d", ref) or re.search(r"(?i)led", " ".join((c.get("part", ""), c.get("value", ""),
                                                                           c.get("footprint", "")))):
            continue
        parte = c["mpn"] or numero_de_parte(c["value"])
        if _BIDIRECCIONAL.search(parte):
            continue
        mios = pines_de(ref)
        katodos = [n for n, (nom, _) in mios.items() if base(nom) in ("K", "C", "CATHODE", "KATHODE")]
        anodos = [n for n, (nom, _) in mios.items() if base(nom).startswith("A") and len(base(nom)) <= 6]
        for k in katodos:
            rk = por_pin.get((ref, k), "")
            if not _es_masa(rk):
                continue
            for a in anodos:
                ra = por_pin.get((ref, a), "")
                if not ra or ra.lower().startswith("unconnected") or _es_masa(ra) or re.search(r"(?i)(neg|-\d|v-)", _red_base(ra)):
                    continue
                proteccion = bool(_PROTECCION.match(parte) or re.match(r"(?i)^(ESD|TVS|PESD|SMAJ|SMBJ|P6KE|SMF)", parte))
                nodo_sw = any(x.startswith("L") for x, _, _ in net.redes.get(ra, [])) and (
                    re.search(r"(?i)(^|_)(sw|lx|ph)\d?($|_)", _red_base(ra))
                    or any(base(f) in ("SW", "LX", "PH", "SW1", "SW2") for x, _, f in net.redes.get(ra, []) if x in chips))
                if proteccion:  # TVS/ESD: puede ser bidireccional aunque el símbolo tenga K y A
                    h.append(Hallazgo("PROBABLE", ref, f"protección con el cátodo a masa y el ánodo en {ra}: si es "
                                                       "unidireccional está al revés y pone en corto la alimentación; "
                                                       "si es bidireccional, está bien", a))
                elif nodo_sw:  # el ánodo en el nodo de conmutación de una fuente: corto cada vez que el FET conduce
                    h.append(Hallazgo("CONFIRMADO", ref, f"[ALERTA] diodo al revés: ánodo en el nodo de conmutación {ra} y "
                                                         "cátodo a masa = corto cada vez que el regulador conmuta (el diodo "
                                                         "de rueda libre va con el cátodo en SW y el ánodo a masa)", a))
                elif _positiva(ra):  # alimentación conocida: es un corto seguro
                    h.append(Hallazgo("CONFIRMADO", ref, f"[ALERTA] diodo al revés: ánodo en {ra} y cátodo a masa = "
                                                         "cortocircuito de esa alimentación (un TVS/rueda libre va con el "
                                                         "cátodo al positivo)", a))
                else:  # cualquier otra red positiva queda clampeada a ~0,7 V
                    h.append(Hallazgo("PROBABLE", ref, f"diodo con el cátodo a masa y el ánodo en {ra}: conduce apenas "
                                                       "esa red pase 0,7 V (¿está al revés?)", a))

    # ---- símbolos que el ERC de KiCad no puede chequear ----
    ciegos = []
    for ref in sorted(chips):
        c = net.componentes[ref]
        tipos = [t for _, t in (net.libparts.get((c.get("lib", ""), c.get("part", ""))) or {}).values()]
        if len(tipos) >= 5 and all(t in ("passive", "") for t in tipos):
            ciegos.append(ref)
    if ciegos:
        h.append(Hallazgo("INFO", ", ".join(ciegos), "estos símbolos tienen todos los pines como 'passive': el ERC "
                                                     "de KiCad no puede detectar alimentaciones sin fuente ni salidas "
                                                     "en corto. Chip555 usa los tipos del símbolo oficial cuando lo "
                                                     "encuentra, pero conviene corregirlos en la librería."))
    h += reglas_de_circuito(net, chips, pines_de, por_pin)
    return h


# ---------------- reglas de circuito (cristal, USB-C, BOOT0, ESD, niveles) ----------------
_CRISTAL = re.compile(r"(?i)(crystal|xtal|cristal|\bmhz\b|\bkhz\b|abm\d|tsx-|fa-\d|ecs-)")
_OSCILADOR = re.compile(r"(?i)(oscillator|osc\b|tcxo|vcxo|sit\d|dsc\d)")
_CC = re.compile(r"^CC[12]?$")
_USB_DATOS = re.compile(r"(?i)(^|[/_])(usb\d?_?)?(d[pm]|d[+-]|dp|dn)(\d)?$")
_CAN = re.compile(r"(?i)(^|[/_])can\d?_?(h|l|hi|lo|high|low)$|^canh|^canl")


def _es_proteccion(ref: str, comp: dict) -> bool:
    parte = comp.get("mpn") or numero_de_parte(comp.get("value", ""))
    return (ref.startswith(("D", "TVS", "ESD")) and not re.search(r"(?i)led", comp.get("footprint", "") + comp.get("value", ""))) \
        or bool(_PROTECCION.match(parte)) or bool(re.match(r"(?i)^(ESD|TVS|PESD|TPD|SP\d|RCLAMP|NUP|CDSOT|SMF)", parte))


def _voltaje_chip(ref, pines, por_pin):
    """Tensión de E/S del chip según la red de VIO/VDDIO, o si no de VDD/VCC (solo si el nombre la dice)."""
    io, otros = [], []
    for num, (nombre, _) in pines.items():
        b = base(nombre)
        v = voltaje_de_red(por_pin.get((ref, num), ""))
        if v is None:
            continue
        if re.match(r"^(VIO|VDDIO|VCCIO|IOVDD|VDD_IO|VCC_IO|DVDD|DVCC)", b):
            io.append(v)
        elif re.match(r"^(VDD|VCC|VS|V\+)$", b):
            otros.append(v)
    vals = io or otros
    return max(vals) if vals and max(vals) - min(vals) < 0.5 else None


def reglas_de_circuito(net, chips, pines_de, por_pin) -> list:
    h = []
    comps = net.componentes
    # 1) cristal sin capacitores de carga
    for ref, c in sorted(comps.items()):
        if not re.match(r"^(Y|X)\d", ref) or _OSCILADOR.search(c["value"] + c["footprint"]):
            continue
        if not _CRISTAL.search(c["value"] + " " + c["footprint"] + " " + c.get("part", "")) and not ref.startswith("Y"):
            continue
        for num, (nombre, _) in pines_de(ref).items():
            red = por_pin.get((ref, num), "")
            if not red or _es_masa(red) or red.lower().startswith("unconnected") or base(nombre).startswith("GND"):
                continue
            nodos = net.redes.get(red, [])
            if not any(r.startswith("C") for r, _, _ in nodos) and any(r in chips for r, _, _ in nodos):
                h.append(Hallazgo("PROBABLE", ref, f"el cristal no tiene capacitor de carga en {red}: sin él oscila "
                                                   "corrido o no arranca (salvo que el chip los tenga internos)", num))
    # 2) USB-C: CC sin Rd de 5,1 kΩ (un cargador USB-C no entrega 5 V)
    for ref, c in sorted(comps.items()):
        if not ref.startswith(("J", "P", "CN", "USB")):
            continue
        for num, (nombre, _) in pines_de(ref).items():
            if not _CC.match(base(nombre)):
                continue
            red = por_pin.get((ref, num), "")
            nodos = net.redes.get(red, [])
            if not red or red.lower().startswith("unconnected"):
                h.append(Hallazgo("PROBABLE", ref, f"{nombre} del USB-C sin conectar: sin Rd de 5,1 kΩ a masa un "
                                                   "cargador USB-C no te entrega 5 V", num))
            elif not any(r.startswith("R") for r, _, _ in nodos) and not any(r in chips for r, _, _ in nodos if r != ref):
                h.append(Hallazgo("PROBABLE", ref, f"{nombre} ({red}) sin resistencia: falta la Rd de 5,1 kΩ a masa "
                                                   "(sin ella un cargador USB-C no entrega 5 V)", num))
    # 3) BOOT0 del STM32: sin pull-down o fijo a VDD
    for ref in sorted(chips):
        c = comps[ref]
        if not re.match(r"(?i)^(STM32|GD32|AT32|APM32|CH32)", c["mpn"] or c["value"]):
            continue
        for num, (nombre, _) in pines_de(ref).items():
            if base(nombre) not in ("BOOT0", "BOOT"):
                continue
            red = por_pin.get((ref, num), "")
            nodos = net.redes.get(red, [])
            if not red or red.lower().startswith("unconnected") or len(nodos) <= 1:
                continue  # flotante: ya lo marca la regla de pines de control
            if _positiva(red) and not _es_masa(red):
                h.append(Hallazgo("PROBABLE", ref, f"BOOT0 directo a {red}: el micro arranca siempre en el bootloader "
                                                   "y no corre tu programa", num))
            elif not _es_masa(red) and not any(r.startswith("R") for r, _, _ in nodos):
                h.append(Hallazgo("PROBABLE", ref, f"BOOT0 ({red}) sin resistencia a masa: cuando nadie lo maneja queda "
                                                   "flotante y puede arrancar en el bootloader", num))
    # 4) USB y CAN que salen por un conector sin protección ESD (recomendación: muchos chips la traen interna)
    sin_esd = {}
    for red, nodos in sorted(net.redes.items()):
        rb = _red_base(red)
        if not (_USB_DATOS.search(rb) or _CAN.search(rb)):
            continue
        conectores = [r for r, _, _ in nodos if r.startswith(("J", "P", "CN", "USB"))]
        if not conectores or not any(r in chips for r, _, _ in nodos):
            continue
        if not any(_es_proteccion(r, comps.get(r, {})) for r, _, _ in nodos if r in comps):
            sin_esd.setdefault(conectores[0], []).append(rb)
    for con, lineas in sorted(sin_esd.items()):
        h.append(Hallazgo("INFO", con, f"{', '.join(lineas)} salen por {con} sin protección ESD: un TVS/ESD cerca del "
                                       "conector evita que una descarga queme el chip (si el chip no la trae interna)"))
    # 5) señal entre un chip de 5 V y uno de 3,3 V
    tension = {r: _voltaje_chip(r, pines_de(r), por_pin) for r in chips}
    for red, nodos in sorted(net.redes.items()):
        if _I2C.search(_red_base(red)) or _es_masa(red) or _positiva(red) or red.lower().startswith("unconnected"):
            continue
        en_red = {r: tension.get(r) for r, _, _ in nodos if r in chips and tension.get(r)}
        altos = [r for r, v in en_red.items() if v >= 4.5]
        bajos = [r for r, v in en_red.items() if v <= 3.6]
        if altos and bajos and not any(r.startswith("R") or r.startswith("Q") for r, _, _ in nodos):
            h.append(Hallazgo("PROBABLE", bajos[0], f"{_red_base(red)} une {altos[0]} (5 V) con {bajos[0]} "
                                                    f"({en_red[bajos[0]]} V): si {bajos[0]} no es tolerante a 5 V, "
                                                    "hace falta un divisor o un conversor de nivel", ""))
    return h
