"""The Isotopez face print: the flat artwork tools/render_pedal.py lays on the 3D box.

    python tools/face_paint.py            writes tools/chassis/face.png (the texture) and face_look.png (a quick look)

Laid out like the waveshaping bit crusher it recreates (positions in face_geom.py), drawn by us from code:
- a warning-yellow enamel box, black and signal-red print;
- the wordmark ISOTOPEZ in our own blocky pixel letters (5 x 7 cells, black with a red offset shadow), the jack names
  along the top edge;
- the knob names, the BITS scale (1, 8, 12, GATE), the button names and the line that joins BANK and TABLE under MORPH;
- the WAVETABLE and COUNT display windows framed in red, the CV matrix (two LED columns, the eight destinations),
  a red radiation trefoil, a dashed line from the ACTIVATE lamp to its switch, the footswitch name plates;
- red and black pixel cascades in two corners, and the Greasy.wtf mark.
Everything is drawn from code with fixed seeds. Nothing is traced or copied. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_ARCHIVO = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")

YELLOW = (240, 224, 38)                              # the enamel (the 3D box's walls use the same colour)
INK = (22, 20, 18)                                   # the black print
RED = (212, 34, 28)                                  # the red print
RED_DEEP = (150, 18, 16)


def value_noise(w, h, cell, rng):
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0


def font(path, size):
    return ImageFont.truetype(path, int(round(size * K)))


def P(pts):
    return [(x * K, y * K) for x, y in pts]


class Canvas:
    def __init__(self, base):
        self.im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def refresh(self):
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def text(self, xy, s, size, fill=INK, path=FONT_ARCHIVO, track=0.0, anchor="mm", alpha=255):
        f = font(path, size)
        ws = [self.d.textlength(ch, font=f) for ch in s]
        total = sum(ws) + track * K * (len(s) - 1)
        x = xy[0] * K - (total / 2 if anchor[0] == "m" else (total if anchor[0] == "r" else 0))
        for ch, w_ in zip(s, ws):
            self.d.text((x, xy[1] * K), ch, font=f, fill=tuple(fill) + (alpha,), anchor="l" + anchor[1])
            x += w_ + track * K
        return total / K

    def line(self, pts, w=1.0, fill=INK, alpha=255):
        self.d.line(P(pts), fill=tuple(fill) + (alpha,), width=max(1, int(round(w * K))), joint="curve")

    def disc(self, cx, cy, r, fill, alpha=255):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], fill=tuple(fill) + (alpha,))

    def ring(self, cx, cy, r, w, fill, alpha=255):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], outline=tuple(fill) + (alpha,),
                       width=max(1, int(round(w * K))))

    def rect(self, box, fill=None, outline=None, w=1.0, r=0.0):
        self.d.rounded_rectangle([v * K for v in box], radius=r * K, fill=None if fill is None else tuple(fill) + (255,),
                                 outline=None if outline is None else tuple(outline) + (255,), width=max(1, int(round(w * K))))

    def poly(self, pts, fill, alpha=255):
        self.d.polygon(P(pts), fill=tuple(fill) + (alpha,))


# ----------------------------------------------------------------------------------------------------------------
# Ground: yellow enamel with a faint orange peel
# ----------------------------------------------------------------------------------------------------------------
def ground():
    w, h = G.FW * K, G.FH * K
    rng = np.random.default_rng(91)
    peel = (value_noise(w, h, 3, rng) - 0.5) * 0.025 + (value_noise(w, h, 40, rng) - 0.5) * 0.03
    return np.array(YELLOW, np.float32)[None, None, :] * (1.0 + peel)[..., None]


# ----------------------------------------------------------------------------------------------------------------
# Our pixel letters: 5 x 7 cells
# ----------------------------------------------------------------------------------------------------------------
GLYPHS = {
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
}


def pixel_word(c, word, cx, cy, cell, gap=0.16, shadow=(1.0, 1.0)):
    """Blocky letters, every cell a small square: a red shadow offset down-right, black on top."""
    n = len(word)
    wcells = n * 5 + (n - 1) * 1.4
    x0 = cx - wcells * cell / 2
    y0 = cy - 7 * cell / 2
    for layer, (dx, dy, col) in enumerate(((shadow[0] * cell * 0.42, shadow[1] * cell * 0.42, RED), (0, 0, INK))):
        for li, ch in enumerate(word):
            gx = x0 + li * 6.4 * cell
            for r, row in enumerate(GLYPHS[ch]):
                for k, bit in enumerate(row):
                    if bit == "#":
                        x, y = gx + k * cell + dx, y0 + r * cell + dy
                        c.rect((x + gap * cell / 2, y + gap * cell / 2, x + cell - gap * cell / 2, y + cell - gap * cell / 2), fill=col)


def cascade(c, box, corner, seed, cell=7.0, dens=0.95):
    """A pixel cascade: red squares (a few black) thinning out from one corner of the box, like falling counts."""
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = box
    nx, ny = int((x1 - x0) // cell), int((y1 - y0) // cell)
    for j in range(ny):
        for i in range(nx):
            fx = i / max(1, nx - 1)
            fy = j / max(1, ny - 1)
            if corner == "tl":
                d = 0.55 * fx + 0.45 * fy
            elif corner == "l":
                d = fx * 1.1 + abs(fy - 0.5) * 0.7
            else:  # "r": thins out towards the left and the top / bottom
                d = (1.0 - fx) * 1.1 + abs(fy - 0.5) * 0.7
            if rng.random() < dens * max(0.0, 1.0 - d) ** 1.4:
                col = INK if rng.random() < 0.16 else RED
                x, y = x0 + i * cell, y0 + j * cell
                g = cell * 0.14
                c.rect((x + g, y + g, x + cell - g, y + cell - g), fill=col)


def trefoil(c, cx, cy, R, col=RED):
    """The radiation trefoil: a centre disc and three 60-degree blades, one pointing down."""
    c.disc(cx, cy, R * 0.2, col)
    for centre in (90.0, 210.0, 330.0):
        pts = []
        for k in range(25):
            a = math.radians(centre - 30 + 60 * k / 24)
            pts.append((cx + R * math.cos(a), cy + R * math.sin(a)))
        for k in range(25):
            a = math.radians(centre + 30 - 60 * k / 24)
            pts.append((cx + R * 0.32 * math.cos(a), cy + R * 0.32 * math.sin(a)))
        c.poly(pts, col)


def dashed(c, a, b, dash=4.0, gap=3.0, w=1.2, col=RED):
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    t = 0.0
    while t < L:
        e = min(L, t + dash)
        c.line([(a[0] + ux * t, a[1] + uy * t), (a[0] + ux * e, a[1] + uy * e)], w, col)
        t = e + gap


def bezel(c, x, y, r):
    """The dark ring an LED or a button sits in (the 3D part stands in it)."""
    c.disc(x, y, r + 1.3, (24, 18, 14))


# ----------------------------------------------------------------------------------------------------------------
def paint():
    c = Canvas(ground())
    # jack names along the top edge (the jacks stand out of the back wall above them)
    for (frac, _), name in zip(G.JACKS, ("OUTPUT", "INPUT", "CV/EXP 1", "CV/EXP 2", "9VDC", "MIDI IN")):
        c.text((frac * G.FW, 17), name, 8.6, INK, FONT_SEMI, 0.6)
    c.text((0.76 * G.FW, 26.5), "300 mA", 6.6, INK, FONT_SEMI, 0.4)
    c.line([(14, 32), (586, 32)], 0.8, INK, 120)

    # the wordmark and the cascades
    pixel_word(c, "ISOTOPEZ", G.WORD_C[0], G.WORD_C[1], 5.4)
    cascade(c, (12, 40, 78, 208), "l", 7, 6.6)
    cascade(c, (536, 330, 592, 408), "r", 11, 6.6)

    # knob names
    for k, (u, v, r) in G.KNOBS.items():
        name = {"Samples": "SMPLS"}.get(k, k.upper())
        c.text((u, v - r - 17), name, 11.2, INK, FONT_ARCHIVO, 0.6)
    # the BITS scale: 1 (min), 8 (half way), 12 (three quarters), GATE (max) on a 300-degree sweep
    bu, bv, br = G.KNOBS["Bits"]
    for frac, s in ((0.0, "1"), (0.5, "8"), (0.75, "12"), (1.0, "GATE")):
        a = math.radians(-150 + 300 * frac)
        rr = br + (12 if s != "GATE" else 16)
        x, y = bu + rr * math.sin(a), bv - rr * math.cos(a)
        if s == "8":
            continue                            # the name sits above the knob: the 8 is a tick on the name's line
        c.text((x, y), s, 8.4, INK, FONT_ARCHIVO, 0.3)
    for frac in (0.0, 0.5, 0.75, 1.0):
        a = math.radians(-150 + 300 * frac)
        c.line([(bu + (br + 2.5) * math.sin(a), bv - (br + 2.5) * math.cos(a)), (bu + (br + 6) * math.sin(a), bv - (br + 6) * math.cos(a))], 1.3, INK)
    c.text((bu + 22, bv - br - 17), "8", 8.4, RED, FONT_ARCHIVO)
    # a fine tick ring under every knob
    for k, (u, v, r) in G.KNOBS.items():
        for i in range(11):
            a = math.radians(-150 + 30 * i)
            c.line([(u + (r + 2.5) * math.sin(a), v - (r + 2.5) * math.cos(a)), (u + (r + 5) * math.sin(a), v - (r + 5) * math.cos(a))], 0.9, INK, 170)

    # buttons with their lamps and names
    names = {"ToneOn": "ON", "Dry": "DRY", "Fine": "FINE", "Mask": "MASK", "PreWt": "PRE WT", "Morph": "MORPH"}
    leds = {"ToneOn": "tone_on", "Dry": "dry", "Fine": "fine", "Mask": "mask", "PreWt": "pre_wt", "Morph": "morph"}
    for k, (u, v) in G.BUTTONS.items():
        lu, lv, _ = G.LEDS[leds[k]]
        bezel(c, lu, lv, G.LED_R)
        c.rect((u - G.BTN_R - 1.6, v - G.BTN_R - 1.6, u + G.BTN_R + 1.6, v + G.BTN_R + 1.6), fill=(24, 18, 14), r=3.0)
        c.text((lu, lv - 13), names[k], 8.0, INK, FONT_ARCHIVO, 0.3)
    # MORPH joins BANK and TABLE: a red bracket under the button
    mu, mv = G.BUTTONS["Morph"]
    b_u, t_u = G.KNOBS["Bank"][0], G.KNOBS["Table"][0]
    y = mv + 16
    c.line([(b_u + 20, y + 4), (b_u + 20, y), (t_u - 20, y), (t_u - 20, y + 4)], 1.5, RED)
    c.line([(mu, mv + G.BTN_R + 2), (mu, y)], 1.5, RED)
    # MASK and PRE WT belong to BITS: a red bracket over the pair
    m1, p1 = G.BUTTONS["Mask"][0], G.BUTTONS["PreWt"][0]
    c.line([(m1 - 14, 185), (m1 - 14, 182), (p1 + 18, 182), (p1 + 18, 185)], 1.3, RED)
    # TONE ON and DRY: a short red lead to their knob
    c.line([(G.BUTTONS["ToneOn"][0] - G.BTN_R - 3, G.BUTTONS["ToneOn"][1]), (G.KNOBS["Tone"][0] + 26, G.BUTTONS["ToneOn"][1])], 1.3, RED)
    c.line([(G.BUTTONS["Dry"][0] + G.BTN_R + 3, G.BUTTONS["Dry"][1]), (G.KNOBS["Mix"][0] - 26, G.BUTTONS["Dry"][1])], 1.3, RED)

    # the WAVETABLE display: a red frame round the glass, the name under it
    x0, y0, x1, y1 = G.DISPLAY
    c.rect((x0 - 5, y0 - 5, x1 + 5, y1 + 5), fill=RED, r=4)
    c.rect((x0 - 1, y0 - 1, x1 + 1, y1 + 1), fill=(10, 8, 8), r=2)
    c.text(((x0 + x1) / 2, y0 - 14), "WAVETABLE", 9.6, INK, FONT_ARCHIVO, 0.8)
    # the COUNT display
    x0, y0, x1, y1 = G.DISPLAY2
    c.rect((x0 - 5, y0 - 5, x1 + 5, y1 + 5), fill=RED, r=4)
    c.rect((x0 - 1, y0 - 1, x1 + 1, y1 + 1), fill=(10, 8, 8), r=2)
    c.text(((x0 + x1) / 2, y1 + 14), "COUNT", 9.0, INK, FONT_ARCHIVO, 0.8)

    # the CV matrix
    x0, y0, x1, y1 = G.CV_BOX
    c.rect((x0, y0 - 8, x1, y1), outline=RED, w=1.6, r=7)
    c.rect((x0 + 4, y0 - 4, x1 - 4, y1 - 4), outline=RED, w=0.7, r=5)
    c.text((G.CV_COL[0], y1 + 9), "CV1", 9.0, INK, FONT_ARCHIVO, 0.5)
    c.text((G.CV_COL[1], y1 + 9), "CV2", 9.0, INK, FONT_ARCHIVO, 0.5)
    mid = (G.CV_COL[0] + G.CV_COL[1]) / 2
    for i, n in enumerate(G.CV_ROWS):
        y = G.CV_Y0 + i * G.CV_DY
        c.text((mid, y), n, 7.4, INK, FONT_SEMI, 0.9)
        for col in G.CV_COL:
            bezel(c, col, y, G.CV_LED_R)
    for col in G.CV_COL:   # a red rail behind each LED column
        c.line([(col + 8, G.CV_Y0 - 3), (col + 8, G.CV_Y0 + 7 * G.CV_DY + 3)], 1.0, RED)

    # the radiation trefoil (a live glow follows the COUNT)
    trefoil(c, G.RAD_C[0], G.RAD_C[1], G.RAD_R)

    # the ACTIVATE lamp and its dashed lead; the footswitch name plates
    lu, lv, _ = G.LEDS["activate"]
    bezel(c, lu, lv, G.LAMP_R)
    dashed(c, (lu, lv + G.LAMP_R + 3), (lu, 470))
    for k, word in (("Activate", "ACTIVATE"), ("BankDn", "BANK"), ("BankUp", "BANK")):
        u = G.FS[k][0]
        w = 26 + 5.8 * len(word) + (12 if word == "BANK" else 0)
        c.rect((u - w / 2, 476, u + w / 2, 489), fill=(252, 246, 220), outline=RED, w=1.2, r=2.5)
        if word == "BANK":   # the fonts have no arrows: draw one after the word
            tw = c.text((u - 6, 482.8), word, 8.6, INK, FONT_ARCHIVO, 0.8)
            ax, ay, s = u - 6 + tw / 2 + 9, 482.6, 3.2
            sg = 1.0 if k == "BankDn" else -1.0
            c.line([(ax, ay - sg * s * 1.2), (ax, ay + sg * s * 0.2)], 1.4, INK)
            c.poly([(ax - s * 0.85, ay + sg * s * 0.05), (ax + s * 0.85, ay + sg * s * 0.05), (ax, ay + sg * s * 1.3)], INK)
        else:
            c.text((u, 482.8), word, 8.6, INK, FONT_ARCHIVO, 0.8)

    # the Greasy.wtf mark, printed black
    mw = G.MARK_W * K
    gc_mark.stamp(c.im, G.MARK_C[0] * K - mw / 2, G.MARK_C[1] * K - mw / gc_mark.ASPECT / 2, mw, INK)
    c.refresh()
    c.text((G.MARK_C[0], G.MARK_C[1] + 22), "WAVETABLE CRUSHER", 6.4, INK, FONT_SEMI, 1.2)
    return c.im.convert("RGB")


if __name__ == "__main__":
    out_dir = os.path.join(HERE, "chassis")
    os.makedirs(out_dir, exist_ok=True)
    im = paint()
    im.save(os.path.join(out_dir, "face.png"), optimize=True)
    im.resize((G.FW * 2, G.FH * 2), Image.LANCZOS).save(os.path.join(out_dir, "face_look.png"))
    print("face_paint: %dx%d -> %s" % (im.width, im.height, os.path.join(out_dir, "face.png")))
