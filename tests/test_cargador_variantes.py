"""Circuito completo del cargador con distribuidor y modelo falsos: variantes, rechazo y revisión."""
import json

from core import cargador
from core.proveedores.base import Candidato

from conftest import FIXTURES

PDF = (FIXTURES / "xldo_datasheet.pdf").read_bytes()


def modelo_falso(n_pines):
    def chat(mensajes, **kw):
        card = {"packages": ["SOT-223"] if n_pines == 3 else [f"TQFP-{n_pines}"],
                "pinout": [{"pin": i, "name": f"P{i}" if n_pines > 3 else ["GND", "VOUT", "VIN"][i - 1]}
                           for i in range(1, n_pines + 1)],
                "abs_max_ratings": {}, "operating_conditions": {}}
        return "```json\n" + json.dumps(card) + "\n```", "ollama:fake"
    return chat


def preparar(monkeypatch, n_pines=3, pdfs=None):
    pdfs = pdfs or {}
    monkeypatch.setattr(cargador, "descargar_pdf", lambda url: pdfs.get(cargador.clave_url(url), PDF))
    monkeypatch.setattr(cargador, "chat", modelo_falso(n_pines))
    monkeypatch.setattr(cargador, "esperar_si_hay_juego", lambda *a, **k: True)


def encolar(*candidatos):
    con = cargador._con()
    for c in candidatos:
        cargador.encolar(con, c, 1)
    con.commit()
    con.close()


def test_variantes_del_mismo_datasheet_no_usan_gpu(proyecto, monkeypatch):
    preparar(monkeypatch)
    encolar(Candidato("XLDO-3.3", "Acme", "https://d/x.pdf?productCode=C1", extra={"package": "SOT-223"}),
            Candidato("XLDO-5.0", "Acme", "https://d/x.pdf?productCode=C2", extra={"package": "SOT-223"}),
            Candidato("XLDO-1.8R", "Acme", "https://otro/copia.pdf", extra={"package": "SOT-223"}))  # mismo PDF, otro link
    r = cargador.procesar_cola(lambda m: None, max_cards=10, max_chars=20000)
    assert r["hechas"] == 1 and r["variantes"] == 2
    cards = list((proyecto / "chip_cards" / "auto").rglob("*.json"))
    assert len(cards) == 1
    variantes = [v["mpn"] for v in json.loads(cards[0].read_text(encoding="utf-8"))["variantes"]]
    assert variantes == ["XLDO-3.3", "XLDO-5.0", "XLDO-1.8R"]


def test_chips_grandes_van_a_revision(proyecto, monkeypatch):
    preparar(monkeypatch, n_pines=32)
    encolar(Candidato("XMCU-32", "Acme", "https://d/mcu.pdf"))
    cargador.procesar_cola(lambda m: None, max_cards=1, max_chars=20000)
    assert list((proyecto / "chip_cards_revisar").rglob("*.json"))
    assert not list((proyecto / "chip_cards").rglob("XMCU-32.json"))   # no entra al índice sin aprobación


def test_card_incompleta_no_se_guarda(proyecto, monkeypatch):
    preparar(monkeypatch, n_pines=3)
    monkeypatch.setattr(cargador, "chat", lambda *a, **k: ('{"packages": ["SOIC-8"], "pinout": '
                                                           '[{"pin": 1, "name": "A"}, {"pin": 2, "name": "B"}]}', "fake"))
    encolar(Candidato("XAMP-8", "Acme", "https://d/amp.pdf"))
    r = cargador.procesar_cola(lambda m: None, max_cards=1, max_chars=20000)
    assert r["hechas"] == 0 and r["fallos"] == 1
    assert not list(proyecto.rglob("XAMP-8.json"))


def test_link_que_no_es_pdf_se_descarta_sin_reintentar(proyecto, monkeypatch):
    preparar(monkeypatch)

    def no_pdf(url):
        raise cargador.Descartar("el link no devuelve un PDF")
    monkeypatch.setattr(cargador, "descargar_pdf", no_pdf)
    encolar(Candidato("XWEB", "Acme", "https://d/pagina.html"))
    r = cargador.procesar_cola(lambda m: None, max_cards=5, max_chars=20000)
    assert r["descartadas"] == 1 and r["fallos"] == 0


def test_si_kicad_tiene_el_simbolo_el_modelo_solo_lee_voltajes(proyecto, monkeypatch, tmp_path):
    """Menos para leer y nada de pinout para escribir: el pinout sale del símbolo oficial."""
    from core.simbolos import Indice
    (tmp_path / "of").mkdir()
    (tmp_path / "of" / "Regulator_Linear.kicad_sym").write_text('''(kicad_symbol_lib (version 20231120)
      (symbol "XLDO" (property "Reference" "U") (symbol "XLDO_1_1"
        (pin power_in line (at 0 0 0) (length 2) (name "GND") (number "1"))
        (pin power_out line (at 0 0 0) (length 2) (name "VOUT") (number "2"))
        (pin power_in line (at 0 0 0) (length 2) (name "VIN") (number "3")))))''', encoding="utf-8")
    monkeypatch.setattr(cargador, "indice_kicad", lambda: Indice.oficial([tmp_path / "of"]))
    preparar(monkeypatch)
    pedidos = []

    def chat(mensajes, **kw):
        pedidos.append((mensajes[1]["content"], kw.get("num_ctx"), mensajes[1].get("images")))
        return '```json\n{"abs_max_ratings": {"vcc_max_v": 16}, "operating_conditions": {"vcc_max_v": 15}}\n```', "x"

    monkeypatch.setattr(cargador, "chat", chat)
    encolar(Candidato("XLDO-3.3", "Acme", "https://d/x.pdf"))
    r = cargador.procesar_cola(lambda m: None, max_cards=1, max_chars=20000)
    assert r["hechas"] == 1
    texto, ctx, imagenes = pedidos[0]
    assert "The pinout is NOT needed" in texto and ctx <= 8192 and not imagenes
    card = json.loads(next((proyecto / "chip_cards" / "auto").rglob("*.json")).read_text(encoding="utf-8"))
    assert [p["name"] for p in card["pinout"]] == ["GND", "VOUT", "VIN"]
    assert card["source"]["pinout_de"] == "KiCad Regulator_Linear:XLDO"
    assert card["abs_max_ratings"]["vcc_max_v"] in (15.0, 16)  # la tabla del PDF le gana al modelo


def test_guarda_copia_local_del_datasheet(tmp_path, monkeypatch):
    import core.evidencia as ev
    from core.cargador import guardar_pdf_local
    monkeypatch.setattr(ev, "CACHE", tmp_path)
    ruta = guardar_pdf_local("MAX-M10S/00B", b"%PDF-1.4 x")
    assert ruta == tmp_path / "MAX-M10S_00B.pdf" and ruta.read_bytes().startswith(b"%PDF")
