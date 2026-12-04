"""Evidencia del datasheet: encuentra la fila del pin, la resalta y la cita en el reporte."""
import shutil

from core import evidencia, revision
from core.kicad import Hallazgo
from core.sugerencias import sugerencia

from conftest import FIXTURES
from test_reglas import PLACA

PDF = FIXTURES / "gps_inventado.pdf"


def test_terminos_del_hallazgo():
    h = Hallazgo("PROBABLE", "U24", "el símbolo X no coincide con el oficial", "",
                 ["pin 15: tu símbolo dice 'SDA', el oficial 'VIO_SEL'"])
    assert evidencia._pin_del_hallazgo(h)[0] == "VIO_SEL"
    h = Hallazgo("PROBABLE", "U24", "~RESET sin conectar: si el chip no trae pull-up", "9")
    assert "RESET_N" in evidencia._pin_del_hallazgo(h)  # los datasheets lo escriben de mil formas
    h = Hallazgo("PROBABLE", "U24", "la red /V_BCKP alimenta U24.V_BCKP y no tiene ningún capacitor: falta desacoplo")
    assert "V_BCKP" in evidencia._pin_del_hallazgo(h)


def test_encuentra_la_fila_y_no_el_indice(tmp_path):
    pagina, frase, img = evidencia.buscar_en_pdf(PDF, ["VIO_SEL"], ["pin", "description"], tmp_path / "x.png")
    assert pagina == 2  # la página 1 es el índice
    assert frase.startswith("15 VIO_SEL") and "leave open for 3.3 V" in frase
    assert img.exists() and img.stat().st_size > 1000


def test_reporte_con_evidencia_y_sugerencias(proyecto, tmp_path):
    pcb = tmp_path / "gps.kicad_pcb"
    pcb.write_text(PLACA.replace('(pad "4" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "unconnected-(U4-NRST-Pad4)") '
                                 '(pinfunction "NRST")', '(pad "4" smd rect (at 0 0) (size 1 1) (layers "F.Cu") '
                                 '(net "unconnected-(U4-RESET-Pad4)") (pinfunction "RESET")'), encoding="utf-8")
    cache = tmp_path / "cache"
    cache.mkdir()
    shutil.copy(PDF, cache / "STM32F030F4P6.pdf")  # el "datasheet" de U4
    viejo = evidencia.CACHE
    evidencia.CACHE = cache
    try:
        r = revision.revisar_archivo(pcb, avisar=lambda m: None)
    finally:
        evidencia.CACHE = viejo
    html = (tmp_path / "gps_revision.html").read_text(encoding="utf-8")
    assert "Datasheet de STM32F030F4P6, pág. 2" in html and "Internal pull-up" in html
    assert "src='gps_revision_archivos/" in html
    assert "Qué hacer:</b> Gira el diodo" in html  # cada hallazgo trae su sugerencia; sin lista repetida
    assert "## Sugerencias y evidencia" in r.markdown


def test_cada_tipo_de_hallazgo_tiene_sugerencia():
    for m in ["~RESET sin conectar: si el chip", "[ALERTA] diodo al revés: ánodo", "SDA (SDA) sin resistencia de pull-up",
              "la red X alimenta U1.VDD y no tiene ningún capacitor: falta desacoplo",
              "el símbolo A:B no coincide con el oficial C:D en 2 pin(es)", "salida VOUT (+3V3) sin capacitor",
              "[ALERTA] el pin de masa GND está en +5V", "BOOT0 solo está en la etiqueta X"]:
        assert sugerencia(Hallazgo("PROBABLE", "U1", m)), m
