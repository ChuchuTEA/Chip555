"""Capítulo 9.2: el autorruteador rutea lo que falta, verifica cada ruta y escribe una copia sin tocar el original."""
import shutil

import pytest

import placa_juguete
from core.kicad import buscar_kicad_cli
from core.ruteo import cli, escribir, modelo, rutear, verificar


def _todo_verificado(placa, nuevos):
    viejos = [i for i in placa.items if all(i is not n for n in nuevos)]
    indice = verificar.Indice(viejos)
    malos = []
    for n in nuevos:
        malos += verificar.problemas([n], placa, indice)
        indice.agregar(n)
    return malos


def test_rutea_todo_y_pasa_la_verificacion_exacta(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    r = rutear.rutear(placa)
    assert r.pendientes_antes == 10
    assert not r.fallidas, r.resumen()
    assert len(r.ruteadas) == 10 and r.pistas
    assert _todo_verificado(placa, r.nuevos) == []
    placa.invalidar()
    assert placa.ratsnest() == []
    # VCC es de la clase Power: pistas de 0,5 mm
    assert {n.ancho for n in r.pistas if n.red == "VCC"} == {0.5}


def test_la_copia_es_el_original_mas_lo_nuevo(tmp_path):
    pcb = placa_juguete.escribir(tmp_path)
    original = pcb.read_bytes()
    placa = modelo.leer(pcb)
    r = rutear.rutear(placa)
    copia = escribir.escribir_copia(placa, r.nuevos)
    assert pcb.read_bytes() == original                       # el original no se tocó
    assert copia.name == "juguete-chip555.kicad_pcb"
    assert copia.with_suffix(".kicad_pro").exists()           # con las reglas del proyecto
    texto, viejo = copia.read_text(encoding="utf-8"), original.decode("utf-8")
    fin = viejo.rstrip().rfind(")")
    assert texto.startswith(viejo[:fin]) and texto.endswith(viejo[fin:])  # solo se agregó al final
    assert texto.count(f'(group "{escribir.GRUPO}"') == 1
    assert "(segment (start 34.0 19.46) (end 29.0 19.46)" in texto  # la pista de la persona, igual
    leida = modelo.leer(copia)
    assert leida.ratsnest() == []
    nuevas = sum(1 for i in leida.items if i.tipo in ("pista", "via")) - 1
    assert nuevas == len(r.nuevos)
    with pytest.raises(ValueError, match="original"):
        escribir.escribir_copia(placa, r.nuevos, pcb)


@pytest.mark.parametrize("fmt,espera", [("kicad6", "(tstamp "), ("kicad9", '(uuid "'), ("kicad10", '(net "')])
def test_respeta_el_formato_de_cada_version(tmp_path, fmt, espera):
    placa = modelo.leer(placa_juguete.escribir(tmp_path, fmt))
    r = rutear.rutear(placa, redes=["SIG"])
    copia = escribir.escribir_copia(placa, r.nuevos)
    agregado = copia.read_text(encoding="utf-8")[len(placa_juguete.placa(fmt).rstrip()) - 1:]
    assert espera in agregado
    if fmt == "kicad6":
        assert "(uuid" not in agregado and "(id " in agregado
    if fmt != "kicad10":
        assert '(net "SIG")' not in agregado and "(net 3)" in agregado
    assert modelo.leer(copia).ratsnest() and all(c.red != "SIG" for c in modelo.leer(copia).ratsnest())


def test_respeta_crlf(tmp_path):
    pcb = placa_juguete.escribir(tmp_path)
    pcb.write_bytes(pcb.read_bytes().replace(b"\n", b"\r\n"))
    placa = modelo.leer(pcb)
    copia = escribir.escribir_copia(placa, rutear.rutear(placa, redes=["SIG"]).nuevos)
    datos = copia.read_bytes()
    assert datos.count(b"\n") == datos.count(b"\r\n")


def test_no_toca_las_redes_que_se_piden(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    r = rutear.rutear(placa, no_tocar=["CRUZ*"])
    assert r.no_tocadas == ["CRUZA"]
    assert all(n.red != "CRUZA" for n in r.nuevos)
    placa.invalidar()
    assert [c.red for c in placa.ratsnest()] == ["CRUZA"]
    assert "No toqué 1 redes" in r.resumen()


def test_solo_las_redes_pedidas(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    r = rutear.rutear(placa, redes=["OUT"])
    assert {n.red for n in r.nuevos} == {"OUT"} and len(r.ruteadas) == 2


def test_sale_de_un_pad_de_paso_fino(tmp_path):
    """QFN de 0,5 mm: el centro del pad queda dentro de la separación de los vecinos; tiene que salir por un tramo
    recto verificado y llegar igual."""
    placa = modelo.leer(placa_juguete.escribir(tmp_path, con_qfn=True))
    r = rutear.rutear(placa, redes=["FINO"])
    assert len(r.ruteadas) == 1, r.resumen()
    assert _todo_verificado(placa, r.nuevos) == []


def test_lo_que_no_entra_queda_en_el_ratsnest_con_motivo(tmp_path):
    placa = modelo.leer(placa_juguete.escribir(tmp_path))
    # un muro de cobre sin red que corta la placa de arriba a abajo en las dos capas
    from core.ruteo.geometria import Capsula
    placa.items.append(modelo.Item("grafico", "", frozenset(["F.Cu", "B.Cu"]), Capsula((14, -1), (14, 31), 0.5)))
    r = rutear.rutear(placa, redes=["SIG"])
    # R1.2 quedó del otro lado del muro: U1.2–R2.1 se rutea, R1.2 no
    assert len(r.ruteadas) == 1 and len(r.fallidas) == 1
    assert "rutear a mano" in r.resumen() and "no hay lugar libre" in r.fallidas[0][1]
    assert all(min(n.forma.a[0], n.forma.b[0]) > 14 for n in r.nuevos)


def test_cli_plan_y_copia(tmp_path, capsys):
    pcb = placa_juguete.escribir(tmp_path)
    assert cli.main([str(pcb), "--plan"]) == 0
    assert "faltan 10 conexiones" in capsys.readouterr().out
    assert cli.main([str(pcb.with_suffix(".kicad_pro")), "--sin-drc"]) == 0
    salida = capsys.readouterr().out
    assert "Ruteé 10 de 10" in salida and "original no se tocó" in salida
    assert (tmp_path / "juguete-chip555.kicad_pcb").exists()
    assert cli.main([str(tmp_path / "juguete-chip555.kicad_pcb"), "--plan"]) == 0
    assert "no falta conectar nada" in capsys.readouterr().out


def test_cli_lee_no_tocar_del_toml(tmp_path, capsys):
    pcb = placa_juguete.escribir(tmp_path)
    (tmp_path / "chip555.toml").write_text('[ruteo]\nno_tocar = ["CRUZA", "GND"]\n', encoding="utf-8")
    assert cli.main([str(pcb), "--sin-drc"]) == 0
    assert "No toqué 2 redes" in capsys.readouterr().out


def test_quitar_pistas_de_la_eval_deja_lo_demas_igual(tmp_path):
    from eval_ruteo import quitar_pistas
    texto = placa_juguete.placa("kicad9")
    sin = quitar_pistas(texto, {"VCC"}, {"VCC": 1})
    assert "(segment" not in sin and sin.count("\n") == texto.count("\n") - 1
    assert quitar_pistas(texto, {"GND"}, {"GND": 2}) == texto


@pytest.mark.skipif(not buscar_kicad_cli(), reason="sin kicad-cli")
def test_drc_de_kicad_sin_errores_nuevos(tmp_path):
    pcb = placa_juguete.escribir(tmp_path)
    placa = modelo.leer(pcb)
    copia = escribir.escribir_copia(placa, rutear.rutear(placa).nuevos)
    informe = cli.comparar_drc(pcb, copia)
    assert "no se pudo" in informe or "ningún error nuevo" in informe, informe
    shutil.rmtree(tmp_path, ignore_errors=True)
