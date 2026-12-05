from PyQt6.QtCore import QThread, pyqtSignal

from core.ruteo.cli import rutear_archivo


class RuteoThread(QThread):
    """`/rutear placa.kicad_pcb`: el autorruteador sin congelar la ventana. Escribe una copia; el original no se toca."""
    progreso = pyqtSignal(str)
    terminado = pyqtSignal(bool, str)  # (ok, mensaje en Markdown)

    def __init__(self, ruta: str, incluir_criticas: bool = False):
        super().__init__()
        self.ruta = ruta
        self.incluir = incluir_criticas

    def run(self):
        try:
            r, copia = rutear_archivo(self.ruta, self.incluir,
                                      progreso=lambda h, t, c: self.progreso.emit(f"↳ Ruteando {h}/{t}: {c.red}"))
        except Exception as e:  # noqa: BLE001
            self.terminado.emit(False, f"No pude rutear `{self.ruta}`: {e}")
            return
        texto = r.resumen()
        if copia:
            texto += (f"\n\nCopia: `{copia}`. Tu placa original no se tocó; lo nuevo está en el grupo "
                      "\"Chip555 autoruta\". Abrila en KiCad, apretá B y corré el DRC.")
        self.terminado.emit(True, texto)
