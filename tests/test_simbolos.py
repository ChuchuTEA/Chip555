"""Pinouts desde librerías de KiCad, sin IA: lectura, búsqueda por número de parte y comparación pin por pin."""
import pytest

from core import kicad
from core.simbolos import Indice, card_desde_simbolo, comparar, leer_libreria

SYM = '''(kicad_symbol_lib (version 20231120) (generator "test")
  (symbol "STM32F103C8Tx" (property "Reference" "U") (property "Footprint" "Package_QFP:LQFP-48_7x7mm_P0.5mm")
    (symbol "STM32F103C8Tx_1_1"
      (pin power_in line (at 0 0 0) (length 2) (name "VBAT") (number "1"))
      (pin input line (at 0 0 0) (length 2) (name "NRST") (number "7"))
      (pin power_in line (at 0 0 0) (length 2) (name "VSS") (number "8"))))
  (symbol "AO3400A" (property "Reference" "Q")
    (symbol "AO3400A_1_1"
      (pin input line (at 0 0 0) (length 2) (name "G") (number "1"))
      (pin passive line (at 0 0 0) (length 2) (name "S") (number "2"))
      (pin passive line (at 0 0 0) (length 2) (name "D") (number "3"))))
  (symbol "AO3401A" (extends "AO3400A") (property "Reference" "Q"))
)'''

LIB = '''EESchema-LIBRARY Version 2.4
DEF W25Q32JVSS U 0 20 Y Y 1 F N
F2 "Package_SO:SOIC-8_5.23x5.23mm_P1.27mm"
ALIAS W25Q32JVZP
DRAW
X ~CS 1 0 0 100 R 50 50 1 1 I
X DO(IO1) 2 0 0 100 R 50 50 1 1 B
X IO2 3 0 0 100 R 50 50 1 1 B
X GND 4 0 0 100 R 50 50 1 1 W
ENDDRAW
ENDDEF
'''


@pytest.fixture
def libs(tmp_path):
    (tmp_path / "MCU_Test.kicad_sym").write_text(SYM, encoding="utf-8")
    (tmp_path / "Memory_Flash.lib").write_text(LIB, encoding="utf-8")
    return Indice.oficial([tmp_path])


def test_lee_kicad_sym_y_hereda_pines(tmp_path):
    (tmp_path / "x.kicad_sym").write_text(SYM, encoding="utf-8")
    sims = leer_libreria(tmp_path / "x.kicad_sym")
    assert sims["STM32F103C8Tx"].pines["7"] == ("NRST", "input")
    assert "STM32F103C8Tx_1_1" not in sims
    assert sims["AO3401A"].pines["1"][0] == "G"  # extends


def test_lee_lib_viejo_con_alias(tmp_path):
    (tmp_path / "f.lib").write_text(LIB, encoding="utf-8")
    sims = leer_libreria(tmp_path / "f.lib")
    assert sims["W25Q32JVSS"].pines["4"] == ("GND", "power_in")
    assert sims["W25Q32JVZP"].pines["2"][0] == "DO(IO1)"


@pytest.mark.parametrize("mpn,simbolo", [("STM32F103C8T6", "STM32F103C8Tx"), ("AO3400A", "AO3400A"),
                                         ("W25Q32JVSSIQ", "W25Q32JVSS"), ("AO3401A (Q4)", "AO3401A")])
def test_busca_por_numero_de_parte(libs, mpn, simbolo):
    assert libs.buscar(mpn).nombre == simbolo


@pytest.mark.parametrize("mpn", ["Verde", "R", "XYZ9999"])
def test_no_inventa(libs, mpn):
    assert libs.buscar(mpn) is None


def test_comparar_ignora_nombres_alternativos_pero_encuentra_pines_cambiados(libs):
    flash = libs.buscar("W25Q32JVSSIQ").pines
    mio = {"1": ("~{CS}", ""), "2": ("DO", ""), "3": ("~WP", ""), "4": ("GND", "")}
    assert comparar(mio, flash) == []
    fet = libs.buscar("AO3400A").pines
    cambiado = {"1": ("S", ""), "2": ("G", ""), "3": ("D", "")}
    assert len(comparar(cambiado, fet)) == 2
    assert any("falta" in d for d in comparar({"1": ("G", ""), "2": ("S", "")}, fet))


def test_card_desde_simbolo(libs):
    card = card_desde_simbolo(libs.buscar("STM32F103C8T6"), "STM32F103C8T6")
    assert card["part_number"] == "STM32F103C8T6"
    assert [p["pin"] for p in card["pinout"]] == [1, 7, 8]
    assert card["packages"] == ["LQFP-48_7x7mm_P0.5mm"]
    assert "KiCad" in card["source"]["pinout_de"]


NETLIST = '''<?xml version="1.0"?><export version="E"><components>
<comp ref="Q1"><value>AO3400A</value><libsource lib="Mio" part="NMOS"/></comp>
<comp ref="U1"><value>STM32F103C8T6 (MCU)</value><libsource lib="Mio" part="STM32"/></comp>
<comp ref="D1"><value>Verde</value><libsource lib="Mio" part="LED"/></comp>
<comp ref="C1"><value>100n</value><libsource lib="Mio" part="C"/></comp></components>
<libparts>
<libpart lib="Mio" part="NMOS"><pins><pin num="1" name="S" type="passive"/><pin num="2" name="G" type="input"/>
  <pin num="3" name="D" type="passive"/></pins></libpart>
<libpart lib="Mio" part="STM32"><pins><pin num="1" name="VBAT"/><pin num="7" name="NRST"/><pin num="8" name="VSS"/></pins></libpart>
</libparts><nets>
<net code="1" name="+3V3"><node ref="U1" pin="1"/><node ref="C1" pin="1"/></net>
<net code="2" name="GND"><node ref="U1" pin="8"/><node ref="C1" pin="2"/><node ref="Q1" pin="1"/></net>
<net code="3" name="unconnected-(U1-NRST-Pad7)"><node ref="U1" pin="7"/></net>
</nets></export>'''


def test_revision_con_librerias_oficiales(proyecto, libs, tmp_path):
    (tmp_path / "n.xml").write_text(NETLIST, encoding="utf-8")
    hallazgos, usadas = kicad.revisar(kicad.leer_netlist(tmp_path / "n.xml"), libs)
    textos = [f"{h.nivel}|{h.ref}|{h.mensaje}" for h in hallazgos]
    assert any(t.startswith("PROBABLE|Q1|el símbolo Mio:NMOS no coincide") for t in textos)  # G y S cambiados
    assert any(t.startswith("INFO|U1|símbolo verificado") for t in textos)
    # sin card no se sabe si trae pull-up interno (el STM32 sí): se avisa, pero no como alerta confirmada
    assert any(t.startswith("PROBABLE|U1|NRST sin conectar") for t in textos)
    assert "pinout de KiCad" in usadas["U1"]
    assert not any("D1" in t for t in textos)  # un LED no es un chip


def test_cargador_toma_el_pinout_de_kicad(libs):
    from core.cargador import pinout_desde_kicad
    card = {"source": {}, "pinout": [{"pin": 1, "name": "VBAT", "desc": "batería"}, {"pin": 2, "name": "PB5"}]}
    assert pinout_desde_kicad(card, "STM32F103C8T6", indice=libs)
    assert [p["pin"] for p in card["pinout"]] == [1, 7, 8]
    assert card["pinout"][0]["desc"] == "batería"
    assert "según el modelo (sin verificar)" in card["pinout_otros_encapsulados"]
    assert not pinout_desde_kicad({"source": {}, "pinout": []}, "STM32F103C8T6", "TQFP-32", indice=libs)
    assert not pinout_desde_kicad({"source": {}, "pinout": []}, "XYZ9999", indice=libs)


def test_packs_no_redistribuyen_pinouts_de_kicad_y_la_revision_los_completa(proyecto, libs, tmp_path):
    import json
    import publicar_packs
    from core import card_index
    from conftest import escribir_card
    card = json.loads(escribir_card(tmp_path / "x", "STM32F103C8T6", ["VBAT", "NRST", "VSS"]).read_text())
    card["source"]["pinout_de"] = "KiCad MCU_Test:STM32F103C8Tx"
    publicada = publicar_packs.para_publicar(card)
    assert publicada["pinout"] == [] and card["pinout"]  # no muta el original
    publicada["abs_max_ratings"] = {"vcc_max_v": 2.0}
    publicada["confianza"] = {"nivel": "revisada", "revisores": ["tomas"]}
    (proyecto / "chip_cards" / "STM32F103C8T6.json").write_text(json.dumps(publicada), encoding="utf-8")
    card_index.sincronizar()
    (tmp_path / "n.xml").write_text(NETLIST, encoding="utf-8")
    hallazgos, usadas = kicad.revisar(kicad.leer_netlist(tmp_path / "n.xml"), libs)
    assert usadas["U1"] == "STM32F103C8T6 (revisada)"
    assert any(h.ref == "U1" and "máximo absoluto" in h.mensaje and h.nivel == "CONFIRMADO" for h in hallazgos)


def test_kicad_10_librerias_como_carpetas(tmp_path):
    """KiCad 10 guarda cada librería como carpeta .kicad_symdir, un archivo por símbolo (y extends entre archivos)."""
    d = tmp_path / "Transistor_FET.kicad_symdir"
    d.mkdir()
    (d / "AO3400A.kicad_sym").write_text('''(kicad_symbol_lib (version 20250114)
  (symbol "AO3400A" (property "Reference" "Q") (symbol "AO3400A_1_1"
    (pin input line (at 0 0 0) (length 2) (name "G") (number "1"))
    (pin passive line (at 0 0 0) (length 2) (name "S") (number "2"))
    (pin passive line (at 0 0 0) (length 2) (name "D") (number "3")))))''', encoding="utf-8")
    (d / "AO3402.kicad_sym").write_text('''(kicad_symbol_lib (version 20250114)
  (symbol "AO3402" (extends "AO3400A") (property "Reference" "Q")))''', encoding="utf-8")
    ind = Indice.oficial([tmp_path])
    assert len(ind) == 2
    s = ind.buscar("AO3400A")
    assert s.libreria == "Transistor_FET" and s.pines["1"] == ("G", "input")
    assert ind.buscar("AO3402").pines["3"][0] == "D"


def test_nombres_equivalentes_reales():
    """Casos vistos en la computadora de vuelo: no son errores."""
    assert comparar({"1": ("IO1", ""), "2": ("NC_GND", "")}, {"1": ("I/O1", ""), "2": ("GNDA", "")}) == []
    # y el que sí era error (MAX-M10S): pines 15-18 corridos
    mio = {"15": ("SDA", ""), "16": ("SCL", ""), "17": ("RSV", "")}
    ofi = {"15": ("VIO_SEL", ""), "16": ("SDA", ""), "17": ("SCL", "")}
    assert len(comparar(mio, ofi)) == 3


def test_no_compara_piezas_contra_simbolos_de_alimentacion(tmp_path):
    from core.simbolos import Indice
    (tmp_path / "power.kicad_sym").write_text(
        '(kicad_symbol_lib\n  (symbol "+3V3" (power) (pin power_in line (at 0 0 90) (length 0) (name "+3V3") (number "1")))\n)\n')
    assert Indice([tmp_path / "power.kicad_sym"]).buscar("+3V3") is None
