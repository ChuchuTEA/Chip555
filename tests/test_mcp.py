import asyncio
import json
import sys
from pathlib import Path

import pytest

from core import servidor_mcp as s

RAIZ = Path(__file__).resolve().parents[1]

# una placa chica con dos errores: el diodo de protección al revés en +5V y el GND del chip en +3V3
DISENO = {
    "components": [
        {"ref": "U1", "value": "MYMCU32", "pins": {"1": {"name": "VDD", "type": "power_in"},
                                                 "2": {"name": "VSS", "type": "power_in"},
                                                 "3": {"name": "NRST", "type": "input"}}},
        {"ref": "D1", "value": "1N5819", "pins": {"1": {"name": "K", "type": "passive"},
                                                    "2": {"name": "A", "type": "passive"}}},
        {"ref": "C1", "value": "100n", "pins": {"1": "~", "2": "~"}},
        {"ref": "C2", "value": "10u", "pins": {"1": "~", "2": "~"}},
        {"ref": "J1", "value": "USB", "pins": {"1": {"name": "VBUS", "type": "power_out"},
                                               "2": {"name": "GND", "type": "power_out"}}},
        {"ref": "U2", "value": "AMS1117-3.3", "pins": {"1": {"name": "GND", "type": "power_in"},
                                                       "2": {"name": "VO", "type": "power_out"},
                                                       "3": {"name": "VI", "type": "power_in"}}},
    ],
    "nets": {"+5V": ["J1.1", "D1.2", "U2.3", "C2.1"], "GND": ["J1.2", "D1.1", "C1.2", "C2.2", "U2.1"],
             "+3V3": ["U2.2", "U1.1", "U1.2", "C1.1"]},
}


def test_review_design_encuentra_los_errores():
    r = s.review_design(DISENO)
    textos = " | ".join(f["message"] for f in r["findings"])
    assert r["counts"]["CONFIRMED"] >= 2, textos
    assert "reversed diode" in textos and "ground pin VSS is on +3V3" in textos
    assert r["verdict"].startswith(f"{r['counts']['CONFIRMED']} confirmed")
    assert any("fix" in f for f in r["findings"])


def test_review_design_en_espanol_y_avisos():
    d = json.loads(json.dumps(DISENO))
    d["nets"]["+3V3"].append("U9.1")
    r = s.review_design(d, language="es")
    assert any("diodo al revés" in f["message"] for f in r["findings"])
    assert any("U9" in w for w in r["warnings"])


def test_review_kicad_project_sin_escribir_nada(tmp_path):
    xml = tmp_path / "placa_prueba.xml"
    xml.write_bytes((RAIZ / "tests" / "fixtures" / "placa_prueba.xml").read_bytes())
    r = s.review_kicad_project(str(xml))
    assert r["counts"]["CONFIRMED"] == 1 and "RESET not connected" in r["findings"][0]["message"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["placa_prueba.xml"]


def test_configuracion_para_pegar():
    c = s.configuracion()
    assert '"chip555"' in c and "claude mcp add chip555" in c and "mcp" in c


def test_protocolo_mcp_de_punta_a_punta():
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def correr():
        params = StdioServerParameters(command=sys.executable, args=[str(RAIZ / "chip555.py"), "mcp"])
        async with stdio_client(params) as (leer, escribir):
            async with ClientSession(leer, escribir) as sesion:
                init = await sesion.initialize()
                herramientas = sorted(t.name for t in (await sesion.list_tools()).tools)
                res = await sesion.call_tool("review_design", {"design": DISENO})
                return init, herramientas, res

    init, herramientas, res = asyncio.run(asyncio.wait_for(correr(), 60))
    assert herramientas == ["check_symbol", "review_design", "review_kicad_project", "trace_net"]
    assert "before you call a design finished" in (init.instructions or "")
    datos = json.loads(res.content[0].text)
    assert datos["counts"]["CONFIRMED"] >= 2 and not getattr(res, "is_error", getattr(res, "isError", False))


def test_trace_net_sigue_una_red_y_un_pin():
    from pathlib import Path
    from core.servidor_mcp import trace_net
    xml = Path(__file__).parent / "fixtures" / "placa_prueba.xml"
    r = trace_net(str(xml), net="sda")
    assert r["net"].endswith("SDA") and any(p["ref"] == "U2" for p in r["pins"])
    r2 = trace_net(str(xml), pin=f"{r['pins'][0]['ref']}.{r['pins'][0]['pin']}")
    assert r2["net"] == r["net"]
    assert "similar_nets" in trace_net(str(xml), net="SDAA") or "error" in trace_net(str(xml), net="SDAA")
