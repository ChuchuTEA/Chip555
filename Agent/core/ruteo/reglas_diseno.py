"""Reglas de diseño del proyecto (.kicad_pro, KiCad 6 a 10): separación, ancho de pista y vía de cada netclass.

Sin .kicad_pro se usan los valores por defecto de KiCad. Las reglas propias de un .kicad_dru todavía no se leen (el
DRC de KiCad las revisa igual al final).
"""
import fnmatch
import json
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Clase:
    nombre: str = "Default"
    separacion: float = 0.2     # mm
    ancho: float = 0.25         # ancho de pista
    via: float = 0.6            # diámetro de la vía
    taladro: float = 0.3        # taladro de la vía


@dataclass
class Reglas:
    clases: dict = field(default_factory=lambda: {"Default": Clase()})
    asignadas: dict = field(default_factory=dict)       # red → clase (KiCad 7+: netclass_assignments)
    patrones: list = field(default_factory=list)        # [(patrón, clase)] (KiCad 7+: netclass_patterns)
    separacion_borde: float = 0.5                       # min_copper_edge_clearance
    separacion_agujero: float = 0.25                    # min_hole_clearance
    ancho_minimo: float = 0.0
    archivo: Path | None = None

    def clase(self, red: str) -> Clase:
        nombre = self.asignadas.get(red)
        if nombre is None:
            for patron, clase in self.patrones:
                if _coincide(red, patron):
                    nombre = clase
                    break
        return self.clases.get(nombre or "Default") or self.clases["Default"]

    def separacion(self, red_a: str, red_b: str) -> float:
        """Como KiCad: entre dos redes manda la separación más grande de sus dos clases."""
        return max(self.clase(red_a).separacion, self.clase(red_b).separacion)

    @property
    def separacion_maxima(self) -> float:
        return max(c.separacion for c in self.clases.values())


def _coincide(red: str, patron: str) -> bool:
    if patron.startswith("^") or patron.endswith("$"):  # KiCad acepta expresiones regulares
        try:
            return re.search(patron, red) is not None
        except re.error:
            return False
    return fnmatch.fnmatchcase(red, patron) or fnmatch.fnmatchcase(red.split("/")[-1], patron)


def leer(pro: Path | None) -> Reglas:
    r = Reglas()
    if not pro or not Path(pro).is_file():
        return r
    try:
        d = json.loads(Path(pro).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return r
    r.archivo = Path(pro)
    reglas = ((d.get("board") or {}).get("design_settings") or {}).get("rules") or {}
    r.separacion_borde = float(reglas.get("min_copper_edge_clearance", r.separacion_borde) or 0)
    r.separacion_agujero = float(reglas.get("min_hole_clearance", r.separacion_agujero) or 0)
    r.ancho_minimo = float(reglas.get("min_track_width", 0) or 0)
    minima = float(reglas.get("min_clearance", 0) or 0)
    ns = d.get("net_settings") or {}
    for c in ns.get("classes") or []:
        base = Clase()
        clase = Clase(str(c.get("name", "Default")),
                      max(float(c.get("clearance", base.separacion) or base.separacion), minima),
                      max(float(c.get("track_width", base.ancho) or base.ancho), r.ancho_minimo),
                      float(c.get("via_diameter", base.via) or base.via),
                      float(c.get("via_drill", base.taladro) or base.taladro))
        r.clases[clase.nombre] = clase
        for red in c.get("nets") or []:  # KiCad 6
            r.asignadas[str(red)] = clase.nombre
    if minima and "Default" in r.clases:
        r.clases["Default"].separacion = max(r.clases["Default"].separacion, minima)
    for red, clase in (ns.get("netclass_assignments") or {}).items():  # KiCad 7+
        if isinstance(clase, list):  # KiCad 9 puede asignar varias: manda la primera
            clase = clase[0] if clase else "Default"
        r.asignadas[str(red)] = str(clase)
    for p in ns.get("netclass_patterns") or []:
        if p.get("pattern"):
            r.patrones.append((str(p["pattern"]), str(p.get("netclass", "Default"))))
    return r
