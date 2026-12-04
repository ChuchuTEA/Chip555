import importlib.util
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _mod(nombre):
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / "dev" / f"{nombre}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_notas_del_release_salen_del_changelog():
    nr = _mod("notas_release")
    cl = "# Changelog\n\n## [1.0.0] - 2027-01-10\n\n- uno\n- dos\n\n## [0.2.0] - 2026-12-02\n\n- viejo\n"
    notas = nr.notas("v1.0.0", cl)
    assert notas.startswith("- uno\n- dos") and "viejo" not in notas and "Chip555-instalador-1.0.0.exe" in notas


def test_el_chequeo_detecta_archivos_prohibidos():
    cl = _mod("chequeo_lanzamiento")
    assert cl.PROHIBIDOS.search(".env") and cl.PROHIBIDOS.search("semillas.txt")
    assert cl.PROHIBIDOS.search("datasheets/LM555.pdf") and not cl.PROHIBIDOS.search("semillas.ejemplo.txt")
    assert cl.SECRETOS.search("SLACK=" + "xox" + "b-123456789012-abc") and not cl.SECRETOS.search("sk-corto")


def test_candidato_usa_la_seccion_de_su_version():
    nr = _mod("notas_release")
    notas = nr.notas("v1.0.0-rc1", "## [1.0.0] - unreleased\n\n- uno\n")
    assert notas.startswith("> **Release candidate**") and "- uno" in notas
