"""Rutear en vivo dentro de KiCad (capítulo 9.7), por la IPC API (KiCad 9+, paquete kicad-python).

1. foto(board): guarda una COPIA de la placa como está en pantalla (save_as, con lo que no guardaste) en una carpeta
   temporal. Tu archivo no se toca.
2. Se rutea esa copia con el autorruteador de siempre.
3. aplicar(board, nuevos): mete las pistas y vías en el PCB abierto en UN solo commit: un Ctrl+Z deshace todo. En
   KiCad 10 además quedan en el grupo "Chip555 autoruta".

kicad-python se importa recién acá (core no depende de él).
"""
import tempfile
from pathlib import Path

GRUPO = "Chip555 autoruta"
NM = 1_000_000  # nanómetros por mm


def _nm(v: float) -> int:
    return int(round(v * NM))


def foto(board, proyecto: Path) -> Path:
    """Copia de la placa abierta (con los cambios sin guardar) en una carpeta temporal, con el .kicad_pro del
    proyecto al lado para que valgan tus reglas de diseño."""
    import shutil
    carpeta = Path(tempfile.mkdtemp(prefix="chip555_ruteo_"))
    nombre = Path(board.name).name or "placa.kicad_pcb"
    destino = carpeta / nombre
    board.save_as(str(destino), overwrite=True, include_project=False)
    pro = Path(proyecto).with_suffix(".kicad_pro") if proyecto else None
    if pro and pro.exists():
        shutil.copyfile(pro, destino.with_suffix(".kicad_pro"))
    for toml in (Path(proyecto).parent / "chip555.toml",) if proyecto else ():
        if toml.exists():
            shutil.copyfile(toml, carpeta / "chip555.toml")
    return destino


def a_kicad(nuevos, redes_kicad: dict):
    """Items del autorruteador → objetos de kicad-python (Track y Via). redes_kicad: nombre → Net de la placa."""
    from kipy.board_types import Track, Via
    from kipy.geometry import Vector2
    from kipy.proto.board.board_types_pb2 import BoardLayer, PadStackShape
    capas = {"F.Cu": BoardLayer.BL_F_Cu, "B.Cu": BoardLayer.BL_B_Cu}
    out = []
    for n in nuevos:
        red = redes_kicad.get(n.red)
        if red is None:
            raise ValueError(f"la red {n.red} no está en el PCB abierto (¿cambió la placa mientras ruteaba?)")
        if n.tipo == "pista":
            t = Track()
            t.start = Vector2.from_xy(_nm(n.forma.a[0]), _nm(n.forma.a[1]))
            t.end = Vector2.from_xy(_nm(n.forma.b[0]), _nm(n.forma.b[1]))
            t.width = _nm(n.ancho)
            t.layer = capas[next(iter(n.capas))]
            t.net = red
            out.append(t)
        elif n.tipo == "via":
            v = Via()
            v.position = Vector2.from_xy(_nm(n.forma.a[0]), _nm(n.forma.a[1]))
            if len(v.padstack.copper_layers) == 0:  # una vía nueva viene sin capas en su padstack
                capa = v.padstack._proto.copper_layers.add()
                capa.layer = BoardLayer.BL_F_Cu
                capa.shape = PadStackShape.PSS_CIRCLE
            v.diameter = _nm(n.ancho)
            v.drill_diameter = _nm(n.taladro)
            v.net = red
            out.append(v)
    return out


def aplicar(board, nuevos) -> int:
    """Agrega lo ruteado al PCB abierto en un solo paso de deshacer. Devuelve cuántos objetos agregó.
    Si algo falla a la mitad, se cancela todo (no queda nada a medias)."""
    if not nuevos:
        return 0
    redes = {r.name: r for r in board.get_nets()}
    objetos = a_kicad(nuevos, redes)
    commit = board.begin_commit()
    try:
        creados = board.create_items(objetos)
        try:  # grupo: desde KiCad 10 (kicad-python 0.7)
            from kipy.board_types import Group
            g = Group()
            g._proto.name = GRUPO
            g.items = creados
            board.create_items(g)
        except Exception:
            pass
        board.push_commit(commit, "Chip555 autoruta")
    except Exception:
        board.drop_commit(commit)
        raise
    return len(objetos)


def rutear_placa_abierta(board, proyecto: Path, incluir_criticas: bool = False, progreso=None,
                         tiempo_max: float | None = 300):
    """Foto de la placa abierta → ruteo con las reglas del proyecto y su chip555.toml. Devuelve (placa, resultado);
    todavía no cambia nada en KiCad (eso lo hace aplicar, si la persona dice que sí)."""
    from core import intencion as intencion_mod
    from core.ruteo import cli, modelo, rutear
    copia = foto(board, proyecto)
    placa = modelo.leer(copia)
    try:
        intento = intencion_mod.leer(copia.parent)
    except ValueError:
        intento = None
    cfg = (intento.ruteo if intento else {}) or {}
    criticas, anchos = cli.opciones(placa, intento, incluir_criticas or bool(cfg.get("incluir_criticas")))
    r = rutear.rutear(placa, no_tocar=[str(x) for x in cfg.get("no_tocar", [])],
                      redes=[str(x) for x in cfg.get("solo", [])] or None,
                      capas=[str(x) for x in cfg.get("capas", [])] or None,
                      criticas=criticas, anchos=anchos, progreso=progreso, tiempo_max=tiempo_max)
    return placa, r
