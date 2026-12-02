import json

import pytest

from core import cargador
from core.card_schema import VACIA

from conftest import FIXTURES

PDF = (FIXTURES / "xldo_datasheet.pdf").read_bytes()


@pytest.mark.parametrize("modo", ["pypdf", "plumber"])
def test_extraccion_trae_las_secciones_clave(modo):
    texto, imagenes, usado = cargador.preparar_datasheet(PDF, 20000, modo)
    bajo = texto.lower()
    assert "absolute maximum" in bajo and "recommended operating" in bajo and "vout" in bajo
    assert imagenes == []


def test_modo_vision_manda_la_pagina_del_pinout_no_el_indice():
    pytest.importorskip("pypdfium2")
    paginas = cargador._paginas_plumber(PDF)
    assert cargador.es_indice(paginas[0])          # la página 1 tiene el índice
    _, imagenes, usado = cargador.preparar_datasheet(PDF, 20000, "vision")
    assert usado == "vision" and len(imagenes) == 1


def test_plumber_respeta_espacios():
    texto, _, _ = cargador.preparar_datasheet(PDF, 20000, "plumber")
    assert "Input Voltage 15 V" in texto


def nueva():
    return json.loads(json.dumps(VACIA))


def test_regla_completa_voltajes_vacios():
    texto, _, _ = cargador.preparar_datasheet(PDF, 20000, "plumber")
    c = nueva()
    hechos = cargador.rellenar_voltajes_desde_texto(c, texto)
    assert c["abs_max_ratings"]["vcc_max_v"] == 15.0
    assert (c["operating_conditions"]["vcc_min_v"], c["operating_conditions"]["vcc_max_v"]) == (2.7, 12.0)
    assert len(hechos) == 2


def test_regla_corrige_al_modelo_cuando_la_tabla_lo_contradice():
    texto, _, _ = cargador.preparar_datasheet(PDF, 20000, "plumber")
    c = nueva()
    c["abs_max_ratings"]["vcc_max_v"] = 12  # el modelo confundió operación con absoluto
    hechos = cargador.rellenar_voltajes_desde_texto(c, texto)
    assert c["abs_max_ratings"]["vcc_max_v"] == 15.0 and "corregido" in hechos[0]


@pytest.mark.parametrize("linea,valores", [
    ("Supply Voltage 18 V", [18.0]),
    ("VCC Supply Voltage 4.5 16 V", [4.5, 16.0]),
    ("Supply voltage, VCC(2) ±16 or 32 V", [16.0, 32.0]),
    ("VCC = 5 V, RL = 1 kΩ", []),                      # condición de prueba: no es un límite
])
def test_valores_de_linea(linea, valores):
    m = cargador._ETIQUETA_VCC.search(linea)
    assert cargador._valores_v(m.group("resto")) == valores


@pytest.mark.parametrize("linea", ["Differential input voltage, V (2) LM258, LM358, V",
                                   "6.3 Recommended Operating Conditions"])
def test_lineas_que_no_son_de_alimentacion(linea):
    assert cargador._ETIQUETA_VCC.search(linea) is None
