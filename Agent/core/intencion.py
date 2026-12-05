"""chip555.toml: lo que el diseño quiere hacer, escrito por quien lo diseñó. Opcional, junto al proyecto de KiCad.

Sirve para dos cosas:
1. Que las reglas no adivinen lo que se puede decir: la tensión de un riel con nombre raro, por qué conector entra la
   alimentación, qué pin queda suelto a propósito. Así una falsa alarma se apaga con una razón escrita, no con una
   excepción escondida en el código.
2. Que haya una especificación contra la cual revisar: la corriente de cada riel (para el ancho de las pistas), y lo que
   pidió el diseñador cuando la placa la hizo una IA o un autorruteador.

Ejemplo (todo es opcional):

    [rieles]
    "+3V3" = { tension = 3.3, corriente = 0.5 }     # A
    VMOT   = { tension = 12, corriente = 3 }

    [alimentacion]
    entradas = ["J1"]                               # conectores por donde entra la alimentación

    [a_proposito]
    sueltos = ["U1.4", "U3.NC"]                     # REF.PIN o REF.NOMBRE_DEL_PIN

    [placa]
    cobre_oz = 1                                    # espesor del cobre, para el ancho de las pistas

    [ruteo]                                         # para chip555 rutear (el autorruteador)
    no_tocar = ["USB_D+", "USB_D-", "/RF/*"]        # estas las ruteás vos
    solo     = []                                   # si tiene algo, rutea solo esas
    capas    = ["F.Cu", "B.Cu"]

    [[ignorar]]                                     # un hallazgo puntual, con su motivo
    ref = "D6"
    contiene = "cátodo a masa"
    motivo = "es el diodo de un clamp, va así a propósito"
"""
import contextvars
import re
from dataclasses import dataclass, field
from pathlib import Path

ARCHIVO = "chip555.toml"


@dataclass
class Intencion:
    rieles: dict[str, dict] = field(default_factory=dict)       # nombre → {"tension": V, "corriente": A}
    entradas: set[str] = field(default_factory=set)              # refs de conectores de alimentación
    sueltos: set[tuple[str, str]] = field(default_factory=set)   # (ref, pin o nombre de pin)
    ignorar: list[dict] = field(default_factory=list)            # {"ref", "contiene", "motivo"}
    placa: dict = field(default_factory=dict)                    # {"cobre_oz": 1}
    archivo: Path | None = None
    ruteo: dict = field(default_factory=dict)                    # {"no_tocar": [...], "solo": [...], "capas": [...]}

    def tension(self, red: str) -> float | None:
        r = self._riel(red)
        return float(r["tension"]) if r and r.get("tension") is not None else None

    def corriente(self, red: str) -> float | None:
        r = self._riel(red)
        return float(r["corriente"]) if r and r.get("corriente") is not None else None

    def _riel(self, red: str) -> dict | None:
        base = red.split("/")[-1].upper()
        return next((v for k, v in self.rieles.items() if k.upper() == base or k.upper() == red.upper()), None)

    def suelto(self, ref: str, pin: str, nombre: str = "") -> bool:
        return (ref, str(pin)) in self.sueltos or bool(nombre and (ref, re.sub(r"[~{}]", "", nombre)) in self.sueltos)


_ACTUAL: contextvars.ContextVar[Intencion | None] = contextvars.ContextVar("intencion", default=None)


def actual() -> Intencion | None:
    """La intención del proyecto que se está revisando (la usan las reglas y voltaje_de_red)."""
    return _ACTUAL.get()


def usar(intencion: Intencion | None):
    return _ACTUAL.set(intencion)


def soltar(token):
    _ACTUAL.reset(token)


def leer(carpeta_o_archivo: Path) -> Intencion | None:
    """chip555.toml de la carpeta del proyecto; None si no hay. Un archivo mal escrito es un error claro."""
    p = Path(carpeta_o_archivo)
    f = p if p.name == ARCHIVO else (p if p.is_dir() else p.parent) / ARCHIVO
    if not f.is_file():
        return None
    try:
        import tomllib  # Python 3.11+
    except ModuleNotFoundError:  # 3.10: tomli es el mismo lector, como paquete aparte
        try:
            import tomli as tomllib
        except ModuleNotFoundError:
            raise ValueError(f"Para leer {f} con Python 3.10 hace falta: pip install tomli "
                             "(o usar Python 3.11 o posterior)") from None
    try:
        d = tomllib.loads(f.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise ValueError(f"{f} está mal escrito: {e}") from None
    rieles = {}
    for nombre, v in (d.get("rieles") or {}).items():
        if isinstance(v, (int, float)):
            v = {"tension": v}
        if not isinstance(v, dict):
            raise ValueError(f"{f}: el riel {nombre} tiene que ser un número o {{ tension = ..., corriente = ... }}")
        rieles[str(nombre)] = v
    sueltos = set()
    for s in (d.get("a_proposito") or {}).get("sueltos", []):
        ref, _, pin = str(s).partition(".")
        if not pin:
            raise ValueError(f"{f}: '{s}' en sueltos tiene que ser REF.PIN, por ejemplo U1.4")
        sueltos.add((ref, re.sub(r"[~{}]", "", pin)))
    ignorar = [i for i in d.get("ignorar", []) if isinstance(i, dict) and i.get("ref")]
    entradas = {str(x) for x in (d.get("alimentacion") or {}).get("entradas", [])}
    ruteo = dict(d.get("ruteo") or {})
    for clave in ("no_tocar", "solo", "capas"):
        if clave in ruteo and not isinstance(ruteo[clave], list):  # incluir_criticas es true/false
            raise ValueError(f"{f}: [ruteo] {clave} tiene que ser una lista, por ejemplo [\"USB_D+\", \"USB_D-\"]")
    return Intencion(rieles, entradas, sueltos, ignorar, dict(d.get("placa") or {}), f, ruteo)


def aplicar(hallazgos, intencion: Intencion | None):
    """Saca lo que el diseñador declaró a propósito y deja un INFO que dice cuántos y por qué (nada desaparece en
    silencio)."""
    if not intencion:
        return hallazgos
    from core.kicad import Hallazgo
    quedan, sacados = [], []
    for h in hallazgos:
        motivo = ""
        if "sin conectar" in h.mensaje and h.pin and intencion.suelto(h.ref, h.pin, h.mensaje.split(" ")[0]):
            motivo = "suelto a propósito"
        for i in intencion.ignorar:
            if i["ref"] in h.ref.split(", ") and str(i.get("contiene", "")).lower() in h.mensaje.lower():
                motivo = str(i.get("motivo") or "ignorado")
        (sacados if motivo else quedan).append((h, motivo))
    out = [h for h, _ in quedan]
    if sacados:
        detalle = "; ".join(f"{h.ref}{(' ' + h.pin) if h.pin else ''} ({m})" for h, m in sacados[:8])
        out.append(Hallazgo("INFO", ", ".join(sorted({h.ref for h, _ in sacados}))[:60],
                            f"avisos apagados por {ARCHIVO} ({len(sacados)}): {detalle}"))
    return out
