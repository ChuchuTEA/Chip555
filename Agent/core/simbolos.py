"""Pinouts sin IA: símbolos de librerías de KiCad (las oficiales que trae cualquier instalación, o las tuyas).

Lee .kicad_sym (KiCad 6+) y .lib (KiCad 5). Sirve para dos cosas:
  1) pinout exacto de un chip sin pasar por el modelo (card_desde_simbolo)
  2) comparar el símbolo de TU librería contra el oficial, pin por pin (comparar)
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

_TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


def _sexpr(texto: str):
    pila, actual = [], []
    for t in _TOKEN.findall(texto):
        if t == "(":
            pila.append(actual)
            actual = []
        elif t == ")":
            hecho, actual = actual, pila.pop()
            actual.append(hecho)
        else:
            actual.append(t[1:-1].replace('\\"', '"') if t.startswith('"') else t)
    return actual


@dataclass
class Simbolo:
    nombre: str
    libreria: str
    pines: dict = field(default_factory=dict)   # número → (nombre, tipo eléctrico)
    props: dict = field(default_factory=dict)
    extends: str = ""
    alias: list = field(default_factory=list)


def _pines_de(nodo, pines):
    for hijo in nodo:
        if not isinstance(hijo, list) or not hijo:
            continue
        if hijo[0] == "pin":
            nombre = next((h[1] for h in hijo if isinstance(h, list) and h[:1] == ["name"]), "")
            numero = next((h[1] for h in hijo if isinstance(h, list) and h[:1] == ["number"]), "")
            tipo = hijo[1] if len(hijo) > 1 and isinstance(hijo[1], str) else ""
            if numero:
                pines.setdefault(numero, (nombre, tipo))
        elif hijo[0] == "symbol":
            _pines_de(hijo, pines)


def leer_kicad_sym(ruta: Path) -> dict[str, Simbolo]:
    arbol = _sexpr(Path(ruta).read_text(encoding="utf-8", errors="replace"))
    raiz = arbol[0] if arbol and isinstance(arbol[0], list) else arbol
    ruta = Path(ruta)
    lib = ruta.parent.stem if ruta.parent.suffix == ".kicad_symdir" else ruta.stem  # KiCad 10: 1 archivo por símbolo
    out = {}
    for nodo in raiz:
        if not (isinstance(nodo, list) and nodo[:1] == ["symbol"] and len(nodo) > 1):
            continue
        s = Simbolo(nodo[1], lib)
        for h in nodo[2:]:
            if isinstance(h, list) and h[:1] == ["property"] and len(h) > 2:
                s.props[h[1]] = h[2]
            elif isinstance(h, list) and h[:1] == ["extends"]:
                s.extends = h[1]
        _pines_de(nodo, s.pines)
        out[s.nombre] = s
    return out


def leer_lib(ruta: Path) -> dict[str, Simbolo]:
    """Formato viejo de KiCad 5: DEF nombre ... / ALIAS ... / X nombre número ... tipo / ENDDEF."""
    lib, out, s = Path(ruta).stem, {}, None
    for linea in Path(ruta).read_text(encoding="utf-8", errors="replace").splitlines():
        p = linea.split()
        if not p:
            continue
        if p[0] == "DEF":
            s = Simbolo(p[1].lstrip("~"), lib)
        elif s is None:
            continue
        elif p[0] == "ALIAS":
            s.alias += p[1:]
        elif p[0] == "F2" and len(p) > 1:
            s.props["Footprint"] = p[1].strip('"')
        elif p[0] == "F3" and len(p) > 1:
            s.props["Datasheet"] = p[1].strip('"')
        elif p[0] == "X" and len(p) >= 12:
            tipos = {"I": "input", "O": "output", "B": "bidirectional", "T": "tri_state", "P": "passive",
                     "U": "unspecified", "W": "power_in", "w": "power_out", "C": "open_collector",
                     "E": "open_emitter", "N": "no_connect"}
            s.pines.setdefault(p[2], (p[1].lstrip("~") if p[1] != "~" else "", tipos.get(p[11], p[11])))
        elif p[0] == "ENDDEF":
            out[s.nombre] = s
            for a in s.alias:
                out[a] = Simbolo(a, lib, s.pines, dict(s.props), alias=[s.nombre])
            s = None
    return out


def leer_libreria(ruta: Path) -> dict[str, Simbolo]:
    ruta = Path(ruta)
    simbolos = leer_kicad_sym(ruta) if ruta.suffix == ".kicad_sym" else leer_lib(ruta)
    for s in simbolos.values():  # derivados: heredan los pines del padre
        if s.extends and not s.pines and s.extends in simbolos:
            s.pines = simbolos[s.extends].pines
    return simbolos


# ---------------- dónde están las librerías oficiales ----------------
def _rutas_configuradas_en_kicad() -> list[Path]:
    """Las variables que KiCad guarda en Preferencias → Configurar rutas (kicad_common.json)."""
    import json
    out = []
    appdata = os.environ.get("APPDATA") or str(Path.home() / ".config")
    for cfg in Path(appdata, "kicad").glob("*/kicad_common.json"):
        try:
            vars_ = (json.loads(cfg.read_text(encoding="utf-8")).get("environment") or {}).get("vars") or {}
        except (OSError, ValueError):
            continue
        out += [Path(v) for k, v in vars_.items() if re.fullmatch(r"KICAD\d*_SYMBOL_DIR", k) and v]
    return out


def carpetas_oficiales() -> list[Path]:
    """Dónde están los símbolos oficiales: .env, configuración de KiCad, o junto a la instalación."""
    out = [Path(v) for k, v in os.environ.items() if re.fullmatch(r"KICAD\d*_SYMBOL_DIR", k) and v]
    out += _rutas_configuradas_en_kicad()
    try:
        from core.kicad import buscar_kicad_cli
        cli = buscar_kicad_cli()
        if cli:
            raiz = Path(cli).resolve().parent.parent
            out += [raiz / "share" / "kicad" / "symbols", raiz / "share" / "symbols", raiz / "symbols"]
    except ImportError:
        pass
    for base in [Path(os.environ.get(v, "")) / "KiCad" for v in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA")
                 if os.environ.get(v)] + [Path("/usr/share/kicad"), Path("/Applications/KiCad")]:
        try:
            out += sorted(base.glob("*/share/kicad/symbols"), reverse=True) + [base / "symbols"]
            out += sorted(base.glob("*.app/Contents/SharedSupport/symbols"))  # macOS: dentro de KiCad.app
        except OSError:
            pass

    def con_simbolos(p):
        try:
            return p.is_dir() and (any(p.glob("*.kicad_sym")) or any(p.glob("*.kicad_symdir")) or any(p.glob("*.lib")))
        except OSError:
            return False
    vistas, ok = set(), []
    for p in out:
        if con_simbolos(p) and str(p).lower() not in vistas:
            vistas.add(str(p).lower())
            ok.append(p)
    return ok[:1]  # una sola instalación: no mezclar versiones


def _patron(nombre: str) -> re.Pattern:
    """'STM32H743VITx' acepta 'STM32H743VIT6'; 'LM5060' acepta 'LM5060MM/NOPB'."""
    limpio = nombre.upper().replace("-", "")
    esc = "".join("[A-Z0-9]" if c == "X" and i >= 4 else re.escape(c) for i, c in enumerate(limpio))
    return re.compile(esc)


def _norm(mpn: str) -> str:
    return re.split(r"\s*[(\[]", mpn.strip().upper(), maxsplit=1)[0]


_NOMBRES_SYM = re.compile(r'^\s*\(symbol "([^"]+)"', re.M)  # las sub-unidades (_1_1) se filtran después
_NOMBRES_LIB = re.compile(r"^(?:DEF ~?(\S+)|ALIAS (.+)$)", re.M)


class Indice:
    """Primero solo los NOMBRES de cada librería (rápido); un archivo se parsea entero recién cuando hace falta."""

    def __init__(self, archivos):
        self.archivos = [Path(a) for a in archivos]
        self._candidatos = None  # [(nombre, patrón, archivo)]
        self._parseados: dict[Path, dict] = {}

    @classmethod
    def oficial(cls, carpetas=None):
        archivos = []
        for c in carpetas if carpetas is not None else carpetas_oficiales():
            archivos += sorted(Path(c).glob("*.kicad_sym")) + sorted(Path(c).glob("*.lib"))
            archivos += sorted(Path(c).glob("*.kicad_symdir"))  # KiCad 10: la librería es una carpeta
        return cls(archivos)

    def __len__(self):
        self._cargar_nombres()
        return len(self._candidatos)

    def _cargar_nombres(self):
        if self._candidatos is not None:
            return
        self._candidatos = []
        for a in self.archivos:
            if a.stem.lower() == "power":  # +3V3, GND...: símbolos virtuales, nunca el de una pieza (un LED "+3V3")
                continue
            if a.suffix == ".kicad_symdir":  # el nombre del archivo es el del símbolo: no hace falta abrirlo
                for f in a.glob("*.kicad_sym"):
                    if len(f.stem) >= 4:
                        self._candidatos.append((f.stem, _patron(f.stem), f))
                continue
            try:
                texto = a.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if a.suffix == ".kicad_sym":
                nombres = [n for n in _NOMBRES_SYM.findall(texto) if not re.search(r"_\d+_\d+$", n)]
            else:
                nombres = []
                for d, al in _NOMBRES_LIB.findall(texto):
                    nombres += [d] if d else al.split()
            for n in nombres:
                if len(n) >= 4:
                    self._candidatos.append((n, _patron(n), a))

    def _simbolo(self, archivo: Path, nombre: str) -> Simbolo | None:
        if archivo not in self._parseados:
            try:
                self._parseados[archivo] = leer_libreria(archivo)
            except Exception:
                self._parseados[archivo] = {}
        s = self._parseados[archivo].get(nombre)
        if s and s.extends and not s.pines and archivo.parent.suffix == ".kicad_symdir":
            padre = self._simbolo(archivo.parent / f"{s.extends}.kicad_sym", s.extends)  # el padre es otro archivo
            if padre:
                s.pines = padre.pines
        return s

    def buscar(self, mpn: str) -> Simbolo | None:
        """El símbolo cuyo nombre (con x como comodín) es el prefijo más largo del número de parte."""
        m = _norm(mpn).replace("-", "")
        if len(m) < 4:
            return None
        self._cargar_nombres()
        opciones = sorted(((len(n) + (100 if n.upper().replace("-", "") == m else 0), n, a)
                           for n, p, a in self._candidatos if n[:2].upper() == m[:2] and p.match(m)), reverse=True)
        for _, n, a in opciones:
            s = self._simbolo(a, n)
            if s and s.pines:
                return s
        return None


# ---------------- usos ----------------
_PODER = re.compile(r"(?i)^(v(dd|cc|ss|ee|bat|in|ref|cap|io|dda|ssa|ref\+)\w*|gnd\w*|agnd|pgnd|ep|pad|thermal)")


def _alternativas(nombre: str) -> list[str]:
    n = re.sub(r"[~{}]", "", nombre or "")
    return [x for x in re.split(r"[/(),\s]+", n) if x]


# mismo pin, distinto nombre según el modo (flash SPI quad, SPI vs I2C)
_DUALES = [{"WP", "IO2"}, {"HOLD", "IO3", "RESET"}, {"DO", "IO1", "MISO", "SO", "SDO"}, {"DI", "IO0", "MOSI", "SI", "SDI"},
           {"CLK", "SCK", "SCLK", "SCL"}, {"CS", "SS", "NSS", "CSB"}, {"SDA", "SDI", "SDIO"}]


def _iguales(a: str, b: str) -> bool:
    from core.pines import mismo_nombre
    xa, xb = _alternativas(a), _alternativas(b)
    plano = lambda x: re.sub(r"[^A-Z0-9+\-]", "", re.sub(r"[~{}]", "", x or "").upper())
    if plano(a) and plano(a) == plano(b):  # I/O1 = IO1
        return True
    if "GND" in plano(a) and "GND" in plano(b):  # NC_GND / GNDA: los dos van a masa
        return True
    if not xa or not xb:  # un símbolo sin nombres de pin (diodos, transistores) no dice nada
        return True
    dual = lambda x, y: any(x.upper().lstrip("N") in g and y.upper().lstrip("N") in g for g in _DUALES)
    return any(x.upper() == y.upper() or dual(x, y) or mismo_nombre(x, y) or mismo_nombre(y, x) for x in xa for y in xb)


def comparar(mio: dict, oficial: dict) -> list[str]:
    """Diferencias pin por pin entre dos dict número → (nombre, tipo). Devuelve frases legibles."""
    dif = []
    for num in sorted(set(mio) | set(oficial), key=lambda x: (len(x), x)):
        a, b = mio.get(num), oficial.get(num)
        if a and not b:
            dif.append(f"pin {num} '{a[0]}' no existe en el símbolo oficial")
        elif b and not a:
            if b[1] != "no_connect" and _alternativas(b[0]) and not re.match(r"(?i)^(nc|dnc)$", b[0]):
                dif.append(f"pin {num} falta: el oficial tiene '{b[0]}'")
        elif not _iguales(a[0], b[0]):
            dif.append(f"pin {num}: tu símbolo dice '{a[0]}', el oficial '{b[0]}'")
    return dif


def card_desde_simbolo(s: Simbolo, mpn: str, fabricante: str = "") -> dict:
    """Card con pinout exacto de la librería; voltajes y notas quedan vacíos para el modelo o el datasheet."""
    from core.card_schema import VACIA
    import copy
    card = copy.deepcopy(VACIA)
    fp = s.props.get("Footprint", "")
    card.update({
        "part_number": _norm(mpn), "manufacturer": fabricante, "category": "",
        "packages": [fp.split(":")[-1]] if fp else [],
        "source": {"datasheet_rev": "", "url": s.props.get("Datasheet", "") if s.props.get("Datasheet", "~") != "~" else "",
                   "pinout_de": f"KiCad {s.libreria}:{s.nombre}"},
        "pinout": [{"pin": int(n) if n.isdigit() else n, "name": nom, "type": tipo, "desc": ""}
                   for n, (nom, tipo) in sorted(s.pines.items(), key=lambda x: (len(x[0]), x[0]))],
    })
    return card
