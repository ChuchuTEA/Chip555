"""ERC/DRC de KiCad dentro del informe: se leen los JSON de kicad-cli (formato erc.v1/drc.v1) sin necesitar KiCad."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "Agent"))

from core import kicad_erc  # noqa: E402
from core.kicad import Hallazgo  # noqa: E402

ERC = {"sheets": [{"uuid_path": "/x", "path": "/", "violations": [
    {"type": "pin_not_connected", "description": "Pin not connected", "severity": "error",
     "items": [{"uuid": "u", "description": "Symbol U1 Pin 4 [~{RESET}, Input, Line]", "pos": {"x": 1, "y": 1}}]},
    {"type": "lib_symbol_mismatch", "description": "Symbol doesn't match copy in library", "severity": "warning",
     "items": [{"uuid": "u", "description": "Symbol R3 [10k]", "pos": {"x": 1, "y": 1}}]},
    {"type": "pin_not_connected", "description": "Pin not connected", "severity": "error", "excluded": True,
     "items": [{"uuid": "u", "description": "Symbol U2 Pin 1 [NC, Passive, Line]", "pos": {"x": 1, "y": 1}}]},
]}]}
DRC = {"violations": [{"type": "clearance", "description": "Clearance violation (netclass 'Default' clearance 0.2 mm;"
                                                           " actual 0.1 mm)", "severity": "error",
                       "items": [{"uuid": "u", "description": "Pad 2 [GND] of C1 on F.Cu", "pos": {"x": 0, "y": 0}}]}],
       "unconnected_items": [{"type": "unconnected_items", "description": "Missing connection between items",
                              "severity": "error", "items": []}],
       "schematic_parity": []}


def test_lee_erc_y_drc_y_saca_lo_excluido():
    c = kicad_erc.leer_resultados(ERC, DRC)
    assert len(c) == 4  # el excluido no cuenta
    assert {"U1"} <= set().union(*(x.refs for x in c)) and ("U1", "4") in c[0].pines
    assert kicad_erc.resumen(c) == {"errores": 3, "advertencias": 1}


def test_no_repite_lo_que_chip555_ya_explica_en_ese_pin():
    c = kicad_erc.leer_resultados(ERC, DRC)
    h = [Hallazgo("PROBABLE", "U1", "RESET sin conectar: ...", "4")]
    quedan = kicad_erc.sin_repetir(c, h)
    assert len(quedan) == 3 and not any(("U1", "4") in x.pines for x in quedan)


def test_sin_kicad_cli_o_apagado_no_corre(monkeypatch, tmp_path):
    monkeypatch.setattr(kicad_erc, "buscar_kicad_cli", lambda: None)
    assert kicad_erc.correr(tmp_path / "x.kicad_pro") is None
    monkeypatch.setattr(kicad_erc, "buscar_kicad_cli", lambda: "kicad-cli")
    monkeypatch.setenv("CHIP555_SIN_ERC", "1")
    assert kicad_erc.correr(tmp_path / "x.kicad_pro") is None


def test_el_informe_trae_la_seccion_de_kicad(monkeypatch, tmp_path):
    import core.revision as rev
    monkeypatch.setenv("CHIP555_LANG", "es")
    monkeypatch.setattr(kicad_erc, "correr", lambda entrada: kicad_erc.leer_resultados(ERC, DRC))
    from test_kicad5_aviso import PCB
    f = tmp_path / "placa.kicad_pcb"
    f.write_text(PCB.format(pf1=' (pinfunction "RESET") (pintype "input")', pf4=' (pinfunction "GND") (pintype "power_in")',
                            pf8=' (pinfunction "VCC") (pintype "power_in")', pc=' (pinfunction "~") (pintype "passive")'),
                 encoding="utf-8")
    r = rev.revisar_archivo(f, avisar=lambda *_: None, datasheets=False)
    assert r.kicad_chequeos and "ERC y DRC de KiCad" in r.markdown
    html = (tmp_path / "placa_revision.html").read_text(encoding="utf-8")
    assert "clearance" in html and "Missing connection" in html


def test_kicad_en_espanol_y_sin_kicad_pro_no_corre(monkeypatch, tmp_path):
    c = kicad_erc.Chequeo("ERC", "pin_not_connected", "error", "Pin sin conectar", ["Símbolo U1 Pin 4 [RESET, Entrada]"])
    d = kicad_erc.Chequeo("DRC", "clearance", "error", "Infracción de margen", ["Pad 2 [GND] de C6 en F.Cu"])
    assert ("U1", "4") in c.pines and "C6" in d.refs
    monkeypatch.setattr(kicad_erc, "buscar_kicad_cli", lambda: "kicad-cli")
    (tmp_path / "x.kicad_pcb").write_text("(kicad_pcb)", encoding="utf-8")
    assert kicad_erc.correr(tmp_path / "x.kicad_pcb") is None  # sin .kicad_pro, las reglas serían las de fábrica
