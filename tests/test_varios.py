import subprocess
import sys

import pytest

from conftest import RAIZ


def test_check_arch_en_verde():
    r = subprocess.run([sys.executable, str(RAIZ / "check_arch.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_core_no_importa_qt():
    for mod in ("core.config", "core.prompt", "core.cargador", "core.card_index", "core.llm", "core.packs"):
        __import__(mod)
    assert "PyQt6" not in sys.modules


@pytest.mark.parametrize("ref,gen,igual", [
    ("IN1-", "1IN-", True), ("OUT1", "1OUT", True), ("TRIG", "TRIGGER", True), ("GND/ADJ", "Ground", True),
    ("VCC", "+VCC", True), ("V+", "VCC", True), ("INPUT", "VIN", True), ("PD3", "(PCINT19/OC2B/INT1) PD3", True),
    ("PC6/RESET", "PC6 (RESET/PCINT14)", True), ("G", "Gate", True), ("D", "Drain", True), ("K", "Cathode", True),
    ("VCC", "GND", False), ("IN1+", "IN1-", False), ("OUT1", "OUT2", False), ("VCC", "AVCC", False), ("PB5", "PB4", False), ("G", "Drain", False),
])
def test_eval_pines_equivalentes(ref, gen, igual):
    import eval_cards
    assert eval_cards.mismo_nombre(ref, gen) is igual


def test_eval_compara_contra_el_encapsulado_correcto():
    import eval_cards
    ref = {"pinout": [{"pin": i, "name": f"Q{i}"} for i in range(1, 33)],
           "pinout_otros_encapsulados": {"DIP-28": [{"pin": i, "name": f"D{i}"} for i in range(1, 29)]}}
    gen_dip = {"pinout": [{"pin": i, "name": f"D{i}"} for i in range(1, 29)]}
    assert eval_cards.comparar(ref, gen_dip)["puntaje"] == 100.0


def test_modo_juego(monkeypatch):
    from core import modo_juego
    abiertos = [{"cs2.exe"}, {"cs2.exe"}, set()]
    monkeypatch.setattr(modo_juego, "procesos_abiertos", lambda: abiertos.pop(0) if abiertos else set())
    monkeypatch.setattr(modo_juego, "liberar_gpu", lambda *a: None)
    monkeypatch.setattr(modo_juego.time, "sleep", lambda s: None)
    mensajes = []
    assert modo_juego.esperar_si_hay_juego(mensajes.append) is True
    assert "cs2.exe" in mensajes[0]


def test_formato_slack():
    from core.formato_slack import md_a_slack
    salida = md_a_slack("### **Título**\n**negrita**\n---\n| A | B |\n|---|---|\n| 1 | 2 |")
    assert "*Título*" in salida and "*negrita*" in salida and "```" in salida and "|" not in salida


def test_eval_direcciones_i2c():
    import eval_cards
    ref = {"pinout": [{"pin": 1, "name": "GND"}], "interfaces": {"i2c_addresses": ["0x76", "0x77"]}}
    assert eval_cards.comparar(ref, {"pinout": [{"pin": 1, "name": "GND"}],
                                     "interfaces": {"i2c_addresses": [118, "0x77"]}})["puntaje"] == 100.0
    assert eval_cards.comparar(ref, {"pinout": [{"pin": 1, "name": "GND"}],
                                     "interfaces": {"i2c_addresses": []}})["metricas"]["i2c"] == 0.0


def test_referencias_del_eval_bien_formadas():
    import json
    from conftest import RAIZ
    for f in (RAIZ / "evals" / "golden").glob("*.json"):
        g = json.loads(f.read_text(encoding="utf-8"))
        nums = [p["pin"] for p in g["pinout"]]
        assert nums == list(range(1, len(nums) + 1)), f.name
        assert g["_golden"]["revisado"] is True, f"{f.name}: referencia sin revisar"


def test_publicar_packs_clasifica_y_filtra(tmp_path, monkeypatch):
    import json
    import publicar_packs as pp
    from conftest import escribir_card
    raiz = tmp_path
    escribir_card(raiz / "chip_cards" / "auto" / "TI", "XLDO1", ["GND", "VOUT", "VIN"])
    escribir_card(raiz / "chip_cards" / "auto" / "TI", "XROTA", ["PB5", "PB4", "PB5"])        # no pasa: puerto repetido
    c = json.loads((raiz / "chip_cards" / "auto" / "TI" / "XLDO1.json").read_text())
    assert pp.pack_de(c) == "power"
    monkeypatch.setattr(pp, "ROOT", raiz)
    monkeypatch.setattr(pp, "SALIDA", raiz / "packs_out")
    pp.main()
    indice = json.loads((raiz / "packs_out" / "index.json").read_text(encoding="utf-8"))
    assert indice["packs"]["power"]["files"] == ["XLDO1.json"]
    assert not list((raiz / "packs_out").rglob("XROTA.json"))


def test_espera_si_estas_usando_la_pc(monkeypatch):
    from core import modo_juego
    quieto = [10, 30, 900]  # segundos sin tocar la PC en cada consulta
    monkeypatch.setattr(modo_juego, "procesos_abiertos", lambda: set())
    monkeypatch.setattr(modo_juego, "segundos_inactivo", lambda: quieto.pop(0) if quieto else 900)
    monkeypatch.setattr(modo_juego, "liberar_gpu", lambda *a: None)
    monkeypatch.setattr(modo_juego.time, "sleep", lambda s: None)
    monkeypatch.setenv("CARGADOR_REPOSO_MIN", "5")
    mensajes = []
    assert modo_juego.esperar_si_hay_juego(mensajes.append) is True
    assert "usando la PC" in mensajes[0] and "reposo" in mensajes[-1]
    monkeypatch.setenv("CARGADOR_REPOSO_MIN", "0")  # desactivado: no espera nunca
    assert modo_juego.motivo_para_esperar() is None


def test_familias_del_cargador():
    from core.cargador import familia
    assert familia("2N7002K-7") == familia("2N7002LT1G") == "2N7002"
    assert familia("STM32F411CEU6") == familia("STM32F411RET6") == "STM32F411"
    assert familia("SN74HC245NSR") == "SN74HC245" and familia("BAT54C,215") == "BAT54"


def test_veredicto_de_una_linea():
    from pathlib import Path
    import importlib.util
    from types import SimpleNamespace as N
    spec = importlib.util.spec_from_file_location("rk", Path(__file__).resolve().parents[1] / "revisar_kicad.py")
    rk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rk)
    h = lambda n: N(nivel=n)
    assert rk.veredicto(N(alertas=0, hallazgos=[])).startswith("✓")
    assert rk.veredicto(N(alertas=0, hallazgos=[h("PROBABLE"), h("INFO")])).startswith("⚠ Sin errores seguros. Para revisar: 1")
    assert "Errores seguros: 2" in rk.veredicto(N(alertas=2, hallazgos=[h("CONFIRMADO")] * 2))


def test_idioma_del_instalador(tmp_path):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("c5", Path(__file__).resolve().parents[1] / "chip555.py")
    c5 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(c5)
    assert c5.idioma_del_instalador(tmp_path) == ""
    (tmp_path / "idioma.txt").write_text("ja\n", encoding="utf-8")
    assert c5.idioma_del_instalador(tmp_path) == "ja"


def test_publicar_packs_respeta_las_revisiones():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("pp", Path(__file__).resolve().parents[1] / "dev" / "publicar_packs.py")
    pp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pp)
    ia = {"part_number": "X1", "abs_max_ratings": {"vcc_max_v": 6}}
    revisada = {"part_number": "X1", "abs_max_ratings": {"vcc_max_v": 5.5},
                "confianza": {"revisores": ["ana"], "historial": [{"revisor": "ana", "fecha": "2026-12-01"}]}}
    assert pp.combinar(ia, None) is ia
    assert pp.combinar(ia, revisada) is revisada  # la IA no pisa lo que corrigió una persona
    local = dict(ia, confianza={"revisores": ["Tomas", "ANA"], "historial": [{"revisor": "Tomas", "fecha": "x"}]})
    junta = pp.combinar(local, revisada)
    assert junta["abs_max_ratings"]["vcc_max_v"] == 5.5 and junta["confianza"]["revisores"] == ["ana", "Tomas"]


def test_un_candidato_ve_la_version_final_como_nueva():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Agent"))
    from core.actualizaciones import _tupla
    assert _tupla("1.0.0-rc1") < _tupla("v1.0.0") < _tupla("1.0.1")
    assert _tupla("1.0.0-rc1") < _tupla("1.0.0-rc2") and not _tupla("1.0.0") < _tupla("1.0.0-rc9")


def test_un_pack_no_puede_escribir_fuera_de_chip_cards(tmp_path, monkeypatch):
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Agent"))
    import core.packs as packs
    monkeypatch.setattr(packs, "CARDS_DIR", tmp_path / "chip_cards")
    monkeypatch.setattr(packs, "catalogo", lambda: {"x": {"files": ["../../malo.json", "bien.json"]}})

    class R:
        def __init__(self, url):
            self.url = url
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def read(self):
            if self.url.endswith("pack.json"):
                raise OSError("sin pack.json")
            return json.dumps({"part_number": "X"}).encode()
    monkeypatch.setattr(packs.urllib.request, "urlopen", lambda url, timeout=0: R(url))
    monkeypatch.setattr(packs, "marcar_sucio", lambda: None)
    ok, _ = packs.instalar_pack("x")
    assert ok and (tmp_path / "chip_cards" / "pack-x" / "bien.json").exists()
    assert not (tmp_path / "malo.json").exists() and not (tmp_path / "chip_cards" / "malo.json").exists()
    assert packs.instalar_pack("../x")[0] is False


def test_desplegar_copia_de_nuevo_si_cambia_el_build_aunque_sea_la_misma_version(tmp_path):
    import importlib.util
    import sys
    from pathlib import Path
    viejo = sys.argv
    sys.argv = ["chip555"]
    try:
        spec = importlib.util.spec_from_file_location("c555", Path(__file__).resolve().parents[1] / "chip555.py")
        c = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(c)
    finally:
        sys.argv = viejo
    o, d = tmp_path / "o", tmp_path / "d"
    (o / "Agent").mkdir(parents=True)
    (o / "VERSION").write_text("1.0.0-rc1")
    (o / "Agent" / "a.py").write_text("1")
    c.desplegar(o, d)
    assert (d / "VERSION").read_text() == "1.0.0-rc1" and (d / ".build").exists()
    (o / "Agent" / "a.py").write_text("2")
    (d / ".build").write_text("1.0.0-rc1 otro build")
    c.desplegar(o, d)
    assert (d / "Agent" / "a.py").read_text() == "2"


def test_reset_con_nombre_de_kicad_recibe_la_sugerencia_del_reset_y_no_la_del_i2c():
    import sys
    from pathlib import Path
    from types import SimpleNamespace as N
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Agent"))
    from core.sugerencias import sugerencia
    m = "~{RST} sin conectar: si el chip no trae pull-up/pull-down interno, causa reinicios o que no arranque"
    assert "reset" in sugerencia(N(mensaje=m)) and "SDA" not in sugerencia(N(mensaje=m))
