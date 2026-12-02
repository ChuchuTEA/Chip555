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
