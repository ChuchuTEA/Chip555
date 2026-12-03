"""El lector de KiCad sobre una placa de prueba con errores sembrados a propósito."""
import json

import pytest

from core import card_index, kicad

from conftest import FIXTURES, RAIZ


@pytest.fixture
def placa(proyecto):
    cards = proyecto / "chip_cards" / "pack-basics"
    cards.mkdir(parents=True)
    (cards / "LM555.json").write_text((RAIZ / "chip_cards" / "pack-basics" / "LM555.json").read_text(encoding="utf-8"),
                                      encoding="utf-8")
    bmp = json.loads((RAIZ / "evals" / "golden" / "BMP280.json").read_text(encoding="utf-8"))
    bmp.pop("_golden")
    bmp.update(schema_version="1.0", verified=False, interfaces={}, decoupling_and_layout=[], common_pitfalls=[],
               abs_max_ratings={"vcc_max_v": 4.25}, operating_conditions={"vcc_min_v": 1.71, "vcc_max_v": 3.6},
               confianza={"nivel": "revisada", "revisores": ["tomas"]})
    (cards / "BMP280.json").write_text(json.dumps(bmp), encoding="utf-8")
    card_index.sincronizar()
    return kicad.revisar(kicad.leer_netlist(FIXTURES / "placa_prueba.xml"))


def textos(hallazgos, nivel):
    return [f"{h.ref}:{h.pin}:{h.mensaje}" for h in hallazgos if h.nivel == nivel]


def test_reset_flotante_es_alerta_confirmada(placa):
    assert any("U1:4" in t and "RESET" in t for t in textos(placa[0], "CONFIRMADO"))


def test_sensor_de_3v3_en_5v_supera_el_maximo(placa):
    assert any("U2:8" in t and "5.0 V" in t and "máximo absoluto" in t for t in textos(placa[0], "CONFIRMADO"))


def test_simbolo_que_no_coincide_con_el_datasheet(placa):
    probables = textos(placa[0], "PROBABLE")
    assert any("U1:5" in t and "DISCH" in t and "CONT" in t for t in probables)   # pines 5 y 7 cruzados


def test_card_generada_por_ia_no_da_alertas_confirmadas(proyecto):
    cards = proyecto / "chip_cards" / "auto"
    cards.mkdir(parents=True)
    bmp = json.loads((RAIZ / "evals" / "golden" / "BMP280.json").read_text(encoding="utf-8"))
    bmp.pop("_golden")
    bmp.update(schema_version="1.0", verified=False, interfaces={}, decoupling_and_layout=[], common_pitfalls=[],
               abs_max_ratings={"vcc_max_v": 4.25}, operating_conditions={})
    (cards / "BMP280.json").write_text(json.dumps(bmp), encoding="utf-8")
    card_index.sincronizar()
    hallazgos, usadas = kicad.revisar(kicad.leer_netlist(FIXTURES / "placa_prueba.xml"))
    assert usadas["U2"] == "BMP280 (generada)"
    supera = [h for h in hallazgos if h.ref == "U2" and "máximo absoluto" in h.mensaje]
    assert supera and all(h.nivel == "PROBABLE" and "sin revisar" in h.mensaje for h in supera)


def test_niveles_de_confianza():
    from core.card_schema import nivel_confianza, sumar_revisor
    card = {"verified": False}
    assert nivel_confianza(card) == "generada"
    assert sumar_revisor(card, "tomas", "2026-12-02") == "revisada"
    assert sumar_revisor(card, "Tomas", "2026-12-03") == "revisada"  # la misma persona no cuenta dos veces
    assert sumar_revisor(card, "david", "2026-12-03") == "verificada"
    assert nivel_confianza({"verified": True}) == "verificada"


def test_i2c_sin_pull_up(placa):
    assert any("U2:" in t and "pull-up" in t for t in textos(placa[0], "PROBABLE"))


def test_componente_sin_card_es_info(placa):
    assert any("U3" in t for t in textos(placa[0], "INFO"))


def test_lo_que_esta_bien_no_se_reporta(placa):
    todo = " ".join(f"{h.ref}:{h.pin}" for h in placa[0])
    assert "U1:8" not in todo   # VCC del 555 a 5 V con capacitor: correcto
    assert "U1:2" not in todo


@pytest.mark.parametrize("red,v", [("+3V3", 3.3), ("/+5V", 5.0), ("VCC_3.3V", 3.3), ("12V_IN", 12.0),
                                   ("GND", None), ("/SDA", None), ("+1V8", 1.8)])
def test_voltaje_de_red(red, v):
    assert kicad.voltaje_de_red(red) == v


@pytest.mark.parametrize("valor,parte", [("LMR33630ADDAR (5 V)", "LMR33630ADDAR"), ("BAT54C", "BAT54C"),
                                         ("MS5611-01BA03 (baro 1, I2C2", "MS5611-01BA03"), ("", "")])
def test_numero_de_parte(valor, parte):
    assert kicad.numero_de_parte(valor) == parte


def test_aprobar_card_suma_revisores(proyecto, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("aprobar_card", RAIZ / "dev" / "aprobar_card.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from core import cargador
    monkeypatch.setattr(mod, "REVISAR_DIR", proyecto / "chip_cards_revisar")
    monkeypatch.setattr(mod, "AUTO_DIR", proyecto / "chip_cards" / "auto")
    monkeypatch.setattr(mod, "CARDS_DIR", proyecto / "chip_cards")
    monkeypatch.setattr(mod, "ESTADO_DB", proyecto / "no_existe.db")
    monkeypatch.setattr(mod, "ROOT", proyecto)
    rev = proyecto / "chip_cards_revisar" / "Acme" / "XYZ1.json"
    rev.parent.mkdir(parents=True)
    card = {"schema_version": "1.0", "part_number": "XYZ1", "manufacturer": "Acme", "category": "", "packages": [],
            "verified": False, "source": {}, "abs_max_ratings": {}, "operating_conditions": {}, "interfaces": {},
            "decoupling_and_layout": [], "pinout": [], "common_pitfalls": []}
    rev.write_text(json.dumps(card), encoding="utf-8")
    assert mod.main(["XYZ1", "--revisor", "tomas"]) == 0
    movida = proyecto / "chip_cards" / "auto" / "Acme" / "XYZ1.json"
    assert json.loads(movida.read_text(encoding="utf-8"))["confianza"]["nivel"] == "revisada"
    assert mod.main(["XYZ1", "--revisor", "david"]) == 0
    assert json.loads(movida.read_text(encoding="utf-8"))["confianza"]["nivel"] == "verificada"
    assert mod.main(["NOEXISTE"]) == 1


def test_card_de_ia_que_no_coincide_con_el_simbolo_no_acusa_al_simbolo(proyecto):
    """Una card generada y sin revisar que contradice tu símbolo puede ser la equivocada: un solo aviso INFO."""
    cards = proyecto / "chip_cards" / "auto"
    cards.mkdir(parents=True)
    lm = json.loads((RAIZ / "chip_cards" / "pack-basics" / "LM555.json").read_text(encoding="utf-8"))
    lm.update(verified=False, confianza={})
    (cards / "LM555.json").write_text(json.dumps(lm), encoding="utf-8")
    card_index.sincronizar()
    hallazgos, usadas = kicad.revisar(kicad.leer_netlist(FIXTURES / "placa_prueba.xml"))
    u1 = [h for h in hallazgos if h.ref == "U1"]
    assert not any("la card dice" in h.mensaje for h in u1)
    assert any(h.nivel == "INFO" and "no coincide con tu símbolo" in h.mensaje for h in u1)
