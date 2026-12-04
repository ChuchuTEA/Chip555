"""Corrige tu librería de símbolos contra los oficiales de KiCad: tipos eléctricos (y, si quieres, nombres) de pines.

Nunca cambia números de pin (las conexiones del esquemático van por número): solo el tipo (power_in, output...) y,
con nombres=True, el nombre. Si tu símbolo tiene otros números de pin que el oficial (otro encapsulado), no lo toca.
Edita el texto del .kicad_sym en el lugar justo, así el resto del archivo queda igual (formato, gráficos, campos).
"""
import datetime
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from core.simbolos import Indice, _iguales

# símbolos genéricos: no saben qué parte real usas (un "Buzzer" no sabe dónde está tu +)
_GENERICAS = re.compile(r"^(Device|Mechanical|Connector\w*|Switch|Jumper|power|Graphic|Simulation_SPICE)$")
_PIN = re.compile(r'\(pin\s+(\w+)\s+(\w+)(.*?)\(name\s+"((?:[^"\\]|\\.)*)"(.*?)\(number\s+"((?:[^"\\]|\\.)*)"', re.S)


@dataclass
class Cambio:
    simbolo: str
    oficial: str
    pin: str
    antes: str
    despues: str


@dataclass
class Plan:
    cambios: list = field(default_factory=list)
    salteados: list = field(default_factory=list)   # (símbolo, motivo)
    texto_nuevo: str = ""


def _bloques(texto: str):
    """(nombre, inicio, fin) de cada símbolo de primer nivel; respeta strings con paréntesis adentro."""
    nivel, i, en_str, inicio, nombre = 0, 0, False, None, None
    while i < len(texto):
        c = texto[i]
        if en_str:
            if c == "\\":
                i += 1
            elif c == '"':
                en_str = False
        elif c == '"':
            en_str = True
        elif c == "(":
            nivel += 1
            if nivel == 2 and texto.startswith("(symbol", i):
                m = re.match(r'\(symbol\s+"((?:[^"\\]|\\.)*)"', texto[i:])
                inicio, nombre = i, m.group(1) if m else None
        elif c == ")":
            if nivel == 2 and inicio is not None:
                yield nombre, inicio, i + 1
                inicio = None
            nivel -= 1
        i += 1


def planear(ruta: Path, oficial: Indice, nombres: bool = False) -> Plan:
    texto = Path(ruta).read_text(encoding="utf-8")
    plan, partes, ultimo = Plan(), [], 0
    for nombre, ini, fin in _bloques(texto):
        bloque = texto[ini:fin]
        valor = re.search(r'\(property\s+"Value"\s+"((?:[^"\\]|\\.)*)"', bloque)
        o = oficial.buscar(nombre) or (oficial.buscar(valor.group(1)) if valor else None)
        pines = list(_PIN.finditer(bloque))
        if not o or not pines:
            continue
        if _GENERICAS.match(o.libreria) or not re.search(r"\d", o.nombre):
            continue  # solo partes concretas (STM32H743VITx, MAX-M10S), nunca genéricos
        mios = {m.group(6) for m in pines}
        if mios != set(o.pines):
            plan.salteados.append((nombre, f"otros números de pin que {o.libreria}:{o.nombre} (¿otro encapsulado?)"))
            continue
        nuevo, pos = [], 0
        for m in pines:
            num, tipo, nom = m.group(6), m.group(1), m.group(4)
            of_nom, of_tipo = o.pines[num]
            nuevo_tipo = of_tipo if of_tipo and of_tipo != tipo else tipo
            nuevo_nom = of_nom if nombres and of_nom and not _iguales(nom, of_nom) else nom
            if nuevo_tipo == tipo and nuevo_nom == nom:
                continue
            seg = m.group(0)
            seg = re.sub(r'^\(pin\s+\w+', f"(pin {nuevo_tipo}", seg, count=1)
            seg = seg.replace(f'(name "{nom}"', f'(name "{nuevo_nom}"', 1)
            nuevo.append(bloque[pos:m.start()] + seg)
            pos = m.end()
            if nuevo_tipo != tipo:
                plan.cambios.append(Cambio(nombre, f"{o.libreria}:{o.nombre}", num, f"tipo {tipo}", f"tipo {nuevo_tipo}"))
            if nuevo_nom != nom:
                plan.cambios.append(Cambio(nombre, f"{o.libreria}:{o.nombre}", num, f"nombre '{nom}'", f"nombre '{nuevo_nom}'"))
        if nuevo:
            partes.append(texto[ultimo:ini] + "".join(nuevo) + bloque[pos:])
            ultimo = fin
    plan.texto_nuevo = "".join(partes) + texto[ultimo:]
    return plan


def aplicar(ruta: Path, plan: Plan) -> Path:
    """Escribe los cambios dejando un respaldo al lado. Devuelve la ruta del respaldo."""
    ruta = Path(ruta)
    respaldo = ruta.with_name(f"{ruta.name}.antes-de-chip555-{datetime.datetime.now():%Y%m%d-%H%M%S}")
    shutil.copy2(ruta, respaldo)
    ruta.write_text(plan.texto_nuevo, encoding="utf-8")
    return respaldo
