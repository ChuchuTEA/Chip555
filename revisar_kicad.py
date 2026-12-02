"""Revisa una placa de KiCad: reglas sin IA + símbolos oficiales de KiCad + Chip Cards.

Uso:  python revisar_kicad.py mi_placa.kicad_sch     (exporta la netlist con kicad-cli)
      python revisar_kicad.py mi_placa.kicad_pcb     (no necesita kicad-cli: lee el PCB directo)
      python revisar_kicad.py mi_placa.kicad_pro     (usa el esquemático, o el PCB si no hay kicad-cli)
      python revisar_kicad.py netlist.xml            (File → Export → Netlist → KiCad XML)
      revisar.bat  (doble clic: te pide el archivo; o arrastrá el archivo encima)
Deja el reporte en <nombre>_revision.md junto al archivo. Sale con código 1 si hay [ALERTA] confirmadas.
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Agent"))

from core.card_index import sincronizar  # noqa: E402
from core.env import cargar_env  # noqa: E402
from core.kicad import buscar_kicad_cli, exportar_netlist, leer_netlist, reporte_md, revisar  # noqa: E402
from core.kicad_pcb import leer_pcb  # noqa: E402
from core.simbolos import Indice  # noqa: E402

TIPOS = (".kicad_sch", ".kicad_pcb", ".kicad_pro", ".xml", ".net")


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


def netlist_de(entrada: Path):
    """Devuelve (netlist, de_dónde_salió)."""
    if entrada.suffix == ".kicad_pro":
        sch, pcb = entrada.with_suffix(".kicad_sch"), entrada.with_suffix(".kicad_pcb")
        entrada = sch if (sch.exists() and buscar_kicad_cli()) else pcb
    if entrada.suffix == ".kicad_sch":
        if buscar_kicad_cli():
            xml = exportar_netlist(entrada, Path(tempfile.gettempdir()) / f"{entrada.stem}_netlist.xml")
            return leer_netlist(xml), "esquemático (kicad-cli)"
        pcb = entrada.with_suffix(".kicad_pcb")
        if pcb.exists():
            print("No encontré kicad-cli: reviso el PCB, que tiene las mismas conexiones si está actualizado (F8).")
            return leer_pcb(pcb), "PCB (sin kicad-cli)"
        exportar_netlist(entrada, Path("x"))  # lanza el error con instrucciones
    if entrada.suffix == ".kicad_pcb":
        return leer_pcb(entrada), "PCB"
    return leer_netlist(entrada), "netlist exportada"


def main() -> int:
    cargar_env()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    entrada = Path(args[0]).resolve() if args else pedir_archivo()
    if not entrada:
        print(__doc__)
        return 2
    if entrada.suffix not in TIPOS:
        print(f"No sé leer {entrada.suffix}. Usá uno de: {', '.join(TIPOS)}")
        return 2
    if not entrada.exists():
        print(f"No existe: {entrada}")
        return 2
    print(f"Revisando {entrada.name}...")
    sincronizar()
    net, origen = netlist_de(entrada)
    oficial = Indice.oficial()
    n = len(oficial)
    print(f"Librerías oficiales de KiCad: {n} símbolos" if n else
          "No encontré las librerías de símbolos de KiCad. Buscá la carpeta con:  where /r \"C:\\Program Files\" "
          "Device.kicad_sym  y poné esa carpeta en el .env como KICAD8_SYMBOL_DIR=...  "
          "(por ahora no se comparan tus símbolos contra los oficiales)")
    hallazgos, usadas = revisar(net, oficial if n else None)
    texto = reporte_md(hallazgos, usadas, f"{entrada.name} ({origen})")
    destino = entrada.with_name(f"{entrada.stem}_revision.md")
    destino.write_text(texto, encoding="utf-8")
    print(texto)
    print(f"\n→ {destino}")
    return 1 if any(h.nivel == "CONFIRMADO" for h in hallazgos) else 0


if __name__ == "__main__":
    pausar = ventana_propia() or "--pausa" in sys.argv
    try:
        codigo = main()
    except Exception as e:  # que el error se pueda leer antes de que se cierre la ventana
        print(f"\nERROR: {type(e).__name__}: {e}")
        codigo = 3
    if pausar:
        input("\nApretá Enter para cerrar...")
    sys.exit(codigo)
