from core import card_index

from conftest import escribir_card


def test_busca_por_parte_y_no_adjunta_lo_que_no_existe(proyecto):
    escribir_card(proyecto / "chip_cards" / "pack-basics", "LM555", ["GND", "TRIG", "OUT", "RESET"], verified=True)
    assert card_index.sincronizar()["total"] == 1
    assert [c["part"] for c in card_index.buscar("¿Cuántos pines tiene el LM555?")] == ["LM555"]
    assert [c["part"] for c in card_index.buscar("pin 4 del 555")] == ["LM555"]
    assert card_index.buscar("¿Qué hace el pin 12 del STM32H743VIT6?") == []   # → NO_DATOS
    assert card_index.buscar("7805 con 0.33uF y 0.1uF") == []                  # valores no son partes


def test_variantes_se_encuentran_por_alias(proyecto):
    escribir_card(proyecto / "chip_cards" / "auto", "ATMEGA328PB-AU", ["PD3"] * 1,
                  variantes=[{"mpn": "ATMEGA328PB-AU", "package": "TQFP-32"}, {"mpn": "ATMEGA328PB-MN", "package": "VQFN-32"}])
    card_index.sincronizar()
    assert [c["part"] for c in card_index.buscar("ATMEGA328PB-MN")] == ["ATMEGA328PB-AU"]
    assert card_index.existe_parte("ATMEGA328PB-MN")


def test_verificada_gana_a_automatica(proyecto):
    escribir_card(proyecto / "chip_cards" / "auto", "LM555", ["GND"])
    escribir_card(proyecto / "chip_cards" / "pack-basics", "LM555", ["GND"], verified=True)
    card_index.sincronizar()
    assert card_index.buscar("LM555")[0]["verified"] is True


def test_sincronizar_borra_lo_que_ya_no_esta(proyecto):
    ruta = escribir_card(proyecto / "chip_cards" / "auto", "XLDO1117", ["GND"])
    card_index.sincronizar()
    ruta.unlink()
    assert card_index.sincronizar()["borradas"] == 1 and card_index.buscar("XLDO1117") == []
