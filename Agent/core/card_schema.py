"""Schema 1.0 de Chip Card. Única fuente de reglas: lo usan check_arch.py, el cargador nocturno y /card."""

CAMPOS_CARD = [
    "schema_version", "part_number", "manufacturer", "category", "packages",
    "verified", "source", "abs_max_ratings", "operating_conditions",
    "interfaces", "decoupling_and_layout", "pinout", "common_pitfalls",
]

OPCIONALES = ["pinout_otros_encapsulados", "variantes"]  # permitidos, no obligatorios

VACIA = {
    "schema_version": "1.0", "part_number": "", "manufacturer": "", "category": "", "packages": [],
    "verified": False, "source": {"datasheet_rev": "", "url": ""}, "abs_max_ratings": {},
    "operating_conditions": {}, "interfaces": {"i2c_addresses": [], "spi": False, "uart": False},
    "decoupling_and_layout": [], "pinout": [], "common_pitfalls": [],
}


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validar(data: dict, nombre_archivo: str | None = None) -> tuple[list[str], list[str]]:
    """Devuelve (errores, avisos). nombre_archivo = stem del .json, para chequear que coincida."""
    errores, avisos = [], []
    if not isinstance(data, dict):
        return ["la card debe ser un objeto JSON"], []
    faltan = [c for c in CAMPOS_CARD if c not in data]
    if faltan:
        errores.append(f"faltan campos {faltan}")
    extra = [k for k in data if k not in CAMPOS_CARD and k not in OPCIONALES]
    if extra:
        avisos.append(f"campos fuera del schema {extra}")
    pn = data.get("part_number")
    if not pn:
        errores.append("part_number vacío")
    elif nombre_archivo is not None and nombre_archivo != pn and nombre_archivo != nombre_seguro(pn):
        errores.append(f"el archivo debería llamarse {nombre_seguro(pn)}.json")
    if not isinstance(data.get("pinout", []), list):
        errores.append("pinout debe ser una lista")
    if data.get("verified") and not (data.get("source") or {}).get("datasheet_rev"):
        errores.append("verified=true sin source.datasheet_rev")
    op, am = data.get("operating_conditions") or {}, data.get("abs_max_ratings") or {}
    if not isinstance(op, dict) or not isinstance(am, dict):
        errores.append("operating_conditions/abs_max_ratings deben ser objetos")
    else:
        vmin, vmax, vabs = op.get("vcc_min_v"), op.get("vcc_max_v"), am.get("vcc_max_v")
        if _num(vmin) and _num(vmax) and vmin >= vmax:
            errores.append(f"[física] vcc_min ({vmin}V) >= vcc_max ({vmax}V)")
        if _num(vmax) and _num(vabs) and vmax > vabs:
            errores.append(f"[física] vcc_max operativo ({vmax}V) > máximo absoluto ({vabs}V)")
    return errores, avisos


def nombre_seguro(part_number: str) -> str:
    import re
    return re.sub(r"[^A-Za-z0-9._-]", "_", part_number or "")
