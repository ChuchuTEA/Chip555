"""Reglas del capítulo 3: MOSFET de protección, diodo del reset, pads del USB-C, divisor de realimentación, pull-ups."""
from core.kicad import Netlist
from core.reglas import ohmios, revisar_reglas


def armar(comps, redes, pines):
    c = {r: {"value": v, "mpn": "", "footprint": f, "lib": "t", "part": r} for r, (v, f) in comps.items()}
    return Netlist(c, redes, {("t", r): p for r, p in pines.items()})


def msgs(net):
    return [f"{h.nivel} {h.ref} {h.mensaje}" for h in revisar_reglas(net, None)]


DOS = {"1": ("~", "passive"), "2": ("~", "passive")}


def mosfet(fuente, drenaje):
    return armar({"Q1": ("AO3401A", "SOT-23"), "J1": ("Conn", "Conn"), "R1": ("100k", "R"), "U1": ("LDO", "SOT-23"),
                  "C1": ("10u", "C")},
                 {fuente: [("Q1", "2", "S"), ("J1", "1", "")], drenaje: [("Q1", "3", "D"), ("U1", "1", "VIN"), ("C1", "1", "")],
                  "G": [("Q1", "1", "G"), ("R1", "1", "")], "GND": [("R1", "2", ""), ("J1", "2", ""), ("C1", "2", ""), ("U1", "2", "GND")]},
                 {"Q1": {"1": ("G", "input"), "2": ("S", "passive"), "3": ("D", "passive")}, "R1": DOS, "C1": DOS,
                  "J1": DOS, "U1": {"1": ("VIN", "power_in"), "2": ("GND", "power_in")}})


def test_mosfet_de_proteccion_al_reves():
    assert any("MOSFET P de protección al revés" in m for m in msgs(mosfet("VIN_RAW", "+12V")))
    bien = mosfet("+12V", "VIN_RAW")  # fuente en la carga, drenaje en la entrada: está bien
    bien.redes = {"+12V": [("Q1", "2", "S"), ("U1", "1", "VIN"), ("C1", "1", "")],
                  "VIN_RAW": [("Q1", "3", "D"), ("J1", "1", "")], **{k: v for k, v in bien.redes.items() if k in ("G", "GND")}}
    assert not any("MOSFET" in m for m in msgs(bien))


def test_diodo_del_reset_al_reves():
    def placa(anodo, catodo):
        return armar({"D1": ("1N4148", "SOD"), "R1": ("10k", "R"), "C1": ("1u", "C"), "U1": ("MCU", "DIP")},
                     {anodo: [("D1", "2", "A")], catodo: [("D1", "1", "K")]} | {
                         "+5V": [("R1", "1", "")] + ([("D1", "2", "A")] if anodo == "+5V" else [("D1", "1", "K")]),
                         "/CLEAR": [("R1", "2", ""), ("C1", "1", ""), ("U1", "1", "CLEAR")]
                         + ([("D1", "1", "K")] if catodo == "/CLEAR" else [("D1", "2", "A")]),
                         "GND": [("C1", "2", ""), ("U1", "2", "GND")]},
                     {"D1": {"1": ("K", "passive"), "2": ("A", "passive")}, "R1": DOS, "C1": DOS,
                      "U1": {"1": ("CLEAR", "input"), "2": ("GND", "power_in")}})
    assert any("reset al revés" in m for m in msgs(placa("+5V", "/CLEAR")))
    assert not any("reset al revés" in m for m in msgs(placa("/CLEAR", "+5V")))


def test_cc_del_usb_c_en_los_pads_de_sbu():
    def placa(pad):
        return armar({"J1": ("USB_C", "USB_C_Receptacle_16P"), "R1": ("5.1k", "R")},
                     {"CC1": [("J1", pad, ""), ("R1", "1", "")], "GND": [("J1", "A1", ""), ("R1", "2", "")]},
                     {"J1": {pad: ("", "passive"), "A1": ("", "passive")}, "R1": DOS})
    assert any("llega al pad A8" in m for m in msgs(placa("A8")))
    assert not any("llega al pad" in m for m in msgs(placa("A5")))


def test_divisor_de_realimentacion():
    def placa(r_arriba):
        return armar({"U1": ("MP1584EN", "SOIC-8"), "R1": (r_arriba, "R"), "R2": ("10k", "R"), "C1": ("22u", "C")},
                     {"+3V3": [("R1", "1", ""), ("U1", "2", "SW"), ("C1", "1", "")], "FB": [("R1", "2", ""), ("R2", "1", ""), ("U1", "4", "FB")],
                      "GND": [("R2", "2", ""), ("U1", "3", "GND"), ("C1", "2", "")]},
                     {"U1": {"2": ("SW", "output"), "3": ("GND", "power_in"), "4": ("FB", "input")}, "R1": DOS, "R2": DOS, "C1": DOS})
    assert not any("divisor" in m for m in msgs(placa("31.6k")))          # 0,8 × (1 + 31,6/10) = 3,33 V
    assert any("divisor de FB da 5.00 V" in m for m in msgs(placa("52.5k")))


def test_pull_up_del_i2c_demasiado_fuerte():
    net = armar({"R1": ("470", "R"), "U1": ("BMP280", "LGA")},
                {"SDA": [("R1", "2", ""), ("U1", "1", "SDA")], "+3V3": [("R1", "1", ""), ("U1", "2", "VDD")]},
                {"R1": DOS, "U1": {"1": ("SDA", "bidirectional"), "2": ("VDD", "power_in")}})
    assert any("pull-up de SDA de 470" in m for m in msgs(net))


def test_ohmios():
    assert (ohmios("4K7"), ohmios("2.2kΩ 1%"), ohmios("100R"), ohmios("DNP")) == (4700, 2200, 100, None)


def test_fuente_partida_v_menos_en_menos_12v_no_es_alarma():
    net = armar({"U1": ("TL074", "SOIC-14"), "C1": ("100n", "C"), "C2": ("100n", "C")},
                {"+12V": [("U1", "4", "V+"), ("C1", "1", "")], "-12V": [("U1", "11", "V-"), ("C2", "1", "")],
                 "GND": [("C1", "2", ""), ("C2", "2", "")]},
                {"U1": {"4": ("V+", "power_in"), "11": ("V-", "power_in")}, "C1": DOS, "C2": DOS})
    assert not any(m.startswith("CONFIRMADO") for m in msgs(net))


def test_red_de_alimentacion_que_nada_genera():
    net = armar({"U1": ("ATmega328P-AU", "TQFP-32"), "C1": ("100n", "C"), "J4": ("Shield", "PinHeader_1x08")},
                {"5V": [("U1", "4", "VCC"), ("C1", "1", ""), ("J4", "5", "")], "GND": [("U1", "3", "GND"), ("C1", "2", "")]},
                {"U1": {"4": ("VCC", "power_in"), "3": ("GND", "power_in")}, "C1": DOS,
                 "J4": {str(i): ("", "passive") for i in range(1, 9)}})
    assert any(m.startswith("INFO") and "de dónde sale 5V" in m for m in msgs(net))


def test_capacitor_de_salida_del_ldo_por_valor():
    from core.kicad import Netlist
    from core.reglas import microfaradios, revisar_reglas

    def placa(cout):
        comps = {"U1": {"value": "AP2112K-3.3", "mpn": "", "footprint": "", "lib": "x", "part": "AP2112"},
                 "C1": {"value": "10u", "mpn": "", "footprint": "", "lib": "Device", "part": "C"},
                 "C2": {"value": cout, "mpn": "", "footprint": "", "lib": "Device", "part": "C"}}
        pines = {("x", "AP2112"): {"1": ("VIN", "power_in"), "2": ("GND", "power_in"), "5": ("VOUT", "power_out")}}
        redes = {"+5V": [("U1", "1", "VIN"), ("C1", "1", "")], "GND": [("U1", "2", "GND"), ("C1", "2", ""), ("C2", "2", "")],
                 "+3V3": [("U1", "5", "VOUT"), ("C2", "1", "")]}
        return Netlist(comps, redes, pines)

    def avisos(cout):
        return [h for h in revisar_reglas(placa(cout)) if "datasheet pide al menos" in h.mensaje]

    assert microfaradios("4u7") == 4.7 and microfaradios("100nF") == 0.1
    assert avisos("100n") and avisos("100n")[0].nivel == "PROBABLE"
    assert not avisos("1u") and not avisos("2.2uF")
    assert not avisos("raro")  # un valor que no se entiende: no opina


def _sin_fuente(nodos_5v, comps_extra, pines_extra):
    comps = {"U1": ("ATmega328P-AU", "TQFP-32"), "C1": ("100n", "C")} | comps_extra
    pines = {"U1": {"4": ("VCC", "power_in"), "3": ("GND", "power_in")}, "C1": DOS} | pines_extra
    redes = {"5V": [("U1", "4", "VCC"), ("C1", "1", "")] + nodos_5v, "GND": [("U1", "3", "GND"), ("C1", "2", "")]}
    return redes, comps, pines


def test_regla_11_puente_de_0_ohm_con_la_huella_en_el_valor_es_fuente():
    redes, comps, pines = _sin_fuente([("R1", "2", "")], {"R1": ("R_0R_22.4A_0603", "R")}, {"R1": DOS})
    redes["+5V_MAIN"] = [("R1", "1", "")]
    assert not any("de dónde sale" in m for m in msgs(armar(comps, redes, pines)))


def test_regla_11_filtro_rc_desde_un_riel_analogico_es_fuente():
    redes, comps, pines = _sin_fuente([("R1", "2", "")], {"R1": ("100R", "R")}, {"R1": DOS})
    redes["+5VA"] = [("R1", "1", "")]
    assert not any("de dónde sale" in m for m in msgs(armar(comps, redes, pines)))


def test_regla_11_varios_pines_de_un_conector_grande_son_una_entrada():
    j = {str(i): ("", "passive") for i in range(1, 41)}
    redes, comps, pines = _sin_fuente([("J1", "1", ""), ("J1", "2", ""), ("J1", "3", "")], {"J1": ("SOM", "Conn_2x20")},
                                      {"J1": j})
    assert not any("de dónde sale" in m for m in msgs(armar(comps, redes, pines)))


def test_regla_11_salida_del_regulador_interno_en_red_sin_nombre_no_avisa():
    net = armar({"U1": ("USB3310C", "QFN"), "C1": ("4u7", "C")},
                {"Net-(U1-VDD_3V3)": [("U1", "4", "VDD_3V3"), ("C1", "1", "")], "GND": [("C1", "2", "")]},
                {"U1": {"4": ("VDD_3V3", "power_in")}, "C1": DOS})
    assert not any("de dónde sale" in m for m in msgs(net))


def test_ohmios_con_la_huella_en_el_valor():
    assert (ohmios("R_10k_0402"), ohmios("R_0R_22.4A_0603"), ohmios("0R")) == (10000, 0, 0)


def test_rtc_alimentado_desde_vbat_con_vcc_a_masa_no_es_alerta_confirmada():
    pines = {"U1": {"2": ("VCC", "power_in"), "5": ("GND", "power_in"), "6": ("VBAT", "power_in")}, "C1": DOS}
    net = armar({"U1": ("DS3231MZ", "SOIC-8"), "C1": ("100n", "C")},
                {"GND": [("U1", "2", "VCC"), ("U1", "5", "GND"), ("C1", "2", "")],
                 "3V3": [("U1", "6", "VBAT"), ("C1", "1", "")]}, pines)
    m = msgs(net)
    assert not any(x.startswith("CONFIRMADO") for x in m)
    assert any("se alimenta solo desde VBAT" in x for x in m)


def test_vcc_a_masa_sin_otra_alimentacion_sigue_siendo_alerta():
    pines = {"U1": {"2": ("VCC", "power_in"), "5": ("GND", "power_in")}, "C1": DOS}
    net = armar({"U1": ("ATtiny85", "SOIC-8"), "C1": ("100n", "C")},
                {"GND": [("U1", "2", "VCC"), ("U1", "5", "GND"), ("C1", "2", "")], "3V3": [("C1", "1", "")]}, pines)
    assert any(x.startswith("CONFIRMADO") and "VCC está en GND" in x for x in msgs(net))


def test_regla_11_arduino_hecho_por_ia_con_el_5v_en_dos_pines_del_shield_sigue_avisando():
    j = {str(i): ("", "passive") for i in range(1, 9)}
    redes, comps, pines = _sin_fuente([("J4", "2", ""), ("J4", "5", "")], {"J4": ("Power", "PinHeader_1x08")}, {"J4": j})
    assert any("de dónde sale 5V" in m for m in msgs(armar(comps, redes, pines)))


def test_riel_analogico_negativo_a_menos_2v5_no_es_una_alimentacion_positiva():
    from core.reglas import _negativa, _positiva
    assert _negativa("/Sensors/A-2V5") and not _positiva("/Sensors/A-2V5")
    assert not _negativa("VCC-3V3") and _positiva("+3V3")
