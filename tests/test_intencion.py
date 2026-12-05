"""chip555.toml: el diseñador declara rieles, entradas de alimentación y pines sueltos a propósito."""
import sys
from pathlib import Path

import pytest

try:  # Python 3.10 sin tomli: no hay con qué leer el .toml (el programa lo dice con un mensaje claro)
    import tomllib  # noqa: F401
except ModuleNotFoundError:
    pytest.importorskip("tomli")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "Agent"))

from core import intencion  # noqa: E402
from core.kicad import voltaje_de_red  # noqa: E402
from test_kicad5_aviso import PCB  # noqa: E402

TOML = """
[rieles]
"+3V3" = { tension = 3.3, corriente = 0.5 }
VMOT = 12

[alimentacion]
entradas = ["J1"]

[a_proposito]
sueltos = ["U1.1"]

[[ignorar]]
ref = "U1"
contiene = "pull-up"
motivo = "probado en el banco"
"""


def _placa(tmp_path, toml=TOML):
    f = tmp_path / "placa.kicad_pcb"
    f.write_text(PCB.format(pf1=' (pinfunction "~{RESET}/PB5") (pintype "input")',
                            pf4=' (pinfunction "GND") (pintype "power_in")',
                            pf8=' (pinfunction "VCC") (pintype "power_in")', pc=' (pinfunction "~") (pintype "passive")'),
                 encoding="utf-8")
    if toml:
        (tmp_path / "chip555.toml").write_text(toml, encoding="utf-8")
    return f


def test_lee_rieles_entradas_y_sueltos(tmp_path):
    i = intencion.leer(_placa(tmp_path))
    assert i.tension("/VMOT") == 12 and i.corriente("+3V3") == 0.5 and i.entradas == {"J1"}
    assert i.suelto("U1", "1") and i.suelto("U1", "9", "~{RST}") is False


def test_la_tension_declarada_manda_sobre_el_nombre(tmp_path):
    i = intencion.leer(_placa(tmp_path))
    assert voltaje_de_red("VMOT") is None
    token = intencion.usar(i)
    try:
        assert voltaje_de_red("VMOT") == 12
    finally:
        intencion.soltar(token)
    assert voltaje_de_red("VMOT") is None  # fuera de la revisión no queda pegado


def test_el_pin_suelto_a_proposito_no_avisa_y_queda_dicho(tmp_path, monkeypatch):
    from core.revision import revisar_archivo
    monkeypatch.setenv("CHIP555_LANG", "es")
    (tmp_path / "sin").mkdir()
    sin = revisar_archivo(_placa(tmp_path / "sin", toml=None), avisar=lambda *_: None, guardar=False)
    con = revisar_archivo(_placa(tmp_path), avisar=lambda *_: None, guardar=False)
    reset = lambda r: [h for h in r.hallazgos if h.ref == "U1" and h.pin == "1" and "sin conectar" in h.mensaje]  # noqa: E731
    assert reset(sin) and not reset(con)
    assert any("apagados por chip555.toml" in h.mensaje for h in con.hallazgos)


def test_un_toml_mal_escrito_es_un_error_claro(tmp_path):
    with pytest.raises(ValueError, match="mal escrito"):
        intencion.leer(_placa(tmp_path, toml="[rieles\n"))
    with pytest.raises(ValueError, match="REF.PIN"):
        intencion.leer(_placa(tmp_path, toml='[a_proposito]\nsueltos = ["U1"]\n'))
