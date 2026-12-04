"""Un PCB de KiCad 5 no guarda el nombre de los pines: el informe tiene que decirlo (antes no lo decía)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "Agent"))

from core.revision import revisar_archivo  # noqa: E402

PCB = """(kicad_pcb (version 20171130) (host pcbnew 5.1.9)
  (net 0 "") (net 1 GND) (net 2 +3V3) (net 3 /RST)
  (module Package_SO:SOIC-8 (layer F.Cu) (at 10 10)
    (fp_text reference U1 (at 0 0) (layer F.SilkS))
    (fp_text value ATtiny85-20SU (at 0 0) (layer F.Fab))
    (pad 1 smd rect (at 0 0) (size 1 1) (layers F.Cu) (net 3 /RST){pf1})
    (pad 4 smd rect (at 0 0) (size 1 1) (layers F.Cu) (net 1 GND){pf4})
    (pad 8 smd rect (at 0 0) (size 1 1) (layers F.Cu) (net 2 +3V3){pf8}))
  (module Capacitor_SMD:C_0603 (layer F.Cu) (at 20 10)
    (fp_text reference C1 (at 0 0) (layer F.SilkS))
    (fp_text value 100n (at 0 0) (layer F.Fab))
    (pad 1 smd rect (at 0 0) (size 1 1) (layers F.Cu) (net 2 +3V3){pc})
    (pad 2 smd rect (at 0 0) (size 1 1) (layers F.Cu) (net 1 GND){pc}))
)
"""


def _revisar(tmp_path, nombres):
    pf = (lambda n: f' (pinfunction "{n}") (pintype "passive")') if nombres else (lambda n: "")
    f = tmp_path / "placa.kicad_pcb"
    f.write_text(PCB.format(pf1=pf("~{RESET}/PB5"), pf4=pf("GND"), pf8=pf("VCC"), pc=pf("~")), encoding="utf-8")
    return revisar_archivo(f, avisar=lambda *_: None, guardar=False)


def test_pcb_de_kicad_5_avisa_que_faltan_los_nombres_de_pin(tmp_path, monkeypatch):
    monkeypatch.setenv("CHIP555_LANG", "es")
    r = _revisar(tmp_path, nombres=False)
    assert r.kicad5 and r.kicad5[1] == 1
    assert "Placa de KiCad 5" in r.markdown


def test_pcb_de_kicad_6_no_avisa(tmp_path, monkeypatch):
    monkeypatch.setenv("CHIP555_LANG", "es")
    r = _revisar(tmp_path, nombres=True)
    assert not r.kicad5 and "KiCad 5" not in r.markdown


def test_carpeta_de_solo_lectura_deja_el_informe_en_la_carpeta_personal(tmp_path, monkeypatch):
    import core.revision as rev
    monkeypatch.setenv("HOME", str(tmp_path / "casa"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "casa"))
    f = tmp_path / "placa.kicad_pcb"
    f.write_text(PCB.format(pf1="", pf4="", pf8="", pc=""), encoding="utf-8")
    real = rev._se_puede_escribir
    monkeypatch.setattr(rev, "_se_puede_escribir", lambda c: c != tmp_path and real(c))
    r = revisar_archivo(f, avisar=lambda *_: None, datasheets=False)
    assert r.reporte.parent == tmp_path / "casa" / "Chip555 informes" and r.reporte.exists()
