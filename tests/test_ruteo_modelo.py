"""Capítulo 9.1: modelo de la placa, conectividad, ratsnest y reglas de diseño (sin KiCad)."""
import math

import pytest

import placa_juguete
from core import intencion
from core.ruteo import geometria, modelo, reglas_diseno


def test_geometria_basica():
    c = geometria.Capsula((0, 0), (10, 0), 0.5)
    assert c.dist_punto(5, 2) == pytest.approx(1.5)
    r = geometria.rectangulo(0, 0, 4, 2, 90)  # girado 90°: queda de 2 de ancho y 4 de alto
    assert r.caja == pytest.approx((-1, -2, 1, 2))
    assert r.contiene(0, 1.5) and not r.contiene(1.5, 0)
    assert geometria.distancia(c, geometria.Capsula((0, 3), (10, 3), 0.5)) == pytest.approx(2.0)
    assert geometria.distancia(geometria.Capsula((-5, 0), (5, 0), 0.1), r) == 0  # la atraviesa
    # rotación de KiCad: positivo = antihorario en pantalla, con y hacia abajo
    assert geometria.rotar(1, 0, 90) == pytest.approx((0, -1))


@pytest.mark.parametrize("fmt", ["kicad6", "kicad9", "kicad10"])
def test_lee_pads_rotados_pistas_y_borde(tmp_path, fmt):
    placa = modelo.leer(placa_juguete.escribir(tmp_path, fmt))
    pads = {i.ref: i for i in placa.items if i.tipo == "pad"}
    assert len(pads) == 8 + 2 * 3 + 3
    # R2 está girada 90°: su pad 1 (x local -0.8) queda abajo del centro (y crece hacia abajo)
    assert pads["R2.1"].puntos[0] == pytest.approx((32, 8.8))
    assert pads["R2.2"].puntos[0] == pytest.approx((32, 7.2))
    assert pads["J1.1"].capas == {"F.Cu", "B.Cu"} and pads["U1.1"].capas == {"F.Cu"}
    assert pads["U1.8"].red == "VCC" and pads["U1.3"].red == ""
    assert len(placa.borde) == 1 and placa.adentro(20, 15) and not placa.adentro(41, 15)
    assert len(placa.agujeros) == 1  # el agujero de montaje (sin cobre)


def test_ratsnest_de_la_placa_de_juguete(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    faltan = placa.ratsnest()
    por_red = {}
    for c in faltan:
        por_red[c.red] = por_red.get(c.red, 0) + 1
    # VCC: 4 pads (J1.1 ya tiene su pista) → 3; GND, SIG, OUT: 3 pads → 2; CRUZA: 2 pads → 1
    assert por_red == {"VCC": 3, "GND": 2, "SIG": 2, "OUT": 2, "CRUZA": 1}
    # la pista de la persona quedó en el mismo grupo que J1.1
    grupos = placa.grupos()["VCC"]
    j1 = next(k for k, i in enumerate(placa.items) if i.ref == "J1.1")
    pista = next(k for k, i in enumerate(placa.items) if i.tipo == "pista")
    assert any(j1 in g and pista in g for g in grupos)


def test_pista_que_une_dos_pads_los_conecta(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    r1, c1 = (next(i for i in placa.items if i.ref == r) for r in ("R1.1", "C1.1"))
    placa.items.append(modelo.Item("pista", "VCC", frozenset(["F.Cu"]),
                                   geometria.Capsula(r1.puntos[0], c1.puntos[0], 0.125), ancho=0.25))
    placa.invalidar()
    assert sum(1 for c in placa.ratsnest() if c.red == "VCC") == 2


def test_relleno_de_zona_conecta_los_pads_que_toca(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    relleno = geometria.Poligono([(5, 18), (40, 18), (40, 30), (5, 30)] + [(5 + k * 0.1, 30) for k in range(1, 80)][::-1])
    placa.items.append(modelo.Item("relleno", "GND", frozenset(["F.Cu", "B.Cu"]), relleno))
    placa.invalidar()
    # C1.2 (F.Cu) y J1.3 (pasante) quedan en el relleno; U1.4 (y=16.9) no
    assert sum(1 for c in placa.ratsnest() if c.red == "GND") == 1


def test_kicad5_no_se_rutea(tmp_path):
    f = tmp_path / "viejo.kicad_pcb"
    f.write_text("(kicad_pcb (version 20171130) (host pcbnew 5.1))", encoding="utf-8")
    with pytest.raises(modelo.FormatoNoSoportado, match="KiCad 6"):
        modelo.leer(f)


def test_reglas_del_kicad_pro(tmp_path):
    placa_juguete.escribir(tmp_path)
    r = reglas_diseno.leer(tmp_path / "juguete.kicad_pro")
    assert r.clase("VCC").nombre == "Power" and r.clase("VCC").ancho == 0.5
    assert r.clase("PWR_MOTOR").nombre == "Power"          # por patrón
    assert r.clase("/SDA").nombre == "Default"
    assert r.separacion("VCC", "SIG") == 0.25              # manda la más grande
    assert r.separacion_borde == 0.3
    assert reglas_diseno.leer(None).clase("x").ancho == 0.25  # sin .kicad_pro: los valores de KiCad


def test_chip555_toml_ruteo(tmp_path):
    (tmp_path / "chip555.toml").write_text('[ruteo]\nno_tocar = ["USB_D*"]\ncapas = ["F.Cu"]\n', encoding="utf-8")
    i = intencion.leer(tmp_path)
    assert i.ruteo == {"no_tocar": ["USB_D*"], "capas": ["F.Cu"]}
    (tmp_path / "chip555.toml").write_text('[ruteo]\nno_tocar = "USB_D+"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="lista"):
        intencion.leer(tmp_path)


def test_arbol_minimo_une_todos_los_grupos():
    aristas = modelo._arbol_minimo([[(0, 0)], [(10, 0)], [(1, 0)], [(11, 0)]])
    assert len(aristas) == 3
    assert sum(math.dist(p, q) for _, _, p, q in aristas) == pytest.approx(1 + 9 + 1)


def test_huella_con_transform_de_kicad_10_99(tmp_path):
    """KiCad 10.99 guarda la posición de la huella en (transform (translate x y) (rotate a)) en vez de (at x y a)."""
    texto = placa_juguete.placa("kicad10").replace('(footprint "Lib:R2" (layer "F.Cu") (uuid "00000000-0000-0000-0000-0000',
                                                   '(footprint "Lib:R2" (layer "F.Cu") (uuid "00000000-0000-0000-0000-1000')
    texto = texto.replace("(at 32 8 90)", "(transform (translate 32 8) (rotate 90) (scale 1 1))")
    assert "(transform" in texto
    f = tmp_path / "nueva.kicad_pcb"
    f.write_text(texto, encoding="utf-8")
    pads = {i.ref: i for i in modelo.leer(f).items if i.tipo == "pad"}
    assert pads["R2.1"].puntos[0] == pytest.approx((32, 8.8))
