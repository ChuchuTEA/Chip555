import io
import json

import pytest

from core import explicacion as ex
from core.kicad import Hallazgo

H = [Hallazgo("CONFIRMADO", "D1", "[ALERTA] diodo al revés: ánodo en +5V y cátodo a masa = cortocircuito de esa "
                                  "alimentación (un TVS/rueda libre va con el cátodo al positivo)", "2"),
     Hallazgo("INFO", "U1", "STM32: sin Chip Card")]


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_pedido_solo_lleva_hallazgos_y_el_idioma():
    m = ex.armar_pedido(H, "placa.kicad_sch", "es")
    assert "Rioplatense" in m[0]["content"] and "do not add new problems" in m[0]["content"]
    assert "[CONFIRMED] D1 pin 2: [ALERT] reversed diode" in m[1]["content"]
    assert "Chip Card" not in m[1]["content"]  # los INFO no se mandan


def test_con_clave_usa_la_api_compatible(monkeypatch):
    monkeypatch.setenv("EXPLICAR_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("EXPLICAR_URL", "https://ejemplo.test/v1/")
    monkeypatch.setenv("EXPLICAR_MODELO", "modelo-x")
    vistos = []

    def abrir(pedido, timeout):
        vistos.append((pedido.full_url, pedido.headers["Authorization"], json.loads(pedido.data)["model"]))
        return _Resp(json.dumps({"choices": [{"message": {"content": " Girá D1. "}}]}).encode())

    assert ex.explicar(H, "placa", "es", abrir=abrir) == ("Girá D1.", "modelo-x")
    assert vistos == [("https://ejemplo.test/v1/chat/completions", "Bearer clave-de-prueba", "modelo-x")]


def test_sin_hallazgos_no_llama_a_nadie(monkeypatch):
    monkeypatch.setenv("EXPLICAR_API_KEY", "x")
    assert ex.explicar([H[1]], "placa", abrir=lambda *a, **k: pytest.fail("no tenía que llamar")) == ("", "")


def test_sin_clave_y_sin_ollama_avisa(monkeypatch):
    monkeypatch.delenv("EXPLICAR_API_KEY", raising=False)
    from core import ollama_client

    def caido(*a, **k):
        raise ollama_client.OllamaError("no está abierto")

    monkeypatch.setattr(ollama_client, "chat", caido)
    with pytest.raises(ex.ExplicacionError):
        ex.explicar(H, "placa", "en")
