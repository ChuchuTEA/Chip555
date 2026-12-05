"""Redes críticas (capítulo 9.3): las que el autorruteador NO toca por defecto, porque las ruteás vos.

Chip555 ya revisa la placa, así que sabe qué redes son delicadas sin que se lo digas:
- pares diferenciales: USB (D+/D-) y cualquier par con el mismo nombre terminado en _P/_N o +/- (LVDS, MIPI, Ethernet,
  CAN): largo igual, juntos, impedancia controlada;
- el cristal o el oscilador: las redes de sus pines (lazo corto, lejos de todo);
- la realimentación de un regulador (pin FB, ADJ): ruido directo en la tensión de salida;
- la antena y lo que llega a ella (RF);
- los rieles con mucha corriente declarada en chip555.toml (≥ 1 A): mejor plano o pista ancha a mano.
Los rieles con menos corriente declarada se rutean, pero con el ancho que pide IPC-2221 (ver anchos()).

Con --incluir-criticas (o [ruteo] incluir_criticas = true) se rutean igual.
"""
import re

from core.reglas import _CRISTAL, _OSCILADOR, _es_masa, _positiva

CORRIENTE_CRITICA = 1.0   # A: desde acá, el riel lo ruteás vos
_FB = re.compile(r"^(V?FB\d?|ADJ|FEEDBACK|FB[+-])$", re.IGNORECASE)
_ANTENA = re.compile(r"^(AE|ANT)\d", re.IGNORECASE)
_PAR = re.compile(r"^(.*?)(_P|_N|\+|-|_DP|_DN)$")
_OPUESTO = {"_P": "_N", "_N": "_P", "+": "-", "-": "+", "_DP": "_DN", "_DN": "_DP"}


def _base(red: str) -> str:
    return red.split("/")[-1]


def pares_diferenciales(redes) -> dict:
    """{red: "par USB" | "par diferencial"} para las redes que tienen su pareja con el mismo nombre."""
    from core.pistas import pares_usb
    out = {}
    for a, b in pares_usb(redes):
        out[a] = out[b] = "par USB"
    nombres = set(redes)
    for red in nombres:
        if red in out:
            continue
        m = _PAR.match(red)
        if not m or not m.group(1) or _base(m.group(1)) == "" or re.search(r"(?i)(^|[/_])[+-]?\d*V\d*$", m.group(1)):
            continue  # "+5V", "-12V": rieles, no pares
        pareja = m.group(1) + _OPUESTO[m.group(2)]
        if pareja in nombres and not (_positiva(red) or _es_masa(red)):
            out[red] = out[pareja] = "par diferencial"
    return out


def detectar_en(net, intencion=None) -> dict:
    """{red: motivo} a partir de la netlist (con nombres de pin) y de chip555.toml."""
    out = dict(pares_diferenciales(net.redes))
    for red, nodos in net.redes.items():
        if not red or red.lower().startswith("unconnected") or len(nodos) < 2 or _es_masa(red) or _positiva(red):
            continue
        for ref, _pin, nombre in nodos:
            comp = net.componentes.get(ref, {})
            texto = f"{comp.get('value', '')} {comp.get('footprint', '')}"
            if re.match(r"^(Y|X)\d", ref) and (_CRISTAL.search(texto) or _OSCILADOR.search(texto)):
                out.setdefault(red, f"cristal {ref}")
            elif re.match(r"^(Y|X|U|OSC)\d", ref) and _OSCILADOR.search(texto):
                out.setdefault(red, f"oscilador {ref}")
            elif _ANTENA.match(ref):
                out.setdefault(red, f"antena {ref}")
            elif nombre and _FB.match(re.sub(r"[~{}]", "", nombre)):
                out.setdefault(red, f"realimentación de {ref}")
    if intencion is not None:
        for red in net.redes:
            i = intencion.corriente(red)
            if i is not None and i >= CORRIENTE_CRITICA:
                out.setdefault(red, f"riel de {i:g} A")
    return out


def detectar(ruta_pcb, intencion=None) -> dict:
    from core.kicad_pcb import leer_pcb
    try:
        return detectar_en(leer_pcb(ruta_pcb), intencion)
    except (OSError, ValueError, IndexError):
        return {}


def anchos(redes, intencion, cobre_oz: float = 1.0) -> dict:
    """{red: ancho en mm} que pide IPC-2221 para la corriente declarada en chip555.toml (capa externa, +10 °C)."""
    if intencion is None:
        return {}
    from core.pistas import ancho_minimo_ipc2221
    out = {}
    for red in redes:
        i = intencion.corriente(red)
        if i:
            out[red] = round(ancho_minimo_ipc2221(i, True, cobre_oz) + 0.005, 2)
    return out
