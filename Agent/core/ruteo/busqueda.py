"""A* en la grilla (capítulo 9.2): Hart, Nilsson y Raphael (1968) sobre la idea de Lee (1961) para unir dos puntos en un
laberinto, con dos capas y vías.

- Pasos a 45°: rectos cuestan 1, diagonales √2 (en celdas).
- Cada capa tiene una dirección preferida (la de arriba horizontal, la de abajo vertical): ir a contramano cuesta más,
  así las dos capas no se pelean por el mismo lugar.
- Cambiar de dirección cuesta un poco (menos zigzag); cambiar de capa cuesta una vía.
- La heurística es la distancia octogonal hasta la caja del destino: nunca sobreestima, así el camino es el más barato.

Esta es la versión de referencia en Python. La de Rust (9.6) tiene que dar exactamente lo mismo.
"""
import heapq
import math
from dataclasses import dataclass

RAIZ2 = math.sqrt(2.0)
# (dx, dy, costo, eje): eje 0 = horizontal, 1 = vertical, 2 = diagonal
_MOVIMIENTOS = [(1, 0, 1.0, 0), (-1, 0, 1.0, 0), (0, 1, 1.0, 1), (0, -1, 1.0, 1),
                (1, 1, RAIZ2, 2), (1, -1, RAIZ2, 2), (-1, 1, RAIZ2, 2), (-1, -1, RAIZ2, 2)]


@dataclass
class Costos:
    via: float = 12.0          # una vía cuesta como 12 celdas de pista
    contramano: float = 0.6    # recargo por celda yendo contra la dirección preferida de la capa
    giro: float = 0.4          # recargo por cada cambio de dirección
    max_expansiones: int = 600_000


def buscar(g, red_id: int, inicio: set, es_destino, caja_destino, ventana=None, costos: Costos | None = None):
    """inicio: estados (capa_k, i). es_destino(capa_k, i) → bool. caja_destino: (ix0, iy0, ix1, iy1) para la heurística.
    ventana: (ix0, iy0, ix1, iy1) donde se permite buscar (None = toda la placa).
    Devuelve la lista de estados (capa_k, i) del inicio al destino, o None."""
    costos = costos or Costos()
    W, H = g.ancho, g.alto
    ncapas = len(g.capas)
    vx0, vy0, vx1, vy1 = ventana or (0, 0, W - 1, H - 1)
    dx0, dy0, dx1, dy1 = caja_destino
    pistas, vias = g.pistas, g.vias

    def h(i):
        x, y = i % W, i // W
        ddx = dx0 - x if x < dx0 else (x - dx1 if x > dx1 else 0)
        ddy = dy0 - y if y < dy0 else (y - dy1 if y > dy1 else 0)
        mn, mx = (ddx, ddy) if ddx < ddy else (ddy, ddx)
        return mx + (RAIZ2 - 1) * mn

    # dirección preferida: 0 horizontal en capas pares (F.Cu), 1 vertical en impares (B.Cu)
    preferida = [k % 2 for k in range(ncapas)]
    mejor = {}
    padre = {}
    direccion = {}
    abiertos = []
    contador = 0
    for s in inicio:
        mejor[s] = 0.0
        padre[s] = None
        direccion[s] = -1
        heapq.heappush(abiertos, (h(s[1]), contador, s))
        contador += 1
    expansiones = 0
    while abiertos:
        f, _, s = heapq.heappop(abiertos)
        k, i = s
        gs = mejor[s]
        if f - h(i) > gs + 1e-9:
            continue  # entrada vieja
        if es_destino(k, i):
            camino = []
            while s is not None:
                camino.append(s)
                s = padre[s]
            return camino[::-1]
        expansiones += 1
        if expansiones > costos.max_expansiones:
            return None
        x, y = i % W, i // W
        arr = pistas[k]
        d_actual = direccion[s]
        for m, (mx, my, c, eje) in enumerate(_MOVIMIENTOS):
            nx, ny = x + mx, y + my
            if nx < vx0 or nx > vx1 or ny < vy0 or ny > vy1:
                continue
            j = ny * W + nx
            v = arr[j]
            if v != 0 and v != red_id:
                continue
            costo = c
            if eje != 2 and eje != preferida[k]:
                costo += costos.contramano
            if d_actual != -1 and d_actual != m:
                costo += costos.giro
            t = (k, j)
            ng = gs + costo
            if ng < mejor.get(t, math.inf):
                mejor[t] = ng
                padre[t] = s
                direccion[t] = m
                heapq.heappush(abiertos, (ng + h(j), contador, t))
                contador += 1
        # vía: cambiar a otra capa en la misma celda
        vv = vias[i]
        if vv == 0 or vv == red_id:
            for k2 in range(ncapas):
                if k2 == k:
                    continue
                v2 = pistas[k2][i]
                if v2 != 0 and v2 != red_id:
                    continue
                t = (k2, i)
                ng = gs + costos.via
                if ng < mejor.get(t, math.inf):
                    mejor[t] = ng
                    padre[t] = s
                    direccion[t] = -1
                    heapq.heappush(abiertos, (ng + h(i), contador, t))
                    contador += 1
    return None
