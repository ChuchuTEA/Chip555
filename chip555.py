"""Chip555: revisa tus placas de KiCad contra datasheets, símbolos oficiales y reglas de diseño.

Uso (usuario):
  chip555 revisar <archivo>      revisa un .kicad_sch / .kicad_pcb / .kicad_pro (sin archivo: te lo pide)
  chip555 revisar-todo [carpetas] [--informes DIR]   todos los proyectos de la PC, con un índice
  chip555 mcp [--config]         servidor para agentes de IA (Claude, Cursor...)
  chip555 arreglar <lib.kicad_sym>  corrige tu librería contra los símbolos oficiales (vista previa)
  chip555 rutear <placa.kicad_pcb>  rutea lo que falta en una copia (nunca toca lo que ya ruteaste)
  chip555 plugin                 instala el botón "Revisar con Chip555" en KiCad
  chip555 actualizar             descarga/actualiza los packs de Chip Cards
  chip555 estado                 qué tiene instalado (cards, KiCad, modelo de IA)
  chip555 chat                   asistente con IA (opcional: Ollama local o tu API key)

Modo contribuidor (generar cards, evals, aportar a Chip555-packs): `chip555 --dev ...` o CHIP555_DEV=1
"""
import os
import runpy
import sys
from pathlib import Path

for _flujo in (sys.stdout, sys.stderr):  # en Windows, con stdout a un pipe (botón de KiCad, CI) un "Ω" rompía todo
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass



def carpeta_datos() -> Path:
    """Dónde vive la app instalada desde el .exe: %LOCALAPPDATA%\\Chip555 (o CHIP555_DATA).
    Modo pendrive: si junto al .exe hay un portable.txt, todo vive al lado del .exe y no se toca la PC."""
    if os.environ.get("CHIP555_DATA"):
        return Path(os.environ["CHIP555_DATA"])
    if getattr(sys, "frozen", False) and (Path(sys.executable).parent / "portable.txt").exists():
        return Path(sys.executable).parent / "datos"
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "Chip555"


def desplegar(origen: Path, destino: Path) -> Path:
    """El .exe trae la app adentro (carpeta temporal que se borra al cerrar). La copia a una carpeta fija con la
    misma estructura que el repo, así los packs, el índice y el plugin de KiCad tienen dónde vivir.
    El código se reemplaza si cambió la versión; tus cards y tu .env nunca se pisan."""
    import shutil
    version = (origen / "VERSION").read_text(encoding="utf-8").strip()
    try:  # dos builds de la misma versión (1.0.0-rc1 rearmado) son distintos: cuenta el .exe, no solo el número
        exe = Path(sys.executable).stat()
        version += f" {exe.st_size} {int(exe.st_mtime)}"
    except OSError:
        pass
    marca = destino / ".build"  # se escribe al terminar la copia: si falta, la copia quedó a medias
    if marca.exists() and marca.read_text(encoding="utf-8").strip() == version:
        return destino
    destino.mkdir(parents=True, exist_ok=True)
    marca.unlink(missing_ok=True)  # si se corta a la mitad (se cerró, se colgó la PC), la próxima vez copia de nuevo
    for item in origen.iterdir():
        dst = destino / item.name
        if item.name == "chip_cards":  # solo agrega las que no tienes
            for f in item.rglob("*"):
                if f.is_file() and not (dst / f.relative_to(item)).exists():
                    (dst / f.relative_to(item)).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dst / f.relative_to(item))
        elif item.is_dir():
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(item, dst)
        else:
            shutil.copy2(item, dst)
    marca.write_text(version, encoding="utf-8")  # la marca de "copia completa", con el build
    return destino


def idioma_del_instalador(carpeta_exe: Path) -> str:
    """El idioma que eligió la persona en el instalador (idioma.txt junto al .exe), o vacío."""
    try:
        return (carpeta_exe / "idioma.txt").read_text(encoding="utf-8").strip()[:5]
    except OSError:
        return ""


if getattr(sys, "frozen", False):
    if idioma_del_instalador(Path(sys.executable).parent):
        os.environ.setdefault("CHIP555_LANG", idioma_del_instalador(Path(sys.executable).parent))
    ROOT = desplegar(Path(sys._MEIPASS) / "app", carpeta_datos())
    os.environ.setdefault("CHIP555_DATA", str(ROOT))  # todo lo que se guarde (aviso de versión, cache) va ahí, también en el pendrive
else:
    ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Agent"))

DEV = {  # comando → (script en dev/, qué hace)
    "cargador": ("cargador_nocturno.py", "busca datasheets y genera cards (Ollama/GPU)"),
    "semillas": ("semillas_desde_kicad.py", "pone primero en la cola los chips de tus proyectos"),
    "aprobar": ("aprobar_card.py", "revisas una card contra el datasheet y sube su confianza"),
    "eval": ("eval_runner.py", "eval de comportamiento del asistente"),
    "eval-cards": ("eval_cards.py", "eval de cards contra las referencias"),
    "eval-revision": ("eval_revision.py", "falsas alarmas y detección con placas reales (bajar-placas primero)"),
    "bajar-placas": ("bajar_placas.py", "baja las placas de código abierto de evals/placas.txt"),
    "eval-ruteo": ("eval_ruteo.py", "autorruteador: saca redes de placas reales y las vuelve a rutear"),
    "ratsnest": ("comparar_ratsnest.py", "compara el ratsnest de Chip555 con el DRC de kicad-cli"),
    "pcm": ("empaquetar_pcm.py", "arma el zip para el Plugin and Content Manager de KiCad"),
    "publicar": ("publicar_packs.py", "arma packs_out/ para subir a Chip555-packs"),
    "bot": ("slack_bot.py", "bot de Slack Benny-HW"),
}


def modo_dev(argv) -> bool:
    return "--dev" in argv or os.environ.get("CHIP555_DEV", "").lower() in ("1", "true", "si", "sí")


def ayuda(dev: bool) -> str:
    texto = __doc__
    if dev:
        texto += "\nModo contribuidor:\n" + "\n".join(f"  chip555 dev {k:<11} {d}" for k, (_, d) in DEV.items())
        texto += "\n  (cada uno acepta --help o sus opciones de siempre)\n"
    return texto


def estado() -> int:
    from core.card_index import sincronizar, buscar  # noqa: F401
    from core.card_schema import nivel_confianza
    from core.kicad import buscar_kicad_cli
    from core.simbolos import Indice, carpetas_oficiales
    import json
    niveles = {}
    for p in (ROOT / "chip_cards").rglob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if "part_number" in d:
            niveles[nivel_confianza(d)] = niveles.get(nivel_confianza(d), 0) + 1
    print(f"Chip Cards: {sum(niveles.values())} ("
          + ", ".join(f"{n} {k}" for k, n in sorted(niveles.items())) + ")")
    cli = buscar_kicad_cli()
    print(f"kicad-cli: {cli or 'no encontrado (se revisa el .kicad_pcb directo)'}")
    carpetas = carpetas_oficiales()
    print(f"Símbolos oficiales de KiCad: {len(Indice.oficial(carpetas)) if carpetas else 0}"
          + (f" en {carpetas[0]}" if carpetas else " (pon KICAD8_SYMBOL_DIR en el .env si tienes KiCad)"))
    from core.ruteo.busqueda import motor
    print(f"Autorruteador: núcleo en {motor()}" + ("" if motor() == "Rust" else " (anda igual; con el de Rust es "
                                                                              "unas 3 veces más rápido)"))
    print(f"Asistente IA: LLM_MODE={os.environ.get('LLM_MODE', 'local')} (opcional; revisar no lo usa)")
    return 0


def main(argv) -> int:
    from core.env import cargar_env
    cargar_env()
    dev = modo_dev(argv)
    args = [a for a in argv if a != "--dev"]
    if args and args[0] in ("--version", "version"):
        print((ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "dev")
        return 0
    if not args:
        if getattr(sys, "frozen", False):  # doble clic en el .exe: revisar directamente
            args = ["revisar"]
        else:
            print(ayuda(dev))
            return 0
    if args[0] in ("-h", "--help", "ayuda"):
        print(ayuda(dev))
        return 0
    cmd, resto = args[0], args[1:]
    try:  # el botón de KiCad es una copia: si Chip555 se actualizó, que se actualice también (sin pedir nada)
        from instalar_plugin_kicad import refrescar
        refrescar()
    except Exception:
        pass
    if cmd == "mcp":  # servidor para agentes de IA (Claude, Cursor...): ver docs/MCP.md
        from core import servidor_mcp
        if "--config" in resto:
            print(servidor_mcp.configuracion())
            return 0
        sys.path.insert(0, str(ROOT))
        servidor_mcp.main()
        return 0
    if cmd == "revisar-todo":  # todos los proyectos de la PC (o de las carpetas dadas), con un índice
        return revisar_todo(resto)
    if cmd == "revisar":
        return _script(ROOT / "revisar_kicad.py", resto)
    if cmd == "arreglar":
        if not [a for a in resto if not a.startswith("--")]:  # desde el menú Inicio: pedir el archivo
            elegido = _pedir_archivo("Elige tu librería de símbolos", "*.kicad_sym")
            if not elegido:
                return 2
            resto = [str(elegido), *resto]
        return _script(ROOT / "arreglar_simbolos.py", resto)
    if cmd == "rutear":  # autorruteador propio (capítulo 9): ver docs/ROUTING.md
        from core.ruteo import cli as rutear_cli
        return rutear_cli.main(resto)
    if cmd == "plugin":
        if getattr(sys, "frozen", False):
            os.environ["CHIP555_EXE"] = sys.executable  # el generador de BOM llama al .exe, no hace falta Python
        return _script(ROOT / "instalar_plugin_kicad.py", resto)
    if cmd == "bom":  # lo llama KiCad desde "Generar lista de materiales": chip555 bom "%I" "%O"
        return _script(ROOT / "kicad_plugin" / "chip555_bom.py", resto)
    if cmd == "actualizar":
        from core.packs import catalogo, instalar_pack
        ok_total = True
        for nombre in catalogo():
            ok, msg = instalar_pack(nombre)
            ok_total &= ok
            print(("✓ " if ok else "✗ ") + msg.splitlines()[0])
        return 0 if ok_total else 1
    if cmd == "estado":
        return estado()
    if cmd == "chat":
        if getattr(sys, "frozen", False):
            print("El asistente con IA no viene en el instalador (necesita PyQt6 y Ollama o una API key).\n"
                  "Para usarlo: instala desde el código (README, modo contribuidor).")
            return 2
        return _script(ROOT / "Agent" / "main.py", resto)
    if cmd == "dev":
        if getattr(sys, "frozen", False):
            print("El modo contribuidor necesita el código fuente: git clone https://github.com/ChuchuTEA/Chip555")
            return 2
        if not dev:
            print("Eso es del modo contribuidor: `chip555 --dev dev ...` o CHIP555_DEV=1.")
            return 2
        if not resto or resto[0] not in DEV:
            print(ayuda(True))
            return 2
        return _script(ROOT / "dev" / DEV[resto[0]][0], resto[1:])
    print(f"No conozco el comando '{cmd}'.\n" + ayuda(dev))
    return 2


def revisar_todo(args) -> int:
    from core.revision_lote import buscar_proyectos, carpetas_habituales, indice_html, revisar_todos
    informes = None
    if "--informes" in args:
        i = args.index("--informes")
        if i + 1 >= len(args):
            print("Falta la carpeta después de --informes.")
            return 2
        informes, args = Path(args[i + 1]), args[:i] + args[i + 2:]
    raices = [Path(a) for a in args] or carpetas_habituales()
    print("Buscando proyectos de KiCad en: " + ", ".join(str(r) for r in raices))
    proyectos = buscar_proyectos(raices)
    if not proyectos:
        print("No encontré proyectos de KiCad (.kicad_pro o .kicad_pcb).")
        return 1
    filas = revisar_todos(proyectos, informes)
    from core.revision import _se_puede_escribir
    carpeta = informes or Path.cwd()
    if not _se_puede_escribir(carpeta):  # desde el menú Inicio la carpeta actual puede ser la del programa
        carpeta = Path.home() / "Chip555 informes"
    indice = indice_html(filas, carpeta / "chip555_indice.html")
    con_errores = sum(1 for f in filas if f["confirmados"])
    print(f"\n{len(filas)} proyectos revisados, {con_errores} con errores seguros. Índice: {indice}")
    if os.environ.get("CHIP555_NO_ABRIR") != "1":
        import webbrowser
        webbrowser.open(indice.resolve().as_uri())
    return 1 if con_errores else 0


def _pedir_archivo(titulo: str, patron: str):
    try:
        import tkinter
        from tkinter import filedialog
        raiz = tkinter.Tk()
        raiz.withdraw()
        ruta = filedialog.askopenfilename(title=titulo, filetypes=[("KiCad", patron)])
        raiz.destroy()
        return Path(ruta) if ruta else None
    except Exception:
        return None


def _script(ruta: Path, args) -> int:
    viejo = sys.argv
    sys.argv = [str(ruta), *args]
    try:
        runpy.run_path(str(ruta), run_name="__main__")
        return 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    finally:
        sys.argv = viejo


if __name__ == "__main__":
    if getattr(sys, "frozen", False):  # el .exe: el botón de KiCad revisa con este mismo .exe
        os.environ.setdefault("CHIP555_EXE", sys.executable)
    pausa = "--pausa" in sys.argv
    codigo = main([a for a in sys.argv[1:] if a != "--pausa"] if pausa else sys.argv[1:])
    if pausa:
        input("\nPresiona Enter para cerrar...")
    sys.exit(codigo)
