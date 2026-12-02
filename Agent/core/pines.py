"""¿Dos nombres de pin son el mismo pin? (IN1- = 1IN-, VCC = +VCC = V+, PD3 ⊂ '(PCINT19/INT1) PD3')."""
import re


def _n(s: str) -> str:
    return re.sub(r"[^A-Z0-9+\-]", "", str(s).upper())


def _clave(s: str) -> tuple:
    """'1IN-' y 'IN1-' son el mismo pin: letras + números + signo, sin importar el orden."""
    n = _n(s)
    return ("".join(c for c in n if c.isalpha()), "".join(c for c in n if c.isdigit()), "".join(c for c in n if c in "+-"))


SINONIMOS = [
    {"INPUT", "IN", "VIN", "VI"},
    {"OUTPUT", "OUT", "VOUT", "VO"},
    {"GND", "VSS", "GROUND", "COMMON", "COM", "AGND", "PGND", "V-"},
    {"VCC", "VDD", "V+", "VS", "SUPPLY", "VSUPPLY"},
    {"ADJ", "ADJUST"},
    # discretos: el datasheet usa la letra y el modelo a veces escribe la palabra
    {"G", "GATE"}, {"S", "SOURCE"}, {"D", "DRAIN"},
    {"B", "BASE"}, {"C", "COLLECTOR"}, {"E", "EMITTER"},
    {"A", "ANODE"}, {"K", "CATHODE"},
]


def _sinonimo(a: str, b: str) -> bool:
    return any(a in grupo and b in grupo for grupo in SINONIMOS)


def mismo_nombre(ref: str, gen: str) -> bool:
    for r in str(ref).split("/"):
        rr = _n(r)
        if len(rr) >= 3 and re.search(rf"(?<![A-Z0-9]){re.escape(rr)}(?![A-Z0-9])", str(gen).upper()):
            return True
        for g in re.split(r"[/,]", str(gen)):
            a, b = _n(r), _n(g)
            if a and b and _sinonimo(a, b):
                return True
            # "+VCC" / "VCC+" son VCC; el signo solo importa en entradas (IN1+ vs IN1-)
            if not a.startswith("IN") and not b.startswith("IN"):
                a, b = (a.strip("+") or a), (b.strip("+") or b)
            if not a or not b:
                continue
            if a == b or _clave(a) == _clave(b) or _sinonimo(a, b):
                return True
            if len(a) >= 3 and len(b) >= 3 and (a.startswith(b) or b.startswith(a)):  # TRIG / TRIGGER
                return True
    return False
