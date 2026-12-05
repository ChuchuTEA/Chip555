"""Capítulo 9: arrancar y volver a rutear, la grilla después de arrancar, pads redondeados y el núcleo en Rust."""
import os

import pytest

import placa_juguete
from core.ruteo import busqueda, geometria, grilla, modelo, rutear, verificar


def _placa_ranura(tmp_path):
    """40 × 30 mm, una sola capa útil. Un muro de cobre en x=20 con una ranura donde entra UNA pista (y=15).
    CORTA (dos pads en x=19, y=12 e y=18) es la más corta y se rutea primero: su línea recta tapa la entrada de la
    ranura. LARGA (de x=5 a x=35 por y=15) solo pasa por la ranura: hay que arrancar CORTA y hacerla dar la vuelta."""
    pads = [("C1", 19, 12, "CORTA"), ("C2", 19, 18, "CORTA"), ("L1", 5, 15, "LARGA"), ("L2", 35, 15, "LARGA")]
    redes = ["", "CORTA", "LARGA"]
    out = ['(kicad_pcb (version 20241229) (generator "pcbnew")',
           '\t(layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))']
    out += [f'\t(net {i} "{n}")' for i, n in enumerate(redes)]
    for ref, x, y, red in pads:
        out.append(f'\t(footprint "Lib:P" (layer "F.Cu") (at {x} {y})\n\t\t(property "Reference" "{ref}")\n'
                   f'\t\t(pad "1" smd rect (at 0 0) (size 0.6 0.6) (layers "F.Cu") (net {redes.index(red)} "{red}"))\n\t)')
    for y0, y1 in ((-1, 14.0), (16.0, 31)):
        out.append(f'\t(gr_line (start 20 {y0}) (end 20 {y1}) (stroke (width 1) (type solid)) (layer "F.Cu"))')
    out.append('\t(gr_rect (start 0 0) (end 40 30) (stroke (width 0.1) (type default)) (layer "Edge.Cuts"))')
    out.append(")")
    f = tmp_path / "ranura.kicad_pcb"
    f.write_text("\n".join(out) + "\n", encoding="utf-8")
    return f


def test_arranca_su_propia_ruta_para_hacer_lugar(tmp_path):
    placa = modelo.leer(_placa_ranura(tmp_path))
    sin = rutear.rutear(modelo.leer(_placa_ranura(tmp_path)), capas=["F.Cu"], arrancar=False, paso_fino=None)
    assert [c.red for c, _ in sin.fallidas] == ["LARGA"]          # en orden, CORTA tapa la ranura
    r = rutear.rutear(placa, capas=["F.Cu"], paso_fino=None)
    assert r.fallidas == [] and r.arrancadas >= 1, r.resumen()
    assert "Arranqué y volví a hacer" in r.resumen()
    viejos = [i for i in placa.items if all(i is not n for n in r.nuevos)]
    indice = verificar.Indice(viejos)
    for n in r.nuevos:
        assert verificar.problemas([n], placa, indice) == []
        indice.agregar(n)


def test_nunca_arranca_lo_que_ya_estaba(tmp_path):
    """Si lo que estorba es cobre tuyo, no se arranca nada: la conexión queda en el ratsnest."""
    placa = modelo.leer(_placa_ranura(tmp_path))
    c1, c2 = (next(i for i in placa.items if i.ref == r) for r in ("C1.1", "C2.1"))
    placa.items.append(modelo.Item("pista", "CORTA", frozenset(["F.Cu"]),
                                   geometria.Capsula(c1.puntos[0], c2.puntos[0], 0.125), ancho=0.25))
    placa.invalidar()
    antes = [i for i in placa.items]
    r = rutear.rutear(placa, capas=["F.Cu"], paso_fino=None)
    assert [c.red for c, _ in r.fallidas] == ["LARGA"] and r.arrancadas == 0
    assert all(any(i is a for i in placa.items) for a in antes)   # todo lo tuyo sigue ahí


def test_la_grilla_queda_exacta_despues_de_arrancar(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    r = rutear._Ruteador(placa, ["F.Cu", "B.Cu"], 0.1, None)
    g = r.grilla("SIG")
    for c, items_a, items_b, _ in rutear.conexiones_de_red(placa, "SIG"):
        nuevos, _, _ = r.conectar("SIG", items_a, items_b, False)
        r.aceptar("SIG", nuevos, c)
    nuevos, _, _ = r.conectar("OUT", *rutear.conexiones_de_red(placa, "OUT")[0][1:3], False)
    r.aceptar("OUT", nuevos, None)
    r.arrancar(min(rid for rid, ruta in r.rutas.items() if ruta.red == "SIG"))
    fresca = grilla.armar(placa, ["F.Cu", "B.Cu"], g.perfil, 0.1, frozenset(r.nuevos))
    # los ids de red se asignan en orden de aparición: se comparan "libre / prohibida / de qué red" por nombre
    nombre = {v: k for k, v in g.redes.items()}
    nombre_f = {v: k for k, v in fresca.redes.items()}

    def ver(v, tabla):
        return v if v <= 0 else tabla[v]
    for a, b in zip(g.pistas + [g.vias], fresca.pistas + [fresca.vias]):
        assert [ver(v, nombre) for v in a] == [ver(v, nombre_f) for v in b]


def test_pads_redondeados_y_chaflanados():
    r = geometria.rectangulo_redondeado(0, 0, 2, 1, 0, radio=0.25)
    assert r.contiene(0.97, 0.47) is False        # la esquina redondeada ya no es cobre
    assert r.contiene(0.7, 0.4) and r.contiene(0.95, 0)
    # circunscripto: el arco real nunca queda afuera del polígono
    import math
    for k in range(0, 91, 5):
        t = math.radians(k)
        x, y = 0.75 + 0.25 * math.cos(t) * 0.999, 0.25 + 0.25 * math.sin(t) * 0.999
        assert r.contiene(x, y)
    c = geometria.rectangulo_redondeado(0, 0, 2, 1, 0, chaflan=0.3, esquinas=("top_left",))
    assert not c.contiene(-0.95, -0.45) and c.contiene(0.95, -0.45)
    assert geometria.rectangulo_redondeado(0, 0, 2, 1, 90, radio=0.25).caja == pytest.approx((-0.5, -1, 0.5, 1))


@pytest.mark.skipif(busqueda.motor() != "Rust", reason="sin el núcleo en Rust (rust/)")
def test_rust_y_python_dan_las_mismas_rutas(tmp_path, monkeypatch):
    def rutas(env):
        if env:
            monkeypatch.setenv("CHIP555_RUTEO_PYTHON", "1")
        else:
            monkeypatch.delenv("CHIP555_RUTEO_PYTHON", raising=False)
        placa = modelo.leer(placa_juguete.escribir(tmp_path, con_qfn=True))
        r = rutear.rutear(placa)
        return [(n.tipo, n.red, sorted(n.capas), n.forma.a, n.forma.b) for n in r.nuevos], r.arrancadas
    assert rutas(False) == rutas(True)
    placa = modelo.leer(_placa_ranura(tmp_path))  # también con arranques (modo blando)
    os.environ.pop("CHIP555_RUTEO_PYTHON", None)
    a = rutear.rutear(placa, capas=["F.Cu"], paso_fino=None)
    monkeypatch.setenv("CHIP555_RUTEO_PYTHON", "1")
    placa = modelo.leer(_placa_ranura(tmp_path))
    b = rutear.rutear(placa, capas=["F.Cu"], paso_fino=None)
    assert [(n.forma.a, n.forma.b) for n in a.nuevos] == [(n.forma.a, n.forma.b) for n in b.nuevos]
    assert a.arrancadas == b.arrancadas >= 1


def test_limite_de_tiempo(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    r = rutear.rutear(placa, tiempo_max=0)
    assert r.nuevos == [] and len(r.fallidas) == r.pedidas == 10
    assert all("se terminó el tiempo" in m for _, m in r.fallidas)
