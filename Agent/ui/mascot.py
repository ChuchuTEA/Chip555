import time
import random
from datetime import datetime
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QPainter, QAction
from PyQt6.QtWidgets import QWidget, QMenu

from ui.animations import dibujar_chip555

class Chip555Canvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.px = 4  # Escala compacta para encajar en el header de la consola
        self.setFixedSize(32 * self.px, 28 * self.px)  # 128x112 px

        self.estado = "THINKING"
        self.sub_estado = "DATASHEET"
        self.frame = 0
        self.walk_dir = 1
        self.ultima_actividad = time.time()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(130)

        self.idle_timer = QTimer(self)
        self.idle_timer.timeout.connect(self.elegir_animacion_idle)
        self.idle_timer.start(9000)

    def set_estado(self, estado, sub_estado="NORMAL"):
        self.estado = estado
        self.sub_estado = sub_estado
        self.frame = 0
        self.ultima_actividad = time.time()
        if sub_estado == "WALK":
            self.walk_dir = random.choice([-1, 1])

    def elegir_animacion_idle(self):
        if self.estado != "IDLE":
            return
        if time.time() - self.ultima_actividad > 180:
            self.set_estado("IDLE", "SLEEP")
            return

        hora = datetime.now().hour
        opciones = ["NORMAL", "NORMAL", "WALK", "SOLDER", "MULTIMETER"]
        if 1 <= hora <= 5:
            opciones += ["COFFEE", "COFFEE"]
        if random.random() < 0.08:
            self.set_estado("IDLE", "ESD")
            QTimer.singleShot(1400, lambda: self.set_estado("IDLE", "NORMAL"))
            return

        self.set_estado("IDLE", random.choice(opciones))

    def tick(self):
        self.frame += 1
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        dibujar_chip555(p, self.px, self.estado, self.sub_estado, self.frame, self.walk_dir)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background-color: #18181b; color: #e4e4e7; border: 1px solid #27272a; font-family: Consolas; }
            QMenu::item:selected { background-color: #27272a; color: #38bdf8; }
        """)
        pruebas = [
            ("Capacitor (Idea + Pop)", "THINKING", "CAPACITOR"),
            ("Modo Hacker (Laptop)", "THINKING", "HACKER"),
            ("Puenteando Cables", "THINKING", "CABLES"),
            ("Datasheet + Lupa", "THINKING", "DATASHEET"),
            ("Humo Mágico [ALERTA]", "ALERT", "SMOKE"),
            ("LED Verde (OK)", "DONE", "LED"),
            ("Patrulla (Caminar)", "IDLE", "WALK"),
            ("Soldando", "IDLE", "SOLDER"),
            ("Multímetro (BEEP!)", "IDLE", "MULTIMETER"),
            ("Estática (ESD)", "IDLE", "ESD"),
            ("Café de Trasnoche", "IDLE", "COFFEE"),
            ("Siesta (zZz)", "IDLE", "SLEEP"),
            ("Volver a Normal", "IDLE", "NORMAL"),
        ]
        for nombre, est, sub_est in pruebas:
            a = QAction(nombre, self)
            a.triggered.connect(lambda _, e=est, s=sub_est: self.set_estado(e, s))
            menu.addAction(a)
        menu.exec(event.globalPos())