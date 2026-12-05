"""Idioma de los informes de revisión.

Las reglas escriben en español (y el resto del código compara contra esos textos), así que la traducción se hace
solo al armar el informe:
- el armazón del informe (títulos, conteos, leyendas, veredicto) está en los 8 idiomas del instalador;
- los hallazgos y las sugerencias están en español e inglés; en los otros 6 idiomas salen en inglés, con una nota
  que invita a traducirlos (docs/TRADUCCIONES.md).

Idioma: CHIP555_LANG (lo pone el instalador desde idioma.txt, o se define en el .env). Sin eso, español.
"""
import os
import re

IDIOMAS = ("es", "en", "pt", "fr", "de", "ru", "zh", "ja")


def idioma() -> str:
    lang = (os.environ.get("CHIP555_LANG") or "es").strip().lower()[:2]
    return lang if lang in IDIOMAS else "en"


# ---------------------------------------------------------------- hallazgos: español → inglés
# Cada regla de reglas.py y kicad.py tiene su molde. Los grupos son nombres de pines, redes y valores: no se traducen.
_X = r"(?P<{}>.+?)"


def _m(es: str, en: str):
    patron = re.escape(es)
    for nombre in re.findall(r"\\\{(\w+)\\\}", patron):
        patron = patron.replace(r"\{" + nombre + r"\}", _X.format(nombre), 1)
    return re.compile(patron + r"\Z", re.S), en


_HALLAZGOS = [_m(*p) for p in [
    ("{n} sin conectar: si el chip no trae pull-up/pull-down interno, causa reinicios o que no arranque",
     "{n} not connected: unless the chip has an internal pull-up/pull-down, it causes resets or fails to start"),
    ("{n} sin conectar: revisa si el chip trae pull interno; si no, queda indefinido",
     "{n} not connected: check whether the chip has an internal pull; otherwise it floats"),
    ("pad térmico {n} sin conectar (suele ir a masa)", "thermal pad {n} not connected (it usually goes to ground)"),
    ("[ALERTA] pin de alimentación {n} sin conectar", "[ALERT] power pin {n} not connected"),
    ("{n} (respaldo) está en {r}: sin batería de respaldo; si el chip no lo admite, no arranca",
     "{n} (backup) is on {r}: no backup battery; if the chip does not allow that, it will not start"),
    ("{n} está en {r} y el chip se alimenta solo desde {o}: revisa que el datasheet lo permita",
     "{n} is on {r} and the chip is powered only from {o}: check that the datasheet allows it"),
    ("avisos apagados por {a} ({n}): {d}", "findings turned off by {a} ({n}): {d}"),
    ("la pista más angosta de {r} en {c} mide {w} mm; para {i} A pide al menos {p} mm (IPC-2221, {o} oz, +10 °C)",
     "the narrowest track of {r} on {c} is {w} mm; {i} A needs at least {p} mm (IPC-2221, {o} oz, +10 °C)"),
    ("el par USB difiere en {d} mm de largo ({a} y {b} mm): para USB 2.0 High Speed conviene menos de {m} mm; a Full Speed no importa",
     "the USB pair differs by {d} mm in length ({a} and {b} mm): USB 2.0 High Speed wants less than {m} mm; Full Speed does not care"),
    ("pin de alimentación {n} sin conectar: si el chip no lo genera internamente o es opcional, no se alimenta",
     "power pin {n} not connected: unless the chip generates it internally or it is optional, it gets no supply"),
    ("salida {n} ({red}) sin capacitor: la mayoría de los reguladores necesita uno para ser estable",
     "output {n} ({red}) has no capacitor: most regulators need one to be stable"),
    ("la red {red} alimenta {q} y no tiene ningún capacitor: falta desacoplo",
     "net {red} supplies {q} and has no capacitor: decoupling is missing"),
    ("[ALERTA] el pin de masa {n} está en {red}: cortocircuito de esa alimentación",
     "[ALERT] ground pin {n} is on {red}: that supply is shorted"),
    ("[ALERTA] el pin de alimentación {n} está en {red}: el chip no se alimenta",
     "[ALERT] power pin {n} is on {red}: the chip gets no supply"),
    ("{n} es 'no conectar' según el símbolo y está en {red}", "{n} is 'do not connect' in the symbol but is on {red}"),
    ("el pin solo está en la etiqueta {red}: no llega a ningún otro componente (¿falta un cable o la otra etiqueta?)",
     "the pin only reaches label {red}: it goes to no other component (missing wire or matching label?)"),
    ("{f} solo está en la etiqueta {red}: no llega a ningún otro componente (¿falta un cable o la otra etiqueta?)",
     "{f} only reaches label {red}: it goes to no other component (missing wire or matching label?)"),
    ("{f} ({red}) sin resistencia de pull-up en este esquema (¿está del otro lado de {v}?)",
     "{f} ({red}) has no pull-up resistor in this schematic (is it on the other side of {v}?)"),
    ("{f} ({red}) sin resistencia de pull-up en este esquema", "{f} ({red}) has no pull-up resistor in this schematic"),
    ("la red {red} tiene dos salidas ({s}): se pelean (usa diodos, un OR-ing o un mux)",
     "net {red} has two outputs ({s}): they fight each other (use diodes, OR-ing or a mux)"),
    ("{k} pin(es) con etiqueta que no va a ningún otro componente ({l}): si son señales sin usar, está bien",
     "{k} labeled pin(s) that go to no other component ({l}): fine if they are unused signals"),
    ("protección con el cátodo a masa y el ánodo en {ra}: si es unidireccional está al revés y pone en corto la "
     "alimentación; si es bidireccional, está bien",
     "protection diode with the cathode to ground and the anode on {ra}: if it is unidirectional it is reversed and "
     "shorts the supply; if it is bidirectional, it is fine"),
    ("[ALERTA] diodo al revés: ánodo en el nodo de conmutación {ra} y cátodo a masa = corto cada vez que el regulador "
     "conmuta (el diodo de rueda libre va con el cátodo en SW y el ánodo a masa)",
     "[ALERT] reversed diode: anode on switching node {ra} and cathode to ground = a short every time the regulator "
     "switches (the catch diode goes with the cathode on SW and the anode to ground)"),
    ("[ALERTA] diodo al revés: ánodo en {ra} y cátodo a masa = cortocircuito de esa alimentación (un TVS/rueda libre va "
     "con el cátodo al positivo)",
     "[ALERT] reversed diode: anode on {ra} and cathode to ground = that supply is shorted (a TVS or catch diode goes "
     "with the cathode to the positive rail)"),
    ("diodo con el cátodo a masa y el ánodo en {ra}: conduce apenas esa red pase 0,7 V (¿está al revés?)",
     "diode with the cathode to ground and the anode on {ra}: it conducts as soon as that net passes 0.7 V "
     "(is it reversed?)"),
    ("estos símbolos tienen todos los pines como 'passive': el ERC de KiCad no puede detectar alimentaciones sin "
     "fuente ni salidas en corto. Chip555 usa los tipos del símbolo oficial cuando lo encuentra, pero conviene "
     "corregirlos en la librería.",
     "these symbols have every pin set to 'passive': KiCad's ERC cannot catch undriven supplies or shorted outputs. "
     "Chip555 uses the pin types of the official symbol when it finds one, but it is worth fixing them in your "
     "library."),
    ("el cristal no tiene capacitor de carga en {red}: sin él oscila corrido o no arranca (salvo que el chip los tenga "
     "internos)",
     "the crystal has no load capacitor on {red}: without it, it runs off-frequency or does not start (unless the "
     "chip has them built in)"),
    ("{n} del USB-C sin conectar: sin Rd de 5,1 kΩ a masa un cargador USB-C no te entrega 5 V",
     "USB-C {n} not connected: without a 5.1 kΩ Rd to ground a USB-C charger will not supply 5 V"),
    ("{n} ({red}) sin resistencia: falta la Rd de 5,1 kΩ a masa (sin ella un cargador USB-C no entrega 5 V)",
     "{n} ({red}) has no resistor: the 5.1 kΩ Rd to ground is missing (without it a USB-C charger will not supply "
     "5 V)"),
    ("BOOT0 directo a {red}: el micro arranca siempre en el bootloader y no corre tu programa",
     "BOOT0 tied straight to {red}: the MCU always boots into the bootloader and never runs your program"),
    ("BOOT0 ({red}) sin resistencia a masa: cuando nadie lo maneja queda flotante y puede arrancar en el bootloader",
     "BOOT0 ({red}) has no resistor to ground: when nothing drives it, it floats and may boot into the bootloader"),
    ("{l} salen por {con} sin protección ESD: un TVS/ESD cerca del conector evita que una descarga queme el chip (si "
     "el chip no la trae interna)",
     "{l} leave through {con} without ESD protection: a TVS/ESD part near the connector keeps a discharge from "
     "killing the chip (unless the chip has it built in)"),
    ("{red} une {a} (5 V) con {b} ({v} V): si {c} no es tolerante a 5 V, hace falta un divisor o un conversor de nivel",
     "{red} connects {a} (5 V) to {b} ({v} V): if {c} is not 5 V tolerant, you need a divider or a level shifter"),
    ("MOSFET P de protección al revés: la fuente está en la entrada ({rs}) y el drenaje en la carga ({rd}); así el "
     "diodo interno deja pasar la polaridad invertida. Va con el drenaje a la entrada y la fuente a la carga",
     "reverse-polarity P-MOSFET installed backwards: the source is on the input ({rs}) and the drain on the load "
     "({rd}), so the body diode lets reversed polarity through. The drain goes to the input and the source to the "
     "load"),
    ("diodo del reset al revés: ánodo en {ra} y cátodo en el reset ({rr}); así el reset nunca baja al encender. Va "
     "con el cátodo a la alimentación y el ánodo al reset",
     "reset diode reversed: anode on {ra} and cathode on the reset ({rr}), so the reset never goes low at power-up. "
     "The cathode goes to the supply and the anode to the reset"),
    ("la red {red} llega al pad {num} del USB-C; CC va en A5/B5 (A8/B8 son SBU): sin eso el cargador no entrega VBUS",
     "net {red} reaches pad {num} of the USB-C connector; CC belongs on A5/B5 (A8/B8 are SBU): otherwise the "
     "charger will not supply VBUS"),
    ("{n} del USB-C está en el pad {num}; según el estándar va en {e}: revisa el símbolo o la huella",
     "USB-C {n} is on pad {num}; the standard puts it on {e}: check the symbol or the footprint"),
    ("el divisor de {fb} da {vout} V, pero la salida se llama {s} ({esp} V): revisa las resistencias (referencia "
     "{v} V)",
     "the {fb} divider gives {vout} V, but the output is named {s} ({esp} V): check the resistors (reference {v} V)"),
    ("pull-up de {red} de {val}: con {vb} V pide más de 3 mA para bajar la línea (mínimo ≈ {m} kΩ)",
     "{red} pull-up of {val}: at {vb} V it needs more than 3 mA to pull the line low (minimum ≈ {m} kΩ)"),
    ("la salida de {p} ({red}) tiene {t} µF en total; su datasheet pide al menos {m} µF para que sea estable",
     "the {p} output ({red}) has {t} µF in total; its datasheet asks for at least {m} µF to be stable"),
    ("pull-up de {red} de {val}: alto para 400 kHz (flancos lentos); sirve a 100 kHz con pocos dispositivos",
     "{red} pull-up of {val}: high for 400 kHz (slow edges); fine at 100 kHz with few devices"),
    ("¿de dónde sale {red}? alimenta a {q} pero no le llega ningún regulador, USB, batería ni conector de "
     "alimentación (si entra por un conector de expansión, está bien)",
     "where does {red} come from? It supplies {q} but no regulator, USB, battery or power connector feeds it (fine "
     "if it comes in through an expansion connector)"),
    # kicad.py (símbolos oficiales y Chip Cards)
    ("el símbolo {s} no coincide con el oficial {o} en {k} pin(es): revísalo contra el datasheet antes de fabricar",
     "symbol {s} does not match the official {o} on {k} pin(s): check it against the datasheet before fabrication"),
    ("símbolo verificado: {a} = {b} ({k} pines)", "verified symbol: {a} = {b} ({k} pins)"),
    ("{p}: sin Chip Card", "{p}: no Chip Card"),
    ("el símbolo dice '{a}' pero la card dice '{b}'", "the symbol says '{a}' but the card says '{b}'"),
    ("[ALERTA] {n} sin conectar: un pin de control flotante causa reinicios o apagados aleatorios",
     "[ALERT] {n} not connected: a floating control pin causes random resets or shutdowns"),
    ("[ALERTA] {n} en {red} ({v} V) supera el máximo absoluto de {am} V: daño permanente",
     "[ALERT] {n} on {red} ({v} V) exceeds the absolute maximum of {am} V: permanent damage"),
    ("{n} en {red} ({v} V) está por encima del rango de operación ({r})",
     "{n} on {red} ({v} V) is above the operating range ({r})"),
    ("{n} en {red} ({v} V) está por debajo del mínimo de operación ({m} V)",
     "{n} on {red} ({v} V) is below the operating minimum ({m} V)"),
    ("la red de {n} ({red}) no tiene ningún capacitor: falta desacoplo",
     "the {n} net ({red}) has no capacitor: decoupling is missing"),
    ("la card de {p} (generada por IA, sin revisar) no coincide con tu símbolo en {k} pin(es); reviso con las reglas "
     "generales. Revisa la card contra el datasheet.",
     "the {p} card (AI-generated, not reviewed) does not match your symbol on {k} pin(s); the general rules are used "
     "instead. Check the card against the datasheet."),
    # evidencia
    ("red {red}", "net {red}"),
    ("pin {n} '{a}' no existe en el símbolo oficial", "pin {n} '{a}' does not exist in the official symbol"),
    ("pin {n} falta: el oficial tiene '{b}'", "pin {n} is missing: the official symbol has '{b}'"),
    ("pin {n}: tu símbolo dice '{a}', el oficial '{b}'", "pin {n}: your symbol says '{a}', the official one '{b}'"),
    ("pin {n}: símbolo '{a}', card '{b}'", "pin {n}: symbol '{a}', card '{b}'"),
]]

# las sugerencias de sugerencias.py son fijas: traducción directa
_SUGERENCIAS = {
    "Corrige el símbolo en tu librería contra la tabla de pines del datasheet. `chip555 arreglar <librería>.kicad_sym "
    "--nombres` te muestra el cambio y con --aplicar lo hace (con respaldo).":
        "Fix the symbol in your library against the datasheet pin table. `chip555 arreglar <library>.kicad_sym "
        "--nombres` shows the change and --aplicar applies it (with a backup).",
    "Si el datasheet dice que trae pull-up interno (ver la evidencia), está bien. Si no: 10 kΩ al pull que corresponda "
    "y 100 nF a masa para el reset.":
        "If the datasheet says it has an internal pull-up (see the evidence), it is fine. Otherwise: 10 kΩ to the "
        "right rail and 100 nF to ground for the reset.",
    "Define el pin con una resistencia (10–100 kΩ) al estado que lo deja habilitado/deshabilitado, salvo que el "
    "datasheet diga que tiene pull interno.":
        "Tie the pin with a resistor (10–100 kΩ) to the state that enables or disables it, unless the datasheet says "
        "it has an internal pull.",
    "Conecta el pad expuesto a masa con varias vías térmicas (además disipa el calor).":
        "Connect the exposed pad to ground with several thermal vias (it also spreads the heat).",
    "Conéctalo a su alimentación con su capacitor de desacoplo; si el datasheet dice que es opcional, déjalo y "
    "márcalo con un símbolo No Connect.":
        "Connect it to its supply with its decoupling capacitor; if the datasheet says it is optional, leave it and "
        "mark it with a No Connect flag.",
    "Es un corto: revisa la etiqueta de esa red o el símbolo (pin de masa mal asignado).":
        "It is a short: check that net's label or the symbol (ground pin assigned wrong).",
    "El chip no se alimenta: revisa la etiqueta o el símbolo de ese pin.":
        "The chip gets no supply: check the label or the symbol of that pin.",
    "Agrega 100 nF por pin de alimentación (y 1–10 µF por chip si el datasheet lo pide), lo más cerca posible del pin "
    "y con vía directa a masa.":
        "Add 100 nF per power pin (and 1–10 µF per chip if the datasheet asks for it), as close to the pin as "
        "possible with a direct via to ground.",
    "Agrega el capacitor de salida que pide el datasheet (valor y tipo/ESR en la sección de aplicación): sin él "
    "muchos reguladores oscilan.":
        "Add the output capacitor the datasheet asks for (value and type/ESR in the application section): without it "
        "many regulators oscillate.",
    "Usa una pull-up más grande: por lo menos el mínimo del aviso (2,2–4,7 kΩ suele andar).":
        "Use a larger pull-up: at least the minimum in the finding (2.2–4.7 kΩ usually works).",
    "Pon una resistencia de 2,2–4,7 kΩ a la tensión del bus en SDA y otra en SCL (un solo juego por bus).":
        "Put a 2.2–4.7 kΩ resistor to the bus voltage on SDA and another on SCL (one pair per bus).",
    "Dos salidas en la misma red se pelean: sepáralas, o usa diodos/OR-ing si es a propósito.":
        "Two outputs on the same net fight each other: split them, or use diodes/OR-ing if it is on purpose.",
    "Gira el diodo: el cátodo (la banda) va al nodo de conmutación (SW) y el ánodo a masa.":
        "Flip the diode: the cathode (the band) goes to the switching node (SW) and the anode to ground.",
    "Gira el diodo: el cátodo (la banda) va al positivo.": "Flip the diode: the cathode (the band) goes to the "
                                                           "positive rail.",
    "Fíjate en el datasheet si es uni o bidireccional; si es unidireccional, gíralo (cátodo al positivo).":
        "Check the datasheet for uni- or bidirectional; if it is unidirectional, flip it (cathode to the positive "
        "rail).",
    "Revisa la orientación: con el cátodo a masa, esa red queda limitada a ~0,7 V.":
        "Check the orientation: with the cathode to ground, that net is clamped to about 0.7 V.",
    "Revisa que la etiqueta esté escrita igual en las dos puntas (mayúsculas, guiones) o agrega la que falta.":
        "Check that the label is spelled the same at both ends (case, dashes) or add the missing one.",
    "Cambia el tipo eléctrico de los pines en tu librería (alimentación = Power input, salidas = Output...). "
    "`chip555 arreglar` lo hace con los tipos del símbolo oficial.":
        "Change the pins' electrical type in your library (supply = Power input, outputs = Output...). "
        "`chip555 arreglar` does it using the official symbol's types.",
    "Baja la tensión de esa red o cambia el componente: por encima del máximo absoluto se daña aunque funcione al "
    "principio.":
        "Lower that net's voltage or change the part: above the absolute maximum it gets damaged even if it works at "
        "first.",
    "Ajusta la tensión al rango de operación del datasheet.": "Bring the voltage into the datasheet's operating range.",
    "Si son señales sin usar, no hace falta nada.": "If they are unused signals, nothing to do.",
    "Agrega los dos capacitores de carga a masa (C = 2×(CL − Cparásita); con CL de 12 pF suelen ser 18–22 pF). "
    "Revisa en el datasheet del micro si los trae internos.":
        "Add the two load capacitors to ground (C = 2×(CL − Cstray); with a 12 pF CL they are usually 18–22 pF). "
        "Check the MCU datasheet in case it has them built in.",
    "Pon una resistencia de 5,1 kΩ de cada CC (CC1 y CC2, por separado) a masa.":
        "Put a 5.1 kΩ resistor from each CC pin (CC1 and CC2, separately) to ground.",
    "Pon BOOT0 a masa con 10 kΩ y deja el pulsador hacia VDD solo para entrar al bootloader.":
        "Pull BOOT0 to ground with 10 kΩ and keep the button to VDD only for entering the bootloader.",
    "Agrega 10 kΩ de BOOT0 a masa para que arranque siempre tu programa.":
        "Add 10 kΩ from BOOT0 to ground so your program always boots.",
    "Sube el capacitor de salida al valor que pide el datasheet (y del tipo que pide: algunos LDO viejos quieren "
    "tantalio o una ESR mínima). Ponlo pegado al pin de salida.":
        "Raise the output capacitor to the value the datasheet asks for (and the type: some older LDOs want tantalum "
        "or a minimum ESR). Place it right at the output pin.",
    "Un TVS/ESD de baja capacidad (USBLC6, TPD2E2U06, PESD2CAN) pegado al conector.":
        "A low-capacitance TVS/ESD part (USBLC6, TPD2E2U06, PESD2CAN) right at the connector.",
    "Revisa en el datasheet si el pin de 3,3 V es tolerante a 5 V (\"5 V tolerant\", FT). Si no: divisor resistivo, "
    "una resistencia serie o un conversor de nivel.":
        "Check the datasheet for whether the 3.3 V pin is 5 V tolerant (\"5 V tolerant\", FT). If not: a resistor "
        "divider, a series resistor or a level shifter.",
}

_USADAS = [(" (pinout de KiCad, sin voltajes)", " (KiCad pinout, no voltages)"), (" · pinout de KiCad", " · KiCad pinout"),
           ("(verificada)", "(verified)"), ("(revisada)", "(reviewed)"), ("(generada)", "(generated)")]


def traducir(texto: str, lang: str | None = None) -> str:
    """Un hallazgo, una evidencia o una sugerencia, en el idioma del informe. Sin molde: queda como está."""
    lang = lang or idioma()
    if lang == "es" or not texto:
        return texto
    if texto in _SUGERENCIAS:
        return _SUGERENCIAS[texto]
    for patron, en in _HALLAZGOS:
        m = patron.match(texto)
        if m:
            return en.format(**m.groupdict())
    for es, en in _USADAS:
        texto = texto.replace(es, en)
    return texto


def tiene_traduccion(texto: str) -> bool:
    return texto in _SUGERENCIAS or any(p.match(texto) for p, _ in _HALLAZGOS)


# ---------------------------------------------------------------- armazón del informe, en los 8 idiomas
_T = {
    "titulo": {"es": "Revisión de {n}", "en": "Review of {n}", "pt": "Revisão de {n}", "fr": "Vérification de {n}",
               "de": "Prüfung von {n}", "ru": "Проверка {n}", "zh": "{n} 的检查结果", "ja": "{n} のチェック結果"},
    "CONFIRMADO": {"es": "CONFIRMADO", "en": "CONFIRMED", "pt": "CONFIRMADO", "fr": "CONFIRMÉ", "de": "BESTÄTIGT",
                   "ru": "ПОДТВЕРЖДЕНО", "zh": "已确认", "ja": "確定"},
    "PROBABLE": {"es": "PROBABLE", "en": "LIKELY", "pt": "PROVÁVEL", "fr": "PROBABLE", "de": "WAHRSCHEINLICH",
                 "ru": "ВЕРОЯТНО", "zh": "可能", "ja": "要確認"},
    "INFO": {"es": "INFO", "en": "INFO", "pt": "INFO", "fr": "INFO", "de": "INFO", "ru": "ИНФО", "zh": "信息",
             "ja": "情報"},
    "conteo": {"es": "Confirmados: {c} · Para revisar: {p} · Informativos: {i}",
               "en": "Confirmed: {c} · To review: {p} · Informational: {i}",
               "pt": "Confirmados: {c} · Para revisar: {p} · Informativos: {i}",
               "fr": "Confirmés : {c} · À vérifier : {p} · Informatifs : {i}",
               "de": "Bestätigt: {c} · Zu prüfen: {p} · Hinweise: {i}",
               "ru": "Подтверждено: {c} · Проверить: {p} · Информация: {i}",
               "zh": "已确认：{c} · 需检查：{p} · 信息：{i}",
               "ja": "確定：{c} · 要確認：{p} · 情報：{i}"},
    "confirmadas": {"es": "Confirmados", "en": "Confirmed", "pt": "Confirmados", "fr": "Confirmés", "de": "Bestätigt",
                    "ru": "Подтверждено", "zh": "已确认", "ja": "確定"},
    "para_revisar": {"es": "Para revisar", "en": "To review", "pt": "Para revisar", "fr": "À vérifier",
                     "de": "Zu prüfen", "ru": "Проверить", "zh": "需检查", "ja": "要確認"},
    "leyenda": {
        "es": "CONFIRMADO = lo dicen las conexiones (y una card revisada). PROBABLE = muy posible, pero puede estar "
              "resuelto de otra forma (pull-up interno, otra placa). Chip555 no reemplaza tu revisión ni el ERC.",
        "en": "CONFIRMED = the connections say so (plus a reviewed card). LIKELY = very possible, but it may be solved "
              "another way (internal pull-up, another board). Chip555 does not replace your own review or the ERC.",
        "pt": "CONFIRMADO = as ligações mostram (e um card revisado). PROVÁVEL = muito possível, mas pode estar "
              "resolvido de outra forma (pull-up interno, outra placa). O Chip555 não substitui sua revisão nem o ERC.",
        "fr": "CONFIRMÉ = les connexions le montrent (et une card vérifiée). PROBABLE = très possible, mais peut être "
              "résolu autrement (pull-up interne, autre carte). Chip555 ne remplace ni votre relecture ni l'ERC.",
        "de": "BESTÄTIGT = die Verbindungen zeigen es (plus eine geprüfte Card). WAHRSCHEINLICH = sehr gut möglich, "
              "kann aber anders gelöst sein (interner Pull-up, andere Platine). Chip555 ersetzt weder deine Prüfung "
              "noch den ERC.",
        "ru": "ПОДТВЕРЖДЕНО — это следует из соединений (и проверенной карточки). ВЕРОЯТНО — очень возможно, но может "
              "быть решено иначе (внутренняя подтяжка, другая плата). Chip555 не заменяет вашу проверку и ERC.",
        "zh": "已确认 = 由连接关系（以及已审核的 Card）可以确定。可能 = 很可能有问题，但也可能已用其他方式解决"
              "（内部上拉、其他电路板）。Chip555 不能代替你自己的检查和 ERC。",
        "ja": "確定 = 接続（とレビュー済みの Card）から明らかなもの。要確認 = 可能性が高いが、別の方法で解決されている"
              "場合もある（内部プルアップ、別の基板など）。Chip555 はご自身の確認や ERC の代わりにはなりません。"},
    "kicad5": {
        "es": "**Placa de KiCad 5:** el PCB no guarda el nombre de cada pin, y las reglas que dependen de él (RESET, "
              "alimentación, BOOT0, I2C, USB-C) lo necesitan. Se tomaron de los símbolos oficiales de KiCad para {c} de "
              "{t} chips; el resto se revisó solo con lo que no depende del nombre del pin. Para revisar todo, abre el "
              "proyecto en KiCad 6 o posterior, actualiza el PCB desde el esquemático (F8) y guárdalo.",
        "en": "**KiCad 5 board:** the PCB does not store each pin's name, and the rules that depend on it (RESET, power, "
              "BOOT0, I2C, USB-C) need it. Names were taken from KiCad's official symbols for {c} of {t} chips; the "
              "rest were checked only with what does not depend on pin names. For a full review, open the project in "
              "KiCad 6 or later, update the PCB from the schematic (F8) and save it.",
        "pt": "**Placa do KiCad 5:** o PCB não guarda o nome de cada pino, e as regras que dependem dele (RESET, "
              "alimentação, BOOT0, I2C, USB-C) precisam dele. Os nomes vieram dos símbolos oficiais do KiCad para {c} "
              "de {t} chips; o resto foi revisado só com o que não depende do nome do pino. Para revisar tudo, abra o "
              "projeto no KiCad 6 ou posterior, atualize o PCB a partir do esquemático (F8) e salve.",
        "fr": "**Carte KiCad 5 :** le PCB n'enregistre pas le nom de chaque broche, et les règles qui en dépendent "
              "(RESET, alimentation, BOOT0, I2C, USB-C) en ont besoin. Les noms viennent des symboles officiels de "
              "KiCad pour {c} puces sur {t} ; les autres n'ont été vérifiées qu'avec ce qui ne dépend pas du nom des "
              "broches. Pour tout vérifier, ouvrez le projet dans KiCad 6 ou plus récent, mettez à jour le PCB depuis "
              "le schéma (F8) et enregistrez.",
        "de": "**KiCad-5-Platine:** Die Platine speichert die Pin-Namen nicht, und die Regeln, die davon abhängen "
              "(RESET, Versorgung, BOOT0, I2C, USB-C), brauchen sie. Für {c} von {t} Chips wurden sie aus den "
              "offiziellen KiCad-Symbolen übernommen; der Rest wurde nur mit dem geprüft, was nicht vom Pin-Namen "
              "abhängt. Für eine vollständige Prüfung das Projekt in KiCad 6 oder neuer öffnen, die Platine aus dem "
              "Schaltplan aktualisieren (F8) und speichern.",
        "ru": "**Плата KiCad 5:** в PCB не хранятся имена выводов, а правила, которые от них зависят (RESET, питание, "
              "BOOT0, I2C, USB-C), без них не работают. Имена взяты из официальных символов KiCad для {c} из {t} "
              "микросхем; остальные проверены только тем, что не зависит от имён выводов. Для полной проверки "
              "откройте проект в KiCad 6 или новее, обновите PCB из схемы (F8) и сохраните.",
        "zh": "**KiCad 5 电路板：**PCB 不保存每个引脚的名称，而依赖引脚名称的规则（RESET、电源、BOOT0、I2C、USB-C）"
              "需要它。已从 KiCad 官方符号中为 {t} 个芯片中的 {c} 个补全了引脚名称；其余芯片只做了与引脚名称无关的检查。"
              "要完整检查，请在 KiCad 6 或更高版本中打开项目，从原理图更新 PCB（F8）并保存。",
        "ja": "**KiCad 5 の基板:** PCB には各ピンの名前が保存されておらず、それに依存するルール（RESET、電源、BOOT0、"
              "I2C、USB-C）には名前が必要です。{t} 個のチップのうち {c} 個は KiCad 公式シンボルから名前を補いました。"
              "残りはピン名に依存しない項目だけを確認しています。すべて確認するには、KiCad 6 以降でプロジェクトを開き、"
              "回路図から PCB を更新（F8）して保存してください。",
    },
    "ui_todos": {"es": "Todos", "en": "All", "pt": "Todos", "fr": "Tous", "de": "Alle", "ru": "Все", "zh": "全部",
                 "ja": "すべて"},
    "ui_buscar": {"es": "Buscar por referencia o texto (U1, VCC, I2C...)", "en": "Search by reference or text (U1, VCC, I2C...)",
                  "pt": "Buscar por referência ou texto (U1, VCC, I2C...)", "fr": "Chercher par référence ou texte (U1, VCC, I2C...)",
                  "de": "Nach Referenz oder Text suchen (U1, VCC, I2C...)", "ru": "Поиск по обозначению или тексту (U1, VCC, I2C...)",
                  "zh": "按位号或文字搜索（U1、VCC、I2C...）", "ja": "部品番号や文字で検索（U1、VCC、I2C...）"},
    "ui_revisado": {"es": "Ya lo miré", "en": "Checked", "pt": "Já conferi", "fr": "Vérifié", "de": "Geprüft",
                    "ru": "Проверено", "zh": "已查看", "ja": "確認済み"},
    "ui_progreso": {"es": "{a} de {b} revisados", "en": "{a} of {b} checked", "pt": "{a} de {b} conferidos",
                    "fr": "{a} sur {b} vérifiés", "de": "{a} von {b} geprüft", "ru": "Проверено {a} из {b}",
                    "zh": "已查看 {a}/{b}", "ja": "{b} 件中 {a} 件確認済み"},
    "ui_copiar": {"es": "Copiar referencia (para buscarla en KiCad con Ctrl+F)",
                  "en": "Copy reference (to find it in KiCad with Ctrl+F)",
                  "pt": "Copiar referência (para achar no KiCad com Ctrl+F)",
                  "fr": "Copier la référence (pour la trouver dans KiCad avec Ctrl+F)",
                  "de": "Referenz kopieren (in KiCad mit Strg+F suchen)", "ru": "Скопировать обозначение (найти в KiCad через Ctrl+F)",
                  "zh": "复制位号（在 KiCad 中用 Ctrl+F 查找）", "ja": "部品番号をコピー（KiCad で Ctrl+F 検索用）"},
    "ui_sin_datos": {"es": "Por qué algunos chips no tienen datasheet resaltado",
                     "en": "Why some chips have no highlighted datasheet",
                     "pt": "Por que alguns chips não têm datasheet destacado",
                     "fr": "Pourquoi certaines puces n'ont pas de datasheet surlignée",
                     "de": "Warum manche Chips kein markiertes Datenblatt haben",
                     "ru": "Почему у некоторых микросхем нет выделенного даташита",
                     "zh": "为什么有些芯片没有高亮的数据手册", "ja": "一部のチップでデータシートが強調表示されない理由"},
    "ui_sin_datos_texto": {
        "es": "Chip555 resalta la página del datasheet cuando el chip tiene Chip Card o símbolo oficial de KiCad con el "
              "link. Estos chips no lo tienen (muchas veces el valor es un código de LCSC, como C14877):",
        "en": "Chip555 highlights the datasheet page when the chip has a Chip Card or an official KiCad symbol with the "
              "link. These chips have neither (often the value is an LCSC code, such as C14877):",
        "pt": "O Chip555 destaca a página do datasheet quando o chip tem Chip Card ou símbolo oficial do KiCad com o "
              "link. Estes chips não têm (muitas vezes o valor é um código da LCSC, como C14877):",
        "fr": "Chip555 surligne la page de la datasheet quand la puce a une Chip Card ou un symbole KiCad officiel avec "
              "le lien. Ces puces n'en ont pas (souvent la valeur est un code LCSC, comme C14877) :",
        "de": "Chip555 markiert die Datenblattseite, wenn der Chip eine Chip Card oder ein offizielles KiCad-Symbol mit "
              "Link hat. Diese Chips haben das nicht (oft ist der Wert ein LCSC-Code wie C14877):",
        "ru": "Chip555 выделяет страницу даташита, если у микросхемы есть Chip Card или официальный символ KiCad со "
              "ссылкой. У этих микросхем их нет (часто значение — код LCSC, например C14877):",
        "zh": "当芯片有 Chip Card 或带链接的 KiCad 官方符号时，Chip555 会高亮数据手册页面。这些芯片都没有（值常常是 LCSC 编号，如 C14877）：",
        "ja": "チップに Chip Card かリンク付きの KiCad 公式シンボルがあると、Chip555 はデータシートのページを強調表示します。"
              "これらのチップにはどちらもありません（値が C14877 のような LCSC 番号であることが多いです）："},
    "kicad_chequeos": {"es": "ERC y DRC de KiCad: {e} errores, {a} advertencias",
                       "en": "KiCad ERC and DRC: {e} errors, {a} warnings",
                       "pt": "ERC e DRC do KiCad: {e} erros, {a} avisos",
                       "fr": "ERC et DRC de KiCad : {e} erreurs, {a} avertissements",
                       "de": "ERC und DRC von KiCad: {e} Fehler, {a} Warnungen",
                       "ru": "ERC и DRC KiCad: ошибок {e}, предупреждений {a}",
                       "zh": "KiCad 的 ERC 和 DRC：{e} 个错误，{a} 个警告",
                       "ja": "KiCad の ERC・DRC：エラー {e} 件、警告 {a} 件"},
    "kicad_chequeos_texto": {
        "es": "Son los chequeos del propio KiCad (los mismos de Inspeccionar → ERC/DRC). Lo que Chip555 ya explica "
              "arriba no se repite, ni lo que excluiste en KiCad. Los textos vienen de KiCad, en su idioma.",
        "en": "These are KiCad's own checks (the same as Inspect → ERC/DRC). What Chip555 already explains above is "
              "not repeated, nor what you excluded in KiCad.",
        "pt": "São as verificações do próprio KiCad (as mesmas de Inspecionar → ERC/DRC). O que o Chip555 já explica "
              "acima não se repete, nem o que você excluiu no KiCad. Os textos vêm do KiCad, no idioma dele.",
        "fr": "Ce sont les vérifications de KiCad lui-même (Inspecter → ERC/DRC). Ce que Chip555 explique déjà plus "
              "haut n'est pas répété, ni ce que vous avez exclu dans KiCad. Les textes viennent de KiCad, dans sa langue.",
        "de": "Das sind die Prüfungen von KiCad selbst (Prüfen → ERC/DRC). Was Chip555 oben schon erklärt, wird nicht "
              "wiederholt, ebenso wenig, was du in KiCad ausgeschlossen hast. Die Texte kommen von KiCad, in seiner Sprache.",
        "ru": "Это собственные проверки KiCad (Инспекция → ERC/DRC). То, что Chip555 уже объясняет выше, и то, что вы "
              "исключили в KiCad, не повторяется. Тексты — от KiCad, на его языке.",
        "zh": "这些是 KiCad 自带的检查（检查 → ERC/DRC）。上面 Chip555 已解释的内容以及你在 KiCad 中排除的项目不会重复。文字来自 KiCad，使用其界面语言。",
        "ja": "KiCad 自身のチェック（検査 → ERC/DRC）です。上で Chip555 が説明済みのものと、KiCad で除外したものは繰り返しません。"
              "文章は KiCad の表示言語のままです。"},
    "sin_hallazgos": {"es": "Sin hallazgos.", "en": "No findings.", "pt": "Nenhum problema encontrado.",
                      "fr": "Aucun problème trouvé.", "de": "Keine Befunde.", "ru": "Замечаний нет.",
                      "zh": "未发现问题。", "ja": "指摘事項はありません。"},
    "datos_usados": {"es": "Datos usados por chip", "en": "Data used per chip", "pt": "Dados usados por chip",
                     "fr": "Données utilisées par puce", "de": "Verwendete Daten je Chip", "ru": "Данные по микросхемам",
                     "zh": "各芯片使用的数据", "ja": "チップごとの使用データ"},
    "verificados": {"es": "Símbolos que coinciden con la librería oficial de KiCad",
                    "en": "Symbols that match the official KiCad library",
                    "pt": "Símbolos que coincidem com a biblioteca oficial do KiCad",
                    "fr": "Symboles conformes à la bibliothèque officielle de KiCad",
                    "de": "Symbole, die mit der offiziellen KiCad-Bibliothek übereinstimmen",
                    "ru": "Символы, совпадающие с официальной библиотекой KiCad",
                    "zh": "与 KiCad 官方库一致的符号", "ja": "KiCad 公式ライブラリと一致するシンボル"},
    "sin_card": {"es": "Sin Chip Card ni símbolo oficial", "en": "No Chip Card or official symbol",
                 "pt": "Sem Chip Card nem símbolo oficial", "fr": "Sans Chip Card ni symbole officiel",
                 "de": "Ohne Chip Card und ohne offizielles Symbol", "ru": "Без Chip Card и официального символа",
                 "zh": "没有 Chip Card 或官方符号", "ja": "Chip Card も公式シンボルもないもの"},
    "numeros_parte": {"es": "números de parte", "en": "part numbers", "pt": "códigos de peça", "fr": "références",
                      "de": "Teilenummern", "ru": "номеров деталей", "zh": "个料号", "ja": "品番"},
    "sin_card_texto": {
        "es": "Se revisaron con las reglas generales (pines flotantes, alimentación, I2C, diodos), pero sin los "
              "máximos del datasheet:",
        "en": "They were checked with the general rules (floating pins, supplies, I2C, diodes), but without the "
              "datasheet limits:",
        "pt": "Foram revisados com as regras gerais (pinos flutuantes, alimentação, I2C, diodos), mas sem os limites "
              "do datasheet:",
        "fr": "Ils ont été vérifiés avec les règles générales (broches flottantes, alimentations, I2C, diodes), mais "
              "sans les limites de la datasheet :",
        "de": "Sie wurden mit den allgemeinen Regeln geprüft (offene Pins, Versorgung, I2C, Dioden), aber ohne die "
              "Grenzwerte aus dem Datenblatt:",
        "ru": "Они проверены общими правилами (висящие выводы, питание, I2C, диоды), но без предельных значений из "
              "даташита:",
        "zh": "已用通用规则检查（悬空引脚、电源、I2C、二极管），但没有数据手册中的极限值：",
        "ja": "一般ルール（未接続ピン、電源、I2C、ダイオード）でチェックしましたが、データシートの最大定格は"
              "使っていません："},
    "generar_cards": {
        "es": "Para que Chip555 los conozca, pídelos en https://github.com/ChuchuTEA/Chip555/issues (contribuidores: `chip555 --dev dev semillas <carpeta del proyecto>`).",
        "en": "To have Chip555 learn them, ask at https://github.com/ChuchuTEA/Chip555/issues (contributors: `chip555 --dev dev semillas <project folder>`).",
        "pt": "Para o Chip555 conhecê-los, peça em https://github.com/ChuchuTEA/Chip555/issues (colaboradores: `chip555 --dev dev semillas <pasta do projeto>`).",
        "fr": "Pour que Chip555 les connaisse, demandez-les sur https://github.com/ChuchuTEA/Chip555/issues (contributeurs : `chip555 --dev dev semillas <dossier du projet>`).",
        "de": "Damit Chip555 sie kennt, bitte unter https://github.com/ChuchuTEA/Chip555/issues anfragen (Mitwirkende: `chip555 --dev dev semillas <Projektordner>`).",
        "ru": "Чтобы Chip555 их узнал, попросите на https://github.com/ChuchuTEA/Chip555/issues (участникам: `chip555 --dev dev semillas <папка проекта>`).",
        "zh": "如需 Chip555 支持这些芯片，请在 https://github.com/ChuchuTEA/Chip555/issues 提出（贡献者：`chip555 --dev dev semillas <项目文件夹>`）。",
        "ja": "Chip555 に対応させるには https://github.com/ChuchuTEA/Chip555/issues で依頼してください（貢献者：`chip555 --dev dev semillas <プロジェクトフォルダー>`）。"},
    "sugerencias_evidencia": {"es": "Sugerencias y evidencia", "en": "Suggestions and evidence",
                              "pt": "Sugestões e evidências", "fr": "Suggestions et preuves",
                              "de": "Vorschläge und Belege", "ru": "Рекомендации и подтверждения",
                              "zh": "建议与依据", "ja": "対処方法と根拠"},
    "sugerencias": {"es": "Sugerencias", "en": "Suggestions", "pt": "Sugestões", "fr": "Suggestions",
                    "de": "Vorschläge", "ru": "Рекомендации", "zh": "建议", "ja": "対処方法"},
    "que_hacer": {"es": "Qué hacer:", "en": "What to do:", "pt": "O que fazer:", "fr": "Que faire :",
                  "de": "Was tun:", "ru": "Что сделать:", "zh": "怎么做：", "ja": "対処："},
    "datasheet_pag": {"es": "Datasheet de {p}, pág. {n}", "en": "{p} datasheet, p. {n}",
                      "pt": "Datasheet do {p}, pág. {n}", "fr": "Datasheet de {p}, p. {n}",
                      "de": "Datenblatt {p}, S. {n}", "ru": "Даташит {p}, стр. {n}", "zh": "{p} 数据手册，第 {n} 页",
                      "ja": "{p} データシート {n} ページ"},
    "pagina_datasheet": {"es": "página del datasheet", "en": "datasheet page", "pt": "página do datasheet",
                         "fr": "page de la datasheet", "de": "Datenblattseite", "ru": "страница даташита",
                         "zh": "数据手册页面", "ja": "データシートのページ"},
    "fuente": {"es": "Fuente", "en": "Source", "pt": "Fonte", "fr": "Source", "de": "Quelle", "ru": "Источник",
               "zh": "来源", "ja": "入力"},
    "simbolos_oficiales": {"es": "símbolos oficiales de KiCad", "en": "official KiCad symbols",
                           "pt": "símbolos oficiais do KiCad", "fr": "symboles officiels de KiCad",
                           "de": "offizielle KiCad-Symbole", "ru": "официальных символов KiCad",
                           "zh": "KiCad 官方符号", "ja": "KiCad 公式シンボル"},
    "con_evidencia": {"es": "hallazgos con evidencia del datasheet", "en": "findings backed by the datasheet",
                      "pt": "problemas com evidência do datasheet", "fr": "points appuyés par la datasheet",
                      "de": "Befunde mit Beleg aus dem Datenblatt", "ru": "замечаний с подтверждением из даташита",
                      "zh": "有数据手册依据的问题", "ja": "データシートの根拠がある指摘"},
    "pie": {
        "es": "Las páginas del datasheet son del fabricante y se muestran solo como referencia. Chip555 no reemplaza "
              "tu revisión ni el ERC/DRC de KiCad. Detalle completo en el .md.",
        "en": "Datasheet pages belong to the manufacturer and are shown for reference only. Chip555 does not replace "
              "your own review or KiCad's ERC/DRC. Full detail in the .md file.",
        "pt": "As páginas do datasheet são do fabricante e aparecem só como referência. O Chip555 não substitui sua "
              "revisão nem o ERC/DRC do KiCad. Detalhes completos no .md.",
        "fr": "Les pages de datasheet appartiennent au fabricant et ne sont montrées qu'à titre de référence. Chip555 "
              "ne remplace ni votre relecture ni l'ERC/DRC de KiCad. Détail complet dans le .md.",
        "de": "Die Datenblattseiten gehören dem Hersteller und dienen nur als Referenz. Chip555 ersetzt weder deine "
              "Prüfung noch ERC/DRC von KiCad. Alle Details in der .md-Datei.",
        "ru": "Страницы даташитов принадлежат производителю и показаны только для справки. Chip555 не заменяет вашу "
              "проверку и ERC/DRC KiCad. Подробности — в файле .md.",
        "zh": "数据手册页面归制造商所有，仅供参考。Chip555 不能代替你自己的检查以及 KiCad 的 ERC/DRC。完整内容见 .md 文件。",
        "ja": "データシートのページはメーカーのもので、参考として表示しています。Chip555 はご自身の確認や KiCad の "
              "ERC/DRC の代わりにはなりません。詳細は .md ファイルをご覧ください。"},
    "nota_traduccion": {
        "pt": "Os problemas e sugestões ainda estão em inglês. Quer ajudar a traduzir? github.com/ChuchuTEA/Chip555",
        "fr": "Les problèmes et suggestions sont encore en anglais. Envie d'aider à traduire ? "
              "github.com/ChuchuTEA/Chip555",
        "de": "Befunde und Vorschläge sind noch auf Englisch. Hilf beim Übersetzen: github.com/ChuchuTEA/Chip555",
        "ru": "Замечания и рекомендации пока на английском. Помогите перевести: github.com/ChuchuTEA/Chip555",
        "zh": "问题和建议目前仍为英文。欢迎帮忙翻译：github.com/ChuchuTEA/Chip555",
        "ja": "指摘と対処方法はまだ英語です。翻訳にご協力ください：github.com/ChuchuTEA/Chip555"},
    "pin": {"es": "pin", "en": "pin", "pt": "pino", "fr": "broche", "de": "Pin", "ru": "вывод", "zh": "引脚",
            "ja": "ピン"},
    # origen de la netlist
    "esquemático": {"es": "esquemático", "en": "schematic", "pt": "esquemático", "fr": "schéma", "de": "Schaltplan",
                    "ru": "схема", "zh": "原理图", "ja": "回路図"},
    "PCB": {k: "PCB" for k in IDIOMAS},
    "PCB, sin kicad-cli": {"es": "PCB, sin kicad-cli", "en": "PCB, without kicad-cli", "pt": "PCB, sem kicad-cli",
                           "fr": "PCB, sans kicad-cli", "de": "PCB, ohne kicad-cli", "ru": "PCB, без kicad-cli",
                           "zh": "PCB，无 kicad-cli", "ja": "PCB（kicad-cli なし）"},
    "netlist exportada": {"es": "netlist exportada", "en": "exported netlist", "pt": "netlist exportada",
                          "fr": "netlist exportée", "de": "exportierte Netzliste", "ru": "экспортированный нетлист",
                          "zh": "导出的网表", "ja": "エクスポートしたネットリスト"},
    # veredicto de una línea (consola)
    "ver_errores": {"es": "✗ Errores seguros: {n} — no mandes a fabricar sin mirarlos.",
                    "en": "✗ Definite errors: {n} — do not send it to the fab before looking at them.",
                    "pt": "✗ Erros certos: {n} — não mande fabricar sem olhar.",
                    "fr": "✗ Erreurs certaines : {n} — ne lancez pas la fabrication sans les regarder.",
                    "de": "✗ Sichere Fehler: {n} — nicht fertigen lassen, ohne sie anzusehen.",
                    "ru": "✗ Точных ошибок: {n} — не отправляйте плату на производство, не посмотрев их.",
                    "zh": "✗ {n} 个确定的错误 — 先查看再送去打样。",
                    "ja": "✗ 確実なエラーが {n} 件 — 確認するまで製造に出さないでください。"},
    "ver_ademas": {"es": " Además, {n} para revisar.", "en": " Plus {n} to review.", "pt": " Além disso, {n} para revisar.",
                   "fr": " En plus, {n} à vérifier.", "de": " Dazu {n} zu prüfen.", "ru": " И ещё {n} проверить.",
                   "zh": " 另有 {n} 个需检查。", "ja": " ほかに要確認が {n} 件。"},
    "ver_probables": {"es": "⚠ Sin errores seguros. Para revisar: {n} (pueden estar bien).",
                      "en": "⚠ No definite errors. To review: {n} (they may be fine).",
                      "pt": "⚠ Nenhum erro certo. Para revisar: {n} (podem estar certos).",
                      "fr": "⚠ Aucune erreur certaine. À vérifier : {n} (peut-être corrects).",
                      "de": "⚠ Keine sicheren Fehler. Zu prüfen: {n} (können in Ordnung sein).",
                      "ru": "⚠ Точных ошибок нет; проверить: {n} (возможно, всё в порядке).",
                      "zh": "⚠ 没有确定的错误；{n} 处需检查（可能没问题）。",
                      "ja": "⚠ 確実なエラーはありません。要確認が {n} 件（問題ない場合もあります）。"},
    "ver_ok": {"es": "✓ Sin errores de conexión encontrados.", "en": "✓ No wiring errors found.",
               "pt": "✓ Nenhum erro de ligação encontrado.", "fr": "✓ Aucune erreur de câblage trouvée.",
               "de": "✓ Keine Verdrahtungsfehler gefunden.", "ru": "✓ Ошибок соединений не найдено.",
               "zh": "✓ 未发现连接错误。", "ja": "✓ 配線エラーは見つかりませんでした。"},
    "version_nueva": {"es": "Hay una versión nueva de Chip555 ({v}): {url}",
                      "en": "A new version of Chip555 is available ({v}): {url}",
                      "pt": "Há uma versão nova do Chip555 ({v}): {url}",
                      "fr": "Une nouvelle version de Chip555 est disponible ({v}) : {url}",
                      "de": "Eine neue Version von Chip555 ist verfügbar ({v}): {url}",
                      "ru": "Доступна новая версия Chip555 ({v}): {url}",
                      "zh": "Chip555 有新版本（{v}）：{url}", "ja": "Chip555 の新しいバージョンがあります（{v}）：{url}"},
    # ventana del botón en KiCad (el plugin recibe estos textos en el JSON)
    "kicad_estado": {"es": "Confirmados: {c} · Para revisar: {p} · Fuente: {f} · Clic en una fila para ver el componente",
                     "en": "Confirmed: {c} · To review: {p} · Source: {f} · Click a row to see the part",
                     "pt": "Confirmados: {c} · Para revisar: {p} · Fonte: {f} · Clique numa linha para ver o componente",
                     "fr": "Confirmés : {c} · À vérifier : {p} · Source : {f} · Cliquez sur une ligne pour voir le composant",
                     "de": "Bestätigt: {c} · Zu prüfen: {p} · Quelle: {f} · Zeile anklicken, um das Bauteil zu sehen",
                     "ru": "Подтверждено: {c} · Проверить: {p} · Источник: {f} · Нажмите строку, чтобы найти компонент",
                     "zh": "已确认：{c} · 需检查：{p} · 来源：{f} · 点击一行可定位元件",
                     "ja": "確定：{c} · 要確認：{p} · 入力：{f} · 行をクリックすると部品を表示"},
    "kicad_columnas": {"es": "Nivel|Ref|Pin|Hallazgo", "en": "Level|Ref|Pin|Finding", "pt": "Nível|Ref|Pino|Problema",
                       "fr": "Niveau|Réf|Broche|Constat", "de": "Stufe|Ref|Pin|Befund", "ru": "Уровень|Обозн.|Вывод|Замечание",
                       "zh": "级别|位号|引脚|问题", "ja": "レベル|部品番号|ピン|指摘"},
    "kicad_abrir": {"es": "Abrir reporte completo", "en": "Open full report", "pt": "Abrir relatório completo",
                    "fr": "Ouvrir le rapport complet", "de": "Vollständigen Bericht öffnen", "ru": "Открыть полный отчёт",
                    "zh": "打开完整报告", "ja": "レポート全体を開く"},
    "kicad_cerrar": {"es": "Cerrar", "en": "Close", "pt": "Fechar", "fr": "Fermer", "de": "Schließen", "ru": "Закрыть",
                     "zh": "关闭", "ja": "閉じる"},
    "kicad_seleccionado": {"es": "Seleccionado en el PCB: {r} ({n})", "en": "Selected on the PCB: {r} ({n})",
                           "pt": "Selecionado no PCB: {r} ({n})", "fr": "Sélectionné sur le PCB : {r} ({n})",
                           "de": "Auf der Platine ausgewählt: {r} ({n})", "ru": "Выделено на плате: {r} ({n})",
                           "zh": "已在 PCB 中选中：{r}（{n}）", "ja": "PCB で選択：{r}（{n}）"},
    "kicad_no_encontrado": {"es": "No encontré ese componente en el PCB", "en": "That part is not on the PCB",
                            "pt": "Esse componente não está no PCB", "fr": "Ce composant n'est pas sur le PCB",
                            "de": "Dieses Bauteil ist nicht auf der Platine", "ru": "Этого компонента нет на плате",
                            "zh": "PCB 中没有这个元件", "ja": "その部品は PCB 上にありません"},
    "proyectos": {"es": "proyectos", "en": "projects", "pt": "projetos", "fr": "projets", "de": "Projekte",
                  "ru": "проектов", "zh": "个项目", "ja": "件のプロジェクト"},
    "explicacion": {"es": "Explicación", "en": "Explanation", "pt": "Explicação", "fr": "Explication",
                    "de": "Erklärung", "ru": "Пояснение", "zh": "说明", "ja": "解説"},
    "explicacion_aviso": {
        "es": "Escrita por {m} a partir de los hallazgos de arriba. Es IA: puede equivocarse; lo que vale son los "
              "hallazgos.",
        "en": "Written by {m} from the findings above. It is AI: it can be wrong; the findings are what counts.",
        "pt": "Escrita por {m} a partir dos problemas acima. É IA: pode errar; o que vale são os problemas.",
        "fr": "Rédigée par {m} à partir des constats ci-dessus. C'est de l'IA : elle peut se tromper ; seuls les "
              "constats font foi.",
        "de": "Von {m} aus den Befunden oben geschrieben. Es ist KI: sie kann sich irren; maßgeblich sind die "
              "Befunde.",
        "ru": "Написано {m} по замечаниям выше. Это ИИ: он может ошибаться; главное — сами замечания.",
        "zh": "由 {m} 根据上面的问题生成。这是 AI，可能出错；以问题列表为准。",
        "ja": "上の指摘をもとに {m} が作成しました。AI のため誤りがある場合があります。指摘事項を優先してください。"},
    "explicacion_error": {
        "es": "No se pudo escribir la explicación ({e}). Sin clave EXPLICAR_API_KEY se usa Ollama: ¿está abierto?",
        "en": "Could not write the explanation ({e}). Without EXPLICAR_API_KEY, Ollama is used: is it running?",
        "pt": "Não foi possível escrever a explicação ({e}). Sem EXPLICAR_API_KEY usa-se o Ollama: está aberto?",
        "fr": "Impossible d'écrire l'explication ({e}). Sans EXPLICAR_API_KEY, Ollama est utilisé : est-il lancé ?",
        "de": "Die Erklärung konnte nicht erstellt werden ({e}). Ohne EXPLICAR_API_KEY wird Ollama genutzt: läuft "
              "es?",
        "ru": "Не удалось составить пояснение ({e}). Без EXPLICAR_API_KEY используется Ollama: он запущен?",
        "zh": "无法生成说明（{e}）。没有 EXPLICAR_API_KEY 时使用 Ollama：它在运行吗？",
        "ja": "解説を作成できませんでした（{e}）。EXPLICAR_API_KEY がない場合は Ollama を使います。起動していますか？"},
}


def T(clave: str, lang: str | None = None, **kw) -> str:
    lang = lang or idioma()
    d = _T[clave]
    texto = d.get(lang) or d.get("en") or d["es"]
    return texto.format(**kw) if kw else texto
