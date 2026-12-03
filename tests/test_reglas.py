"""Reglas sin IA sobre una placa chica leída desde un .kicad_pcb (formato KiCad 10: (net "nombre"))."""
import copy

import pytest

from core.kicad_pcb import leer_pcb, nombre_de_pin
from core.reglas import base, revisar_reglas


def fp(ref, valor, pads, footprint="Pkg:X"):
    p = "".join(f'(pad "{n}" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "{red}") (pinfunction "{f}") '
                f'(pintype "{t}"))' for n, red, f, t in pads)
    return (f'(footprint "{footprint}" (layer "F.Cu") (property "Reference" "{ref}") (property "Value" "{valor}") '
            f'{p})')


PLACA = "(kicad_pcb (version 20260206) (generator \"pcbnew\") " + " ".join([
    fp("U1", "AP2112K-3.3 (LDO)", [("1", "+5V", "VIN_1", "power_in"), ("2", "GND", "GND_2", "power_in"),
                                   ("3", "+5V", "EN_3", "input"), ("5", "+3V3", "VOUT_5", "power_out")]),
    fp("U2", "BMP280", [("1", "GND", "GND", "passive"), ("8", "+3V3", "VDD", "passive"), ("3", "SDA", "SDI", "passive"),
                        ("4", "SCL", "SCK", "passive"), ("5", "unconnected-(U2-CSB-Pad5)", "CSB", "passive")]),
    fp("U3", "MCP1700T-3302E", [("1", "GND", "GND", "passive"), ("2", "+3V3", "VOUT", "passive"),
                                ("3", "+5V", "VIN", "passive")]),
    fp("U4", "STM32F030F4P6", [("4", "unconnected-(U4-NRST-Pad4)", "NRST", "passive"), ("16", "+3V3", "VDD", "passive"),
                               ("15", "GND", "VSS", "passive"), ("17", "SDA", "PA10", "passive"),
                               ("18", "SCL", "PA9", "passive"), ("1", "BOOT_SOLA", "BOOT0", "passive")]),
    fp("D1", "SS34", [("1", "GND", "K", "passive"), ("2", "+5V", "A", "passive")]),
    fp("D2", "Verde", [("1", "GND", "K", "passive"), ("2", "+3V3", "A", "passive")], "LED_SMD:LED_0603"),
    fp("D3", "PESD5V0S1BA", [("1", "GND", "K", "passive"), ("2", "SDA", "A", "passive")]),
    fp("C1", "10u", [("1", "+5V", "", "passive"), ("2", "GND", "", "passive")]),
    fp("C2", "100n", [("1", "+3V3", "", "passive"), ("2", "GND", "", "passive")]),
]) + ")"


@pytest.fixture
def placa(tmp_path):
    (tmp_path / "p.kicad_pcb").write_text(PLACA, encoding="utf-8")
    return leer_pcb(tmp_path / "p.kicad_pcb")


def textos(net):
    return [f"{h.nivel}|{h.ref}|{h.pin}|{h.mensaje}" for h in revisar_reglas(net)]


def test_lee_el_pcb(placa):
    assert placa.componentes["U1"]["value"] == "AP2112K-3.3 (LDO)"
    assert ("U1", "5", "VOUT") in placa.redes["+3V3"]
    assert placa.libparts[("pcb", "U1")]["1"] == ("VIN", "power_in")


@pytest.mark.parametrize("f,pad,nombre", [("PE2_1", "1", "PE2"), ("VDD", "8", "VDD"), ("D+_A6", "A6", "D+"),
                                          ("OUT_12", "1", "OUT_12")])
def test_nombre_de_pin(f, pad, nombre):
    assert nombre_de_pin(f, pad) == nombre


@pytest.mark.parametrize("n,b", [("~{RESET}", "RESET"), ("SCLK/SCL", "SCLK"), ("PA13 (SWDIO)", "PA13"), ("", "")])
def test_base(n, b):
    assert base(n) == b


def test_diodo_al_reves_es_alerta(placa):
    t = textos(placa)
    assert any(x.startswith("CONFIRMADO|D1|2|[ALERTA] diodo al revés") for x in t)
    assert not any("|D2|" in x for x in t)  # un LED no
    assert not any("|D3|" in x for x in t)  # un ESD bidireccional no


def test_reset_flotante_y_etiqueta_sola(placa):
    t = textos(placa)
    assert any(x.startswith("PROBABLE|U4|4|NRST sin conectar") for x in t)
    assert any(x.startswith("PROBABLE|U4|1|BOOT0 solo está en la etiqueta BOOT_SOLA") for x in t)
    assert any(x.startswith("PROBABLE|U2|5|CSB sin conectar") for x in t)


def test_i2c_sin_pull_up(placa):
    t = textos(placa)
    assert sum("sin resistencia de pull-up" in x for x in t) == 2  # una vez por red, no por chip


def test_dos_salidas_en_la_misma_red(placa):
    # U1 tiene VOUT power_out; si U3 también, se pelean en +3V3
    placa.libparts[("pcb", "U1")]["5"] = ("VOUT", "output")
    placa.libparts[("pcb", "U3")]["2"] = ("VOUT", "output")
    assert any("dos salidas (U1, U3)" in x for x in textos(placa))
    # flags open-drain en la misma red: es válido (wired-OR)
    placa.libparts[("pcb", "U1")]["5"] = ("FLG", "output")
    placa.libparts[("pcb", "U3")]["2"] = ("FLG", "output")
    assert not any("dos salidas" in x for x in textos(placa))


def test_alimentacion_cruzada_y_flotante(placa):
    n = copy.deepcopy(placa)
    n.redes["GND"].remove(("U2", "1", "GND"))
    n.redes["+3V3"].append(("U2", "1", "GND"))
    n.redes["+3V3"].remove(("U4", "16", "VDD"))
    n.redes["unconnected-(U4-VDD-Pad16)"] = [("U4", "16", "VDD")]
    t = textos(n)
    assert any(x.startswith("CONFIRMADO|U2|1|[ALERTA] el pin de masa GND está en +3V3") for x in t)
    assert any(x.startswith("CONFIRMADO|U4|16|[ALERTA] pin de alimentación VDD sin conectar") for x in t)


def test_desacoplo_y_salida_de_regulador(placa):
    n = copy.deepcopy(placa)
    n.redes["+3V3"] = [x for x in n.redes["+3V3"] if x[0] != "C2"]
    t = textos(n)
    assert any("la red +3V3 alimenta" in x and "falta desacoplo" in x for x in t)
    assert any(x.startswith("PROBABLE|U1|5|salida VOUT (+3V3) sin capacitor") for x in t)


def test_simbolos_todo_passive(placa):
    assert any(x.startswith("INFO|U2, U4|") and "passive" in x for x in textos(placa))


def test_placa_bien_hecha_no_tiene_alertas(placa):
    n = copy.deepcopy(placa)
    for d in ("D1",):
        n.componentes.pop(d)
    assert not [x for x in textos(n) if x.startswith("CONFIRMADO")]


def test_supply_menos_en_gnd_no_es_error(placa):
    placa.redes["GND"].append(("U2", "9", "SUPPLY-"))
    placa.libparts[("pcb", "U2")]["9"] = ("SUPPLY-", "power_in")
    assert not any("SUPPLY-" in x for x in textos(placa))


CIRCUITO = "(kicad_pcb (version 20260206) (generator \"pcbnew\") " + " ".join([
    fp("U1", "STM32F103C8T6", [("1", "+3V3", "VDD", "power_in"), ("2", "GND", "VSS", "power_in"),
                               ("3", "OSC_IN", "PD0", "input"), ("4", "OSC_OUT", "PD1", "output"),
                               ("5", "BOOT0_NET", "BOOT0", "input"), ("6", "UART_TX", "PA9", "output")]),
    fp("U2", "CH340C", [("1", "+5V", "VCC", "power_in"), ("2", "GND", "GND", "power_in"),
                        ("3", "UART_TX", "RXD", "input")]),
    fp("Y1", "8MHz", [("1", "OSC_IN", "1", "passive"), ("2", "OSC_OUT", "2", "passive")], "Crystal:Crystal_SMD_3225"),
    fp("C1", "12p", [("1", "OSC_IN", "", "passive"), ("2", "GND", "", "passive")]),
    fp("J1", "USB_C", [("A5", "CC1", "CC1", "bidirectional"), ("B5", "CC2", "CC2", "bidirectional"),
                       ("A6", "USB_DP", "D+", "bidirectional")]),
    fp("R1", "5k1", [("1", "CC1", "", "passive"), ("2", "GND", "", "passive")]),
    fp("SW1", "BOOT", [("1", "BOOT0_NET", "", "passive"), ("2", "+3V3", "", "passive")]),
    fp("U3", "USB2514", [("1", "+3V3", "VDD", "power_in"), ("2", "USB_DP", "DP", "bidirectional")]),
    fp("C2", "100n", [("1", "+3V3", "", "passive"), ("2", "GND", "", "passive")]),
    fp("C3", "100n", [("1", "+5V", "", "passive"), ("2", "GND", "", "passive")]),
]) + ")"


@pytest.fixture
def circuito(tmp_path):
    (tmp_path / "c.kicad_pcb").write_text(CIRCUITO, encoding="utf-8")
    return leer_pcb(tmp_path / "c.kicad_pcb")


def test_reglas_de_circuito(circuito):
    t = textos(circuito)
    assert any(x.startswith("PROBABLE|Y1|2|el cristal no tiene capacitor de carga en OSC_OUT") for x in t)
    assert not any(x.startswith("PROBABLE|Y1|1|") for x in t)  # OSC_IN sí tiene su capacitor
    assert any(x.startswith("PROBABLE|J1|B5|CC2 (CC2) sin resistencia") for x in t)
    assert not any("|J1|A5|" in x for x in t)  # CC1 tiene su 5,1 kΩ
    assert any(x.startswith("PROBABLE|U1|5|BOOT0 (BOOT0_NET) sin resistencia a masa") for x in t)
    assert any("UART_TX une U2 (5 V) con U1 (3.3 V)" in x for x in t)
    assert any(x.startswith("INFO|J1|") and "sin protección ESD" in x for x in t)


def test_reglas_de_circuito_bien_hechas_no_avisan(circuito):
    circuito.redes["OSC_OUT"].append(("C9", "1", ""))
    circuito.redes["CC2"].append(("R9", "1", ""))
    circuito.redes["BOOT0_NET"].append(("R8", "1", ""))
    circuito.redes["UART_TX"].append(("R7", "1", ""))  # divisor / resistencia serie
    circuito.redes["USB_DP"].append(("D9", "1", ""))
    circuito.componentes["D9"] = {"value": "USBLC6-2SC6", "mpn": "", "footprint": "", "lib": "pcb", "part": "D9"}
    t = textos(circuito)
    assert not any(k in x for x in t for k in ("cristal", "CC2", "BOOT0", "une U2", "ESD"))


def test_diodo_de_rueda_libre_al_reves_caso_real(tmp_path):
    """Caso real (techana/psu-breakout v2.1): placa generada por script, sin nombres de pin. El pad 1 de un diodo
    es el cátodo (convención de KiCad): D8 con el cátodo a masa y el ánodo en el nodo SW del LM2678."""
    pcb = "(kicad_pcb (version 20240108) " + " ".join([
        fp("U1", "LM2678", [("1", "+12V", "", "passive"), ("2", "G3_SW", "", "passive"), ("3", "GND", "", "passive")]),
        fp("L1", "33uH", [("1", "G3_SW", "", "passive"), ("2", "+5V", "", "passive")]),
        fp("D8", "SK54", [("1", "GND", "", "passive"), ("2", "G3_SW", "", "passive")], "Diode_THT:D_DO-201AD"),
        fp("D9", "SK54", [("1", "G3_SW", "", "passive"), ("2", "GND", "", "passive")], "Diode_THT:D_DO-201AD"),
    ]) + ")"
    (tmp_path / "psu.kicad_pcb").write_text(pcb, encoding="utf-8")
    t = textos(leer_pcb(tmp_path / "psu.kicad_pcb"))
    assert any(x.startswith("CONFIRMADO|D8|2|[ALERTA] diodo al revés: ánodo en el nodo de conmutación G3_SW") for x in t)
    assert not any("|D9|" in x for x in t)  # el bien puesto no avisa
