import shutil
from pathlib import Path

from core.revision_lote import buscar_proyectos, indice_html, revisar_todos

FIX = Path(__file__).resolve().parent / "fixtures"


def test_busca_proyectos_y_saltea_respaldos(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "placa.kicad_pro").write_text("{}")
    (tmp_path / "a" / "placa.kicad_pcb").write_text("")
    (tmp_path / "a" / "placa-backups").mkdir()
    (tmp_path / "a" / "placa-backups" / "viejo.kicad_pro").write_text("{}")
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "suelta.kicad_pcb").write_text("")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.kicad_pro").write_text("{}")
    assert sorted(p.name for p in buscar_proyectos([tmp_path])) == ["placa.kicad_pro", "suelta.kicad_pcb"]


def test_revisa_todos_sin_escribir_en_los_proyectos(tmp_path):
    proyectos = tmp_path / "proyectos"
    proyectos.mkdir()
    shutil.copy(FIX / "placa_prueba.xml", proyectos / "placa_prueba.xml")
    roto = proyectos / "roto.kicad_pcb"
    roto.write_text("esto no es un pcb")
    informes = tmp_path / "pendrive" / "informes"
    filas = revisar_todos([proyectos / "placa_prueba.xml", roto], informes, avisar=lambda *_: None)
    assert filas[0]["confirmados"] == 1 and filas[0]["informe"].exists()
    assert filas[1]["error"]  # un proyecto roto no frena a los demás
    assert sorted(p.name for p in proyectos.iterdir()) == ["placa_prueba.xml", "roto.kicad_pcb"]
    indice = indice_html(filas, informes / "chip555_indice.html").read_text(encoding="utf-8")
    assert indice.index("placa_prueba") < indice.index("roto")
