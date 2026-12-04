"""Chip555 como Action Plugin clásico del Editor de placas (KiCad 6 a 10, corre dentro de KiCad).

KiCad 10 no muestra en la barra los plugins IPC nuevos en todas las instalaciones; este sí aparece:
botón en la barra y en Herramientas → Complementos externos → Revisar con Chip555.
"""
import os
import sys
import traceback
import webbrowser
from pathlib import Path

import pcbnew
import wx

AQUI = Path(__file__).resolve().parent


def home_chip555() -> Path:
    if (AQUI / "Agent" / "core").is_dir():  # instalado desde el Plugin and Content Manager: trae su núcleo
        return AQUI
    if os.environ.get("CHIP555_HOME"):
        return Path(os.environ["CHIP555_HOME"])
    nota = AQUI / "chip555_home.txt"
    if nota.exists():
        return Path(nota.read_text(encoding="utf-8").strip())
    return AQUI.parent.parent


def referencias(texto: str) -> list:
    return [r.strip() for r in texto.split(",") if r.strip()]


def seleccionar(board, refs) -> int:
    """Selecciona esos componentes en el PCB y centra la vista en el primero."""
    quiero, elegidos = set(refs), []
    for fp in board.GetFootprints():
        if fp.GetReference() in quiero:
            fp.SetSelected()
            elegidos.append(fp)
        elif fp.IsSelected():
            fp.ClearSelected()
    if elegidos and hasattr(pcbnew, "FocusOnItem"):
        try:
            pcbnew.FocusOnItem(elegidos[0])
        except Exception:
            pass
    pcbnew.Refresh()
    return len(elegidos)


def python_del_sistema():
    """El Python que trae KiCad no tiene librerías para leer PDFs; el del sistema (el de Chip555) sí."""
    import shutil
    for cand in (os.environ.get("CHIP555_PYTHON"), shutil.which("python"), shutil.which("py"), shutil.which("python3")):
        if cand and "kicad" not in cand.lower():
            return cand
    return None


def revisar_afuera(home: Path, proyecto: Path):
    """Corre revisar_kicad.py con el Python del sistema y lee el resultado. None si no se puede."""
    import json
    import subprocess
    import tempfile
    from types import SimpleNamespace
    exe_nota = AQUI / "chip555_exe.txt"
    exe = exe_nota.read_text(encoding="utf-8").strip() if exe_nota.exists() else ""
    py = python_del_sistema()
    script = home / "revisar_kicad.py"
    if exe and Path(exe).exists():
        comando = [exe, "revisar"]            # instalado con el instalador: no hace falta Python
    elif py and script.exists():
        comando = [py, str(script)]
    else:
        return None
    fd, nombre = tempfile.mkstemp(prefix="chip555_", suffix=".json")  # uno por revisión: dos KiCad abiertos no se pisan
    os.close(fd)
    salida = Path(nombre)
    salida.unlink(missing_ok=True)
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: sin ventana negra
    entorno = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}  # que no herede el de KiCad
    subprocess.run([*comando, str(proyecto), "--json", str(salida)], cwd=str(home), timeout=600,
                   capture_output=True, creationflags=flags, env=entorno)
    if not salida.exists():
        return None
    d = json.loads(salida.read_text(encoding="utf-8"))
    salida.unlink(missing_ok=True)
    hallazgos = [SimpleNamespace(**h) for h in d["hallazgos"]]
    return SimpleNamespace(entrada=Path(d["entrada"]), origen=d["origen"], alertas=d["alertas"], textos=d.get("textos"),
                           reporte=Path(d["reporte"]) if d["reporte"] else None, hallazgos=hallazgos)


class Ventana(wx.Frame):
    def __init__(self, resultado, board):
        # abajo de la pantalla y a lo ancho: así no tapa el componente que se selecciona en la placa
        area = wx.Display(0).GetClientArea()
        ancho, alto = int(area.width * 0.62), max(240, int(area.height * 0.3))
        super().__init__(None, title=f"Chip555 · {resultado.entrada.name}", size=(ancho, alto),
                         pos=(area.x + area.width - ancho - 16, area.y + area.height - alto - 16),
                         style=wx.DEFAULT_FRAME_STYLE | wx.STAY_ON_TOP)
        self.resultado, self.board = resultado, board
        panel = wx.Panel(self)
        probables = sum(h.nivel == "PROBABLE" for h in resultado.hallazgos)
        # textos en el idioma de Chip555 (vienen en el JSON); en español si es una revisión vieja o hecha aquí adentro
        self.t = getattr(resultado, "textos", None) or {
            "estado": f"Confirmados: {resultado.alertas} · Para revisar: {probables} · Fuente: "
                      f"{resultado.origen} · clic en una fila para ver el componente",
            "columnas": ["Nivel", "Ref", "Pin", "Hallazgo"], "abrir": "Abrir reporte completo", "cerrar": "Cerrar",
            "seleccionado": "Seleccionado en el PCB: {r} ({n})", "no_encontrado": "No encontré ese componente en el PCB",
            "niveles": {}}
        self.estado = wx.StaticText(panel, label=self.t["estado"])
        self.lista = wx.ListCtrl(panel, style=wx.LC_REPORT | wx.LC_SINGLE_SEL)
        dip = getattr(self, "FromDIP", lambda x: x)  # wxPython 4.0 (KiCad 6) no lo tiene
        anchos = (dip(130), dip(70), dip(50))
        for i, (col, w) in enumerate(zip(self.t["columnas"], anchos + (ancho - sum(anchos) - dip(40),))):
            self.lista.InsertColumn(i, col, width=w)
        colores = {"CONFIRMADO": wx.Colour(198, 40, 40), "PROBABLE": wx.Colour(239, 108, 0)}
        self.filas = [h for h in resultado.hallazgos
                      if not getattr(h, "oculto", h.nivel == "INFO" and ("sin Chip Card" in h.mensaje
                                                                         or h.mensaje.startswith("símbolo verificado")))]
        for h in self.filas:
            i = self.lista.InsertItem(self.lista.GetItemCount(), self.t["niveles"].get(h.nivel, h.nivel))
            for c, v in ((1, h.ref), (2, h.pin), (3, h.mensaje)):
                self.lista.SetItem(i, c, v)
            if h.nivel in colores:
                self.lista.SetItemTextColour(i, colores[h.nivel])
        self.lista.Bind(wx.EVT_LIST_ITEM_SELECTED, self.al_elegir)
        abrir = wx.Button(panel, label=self.t["abrir"])
        abrir.Bind(wx.EVT_BUTTON, lambda e: webbrowser.open(resultado.reporte.with_suffix(".html").as_uri()))
        cerrar = wx.Button(panel, label=self.t["cerrar"])
        cerrar.Bind(wx.EVT_BUTTON, lambda e: self.Close())
        botones = wx.BoxSizer(wx.HORIZONTAL)
        botones.Add(abrir, 0, wx.ALL, 6)
        botones.AddStretchSpacer()
        botones.Add(cerrar, 0, wx.ALL, 6)
        caja = wx.BoxSizer(wx.VERTICAL)
        caja.Add(self.estado, 0, wx.ALL, 8)
        caja.Add(self.lista, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        caja.Add(botones, 0, wx.EXPAND | wx.ALL, 4)
        panel.SetSizer(caja)

    def al_elegir(self, evento):
        h = self.filas[evento.GetIndex()]
        n = seleccionar(self.board, referencias(h.ref))
        self.estado.SetLabel(self.t["seleccionado"].format(r=h.ref, n=n) if n else self.t["no_encontrado"])


class RevisarConChip555(pcbnew.ActionPlugin):
    def defaults(self):
        self.name = "Revisar con Chip555"
        self.category = "Revisión"
        self.description = "Revisa la placa: pines flotantes, alimentación, I2C, diodos y símbolos contra los oficiales"
        self.show_toolbar_button = True
        self.icon_file_name = str(AQUI / "icono.png")
        self.dark_icon_file_name = str(AQUI / "icono-oscuro.png")

    def Run(self):
        try:
            board = pcbnew.GetBoard()
            if not board.GetFileName():
                wx.MessageBox("Guarda la placa primero: Chip555 revisa los archivos del proyecto.", "Chip555")
                return
            pcb = Path(board.GetFileName())
            try:
                sin_guardar = board.IsModified()  # no está en todas las versiones de KiCad
            except Exception:
                sin_guardar = False
            if sin_guardar and wx.MessageBox("La placa tiene cambios sin guardar y Chip555 revisa lo guardado. "
                                             "¿Revisar igual?", "Chip555", wx.YES_NO | wx.ICON_QUESTION) != wx.YES:
                return
            home = home_chip555()
            pro = pcb.with_suffix(".kicad_pro")
            wx.BeginBusyCursor()
            try:
                afuera = revisar_afuera(home, pro if pro.exists() else pcb)
            except Exception:
                afuera = None
            finally:
                wx.EndBusyCursor()
            if afuera:
                Ventana(afuera, board).Show()
                return
            agente = str(home / "Agent")  # solo Agent/: la raíz tiene chip555.py, que taparía este plugin
            if agente not in sys.path:
                sys.path.insert(0, agente)
            for m in [m for m in sys.modules if m == "core" or m.startswith("core.")]:
                del sys.modules[m]  # siempre la versión actual de Chip555, sin reiniciar KiCad
            from core.env import cargar_env
            from core.revision import revisar_archivo
            cargar_env()
            pro = pcb.with_suffix(".kicad_pro")
            avisos = []
            wx.BeginBusyCursor()
            try:
                resultado = revisar_archivo(pro if pro.exists() else pcb, avisar=avisos.append)
            finally:
                wx.EndBusyCursor()
            Ventana(resultado, board).Show()
        except Exception:
            error = traceback.format_exc()
            (AQUI / "ultimo_error.txt").write_text(error, encoding="utf-8")
            wx.MessageBox(error[-1500:], "Chip555: error", wx.OK | wx.ICON_ERROR)


RevisarConChip555().register()
