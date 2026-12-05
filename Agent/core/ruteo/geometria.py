"""Geometría del ruteo: distancias exactas entre las formas del cobre (sin dependencias, Python puro).

Todo el cobre se describe con dos formas:
- Capsula: un segmento con radio. Una pista es una cápsula (radio = ancho/2), una vía o un pad redondo es una
  cápsula de largo cero, y un pad ovalado es una cápsula a lo largo de su eje mayor.
- Poligono: pads rectangulares, roundrect, trapecios y custom (se toma el rectángulo que los contiene: queda del lado
  seguro para la separación), rellenos de zonas, áreas prohibidas y el borde de la placa.

Unidades: milímetros, el mismo sistema de coordenadas del .kicad_pcb (y crece hacia abajo).
"""
import math
from dataclasses import dataclass, field

TOL = 1e-6


def dist_punto_segmento(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 <= 0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / l2
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _orient(ax, ay, bx, by, cx, cy) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def segmentos_se_cruzan(a, b, c, d) -> bool:
    d1 = _orient(*c, *d, *a)
    d2 = _orient(*c, *d, *b)
    d3 = _orient(*a, *b, *c)
    d4 = _orient(*a, *b, *d)
    if ((d1 > TOL and d2 < -TOL) or (d1 < -TOL and d2 > TOL)) and ((d3 > TOL and d4 < -TOL) or (d3 < -TOL and d4 > TOL)):
        return True
    return False


def dist_segmentos(a, b, c, d) -> float:
    """Distancia mínima entre los segmentos ab y cd (0 si se cruzan)."""
    if segmentos_se_cruzan(a, b, c, d):
        return 0.0
    return min(dist_punto_segmento(*a, *c, *d), dist_punto_segmento(*b, *c, *d),
               dist_punto_segmento(*c, *a, *b), dist_punto_segmento(*d, *a, *b))


@dataclass
class Capsula:
    a: tuple
    b: tuple
    r: float

    @property
    def caja(self):
        (ax, ay), (bx, by), r = self.a, self.b, self.r
        return (min(ax, bx) - r, min(ay, by) - r, max(ax, bx) + r, max(ay, by) + r)

    def dist_punto(self, x, y) -> float:
        return dist_punto_segmento(x, y, *self.a, *self.b) - self.r


@dataclass
class Poligono:
    """Polígono simple o con agujeros unidos por puentes (como guarda KiCad los rellenos). Regla par-impar.
    Las aristas se reparten en franjas horizontales para que 'contiene' no recorra miles de vértices."""
    pts: list
    caja: tuple = field(init=False)
    _franjas: list = field(init=False, repr=False)
    _alto: float = field(init=False, repr=False)
    _aristas: list = field(init=False, repr=False)

    def __post_init__(self):
        xs = [p[0] for p in self.pts]
        ys = [p[1] for p in self.pts]
        self.caja = (min(xs), min(ys), max(xs), max(ys))
        n = max(1, min(256, len(self.pts) // 8))
        self._alto = max((self.caja[3] - self.caja[1]) / n, 1e-9)
        self._franjas = [[] for _ in range(n)]
        self._aristas = [(self.pts[i], self.pts[(i + 1) % len(self.pts)]) for i in range(len(self.pts))]
        for i in range(len(self.pts)):
            p, q = self.pts[i], self.pts[(i + 1) % len(self.pts)]
            f0, f1 = self._franja(min(p[1], q[1])), self._franja(max(p[1], q[1]))
            for f in range(f0, f1 + 1):
                self._franjas[f].append((p, q))

    def _franja(self, y) -> int:
        return min(len(self._franjas) - 1, max(0, int((y - self.caja[1]) / self._alto)))

    def aristas(self):
        return self._aristas

    def contiene(self, x, y) -> bool:
        c = self.caja
        if x < c[0] or x > c[2] or y < c[1] or y > c[3]:
            return False
        dentro = False
        for (px, py), (qx, qy) in self._franjas[self._franja(y)]:
            if (py > y) != (qy > y):
                xc = px + (y - py) * (qx - px) / (qy - py)
                if xc > x:
                    dentro = not dentro
        return dentro

    def dist_punto(self, x, y) -> float:
        """0 adentro; afuera, la distancia al borde."""
        if self.contiene(x, y):
            return 0.0
        mejor = math.inf
        for (ax, ay), (bx, by) in self._aristas:
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            if l2 <= 0:
                d2 = (x - ax) ** 2 + (y - ay) ** 2
            else:
                t = ((x - ax) * dx + (y - ay) * dy) / l2
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                d2 = (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2
            if d2 < mejor:
                mejor = d2
        return math.sqrt(mejor)


def rectangulo(cx, cy, ancho, alto, angulo_grados) -> Poligono:
    """Rectángulo centrado en (cx, cy) y girado como gira KiCad (ángulo antihorario en pantalla, y hacia abajo)."""
    t = math.radians(angulo_grados)
    c, s = math.cos(t), math.sin(t)
    pts = []
    for dx, dy in ((-ancho / 2, -alto / 2), (ancho / 2, -alto / 2), (ancho / 2, alto / 2), (-ancho / 2, alto / 2)):
        pts.append((cx + dx * c + dy * s, cy - dx * s + dy * c))
    return Poligono(pts)


def rectangulo_redondeado(cx, cy, ancho, alto, angulo_grados, radio=0.0, chaflan=0.0, esquinas=()) -> Poligono:
    """Pad roundrect o chaflanado de KiCad como polígono. Los arcos se aproximan por afuera (polígono circunscripto):
    el error queda del lado seguro y es menor a 0,2 % del radio. esquinas: las chaflanadas, con los nombres de KiCad
    (top_left, top_right, bottom_left, bottom_right); chaflan es el largo del corte."""
    radio = max(0.0, min(radio, ancho / 2, alto / 2))
    chaflan = max(0.0, min(chaflan, ancho / 2, alto / 2))
    if radio <= 1e-9 and (chaflan <= 1e-9 or not esquinas):
        return rectangulo(cx, cy, ancho, alto, angulo_grados)
    hw, hh = ancho / 2, alto / 2
    pasos = 4
    k = 1 / math.cos(math.radians(90 / pasos / 2))  # circunscripto
    pts = []
    # esquinas en orden: arriba-izq, arriba-der, abajo-der, abajo-izq (y hacia abajo)
    for nombre, (sx, sy), a0 in (("top_left", (-1, -1), 180), ("top_right", (1, -1), 270),
                                 ("bottom_right", (1, 1), 0), ("bottom_left", (-1, 1), 90)):
        if nombre in esquinas and chaflan > 1e-9:
            vertical = (sx * hw, sy * (hh - chaflan))      # punto del corte sobre el borde vertical
            horizontal = (sx * (hw - chaflan), sy * hh)    # punto del corte sobre el borde horizontal
            # recorrido: arriba-izq y abajo-der llegan por el borde vertical; las otras dos, por el horizontal
            pts += [vertical, horizontal] if sx == sy else [horizontal, vertical]
        elif radio > 1e-9:
            # las tangentes al arco cada 90/pasos grados: los puntos de tangencia de los extremos y, entre ellos,
            # los cruces de tangentes consecutivas (a mitad de paso, a radio/cos(medio paso)). Ese polígono
            # contiene al arco entero.
            ox, oy = sx * (hw - radio), sy * (hh - radio)
            angulos = [(a0, radio)] + [(a0 + 90 * (j + 0.5) / pasos, radio * k) for j in range(pasos)] + \
                [(a0 + 90, radio)]
            for ang, r in angulos:
                t = math.radians(ang)
                pts.append((ox + r * math.cos(t), oy + r * math.sin(t)))
        else:
            pts.append((sx * hw, sy * hh))
    t = math.radians(angulo_grados)
    c, s = math.cos(t), math.sin(t)
    return Poligono([(cx + x * c + y * s, cy - x * s + y * c) for x, y in pts])


def rotar(x, y, angulo_grados):
    """Rotación de KiCad: ángulo positivo = antihorario en pantalla (con el eje y hacia abajo)."""
    if not angulo_grados:
        return x, y
    t = math.radians(angulo_grados)
    c, s = math.cos(t), math.sin(t)
    return x * c + y * s, -x * s + y * c


def cajas_se_tocan(a, b, margen=0.0) -> bool:
    return not (a[2] + margen < b[0] or b[2] + margen < a[0] or a[3] + margen < b[1] or b[3] + margen < a[1])


def distancia(f1, f2) -> float:
    """Distancia entre dos formas (Capsula o Poligono); 0 si se tocan o se superponen."""
    if isinstance(f1, Poligono) and isinstance(f2, Capsula):
        f1, f2 = f2, f1
    if isinstance(f1, Capsula) and isinstance(f2, Capsula):
        return max(0.0, dist_segmentos(f1.a, f1.b, f2.a, f2.b) - f1.r - f2.r)
    if isinstance(f1, Capsula):  # cápsula contra polígono
        if f2.contiene(*f1.a) or f2.contiene(*f1.b):
            return 0.0
        d = min(dist_segmentos(f1.a, f1.b, p, q) for p, q in f2.aristas())
        return max(0.0, d - f1.r)
    # polígono contra polígono
    if any(f2.contiene(*p) for p in f1.pts) or any(f1.contiene(*p) for p in f2.pts):
        return 0.0
    return min(dist_segmentos(p, q, r, s) for p, q in f1.aristas() for r, s in f2.aristas())


def se_tocan(f1, f2, tol=1e-4) -> bool:
    """Para la conectividad: ¿el cobre de las dos formas se toca? Con polígonos grandes (rellenos) evita recorrer todo
    el borde: alcanza con que un punto de una forma caiga adentro de la otra o con un vértice cercano."""
    if not cajas_se_tocan(_caja(f1), _caja(f2), tol):
        return False
    grande = None
    if isinstance(f1, Poligono) and len(f1.pts) > 64:
        grande, chica = f1, f2
    elif isinstance(f2, Poligono) and len(f2.pts) > 64:
        grande, chica = f2, f1
    if grande is None:
        return distancia(f1, f2) <= tol
    # relleno contra pad/pista/vía: punto de la forma chica adentro del relleno, o vértice del relleno sobre la forma
    if isinstance(chica, Capsula):
        if grande.contiene(*chica.a) or grande.contiene(*chica.b):
            return True
        if isinstance(chica, Capsula) and chica.a != chica.b:
            mx, my = (chica.a[0] + chica.b[0]) / 2, (chica.a[1] + chica.b[1]) / 2
            if grande.contiene(mx, my):
                return True
    else:
        cx = sum(p[0] for p in chica.pts) / len(chica.pts)
        cy = sum(p[1] for p in chica.pts) / len(chica.pts)
        if grande.contiene(cx, cy) or any(grande.contiene(*p) for p in chica.pts):
            return True
    c = _caja(chica)
    for p in _vertices_en(grande, c, tol):
        if chica.dist_punto(*p) <= tol:
            return True
    return False


def _vertices_en(poligono, caja, tol):
    """Vértices del polígono dentro de la caja (usa las franjas para no recorrer todo)."""
    vistos = set()
    for f in range(poligono._franja(caja[1] - tol), poligono._franja(caja[3] + tol) + 1):
        for p, _ in poligono._franjas[f]:
            if p not in vistos and caja[0] - tol <= p[0] <= caja[2] + tol and caja[1] - tol <= p[1] <= caja[3] + tol:
                vistos.add(p)
                yield p


def _caja(f):
    return f.caja


def caja_de(f):
    return f.caja
