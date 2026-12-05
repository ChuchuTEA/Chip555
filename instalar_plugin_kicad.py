"""Instala el botón "Revisar con Chip555" en KiCad.

Uso:  python instalar_plugin_kicad.py            (busca KiCad 9/10/11 en tus Documentos y copia el plugin)
      python instalar_plugin_kicad.py --donde C:\\Users\\vos\\Documents\\KiCad
Después, en KiCad: Preferencias → Plugins → activar "Habilitar servidor de API" y reiniciar KiCad.
Para KiCad 7/8 (o desde el esquemático) está chip555_bom.py: ver las instrucciones al final.
"""
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ORIGEN = ROOT / "kicad_plugin" / "chip555"              # plugin IPC (KiCad 9+, a futuro)
CLASICO = ROOT / "kicad_plugin" / "chip555_clasico"     # Action Plugin: el que aparece seguro en KiCad 6 a 10


def carpeta_documentos() -> Path:
    try:  # la de verdad (puede estar en OneDrive)
        import ctypes
        guid = ctypes.c_char_p(bytes.fromhex("D0 9A D3 FD 8F 23 AF 46 AD B4 6C 85 48 03 69 C7".replace(" ", "")))
        ruta = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(guid, 0, None, ctypes.byref(ruta)) == 0:
            return Path(ruta.value)
    except Exception:
        pass
    return Path.home() / "Documents"


def carpetas_kicad(base: Path | None = None) -> list[Path]:
    """Documentos/KiCad/<versión> de KiCad 6 en adelante (el botón clásico anda de 6 a 10; el IPC, de 9)."""
    bases = [base] if base else [Path(os.environ["KICAD_DOCUMENTS_HOME"])] if os.environ.get("KICAD_DOCUMENTS_HOME") \
        else [carpeta_documentos() / "KiCad", Path.home() / "Documents" / "KiCad", Path.home() / "OneDrive" / "Documents" / "KiCad",
              Path.home() / ".local" / "share" / "kicad"]  # Linux guarda los complementos ahí
    out = []
    for b in bases:
        if b and b.is_dir():
            for v in b.iterdir():
                m = re.fullmatch(r"(\d+)\.(\d+)", v.name)
                if v.is_dir() and m and int(m.group(1)) >= 6 and v not in out:
                    out.append(v)
    return sorted(out)


def _copiar(origen: Path, destino: Path) -> Path:
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(origen, destino, ignore=shutil.ignore_patterns("__pycache__", "ultimo_error.txt"))
    (destino / "chip555_home.txt").write_text(str(ROOT), encoding="utf-8")
    if os.environ.get("CHIP555_EXE"):  # instalado con el .exe: el botón revisa con él, sin Python en la PC
        (destino / "chip555_exe.txt").write_text(os.environ["CHIP555_EXE"], encoding="utf-8")
    return destino


def instalar(destino_version: Path, ipc: bool = False) -> Path:
    """Action Plugin clásico en scripting/plugins (KiCad 6–10). En 9+ también el IPC en plugins/.
    La carpeta NO se llama chip555: chocaría con chip555.py si la raíz del proyecto queda en sys.path."""
    version = int(destino_version.name.split(".")[0])
    if version >= 9 and (ipc or version >= 11):  # KiCad 10 no muestra el botón IPC: el clásico alcanza
        _copiar(ORIGEN, destino_version / "plugins" / "chip555")
    if version <= 10:
        return _copiar(CLASICO, destino_version / "scripting" / "plugins" / "chip555_revisar")
    return destino_version / "plugins" / "chip555"


def refrescar(base: Path | None = None) -> list[Path]:
    """Si el botón ya está instalado y su código quedó viejo (se actualizó Chip555), lo reemplaza por el actual.
    Conserva a dónde apunta (chip555_home.txt / chip555_exe.txt). Lo llama chip555 al arrancar; cuesta milisegundos."""
    hechos = []
    for v in carpetas_kicad(base):
        for destino, origen in ((v / "scripting" / "plugins" / "chip555_revisar", CLASICO), (v / "plugins" / "chip555", ORIGEN)):
            if not (destino / "chip555_home.txt").is_file():
                continue
            viejos = [f.name for f in origen.glob("*.py") if not (destino / f.name).exists()
                      or (destino / f.name).read_bytes() != f.read_bytes()]
            if viejos:
                for f in origen.iterdir():
                    if f.is_file() and f.name not in ("chip555_home.txt", "chip555_exe.txt", "ultimo_error.txt"):
                        shutil.copy2(f, destino / f.name)
                hechos.append(destino)
    return hechos


def quitar(destino_version: Path) -> list[Path]:
    """Borra el botón de esa versión de KiCad, solo si lo puso el instalador (tiene chip555_exe.txt). Un botón
    instalado desde el código (modo contribuidor, sin chip555_exe.txt) no lo toca el desinstalador del .exe."""
    borradas = []
    for d in (destino_version / "scripting" / "plugins" / "chip555_revisar", destino_version / "plugins" / "chip555"):
        if (d / "chip555_home.txt").is_file() and (d / "chip555_exe.txt").is_file():
            shutil.rmtree(d, ignore_errors=True)
            borradas.append(d)
    return borradas


def main(argv) -> int:
    base = Path(argv[argv.index("--donde") + 1]) if "--donde" in argv else None
    versiones = carpetas_kicad(base)
    if "--quitar" in argv:  # lo llama el desinstalador: que no quede un botón que apunta a un .exe borrado
        for v in versiones:
            for d in quitar(v):
                print(f"✓ quitado de {d}")
        return 0
    if not versiones:
        print("No encontré KiCad en tus Documentos (Documentos\\KiCad\\9.0, 10.0...): ábrelo una vez y vuelve a probar.")
        print("Abre KiCad una vez para que la cree, o indica la carpeta con --donde.")
    fallidas = []
    for v in versiones:
        try:
            print(f"✓ instalado en {instalar(v, ipc='--ipc' in argv)}")
        except OSError as e:  # típico: "Acceso controlado a carpetas" de Windows o Python de la Microsoft Store
            fallidas.append(v)
            print(f"✗ Windows no dejó escribir en {v / 'plugins'}: {e}")
            print(f"  Copia a mano la carpeta {ORIGEN} a {v / 'plugins' / 'chip555'} y crea ahí chip555_home.txt "
                  f"con esta línea: {ROOT}")
            print("  (Si tienes activado Seguridad de Windows → Protección contra ransomware → Acceso controlado a "
                  "carpetas, permite Python o desactívalo un momento.)")
    versiones = [v for v in versiones if v not in fallidas]
    if versiones:
        print("\nEn el Editor de placas: Herramientas → Complementos externos → Refrescar complementos.")
        print("Aparece el botón (chip con punto naranja) a la derecha de la barra de arriba.")
    print("\nDesde el esquemático, en cualquier versión (7 en adelante):")
    print("  Herramientas → Generar lista de materiales (legado) → + → este comando:")
    print(f'  "{os.environ["CHIP555_EXE"]}" bom "%I" "%O"' if os.environ.get("CHIP555_EXE") else
          f'  python "{ROOT / "kicad_plugin" / "chip555_bom.py"}" "%I" "%O"')
    return 0 if versiones else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
