"""Netlist desde el esquemático (.kicad_sch de KiCad 6 a 10) sin kicad-cli.

Lee el archivo como lo guarda KiCad (expresiones S) y arma las conexiones igual que el editor:
  - cables: se conectan por sus puntas; en el medio de un cable solo conectan un punto de unión o una etiqueta
    (un pin o la punta de otro cable apoyados en el medio NO, igual que en KiCad)
  - etiquetas locales (por hoja), globales y símbolos de alimentación (+3V3, GND: por nombre en todo el proyecto)
  - hojas jerárquicas: el pin de la hoja en la hoja madre ↔ la etiqueta jerárquica con el mismo nombre adentro;
    la misma hoja usada dos veces son dos copias distintas
  - pines de alimentación ocultos (librerías viejas): se conectan a la red con el nombre del pin
  - símbolos con varias unidades (U1A, U1B...) y rotados o espejados
  - buses: D[0..7] y grupos NOMBRE{A B C}, también entre hojas (miembros por posición o por nombre)
    y alias de buses (bus_alias) definidos en el esquemático
Todavía no: net ties. Devuelve el mismo Netlist que leer_netlist() y leer_pcb().
"""
import re
from pathlib import Path

from core.kicad import Netlist
from core.simbolos import _sexpr

_CAMPOS_MPN = ("mpn", "manufacturer part number", "mfr part", "part number", "lcsc")
_UNIDAD = re.compile(r"_(\d+)_(\d+)$")


def _h(nodo, nombre):
    return [x for x in nodo if isinstance(x, list) and x[:1] == [nombre]]


def _u(nodo, nombre, i=1, defecto=""):
    for x in _h(nodo, nombre):
        return x[i] if len(x) > i else defecto
    return defecto


def _at(nodo):
    a = next(iter(_h(nodo, "at")), None)
    if not a:
        return 0.0, 0.0, 0
    return float(a[1]), float(a[2]), int(float(a[3])) if len(a) > 3 else 0


def _k(x, y):  # coordenadas a una clave exacta (KiCad guarda en mm con 4 decimales)
    return round(x * 1000), round(y * 1000)


def _props(nodo):
    return {p[1]: p[2] for p in _h(nodo, "property") if len(p) > 2}


def _limpio(nombre: str) -> str:
    """KiCad guarda '/' como {slash} en los nombres de etiquetas."""
    return (nombre or "").replace("{slash}", "/")


def _oculto(pin):
    return "hide" in pin or any(isinstance(x, list) and x[:1] == ["hide"] and x[1:2] != ["no"] for x in pin)


# ---------------- librería embebida ----------------
def _simbolos_de_libreria(raiz) -> dict:
    """lib_id → {"power": bool, "unidades": {unidad: [(num, nombre, tipo, x, y, oculto, estilo)]}}"""
    out = {}
    for lib in _h(raiz, "lib_symbols"):
        for s in _h(lib, "symbol"):
            unidades = {}
            for sub in _h(s, "symbol"):
                m = _UNIDAD.search(sub[1])
                unidad, estilo = (int(m.group(1)), int(m.group(2))) if m else (0, 1)
                for p in _h(sub, "pin"):
                    tipo = p[1] if len(p) > 1 and isinstance(p[1], str) else ""
                    x, y, _ = _at(p)
                    unidades.setdefault(unidad, []).append(
                        (_u(p, "number"), _u(p, "name"), tipo, x, y, _oculto(p), estilo))
            out[s[1]] = {"power": bool(_h(s, "power")), "unidades": unidades, "extends": _u(s, "extends")}
    for lib_id, s in out.items():  # extends: hereda los pines del padre
        if s["extends"] and not s["unidades"]:
            padre = next((v for k, v in out.items() if k.split(":")[-1] == s["extends"]), None)
            if padre:
                s["unidades"] = padre["unidades"]
    return out


def _posicion_pin(px, py, sx, sy, rot, espejo):
    """Pin de la librería (Y para arriba) → punto en la hoja (Y para abajo), con rotación y espejo del símbolo."""
    x, y = px, -py
    rot = rot % 360
    for _ in range(rot // 90):  # rotación antihoraria en pantalla
        x, y = y, -x
    if espejo == "x":
        y = -y
    elif espejo == "y":
        x = -x
    return sx + x, sy + y


# ---------------- buses ----------------
_VECTOR = re.compile(r"^(.*?)\[(\d+)\.\.(\d+)\]$")
_GRUPO = re.compile(r"^([^{}]*[^{}~]|)\{(.+)\}$")  # '~{RESET}' es una barra encima, no un grupo


def miembros_de_bus(nombre: str, alias: dict | None = None) -> list[tuple[str, str]] | None:
    """'D[0..2]' → [('0','D0'),('1','D1'),('2','D2')] · 'USB{DP DM}' → [('DP','USB.DP'),('DM','USB.DM')].
    El primer valor es la clave para emparejar con otro bus (posición en un vector, nombre en un grupo)."""
    m = re.match(r"^(.*)~\{([^{}]*?)\[(\d+)\.\.(\d+)\]\}$", nombre)  # ~{BE[0..3]} → ~{BE0}..~{BE3}
    if m:
        a, b = int(m.group(3)), int(m.group(4))
        rango = range(a, b + 1) if a <= b else range(a, b - 1, -1)
        return [(str(i), f"{m.group(1)}~{{{m.group(2)}{n}}}") for i, n in enumerate(rango)]
    m = _VECTOR.match(nombre)
    if m:
        a, b = int(m.group(2)), int(m.group(3))
        rango = range(a, b + 1) if a <= b else range(a, b - 1, -1)
        return [(str(i), f"{m.group(1)}{n}") for i, n in enumerate(rango)]
    m = _GRUPO.match(nombre)
    if m:
        prefijo, out = m.group(1).strip(), []
        for parte in re.split(r"[\s,]+", m.group(2).strip()):
            if alias and parte in alias:  # PHY{ULPI}: ULPI es un alias con su lista de miembros
                sub = [(x, x) for a in alias[parte] for _, x in (miembros_de_bus(a, alias) or [(a, a)])]
            else:
                sub = miembros_de_bus(parte, alias) or [(parte, parte)]
            for _, nombre_m in sub:
                out.append((nombre_m, f"{prefijo}.{nombre_m}" if prefijo else nombre_m))
        return out
    return None


# ---------------- unión de nodos ----------------
class _Union:
    def __init__(self):
        self.padre = {}

    def raiz(self, a):
        self.padre.setdefault(a, a)
        while self.padre[a] != a:
            self.padre[a] = self.padre[self.padre[a]]
            a = self.padre[a]
        return a

    def unir(self, a, b):
        ra, rb = self.raiz(a), self.raiz(b)
        if ra != rb:
            self.padre[rb] = ra


def _sobre(p, a, b):
    """¿El punto p está sobre el segmento a-b (incluidas las puntas)?"""
    (x, y), (x1, y1), (x2, y2) = p, a, b
    if min(x1, x2) - 1 <= x <= max(x1, x2) + 1 and min(y1, y2) - 1 <= y <= max(y1, y2) + 1:
        return abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) <= max(abs(x2 - x1), abs(y2 - y1))
    return False


class _Lector:
    def __init__(self, raiz_archivo: Path):
        self.raiz_archivo = raiz_archivo
        self.u = _Union()
        self.cache = {}
        self.pines = []        # (nodo, ref, num, nombre, tipo)
        self.comps = {}
        self.libparts = {}
        self.nombres = {}      # nodo → [(prioridad, nombre)]
        self.instancias_v6 = {}
        self.alias = {}

    def arbol(self, ruta: Path):
        if ruta not in self.cache:
            arbol = _sexpr(ruta.read_text(encoding="utf-8", errors="replace"))
            self.cache[ruta] = arbol[0] if arbol and isinstance(arbol[0], list) else arbol
        return self.cache[ruta]

    def referencia(self, sim, camino: list, uuid_raiz: str) -> tuple[str, int]:
        unidad = int(float(_u(sim, "unit", 1, "1") or 1))
        uuid = _u(sim, "uuid")
        buscado = ["/" + "/".join([uuid_raiz, *camino]), "/" + "/".join(camino) if camino else "/"]
        for inst in _h(sim, "instances"):
            for proy in _h(inst, "project"):
                for p in _h(proy, "path"):
                    if p[1].rstrip("/") in [b.rstrip("/") for b in buscado] or (p[1] == "/" + uuid_raiz and not camino):
                        return _u(p, "reference") or _props(sim).get("Reference", "?"), int(float(_u(p, "unit", 1, unidad)))
        v6 = self.instancias_v6.get("/" + "/".join([*camino, uuid]))
        if v6:
            return v6
        return _props(sim).get("Reference", "?"), unidad

    def hoja(self, ruta: Path, camino: list, nombre_hoja: str, uuid_raiz: str, profundidad=0):
        if profundidad > 20 or not ruta.exists():
            return
        raiz = self.arbol(ruta)
        inst = "/".join([uuid_raiz, *camino])  # único aunque la misma hoja se use dos veces
        libs = _simbolos_de_libreria(raiz)
        puntos = {}        # clave de coordenada → nodo
        conectores = set()  # lo que conecta en el MEDIO de un cable: puntos de unión y etiquetas (pines no)
        def nodo(x, y, conector=False):
            k = _k(x, y)
            if conector:
                conectores.add(k)
            return puntos.setdefault(k, ("p", inst, k))

        cables = [[(float(xy[1]), float(xy[2])) for xy in _h(next(iter(_h(w, "pts")), []), "xy")]
                  for w in _h(raiz, "wire")]
        for c in cables:
            if len(c) >= 2:
                self.u.unir(nodo(*c[0]), nodo(*c[-1]))
        for j in _h(raiz, "junction"):
            x, y, _ = _at(j)
            nodo(x, y, conector=True)

        prefijo = f"/{nombre_hoja}/" if nombre_hoja else "/"
        items_bus = []   # (clave de coordenada, [(clave_miembro, nodo_miembro)])
        for tipo, prioridad in (("label", 3), ("global_label", 1), ("hierarchical_label", 4)):
            for et in _h(raiz, tipo):
                x, y, _ = _at(et)
                n = nodo(x, y, conector=True)
                nombre = _limpio(et[1])
                if tipo == "label":
                    self.u.unir(n, ("L", inst, nombre))
                    self.nombres.setdefault(("L", inst, nombre), []).append((prioridad, prefijo + nombre))
                elif tipo == "global_label":  # también vale como local con el mismo nombre en su hoja
                    self.u.unir(n, ("G", nombre))
                    self.u.unir(("G", nombre), ("L", inst, nombre))
                    self.nombres.setdefault(("G", nombre), []).append((prioridad, nombre))
                else:  # una etiqueta jerárquica también vale como local con el mismo nombre en su hoja
                    self.u.unir(n, ("H", inst, nombre))
                    self.u.unir(("H", inst, nombre), ("L", inst, nombre))
                    self.nombres.setdefault(("H", inst, nombre), []).append((prioridad, prefijo + nombre))
                miembros = miembros_de_bus(nombre, self.alias)
                if miembros:
                    lista = []
                    for clave, completo in miembros:
                        local = ("L", inst, completo)
                        nodo_m = {"label": local, "global_label": ("G", completo),
                                  "hierarchical_label": ("H", inst, completo)}[tipo]
                        self.u.unir(nodo_m, local)
                        if tipo == "global_label":
                            self.nombres.setdefault(("G", completo), []).append((1, completo))
                        else:
                            self.nombres.setdefault(local, []).append((3, prefijo + completo))
                        lista.append((clave, nodo_m))
                    items_bus.append((_k(x, y), lista))

        for sim in _h(raiz, "symbol"):
            lib_id = _u(sim, "lib_id")
            lib = libs.get(lib_id) or libs.get(_u(sim, "lib_name")) or {"power": False, "unidades": {}}
            props = _props(sim)
            sx, sy, rot = _at(sim)
            espejo = _u(sim, "mirror")
            ref, unidad = self.referencia(sim, camino, uuid_raiz)
            estilo = int(float(_u(sim, "convert", 1, "1") or 1)) if _h(sim, "convert") else 1
            pins = [p for u_, lista in lib["unidades"].items() if u_ in (0, unidad)
                    for p in lista if p[6] in (0, estilo)]
            if lib["power"] or ref.startswith("#"):
                nombre_red = _limpio(props.get("Value", ""))
                if ref.startswith("#FLG") or nombre_red.upper() == "PWR_FLAG":
                    continue  # la bandera de alimentación no es una red
                for num, nombre, tipo, px, py, oculto, _ in pins:
                    n = nodo(*_posicion_pin(px, py, sx, sy, rot, espejo))
                    if lib["power"] and nombre_red:
                        self.u.unir(n, ("G", nombre_red))
                        self.u.unir(("G", nombre_red), ("L", inst, nombre_red))  # una etiqueta local GND en la hoja: la misma red
                        self.nombres.setdefault(("G", nombre_red), []).append((0, nombre_red))
                continue
            campos = {k.lower(): v for k, v in props.items()}
            parte = lib_id.split(":", 1)
            self.comps.setdefault(ref, {
                "value": props.get("Value", ""), "footprint": props.get("Footprint", ""),
                "mpn": next((campos[k] for k in _CAMPOS_MPN if campos.get(k)), ""),
                "lib": parte[0] if len(parte) > 1 else "", "part": parte[-1]})
            tabla = self.libparts.setdefault((self.comps[ref]["lib"], self.comps[ref]["part"]), {})
            for num, nombre, tipo, px, py, oculto, _ in pins:
                tabla.setdefault(num, (nombre if nombre != "~" else "", tipo))
                n = nodo(*_posicion_pin(px, py, sx, sy, rot, espejo))
                pin_nodo = ("pin", ref, num)
                self.u.unir(pin_nodo, n)
                if oculto and tipo == "power_in" and nombre:  # pin de alimentación oculto: red global por nombre
                    self.u.unir(pin_nodo, ("G", nombre))
                    self.nombres.setdefault(("G", nombre), []).append((2, nombre))
                self.pines.append((pin_nodo, ref, num, nombre if nombre != "~" else "", tipo))

        hijos = []
        for hoja in _h(raiz, "sheet"):
            props = _props(hoja)
            archivo = props.get("Sheetfile") or props.get("Sheet file", "")
            nombre = props.get("Sheetname") or props.get("Sheet name", "")
            uuid = _u(hoja, "uuid")
            sub = "/".join([uuid_raiz, *camino, uuid])
            for p in _h(hoja, "pin"):
                x, y, _ = _at(p)
                nombre_pin = _limpio(p[1])
                self.u.unir(nodo(x, y), ("H", sub, nombre_pin))
                miembros = miembros_de_bus(nombre_pin, self.alias)
                if miembros:
                    items_bus.append((_k(x, y), [(clave, ("H", sub, completo)) for clave, completo in miembros]))
            hijos.append((ruta.parent / archivo, [*camino, uuid], f"{nombre_hoja}/{nombre}".strip("/")))

        # puntas de cables, pines y etiquetas sobre el medio de un cable
        por_x, por_y, otros = {}, {}, []
        for k in conectores:  # la punta de un cable sobre el medio de otro NO conecta sin un punto de unión
            por_x.setdefault(k[0], []).append(k)
            por_y.setdefault(k[1], []).append(k)
        for c in cables:
            for a, b in zip(c, c[1:]):
                ka, kb = _k(*a), _k(*b)
                if ka[0] == kb[0]:
                    cand = [k for k in por_x.get(ka[0], []) if min(ka[1], kb[1]) <= k[1] <= max(ka[1], kb[1])]
                elif ka[1] == kb[1]:
                    cand = [k for k in por_y.get(ka[1], []) if min(ka[0], kb[0]) <= k[0] <= max(ka[0], kb[0])]
                else:
                    cand = [k for k in conectores if _sobre(k, ka, kb)]
                for k in cand:
                    self.u.unir(puntos[ka], puntos[k])

        self._buses(raiz, inst, items_bus)
        for archivo, sub, nombre in hijos:
            self.hoja(archivo, sub, nombre, uuid_raiz, profundidad + 1)

    def _buses(self, raiz, inst, items):
        """Une los miembros de buses conectados en esta hoja: por posición (vectores) o por nombre (grupos)."""
        if not items:
            return
        tramos = [[_k(float(xy[1]), float(xy[2])) for xy in _h(next(iter(_h(b, "pts")), []), "xy")]
                  for b in _h(raiz, "bus")]
        ub = _Union()
        claves = [k for k, _ in items]
        for t in tramos:
            if len(t) < 2:
                continue
            ub.unir(t[0], t[-1])
            for k in claves:
                if any(_sobre(k, a, b) for a, b in zip(t, t[1:])):
                    ub.unir(t[0], k)
        grupos = {}
        for k, lista in items:
            grupos.setdefault(ub.raiz(k), []).append(lista)
        for listas in grupos.values():
            for otra in listas[1:]:
                por_clave = dict(otra)
                vector = all(c.isdigit() for c, _ in listas[0]) and all(c.isdigit() for c, _ in otra)
                for i, (clave, nodo_m) in enumerate(listas[0]):
                    pareja = otra[i][1] if vector and i < len(otra) else por_clave.get(clave)
                    if pareja is not None:
                        self.u.unir(nodo_m, pareja)

    def leer(self) -> Netlist:
        raiz = self.arbol(self.raiz_archivo)
        uuid_raiz = _u(raiz, "uuid")
        for archivo in self.raiz_archivo.parent.glob("*.kicad_sch"):  # alias de buses: valen en todo el proyecto
            try:
                for a in _h(self.arbol(archivo), "bus_alias"):
                    miembros = next(iter(_h(a, "members")), [])
                    self.alias[a[1]] = [_limpio(m) for m in miembros[1:]]
            except Exception:
                pass
        for si in _h(raiz, "symbol_instances"):  # KiCad 6
            for p in _h(si, "path"):
                self.instancias_v6[p[1]] = (_u(p, "reference"), int(float(_u(p, "unit", 1, "1") or 1)))
        raices = [(self.raiz_archivo, "", uuid_raiz)]
        pro = self.raiz_archivo.with_suffix(".kicad_pro")
        try:  # KiCad 10: un proyecto puede tener varias hojas de primer nivel (listadas en el .kicad_pro)
            import json
            tops = json.loads(pro.read_text(encoding="utf-8")).get("schematic", {}).get("top_level_sheets") or []
            if len(tops) > 1:
                raices = [(self.raiz_archivo.parent / t["filename"], t.get("name", ""), t.get("uuid", ""))
                          for t in tops if t.get("filename")]
        except (OSError, ValueError, AttributeError):
            pass
        for archivo, nombre, uuid in raices:
            self.hoja(archivo, [], nombre, uuid or _u(self.arbol(archivo), "uuid"))

        grupos = {}
        for clave in list(self.u.padre):
            grupos.setdefault(self.u.raiz(clave), []).append(clave)
        redes = {}
        vistos = set()
        for pin_nodo, ref, num, nombre, tipo in self.pines:
            if (ref, num) in vistos:
                continue
            vistos.add((ref, num))
            grupo = grupos.get(self.u.raiz(pin_nodo), [pin_nodo])
            candidatos = sorted((pr, len(nm), nm) for g in grupo for pr, nm in self.nombres.get(g, []))
            pines_grupo = sorted({(n[1], n[2]) for n in grupo if n[0] == "pin"})
            if candidatos:
                red = candidatos[0][2]
            elif len(pines_grupo) <= 1:
                red = f"unconnected-({ref}-{nombre or num}-Pad{num})"
            else:
                r0, p0 = pines_grupo[0]
                red = f"Net-({r0}-Pad{p0})"
            redes.setdefault(red, []).append((ref, num, nombre))
        return Netlist(self.comps, redes, self.libparts)


def leer_esquematico(ruta: Path) -> Netlist:
    """Netlist del esquemático raíz (con todas sus hojas), sin kicad-cli."""
    return _Lector(Path(ruta)).leer()
