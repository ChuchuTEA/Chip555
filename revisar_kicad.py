"""Revisa una placa de KiCad: reglas sin IA + símbolos oficiales de KiCad + Chip Cards.

Uso:  python revisar_kicad.py mi_placa.kicad_sch     (exporta la netlist con kicad-cli)
      python revisar_kicad.py mi_placa.kicad_pcb     (no necesita kicad-cli: lee el PCB directo)
      python revisar_kicad.py mi_placa.kicad_pro     (usa el esquemático, o el PCB si no hay kicad-cli)
      python revisar_kicad.py netlist.xml            (File → Export → Netlist → KiCad XML)
      revisar.bat  (doble clic: te pide el archivo; o arrastrá el archivo encima)
Deja <nombre>_revision.md y .html junto al archivo. Sale con código 1 si hay [ALERTA] confirmadas.
"""
import sys
from pathlib import Path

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


def pedir_archivo() -> Path | None:
    try:
        import tkinter
        from tkinter import filedialog
        raiz = tkinter.Tk()
        raiz.withdraw()
        ruta = filedialog.askopenfilename(title="Elegí el esquemático o PCB de KiCad",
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
        print(__doc__)
        return 2
    print(f"Revisando {entrada.name}...")
    r = revisar_archivo(entrada)
    if "--json" in sys.argv:  # lo usa el plugin de KiCad (corre con el Python del sistema, que lee PDFs)
        import json
        destino = Path(sys.argv[sys.argv.index("--json") + 1])
        destino.write_text(json.dumps({
            "entrada": str(r.entrada), "origen": r.origen, "alertas": r.alertas,
            "reporte": str(r.reporte) if r.reporte else "",
            "hallazgos": [{"nivel": h.nivel, "ref": h.ref, "pin": h.pin, "mensaje": h.mensaje,
                           "evidencia": h.evidencia} for h in r.hallazgos]}, ensure_ascii=False), encoding="utf-8")
    print(r.markdown)
    html = r.reporte.with_suffix(".html")
    print(f"\n→ {r.reporte}\n→ {html}")
    print("\n" + veredicto(r))
    # doble clic o menú Inicio: abrir el informe solo; nadie tiene que ir a buscar el .html a la carpeta
    if (ventana_propia() or "--abrir" in sys.argv) and "--json" not in sys.argv and html.exists():
        import webbrowser
        webbrowser.open(html.as_uri())
    return 1 if r.alertas else 0


def veredicto(r) -> str:
    """Una línea que se entiende sin leer el resto."""
    probables = sum(1 for h in r.hallazgos if h.nivel == "PROBABLE")
    if r.alertas:
        return (f"✗ {r.alertas} error(es) seguro(s) — no mandes a fabricar sin mirarlos."
                + (f" Además, {probables} para revisar." if probables else ""))
    if probables:
        return f"⚠ Sin errores seguros; {probables} cosa(s) para revisar (pueden estar bien)."
    return "✓ Sin errores de conexión encontrados."


if __name__ == "__main__":
    # --json = lo llama el botón de KiCad, sin ventana: nunca esperar un Enter
    pausar = (ventana_propia() or "--pausa" in sys.argv) and "--json" not in sys.argv
    try:
        codigo = main()
    except Exception as e:  # que el error se pueda leer antes de que se cierre la ventana
        print(f"\nERROR: {type(e).__name__}: {e}")
        codigo = 3
    if pausar:
        input("\nApretá Enter para cerrar...")
    sys.exit(codigo)
