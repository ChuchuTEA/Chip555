import pytest

from core import cargador

FILA = {"mpn": "XLDO1117", "fabricante": "Acme", "categoria": "LDO", "datasheet_url": "https://x/a.pdf",
        "proveedor": "test"}


@pytest.mark.parametrize("texto", [
    '```json\n{"a": 1, "b": [1, 2]}\n```',
    '{"pinout": [\n {"pin": 1, "name": "GND"}\n {"pin": 2, "name": "VOUT"},\n]}',   # falta coma, coma final
    '{"part_number": "X"\n "pinout": []}',                                          # falta coma entre claves
    '// comentario\n{"a": "texto con // barras, y comas"}',
])
def test_json_tolerante(texto):
    assert isinstance(cargador._json_de_respuesta(texto), dict)


def test_json_irreparable_falla():
    with pytest.raises(ValueError):
        cargador._json_de_respuesta("sin llaves")


def test_reintento_cuando_el_json_no_se_puede_reparar(monkeypatch):
    respuestas = iter(["esto no es json {{{", '```json\n{"pinout": [{"pin": 1, "name": "VIN"}]}\n```'])
    monkeypatch.setattr(cargador, "chat", lambda *a, **k: (next(respuestas), "ollama:fake"))
    card, backend = cargador.generar_card(FILA, "texto", 8192, 60)
    assert "JSON corregido" in backend and card["pinout"][0]["name"] == "VIN"


@pytest.mark.parametrize("data", [
    {"pinout": [{"pin": 1, "name": "GND"}, {"pin": 2, "name": "VOUT"}, {"pin": 3, "name": "VIN"}]},
    {"pinout": {"1": "GND", "2": "VOUT", "3": "VIN"}},
    {"pinout_sot223": [{"number": 1, "pin_name": "GND"}, {"number": 2, "pin_name": "VOUT"}, {"number": 3, "pin_name": "VIN"}]},
    {"packages": ["SOT-223"], "pinout": {"SOT-223": [{"pin": "1", "name": "GND"}, {"pin": "2", "name": "VOUT"},
                                                     {"pin": "3", "name": "VIN"}, {"pin": "TAB", "name": "VOUT"}]}},
    {"packages": [{"name": "SOT-223", "pins": [{"pin": 1, "name": "GND"}, {"pin": 2, "name": "VOUT"}, {"pin": 3, "name": "VIN"}]}]},
])
def test_pinout_en_cualquier_forma(data):
    card = cargador.normalizar_card(data, FILA)
    assert [(p["pin"], p["name"]) for p in card["pinout"]] == [(1, "GND"), (2, "VOUT"), (3, "VIN")]


def test_normalizacion_fuerza_lo_importante():
    card = cargador.normalizar_card({"verified": True, "source": {"url": "http://inventada"},
                                     "abs_max_ratings": {"input_voltage": "15 V"},
                                     "operating_conditions": {"supply_voltage": {"min": 2.7, "max": 12}}}, FILA)
    assert card["verified"] is False                       # nunca se autoverifica
    assert card["source"]["url"] == FILA["datasheet_url"]  # el link real, no el inventado
    assert card["abs_max_ratings"]["vcc_max_v"] == 15.0
    assert card["operating_conditions"]["vcc_min_v"] == 2.7 and card["operating_conditions"]["vcc_max_v"] == 12
