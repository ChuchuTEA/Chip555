"""Plugin de KiCad con un KiCad falso (sin KiCad instalado): ubica el proyecto, revisa y selecciona."""
import importlib.util
import json
import sys
import types

import pytest

from conftest import RAIZ
from test_reglas import PLACA


def cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Texto:
    def __init__(self, v):
        self.value = v


class Huella:
    def __init__(self, ref):
        self.reference_field = types.SimpleNamespace(text=Texto(ref))


class Placa:
    def __init__(self, carpeta, nombre):
        self.carpeta, self.name, self.seleccion = carpeta, nombre, []

    def get_project(self):
        return types.SimpleNamespace(path=str(self.carpeta))

    def get_footprints(self):
        return [Huella(r) for r in ("U1", "U2", "U4", "D1", "C1")]

    def clear_selection(self):
        self.seleccion = []

    def add_to_selection(self, items):
        self.seleccion += [i.reference_field.text.value for i in items]


@pytest.fixture
def kicad_falso(proyecto, tmp_path, monkeypatch):
    carpeta = tmp_path / "mi_placa"
    carpeta.mkdir()
    (carpeta / "mi_placa.kicad_pcb").write_text(PLACA, encoding="utf-8")
    (carpeta / "mi_placa.kicad_pro").write_text("{}", encoding="utf-8")
    placa = Placa(carpeta, "mi_placa.kicad_pcb")
    kipy = types.ModuleType("kipy")
    kipy.KiCad = lambda: types.SimpleNamespace(get_board=lambda: placa,
                                               get_kicad_binary_path=lambda n: "/no/existe/kicad-cli")
    monkeypatch.setitem(sys.modules, "kipy", kipy)
    monkeypatch.setenv("CHIP555_HOME", str(RAIZ))
    monkeypatch.delenv("KICAD_CLI", raising=False)
    return placa


def test_plugin_revisa_el_proyecto_abierto_y_selecciona(kicad_falso, monkeypatch):
    plugin = cargar("chip555_revisar", RAIZ / "kicad_plugin" / "chip555" / "chip555_revisar.py")
    monkeypatch.chdir(RAIZ)
    resultado, board = plugin.main(ui=False)
    assert resultado.entrada.name == "mi_placa.kicad_pro" and "PCB" in resultado.origen
    assert any(h.ref == "D1" and h.nivel == "CONFIRMADO" for h in resultado.hallazgos)  # el diodo al revés
    assert (kicad_falso.carpeta / "mi_placa_revision.html").exists()
    assert plugin.seleccionar(board, plugin.referencias("U2, U4")) == 2
    assert board.seleccion == ["U2", "U4"]


def test_plugin_json_es_valido():
    datos = json.loads((RAIZ / "kicad_plugin" / "chip555" / "plugin.json").read_text(encoding="utf-8"))
    accion = datos["actions"][0]
    assert (RAIZ / "kicad_plugin" / "chip555" / accion["entrypoint"]).exists()
    assert all((RAIZ / "kicad_plugin" / "chip555" / i).exists() for i in accion["icons-light"])
    assert set(accion["scopes"]) <= {"pcb", "schematic"}
    # el mismo identificador que el paquete del PCM, y sin nombres de empresa: lo público lleva solo el del autor
    import re
    pcm = (RAIZ / "dev" / "empaquetar_pcm.py").read_text(encoding="utf-8")
    assert datos["identifier"] == re.search(r'IDENT = "([^"]+)"', pcm).group(1)
    assert "andes" not in json.dumps(datos).lower()


def test_generador_bom_desde_el_esquematico(proyecto, tmp_path):
    bom = cargar("chip555_bom", RAIZ / "kicad_plugin" / "chip555_bom.py")
    from conftest import FIXTURES
    salida = tmp_path / "placa"
    assert bom.main(["x", str(FIXTURES / "placa_prueba.xml"), str(salida), "--no-abrir"]) == 0
    assert "RESET" in (tmp_path / "placa_revision.md").read_text(encoding="utf-8")


def test_instalador_copia_el_plugin(tmp_path):
    inst = cargar("instalar_plugin_kicad", RAIZ / "instalar_plugin_kicad.py")
    for v in ("8.0", "9.0", "10.0"):
        (tmp_path / "KiCad" / v).mkdir(parents=True)
    assert inst.main(["--donde", str(tmp_path / "KiCad")]) == 0
    assert not (tmp_path / "KiCad" / "8.0" / "plugins").exists()  # KiCad 8 no tiene IPC API
    for v in ("8.0", "9.0", "10.0"):  # el clásico, en todas
        clasico = tmp_path / "KiCad" / v / "scripting" / "plugins" / "chip555_revisar"
        assert (clasico / "__init__.py").exists()
        assert (clasico / "chip555_home.txt").read_text(encoding="utf-8") == str(RAIZ)
    assert not (tmp_path / "KiCad" / "10.0" / "plugins" / "chip555").exists()  # IPC solo con --ipc
    assert inst.main(["--donde", str(tmp_path / "KiCad"), "--ipc"]) == 0
    assert (tmp_path / "KiCad" / "10.0" / "plugins" / "chip555" / "plugin.json").exists()


def test_plugin_clasico_registra_y_selecciona(monkeypatch, proyecto, tmp_path):
    """Con pcbnew y wx falsos: se registra con su botón y selecciona por referencia."""
    registrados = []

    class ActionPlugin:
        def register(self):
            self.defaults()
            registrados.append(self)

    pcbnew = types.SimpleNamespace(ActionPlugin=ActionPlugin, Refresh=lambda: None, FocusOnItem=lambda x: None)
    monkeypatch.setitem(sys.modules, "pcbnew", pcbnew)
    monkeypatch.setitem(sys.modules, "wx", types.SimpleNamespace(Frame=object))
    mod = cargar("chip555_revisar", RAIZ / "kicad_plugin" / "chip555_clasico" / "__init__.py")
    assert registrados and registrados[0].show_toolbar_button and registrados[0].name == "Revisar con Chip555"

    class FP:
        def __init__(self, r):
            self.r, self.sel = r, r == "C1"
        def GetReference(self):
            return self.r
        def SetSelected(self):
            self.sel = True
        def ClearSelected(self):
            self.sel = False
        def IsSelected(self):
            return self.sel

    fps = [FP(r) for r in ("U1", "U2", "C1")]
    board = types.SimpleNamespace(GetFootprints=lambda: fps)
    assert mod.seleccionar(board, ["U2"]) == 1
    assert [f.r for f in fps if f.sel] == ["U2"]


def test_paquete_pcm_autocontenido(tmp_path):
    import zipfile
    pcm = cargar("empaquetar_pcm", RAIZ / "dev" / "empaquetar_pcm.py")
    z = zipfile.ZipFile(pcm.armar(tmp_path / "p.zip"))
    nombres = set(z.namelist())
    assert {"metadata.json", "plugins/__init__.py", "plugins/Agent/core/revision.py", "resources/icon.png",
            "plugins/chip_cards/pack-basics/LM555.json"} <= nombres
    assert {"plugins/LICENSE", "plugins/LICENSING.md"} <= nombres
    assert not any("chip555_home.txt" in n or "__pycache__" in n for n in nombres)
    meta = json.loads(z.read("metadata.json"))
    assert meta["type"] == "plugin" and meta["versions"][0]["version"] == (RAIZ / "VERSION").read_text().strip().split("-")[0]


def test_plugin_revisa_con_el_python_del_sistema(monkeypatch, tmp_path):
    """Dentro de KiCad no hay pypdfium2: la revisión corre afuera, con el Python del sistema."""
    from test_reglas import PLACA
    registrados = []

    class ActionPlugin:
        def register(self):
            registrados.append(self)

    monkeypatch.setitem(sys.modules, "pcbnew", types.SimpleNamespace(ActionPlugin=ActionPlugin))
    monkeypatch.setitem(sys.modules, "wx", types.SimpleNamespace(Frame=object))
    mod = cargar("chip555_revisar2", RAIZ / "kicad_plugin" / "chip555_clasico" / "__init__.py")
    monkeypatch.setattr(mod, "python_del_sistema", lambda: sys.executable)
    pcb = tmp_path / "p.kicad_pcb"
    pcb.write_text(PLACA, encoding="utf-8")
    r = mod.revisar_afuera(RAIZ, pcb)
    assert r and r.alertas >= 1 and any(h.ref == "D1" for h in r.hallazgos)
    assert r.reporte.with_suffix(".html").exists()


def test_plugin_con_exe_no_necesita_python(tmp_path, monkeypatch):
    import instalar_plugin_kicad as ip
    monkeypatch.setenv("CHIP555_EXE", r"C:\Programas\Chip555\chip555.exe")
    destino = ip.instalar(tmp_path / "10.0")
    assert (destino / "chip555_exe.txt").read_text(encoding="utf-8").endswith("chip555.exe")


def test_quitar_solo_borra_lo_de_chip555(tmp_path, monkeypatch):
    import instalar_plugin_kicad as ip
    v = tmp_path / "KiCad" / "10.0"
    monkeypatch.setenv("CHIP555_EXE", str(tmp_path / "chip555.exe"))  # como lo instala el instalador
    nuestro = ip.instalar(v)
    ajeno = v / "scripting" / "plugins" / "otro"
    ajeno.mkdir(parents=True)
    assert ip.quitar(v) == [nuestro]
    assert not nuestro.exists() and ajeno.exists()


def test_el_desinstalador_no_borra_el_boton_del_modo_contribuidor(tmp_path, monkeypatch):
    import instalar_plugin_kicad as ip
    monkeypatch.delenv("CHIP555_EXE", raising=False)
    v = tmp_path / "KiCad" / "10.0"
    desde_el_codigo = ip.instalar(v)  # apunta al repo, sin chip555_exe.txt
    assert ip.quitar(v) == [] and desde_el_codigo.exists()


def test_refrescar_actualiza_el_boton_viejo_sin_perder_a_donde_apunta(tmp_path):
    import instalar_plugin_kicad as ip
    v = tmp_path / "KiCad" / "10.0"
    v.mkdir(parents=True)
    destino = ip.instalar(v)
    (destino / "chip555_exe.txt").write_text("C:/Programas/chip555.exe", encoding="utf-8")
    (destino / "__init__.py").write_text("# versión vieja", encoding="utf-8")
    assert ip.refrescar(tmp_path / "KiCad") == [destino]
    assert (destino / "__init__.py").read_bytes() == (ip.CLASICO / "__init__.py").read_bytes()
    assert (destino / "chip555_exe.txt").read_text(encoding="utf-8") == "C:/Programas/chip555.exe"
    assert ip.refrescar(tmp_path / "KiCad") == []  # ya está al día: no toca nada
