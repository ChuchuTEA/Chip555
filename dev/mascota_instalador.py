"""Genera los cuadros de la mascota para el instalador (instalador/mascota/*.bmp).

Dibuja con el mismo código que la mascota de la app (Agent/ui/animations.py), sobre blanco (el fondo del panel
del instalador). Se corre a mano cuando cambia la mascota: python dev/mascota_instalador.py
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "Agent"))

from PyQt6.QtCore import QRect, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter  # noqa: E402

from ui.animations import dibujar_chip555  # noqa: E402

# escena del instalador → (estado, sub_estado, escala, cuadros)
ESCENAS = {
    "hola": ("IDLE", "SALUDO", 2, 8),       # licencia y "Instalar Chip555": saluda
    "trabajando": ("IDLE", "SOLDER", 2, 8),  # mientras copia: suelda
    "cafe": ("IDLE", "COFFEE", 2, 6),        # "Apoyá Chip555": un cafecito
    "listo": ("DONE", "LED", 3, 8),          # "Listo": LED verde, más grande
}


_app = None


def _qt():
    global _app  # hay que guardarla: si se libera, Qt no puede dibujar texto
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])


def generar(destino: Path = RAIZ / "instalador" / "mascota") -> list[Path]:
    _qt()
    destino.mkdir(parents=True, exist_ok=True)
    hechos = []
    for nombre, (estado, sub, px, cuadros) in ESCENAS.items():
        for f in range(cuadros):
            img = QImage(32 * px, 28 * px, QImage.Format.Format_RGB32)
            img.fill(QColor("#ffffff"))
            p = QPainter(img)
            dibujar_chip555(p, px, estado, sub, f, 1)
            p.end()
            ruta = destino / f"{nombre}{f}.bmp"
            img.save(str(ruta), "BMP")
            hechos.append(ruta)
    return hechos


def lateral(destino: Path = RAIZ / "instalador") -> list[Path]:
    """Imagen lateral de la primera y la última pantalla (164×314 y al doble): el ícono y el nombre. La mascota
    animada ya está en la esquina de la última pantalla, así que acá no se repite."""
    _qt()
    icono = QImage(str(RAIZ / "kicad_plugin" / "chip555_clasico" / "icono@2x.png"))
    hechos = []
    for esc, (w, h) in ((1, (164, 314)), (2, (328, 628))):
        img = QImage(w, h, QImage.Format.Format_RGB32)
        img.fill(QColor("#3f3f46"))  # más claro que el chip, para que se vea
        p = QPainter(img)
        lado = 96 * esc
        p.drawImage(QRect((w - lado) // 2, int(h * 0.27), lado, lado), icono)
        f = QFont("DejaVu Sans")
        f.setPixelSize(22 * esc)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#f4f4f5"))
        p.drawText(QRect(0, int(h * 0.62), w, 30 * esc), Qt.AlignmentFlag.AlignHCenter, "Chip555")
        f.setPixelSize(10 * esc)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor("#a1a1aa"))
        p.drawText(QRect(8 * esc, int(h * 0.62) + 32 * esc, w - 16 * esc, 40 * esc),
                   Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap, "design review for KiCad")
        p.end()
        ruta = destino / f"lateral{'' if esc == 1 else '@2x'}.bmp"
        img.save(str(ruta), "BMP")
        hechos.append(ruta)
    return hechos


if __name__ == "__main__":
    for r in generar() + lateral():
        print(r.relative_to(RAIZ))
