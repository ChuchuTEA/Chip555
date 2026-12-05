"""Modelo de la placa para el ruteo (capítulo 9.1): todo el cobre del .kicad_pcb, quién está conectado con quién y qué
falta conectar (el ratsnest), sin kicad-cli.

Lee KiCad 6 a 10. Todo lo que ya está en la placa es FIJO: el autorruteador lo usa como obstáculo o como punto de
partida, nunca lo mueve ni lo borra.

    placa = leer("mi_placa.kicad_pcb")
    for c in placa.ratsnest():
        print(c.red, c.desde, c.hasta, c.largo)
"""
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from core.ruteo import reglas_diseno
from core.ruteo.geometria import (Capsula, Poligono, caja_de, cajas_se_tocan, rectangulo, rectangulo_redondeado, rotar,
                                  se_tocan)
from core.simbolos import _sexpr

VERSION_MINIMA = 20211014  # KiCad 6.0


class FormatoNoSoportado(ValueError):
    pass


@dataclass
class Item:
    """Un pedazo de cobre. tipo: pad | pista | arco | via | relleno | grafico (cobre dibujado, sin red)."""
    tipo: str
    red: str
    capas: frozenset
    forma: object                      # Capsula o Poligono
    ref: str = ""                      # pads: "U1.3"
    ancho: float = 0.0                 # pistas: ancho; vías: diámetro
    taladro: float = 0.0
    puntos: tuple = ()                 # puntos donde se puede enganchar una ruta (centro del pad, extremos de pista)
    zona: int = -1                     # rellenos: índice de la zona


@dataclass
class Prohibida:
    """Área prohibida (rule area / keepout)."""
    poligono: Poligono
    capas: frozenset
    pistas: bool
    vias: bool


@dataclass
class Conexion:
    """Una línea del ratsnest: lo que falta unir entre dos grupos ya conectados de la misma red."""
    red: str
    grupo_a: int
    grupo_b: int
    desde: tuple
    hasta: tuple

    @property
    def largo(self) -> float:
        return math.dist(self.desde, self.hasta)


@dataclass
class Placa:
    ruta: Path
    version: int
    capas: list                                    # capas de cobre, de arriba a abajo
    items: list = field(default_factory=list)
    prohibidas: list = field(default_factory=list)
    borde: list = field(default_factory=list)      # lazos cerrados del Edge.Cuts (Poligono)
    borde_trazos: list = field(default_factory=list)  # el Edge.Cuts como cápsulas de radio 0 (para la separación)
    agujeros: list = field(default_factory=list)   # agujeros sin cobre (NPTH): Capsula con el radio del taladro
    # (los taladros de pads y vías van en Item.taladro)
    zonas_redes: dict = field(default_factory=dict)  # red → capas donde tiene una zona de relleno
    reglas: reglas_diseno.Reglas = field(default_factory=reglas_diseno.Reglas)
    nets_numeradas: dict = field(default_factory=dict)  # nombre → número (KiCad 6–9); vacío en KiCad 10
    _grupos: dict | None = field(default=None, repr=False)

    # --- conectividad ---------------------------------------------------------------------------------------------
    def redes(self) -> list[str]:
        return sorted({i.red for i in self.items if i.red})

    def grupos(self) -> dict:
        """red → lista de grupos conectados; cada grupo es una lista de índices de self.items."""
        if self._grupos is None:
            self._grupos = conectividad(self.items)
        return self._grupos

    def invalidar(self):
        self._grupos = None

    def ratsnest(self) -> list[Conexion]:
        """Lo que falta conectar: por cada red, un árbol de expansión mínima entre sus grupos con pads (como las líneas
        finas que dibuja KiCad). Grupos sin pads (una pista suelta) no cuentan."""
        out = []
        for red, grupos in self.grupos().items():
            con_pads = [g for g in grupos if any(self.items[i].tipo == "pad" for i in g)]
            if len(con_pads) < 2:
                continue
            anclas = [[p for i in g for p in self.items[i].puntos] for g in con_pads]
            ids = [min(g) for g in con_pads]
            out += [Conexion(red, ids[a], ids[b], pa, pb) for a, b, pa, pb in _arbol_minimo(anclas)]
        return out

    def grupo_de(self, indice_item: int) -> list[int]:
        for grupos in self.grupos().values():
            for g in grupos:
                if indice_item in g:
                    return g
        return [indice_item]

    @property
    def caja(self):
        if self.borde:
            cs = [p.caja for p in self.borde]
        else:
            cs = [caja_de(i.forma) for i in self.items if i.tipo != "relleno"] or [(0, 0, 1, 1)]
        return (min(c[0] for c in cs), min(c[1] for c in cs), max(c[2] for c in cs), max(c[3] for c in cs))

    def adentro(self, x, y) -> bool:
        """¿El punto está dentro de la placa? (par-impar sobre los lazos del borde: respeta recortes y agujeros)."""
        if not self.borde:
            return True
        return sum(1 for p in self.borde if p.contiene(x, y)) % 2 == 1


# --- conectividad ---------------------------------------------------------------------------------------------------

def conectividad(items) -> dict:
    """Une los items de cada red que se tocan en alguna capa (union-find con una grilla espacial de 2 mm)."""
    por_red = {}
    for i, it in enumerate(items):
        if it.red:
            por_red.setdefault(it.red, []).append(i)
    out = {}
    for red, idx in por_red.items():
        padre = {i: i for i in idx}

        def raiz(i):
            while padre[i] != i:
                padre[i] = padre[padre[i]]
                i = padre[i]
            return i

        celda = 2.0
        cubetas = {}
        cajas = {}
        for i in idx:
            c = caja_de(items[i].forma)
            cajas[i] = c
            for cx in range(int(math.floor(c[0] / celda)), int(math.floor(c[2] / celda)) + 1):
                for cy in range(int(math.floor(c[1] / celda)), int(math.floor(c[3] / celda)) + 1):
                    cubetas.setdefault((cx, cy), []).append(i)
        probados = set()
        for lista in cubetas.values():
            for a_i, a in enumerate(lista):
                for b in lista[a_i + 1:]:
                    clave = (a, b) if a < b else (b, a)
                    if clave in probados:
                        continue
                    probados.add(clave)
                    ia, ib = items[a], items[b]
                    if not (ia.capas & ib.capas) or not cajas_se_tocan(cajas[a], cajas[b], 1e-4):
                        continue
                    if raiz(a) == raiz(b):
                        continue
                    if se_tocan(ia.forma, ib.forma):
                        padre[raiz(a)] = raiz(b)
        grupos = {}
        for i in idx:
            grupos.setdefault(raiz(i), []).append(i)
        out[red] = sorted(grupos.values(), key=lambda g: min(g))
    return out


def _arbol_minimo(anclas):
    """Prim entre grupos; la distancia entre dos grupos es la de sus anclas más cercanas."""
    n = len(anclas)
    if n < 2:
        return []

    def cercanos(a, b):
        mejor = (math.inf, None, None)
        for p in anclas[a]:
            for q in anclas[b]:
                d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2
                if d < mejor[0]:
                    mejor = (d, p, q)
        return mejor

    en_arbol = {0}
    mejor = {j: (*cercanos(0, j), 0) for j in range(1, n)}
    aristas = []
    while len(en_arbol) < n:
        j = min(mejor, key=lambda k: mejor[k][0])
        d, p, q, i = mejor.pop(j)
        aristas.append((i, j, p, q))
        en_arbol.add(j)
        for k in mejor:
            c = cercanos(j, k)
            if c[0] < mejor[k][0]:
                mejor[k] = (*c, j)
    return aristas


# --- lectura del .kicad_pcb -------------------------------------------------------------------------------------------

def _hijos(nodo, nombre):
    return [h for h in nodo if isinstance(h, list) and h[:1] == [nombre]]


def _uno(nodo, nombre):
    h = _hijos(nodo, nombre)
    return h[0] if h else None


def _xy(nodo, nombre):
    h = _uno(nodo, nombre)
    return (float(h[1]), float(h[2])) if h is not None and len(h) > 2 else None


def _num(nodo, nombre, defecto=0.0):
    h = _uno(nodo, nombre)
    try:
        return float(h[1]) if h is not None and len(h) > 1 else defecto
    except ValueError:
        return defecto


def _capas_cobre(raiz) -> list[str]:
    capas = []
    nodo = _uno(raiz, "layers")
    for h in nodo[1:] if nodo else []:
        if isinstance(h, list) and len(h) > 1 and str(h[1]).endswith(".Cu"):
            capas.append(str(h[1]))
    if not capas:
        capas = ["F.Cu", "B.Cu"]

    def orden(c):
        if c == "F.Cu":
            return -1
        if c == "B.Cu":
            return 10_000
        m = re.match(r"In(\d+)\.Cu", c)
        return int(m.group(1)) if m else 5_000
    return sorted(capas, key=orden)


def _expandir_capas(nombres, cobre) -> frozenset:
    out = set()
    for n in nombres:
        n = str(n)
        if n == "*.Cu":
            out |= set(cobre)
        elif n == "F&B.Cu":
            out |= {"F.Cu", "B.Cu"}
        elif n in cobre:
            out.add(n)
    return frozenset(out)


def _red(nodo, numeros) -> str:
    """(net 5 "nombre") | (net 5) con tabla | (net "nombre") en KiCad 10."""
    n = _uno(nodo, "net")
    if n is None or len(n) < 2:
        return ""
    if len(n) > 2:
        return str(n[2])
    return numeros.get(str(n[1]), str(n[1]) if not str(n[1]).isdigit() else "")


def _puntos_poligono(nodo) -> list:
    """(pts (xy x y) ... (arc (start) (mid) (end)))"""
    pts = []
    p = _uno(nodo, "pts")
    for h in p[1:] if p else []:
        if not isinstance(h, list) or not h:
            continue
        if h[0] == "xy" and len(h) > 2:
            pts.append((float(h[1]), float(h[2])))
        elif h[0] == "arc":
            a, m, b = _xy(h, "start"), _xy(h, "mid"), _xy(h, "end")
            if a and m and b:
                pts += _arco_a_puntos(a, m, b)[:-1] or [a]
    return pts


def _arco_a_puntos(a, m, b, paso_grados=10.0):
    """Arco por tres puntos → polilínea (incluye los extremos)."""
    ax, ay = a
    bx, by = m
    cx, cy = b
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [a, b]
    ux = ((ax ** 2 + ay ** 2) * (by - cy) + (bx ** 2 + by ** 2) * (cy - ay) + (cx ** 2 + cy ** 2) * (ay - by)) / d
    uy = ((ax ** 2 + ay ** 2) * (cx - bx) + (bx ** 2 + by ** 2) * (ax - cx) + (cx ** 2 + cy ** 2) * (bx - ax)) / d
    r = math.dist((ux, uy), a)
    t1 = math.atan2(ay - uy, ax - ux)
    t2 = math.atan2(by - uy, bx - ux)
    t3 = math.atan2(cy - uy, cx - ux)
    barrido = (t3 - t1) % (2 * math.pi)
    if (t2 - t1) % (2 * math.pi) > barrido:
        barrido -= 2 * math.pi
    n = max(2, int(abs(math.degrees(barrido)) / paso_grados) + 1)
    return [(ux + r * math.cos(t1 + barrido * k / n), uy + r * math.sin(t1 + barrido * k / n)) for k in range(n + 1)]


def _forma_pad(pad, x, y, angulo) -> object:
    forma = str(pad[3]) if len(pad) > 3 else "rect"
    tam = _xy(pad, "size") or (0.0, 0.0)
    w, h = tam
    if forma == "circle":
        return Capsula((x, y), (x, y), w / 2)
    if forma == "oval":
        if abs(w - h) < 1e-9:
            return Capsula((x, y), (x, y), w / 2)
        largo = (max(w, h) - min(w, h)) / 2
        dx, dy = (largo, 0.0) if w > h else (0.0, largo)
        dx, dy = rotar(dx, dy, angulo)
        return Capsula((x - dx, y - dy), (x + dx, y + dy), min(w, h) / 2)
    if forma == "trapezoid":
        delta = _xy(pad, "rect_delta") or (0.0, 0.0)
        w, h = w + abs(delta[1]), h + abs(delta[0])
    if forma == "custom":  # el rectángulo que contiene el ancla y las primitivas
        xs, ys = [-w / 2, w / 2], [-h / 2, h / 2]
        prim = _uno(pad, "primitives")
        for p in prim[1:] if prim else []:
            if not isinstance(p, list):
                continue
            grosor = _num(p, "width") / 2
            puntos = _puntos_poligono(p) + [q for q in (_xy(p, "start"), _xy(p, "end"), _xy(p, "mid")) if q]
            if p[:1] == ["gr_circle"] and _xy(p, "center") and _xy(p, "end"):
                c, e = _xy(p, "center"), _xy(p, "end")
                r = math.dist(c, e)
                puntos += [(c[0] - r, c[1] - r), (c[0] + r, c[1] + r)]
            for q in puntos:
                xs += [q[0] - grosor, q[0] + grosor]
                ys += [q[1] - grosor, q[1] + grosor]
        ox, oy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        dx, dy = rotar(ox, oy, angulo)
        return rectangulo(x + dx, y + dy, max(xs) - min(xs), max(ys) - min(ys), angulo)
    if forma == "roundrect":
        radio = _num(pad, "roundrect_rratio", 0.25) * min(w, h)
        chaflan = _num(pad, "chamfer_ratio", 0.0) * min(w, h)
        esquinas = tuple(str(x) for x in (_uno(pad, "chamfer") or [])[1:])
        return rectangulo_redondeado(x, y, w, h, angulo, radio, chaflan, esquinas)
    return rectangulo(x, y, w, h, angulo)


def _trazos_borde(nodo, transformar, salida):
    """gr_/fp_ line, arc, rect, circle, poly en Edge.Cuts → lista de polilíneas."""
    for h in nodo:
        if not isinstance(h, list) or not h or str(h[0])[3:] not in ("line", "arc", "rect", "circle", "poly"):
            continue
        if str(h[0])[:3] not in ("gr_", "fp_"):
            continue
        capa = _uno(h, "layer")
        if capa is None or len(capa) < 2 or capa[1] != "Edge.Cuts":
            continue
        tipo = str(h[0])[3:]
        s, e, m = _xy(h, "start"), _xy(h, "end"), _xy(h, "mid")
        if tipo == "line" and s and e:
            linea = [s, e]
        elif tipo == "arc" and s and e and m:
            linea = _arco_a_puntos(s, m, e)
        elif tipo == "arc" and s and e:  # formato viejo: (start centro) (end punto) (angle)
            c, p0 = s, e
            ang = math.radians(_num(h, "angle"))
            r = math.dist(c, p0)
            t0 = math.atan2(p0[1] - c[1], p0[0] - c[0])
            n = max(2, int(abs(math.degrees(ang)) / 10) + 1)
            linea = [(c[0] + r * math.cos(t0 + ang * k / n), c[1] + r * math.sin(t0 + ang * k / n)) for k in range(n + 1)]
        elif tipo == "rect" and s and e:
            linea = [s, (e[0], s[1]), e, (s[0], e[1]), s]
        elif tipo == "circle" and _xy(h, "center") and e:
            c = _xy(h, "center")
            r = math.dist(c, e)
            linea = [(c[0] + r * math.cos(2 * math.pi * k / 36), c[1] + r * math.sin(2 * math.pi * k / 36))
                     for k in range(37)]
        elif tipo == "poly":
            pts = _puntos_poligono(h)
            linea = pts + pts[:1] if pts else []
        else:
            continue
        if len(linea) > 1:
            salida.append([transformar(p) for p in linea])


def _cobre_grafico(nodo, transformar, cobre, placa):
    """Líneas, arcos, polígonos y rectángulos dibujados en una capa de cobre (logos, antenas impresas de los módulos):
    son cobre sin red, así que nada nuevo puede pasar por encima."""
    for h in nodo:
        if not isinstance(h, list) or not h or str(h[0])[:3] not in ("gr_", "fp_"):
            continue
        tipo = str(h[0])[3:]
        if tipo not in ("line", "arc", "rect", "circle", "poly"):
            continue
        capa = _uno(h, "layer")
        if capa is None or len(capa) < 2 or capa[1] not in cobre:
            continue
        trazo = _uno(h, "stroke")
        w = _num(trazo, "width", 0.0) if trazo is not None else _num(h, "width", 0.0)
        relleno = _uno(h, "fill")
        lleno = relleno is not None and len(relleno) > 1 and relleno[1] in ("solid", "yes")
        capas = frozenset([capa[1]])
        lineas = []
        _trazos_borde([[h[0], *[x if not (isinstance(x, list) and x[:1] == ["layer"]) else ["layer", "Edge.Cuts"]
                                for x in h[1:]]]], transformar, lineas)
        for linea in lineas:
            if (lleno or tipo == "poly") and len(linea) >= 3:
                placa.items.append(Item("grafico", "", capas, Poligono(linea[:-1] if linea[0] == linea[-1]
                                                                        else linea)))
            for p, q in zip(linea, linea[1:]):
                placa.items.append(Item("grafico", "", capas, Capsula(p, q, w / 2)))


def _lazos(polilineas, tol=0.02) -> list:
    """Encadena los trazos del borde en lazos cerrados."""
    sueltas = [list(p) for p in polilineas]
    lazos = []
    while sueltas:
        actual = sueltas.pop()
        cambio = True
        while cambio and math.dist(actual[0], actual[-1]) > tol:
            cambio = False
            for i, p in enumerate(sueltas):
                if math.dist(actual[-1], p[0]) <= tol:
                    actual += p[1:]
                elif math.dist(actual[-1], p[-1]) <= tol:
                    actual += p[-2::-1]
                elif math.dist(actual[0], p[-1]) <= tol:
                    actual = p[:-1] + actual
                elif math.dist(actual[0], p[0]) <= tol:
                    actual = p[:0:-1] + actual
                else:
                    continue
                sueltas.pop(i)
                cambio = True
                break
        if len(actual) > 3 and math.dist(actual[0], actual[-1]) <= tol:
            lazos.append(Poligono(actual[:-1]))
    return lazos


def leer(ruta, reglas: reglas_diseno.Reglas | None = None) -> Placa:
    ruta = Path(ruta)
    if ruta.suffix == ".kicad_pro":
        ruta = ruta.with_suffix(".kicad_pcb")
    texto = ruta.read_text(encoding="utf-8", errors="replace")
    arbol = _sexpr(texto)
    raiz = arbol[0] if arbol and isinstance(arbol[0], list) else arbol
    if not raiz or raiz[0] != "kicad_pcb":
        raise FormatoNoSoportado(f"{ruta.name} no es un .kicad_pcb")
    version = int(_num(raiz, "version", 0))
    if version < VERSION_MINIMA:
        raise FormatoNoSoportado(f"{ruta.name} es de KiCad 5 o anterior: abrilo y guardalo con KiCad 6 o posterior "
                                 "para rutearlo")
    cobre = _capas_cobre(raiz)
    numeros = {str(h[1]): str(h[2]) for h in _hijos(raiz, "net") if len(h) > 2}
    if reglas is None:
        reglas = reglas_diseno.leer(ruta.with_suffix(".kicad_pro"))
    placa = Placa(ruta=ruta, version=version, capas=cobre, reglas=reglas,
                  nets_numeradas={v: int(k) for k, v in numeros.items() if k.isdigit()})
    polilineas = []
    _trazos_borde(raiz, lambda p: p, polilineas)
    _cobre_grafico(raiz, lambda p: p, cobre, placa)

    for fp in _hijos(raiz, "footprint"):
        at = _uno(fp, "at")
        fx, fy = (float(at[1]), float(at[2])) if at is not None and len(at) > 2 else (0.0, 0.0)
        fang = float(at[3]) if at is not None and len(at) > 3 else 0.0
        transformacion = _uno(fp, "transform")  # KiCad 10.99+: (transform (translate x y) (rotate a) (scale 1 1))
        if at is None and transformacion is not None:
            fx, fy = _xy(transformacion, "translate") or (0.0, 0.0)
            fang = _num(transformacion, "rotate", 0.0)
        props = {p[1]: p[2] for p in _hijos(fp, "property") if len(p) > 2}
        for t in _hijos(fp, "fp_text"):
            if len(t) > 2 and t[1] == "reference":
                props.setdefault("Reference", t[2])
        ref = str(props.get("Reference", "?"))

        def a_placa(p, fx=fx, fy=fy, fang=fang):
            dx, dy = rotar(p[0], p[1], fang)
            return (fx + dx, fy + dy)
        _trazos_borde(fp, a_placa, polilineas)
        _cobre_grafico(fp, a_placa, cobre, placa)
        for pad in _hijos(fp, "pad"):
            pat = _uno(pad, "at")
            if pat is None or len(pat) < 3:
                continue
            px, py = a_placa((float(pat[1]), float(pat[2])))
            pang = float(pat[3]) if len(pat) > 3 else 0.0  # en el .kicad_pcb el ángulo del pad es absoluto
            tipo = str(pad[2]) if len(pad) > 2 else "smd"
            capas_pad = _uno(pad, "layers")
            capas = _expandir_capas(capas_pad[1:] if capas_pad else [], cobre)
            taladro = _uno(pad, "drill")
            diam = 0.0
            if taladro is not None and len(taladro) > 1:
                vals = [float(v) for v in taladro[1:] if not isinstance(v, list) and _es_numero(v)]
                diam = min(vals) if vals else 0.0
            if tipo == "np_thru_hole":  # agujero sin cobre: obstáculo para todo, no conecta nada
                if diam > 0:
                    placa.agujeros.append(Capsula((px, py), (px, py), diam / 2))
                continue
            if not capas:
                continue
            forma = _forma_pad(pad, px, py, pang)
            red = _red(pad, numeros)
            numero = str(pad[1]) if len(pad) > 1 else ""
            placa.items.append(Item("pad", red, capas, forma, ref=f"{ref}.{numero}", taladro=diam,
                                    puntos=((px, py),)))
        for z in _hijos(fp, "zone"):
            _zona(z, placa, numeros, cobre)

    for tipo in ("segment", "arc"):
        for s in _hijos(raiz, tipo):
            a, b = _xy(s, "start"), _xy(s, "end")
            capa = _uno(s, "layer")
            if not a or not b or capa is None or len(capa) < 2 or capa[1] not in cobre:
                continue
            w = _num(s, "width", 0.25)
            red = _red(s, numeros)
            capas = frozenset([capa[1]])
            if tipo == "arc" and _xy(s, "mid"):
                pts = _arco_a_puntos(a, _xy(s, "mid"), b)
                for p, q in zip(pts, pts[1:]):
                    placa.items.append(Item("arco", red, capas, Capsula(p, q, w / 2), ancho=w, puntos=(p, q)))
            else:
                placa.items.append(Item("pista", red, capas, Capsula(a, b, w / 2), ancho=w, puntos=(a, b)))
    for v in _hijos(raiz, "via"):
        c = _xy(v, "at")
        if not c:
            continue
        d = _num(v, "size", 0.6)
        capas_v = _uno(v, "layers")
        nombres = [str(x) for x in capas_v[1:]] if capas_v else ["F.Cu", "B.Cu"]
        tipo_via = v[1] if len(v) > 1 and not isinstance(v[1], list) else ""
        if tipo_via in ("blind", "micro") and len(nombres) == 2 and all(n in cobre for n in nombres):
            i0, i1 = sorted(cobre.index(n) for n in nombres)
            capas = frozenset(cobre[i0:i1 + 1])
        else:
            capas = frozenset(cobre)
        dr = _num(v, "drill", 0.3)
        placa.items.append(Item("via", _red(v, numeros), capas, Capsula(c, c, d / 2), ancho=d, taladro=dr,
                                puntos=(c,)))
    for z in _hijos(raiz, "zone"):
        _zona(z, placa, numeros, cobre)

    placa.borde_trazos = [Capsula(p, q, 0.0) for linea in polilineas for p, q in zip(linea, linea[1:])]
    placa.borde = _lazos(polilineas)
    return placa


def _es_numero(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def _zona(z, placa, numeros, cobre):
    capa1 = _uno(z, "layer")
    capasn = _uno(z, "layers")
    nombres = [capa1[1]] if capa1 is not None and len(capa1) > 1 else [str(x) for x in (capasn[1:] if capasn else [])]
    capas = _expandir_capas(nombres, cobre)
    keep = _uno(z, "keepout")
    contorno = _uno(z, "polygon")
    if keep is not None:
        prohibe = {h[0]: h[1] for h in keep[1:] if isinstance(h, list) and len(h) > 1}
        pts = _puntos_poligono(contorno) if contorno is not None else []
        if len(pts) >= 3 and capas:
            placa.prohibidas.append(Prohibida(Poligono(pts), capas, prohibe.get("tracks") == "not_allowed",
                                              prohibe.get("vias") == "not_allowed"))
        return
    red = str(_uno(z, "net_name")[1]) if _uno(z, "net_name") is not None and len(_uno(z, "net_name")) > 1 \
        else _red(z, numeros)
    if not red:
        return
    indice = len(placa.zonas_redes)
    placa.zonas_redes.setdefault(red, set()).update(capas)
    for f in _hijos(z, "filled_polygon"):
        capa = _uno(f, "layer")
        nombre = capa[1] if capa is not None and len(capa) > 1 else (nombres[0] if nombres else "")
        pts = _puntos_poligono(f)
        if len(pts) >= 3 and nombre in cobre:
            placa.items.append(Item("relleno", red, frozenset([nombre]), Poligono(pts), zona=indice))
