# PyInstaller: un solo chip555.exe para el usuario normal (revisar + plugin + packs). Sin IA, sin Qt, sin GPU.
# Construir:  pyinstaller instalador/chip555.spec --distpath dist --workpath build   (desde la raíz del repo)
# La app (Agent/core en .py, packs, plugin) va como datos y chip555.py la despliega en %LOCALAPPDATA%\Chip555:
# así el plugin de KiCad la puede importar y los packs que bajes no se pierden.
import ast
import sys
from pathlib import Path

RAIZ = Path(SPECPATH).parent
CODIGO = sorted((RAIZ / "Agent" / "core").rglob("*.py")) + [RAIZ / "revisar_kicad.py", RAIZ / "instalar_plugin_kicad.py",
                                                              RAIZ / "kicad_plugin" / "chip555_bom.py"]


def stdlib_usada(archivos):
    """El núcleo no se congela (va como .py): hay que incluir a mano la parte de la biblioteca estándar que usa."""
    nombres = set()
    for f in archivos:
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Import):
                nombres |= {a.name for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                nombres.add(n.module)
    return sorted(m for m in nombres if m.split(".")[0] in sys.stdlib_module_names)


def datos():
    out = [(str(RAIZ / "VERSION"), "app"), (str(RAIZ / "revisar_kicad.py"), "app"),
           (str(RAIZ / "instalar_plugin_kicad.py"), "app"), (str(RAIZ / "revisar.bat"), "app")]
    for carpeta in ("Agent/core", "skills", "kicad_plugin", "chip_cards/pack-basics"):
        for f in (RAIZ / carpeta).rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts and f.name != "ultimo_error.txt":
                out.append((str(f), str(Path("app") / f.parent.relative_to(RAIZ))))
    (RAIZ / "Agent" / "__init__.py").exists() and out.append((str(RAIZ / "Agent" / "__init__.py"), "app/Agent"))
    return out


def mcp_completo():
    """`chip555 mcp` (servidor para agentes de IA) importa el SDK de MCP desde el núcleo sin congelar: va entero."""
    try:
        from PyInstaller.utils.hooks import collect_submodules
        return collect_submodules("mcp", filter=lambda m: ".cli" not in m) + ["anyio._backends._asyncio"]
    except Exception:
        return []


def pdf_para_evidencia():
    """La evidencia del datasheet (la página con el texto resaltado) usa pypdfium2 y Pillow: van con sus binarios."""
    datos_pdf, binarios, ocultos = [], [], ["PIL.Image", "PIL.ImageDraw"]
    try:
        from PyInstaller.utils.hooks import collect_all
        for paquete in ("pypdfium2", "pypdfium2_raw"):
            try:
                d, b, h = collect_all(paquete)
                datos_pdf, binarios, ocultos = datos_pdf + d, binarios + b, ocultos + h
            except Exception:
                pass
    except Exception:
        pass
    return datos_pdf, binarios, ocultos


def nucleo_rust():
    """El núcleo del autorruteador en Rust (rust/, módulo chip555_nucleo) si está instalado al armar el .exe: va como
    módulo del .exe y además como archivo en app/, para el botón de KiCad (corre con el Python de KiCad y el wheel es
    abi3: sirve de 3.10 en adelante). Sin él todo anda igual, con la versión en Python."""
    import importlib.util
    try:
        spec = importlib.util.find_spec("chip555_nucleo")
    except (ImportError, ValueError):
        spec = None
    if not spec or not spec.origin:
        print("AVISO: sin chip555_nucleo (rust/): el ruteo del .exe va a usar la versión en Python")
        return [], []
    if spec.submodule_search_locations:  # maturin lo instala como paquete: carpeta con __init__.py y el .pyd/.so
        carpeta = Path(list(spec.submodule_search_locations)[0])
        archivos = [f for f in carpeta.iterdir() if f.is_file() and f.suffix in (".py", ".pyd", ".so", ".dylib")]
        return [(str(f), "app/chip555_nucleo") for f in archivos], ["chip555_nucleo"]
    return [(spec.origin, "app")], ["chip555_nucleo"]


PDF_DATOS, PDF_BINARIOS, PDF_OCULTOS = pdf_para_evidencia()
RUST_DATOS, RUST_OCULTOS = nucleo_rust()
a = Analysis([str(RAIZ / "chip555.py")], pathex=[], datas=datos() + PDF_DATOS + RUST_DATOS, binaries=PDF_BINARIOS,
             hiddenimports=stdlib_usada(CODIGO) + ["sqlite3", "tkinter", "tkinter.filedialog", "tkinter.ttk"]
             + mcp_completo() + PDF_OCULTOS + RUST_OCULTOS,
             excludes=["core", "PyQt6", "google", "slack_bolt", "pypdf", "pdfplumber"],
             noarchive=False)
pyz = PYZ(a.pure)
import sys  # noqa: E402

# el .ico es de Windows; en macOS y Linux el ejecutable va sin ícono (es de línea de comandos)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="chip555", console=True, upx=False,
          icon=str(RAIZ / "instalador" / "chip555.ico") if sys.platform == "win32" else None)
