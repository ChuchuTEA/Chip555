import pytest

from core import cargador


@pytest.mark.parametrize("paquete,esperado", [
    ("TQFP-32", {32}), ("32A", {32}), ("28P3", {28}), ("8L SOIC", {8}), ("SOIC-8", {8}),
    ("SOT-223", {3, 4}), ("TO-252", {2, 3}), ("SOT-23-5", {5}), ("TO-220", {3, 5}),
])
def test_pines_esperados(paquete, esperado):
    assert cargador.pines_esperados([paquete]) == esperado


def card(pines, paquetes):
    return {"pinout": [{"pin": i, "name": n} for i, n in enumerate(pines, 1)], "packages": paquetes}


def test_card_completa_pasa():
    assert cargador.chequear_completitud(card(["GND/ADJ", "VOUT", "VIN"], ["SOT-223", "TO-252", "8L SOIC"])) == []


def test_card_cortada_se_rechaza():
    problemas = cargador.chequear_completitud(card(["PD3", "PD4", "GND", "VCC", "GND", "VCC", "PB6", "PB7"],
                                                   ["32A", "28P3"]))
    assert any("incompleta" in p for p in problemas)


def test_puerto_repetido_se_rechaza():
    assert any("PB5" in p for p in cargador.chequear_completitud(card(["PB5", "PB4", "PB5"], [])))


def test_pinout_vacio_se_rechaza():
    assert cargador.chequear_completitud(card([], ["SOIC-8"])) == ["pinout vacío"]


@pytest.mark.parametrize("paquete,familia,n", [
    ("TQFP-32_7x7x08P", "tqfp", 32), ("SOP-8_150mil", "sop", 8), ("QFN-32-EP(5x5)", "qfn", 32),
    ("DIP-28", "dip", 28), ("SOT-223", "sot", None), ("", "", None),
])
def test_objetivo(paquete, familia, n):
    assert cargador.objetivo(paquete) == (familia, n)


def test_ajusta_al_encapsulado_objetivo():
    c = {"packages": ["TQFP-32", "PDIP-28"],
         "pinout": [{"pin": i, "name": f"Q{i}"} for i in range(1, 33)],
         "pinout_otros_encapsulados": {"PDIP-28": [{"pin": i, "name": f"D{i}"} for i in range(1, 29)]}}
    c = cargador.ajustar_a_paquete(c, "DIP-28")
    assert len(c["pinout"]) == 28 and c["pinout"][0]["name"] == "D1"
    assert any(len(v) == 32 for v in c["pinout_otros_encapsulados"].values())


def test_cantidad_exacta_si_se_conoce_el_encapsulado():
    assert cargador.chequear_completitud(card(["A"] * 28, ["TQFP-32", "PDIP-28"]), "TQFP-32")
    assert cargador.chequear_completitud(card([f"P{i}" for i in range(32)], ["TQFP-32"]), "TQFP-32") == []


def test_prompt_dirigido():
    t = cargador.instruccion_paquete("TQFP-32_7x7x08P")
    assert "TQFP-32" in t and "exactly 32" in t
    assert cargador.instruccion_paquete("") == ""


def test_pad_termico_no_cuenta_como_pin_de_mas():
    nombres = [f"P{i}" for i in range(1, 33)]
    assert cargador.chequear_completitud(card(nombres + ["GND"], ["QFN-32"])) == []      # 33 = 32 + pad
    assert cargador.chequear_completitud(card(nombres + ["EP"], ["VQFN-32"])) == []
    assert cargador.chequear_completitud(card(nombres[:30], ["QFN-32"]))                  # cortada: se rechaza
    assert cargador.chequear_completitud(card(nombres + ["P33"], ["QFN-32"]))             # 33 de verdad: se rechaza
