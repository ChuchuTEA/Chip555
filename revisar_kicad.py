"""Revisa una placa de KiCad: reglas sin IA + símbolos oficiales de KiCad + Chip Cards.

Uso:  python revisar_kicad.py mi_placa.kicad_sch     (exporta la netlist con kicad-cli)
      python revisar_kicad.py mi_placa.kicad_pcb     (no necesita kicad-cli: lee el PCB directo)
      python revisar_kicad.py mi_placa.kicad_pro     (usa el esquemático, o el PCB si no hay kicad-cli)
      python revisar_kicad.py netlist.xml            (File → Export → Netlist → KiCad XML)
      revisar.bat  (doble clic: te pide el archivo; o arrastra el archivo encima)
Deja <nombre>_revision.md y .html junto al archivo. Sale con código 1 si hay [ALERTA] confirmadas.
"""
import os
import sys
from pathlib import Path

for _flujo in (sys.stdout, sys.stderr):  # en Windows, con stdout a un pipe (botón de KiCad, CI) un "Ω" rompía todo
    try:
        _flujo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Agent"))

from core.env import cargar_env  # noqa: E402
from core.revision import TIPOS, revisar_archivo  # noqa: E402


def ventana_propia() -> bool:
    """True si Windows abrió una consola solo para nosotros (doble clic): hay que pausar antes de cerrar."""
    try:
        import ctypes
        lista = (ctypes.c_uint * 4)()
        return ctypes.windll.kernel32.GetConsoleProcessList(lista, 4) <= 2
    except Exception:
        return False


def consola_visible(mostrar: bool):
    """Doble clic o acceso directo: la consola negra no le sirve a nadie si todo sale bien (el informe se abre en el
    navegador). Se esconde al arrancar y vuelve solo si hay un error que leer."""
    try:
        import ctypes
        ventana = ctypes.windll.kernel32.GetConsoleWindow()
        if ventana:
            ctypes.windll.user32.ShowWindow(ventana, 5 if mostrar else 0)  # SW_SHOW / SW_HIDE
    except Exception:
        pass


def avisar_en_ventana(texto: str):
    """Con la consola escondida, el aviso de versión nueva va en una ventanita."""
    try:
        import tkinter
        from tkinter import messagebox
        raiz = tkinter.Tk()
        raiz.withdraw()
        messagebox.showinfo("Chip555", texto)
        raiz.destroy()
    except Exception:
        print(texto)


def pedir_archivo() -> Path | None:
    try:
        import tkinter
        from tkinter import filedialog
        raiz = tkinter.Tk()
        raiz.withdraw()
        ruta = filedialog.askopenfilename(title="Elige el esquemático o PCB de KiCad",
                                          filetypes=[("KiCad", " ".join(f"*{t}" for t in TIPOS))])
        raiz.destroy()
        return Path(ruta) if ruta else None
    except Exception:
        return None


def main() -> int:
    cargar_env()
    args = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and sys.argv[i - 1] != "--json"]
    entrada = Path(args[0]).resolve() if args else pedir_archivo()
    if not entrada:
        if getattr(sys, "frozen", False) or os.environ.get("CHIP555_EXE"):  # instalado: no hay "python ..." que valga
            print("Uso:  chip555 revisar mi_placa.kicad_pro   (o .kicad_sch, .kicad_pcb, netlist .xml)\n"
                  "      chip555 revisar-todo                  (todos los proyectos de Documentos, Escritorio y Descargas)")
        else:
            print(__doc__)
        return 2
    print(f"Revisando {entrada.name}...")
    # el botón de KiCad (--json) no corre el ERC/DRC: dentro de KiCad ya están a un clic, y la ventana tiene que ser rápida
    r = revisar_archivo(entrada, kicad_erc=False if ("--json" in sys.argv or "--sin-erc" in sys.argv) else None)
    if "--explicar" in sys.argv or os.environ.get("CHIP555_EXPLICAR", "") in ("1", "si", "sí", "true"):
        from core.revision import agregar_explicacion
        agregar_explicacion(r)
    if "--json" in sys.argv:  # lo usa el plugin de KiCad (corre con el Python del sistema, que lee PDFs)
        import json
        from core.traduccion import T, traducir
        destino = Path(sys.argv[sys.argv.index("--json") + 1])
        probables = sum(h.nivel == "PROBABLE" for h in r.hallazgos)
        origen = T(r.origen) if r.origen in ("esquemático", "PCB", "PCB, sin kicad-cli", "netlist exportada") else r.origen
        textos = {"estado": T("kicad_estado", c=r.alertas, p=probables, f=origen),
                  "columnas": T("kicad_columnas").split("|"), "abrir": T("kicad_abrir"), "cerrar": T("kicad_cerrar"),
                  "seleccionado": T("kicad_seleccionado", r="{r}", n="{n}"), "no_encontrado": T("kicad_no_encontrado"),
                  "niveles": {n: T(n) for n in ("CONFIRMADO", "PROBABLE", "INFO")}}
        destino.write_text(json.dumps({
            "entrada": str(r.entrada), "origen": r.origen, "alertas": r.alertas, "textos": textos,
            "reporte": str(r.reporte) if r.reporte else "",
            # PCB de KiCad 5: la limitación va como primera fila, para que se vea en la ventana
            "hallazgos": ([{"nivel": "INFO", "ref": "PCB", "pin": "", "evidencia": [], "oculto": False,
                            "mensaje": T("kicad5", c=r.kicad5[0], t=r.kicad5[1]).replace("**", "")}] if r.kicad5 else [])
                         + [{"nivel": h.nivel, "ref": h.ref, "pin": h.pin, "mensaje": traducir(h.mensaje),
                           "evidencia": [traducir(e) for e in h.evidencia],
                           "oculto": h.nivel == "INFO" and ("sin Chip Card" in h.mensaje
                                                            or h.mensaje.startswith("símbolo verificado"))}
                          for h in r.hallazgos]}, ensure_ascii=False), encoding="utf-8")
    print(r.markdown)
    html = r.reporte.with_suffix(".html")
    print(f"\n→ {r.reporte}\n→ {html}")
    print("\n" + veredicto(r))
    # doble clic o menú Inicio: abrir el informe solo; nadie tiene que ir a buscar el .html a la carpeta
    if (ventana_propia() or "--abrir" in sys.argv) and "--json" not in sys.argv:
        if html.exists() and os.environ.get("CHIP555_NO_ABRIR") != "1":
            import webbrowser
            webbrowser.open(html.as_uri())
        aviso_de_version(en_ventana=ventana_propia())
    return 1 if r.alertas else 0


def aviso_de_version(en_ventana: bool = False):
    """Una línea al final si hay versión nueva (una consulta por día; sin internet, nada)."""
    from core.actualizaciones import URL_RELEASES, version_nueva
    from core.traduccion import T
    actual = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else ""
    nueva = version_nueva(actual)
    if nueva:
        texto = T("version_nueva", v=nueva, url=URL_RELEASES)
        avisar_en_ventana(texto) if en_ventana else print("\n" + texto)


def veredicto(r) -> str:
    """Una línea que se entiende sin leer el resto, en el idioma del informe."""
    from core.traduccion import T
    probables = sum(1 for h in r.hallazgos if h.nivel == "PROBABLE")
    if r.alertas:
        return T("ver_errores", n=r.alertas) + (T("ver_ademas", n=probables) if probables else "")
    if probables:
        return T("ver_probables", n=probables)
    return T("ver_ok")


if __name__ == "__main__":
    # --json = lo llama el botón de KiCad, sin ventana: nunca esperar un Enter
    propia = ventana_propia() and "--json" not in sys.argv
    if propia and "--pausa" not in sys.argv:
        consola_visible(False)  # se ve el selector de archivo y después el informe en el navegador, nada más
    pausar = "--pausa" in sys.argv and "--json" not in sys.argv
    try:
        codigo = main()
    except (ValueError, FileNotFoundError, PermissionError) as e:  # errores esperables: el mensaje ya explica qué hacer
        print(f"\nERROR: {e}")
        codigo, pausar = 3, pausar or propia
    except Exception as e:  # que el error se pueda leer antes de que se cierre la ventana
        print(f"\nERROR: {type(e).__name__}: {e}")
        codigo, pausar = 3, pausar or propia
    if pausar:
        consola_visible(True)
        input("\nPresiona Enter para cerrar...")
    sys.exit(codigo)
