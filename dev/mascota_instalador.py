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

from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPainter  # noqa: E402

from ui.animations import dibujar_chip555  # noqa: E402

# escena del instalador → (estado, sub_estado, escala, cuadros)
ESCENAS = {
    "hola": ("IDLE", "SALUDO", 2, 8),       # licencia y "Instalar Chip555": saluda
    "trabajando": ("IDLE", "SOLDER", 2, 8),  # mientras copia: suelda
    "cafe": ("IDLE", "COFFEE", 2, 6),        # "Apoyá Chip555": un cafecito
    "listo": ("DONE", "LED", 3, 8),          # "Listo": LED verde, más grande
}


def generar(destino: Path = RAIZ / "instalador" / "mascota") -> list[Path]:
    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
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


if __name__ == "__main__":
    for r in generar():
        print(r.relative_to(RAIZ))
