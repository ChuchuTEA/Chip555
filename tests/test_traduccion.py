import io
import json
import re
from pathlib import Path

from core.actualizaciones import version_nueva
from core.kicad import Hallazgo, reporte_md
from core.sugerencias import _REGLAS
from core.traduccion import IDIOMAS, T, _T, tiene_traduccion, traducir

RAIZ = Path(__file__).resolve().parents[1]


def test_cada_regla_tiene_su_traduccion():
    # si agregas una regla nueva, suma su molde en core/traduccion.py y sube este número
    n = sum(len(re.findall(r'Hallazgo\("', (RAIZ / "Agent" / "core" / f).read_text(encoding="utf-8")))
            for f in ("reglas.py", "kicad.py"))
    assert n == 46, f"hay {n} mensajes de reglas: ¿agregaste la traducción del nuevo?"


def test_todas_las_sugerencias_tienen_ingles():
    assert all(tiene_traduccion(texto) for _, texto in _REGLAS)


def test_traduce_hallazgos_y_deja_los_nombres():
    es = "[ALERTA] el pin de masa GND está en +3V3: cortocircuito de esa alimentación"
    assert traducir(es, "en") == "[ALERT] ground pin GND is on +3V3: that supply is shorted"
    assert traducir(es, "es") == es
    assert traducir(es, "ja") == traducir(es, "en")  # en los otros idiomas, los hallazgos van en inglés
    assert traducir("algo que no tiene molde", "en") == "algo que no tiene molde"


def test_armazon_en_los_8_idiomas():
    for clave, d in _T.items():
        if clave != "nota_traduccion":
            assert set(d) == set(IDIOMAS), clave
    assert T("conteo", "de", c=1, p=2, i=3).startswith("Bestätigt: 1")


def test_informe_en_ingles():
    hs = [Hallazgo("CONFIRMADO", "U1", "[ALERTA] pin de alimentación VDD sin conectar", "4")]
    md = reporte_md(hs, {"U1": "STM32F030 (revisada)"}, "placa.kicad_pcb", lang="en")
    assert "# Review of placa.kicad_pcb" in md and "## CONFIRMED (1)" in md
    assert "[ALERT] power pin VDD not connected" in md and "STM32F030 (reviewed)" in md
    fr = reporte_md(hs, {}, "placa.kicad_pcb", lang="fr")
    assert "Vérification de" in fr and "github.com/ChuchuTEA/Chip555" in fr
    assert "# Revisión de" in reporte_md(hs, {}, "placa.kicad_pcb", lang="es")


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_aviso_de_version_nueva(tmp_path, monkeypatch):
    monkeypatch.setenv("CHIP555_DATA", str(tmp_path))
    monkeypatch.delenv("CHIP555_SIN_INTERNET", raising=False)
    llamadas = []

    def abrir(pedido, timeout):
        llamadas.append(timeout)
        return _Resp(json.dumps({"tag_name": "v0.3.0"}).encode())

    assert version_nueva("0.2.0", ahora=1000, abrir=abrir) == "0.3.0"
    assert version_nueva("0.3.0", ahora=1001, abrir=abrir) is None
    assert llamadas == [2]  # la segunda vez sale de la cache del día
    monkeypatch.setenv("CHIP555_SIN_INTERNET", "1")
    assert version_nueva("0.1.0", ahora=1000, abrir=abrir) is None


def test_sin_internet_no_molesta(tmp_path, monkeypatch):
    monkeypatch.setenv("CHIP555_DATA", str(tmp_path))

    def abrir(pedido, timeout):
        raise OSError("sin red")

    assert version_nueva("0.2.0", abrir=abrir) is None
