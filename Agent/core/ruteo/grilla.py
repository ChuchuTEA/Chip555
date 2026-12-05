"""La placa como grilla de celdas (capítulo 9.2). Por cada capa de ruteo hay un arreglo con el "dueño" de cada celda:

    0   libre
   -1   prohibida para todos (cerca de cobre de dos redes, fuera de la placa, borde, área prohibida, agujero)
    k   solo la red k puede pasar (está dentro de la separación de cobre de esa red)

Cada objeto se infla con la separación + medio ancho de la pista + un margen de media diagonal de celda: así una pista
que une centros de celdas libres nunca queda más cerca de lo permitido (después igual se verifica con la geometría
exacta). Las vías tienen su propio arreglo, inflado con el radio de la vía, y miran TODAS las capas de cobre (una vía
pasante atraviesa también las internas).

Los rellenos de zonas no son obstáculo: se vuelven a rellenar alrededor de lo nuevo (tecla B en KiCad).
"""
import math
from array import array
from dataclasses import dataclass, field

from core.ruteo.geometria import Capsula


@dataclass
class Perfil:
    """Ancho de pista y vía con que se rutea (sale de la netclass)."""
    ancho: float
    via: float
    taladro: float
    separacion: float


@dataclass
class Grilla:
    x0: float
    y0: float
    paso: float
    ancho: int                       # celdas en x
    alto: int                        # celdas en y
    capas: list                      # capas de ruteo (nombres)
    perfil: Perfil
    pistas: list = field(default_factory=list)   # un array('i') por capa de ruteo
    vias: array = None
    redes: dict = field(default_factory=dict)    # nombre → id (1, 2, ...)

    @property
    def n(self) -> int:
        return self.ancho * self.alto

    def centro(self, ix, iy):
        return (self.x0 + ix * self.paso, self.y0 + iy * self.paso)

    def celda(self, x, y):
        return (int(round((x - self.x0) / self.paso)), int(round((y - self.y0) / self.paso)))

    def id_red(self, red: str) -> int:
        if red not in self.redes:
            self.redes[red] = len(self.redes) + 1
        return self.redes[red]

    # --- marcar ---------------------------------------------------------------------------------------------------
    def _marcar(self, arr, forma, inflado, dueno, adentro_de=None):
        """Marca las celdas cuyo centro queda a menos de 'inflado' de la forma. dueno: id de la red o -1."""
        c = forma.caja
        ix0 = max(0, int(math.floor((c[0] - inflado - self.x0) / self.paso)))
        ix1 = min(self.ancho - 1, int(math.ceil((c[2] + inflado - self.x0) / self.paso)))
        iy0 = max(0, int(math.floor((c[1] - inflado - self.y0) / self.paso)))
        iy1 = min(self.alto - 1, int(math.ceil((c[3] + inflado - self.y0) / self.paso)))
        dist = forma.dist_punto
        for iy in range(iy0, iy1 + 1):
            y = self.y0 + iy * self.paso
            fila = iy * self.ancho
            for ix in range(ix0, ix1 + 1):
                i = fila + ix
                actual = arr[i]
                if actual == -1 or actual == dueno:
                    continue
                if dist(self.x0 + ix * self.paso, y) < inflado:
                    arr[i] = dueno if actual == 0 else -1

    def agregar_cobre(self, forma, red: str, capas, separacion: float):
        """Un objeto de cobre (existente o recién ruteado): lo prohíbe para las otras redes."""
        dueno = self.id_red(red) if red else -1
        margen = self.paso * 0.71
        for k, capa in enumerate(self.capas):
            if capa in capas:
                self._marcar(self.pistas[k], forma, separacion + self.perfil.ancho / 2 + margen, dueno)
        if capas:
            self._marcar(self.vias, forma, separacion + self.perfil.via / 2 + margen, dueno)

    def prohibir(self, forma, inflado_pista: float, inflado_via: float | None, capas=None):
        margen = self.paso * 0.71
        for k, capa in enumerate(self.capas):
            if capas is None or capa in capas:
                self._marcar(self.pistas[k], forma, inflado_pista + self.perfil.ancho / 2 + margen, -1)
        if inflado_via is not None:
            self._marcar(self.vias, forma, inflado_via + self.perfil.via / 2 + margen, -1)

    def libre(self, capa_k: int, i: int, red_id: int) -> bool:
        v = self.pistas[capa_k][i]
        return v == 0 or v == red_id

    def via_libre(self, i: int, red_id: int) -> bool:
        v = self.vias[i]
        return v == 0 or v == red_id


def armar(placa, capas: list, perfil: Perfil, paso: float) -> Grilla:
    """Grilla con todo lo que ya hay en la placa."""
    x0, y0, x1, y1 = placa.caja
    ancho = int(math.ceil((x1 - x0) / paso)) + 1
    alto = int(math.ceil((y1 - y0) / paso)) + 1
    g = Grilla(x0, y0, paso, ancho, alto, list(capas), perfil)
    g.pistas = [array("i", bytes(4 * g.n)) for _ in capas]
    g.vias = array("i", bytes(4 * g.n))
    sep = placa.reglas.separacion_maxima
    # fuera de la placa
    if placa.borde:
        for iy in range(alto):
            y = y0 + iy * paso
            fila = iy * ancho
            for ix in range(ancho):
                if not placa.adentro(x0 + ix * paso, y):
                    for arr in g.pistas:
                        arr[fila + ix] = -1
                    g.vias[fila + ix] = -1
    for t in placa.borde_trazos:
        g.prohibir(t, placa.reglas.separacion_borde, placa.reglas.separacion_borde)
    for a in placa.agujeros:
        g.prohibir(a, max(sep, placa.reglas.separacion_agujero), max(sep, placa.reglas.separacion_agujero))
    for p in placa.prohibidas:
        if p.pistas:
            g.prohibir(p.poligono, 0.0, None, p.capas)
        if p.vias:
            g.prohibir(p.poligono, 0.0, 0.0, frozenset())
    for it in placa.items:
        if it.tipo == "relleno":
            continue
        g.agregar_cobre(it.forma, it.red, it.capas, sep)
    return g


def agregar_nuevo(g: Grilla, nuevo, sep: float):
    """Lo recién ruteado pasa a ser obstáculo para las redes que siguen."""
    g.agregar_cobre(nuevo.forma, nuevo.red, nuevo.capas, sep)


def celdas_de(g: Grilla, forma, capa_k: int, red_id: int, solo_centro=None):
    """Celdas libres para la red dentro de una forma (para empezar o terminar una ruta)."""
    out = []
    if solo_centro is not None:
        ix, iy = g.celda(*solo_centro)
        if 0 <= ix < g.ancho and 0 <= iy < g.alto:
            i = iy * g.ancho + ix
            if g.libre(capa_k, i, red_id) and forma.dist_punto(*g.centro(ix, iy)) <= 0:
                return [i]
    c = forma.caja
    ix0, iy0 = g.celda(c[0], c[1])
    ix1, iy1 = g.celda(c[2], c[3])
    for iy in range(max(0, iy0), min(g.alto - 1, iy1) + 1):
        for ix in range(max(0, ix0), min(g.ancho - 1, ix1) + 1):
            i = iy * g.ancho + ix
            if g.libre(capa_k, i, red_id) and forma.dist_punto(*g.centro(ix, iy)) <= (
                    0 if not isinstance(forma, Capsula) or forma.r > g.paso / 2 else g.paso / 2):
                out.append(i)
    return out
