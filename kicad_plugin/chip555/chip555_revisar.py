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
        f"Confirmados: {resultado.alertas} · "
        f"Para revisar: {sum(h.nivel == 'PROBABLE' for h in resultado.hallazgos)} · Fuente: {resultado.origen}"
        + ("" if board else " · abre el PCB para poder seleccionar componentes con un clic")))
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
    if board is not None:
        boton_rutear(raiz, abajo, arriba, board, resultado.entrada)
    ttk.Button(abajo, text="Cerrar", command=raiz.destroy).pack(side="right")
    raiz.mainloop()


def boton_rutear(raiz, marco, estado, board, proyecto):
    """"Rutear lo que falta": rutea una foto de la placa abierta (tu archivo no se toca), muestra qué hizo y, si decís
    que sí, lo agrega al PCB en un solo paso (Ctrl+Z lo deshace entero). Lo que ya ruteaste nunca se mueve."""
    import queue
    import threading
    import tkinter as tk
    from tkinter import messagebox, ttk

    incluir = tk.BooleanVar(value=False)
    cola = queue.Queue()

    def trabajar(copia_board):
        try:
            from core.ruteo import en_vivo
            placa, r = en_vivo.rutear_placa_abierta(
                copia_board, proyecto, incluir.get(),
                progreso=lambda h, t, c: cola.put(("progreso", f"Ruteando {h}/{t}: {c.red.split('/')[-1]}")))
            cola.put(("listo", (placa, r)))
        except Exception as e:  # noqa: BLE001
            cola.put(("error", f"{type(e).__name__}: {e}"))

    def mirar():
        try:
            tipo, dato = cola.get_nowait()
        except queue.Empty:
            raiz.after(150, mirar)
            return
        if tipo == "progreso":
            estado.configure(text=dato)
            raiz.after(50, mirar)
            return
        boton.state(["!disabled"])
        if tipo == "error":
            estado.configure(text="No se pudo rutear")
            messagebox.showerror("Chip555", dato)
            return
        terminar(*dato)

    def terminar(placa, r):
        from core.ruteo import en_vivo, escribir
        if not r.nuevos:
            estado.configure(text="Nada para agregar")
            messagebox.showinfo("Chip555", r.resumen())
            return
        if not messagebox.askyesno("Chip555 · autoruta", r.resumen() + "\n\n¿Lo agrego al PCB? Va todo en un solo "
                                   "paso: Ctrl+Z lo deshace entero. Lo que ya ruteaste no se toca."):
            estado.configure(text="No agregué nada")
            return
        try:
            n = en_vivo.aplicar(board, r.nuevos)
            estado.configure(text=f"Listo: {n} pistas y vías nuevas (Ctrl+Z las saca). Apretá B para rellenar las "
                                  "zonas y corré el DRC.")
        except Exception as e:  # noqa: BLE001  (KiCad viejo o la API no dejó): la copia en disco, como plan B
            salida = Path(proyecto).with_name(Path(proyecto).stem + "-chip555.kicad_pcb")
            escribir.escribir_copia(placa, r.nuevos, salida)
            estado.configure(text=f"Lo dejé en una copia: {salida.name}")
            messagebox.showwarning("Chip555", f"No pude agregarlo en vivo ({e}).\nLo dejé en una copia de la placa:"
                                   f"\n{salida}")

    def empezar():
        boton.state(["disabled"])
        estado.configure(text="Sacando una foto de la placa (tu archivo no se toca)...")
        raiz.update_idletasks()
        threading.Thread(target=trabajar, args=(board,), daemon=True).start()
        raiz.after(150, mirar)

    boton = ttk.Button(marco, text="Rutear lo que falta", command=empezar)
    boton.pack(side="left", padx=8)
    ttk.Checkbutton(marco, text="incluir redes críticas", variable=incluir).pack(side="left")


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
