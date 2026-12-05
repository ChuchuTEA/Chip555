"""Capítulo 9.3: las redes críticas quedan para vos, y los rieles con corriente van con el ancho de IPC-2221."""
import placa_juguete
from core import intencion
from core.kicad import Netlist
from core.ruteo import cli, criticas, modelo, rutear


def _net():
    comps = {"U1": {"value": "STM32F103", "footprint": "LQFP-48"}, "Y1": {"value": "8MHz", "footprint": "Crystal_SMD"},
             "U2": {"value": "TPS62130", "footprint": "QFN-16"}, "AE1": {"value": "Antenna", "footprint": "ANT"},
             "J1": {"value": "USB_C", "footprint": "USB_C"}, "R1": {"value": "10k", "footprint": "R_0603"}}
    redes = {"USB_D+": [("J1", "A6", "D+"), ("U1", "33", "PA12")], "USB_D-": [("J1", "A7", "D-"), ("U1", "32", "PA11")],
             "/LVDS_P": [("U1", "1", "A"), ("R1", "1", "")], "/LVDS_N": [("U1", "2", "B"), ("R1", "2", "")],
             "OSC_IN": [("Y1", "1", "1"), ("U1", "5", "OSC_IN")], "GND": [("Y1", "2", "2"), ("U1", "8", "VSS")],
             "Net-(U2-FB)": [("U2", "5", "FB"), ("R1", "1", "")], "RF": [("AE1", "1", "A"), ("U1", "9", "RF")],
             "+5V": [("J1", "A4", "VBUS"), ("U2", "1", "VIN")], "-12V": [("U2", "2", "X"), ("R1", "2", "")],
             "+12V": [("U2", "3", "Y"), ("R1", "1", "")], "VMOT": [("U2", "4", "Z"), ("R1", "2", "")],
             "SDA": [("U1", "20", "PB7"), ("R1", "1", "")], "unconnected-(U2-FB-Pad9)": [("U2", "9", "FB")]}
    return Netlist(comps, redes)


def test_detecta_lo_delicado_y_nada_mas(tmp_path):
    (tmp_path / "chip555.toml").write_text('[rieles]\nVMOT = { tension = 12, corriente = 3 }\n'
                                           'SDA = { corriente = 0.01 }\n', encoding="utf-8")
    d = criticas.detectar_en(_net(), intencion.leer(tmp_path))
    assert d["USB_D+"] == d["USB_D-"] == "par USB"
    assert d["/LVDS_P"] == d["/LVDS_N"] == "par diferencial"
    assert d["OSC_IN"] == "cristal Y1"
    assert d["Net-(U2-FB)"] == "realimentación de U2"
    assert d["RF"] == "antena AE1"
    assert d["VMOT"] == "riel de 3 A"
    # masa, rieles positivos/negativos (no son pares +/-), señales comunes y pines sueltos: no
    for red in ("GND", "+5V", "-12V", "+12V", "SDA", "unconnected-(U2-FB-Pad9)"):
        assert red not in d


def test_ancho_por_corriente_ipc2221(tmp_path):
    (tmp_path / "chip555.toml").write_text('[rieles]\nVCC = { tension = 5, corriente = 0.8 }\n', encoding="utf-8")
    a = criticas.anchos(["VCC", "SIG"], intencion.leer(tmp_path))
    assert set(a) == {"VCC"} and 0.2 < a["VCC"] < 0.4   # ~0,26 mm para 0,8 A en 1 oz, +10 °C


def test_las_criticas_quedan_y_el_resumen_lo_dice(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    r = rutear.rutear(placa, criticas={"CRUZA": "par USB"}, anchos={"OUT": 0.4})
    assert r.criticas == [("CRUZA", "par USB")] and all(n.red != "CRUZA" for n in r.nuevos)
    assert r.pedidas == 9 and not r.fallidas
    assert {n.ancho for n in r.pistas if n.red == "OUT"} == {0.4}
    assert "Dejé 1 redes críticas" in r.resumen() and "--incluir-criticas" in r.resumen()


def test_cli_las_marca_en_el_plan_y_las_puede_incluir(tmp_path, capsys, monkeypatch):
    pcb = placa_juguete.escribir(tmp_path)
    monkeypatch.setattr(criticas, "detectar", lambda ruta, intencion=None: {"CRUZA": "cristal Y1"})
    assert cli.main([str(pcb), "--plan"]) == 0
    assert "[crítica: cristal Y1]" in capsys.readouterr().out
    assert cli.main([str(pcb), "--sin-drc"]) == 0
    assert "Dejé 1 redes críticas" in capsys.readouterr().out
    assert cli.main([str(pcb), "--sin-drc", "--incluir-criticas"]) == 0
    assert "críticas" not in capsys.readouterr().out


def test_rutear_archivo_para_la_app(tmp_path):
    """Lo que usa `/rutear` de la consola: lee el toml del proyecto, rutea y deja la copia."""
    pcb = placa_juguete.escribir(tmp_path)
    (tmp_path / "chip555.toml").write_text('[ruteo]\nno_tocar = ["GND"]\n', encoding="utf-8")
    r, copia = cli.rutear_archivo(pcb)
    assert copia == tmp_path / "juguete-chip555.kicad_pcb" and copia.exists()
    assert r.no_tocadas == ["GND"] and not r.fallidas
