"""Placas de juguete para los tests del autorruteador, escritas a mano (sin KiCad).

40 × 30 mm, dos capas: un SOIC-8, tres resistencias/capacitores 0603 (uno girado 90°), un conector de 3 pines
pasante, un agujero sin cobre y una pista que ya ruteó "la persona" (VCC, desde J1.1). Formatos:
  kicad9  → (version 20241229), uuid entre comillas, tabla de redes numeradas
  kicad6  → (version 20211014), tstamp, tabla de redes numeradas
  kicad10 → (version 20260206), redes por nombre, sin tabla
"""
REDES = ["", "VCC", "GND", "SIG", "OUT", "CRUZA", "FINO"]

# (ref, x, y, ángulo, [(número, x, y, tipo, forma, ancho, alto, red)])
SOIC = [(str(n), -2.7, -1.905 + 1.27 * (n - 1), "smd", "rect", 1.55, 0.6, r)
        for n, r in zip(range(1, 5), ["CRUZA", "SIG", "", "GND"])] + \
       [(str(n), 2.7, 1.905 - 1.27 * (n - 5), "smd", "rect", 1.55, 0.6, r)
        for n, r in zip(range(5, 9), ["", "OUT", "CRUZA", "VCC"])]
HUELLAS = [
    ("U1", 20, 15, 0, SOIC),
    ("R1", 8, 8, 0, [("1", -0.8, 0, "smd", "roundrect", 0.9, 0.95, "VCC"),
                     ("2", 0.8, 0, "smd", "roundrect", 0.9, 0.95, "SIG")]),
    ("R2", 32, 8, 90, [("1", -0.8, 0, "smd", "roundrect", 0.9, 0.95, "SIG"),
                       ("2", 0.8, 0, "smd", "roundrect", 0.9, 0.95, "OUT")]),
    ("C1", 8, 22, 0, [("1", -0.8, 0, "smd", "roundrect", 0.9, 0.95, "VCC"),
                      ("2", 0.8, 0, "smd", "roundrect", 0.9, 0.95, "GND")]),
    ("J1", 34, 22, 0, [("1", 0, -2.54, "thru_hole", "rect", 1.7, 1.7, "VCC"),
                       ("2", 0, 0, "thru_hole", "circle", 1.7, 1.7, "OUT"),
                       ("3", 0, 2.54, "thru_hole", "circle", 1.7, 1.7, "GND")]),
]
# pista de la persona: VCC desde J1.1 hacia la izquierda
PISTA_PERSONA = ((34.0, 19.46), (29.0, 19.46))

# chip de paso fino (QFN de 0,5 mm) para probar la salida de pads encerrados
QFN = [(str(n), -1.45, -1.0 + 0.5 * (n - 1), "smd", "roundrect", 0.8, 0.25, "FINO" if n == 3 else "")
       for n in range(1, 6)]


def _red(nombre, fmt):
    if fmt == "kicad10":
        return f'(net "{nombre}")'
    return f'(net {REDES.index(nombre)} "{nombre}")' if nombre else "(net 0 \"\")"


def _ref_red(nombre, fmt):
    return f'(net "{nombre}")' if fmt == "kicad10" else f"(net {REDES.index(nombre)})"


def _id(n, fmt):
    u = f"00000000-0000-0000-0000-{n:012d}"
    return f"(tstamp {u})" if fmt == "kicad6" else f'(uuid "{u}")'


def placa(fmt="kicad9", con_qfn=False) -> str:
    version = {"kicad9": 20241229, "kicad6": 20211014, "kicad10": 20260206}[fmt]
    t = "\t" if fmt != "kicad6" else "  "
    out = [f"(kicad_pcb (version {version}) (generator \"pcbnew\")",
           f'{t}(layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))']
    if fmt != "kicad10":
        out += [f'{t}(net {i} "{n}")' for i, n in enumerate(REDES)]
    k = 1
    huellas = HUELLAS + ([("U2", 16, 25, 0, QFN), ("R9", 26, 26, 0, [
        ("1", -0.8, 0, "smd", "roundrect", 0.9, 0.95, "FINO"), ("2", 0.8, 0, "smd", "roundrect", 0.9, 0.95, "")])]
        if con_qfn else [])
    for ref, x, y, ang, pads in huellas:
        out.append(f'{t}(footprint "Lib:{ref}" (layer "F.Cu") {_id(k, fmt)} (at {x} {y}{" " + str(ang) if ang else ""})')
        k += 1
        out.append(f'{t}{t}(property "Reference" "{ref}")')
        for num, px, py, tipo, forma, w, h, red in pads:
            capas = '"*.Cu" "*.Mask"' if tipo == "thru_hole" else '"F.Cu" "F.Paste" "F.Mask"'
            taladro = " (drill 1)" if tipo == "thru_hole" else ""
            angulo = f" {ang}" if ang else ""
            red_txt = f" {_red(red, fmt)}" if red else ""
            out.append(f'{t}{t}(pad "{num}" {tipo} {forma} (at {px} {py}{angulo}) (size {w} {h}){taladro} '
                       f'(layers {capas}){red_txt} {_id(k, fmt)})')
            k += 1
        out.append(f"{t})")
    out.append(f'{t}(footprint "MountingHole" (layer "F.Cu") {_id(k, fmt)} (at 3 3)')
    out.append(f'{t}{t}(property "Reference" "H1")')
    out.append(f'{t}{t}(pad "" np_thru_hole circle (at 0 0) (size 2 2) (drill 2) (layers "*.Cu" "*.Mask") '
               f'{_id(k + 1, fmt)})')
    out.append(f"{t})")
    out.append(f'{t}(gr_rect (start 0 0) (end 40 30) (stroke (width 0.1) (type default)) (fill none) '
               f'(layer "Edge.Cuts") {_id(k + 2, fmt)})')
    (ax, ay), (bx, by) = PISTA_PERSONA
    out.append(f'{t}(segment (start {ax} {ay}) (end {bx} {by}) (width 0.25) (layer "F.Cu") '
               f'{_ref_red("VCC", fmt)} {_id(k + 3, fmt)})')
    out.append(")")
    return "\n".join(out) + "\n"


PRO = """{
  "board": {"design_settings": {"rules": {"min_clearance": 0.2, "min_copper_edge_clearance": 0.3}}},
  "net_settings": {
    "classes": [
      {"name": "Default", "clearance": 0.2, "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3},
      {"name": "Power", "clearance": 0.25, "track_width": 0.5, "via_diameter": 0.8, "via_drill": 0.4}
    ],
    "netclass_assignments": {"VCC": "Power"},
    "netclass_patterns": [{"netclass": "Power", "pattern": "PWR_*"}]
  }
}
"""


def escribir(carpeta, fmt="kicad9", con_pro=True, con_qfn=False):
    pcb = carpeta / "juguete.kicad_pcb"
    with open(pcb, "w", encoding="utf-8", newline="") as f:
        f.write(placa(fmt, con_qfn))
    if con_pro:
        (carpeta / "juguete.kicad_pro").write_text(PRO, encoding="utf-8")
    return pcb
