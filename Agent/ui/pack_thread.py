from PyQt6.QtCore import QThread, pyqtSignal

from core.packs import instalar_pack


class PackInstallThread(QThread):
    terminado = pyqtSignal(bool, str)  # (ok, mensaje)

    def __init__(self, nombre: str):
        super().__init__()
        self.nombre = nombre

    def run(self):
        ok, msg = instalar_pack(self.nombre)
        self.terminado.emit(ok, msg)
