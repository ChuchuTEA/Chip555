"""A* en la grilla (capítulo 9.2): Hart, Nilsson y Raphael (1968) sobre la idea de Lee (1961) para unir dos puntos en un
laberinto, con dos capas y vías.

- Pasos a 45°: rectos cuestan 1, diagonales √2 (en celdas).
- Cada capa tiene una dirección preferida (la de arriba horizontal, la de abajo vertical): ir a contramano cuesta más,
  así las dos capas no se pelean por el mismo lugar.
- Cambiar de dirección cuesta un poco (menos zigzag); cambiar de capa cuesta una vía.
- La heurística es la distancia octogonal hasta la caja del destino: nunca sobreestima, así el camino es el más barato.
- Modo blando (para arrancar y volver a rutear): con `fijas`, una celda ocupada SOLO por lo que puso el autorruteador
  se puede usar pagando `castigo`; lo que ya estaba en la placa sigue siendo intocable.

Esta es la versión de referencia en Python. La de Rust (9.6) tiene que dar exactamente lo mismo.
"""
import heapq
import math
import os
from dataclasses import dataclass

RAIZ2 = math.sqrt(2.0)
# (dx, dy, costo, eje): eje 0 = horizontal, 1 = vertical, 2 = diagonal
_MOVIMIENTOS = [(1, 0, 1.0, 0), (-1, 0, 1.0, 0), (0, 1, 1.0, 1), (0, -1, 1.0, 1),
                (1, 1, RAIZ2, 2), (1, -1, RAIZ2, 2), (-1, 1, RAIZ2, 2), (-1, -1, RAIZ2, 2)]


@dataclass
class Costos:
    via: float = 30.0          # una vía cuesta como 30 celdas de pista (medido: menos vías, igual largo y %)
    castigo: float = 30.0      # modo blando: pasar por una celda de otra ruta nueva
    contramano: float = 0.6    # recargo por celda yendo contra la dirección preferida de la capa
    giro: float = 0.4          # recargo por cada cambio de dirección
    max_expansiones: int = 600_000


def _nucleo_rust():
    """El núcleo en Rust (rust/, módulo chip555_nucleo), si está instalado y no se pidió Python con
    CHIP555_RUTEO_PYTHON=1. Da exactamente el mismo camino que buscar_python, más rápido."""
    if os.environ.get("CHIP555_RUTEO_PYTHON") == "1":
        return None
    try:
        import chip555_nucleo
    except ImportError:
        return None
    return chip555_nucleo if getattr(chip555_nucleo, "VERSION_INTERFAZ", 0) == VERSION_INTERFAZ else None


VERSION_INTERFAZ = 1


def motor() -> str:
    return "Rust" if _nucleo_rust() else "Python"


def buscar(g, red_id: int, inicio, destinos, rellenos, caja_destino, ventana=None, costos: Costos | None = None,
           blando: bool = False):
    """inicio: estados (capa_k, i) en orden. destinos: conjunto de estados donde termina la ruta. rellenos:
    {capa_k: [Poligono]}: también termina en cualquier celda cuyo centro cae dentro de uno (el relleno de su zona).
    caja_destino: (ix0, iy0, ix1, iy1) para la heurística. ventana: (ix0, iy0, ix1, iy1) donde se permite buscar
    (None = toda la placa). blando: permite pasar por lo que puso el autorruteador (ver arriba).
    Devuelve la lista de estados (capa_k, i) del inicio al destino, o None."""
    costos = costos or Costos()
    rust = _nucleo_rust()
    if rust is not None:
        W, H = g.ancho, g.alto
        r = rust.buscar(W, H, [a.tobytes() for a in g.pistas], g.vias.tobytes(),
                        [a.tobytes() for a in g.pistas_fijas] if blando else None,
                        g.vias_fijas.tobytes() if blando else None,
                        red_id, list(inicio), list(destinos),
                        {k: [p.pts for p in polis] for k, polis in rellenos.items()},
                        g.x0, g.y0, g.paso, tuple(caja_destino), tuple(ventana or (0, 0, W - 1, H - 1)),
                        costos.via, costos.castigo, costos.contramano, costos.giro, costos.max_expansiones)
        return [tuple(e) for e in r] if r is not None else None
    return buscar_python(g, red_id, inicio, destinos, rellenos, caja_destino, ventana, costos, blando)


def buscar_python(g, red_id: int, inicio, destinos, rellenos, caja_destino, ventana=None,
                  costos: Costos | None = None, blando: bool = False):
    """La versión de referencia (ver buscar)."""
    costos = costos or Costos()
    W, H = g.ancho, g.alto
    objetivos = destinos if isinstance(destinos, (set, frozenset)) else set(destinos)
    cache_relleno = {}

    def es_destino(k, i):
        if (k, i) in objetivos:
            return True
        polis = rellenos.get(k)
        if not polis:
            return False
        clave = (k, i)
        if clave not in cache_relleno:
            x, y = g.x0 + (i % W) * g.paso, g.y0 + (i // W) * g.paso
            cache_relleno[clave] = any(p.contiene(x, y) for p in polis)
        return cache_relleno[clave]

    ncapas = len(g.capas)
    vx0, vy0, vx1, vy1 = ventana or (0, 0, W - 1, H - 1)
    dx0, dy0, dx1, dy1 = caja_destino
    pistas, vias = g.pistas, g.vias
    fijas, vias_fijas = (g.pistas_fijas, g.vias_fijas) if blando else (None, None)
    castigo = costos.castigo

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
        arr_fijo = fijas[k] if fijas is not None else None
        d_actual = direccion[s]
        for m, (mx, my, c, eje) in enumerate(_MOVIMIENTOS):
            nx, ny = x + mx, y + my
            if nx < vx0 or nx > vx1 or ny < vy0 or ny > vy1:
                continue
            j = ny * W + nx
            v = arr[j]
            costo = c
            if v != 0 and v != red_id:
                if arr_fijo is None:
                    continue
                vf = arr_fijo[j]
                if vf != 0 and vf != red_id:
                    continue
                costo += castigo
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
        extra_via = 0.0
        via_ok = vv == 0 or vv == red_id
        if not via_ok and vias_fijas is not None:
            vf = vias_fijas[i]
            via_ok = vf == 0 or vf == red_id
            extra_via = castigo
        if via_ok:
            for k2 in range(ncapas):
                if k2 == k:
                    continue
                v2 = pistas[k2][i]
                extra = extra_via
                if v2 != 0 and v2 != red_id:
                    if fijas is None:
                        continue
                    vf2 = fijas[k2][i]
                    if vf2 != 0 and vf2 != red_id:
                        continue
                    extra += castigo
                t = (k2, i)
                ng = gs + costos.via + extra
                if ng < mejor.get(t, math.inf):
                    mejor[t] = ng
                    padre[t] = s
                    direccion[t] = -1
                    heapq.heappush(abiertos, (ng + h(i), contador, t))
                    contador += 1
    return None
