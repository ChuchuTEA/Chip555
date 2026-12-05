"""Revisiones del ruteo, leyendo las pistas del .kicad_pcb (KiCad 6 a 10). Pensado también para revisar lo que rutee
un autorruteador (capítulo 9).

- Ancho contra corriente: solo si chip555.toml declara la corriente del riel (no se adivina). IPC-2221, cobre de
  1 oz (o el que declare la placa), +10 °C de calentamiento.
- Pares USB (D+/D-): diferencia de largo entre las dos pistas. Es INFO: cuánto importa depende de la velocidad.
"""
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from core.kicad import Hallazgo
from core.kicad_pcb import _hijos, _sexpr

DIFERENCIA_USB_MM = 1.25  # guía habitual para USB 2.0 High Speed (≈ 50 mil); a Full Speed le sobra margen
# chips que solo hablan USB Full Speed (12 Mb/s): ahí el largo del par no importa y avisar sería ruido
_SOLO_FULL_SPEED = re.compile(r"(?i)^(RP2040|RP235|ESP32|ATMEGA\d*U|AT90USB|STM32[FGL][0-4]|STM32C|CH34|CH9102|CP210|"
                              r"FT23[01]|FT232R|PIC18F\d*K?5|PIC32MX|SAMD|ATSAMD|NRF52|MCP2221|CY7C6|GD32|EFM32|STM32L|MKL2|MK20|ATSAM)")


@dataclass
class Pista:
    largo: float = 0.0                  # mm, sumando segmentos y arcos
    anchos: dict = field(default_factory=dict)  # capa → ancho mínimo (mm)


def _xy(nodo, clave):
    h = _hijos(nodo, clave)
    return (float(h[0][1]), float(h[0][2])) if h and len(h[0]) > 2 else None


def _arco(a, m, b) -> float:
    """Largo de un arco que pasa por a, m y b."""
    ax, ay = a
    bx, by = m
    cx, cy = b
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9:
        return math.dist(a, b)
    ux = ((ax**2 + ay**2) * (by - cy) + (bx**2 + by**2) * (cy - ay) + (cx**2 + cy**2) * (ay - by)) / d
    uy = ((ax**2 + ay**2) * (cx - bx) + (bx**2 + by**2) * (ax - cx) + (cx**2 + cy**2) * (bx - ax)) / d
    r = math.dist((ux, uy), a)
    angulo = lambda p: math.atan2(p[1] - uy, p[0] - ux)  # noqa: E731
    t1, t2, t3 = angulo(a), angulo(m), angulo(b)
    barrido = (t3 - t1) % (2 * math.pi)
    if (t2 - t1) % (2 * math.pi) > barrido:  # el punto medio está del otro lado: el arco es el largo
        barrido = 2 * math.pi - barrido
    return r * barrido


def leer_pistas(ruta: Path) -> dict[str, Pista]:
    arbol = _sexpr(Path(ruta).read_text(encoding="utf-8", errors="replace"))
    raiz = arbol[0] if arbol and isinstance(arbol[0], list) else arbol
    nombres = {h[1]: h[2] for h in _hijos(raiz, "net") if len(h) > 2}  # KiCad 6-8: (net 5 "nombre")
    out: dict[str, Pista] = {}
    for tipo in ("segment", "arc"):
        for s in _hijos(raiz, tipo):
            n = _hijos(s, "net")
            if not n or len(n[0]) < 2:
                continue
            red = nombres.get(n[0][1], n[0][1])  # KiCad 10: (net "nombre")
            ini, fin = _xy(s, "start"), _xy(s, "end")
            if not red or not ini or not fin:
                continue
            medio = _xy(s, "mid") if tipo == "arc" else None
            largo = _arco(ini, medio, fin) if medio else math.dist(ini, fin)
            ancho = _hijos(s, "width")
            capa = _hijos(s, "layer")
            p = out.setdefault(red, Pista())
            p.largo += largo
            if ancho and capa:
                c, w = str(capa[0][1]), float(ancho[0][1])
                p.anchos[c] = min(w, p.anchos.get(c, w))
    return out


def ancho_minimo_ipc2221(corriente_a: float, externa: bool, cobre_oz: float = 1.0, subida_c: float = 10.0) -> float:
    """Ancho de pista en mm para esa corriente (IPC-2221: I = k·ΔT^0.44·A^0.725, A en mil²)."""
    k = 0.048 if externa else 0.024
    area_mil2 = (corriente_a / (k * subida_c ** 0.44)) ** (1 / 0.725)
    espesor_mil = 1.378 * cobre_oz
    return area_mil2 / espesor_mil * 0.0254


def _externa(capa: str) -> bool:
    return capa in ("F.Cu", "B.Cu")


_POS = re.compile(r"(?i)(D\+|DP|D_P|DPOS|USB_P)(\)?)$")
_NEG = re.compile(r"(?i)(D-|DM|DN|D_N|D_M|DNEG|USB_N)(\)?)$")


def pares_usb(nombres) -> list[tuple[str, str]]:
    """('USB_D+', 'USB_D-'), ('Net-(U10-USB_DP)', 'Net-(U10-USB_DM)')..."""
    pos, neg = {}, {}
    for n in nombres:
        if "USB" not in n.upper() and not re.search(r"D[+-]\)?$", n):
            continue
        if _POS.search(n):
            pos[_POS.sub(r"D#\2", n)] = n
        elif _NEG.search(n):
            neg[_NEG.sub(r"D#\2", n)] = n
    return [(pos[k], neg[k]) for k in sorted(pos) if k in neg]


_HIGH_SPEED = re.compile(r"(?i)^(USB33|USB2514|USB251|USB46|USB57|FUSB3|TUSB|FT2232H|FT232H|FT4232H|FT600|CYUSB|"
                         r"GL850|GL3523|CM4|CM5|RASPBERRY|JETSON|IMX|MIMXRT|STM32H7|STM32F7|STM32U5|ESP32-P4|"
                         r"LAN95|RTL81|AX88|SL2\.1|HUB)")


def _solo_full_speed(net, redes) -> bool:
    """¿La placa habla USB Full Speed nomás? Si tiene un micro que es solo Full Speed y ningún chip de High Speed,
    el largo del par no importa. Sin la netlist no se sabe: se avisa."""
    if net is None:
        return False
    partes = [(c.get("mpn") or c.get("value", "")) for c in net.componentes.values()]
    return any(_SOLO_FULL_SPEED.match(p) for p in partes) and not any(_HIGH_SPEED.match(p) for p in partes)


def revisar_pistas(ruta_pcb: Path, intencion=None, net=None) -> list[Hallazgo]:
    try:
        pistas = leer_pistas(ruta_pcb)
    except (OSError, ValueError, IndexError):
        return []
    h = []
    cobre = 1.0
    if intencion is not None:
        cobre = float((getattr(intencion, "placa", None) or {}).get("cobre_oz", 1.0))
        for red, p in sorted(pistas.items()):
            i = intencion.corriente(red)
            if not i or not p.anchos:
                continue
            for capa, w in sorted(p.anchos.items()):
                pide = ancho_minimo_ipc2221(i, _externa(capa), cobre)
                if w < pide * 0.95:
                    h.append(Hallazgo("PROBABLE", red.split("/")[-1],
                                      f"la pista más angosta de {red.split('/')[-1]} en {capa} mide {w:g} mm; para "
                                      f"{i:g} A pide al menos {pide:.2f} mm (IPC-2221, {cobre:g} oz, +10 °C)"))
    for a, b in pares_usb(pistas):
        la, lb = pistas[a].largo, pistas[b].largo
        if la and lb and abs(la - lb) > DIFERENCIA_USB_MM and not _solo_full_speed(net, (a, b)):
            h.append(Hallazgo("INFO", f"{a.split('/')[-1]}, {b.split('/')[-1]}",
                              f"el par USB difiere en {abs(la - lb):.1f} mm de largo ({la:.1f} y {lb:.1f} mm): para "
                              f"USB 2.0 High Speed conviene menos de {DIFERENCIA_USB_MM} mm; a Full Speed no importa"))
    return h
