"""Revisiones del ruteo: ancho de pista contra la corriente declarada y largo de los pares USB."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "Agent"))

from core.intencion import Intencion  # noqa: E402
from core.pistas import ancho_minimo_ipc2221, leer_pistas, pares_usb, revisar_pistas  # noqa: E402

PCB = """(kicad_pcb (version 20260206)
  (segment (start 0 0) (end 10 0) (width 0.25) (layer "F.Cu") (net "+5V") (uuid "a"))
  (segment (start 10 0) (end 20 0) (width 1.5) (layer "F.Cu") (net "+5V") (uuid "b"))
  (segment (start 0 5) (end 30 5) (width 0.2) (layer "F.Cu") (net "USB_D+") (uuid "c"))
  (segment (start 0 6) (end 27 6) (width 0.2) (layer "F.Cu") (net "USB_D-") (uuid "d"))
  (arc (start 0 0) (mid 1 1) (end 2 0) (width 0.2) (layer "B.Cu") (net "ARCO") (uuid "e"))
)
"""


def test_ipc2221_da_los_valores_conocidos():
    assert abs(ancho_minimo_ipc2221(1, True) - 0.30) < 0.02     # 1 A, capa externa, 1 oz: ~0,3 mm
    assert ancho_minimo_ipc2221(1, False) > ancho_minimo_ipc2221(1, True)  # adentro disipa peor


def test_lee_largos_anchos_y_arcos(tmp_path):
    f = tmp_path / "p.kicad_pcb"
    f.write_text(PCB, encoding="utf-8")
    p = leer_pistas(f)
    assert p["+5V"].largo == 20 and p["+5V"].anchos == {"F.Cu": 0.25}
    assert abs(p["ARCO"].largo - 3.1416) < 0.01  # media vuelta de radio 1
    assert pares_usb(p) == [("USB_D+", "USB_D-")]


def test_avisa_pista_angosta_solo_con_corriente_declarada_y_par_usb_desparejo(tmp_path):
    f = tmp_path / "p.kicad_pcb"
    f.write_text(PCB, encoding="utf-8")
    sin = revisar_pistas(f)
    assert [h.nivel for h in sin] == ["INFO"] and "3.0 mm" in sin[0].mensaje
    con = revisar_pistas(f, Intencion(rieles={"+5V": {"tension": 5, "corriente": 2}}))
    angosta = [h for h in con if "más angosta" in h.mensaje]
    assert angosta and angosta[0].nivel == "PROBABLE" and "0.25 mm" in angosta[0].mensaje
