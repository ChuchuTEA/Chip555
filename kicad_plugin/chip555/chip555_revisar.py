"""Acción "Revisar con Chip555" para KiCad 9+ (IPC API). KiCad la lanza con su propio entorno de Python.

1. Pregunta a KiCad qué proyecto está abierto (PCB o esquemático).
2. Revisa el proyecto guardado en disco con el motor de Chip555 (el mismo de revisar_kicad.py).
3. Muestra los hallazgos; al hacer clic en uno, selecciona ese componente en el PCB.
"""
import os
import sys
import traceback
import webbrowser
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def home_chip555() -> Path:
    """Dónde está Chip555: lo deja anotado instalar_plugin_kicad.py (o la variable CHIP555_HOME)."""
    if os.environ.get("CHIP555_HOME"):
        return Path(os.environ["CHIP555_HOME"])
    nota = AQUI / "chip555_home.txt"
    if nota.exists():
        return Path(nota.read_text(encoding="utf-8").strip())
    return AQUI.parent.parent  # el plugin dentro del repo (desarrollo)


def preparar_rutas():
    home = home_chip555()
    for p in (home / "Agent", home):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    os.chdir(home)
    return home


def conectar():
    from kipy import KiCad
    return KiCad()


def ubicar_proyecto(kicad):
    """Devuelve (ruta a revisar, board o None). Prefiere el .kicad_pro: así se usa el esquemático si hay kicad-cli."""
    board = None
    try:
        board = kicad.get_board()
        carpeta = Path(board.get_project().path)
        pro = next(iter(sorted(carpeta.glob("*.kicad_pro"))), None)
        pcb = carpeta / board.name
        return (pro if pro and pro.with_suffix(".kicad_pcb") == pcb else pcb), board
    except Exception:
        pass
    from kipy.proto.common.types import DocumentType
    for doc in kicad.get_open_documents(DocumentType.DOCTYPE_SCHEMATIC):
        carpeta = Path(doc.project.path)
        pro = next(iter(sorted(carpeta.glob("*.kicad_pro"))), None)
        if pro:
            return pro, None
    raise RuntimeError("No encontré un proyecto abierto en KiCad.")


def apuntar_kicad_cli(kicad):
    try:
        cli = kicad.get_kicad_binary_path("kicad-cli")
        if cli and Path(cli).exists():
            os.environ.setdefault("KICAD_CLI", cli)
    except Exception:
        pass


def referencias(texto: str) -> list[str]:
    return [r.strip() for r in texto.split(",") if r.strip()]


def seleccionar(board, refs: list[str]) -> int:
    """Selecciona esos componentes en el PCB. Devuelve cuántos encontró."""
    if board is None:
        return 0
    quiero = set(refs)
    huellas = [fp for fp in board.get_footprints() if fp.reference_field.text.value in quiero]
    board.clear_selection()
    if huellas:
        board.add_to_selection(huellas)
    return len(huellas)


def ventana(resultado, board):
    import tkinter as tk
    from tkinter import ttk

    raiz = tk.Tk()
    raiz.title(f"Chip555 · {resultado.entrada.name}")
    raiz.geometry("980x520")
    arriba = ttk.Label(raiz, padding=8, text=(
        f"{resultado.alertas} alertas confirmadas · "
        f"{sum(h.nivel == 'PROBABLE' for h in resultado.hallazgos)} para revisar · fuente: {resultado.origen}"
        + ("" if board else " · abrí el PCB para poder seleccionar componentes con un clic")))
    arriba.pack(fill="x")
    tabla = ttk.Treeview(raiz, columns=("nivel", "ref", "pin", "mensaje"), show="headings")
    for col, ancho in (("nivel", 100), ("ref", 110), ("pin", 50), ("mensaje", 700)):
        tabla.heading(col, text=col.capitalize())
        tabla.column(col, width=ancho, stretch=col == "mensaje")
    tabla.tag_configure("CONFIRMADO", foreground="#c62828")
    tabla.tag_configure("PROBABLE", foreground="#ef6c00")
    for h in resultado.hallazgos:
        if h.nivel == "INFO" and ("sin Chip Card" in h.mensaje or h.mensaje.startswith("símbolo verificado")):
            continue
        tabla.insert("", "end", values=(h.nivel, h.ref, h.pin, h.mensaje), tags=(h.nivel,))
    tabla.pack(fill="both", expand=True, padx=8)

    def al_elegir(_):
        item = tabla.focus()
        if item:
            n = seleccionar(board, referencias(tabla.item(item)["values"][1]))
            arriba.configure(text=f"Seleccionado en el PCB: {tabla.item(item)['values'][1]} ({n})" if n else
                             arriba.cget("text"))

    tabla.bind("<<TreeviewSelect>>", al_elegir)
    abajo = ttk.Frame(raiz, padding=8)
    abajo.pack(fill="x")
    html = resultado.reporte.with_suffix(".html") if resultado.reporte else None
    ttk.Button(abajo, text="Abrir reporte completo", command=lambda: html and webbrowser.open(html.as_uri())).pack(side="left")
    ttk.Button(abajo, text="Cerrar", command=raiz.destroy).pack(side="right")
    raiz.mainloop()


def main(ui: bool = True):
    preparar_rutas()
    from core.env import cargar_env
    from core.revision import revisar_archivo
    cargar_env()
    kicad = conectar()
    apuntar_kicad_cli(kicad)
    ruta, board = ubicar_proyecto(kicad)
    resultado = revisar_archivo(ruta, avisar=lambda m: None)
    if ui:
        try:
            ventana(resultado, board)
        except Exception:  # sin tkinter: el reporte en el navegador
            webbrowser.open(resultado.reporte.with_suffix(".html").as_uri())
    return resultado, board


if __name__ == "__main__":
    try:
        main()
    except Exception:
        error = traceback.format_exc()
        (AQUI / "ultimo_error.txt").write_text(error, encoding="utf-8")
        try:
            import tkinter.messagebox as mb
            mb.showerror("Chip555", error[-1500:])
        except Exception:
            pass
        raise
