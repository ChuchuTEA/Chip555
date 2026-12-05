"""El autorruteador (capítulo 9): rutea las líneas del ratsnest que faltan, sin tocar lo que ya está.

    from core.ruteo import modelo, rutear, escribir
    placa = modelo.leer("placa.kicad_pcb")
    r = rutear.rutear(placa, no_tocar=["USB_D*"])
    print(r.resumen())
    escribir.escribir_copia(placa, r.nuevos)

Cómo:
1. El ratsnest dice qué grupos de cada red faltan unir (árbol mínimo, como KiCad).
2. Redes cortas primero; dentro de cada red, la conexión más corta primero, y se recalcula después de cada una.
3. Cada conexión es un A* desde un grupo hasta el otro. El destino es TODO el grupo (pads, pistas tuyas, lo que ya
   ruteó él de esa red y el relleno de su zona), así una red de varios pines crece como un árbol.
4. Salida de pads finos: si el centro del pad está encerrado por los vecinos (QFN, TSSOP), se busca un tramo recto que
   salga del pad y se verifica con la geometría exacta.
5. Arrancar y volver a rutear: si una conexión no entra, se busca un camino que pueda pasar por rutas que puso el
   autorruteador (nunca por las tuyas). Las que estorban se arrancan y su red vuelve a la cola. Hay un límite de
   arranques por conexión y por placa, para que no gire en círculos.
6. Segunda pasada: lo que siguió sin entrar se intenta con la grilla al doble de fina.
7. Redes críticas (criticas.py): pares diferenciales, cristal, realimentación, antena y rieles de mucha corriente
   quedan para vos, salvo que pidas incluirlas. Los rieles con corriente declarada usan el ancho de IPC-2221.
8. Cada ruta se verifica con la geometría real antes de aceptarla. Si no pasa, queda en el ratsnest.
"""
import fnmatch
import math
import time
from collections import Counter, deque
from dataclasses import dataclass, field

from core.ruteo import grilla as grilla_mod
from core.ruteo import verificar
from core.ruteo.busqueda import Costos, buscar
from core.ruteo.geometria import Capsula
from core.ruteo.modelo import Conexion, Item, _arbol_minimo, conectividad

PASO = 0.1           # mm por celda
PASO_FINO = 0.05     # segunda pasada, solo para lo que no entró
ESCAPE_MAX = 2.5     # mm: largo máximo del tramo recto para salir de un pad encerrado
ARRANQUES_POR_CONEXION = 2


@dataclass
class Resultado:
    nuevos: list = field(default_factory=list)       # Items (pista / via) agregados
    ruteadas: list = field(default_factory=list)     # Conexion de cada ruta que quedó
    fallidas: list = field(default_factory=list)     # (Conexion, motivo)
    no_tocadas: list = field(default_factory=list)   # redes que pediste no tocar
    criticas: list = field(default_factory=list)     # (red, motivo): críticas que quedan para vos
    pendientes_antes: int = 0
    pedidas: int = 0                                 # conexiones que había que rutear (sin las no tocadas)
    arrancadas: int = 0                              # rutas propias arrancadas y vueltas a hacer
    segundos: float = 0.0
    paso: float = PASO

    @property
    def pistas(self):
        return [n for n in self.nuevos if n.tipo == "pista"]

    @property
    def vias(self):
        return [n for n in self.nuevos if n.tipo == "via"]

    def resumen(self) -> str:
        largo = sum(math.dist(n.forma.a, n.forma.b) for n in self.pistas)
        hechas = self.pedidas - len(self.fallidas)
        lineas = [f"Faltaban {self.pendientes_antes} conexiones. Ruteé {hechas} de {self.pedidas}: "
                  f"{len(self.pistas)} pistas ({largo:.0f} mm) y {len(self.vias)} vías, en {self.segundos:.1f} s."]
        if self.arrancadas:
            lineas.append(f"Arranqué y volví a hacer {self.arrancadas} rutas mías para hacer lugar (las tuyas no).")
        if self.criticas:
            lineas.append(f"Dejé {len(self.criticas)} redes críticas para que las rutees vos: "
                          + ", ".join(f"{r.split('/')[-1]} ({m})" for r, m in self.criticas[:8])
                          + (" …" if len(self.criticas) > 8 else "") + ". Con --incluir-criticas las ruteo igual.")
        if self.no_tocadas:
            lineas.append(f"No toqué {len(self.no_tocadas)} redes, como pediste: " + ", ".join(self.no_tocadas[:10])
                          + (" …" if len(self.no_tocadas) > 10 else ""))
        if self.fallidas:
            lineas.append(f"Quedan {len(self.fallidas)} en el ratsnest para rutear a mano:")
            for c, motivo in self.fallidas[:15]:
                lineas.append(f"  - {c.red}: ({c.desde[0]:.2f}, {c.desde[1]:.2f}) → ({c.hasta[0]:.2f}, "
                              f"{c.hasta[1]:.2f}) mm — {motivo}")
            if len(self.fallidas) > 15:
                lineas.append(f"  … y {len(self.fallidas) - 15} más")
        return "\n".join(lineas)


@dataclass
class _Ruta:
    red: str
    items: list
    conexion: Conexion


def _coincide(red: str, patrones) -> bool:
    corto = red.split("/")[-1]
    return any(fnmatch.fnmatchcase(red, p) or fnmatch.fnmatchcase(corto, p) for p in patrones)


def conexiones_de_red(placa, red):
    """Lo que falta en una red: [(Conexion, items del grupo a, items del grupo b, clave)]. La clave identifica el
    par de grupos por sus pads (los pads no cambian aunque se arranquen rutas)."""
    items = [it for it in placa.items if it.red == red]
    grupos = conectividad(items).get(red, [])
    con_pads = []
    for g in grupos:
        refs = sorted(items[i].ref for i in g if items[i].tipo == "pad")
        if refs:
            con_pads.append(([items[i] for i in g], refs[0]))
    if len(con_pads) < 2:
        return []
    anclas = [[p for it in g for p in it.puntos] for g, _ in con_pads]
    out = []
    for a, b, pa, pb in _arbol_minimo(anclas):
        (ga, ka), (gb, kb) = con_pads[a], con_pads[b]
        out.append((Conexion(red, a, b, pa, pb), ga, gb, frozenset((ka, kb))))
    return out


class _Ruteador:
    def __init__(self, placa, capas, paso, costos, anchos=None):
        self.placa = placa
        self.anchos = anchos or {}
        self.capas = capas
        self.paso = paso
        self.costos = costos or Costos()
        self.grillas = {}
        self.indice = verificar.Indice(placa.items)
        self.sep = placa.reglas.separacion_maxima
        self.nuevos = {}       # id(item) → id de ruta
        self.rutas = {}        # id de ruta → _Ruta
        self._proxima = 1

    def perfil(self, red):
        c = self.placa.reglas.clase(red)
        return grilla_mod.Perfil(max(c.ancho, self.anchos.get(red, 0.0)), c.via, c.taladro, c.separacion)

    def grilla(self, red):
        p = self.perfil(red)
        clave = (p.ancho, p.via, p.separacion, self.paso)
        if clave not in self.grillas:
            self.grillas[clave] = grilla_mod.armar(self.placa, self.capas, p, self.paso, frozenset(self.nuevos))
        return self.grillas[clave]

    # --- extremos de una ruta ---------------------------------------------------------------------------------------
    def _salidas_de_pad(self, g, it, k, red_id, red):
        """Celdas libres para entrar o salir de un pad: adentro del pad, o al final de un tramo recto que sale de su
        centro (verificado con la geometría exacta). Devuelve {estado: tramo previo o None}."""
        centro = it.puntos[0]
        out = {}
        for i in grilla_mod.celdas_de(g, it.forma, k, red_id, solo_centro=centro):
            out[(k, i)] = None
        if out:
            return out
        for i in grilla_mod.celdas_de(g, it.forma, k, red_id):
            out[(k, i)] = None
        if out:
            return out
        ancho = g.perfil.ancho
        for ang in range(0, 360, 45):
            dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            dpaso = g.paso / 2
            d = dpaso
            while d <= ESCAPE_MAX:
                x, y = centro[0] + dx * d, centro[1] + dy * d
                ix, iy = g.celda(x, y)
                if not (0 <= ix < g.ancho and 0 <= iy < g.alto):
                    break
                i = iy * g.ancho + ix
                if g.libre(k, i, red_id):
                    fin = g.centro(ix, iy)
                    tramo = Item("pista", red, frozenset([self.capas[k]]), Capsula(centro, fin, ancho / 2),
                                 ancho=ancho, puntos=(centro, fin))
                    if not verificar.problemas([tramo], self.placa, self.indice):
                        out[(k, i)] = tramo
                    break
                d += dpaso
        return out

    def extremos(self, g, items, red, red_id, con_rellenos):
        """Estados de la grilla que pertenecen a un grupo. Devuelve (estados {estado: tramo}, rellenos por capa)."""
        estados, rellenos = {}, {}
        for it in items:
            for k, capa in enumerate(self.capas):
                if capa not in it.capas:
                    continue
                if it.tipo == "pad":
                    estados.update(self._salidas_de_pad(g, it, k, red_id, red))
                elif it.tipo in ("pista", "arco", "via"):
                    for i in grilla_mod.celdas_de(g, it.forma, k, red_id):
                        estados.setdefault((k, i), None)
                elif it.tipo == "relleno" and con_rellenos:
                    rellenos.setdefault(k, []).append(it.forma)
        return estados, rellenos

    # --- una conexión ------------------------------------------------------------------------------------------------
    def _buscar(self, red, items_a, items_b, blando):
        g = self.grilla(red)
        red_id = g.id_red(red)
        inicio, _ = self.extremos(g, items_a, red, red_id, False)
        destino, rell_b = self.extremos(g, items_b, red, red_id, True)
        if not inicio or (not destino and not rell_b):
            return None, "no encontré por dónde salir de un pad (todo alrededor está ocupado)"
        W = g.ancho
        xs = [i % W for _, i in destino]
        ys = [i // W for _, i in destino]
        for polis in rell_b.values():
            for p in polis:
                (ax, ay), (bx, by) = g.celda(p.caja[0], p.caja[1]), g.celda(p.caja[2], p.caja[3])
                xs += [ax, bx]
                ys += [ay, by]
        caja_dest = (min(xs), min(ys), max(xs), max(ys))
        xs_i = [i % W for _, i in inicio]
        ys_i = [i // W for _, i in inicio]
        todas_x, todas_y = xs_i + [i % W for _, i in destino], ys_i + [i // W for _, i in destino]
        if not destino:  # solo relleno: la ventana alrededor del inicio
            todas_x += [max(caja_dest[0], min(xs_i)), min(caja_dest[2], max(xs_i))]
            todas_y += [max(caja_dest[1], min(ys_i)), min(caja_dest[3], max(ys_i))]
        span = max(max(todas_x) - min(todas_x), max(todas_y) - min(todas_y))
        margen = int(max(3.0 / g.paso, span * 0.3))
        ventana = (max(0, min(todas_x) - margen), max(0, min(todas_y) - margen),
                   min(g.ancho - 1, max(todas_x) + margen), min(g.alto - 1, max(todas_y) + margen))
        orden = sorted(inicio)  # el mismo orden en Python y en Rust
        camino = buscar(g, red_id, orden, set(destino), rell_b, caja_dest, ventana, self.costos, blando)
        if camino is None and not blando and ventana != (0, 0, g.ancho - 1, g.alto - 1):
            camino = buscar(g, red_id, orden, set(destino), rell_b, caja_dest, None, self.costos, blando)
        if camino is None:
            return None, "no hay lugar libre (habría que mover algo o rutear a mano)"
        return self._a_items(g, red, camino, inicio.get(camino[0]), destino.get(camino[-1])), ""

    def conectar(self, red, items_a, items_b, permitir_arrancar):
        """Devuelve (items nuevos, rutas arrancadas, motivo). items None si no se pudo."""
        nuevos, motivo = self._buscar(red, items_a, items_b, False)
        if nuevos is not None:
            malos = verificar.problemas(nuevos, self.placa, self.indice)
            if not malos:
                return nuevos, [], ""
            motivo = f"la ruta no pasó la verificación ({malos[0]})"
        if not permitir_arrancar or not self.rutas:
            return None, [], motivo
        blandos, _ = self._buscar(red, items_a, items_b, True)
        if blandos is None:
            return None, [], motivo
        malos = verificar.problemas(blandos, self.placa, self.indice)
        estorban = {self.nuevos.get(id(p.otro)) for p in malos}
        if not malos or None in estorban:  # choca con algo tuyo (o con el borde): no se arranca nada
            return None, [], motivo
        arrancadas = [self.rutas[rid] for rid in estorban]
        for rid in estorban:
            self.arrancar(rid)
        malos = verificar.problemas(blandos, self.placa, self.indice)
        if malos:  # no debería pasar; se devuelve lo arrancado igual: sus redes vuelven a la cola
            return None, arrancadas, f"la ruta no pasó la verificación ({malos[0]})"
        return blandos, arrancadas, ""

    def _a_items(self, g, red, camino, tramo_ini, tramo_fin):
        """Camino de celdas → pistas (tramos rectos unidos) y vías."""
        p = g.perfil
        W = g.ancho
        nuevos = []
        if tramo_ini is not None:
            nuevos.append(tramo_ini)
        tramos = []  # (capa_k, [celdas])
        for k, i in camino:
            if tramos and tramos[-1][0] == k:
                tramos[-1][1].append(i)
            else:
                if tramos:
                    x, y = g.centro(i % W, i // W)
                    nuevos.append(Item("via", red, frozenset(self.placa.capas), Capsula((x, y), (x, y), p.via / 2),
                                       ancho=p.via, taladro=p.taladro, ref="vía nueva", puntos=((x, y),)))
                tramos.append((k, [i]))
        for k, celdas in tramos:
            puntos = _simplificar([g.centro(i % W, i // W) for i in celdas])
            for a, b in zip(puntos, puntos[1:]):
                nuevos.append(Item("pista", red, frozenset([self.capas[k]]), Capsula(a, b, p.ancho / 2),
                                   ancho=p.ancho, puntos=(a, b)))
        if tramo_fin is not None:
            nuevos.append(tramo_fin)
        return nuevos

    def aceptar(self, red, nuevos, conexion):
        rid = self._proxima
        self._proxima += 1
        self.rutas[rid] = _Ruta(red, nuevos, conexion)
        for n in nuevos:
            self.placa.items.append(n)
            self.indice.agregar(n)
            self.nuevos[id(n)] = rid
            for g in self.grillas.values():
                grilla_mod.agregar_nuevo(g, n)

    def arrancar(self, rid):
        ruta = self.rutas.pop(rid)
        fuera = {id(n) for n in ruta.items}
        self.placa.items = [it for it in self.placa.items if id(it) not in fuera]
        for n in ruta.items:
            self.indice.quitar(n)
            self.nuevos.pop(id(n), None)
        cajas = [n.forma.caja for n in ruta.items]
        caja = (min(c[0] for c in cajas), min(c[1] for c in cajas), max(c[2] for c in cajas), max(c[3] for c in cajas))
        vivos = [it for it in self.placa.items if id(it) in self.nuevos]
        for g in self.grillas.values():
            g.rehacer_zona(caja, vivos, self.sep)


def _simplificar(puntos):
    """Junta los pasos que siguen la misma dirección en un solo tramo."""
    if len(puntos) < 3:
        return list(puntos)
    out = [puntos[0]]
    for prev, act, sig in zip(puntos, puntos[1:], puntos[2:]):
        d1 = (round(act[0] - prev[0], 6), round(act[1] - prev[1], 6))
        d2 = (round(sig[0] - act[0], 6), round(sig[1] - act[1], 6))
        if d1 != d2:
            out.append(act)
    out.append(puntos[-1])
    return out


def rutear(placa, redes=None, no_tocar=(), capas=None, paso: float = PASO, costos: Costos | None = None,
           progreso=None, paso_fino: float | None = PASO_FINO, arrancar: bool = True, criticas: dict | None = None,
           anchos: dict | None = None, tiempo_max: float | None = None) -> Resultado:
    """Rutea lo que falta. redes: solo estas (patrones con * valen). no_tocar: estas nunca.
    criticas: {red: motivo} que quedan para vos (criticas.detectar). anchos: {red: mm} mínimo por red (IPC-2221).
    tiempo_max: segundos; al pasarlos no empieza redes nuevas y lo que falta queda en el ratsnest con ese motivo.
    paso_fino: segunda pasada para lo que no entró (None = sin segunda pasada). arrancar: permitir arrancar rutas
    propias para hacer lugar. Modifica placa.items (agrega lo nuevo); el archivo no se toca hasta
    escribir.escribir_copia()."""
    t0 = time.time()
    capas = [c for c in (capas or ["F.Cu", "B.Cu"]) if c in placa.capas]
    if not capas:
        raise ValueError("Ninguna de las capas pedidas existe en la placa")
    res = Resultado(paso=paso)
    pendientes = placa.ratsnest()
    res.pendientes_antes = len(pendientes)
    largo_red = Counter()
    criticas = criticas or {}
    for c in pendientes:
        if c.red in criticas:
            if all(c.red != r for r, _ in res.criticas):
                res.criticas.append((c.red, criticas[c.red]))
            continue
        if no_tocar and _coincide(c.red, no_tocar):
            if c.red not in res.no_tocadas:
                res.no_tocadas.append(c.red)
            continue
        if redes and not _coincide(c.red, redes):
            continue
        largo_red[c.red] += c.largo
        res.pedidas += 1
    pedidas = set(largo_red)
    r = _Ruteador(placa, capas, paso, costos, anchos)
    fallas = {}                       # (red, clave) → motivo
    intentos_blandos = Counter()      # (red, clave) → veces que arrancó algo
    tope_arranques = max(20, 2 * res.pedidas)
    hechas = [0]
    cola, en_cola = deque(), set()

    def procesar(red):
        bloqueadas = set()
        while True:
            pendientes_red = [x for x in conexiones_de_red(placa, red) if x[3] not in bloqueadas]
            if not pendientes_red:
                return
            c, items_a, items_b, clave = min(pendientes_red, key=lambda x: x[0].largo)
            hechas[0] += 1
            if progreso:
                progreso(hechas[0], res.pedidas, c)
            if any(it.tipo == "relleno" for it in items_a) and not any(it.tipo == "relleno" for it in items_b):
                items_a, items_b = items_b, items_a
            permitir = arrancar and res.arrancadas < tope_arranques and \
                intentos_blandos[(red, clave)] < ARRANQUES_POR_CONEXION
            nuevos, arrancadas, motivo = r.conectar(red, items_a, items_b, permitir)
            if arrancadas:
                intentos_blandos[(red, clave)] += 1
                res.arrancadas += len(arrancadas)
                for ruta in arrancadas:
                    if ruta.red not in en_cola and ruta.red != red:
                        cola.append(ruta.red)
                        en_cola.add(ruta.red)
            if nuevos is None:
                bloqueadas.add(clave)
                fallas[(red, clave)] = motivo
                continue
            fallas.pop((red, clave), None)
            r.aceptar(red, nuevos, c)

    def vaciar(redes_):
        cola.extend(redes_)
        en_cola.update(redes_)
        while cola:
            if tiempo_max is not None and time.time() - t0 > tiempo_max:
                for red in cola:
                    for _, _, _, clave in conexiones_de_red(placa, red):
                        fallas.setdefault((red, clave), f"se terminó el tiempo ({tiempo_max:g} s)")
                cola.clear()
                en_cola.clear()
                return
            red = cola.popleft()
            en_cola.discard(red)
            procesar(red)

    vaciar(sorted(pedidas, key=lambda red: (largo_red[red], red)))
    # segunda pasada con la grilla más fina, solo para las redes que quedaron incompletas
    if paso_fino and paso_fino < paso and (tiempo_max is None or time.time() - t0 < tiempo_max):
        faltan = sorted(red for red in pedidas if conexiones_de_red(placa, red))
        if faltan:
            r.paso = paso_fino
            r.grillas = {}
            vaciar(faltan)

    for red in sorted(pedidas):
        for c, _, _, clave in conexiones_de_red(placa, red):
            res.fallidas.append((c, fallas.get((red, clave), "no hay lugar libre (habría que mover algo o rutear "
                                                             "a mano)")))
    vivos = set(r.nuevos)
    res.nuevos = [it for it in placa.items if id(it) in vivos]
    res.ruteadas = [ruta.conexion for ruta in r.rutas.values()]
    placa.invalidar()
    res.segundos = time.time() - t0
    return res
