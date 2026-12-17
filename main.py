"""Night Watch - retro-futuristic mission patch for an autonomous
night-shift AI operator. Pure stdlib: draws a flat-vector circular
patch (robot sentinel, server towers, crescent radar moon) at 2x and
box-downsamples to a deterministic 1024x1024 PNG.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersample factor
W = 1024 * SS
H = 1024 * SS

# Palette: midnight navy, cream, mustard, teal. Flat, no gradients.
BG = (16, 20, 28)           # charcoal surround
CREAM = (242, 230, 200)     # patch border / lettering
NAVY = (16, 38, 63)         # patch field
NAVY_DARK = (10, 26, 44)    # visor / panels
MUSTARD = (217, 164, 65)    # moon, eye, sweep
MUSTARD_DIM = (196, 143, 52)
TEAL = (62, 214, 197)       # status lights
TOWER = (30, 80, 96)        # server towers, lifted off the navy field
CONSOLE = (18, 51, 63)

buf = bytearray(bytes(BG) * (W * H))


def S(v):
    return v * SS


def span(y, x0, x1, color):
    """Fill one horizontal run (supersampled coords), clipped."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(math.ceil(x0)))
    x1 = min(W - 1, int(math.floor(x1)))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def circle(cx, cy, r, color):
    cx, cy, r = S(cx), S(cy), S(r)
    for y in range(int(cy - r), int(cy + r) + 1):
        dy = y - cy
        dx = math.sqrt(max(0.0, r * r - dy * dy))
        span(y, cx - dx, cx + dx, color)


def ring(cx, cy, r, width, color):
    cx, cy, r, width = S(cx), S(cy), S(r), S(width)
    ro, ri = r + width / 2, r - width / 2
    for y in range(int(cy - ro), int(cy + ro) + 1):
        dy = y - cy
        dxo = math.sqrt(max(0.0, ro * ro - dy * dy))
        if abs(dy) < ri:
            dxi = math.sqrt(ri * ri - dy * dy)
            span(y, cx - dxo, cx - dxi, color)
            span(y, cx + dxi, cx + dxo, color)
        else:
            span(y, cx - dxo, cx + dxo, color)


def rect(x0, y0, x1, y1, color):
    for y in range(int(S(y0)), int(S(y1)) + 1):
        span(y, S(x0), S(x1), color)


def rounded_rect(x0, y0, x1, y1, rad, color):
    for yy in range(int(S(y0)), int(S(y1)) + 1):
        y = yy / SS
        if y < y0 + rad:
            dy = (y0 + rad) - y
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy))
        elif y > y1 - rad:
            dy = y - (y1 - rad)
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy))
        else:
            inset = 0.0
        span(yy, S(x0 + inset), S(x1 - inset), color)


def polygon(points, color):
    pts = [(S(x), S(y)) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, xs[i], xs[i + 1], color)


def thick_line(p1, p2, width, color):
    """Capsule segment (round caps) in 1024-space coords."""
    x1, y1 = S(p1[0]), S(p1[1])
    x2, y2 = S(p2[0]), S(p2[1])
    hw = S(width) / 2
    dx, dy = x2 - x1, y2 - y1
    length2 = dx * dx + dy * dy or 1.0
    for y in range(int(min(y1, y2) - hw - 1), int(max(y1, y2) + hw + 2)):
        if y < 0 or y >= H:
            continue
        for x in range(int(min(x1, x2) - hw - 1), int(max(x1, x2) + hw + 2)):
            if x < 0 or x >= W:
                continue
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length2))
            px, py = x1 + t * dx, y1 + t * dy
            if (x - px) ** 2 + (y - py) ** 2 <= hw * hw:
                i = (y * W + x) * 3
                buf[i:i + 3] = bytes(color)


def crescent(cx, cy, r_out, cut_cy, r_cut, color):
    """Disc with an offset disc removed: horns-up crescent bowl."""
    cx, cy, r_out = S(cx), S(cy), S(r_out)
    cut_cy, r_cut = S(cut_cy), S(r_cut)
    for y in range(int(cy - r_out), int(cy + r_out) + 1):
        dy = y - cy
        dxo = math.sqrt(max(0.0, r_out * r_out - dy * dy))
        dyc = y - cut_cy
        if abs(dyc) < r_cut:
            dxc = math.sqrt(r_cut * r_cut - dyc * dyc)
            if dxc < dxo:
                span(y, cx - dxo, cx - dxc, color)
                span(y, cx + dxc, cx + dxo, color)
            # else the cut disc swallows this whole row: draw nothing,
            # otherwise the crescent fills in as a full disc.
            continue
        span(y, cx - dxo, cx + dxo, color)


def arc(cx, cy, r, width, a0_deg, a1_deg, color):
    """Thin radar sweep arc; angles in degrees, 0 = east, clockwise."""
    cx, cy, r, hw = S(cx), S(cy), S(r), S(width) / 2
    ro = r + hw
    for y in range(int(cy - ro), int(cy + ro) + 1):
        for x in range(int(cx - ro), int(cx + ro) + 1):
            dx, dy = x - cx, y - cy
            d = math.hypot(dx, dy)
            if abs(d - r) <= hw:
                ang = math.degrees(math.atan2(dy, dx)) % 360
                if a0_deg % 360 <= ang <= a1_deg % 360 or (
                        a0_deg % 360 > a1_deg % 360
                        and (ang >= a0_deg % 360 or ang <= a1_deg % 360)):
                    if 0 <= x < W and 0 <= y < H:
                        i = (y * W + x) * 3
                        buf[i:i + 3] = bytes(color)


# --- Hand-drawn geometric glyphs -------------------------------------------
# Each glyph: list of polylines in a unit box, x right, y down.
GLYPHS = {
    "N": [[(0.08, 1.0), (0.08, 0.0), (0.92, 1.0), (0.92, 0.0)]],
    "I": [[(0.5, 0.0), (0.5, 1.0)], [(0.15, 0.0), (0.85, 0.0)],
          [(0.15, 1.0), (0.85, 1.0)]],
    "G": [[(0.92, 0.28), (0.66, 0.04), (0.34, 0.04), (0.08, 0.30),
           (0.08, 0.70), (0.34, 0.96), (0.70, 0.96), (0.94, 0.74),
           (0.94, 0.54), (0.56, 0.54)]],
    "H": [[(0.08, 0.0), (0.08, 1.0)], [(0.92, 0.0), (0.92, 1.0)],
          [(0.08, 0.5), (0.92, 0.5)]],
    "T": [[(0.04, 0.0), (0.96, 0.0)], [(0.5, 0.0), (0.5, 1.0)]],
    "W": [[(0.02, 0.0), (0.22, 1.0), (0.5, 0.32), (0.78, 1.0),
           (0.98, 0.0)]],
    "A": [[(0.04, 1.0), (0.5, 0.0), (0.96, 1.0)],
          [(0.24, 0.66), (0.76, 0.66)]],
    "C": [[(0.92, 0.26), (0.64, 0.04), (0.34, 0.04), (0.08, 0.30),
           (0.08, 0.70), (0.34, 0.96), (0.64, 0.96), (0.92, 0.74)]],
    "0": [[(0.28, 0.02), (0.72, 0.02), (0.94, 0.26), (0.94, 0.74),
           (0.72, 0.98), (0.28, 0.98), (0.06, 0.74), (0.06, 0.26),
           (0.28, 0.02)]],
    "3": [[(0.14, 0.04), (0.72, 0.04), (0.92, 0.28), (0.66, 0.48),
           (0.36, 0.48)],
          [(0.66, 0.48), (0.92, 0.70), (0.72, 0.96), (0.14, 0.96)]],
    "R": [[(0.10, 1.0), (0.10, 0.0), (0.64, 0.0), (0.92, 0.24),
           (0.64, 0.50), (0.10, 0.50)],
          [(0.52, 0.50), (0.96, 1.0)]],
    "S": [[(0.90, 0.22), (0.62, 0.02), (0.26, 0.06), (0.08, 0.30),
           (0.30, 0.50), (0.74, 0.56), (0.92, 0.76), (0.64, 0.98),
           (0.14, 0.94)]],
    " ": [],
}


def arc_text(text, radius, glyph_w, glyph_h, step_deg, top, color):
    """Lettering on a circular arc. Top text reads left-to-right over
    the crown; bottom text sits under the emblem, tops to centre."""
    cx = cy = 512.0
    n = len(text)
    stroke = glyph_h * 0.20
    for idx, ch in enumerate(text):
        offset = (idx - (n - 1) / 2.0) * step_deg
        if top:
            theta = math.radians(-90.0 + offset)
        else:
            theta = math.radians(90.0 - offset)
        radial = (math.cos(theta), math.sin(theta))
        tangent_cw = (-math.sin(theta), math.cos(theta))
        if top:
            right = tangent_cw
            down = (-radial[0], -radial[1])
        else:
            right = (-tangent_cw[0], -tangent_cw[1])
            down = radial
        centre = (cx + radius * radial[0], cy + radius * radial[1])

        def place(u, v):
            # u, v in glyph units -> canvas point
            lx = (u - 0.5) * glyph_w
            ly = (v - 0.5) * glyph_h
            return (centre[0] + lx * right[0] + ly * down[0],
                    centre[1] + lx * right[1] + ly * down[1])

        for line in GLYPHS[ch]:
            for a, b in zip(line, line[1:]):
                thick_line(place(*a), place(*b), stroke, color)


def tower(x0, flip):
    """Stepped server tower; flip mirrors it for the right side."""
    def X(x):
        return 1024 - x if flip else x
    # stepped silhouette: wide base tier, narrower top tier
    pts = [(X(x0), 772), (X(x0), 520), (X(x0 + 26), 520),
           (X(x0 + 26), 438), (X(x0 + 82), 438), (X(x0 + 82), 520),
           (X(x0 + 96), 520), (X(x0 + 96), 772)]
    polygon(pts, TOWER)
    # cream edge on the inner side so the silhouette separates
    thick_line((X(x0 + 96), 524), (X(x0 + 96), 768), 6, CREAM)
    thick_line((X(x0 + 26), 442), (X(x0 + 82), 442), 6, CREAM)
    # status lights + slots
    mid = X(x0 + 54)
    for i, y in enumerate((492, 586, 668)):
        circle(mid, y, 10, TEAL if i != 1 else MUSTARD)
    for y in (540, 626, 712):
        thick_line((X(x0 + 22), y), (X(x0 + 86), y), 7, NAVY_DARK)


def draw():
    cx = cy = 512.0
    # Patch: thick cream border, midnight field, fine mustard rule.
    circle(cx, cy, 474, CREAM)
    circle(cx, cy, 440, NAVY)
    ring(cx, cy, 428, 5, MUSTARD_DIM)

    # Crescent moon bowl framing the robot; inner curve = radar dish.
    crescent(cx, 545, 285, 450, 250, MUSTARD_DIM)
    # One radar sweep arc from the eye, crossing both towers.
    arc(cx, 455, 238, 7, 188, 352, MUSTARD)

    tower(282, False)
    tower(282, True)

    # Robot sentinel, facing the viewer.
    thick_line((512, 392), (512, 348), 10, CREAM)       # antenna stem
    circle(512, 338, 15, MUSTARD)                        # antenna lamp
    circle(424, 458, 20, TEAL)                           # ear knobs
    circle(600, 458, 20, TEAL)
    rounded_rect(432, 386, 592, 528, 34, CREAM)          # head
    rounded_rect(456, 420, 568, 490, 30, NAVY_DARK)      # visor
    circle(512, 455, 27, MUSTARD)                        # the one big eye
    circle(512, 455, 11, NAVY_DARK)                      # pupil
    for i in range(3):                                   # mouth grille
        x = 486 + i * 26
        thick_line((x, 503), (x, 517), 7, NAVY)
    rect(488, 528, 536, 552, CREAM)                      # neck
    polygon([(424, 552), (600, 552), (622, 690), (402, 690)], CREAM)
    rounded_rect(468, 584, 556, 652, 14, NAVY_DARK)      # chest panel
    circle(492, 618, 12, TEAL)
    thick_line((520, 618), (542, 618), 10, MUSTARD)

    # Low console silhouette in front.
    polygon([(348, 692), (676, 692), (706, 784), (318, 784)], CONSOLE)
    thick_line((348, 692), (676, 692), 9, MUSTARD)
    rounded_rect(404, 716, 492, 756, 8, TEAL)            # left screen
    rounded_rect(532, 716, 620, 756, 8, NAVY_DARK)       # right screen
    for i, x in enumerate((552, 576, 600)):
        circle(x, 736, 8, MUSTARD if i == 1 else TEAL)
    thick_line((420, 736), (476, 736), 8, NAVY_DARK)

    # Ground rule under the console only, clear of the bottom lettering.
    thick_line((372, 798), (652, 798), 8, CREAM)

    # Side separator diamonds between the two text arcs.
    for x in (140, 884):
        polygon([(x, 492), (x + 18, 512), (x, 532), (x - 18, 512)],
                MUSTARD)

    # Curved lettering, hand-drawn glyphs.
    arc_text("NIGHT WATCH", 380, 54, 76, 9.4, True, CREAM)
    arc_text("0300 HRS", 380, 54, 76, 9.4, False, CREAM)


def downsample():
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        base = y * 1024 * 3
        for x in range(1024):
            i0 = row0 + 2 * x * 3
            i1 = row1 + 2 * x * 3
            o = base + x * 3
            for c in range(3):
                out[o + c] = (buf[i0 + c] + buf[i0 + 3 + c]
                              + buf[i1 + c] + buf[i1 + 3 + c] + 2) // 4
    return bytes(out)


def write_png(path, pixels):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        raw += pixels[y * 1024 * 3:(y + 1) * 1024 * 3]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    draw()
    pixels = downsample()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        write_png(os.path.join(out_dir, "entry.png"), pixels)
    except OSError:
        write_png("entry.png", pixels)


if __name__ == "__main__":
    main()
