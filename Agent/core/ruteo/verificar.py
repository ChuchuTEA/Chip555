"""Verificación exacta de lo que propone el autorruteador (capítulo 9.2), antes de escribir nada.

La grilla es una aproximación; esto mide con la geometría real: cada pista y vía nueva contra el cobre de las otras
redes (separación de la netclass), el borde de la placa, los agujeros sin cobre, las áreas prohibidas y, para las vías,
la distancia entre taladros. Si algo no pasa, esa conexión no se entrega: vuelve a quedar como línea del ratsnest.
Los rellenos de zonas no cuentan (se vuelven a rellenar alrededor de lo nuevo).
"""
import math
from dataclasses import dataclass

from core.ruteo.geometria import Capsula, caja_de, cajas_se_tocan, distancia

TOL = 1e-4
TALADRO_A_TALADRO = 0.25  # mm, el mínimo por defecto de KiCad entre agujeros


@dataclass
class Problema:
    item: object
    contra: str
    distancia: float
    minimo: float
    otro: object = None          # el item con el que choca, si es cobre

    def __str__(self):
        return f"{self.contra}: {self.distancia:.3f} mm (mínimo {self.minimo:.3f} mm)"


class Indice:
    """Grilla espacial de 1 mm con todo el cobre (para no comparar cada pista nueva contra toda la placa)."""

    def __init__(self, items, celda=1.0):
        self.celda = celda
        self.cubetas = {}
        for it in items:
            self.agregar(it)

    def _claves(self, caja):
        c = self.celda
        for x in range(int(math.floor(caja[0] / c)), int(math.floor(caja[2] / c)) + 1):
            for y in range(int(math.floor(caja[1] / c)), int(math.floor(caja[3] / c)) + 1):
                yield (x, y)

    def agregar(self, it):
        if it.tipo == "relleno":
            return
        for k in self._claves(caja_de(it.forma)):
            self.cubetas.setdefault(k, []).append(it)

    def quitar(self, it):
        for k in self._claves(caja_de(it.forma)):
            lista = self.cubetas.get(k)
            if lista:
                self.cubetas[k] = [x for x in lista if x is not it]

    def cerca(self, caja, margen):
        c = (caja[0] - margen, caja[1] - margen, caja[2] + margen, caja[3] + margen)
        vistos = set()
        for k in self._claves(c):
            for it in self.cubetas.get(k, ()):
                if id(it) not in vistos:
                    vistos.add(id(it))
                    yield it


def problemas(nuevos, placa, indice: Indice) -> list[Problema]:
    reglas = placa.reglas
    margen = reglas.separacion_maxima + 1.0
    out = []
    for n in nuevos:
        caja = caja_de(n.forma)
        for it in indice.cerca(caja, margen):
            if it.red == n.red and it.red:
                continue
            if not (it.capas & n.capas):
                continue
            minimo = reglas.separacion(n.red, it.red)
            if not cajas_se_tocan(caja, caja_de(it.forma), minimo):
                continue
            d = distancia(n.forma, it.forma)
            if d < minimo - TOL:
                out.append(Problema(n, f"{it.tipo} {it.ref or it.red or 'sin red'}", d, minimo, it))
        if n.tipo == "via":
            for it in indice.cerca(caja, margen):
                if it.taladro > 0 and it is not n and it.puntos:
                    d = math.dist(n.puntos[0], it.puntos[0]) - n.taladro / 2 - it.taladro / 2
                    if it.red != n.red and d < TALADRO_A_TALADRO - TOL:
                        out.append(Problema(n, f"taladro de {it.ref or it.tipo}", d, TALADRO_A_TALADRO, it))
        for t in placa.borde_trazos:
            if cajas_se_tocan(caja, t.caja, reglas.separacion_borde):
                d = distancia(n.forma, t)
                if d < reglas.separacion_borde - TOL:
                    out.append(Problema(n, "borde de la placa", d, reglas.separacion_borde))
        for a in placa.agujeros:
            sep = max(reglas.separacion_maxima, reglas.separacion_agujero)
            if cajas_se_tocan(caja, a.caja, sep):
                d = distancia(n.forma, a)
                if d < sep - TOL:
                    out.append(Problema(n, "agujero sin cobre", d, sep))
        for p in placa.prohibidas:
            if (p.pistas and n.tipo == "pista" and n.capas & p.capas) or (p.vias and n.tipo == "via"):
                if cajas_se_tocan(caja, p.poligono.caja) and distancia(n.forma, p.poligono) <= TOL:
                    out.append(Problema(n, "área prohibida", 0.0, 0.0))
        puntos = [n.forma.a, n.forma.b] if isinstance(n.forma, Capsula) else []
        if any(not placa.adentro(*p) for p in puntos):
            out.append(Problema(n, "fuera de la placa", 0.0, 0.0))
    return out
