"""Escribe lo ruteado en una COPIA del .kicad_pcb (capítulo 9.2). El original no se toca.

La copia es el archivo original byte por byte, con las pistas y vías nuevas agregadas al final (antes del último
paréntesis), todas en un grupo "Chip555 autoruta": en KiCad se seleccionan o se borran de una vez. Se respeta el
formato de cada versión (KiCad 6–7: tstamp e id; 8–9: uuid; 10: redes por nombre).

Junto a la copia va una copia del .kicad_pro (y del .kicad_dru si hay): sin ellas KiCad abriría la placa con las
reglas de fábrica y el DRC no sería el de tu proyecto.
"""
import re
import shutil
import uuid
from pathlib import Path

GRUPO = "Chip555 autoruta"


def _n(v: float) -> str:
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _q(s: str) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


class Formato:
    def __init__(self, texto: str, placa):
        self.tabs = "\n\t(" in texto[:20000]
        self.uuid = bool(re.search(r'\(uuid "', texto))
        self.numeradas = dict(placa.nets_numeradas)

    def red(self, nombre: str) -> str:
        if self.numeradas and nombre in self.numeradas:
            return f"(net {self.numeradas[nombre]})"
        return f"(net {_q(nombre)})"

    def ident(self, u: str) -> str:
        return f'(uuid "{u}")' if self.uuid else f"(tstamp {u})"

    def miembro(self, u: str) -> str:
        return f'"{u}"' if self.uuid else u

    @property
    def sangria(self):
        return "\t" if self.tabs else "  "


def texto_nuevo(nuevos, fmt: Formato) -> tuple[str, list[str]]:
    s = fmt.sangria
    lineas, ids = [], []
    for n in nuevos:
        u = str(uuid.uuid4())
        ids.append(u)
        if n.tipo == "pista":
            (ax, ay), (bx, by) = n.forma.a, n.forma.b
            capa = next(iter(n.capas))
            lineas.append(f"{s}(segment (start {_n(ax)} {_n(ay)}) (end {_n(bx)} {_n(by)}) (width {_n(n.ancho)}) "
                          f"(layer {_q(capa)}) {fmt.red(n.red)} {fmt.ident(u)})")
        elif n.tipo == "via":
            x, y = n.forma.a
            lineas.append(f"{s}(via (at {_n(x)} {_n(y)}) (size {_n(n.ancho)}) (drill {_n(n.taladro)}) "
                          f'(layers "F.Cu" "B.Cu") {fmt.red(n.red)} {fmt.ident(u)})')
    if ids:
        gid = str(uuid.uuid4())
        cab = f'(uuid "{gid}")' if fmt.uuid else f"(id {gid})"
        filas = [" ".join(fmt.miembro(u) for u in ids[k:k + 4]) for k in range(0, len(ids), 4)]
        miembros = f"\n{s}{s}{s}".join(filas)
        lineas.append(f"{s}(group {_q(GRUPO)} {cab}\n{s}{s}(members {miembros})\n{s})")
    return ("\n".join(lineas) + "\n") if lineas else "", ids


def escribir_copia(placa, nuevos, salida: Path | None = None) -> Path:
    origen = Path(placa.ruta)
    with open(origen, encoding="utf-8", newline="") as f:  # newline="": respetar \r\n si el archivo los tiene
        texto = f.read()
    fin = texto.rstrip().rfind(")")
    if fin < 0:
        raise ValueError(f"{origen.name} no termina como un .kicad_pcb")
    agregado, _ = texto_nuevo(nuevos, Formato(texto, placa))
    salida = Path(salida) if salida else origen.with_name(origen.stem + "-chip555.kicad_pcb")
    if salida.resolve() == origen.resolve():
        raise ValueError("La salida no puede ser el mismo archivo: el original no se toca")
    previo = texto[:fin]
    if not previo.endswith("\n"):
        agregado = "\n" + agregado
    if "\r\n" in texto[:2000]:
        agregado = agregado.replace("\n", "\r\n")
    with open(salida, "w", encoding="utf-8", newline="") as f:
        f.write(previo + agregado + texto[fin:])
    for ext in (".kicad_pro", ".kicad_dru"):
        o = origen.with_suffix(ext)
        if o.exists():
            shutil.copyfile(o, salida.with_suffix(ext))
    return salida
