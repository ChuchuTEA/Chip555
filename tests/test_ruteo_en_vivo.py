"""Capítulo 9.7: rutear la placa abierta en KiCad y agregarlo en un solo commit (con un KiCad de mentira)."""
import pytest

import placa_juguete

pytest.importorskip("kipy")

from kipy.board_types import Net, Track, Via  # noqa: E402

from core.ruteo import en_vivo  # noqa: E402


class PlacaFalsa:
    """Lo mínimo de kipy.board.Board que usa en_vivo, anotando todo."""

    def __init__(self, texto, falla_al_crear=False):
        self.texto, self.falla = texto, falla_al_crear
        self.name = "juguete.kicad_pcb"
        self.commits, self.creados, self.guardado_en = [], [], None

    def save_as(self, filename, overwrite=False, include_project=True):
        self.guardado_en = filename
        with open(filename, "w", encoding="utf-8", newline="") as f:
            f.write(self.texto)

    def get_nets(self):
        return [Net(name=n) for n in placa_juguete.REDES if n]

    def begin_commit(self):
        self.commits.append("abierto")
        return object()

    def create_items(self, items):
        if self.falla:
            raise RuntimeError("API vieja")
        items = items if isinstance(items, list) else [items]
        self.creados += items
        return items

    def push_commit(self, commit, message=""):
        self.commits[-1] = f"push: {message}"

    def drop_commit(self, commit):
        self.commits[-1] = "cancelado"


def test_rutea_una_foto_y_agrega_todo_en_un_commit(tmp_path):
    pcb = placa_juguete.escribir(tmp_path)
    original = pcb.read_bytes()
    board = PlacaFalsa(pcb.read_text(encoding="utf-8"))
    placa, r = en_vivo.rutear_placa_abierta(board, pcb)
    assert board.guardado_en and board.guardado_en != str(pcb)    # foto en otra carpeta, nunca tu archivo
    assert pcb.read_bytes() == original and not r.fallidas
    n = en_vivo.aplicar(board, r.nuevos)
    assert n == len(r.nuevos) and board.commits == ["push: Chip555 autoruta"]
    pistas = [o for o in board.creados if isinstance(o, Track)]
    vias = [o for o in board.creados if isinstance(o, Via)]
    assert len(pistas) == len(r.pistas) and len(vias) == len(r.vias)
    p, q = pistas[0], r.pistas[0]
    assert (p.start.x, p.start.y) == (round(q.forma.a[0] * 1e6), round(q.forma.a[1] * 1e6))
    assert p.width == round(q.ancho * 1e6) and p.net.name == q.red
    for v, w in zip(vias, r.vias):  # cada vía con el diámetro y taladro de su netclass (VCC es Power: 0,8 mm)
        assert (v.diameter, v.drill_diameter) == (round(w.ancho * 1e6), round(w.taladro * 1e6))


def test_si_kicad_rechaza_no_queda_nada_a_medias(tmp_path):
    pcb = placa_juguete.escribir(tmp_path)
    board = PlacaFalsa(pcb.read_text(encoding="utf-8"), falla_al_crear=True)
    _, r = en_vivo.rutear_placa_abierta(board, pcb)
    with pytest.raises(RuntimeError):
        en_vivo.aplicar(board, r.nuevos)
    assert board.commits == ["cancelado"]


def test_respeta_el_toml_del_proyecto(tmp_path):
    pcb = placa_juguete.escribir(tmp_path)
    (tmp_path / "chip555.toml").write_text('[ruteo]\nno_tocar = ["GND"]\n', encoding="utf-8")
    _, r = en_vivo.rutear_placa_abierta(PlacaFalsa(pcb.read_text(encoding="utf-8")), pcb)
    assert r.no_tocadas == ["GND"] and all(n.red != "GND" for n in r.nuevos)
