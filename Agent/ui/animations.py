import random
from PyQt6.QtGui import QPainter, QColor, QFont


def _px(p: QPainter, px: int, x, y, w, h, color: str):
    p.fillRect(int(x * px), int(y * px), int(w * px), int(h * px), QColor(color))


def dibujar_chip555(p: QPainter, px: int, estado: str, sub_estado: str, frame: int, walk_dir: int):
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    bx, by = 5, 13
    bob = 0

    if estado == "THINKING" and frame % 2 == 0:
        bob = -1
    elif estado == "IDLE" and sub_estado == "WALK" and frame % 2 == 0:
        bob = -1
    elif estado == "IDLE" and sub_estado == "ESD":
        bob = -3 if frame % 2 == 0 else -1
    elif estado == "DONE":
        bob = -2 if frame % 4 < 2 else 0
    elif estado == "IDLE" and sub_estado == "SALUDO":
        bob = -1 if frame % 4 < 2 else 0
    elif estado == "IDLE" and sub_estado == "SLEEP":
        bob = 3
    elif estado == "IDLE" and sub_estado == "NORMAL" and (frame % 20) in (0, 1):
        bob = -1

    # 1. Sombra en el piso
    if estado != "DRAG":
        sw = 14 if bob >= 0 else 10
        sx = bx + 2 + (14 - sw) // 2
        p.fillRect(sx * px, 24 * px, sw * px, 1 * px, QColor(0, 0, 0, 90))

    # 2. Patitas traseras
    if not (estado == "IDLE" and sub_estado == "SLEEP"):
        for i, ox in enumerate([3, 7, 11, 15]):
            paso = 0
            if estado == "DRAG":
                paso = -2 if (frame + i) % 2 == 0 else 1
            elif estado == "THINKING" or sub_estado == "WALK":
                paso = -1 if (frame + i + 1) % 2 == 0 else 0
            _px(p, px, bx + ox, by + 6 + bob, 1, 4 + paso, "#52525b")

    # 3. Cuerpo lateral DIP-8
    if estado == "ALERT":
        cuerpo = "#7f1d1d" if frame % 2 == 0 else "#450a0a"
        bisel_sup, bisel_inf = "#ef4444", "#2a0606"
    elif sub_estado == "ESD":
        cuerpo = "#1e3a8a" if frame % 2 == 0 else "#18181f"
        bisel_sup, bisel_inf = "#38bdf8", "#0c0c10"
    else:
        cuerpo, bisel_sup, bisel_inf = "#18181f", "#343442", "#0c0c10"

    _px(p, px, bx + 1, by + bob, 16, 1, bisel_sup)
    _px(p, px, bx, by + 1 + bob, 18, 5, cuerpo)
    _px(p, px, bx + 1, by + 6 + bob, 16, 1, bisel_inf)
    _px(p, px, bx, by + 3 + bob, 1, 2, "#09090b")

    # 4. Ojitos
    _dibujar_ojos(p, px, bx, by + bob, estado, sub_estado, frame, walk_dir)

    # 5. Patitas delanteras
    for i, ox in enumerate([2, 6, 10, 14]):
        if estado == "IDLE" and sub_estado == "SLEEP":
            _px(p, px, bx + ox, by + 6 + bob, 2, 1, "#a1a1aa")
            continue

        paso = 0
        if estado == "DRAG":
            paso = -2 if (frame + i) % 2 == 0 else 1
        elif estado == "THINKING" or sub_estado == "WALK":
            paso = -1 if (frame + i) % 2 == 0 else 0

        if estado == "IDLE" and sub_estado == "SALUDO" and i == 3:  # esa patita es el brazo que saluda
            _px(p, px, bx + ox, by + 6 + bob, 2, 1, "#ffffff")
            continue
        pin_c, hombro_c = "#d4d4d8", "#ffffff"
        if estado == "THINKING" and (frame % 4 == i):
            pin_c, hombro_c = "#38bdf8", "#bae6fd"
        elif estado == "ALERT":
            pin_c = "#facc15" if (frame + i) % 2 == 0 else "#ef4444"
            hombro_c = "#fef08a"

        _px(p, px, bx + ox, by + 6 + bob, 2, 1, hombro_c)
        _px(p, px, bx + ox, by + 7 + bob, 1, 4 + paso, pin_c)

    # 6. Props contextuales
    _dibujar_props(p, px, bx, by + bob, estado, sub_estado, frame)


def _dibujar_ojos(p, px, bx, by, estado, sub_estado, frame, walk_dir):
    if estado == "IDLE" and sub_estado == "SLEEP":
        _px(p, px, bx + 5, by + 3, 3, 1, "#a1a1aa")
        _px(p, px, bx + 11, by + 3, 3, 1, "#a1a1aa")
        return
    if sub_estado == "ESD" or estado == "DRAG":
        _px(p, px, bx + 4, by + 2, 3, 3, "#ffffff")
        _px(p, px, bx + 5, by + 3, 1, 1, "#09090b")
        _px(p, px, bx + 11, by + 2, 3, 3, "#ffffff")
        _px(p, px, bx + 12, by + 3, 1, 1, "#09090b")
        return
    if estado == "ALERT":
        _px(p, px, bx + 4, by + 2, 2, 1, "#ef4444")
        _px(p, px, bx + 5, by + 3, 2, 1, "#facc15")
        _px(p, px, bx + 12, by + 2, 2, 1, "#ef4444")
        _px(p, px, bx + 11, by + 3, 2, 1, "#facc15")
        return
    if estado == "IDLE" and sub_estado == "SALUDO":  # ojitos contentos (^ ^)
        for x in (5, 11):
            _px(p, px, bx + x, by + 2, 2, 1, "#f4f4f5")
            _px(p, px, bx + x - 1, by + 3, 1, 1, "#f4f4f5")
            _px(p, px, bx + x + 2, by + 3, 1, 1, "#f4f4f5")
        return
    if estado == "DONE":
        _px(p, px, bx + 5, by + 2, 2, 1, "#4ade80")
        _px(p, px, bx + 4, by + 3, 1, 1, "#4ade80")
        _px(p, px, bx + 7, by + 3, 1, 1, "#4ade80")
        _px(p, px, bx + 11, by + 2, 2, 1, "#4ade80")
        _px(p, px, bx + 10, by + 3, 1, 1, "#4ade80")
        _px(p, px, bx + 13, by + 3, 1, 1, "#4ade80")
        return

    parpadeo = (estado == "IDLE" and frame % 26 == 0)
    color = "#38bdf8" if estado == "THINKING" else "#f4f4f5"
    mirada = 1 if (estado == "THINKING" and (frame // 2) % 2 == 0) else 0
    if sub_estado == "WALK" and walk_dir < 0:
        mirada = -1

    if parpadeo:
        _px(p, px, bx + 5, by + 3, 2, 1, color)
        _px(p, px, bx + 11, by + 3, 2, 1, color)
    else:
        _px(p, px, bx + 5 + mirada, by + 2, 2, 2, color)
        _px(p, px, bx + 11 + mirada, by + 2, 2, 2, color)


def _dibujar_props(p, px, bx, by, estado, sub_estado, frame):
    if estado == "THINKING" and sub_estado == "CAPACITOR":
        ciclo = frame % 14
        cx, cy = bx + 7, by - 8
        if ciclo < 6:
            _px(p, px, cx, cy, 4, 5, "#0284c7")
            _px(p, px, cx, cy, 4, 1, "#e4e4e7")
            _px(p, px, cx + 2, cy + 1, 1, 4, "#bae6fd")
            _px(p, px, cx + 1, cy + 5, 1, 2, "#a1a1aa")
            _px(p, px, cx + 2, cy + 5, 1, 2, "#a1a1aa")
        elif ciclo < 10:
            c_body = "#38bdf8" if ciclo % 2 == 0 else "#facc15"
            _px(p, px, cx - 1, cy - 1, 6, 6, c_body)
            _px(p, px, cx - 1, cy - 1, 6, 1, "#ffffff")
            _px(p, px, cx + 1, cy + 5, 1, 2, "#a1a1aa")
            _px(p, px, cx + 3, cy + 5, 1, 2, "#a1a1aa")
        else:
            r = ciclo - 9
            ox, oy = cx + 2, cy + 2
            for dx, dy in [(-r, -r), (r, -r), (-r, r), (r, r), (0, -r - 1), (r + 1, 0), (-r - 1, 0)]:
                _px(p, px, ox + dx, oy + dy, 1, 1, random.choice(["#facc15", "#38bdf8", "#ffffff"]))

    elif estado == "THINKING" and sub_estado == "HACKER":
        lx, ly = bx + 19, by + 5
        _px(p, px, lx, ly + 4, 5, 1, "#a1a1aa")
        _px(p, px, lx + 4, ly, 1, 4, "#52525b")
        _px(p, px, lx + 3, ly + 1, 1, 3, "#38bdf8" if frame % 2 == 0 else "#7dd3fc")

    elif estado == "THINKING" and sub_estado == "CABLES":
        acerca = 1 if (frame % 6) >= 3 else 0
        cy = by - 5
        _px(p, px, bx - 1, cy + 2, 2, 1, "#ef4444")
        _px(p, px, bx + 1, cy + 1, 3, 1, "#ef4444")
        _px(p, px, bx + 4 + acerca, cy + 1, 2, 1, "#e4e4e7")
        _px(p, px, bx + 17, cy + 2, 2, 1, "#3f3f46")
        _px(p, px, bx + 14, cy + 1, 3, 1, "#3f3f46")
        _px(p, px, bx + 12 - acerca, cy + 1, 2, 1, "#e4e4e7")
        if acerca == 1:
            _px(p, px, bx + 8, cy, 2, 1, "#facc15")
            _px(p, px, bx + 7, cy + 1, 4, 1, "#38bdf8")
            _px(p, px, bx + 8, cy + 2, 2, 1, "#ffffff")

    elif estado == "THINKING" and sub_estado == "DATASHEET":
        dx, dy = bx + 19, by + 1
        _px(p, px, dx, dy, 6, 8, "#f4f4f5")
        _px(p, px, dx + 1, dy + 1, 4, 1, "#a1a1aa")
        _px(p, px, dx + 1, dy + 3, 4, 1, "#a1a1aa")
        _px(p, px, dx + 1, dy + 5, 3, 1, "#a1a1aa")
        ly = dy + 1 + (frame % 3)
        lx = dx + 1
        _px(p, px, lx, ly, 4, 1, "#27272a")
        _px(p, px, lx, ly + 3, 4, 1, "#27272a")
        _px(p, px, lx, ly, 1, 4, "#27272a")
        _px(p, px, lx + 3, ly, 1, 4, "#27272a")
        _px(p, px, lx + 1, ly + 1, 2, 2, "#7dd3fc")
        _px(p, px, lx + 4, ly + 4, 1, 1, "#b45309")
        _px(p, px, lx + 5, ly + 5, 1, 1, "#92400e")

    elif estado == "DONE" and sub_estado == "LED":
        _px(p, px, bx + 8, by - 5, 2, 3, "#4ade80")
        _px(p, px, bx + 7, by - 6, 4, 1, "#bbf7d0")

    elif estado == "ALERT":
        for i in range(4):
            sy = by - 2 - ((frame + i * 2) % 8)
            sx = bx + 6 + ((i * 3 + frame) % 6)
            _px(p, px, sx, sy, 2, 2, "#71717a" if i % 2 == 0 else "#a1a1aa")
        for _ in range(4):
            _px(p, px, bx + random.randint(-2, 19), by + random.randint(-2, 10),
                1, 1, random.choice(["#facc15", "#ef4444", "#ffffff"]))

    elif estado == "IDLE" and sub_estado == "SLEEP":
        p.setPen(QColor("#a1a1aa"))
        p.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        off = (frame // 3) % 3
        p.drawText((bx + 15) * px, (by - 2 - off) * px, "zZz")

    elif estado == "IDLE" and sub_estado == "SOLDER":
        _px(p, px, bx + 19, by + 10, 5, 1, "#16a34a")
        _px(p, px, bx + 21, by + 9, 2, 1, "#e4e4e7")
        _px(p, px, bx + 25, by + 3, 2, 2, "#2563eb")
        _px(p, px, bx + 24, by + 5, 2, 1, "#1d4ed8")
        _px(p, px, bx + 23, by + 6, 1, 2, "#a1a1aa")
        _px(p, px, bx + 22, by + 8, 1, 1, "#fb923c" if frame % 2 == 0 else "#ef4444")
        hy = by + 6 - (frame % 4)
        _px(p, px, bx + 20 + (frame % 2), hy, 1, 1, "#e4e4e7")

    elif estado == "IDLE" and sub_estado == "MULTIMETER":
        mx, my = bx + 19, by + 3
        _px(p, px, mx, my, 6, 8, "#eab308")
        _px(p, px, mx + 1, my + 1, 4, 2, "#3f3f46")
        _px(p, px, mx + 2, my + 4, 2, 2, "#18181b")
        _px(p, px, mx + 1, my + 8, 1, 2, "#ef4444")
        _px(p, px, mx + 4, my + 8, 1, 2, "#18181b")
        if (frame // 2) % 2 == 0:
            p.setPen(QColor("#facc15"))
            p.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
            p.drawText((bx + 15) * px, (by + 1) * px, "BEEP!")

    elif estado == "IDLE" and sub_estado == "ESD":
        _px(p, px, bx + 9, by - 7, 1, 3, "#38bdf8")
        _px(p, px, bx + 8, by - 4, 2, 1, "#ffffff")
        _px(p, px, bx + 8, by - 3, 1, 3, "#38bdf8")

    elif estado == "IDLE" and sub_estado == "SALUDO":
        # la patita delantera derecha levantada, de un lado al otro; la mano naranja como el punto del pin 1
        if (frame // 2) % 2 == 0:
            _px(p, px, bx + 17, by + 5, 1, 1, "#a1a1aa")
            _px(p, px, bx + 18, by, 1, 5, "#a1a1aa")
            _px(p, px, bx + 18, by - 2, 2, 2, "#f97316")
        else:
            for k in range(5):
                _px(p, px, bx + 17 + k, by + 5 - k, 1, 1, "#a1a1aa")
            _px(p, px, bx + 22, by - 1, 2, 2, "#f97316")

    elif estado == "IDLE" and sub_estado == "COFFEE":
        cx, cy = bx + 20, by + 4
        _px(p, px, cx, cy, 4, 4, "#f4f4f5")
        _px(p, px, cx + 4, cy + 1, 1, 2, "#d4d4d8")
        _px(p, px, cx + 1, cy, 2, 1, "#78350f")
        sy = cy - 2 - (frame % 3)
        _px(p, px, cx + 1 + (frame % 2), sy, 1, 1, "#a1a1aa")