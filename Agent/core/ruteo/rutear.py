"""El autorruteador (capítulo 9.2): rutea las líneas del ratsnest que faltan, sin tocar lo que ya está.

    from core.ruteo import modelo, rutear
    placa = modelo.leer("placa.kicad_pcb")
    r = rutear.rutear(placa, no_tocar=["USB_D*"])
    print(r.resumen())
    escribir.escribir_copia(placa, r.nuevos)

Cómo:
1. El ratsnest dice qué grupos de cada red faltan unir (árbol mínimo, como KiCad).
2. Redes cortas primero; dentro de cada red, las conexiones cortas primero.
3. Cada conexión es un A* desde un grupo hasta el otro. El destino es TODO el grupo (pads, pistas tuyas, lo que ya
   ruteó él de esa red y el relleno de su zona), así una red de varios pines crece como un árbol.
4. Salida de pads finos: si el centro del pad está encerrado por los vecinos (QFN, TSSOP), se busca un tramo recto que
   salga del pad y se verifica con la geometría exacta.
5. Cada ruta se verifica con la geometría real antes de aceptarla. Si no pasa, queda en el ratsnest.
"""
import fnmatch
import math
import time
from dataclasses import dataclass, field

from core.ruteo import grilla as grilla_mod
from core.ruteo import verificar
from core.ruteo.busqueda import Costos, buscar
from core.ruteo.geometria import Capsula
from core.ruteo.modelo import Item

PASO = 0.1           # mm por celda
ESCAPE_MAX = 2.5     # mm: largo máximo del tramo recto para salir de un pad encerrado


@dataclass
class Resultado:
    nuevos: list = field(default_factory=list)       # Items (pista / via) agregados
    ruteadas: list = field(default_factory=list)     # Conexion
    fallidas: list = field(default_factory=list)     # (Conexion, motivo)
    no_tocadas: list = field(default_factory=list)   # redes que pediste no tocar
    pendientes_antes: int = 0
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
        pedidas = len(self.ruteadas) + len(self.fallidas)
        lineas = [f"Faltaban {self.pendientes_antes} conexiones. Ruteé {len(self.ruteadas)} de {pedidas}: "
                  f"{len(self.pistas)} pistas ({largo:.0f} mm) y {len(self.vias)} vías, en {self.segundos:.1f} s."]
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


def _coincide(red: str, patrones) -> bool:
    corto = red.split("/")[-1]
    return any(fnmatch.fnmatchcase(red, p) or fnmatch.fnmatchcase(corto, p) for p in patrones)


class _Ruteador:
    def __init__(self, placa, capas, paso, costos):
        self.placa = placa
        self.capas = capas
        self.paso = paso
        self.costos = costos or Costos()
        self.grillas = {}
        self.indice = verificar.Indice(placa.items)
        self.sep = placa.reglas.separacion_maxima

    def perfil(self, red):
        c = self.placa.reglas.clase(red)
        return grilla_mod.Perfil(c.ancho, c.via, c.taladro, c.separacion)

    def grilla(self, red):
        p = self.perfil(red)
        clave = (p.ancho, p.via)
        if clave not in self.grillas:
            self.grillas[clave] = grilla_mod.armar(self.placa, self.capas, p, self.paso)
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
    def conectar(self, red, items_a, items_b):
        g = self.grilla(red)
        red_id = g.id_red(red)
        inicio, rell_a = self.extremos(g, items_a, red, red_id, False)
        destino, rell_b = self.extremos(g, items_b, red, red_id, True)
        if not inicio or (not destino and not rell_b):
            return None, "no encontré por dónde salir de un pad (todo alrededor está ocupado)"
        W = g.ancho
        objetivos = set(destino)
        cache_relleno = {}

        def es_destino(k, i):
            if (k, i) in objetivos:
                return True
            polis = rell_b.get(k)
            if not polis:
                return False
            clave = (k, i)
            if clave not in cache_relleno:
                x, y = g.centro(i % W, i // W)
                cache_relleno[clave] = any(p.contiene(x, y) for p in polis)
            return cache_relleno[clave]

        xs = [i % W for _, i in destino] or []
        ys = [i // W for _, i in destino] or []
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
        camino = buscar(g, red_id, set(inicio), es_destino, caja_dest, ventana, self.costos)
        if camino is None and ventana != (0, 0, g.ancho - 1, g.alto - 1):
            camino = buscar(g, red_id, set(inicio), es_destino, caja_dest, None, self.costos)
        if camino is None:
            return None, "no hay lugar libre (habría que mover algo o rutear a mano)"
        nuevos = self._a_items(g, red, camino, inicio.get(camino[0]), destino.get(camino[-1]))
        malos = verificar.problemas(nuevos, self.placa, self.indice)
        if malos:
            return None, f"la ruta no pasó la verificación ({malos[0]})"
        return nuevos, ""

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

    def aceptar(self, nuevos):
        for n in nuevos:
            self.placa.items.append(n)
            self.indice.agregar(n)
            for g in self.grillas.values():
                grilla_mod.agregar_nuevo(g, n, self.sep)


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
           progreso=None) -> Resultado:
    """Rutea lo que falta. redes: solo estas (patrones con * valen). no_tocar: estas nunca.
    Modifica placa.items (agrega lo nuevo); el archivo no se toca hasta escribir.escribir_copia()."""
    t0 = time.time()
    capas = [c for c in (capas or ["F.Cu", "B.Cu"]) if c in placa.capas]
    if not capas:
        raise ValueError("Ninguna de las capas pedidas existe en la placa")
    res = Resultado(paso=paso)
    pendientes = placa.ratsnest()
    res.pendientes_antes = len(pendientes)
    grupos = placa.grupos()
    por_red = {}
    for c in pendientes:
        if no_tocar and _coincide(c.red, no_tocar):
            if c.red not in res.no_tocadas:
                res.no_tocadas.append(c.red)
            continue
        if redes and not _coincide(c.red, redes):
            continue
        por_red.setdefault(c.red, []).append(c)
    r = _Ruteador(placa, capas, paso, costos)
    orden = sorted(por_red, key=lambda red: (sum(c.largo for c in por_red[red]), red))
    total = sum(len(v) for v in por_red.values())
    hechas = 0
    for red in orden:
        # componentes de esta red: id del grupo (su menor índice) → índices de items
        comp = {min(g): list(g) for g in grupos.get(red, [])}
        padre = {k: k for k in comp}

        def raiz(k):
            while padre[k] != k:
                padre[k] = padre[padre[k]]
                k = padre[k]
            return k
        for c in sorted(por_red[red], key=lambda c: c.largo):
            hechas += 1
            if progreso:
                progreso(hechas, total, c)
            a, b = raiz(c.grupo_a), raiz(c.grupo_b)
            if a == b:
                continue
            items_a = [placa.items[i] for i in comp[a]]
            items_b = [placa.items[i] for i in comp[b]]
            if any(it.tipo == "relleno" for it in items_a) and not any(it.tipo == "relleno" for it in items_b):
                items_a, items_b = items_b, items_a
            nuevos, motivo = r.conectar(red, items_a, items_b)
            if nuevos is None:
                res.fallidas.append((c, motivo))
                continue
            primero = len(placa.items)
            r.aceptar(nuevos)
            res.nuevos += nuevos
            res.ruteadas.append(c)
            padre[a] = b
            comp[b] = comp[b] + comp.pop(a) + list(range(primero, len(placa.items)))
    placa.invalidar()
    res.segundos = time.time() - t0
    return res
