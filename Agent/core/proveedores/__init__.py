"""Registro de distribuidores. Para sumar uno nuevo: crear <nombre>.py con una clase Proveedor y agregarla aquí."""
from core.proveedores.base import Candidato, Proveedor, ProveedorError
from core.proveedores.digikey import DigiKey
from core.proveedores.farnell import Farnell
from core.proveedores.lcsc import LCSC
from core.proveedores.mouser import Mouser
from core.proveedores.nexar import Nexar
from core.proveedores.tme import TME

TODOS: list[type[Proveedor]] = [DigiKey, Mouser, Nexar, Farnell, TME, LCSC]


def instanciar() -> list[Proveedor]:
    return [P() for P in TODOS]


def activos() -> list[Proveedor]:
    return [p for p in instanciar() if p.activo()]


__all__ = ["Candidato", "Proveedor", "ProveedorError", "TODOS", "instanciar", "activos"]
