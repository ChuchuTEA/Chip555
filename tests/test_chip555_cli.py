"""El punto de entrada: el usuario normal no ve las herramientas de contribuidor."""
import chip555


def test_ayuda_de_usuario_no_muestra_dev(capsys, monkeypatch):
    monkeypatch.delenv("CHIP555_DEV", raising=False)
    assert chip555.main([]) == 0
    salida = capsys.readouterr().out
    assert "chip555 revisar" in salida and "dev cargador" not in salida


def test_modo_dev_muestra_y_protege(capsys, monkeypatch):
    monkeypatch.delenv("CHIP555_DEV", raising=False)
    assert chip555.main(["dev", "cargador"]) == 2
    assert "modo contribuidor" in capsys.readouterr().out
    assert chip555.main(["--dev"]) == 0
    assert "dev cargador" in capsys.readouterr().out


def test_revisar_desde_el_cli(proyecto, tmp_path, capsys):
    from test_reglas import PLACA
    pcb = tmp_path / "p.kicad_pcb"
    pcb.write_text(PLACA, encoding="utf-8")
    assert chip555.main(["revisar", str(pcb)]) == 1  # hay una alerta confirmada (diodo al revés)
    assert (tmp_path / "p_revision.html").exists()


def test_comando_desconocido(capsys):
    assert chip555.main(["volar"]) == 2


def test_despliegue_del_exe_no_pisa_tus_cards(tmp_path):
    origen = tmp_path / "app"
    (origen / "Agent" / "core").mkdir(parents=True)
    (origen / "Agent" / "core" / "x.py").write_text("v1", encoding="utf-8")
    (origen / "chip_cards" / "pack-basics").mkdir(parents=True)
    (origen / "chip_cards" / "pack-basics" / "LM555.json").write_text("del pack", encoding="utf-8")
    (origen / "VERSION").write_text("1", encoding="utf-8")
    destino = tmp_path / "datos"
    chip555.desplegar(origen, destino)
    (destino / "chip_cards" / "pack-basics" / "LM555.json").write_text("mía, revisada", encoding="utf-8")
    (origen / "Agent" / "core" / "x.py").write_text("v2", encoding="utf-8")
    chip555.desplegar(origen, destino)  # misma versión: no toca nada
    assert (destino / "Agent" / "core" / "x.py").read_text(encoding="utf-8") == "v1"
    (origen / "VERSION").write_text("2", encoding="utf-8")
    chip555.desplegar(origen, destino)  # versión nueva: actualiza el código, no tus cards
    assert (destino / "Agent" / "core" / "x.py").read_text(encoding="utf-8") == "v2"
    assert (destino / "chip_cards" / "pack-basics" / "LM555.json").read_text(encoding="utf-8") == "mía, revisada"
