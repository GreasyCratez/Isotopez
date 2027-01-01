#!/usr/bin/env python3
"""Isotopez skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The pedal is a 3D object (handbook references/pedal-3d-process.md, the route of Rexz / Tidez / Howlz / Junkz 0.2.0):
tools/chassis/pedal.png is a path-traced plate of our own model (tools/render_pedal.py, Blender; the print is
tools/face_paint.py) and anchors.json says where every part landed on the screen. Live on the pedal:
- the ten knob pointers (film strips drawn in the plate's own perspective from the anchors): a white line on each black
  knurled knob;
- the 2-digit WAVETABLE display (bank in hex, a decimal point for banks 16..31, then the table in hex) and the 1-digit
  COUNT display (the geiger count of the signal, 0..7), warped onto their glass windows;
- the radiation symbol glows with the count;
- lamps: ON (tone), DRY, FINE, MASK, PRE WT, MORPH, ACTIVATE, and the CV matrix (one LED per CV, on its destination);
- touch: the six push buttons toggle, the two digits of the display pick BANK / TABLE (double tap = the list), the
  footswitches are ACTIVATE, BANK down and BANK up.
The CONTROL DECK on the right holds the Q-Link columns (vertical, the house rule), per page:
  GEIGER (F1)  TONE Gain / Tone / Mix / Filter, CRUSH Samples / Bits / Bank / Table, OUTPUT Level / Master / Width / Morph,
               MODES Tone On / Dry / Fine / Mask
  CV (F2)      CV 1 Source / Rate / Depth / Dest, CV 2 the same, MORE Pre WT / Activate / Bank Down / Bank Up
               (the CV page is ours: it stands in for the two CV/EXP jacks)
  BENT (F3)    tools/bent_board.py + tools/bent_spec.py (the family's shared board)
0.1.1: GEIGER and CV lie on the butcher-block desk (tools/chassis/desk.png, tools/desk_wood.py) with wood showing
round the deck; the pedal is at 95 %. BENT is untouched.

No maker name, logo, product name or copied artwork anywhere.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>]
"""

import argparse
import json
import math
import os
import shutil
import sys
import tempfile

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402  (registers Isotopez's mascot)

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_ARCHIVO = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")


def _font_shim():
    """bent_board.py draws its board text in Windows' Bahnschrift and Consolas. Away from Windows those are missing, so
    point the board at stand-ins from tools/fonts and the system; on Windows nothing changes."""
    if os.path.isfile(os.path.join(bent_board.SYS_FONTS, "bahnschrift.ttf")):
        return
    mono = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
    monob = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
    sub = {"bahnschrift.ttf": FONT_SEMI, "consola.ttf": mono if os.path.isfile(mono) else FONT_MED,
           "consolab.ttf": monob if os.path.isfile(monob) else FONT_SEMI}
    d = tempfile.mkdtemp(prefix="isotopez_fonts_")
    for name, src in sub.items():
        shutil.copyfile(src, os.path.join(d, name))
    bent_board.SYS_FONTS = d


_font_shim()

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/iso_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Master", "Gain", "Tone", "Mix", "Filter", "Samples", "Bits", "Bank", "Table", "Level", "Tone On", "Dry", "Fine",
          "Mask", "Pre WT", "Morph", "Activate", "Width", "CV1 Source", "CV1 Rate", "CV1 Depth", "CV1 Dest", "CV2 Source",
          "CV2 Rate", "CV2 Depth", "CV2 Dest", "Bank Down", "Bank Up", "Rad Lamp", "Jitter", "Swap", "Addr", "Loop",
          "Stick", "Rads", "Core", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
MENU_PARAMS = ["Bank", "CV1 Source", "CV1 Dest", "CV2 Source", "CV2 Dest", "Core"]
CHOICES = {}
BOOLS = ["Tone On", "Dry", "Fine", "Mask", "Pre WT", "Morph", "Activate", "Bend"]
KEYS = ["Bank Down", "Bank Up"]
DEFAULTS = {}                  # normalised defaults from params.json (the previews)
DISPLAYS = {}


def H(name):
    return "Parameter %d" % P[name]


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def grid(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx + 0.5, yy + 0.5


def to_img(rgb, alpha=None):
    a = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(a, "RGB")
    return Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)]), "RGBA")


def value_noise(w, h, cell, rng):
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def metal(big, cx, cy, r, base=168, amp=70, lobes=2, rot=-35.0, spin=True, seed=1, tint=(1.0, 1.0, 1.02)):
    """Polished or spun metal disc (RGBA, big x big)."""
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    b = base + amp * np.cos(lobes * (ang - math.radians(rot)))
    b += 22 * np.cos(ang - math.radians(-135))
    if spin:
        rng = np.random.default_rng(seed)
        rings = rng.normal(0, 1, 4096).astype(np.float32)
        idx = np.clip((rr / max(r, 1) * 4000).astype(np.int32), 0, 4095)
        b += 7 * rings[idx]
    b = np.clip(b, 0, 255)
    rgb = np.stack([b * tint[0], b * tint[1], b * tint[2]], -1)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    return Image.fromarray(np.concatenate([np.clip(rgb, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA")


def glaze(im, shape, box_or_pts, fill, width=0):
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if shape == "ellipse":
        od.ellipse(box_or_pts, fill=fill)
    elif shape == "line":
        od.line(box_or_pts, fill=fill, width=width)
    else:
        od.polygon(box_or_pts, fill=fill)
    return Image.alpha_composite(im, ov)


# ------------------------------------------------------------------------------------------------------------------
# Palette: the pedal's own (warning-yellow enamel, black print, red frames) on a charcoal deck
# ------------------------------------------------------------------------------------------------------------------
import face_geom as G  # noqa: E402

W, HT = 1280, 628
SS = 4
PS = 3
NAVY = (34, 34, 32)
NAVY_DEEP = (12, 12, 11)
DECK_NAVY = (30, 30, 28)
INK = (240, 238, 228)
INK_DIM = (176, 174, 164)
GOLD = (212, 34, 28)            # the red frames
GOLD_HI = (244, 228, 60)        # the yellow
ORANGE = (244, 228, 60)
ORANGE_DEEP = (190, 170, 20)
CREAM = (240, 224, 38)          # the enamel
VALUE = (255, 238, 228)
LIT = {"red": (255, 52, 36), "white": (255, 252, 235), "amber": (255, 168, 48)}
SEG_ON = (255, 46, 30)
SEG_OFF = (50, 13, 10)

CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)

# the deck
MARGIN = 26                    # wood showing round the deck
GAP = 22                       # wood between the pedal and the deck


def _pedal_right():
    """The pedal's right-most solid pixel on the screen, read off the plate."""
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


PX, PY = _pedal_right() + GAP, MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN
DX0, DX1 = PX + 14, PX + PW - 14
QPAD = 6
VAL_H = 28


class Print:
    """Everything printed on the deck, drawn at 3x and reduced."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, size, fill=INK, track=1.0, anchor="mm", path=FONT_SEMI):
        return tracked(self.d, (xy[0] * PS, xy[1] * PS), s, font(path, size * PS), rgba(fill), track * PS, anchor) / PS

    def flat(self):
        return downsample(self.im, self.w, self.h)


def deck_panel(w, h, seed=9):
    """The deck: deep navy enamel like the pedal's panel, a faint peel, a gold hairline frame."""
    rng = np.random.default_rng(seed)
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + 0.05 * (value_noise(w, h, 2, rng) - 0.5) + 0.06 * (value_noise(w, h, 60, rng) - 0.5) - 0.25 * v
    col = np.array(DECK_NAVY, np.float32)[None, None, :] * lum[..., None]
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=16, fill=255)
    im = to_img(col).convert("RGBA")
    im.putalpha(m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=15, outline=rgba(CREAM, 255), width=3)
    d.rounded_rectangle([9, 9, w - 10, h - 10], radius=11, outline=rgba(GOLD, 220), width=2)
    return im


def screw(size):
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.46, base=150, amp=60, lobes=1, rot=-135, spin=False, tint=(1.0, 0.96, 0.84)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.46, c - big * 0.46, c + big * 0.46, c + big * 0.46], outline=(60, 44, 20, 255), width=SS)
    for a in (35, 125):
        t = math.radians(a)
        d.line([(c - math.cos(t) * big * 0.30, c - math.sin(t) * big * 0.30), (c + math.cos(t) * big * 0.30, c + math.sin(t) * big * 0.30)],
               fill=(50, 38, 20, 255), width=int(big * 0.09))
    return downsample(im, size, size)


def value_slot(w, h):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=5 * SS, fill=(3, 6, 20, 255), outline=rgba(GOLD, 255), width=SS)
    d.line([(6 * SS, 2 * SS), (w * SS - 6 * SS, 2 * SS)], fill=(0, 0, 0, 200), width=SS * 2)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Deck knob: the cream dome from render_deck.py, a black pointer line turned on its top
# ------------------------------------------------------------------------------------------------------------------
DECK_RES = 300
_R_IN = 28 * G.UNIT
DECK_PPI = DECK_RES / (_R_IN * 2 * 1.42)
DECK_CAP_R = _R_IN * 0.84 * DECK_PPI
DECK_CAP_CY = DECK_RES / 2 - (0.22 + 0.085) * math.sin(math.radians(12)) * DECK_PPI
POINTER = (246, 246, 240)


def clean_render(path):
    """A Blender part on a transparent film: its soft shadow fades out before the frame's edge, so no square shows."""
    im = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float32)
    al = im[..., 3:4]
    h, w = al.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ramp = lambda d, k: np.clip(d / k, 0.0, 1.0)
    win = ramp(xx, w * 0.12) * ramp(yy, h * 0.12) * ramp(w - 1 - xx, w * 0.16) * ramp(h - 1 - yy, h * 0.18)
    win = (win * win * (3 - 2 * win))[..., None]
    solid = np.clip((al - 150.0) / 80.0, 0.0, 1.0)
    al = np.maximum(al - 6.0, 0.0) * (1.0 - (1.0 - win) * (1.0 - solid))
    return Image.fromarray(np.clip(np.concatenate([im[..., :3], al], axis=2), 0, 255).astype(np.uint8), "RGBA")


def deck_knob_strip(size, frames=127, sweep=300.0):
    base = clean_render(os.path.join(CHASSIS, "deck_knob.png"))
    k = SS * size / DECK_RES
    big = base.resize((size * SS, size * SS), Image.LANCZOS)
    cx, cy, R = DECK_RES / 2 * k, DECK_CAP_CY * k, DECK_CAP_R * k
    sy = math.cos(math.radians(12))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        a = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = big.copy()
        d = ImageDraw.Draw(im)
        ux, uy = math.sin(a), -math.cos(a) * sy
        w_ = max(2, int(R * 0.13))
        p0 = (cx + ux * R * 0.12, cy + uy * R * 0.12)
        p1 = (cx + ux * R * 0.82, cy + uy * R * 0.82)
        d.line([p0, p1], fill=rgba(POINTER), width=w_)
        for q in (p0, p1):
            d.ellipse([q[0] - w_ / 2, q[1] - w_ / 2, q[0] + w_ / 2, q[1] + w_ / 2], fill=rgba(POINTER))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def key_plate(cw, ch, word):
    """A deck key (any press = the action): a cream plate with a gold edge, a round chrome button and the word."""
    big = Image.new("RGBA", (cw * SS, ch * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, cw * SS - 1, ch * SS - 1], radius=8 * SS, fill=rgba(CREAM), outline=rgba(GOLD), width=2 * SS)
    r = ch * SS * 0.30
    cx, cy = ch * SS * 0.55, ch * SS / 2
    d = ImageDraw.Draw(big)
    d.ellipse([cx - r * 1.2, cy - r * 1.2, cx + r * 1.2, cy + r * 1.2], fill=(10, 14, 26, 255))
    dome = metal(max(cw, ch) * SS, cx, cy, r, base=180, amp=22, lobes=1, rot=-135, spin=False)
    big.alpha_composite(dome.crop((0, 0, cw * SS, ch * SS)))
    d = ImageDraw.Draw(big)
    d.ellipse([cx - r * 0.5, cy - r * 0.8, cx - r * 0.05, cy - r * 0.35], fill=(255, 255, 255, 150))
    im = downsample(big, cw, ch)
    p = Print(cw, ch)
    p.text((ch * 1.05 + (cw - ch * 1.05) / 2, ch / 2 + 0.5), word, 20 if len(word) < 4 else 14, (22, 22, 20), track=2.0 if len(word) < 4 else 0.4, path=FONT_ARCHIVO)
    im.alpha_composite(p.flat())
    return im


# ------------------------------------------------------------------------------------------------------------------
# Live parts on the rendered pedal (positions from tools/chassis/anchors.json)
# ------------------------------------------------------------------------------------------------------------------
# face knob name -> (anchors key, parameter, kind, sprite size)
FACE_KNOBS = {k: (k, "small", 52) for k in ("Gain", "Tone", "Mix", "Filter", "Samples", "Bits", "Bank", "Table", "Level", "Master")}


def face_origin(name):
    c = ANCH["knobs"][name]["c"]
    s = FACE_KNOBS[name][2]
    return int(round(c[0] - s / 2.0)), int(round(c[1] - s * 0.56))


def face_pointer_strip(name, frames=127, sweep=300.0):
    """The pointer of a pedal knob in the plate's own perspective: a black line on the cream dome, a white dot on a
    DIVISION knob, a white line on a small fluted knob."""
    a_ = ANCH["knobs"][name]
    kind, S = FACE_KNOBS[name][1], FACE_KNOBS[name][2]
    c = np.array(a_["c"])
    ex, ey, ez = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c, np.array(a_["ez"]) - c
    ox, oy = face_origin(name)
    strip = Image.new("RGBA", (S, S * frames), (0, 0, 0, 0))

    def px(rho, ang, drop=0.0):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang)) + ez * drop
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (S * SS, S * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if kind == "div":
            rho, rr = 0.60, 0.27
            cen = px(rho, ang)
            fx, fy = (ex[0] * rr + 0.0) * SS, (ey[1] * rr) * SS
            # a drop shadow, a thick white dot, its lit top
            def disc(off, scale, col):
                pts = []
                for k in range(40):
                    t = k * math.tau / 40
                    v = c + ex * (rho * math.sin(ang) + rr * scale * math.cos(t)) + ey * (rho * math.cos(ang) + rr * scale * math.sin(t))
                    pts.append(((v[0] - ox) * SS + off[0], (v[1] - oy) * SS + off[1]))
                d.polygon(pts, fill=col)
            disc((0, 2.2 * SS), 1.0, (0, 0, 0, 150))
            disc((0, 1.2 * SS), 1.0, rgba((176, 176, 172)))
            disc((0, 0), 0.94, rgba((246, 246, 242)))
            disc((-0.4 * SS, -0.5 * SS), 0.55, rgba((255, 255, 255)))
            _ = (fx, fy, cen)
        else:
            col = POINTER if kind == "cream" else (246, 246, 240)
            lo, hi = (0.16, 0.84) if kind == "cream" else (0.22, 0.88)
            wd = (3.0 if kind == "cream" else 2.3) * SS
            top = [px(lo, ang), px(hi, ang)]
            if kind == "small":
                sh = [(x + 0.0, y + 1.2 * SS) for x, y in top]
                d.line(sh, fill=(0, 0, 0, 140), width=int(wd * 1.1))
            d.line(top, fill=rgba(col), width=int(wd))
            for q in top:
                d.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=rgba(col))
            facing = -math.cos(ang)
            if kind == "cream" and facing > 0.02:
                al = int(235 * min(1.0, facing / 0.30))
                side = [px(0.93, ang, 0.06), px(0.97, ang, 0.20)]
                lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
                ImageDraw.Draw(lay).line(side, fill=rgba(POINTER, al), width=int(wd * 0.9))
                im.alpha_composite(lay)
        strip.paste(downsample(im, S, S), (0, fi * S))
    return strip


def lens(name, kind="leds"):
    L = ANCH[kind][name]
    r = math.hypot(L["ex"][0] - L["c"][0], L["ex"][1] - L["c"][1])
    ry = math.hypot(L["ey"][0] - L["c"][0], L["ey"][1] - L["c"][1])
    return L["c"][0], L["c"][1], r, ry


def group_box(names, kind="leds", pad=10):
    xs, ys = [], []
    for n in names:
        x, y, r, _ = lens(n, kind)
        xs += [x - r, x + r]
        ys += [y - r, y + r]
    x0, y0 = int(math.floor(min(xs) - pad)), int(math.floor(min(ys) - pad))
    x1, y1 = int(math.ceil(max(xs) + pad)), int(math.ceil(max(ys) + pad))
    return x0, y0, x1 - x0, y1 - y0


def draw_lit(d, x, y, r, ry, col, level, halo=True):
    """A lit LED dome (drawn at SS): a coloured lens, a hot centre, a highlight, a soft halo round it."""
    if level <= 0.01:
        return
    a = int(255 * min(1.0, level))
    if halo:
        for k in range(6, 0, -1):
            rr = r * (1.0 + 0.32 * k)
            d.ellipse([x - rr, y - rr * ry / r, x + rr, y + rr * ry / r], fill=rgba(col, int(a * 0.05)))
    d.ellipse([x - r * 1.03, y - ry * 1.03, x + r * 1.03, y + ry * 1.03], fill=rgba(col, a))
    hot = mix(col, (255, 255, 255), 0.55)
    d.ellipse([x - r * 0.58, y - ry * 0.58, x + r * 0.58, y + ry * 0.58], fill=rgba(hot, a))
    d.ellipse([x - r * 0.55, y - ry * 0.75, x - r * 0.05, y - ry * 0.28], fill=(255, 255, 255, int(170 * min(1.0, level))))


def led_col(name):
    return LIT[G.LEDS[name][2]]


def group_strip(names, frames, levels_of, kind="leds", pad=10, halo=True):
    """One film strip for a group of lamps: frame f lights each lamp at levels_of(f)[i], in that lamp's own colour."""
    x0, y0, w, h = group_box(names, kind, pad)
    strip = Image.new("RGBA", (w, h * frames), (0, 0, 0, 0))
    for f in range(frames):
        big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(big)
        for n, lv in zip(names, levels_of(f)):
            x, y, r, ry = lens(n, kind)
            draw_lit(d, (x - x0) * SS, (y - y0) * SS, r * SS, ry * SS, led_col(n), lv, halo)
        strip.paste(downsample(big.filter(ImageFilter.GaussianBlur(SS * 0.4)), w, h), (0, f * h))
    return strip, (x0, y0, w, h)


def single_led_strip(name):
    """A single status LED for led_glow.py: dark (nothing: the plate's own dome shows), lit (the lens glows)."""
    x, y, r, ry = lens(name)
    n = int(math.ceil(r * 2.0)) + 6
    x0, y0 = int(round(x - n / 2.0)), int(round(y - n / 2.0))
    big = Image.new("RGBA", (n * SS, n * SS), (0, 0, 0, 0))
    draw_lit(ImageDraw.Draw(big), (x - x0) * SS, (y - y0) * SS, r * SS, ry * SS, led_col(name), 1.0, halo=False)
    strip = Image.new("RGBA", (n, n * 2), (0, 0, 0, 0))
    strip.paste(downsample(big, n, n), (0, n))
    return strip, (x0, y0, n, n)


def fs_box(name):
    f = ANCH["footswitch"][name]
    x0, x1 = int(f["left"][0]) - 2, int(f["right"][0]) + 3
    y0, y1 = int(f["top"][1]) - 2, int(f["bottom"][1]) + 3
    return x0, y0, x1 - x0, y1 - y0


def touch_box(cx, cy, w=48, h=48):
    return int(round(cx - w / 2)), int(round(cy - h / 2)), w, h


# ---- warped pictures: the 7-segment digits and the shape glyphs ------------------------------------------------
# hex 7-segment digits (0..F the way the pedal shows them: A b C d E F)
SEGS = {0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg", 5: "acdfg", 6: "acdefg", 7: "abc", 8: "abcdefg", 9: "abcdfg",
        10: "abcefg", 11: "cdefg", 12: "adef", 13: "bcdeg", 14: "adefg", 15: "aefg"}


def digit_flat(n, lit, dot=False, sc=9, cell=(G.DIGIT_W, G.DIGIT_H)):
    """One 7-segment digit cell as a flat RGBA picture: lit segments over dim ones, slanted like the real display, with an
    optional decimal point (bottom right)."""
    w, h = int(cell[0] * sc), int(cell[1] * sc)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    dg = ImageDraw.Draw(glow)
    m = 4.0 * sc
    ww = w - 2 * m - 2.2 * sc            # room for the point on the right
    th = 4.6 * sc

    def sh(x, y):
        return (x + (h - y) * 0.09, y)

    def hseg(yc):
        x0, x1 = m + th * 0.7, m + ww - th * 0.7
        return [sh(x0, yc), sh(x0 + th * 0.5, yc - th / 2), sh(x1 - th * 0.5, yc - th / 2), sh(x1, yc), sh(x1 - th * 0.5, yc + th / 2),
                sh(x0 + th * 0.5, yc + th / 2)]

    def vseg(xc, y0, y1):
        return [sh(xc, y0), sh(xc + th / 2, y0 + th * 0.5), sh(xc + th / 2, y1 - th * 0.5), sh(xc, y1), sh(xc - th / 2, y1 - th * 0.5),
                sh(xc - th / 2, y0 + th * 0.5)]
    top, mid, bot = m + th / 2, h / 2, h - m - th / 2
    xl, xr = m + th / 2, m + ww - th / 2
    segs = {"a": hseg(top), "g": hseg(mid), "d": hseg(bot), "f": vseg(xl, top + th * 0.2, mid - th * 0.2),
            "b": vseg(xr, top + th * 0.2, mid - th * 0.2), "e": vseg(xl, mid + th * 0.2, bot - th * 0.2),
            "c": vseg(xr, mid + th * 0.2, bot - th * 0.2)}
    px_, py_ = sh(m + ww + 1.6 * sc, bot)
    pr = th * 0.55
    segs["p"] = [(px_ - pr, py_ - pr), (px_ + pr, py_ - pr), (px_ + pr, py_ + pr), (px_ - pr, py_ + pr)]
    on_set = set(SEGS[n]) | ({"p"} if dot else set())
    for k, pts in segs.items():
        on = lit and k in on_set
        d.polygon(pts, fill=rgba(SEG_ON if on else SEG_OFF))
        if on:
            dg.polygon(pts, fill=rgba(SEG_ON, 255))
    glow = glow.filter(ImageFilter.GaussianBlur(sc * 1.3))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gl = Image.new("RGBA", (w, h), rgba(SEG_ON, 0))
    gl.putalpha(glow.getchannel("A").point(lambda v: int(v * 0.6)))
    out.alpha_composite(gl)
    out.alpha_composite(im)
    if lit:
        hi = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dh = ImageDraw.Draw(hi)
        for k, pts in segs.items():
            if k in on_set:
                dh.polygon(pts, fill=(255, 214, 200, 90))
        out.alpha_composite(hi.filter(ImageFilter.GaussianBlur(sc * 0.25)))
    return out


def warp(flat, quad, box):
    """Warp a flat picture onto the four screen points tl, tr, br, bl of the plate; box = (x0, y0, w, h) of the result."""
    x0, y0, w, h = box
    fw, fh = flat.size
    dst = [(x - x0, y - y0) for x, y in quad]
    src = [(0, 0), (fw, 0), (fw, fh), (0, fh)]
    A, B = [], []
    for (X, Y), (x, y) in zip(dst, src):
        A.append([X, Y, 1, 0, 0, 0, -x * X, -x * Y])
        A.append([0, 0, 0, X, Y, 1, -y * X, -y * Y])
        B += [x, y]
    coef = np.linalg.solve(np.array(A, float), np.array(B, float))
    return flat.transform((w, h), Image.PERSPECTIVE, tuple(float(v) for v in coef), Image.BICUBIC)


def quad_box(quad, pad=2):
    xs = [p[0] for p in quad]
    ys = [p[1] for p in quad]
    x0, y0 = int(math.floor(min(xs))) - pad, int(math.floor(min(ys))) - pad
    return x0, y0, int(math.ceil(max(xs))) + pad - x0, int(math.ceil(max(ys))) + pad - y0


# digit i: (parameter, frames, picture of frame f)
DIGIT_PARAMS = [("Bank", 32, lambda f: (f % 16, f >= 16)), ("Table", 16, lambda f: (f, False)), ("Rad Lamp", 8, lambda f: (f, False))]


def digit_strip(i):
    quad = ANCH["digits"][i]
    box = quad_box(quad)
    x0, y0, w, h = box
    _, frames, pic = DIGIT_PARAMS[i]
    cell = (G.DIGIT_W, G.DIGIT_H) if i < 2 else (G.DIGIT2[2], G.DIGIT2[3])
    strip = Image.new("RGBA", (w, h * frames), (0, 0, 0, 0))
    for f in range(frames):
        n, dot = pic(f)
        strip.paste(warp(digit_flat(n, True, dot, cell=cell), quad, box), (0, f * h))
    return strip, box


def rad_strip(frames=8, sc=8):
    """The radiation symbol's glow: frame k lights the printed trefoil at k/7, a hot core and a soft halo round it."""
    quad = ANCH["rad"]
    box = quad_box(quad, pad=4)
    x0, y0, w, h = box
    side = (2 * G.RAD_R + 12) * sc
    R = G.RAD_R * sc
    c = side / 2.0
    shape = Image.new("L", (side, side), 0)
    d = ImageDraw.Draw(shape)
    d.ellipse([c - R * 0.2, c - R * 0.2, c + R * 0.2, c + R * 0.2], fill=255)
    for centre in (90.0, 210.0, 330.0):
        pts = [(c + R * math.cos(math.radians(centre - 30 + 60 * k / 24)), c + R * math.sin(math.radians(centre - 30 + 60 * k / 24)))
               for k in range(25)]
        pts += [(c + R * 0.32 * math.cos(math.radians(centre + 30 - 60 * k / 24)),
                 c + R * 0.32 * math.sin(math.radians(centre + 30 - 60 * k / 24))) for k in range(25)]
        d.polygon(pts, fill=255)
    halo = shape.filter(ImageFilter.GaussianBlur(sc * 3.0))
    strip = Image.new("RGBA", (w, h * frames), (0, 0, 0, 0))
    hot = (255, 92, 40)
    for f in range(1, frames):
        lv = f / (frames - 1.0)
        flat = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        hl = Image.new("RGBA", (side, side), rgba(hot, 0))
        hl.putalpha(halo.point(lambda v: int(v * 0.75 * lv)))
        flat.alpha_composite(hl)
        core = Image.new("RGBA", (side, side), rgba(mix(hot, (255, 220, 150), 0.35 * lv), 0))
        core.putalpha(shape.point(lambda v: int(v * (0.30 + 0.62 * lv))))
        flat.alpha_composite(core)
        strip.paste(warp(flat, quad, box), (0, f * h))
    return strip, box


# lamp levels per frame
def cv_levels(f):                    # frame 0 = Off (no lamp), frame k lights the destination row k - 1
    return [1 if i == f - 1 else 0 for i in range(8)]


# ------------------------------------------------------------------------------------------------------------------
# Layout: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
LED_GROUPS = {
    "cv1": ("CV1 Dest", ["cv1_%d" % i for i in range(8)], 9, cv_levels, 4),
    "cv2": ("CV2 Dest", ["cv2_%d" % i for i in range(8)], 9, cv_levels, 4),
}
SINGLE_LEDS = {"tone_on": "Tone On", "dry": "Dry", "fine": "Fine", "mask": "Mask", "pre_wt": "Pre WT", "morph": "Morph",
               "activate": "Activate"}
# push button -> (its lamp, parameter)
FACE_TOGGLES = {"ToneOn": ("tone_on", "Tone On"), "Dry": ("dry", "Dry"), "Fine": ("fine", "Fine"), "Mask": ("mask", "Mask"),
                "PreWt": ("pre_wt", "Pre WT"), "Morph": ("morph", "Morph")}

NAMES = {
    "GEIGER": {"Gain": "GAIN", "Tone": "TONE", "Mix": "MIX", "Filter": "FILTER", "Samples": "SMPLS", "Bits": "BITS", "Bank": "BANK",
               "Table": "TABLE", "Level": "LEVEL", "Master": "MASTER", "Width": "WIDTH", "Morph": "MORPH", "Tone On": "TONE ON",
               "Dry": "DRY", "Fine": "FINE", "Mask": "MASK"},
    "CV": {"CV1 Source": "SOURCE", "CV1 Rate": "RATE", "CV1 Depth": "DEPTH", "CV1 Dest": "DEST", "CV2 Source": "SOURCE",
           "CV2 Rate": "RATE", "CV2 Depth": "DEPTH", "CV2 Dest": "DEST", "Pre WT": "PRE WT", "Activate": "ACTIVATE",
           "Bank Down": "BANK DOWN", "Bank Up": "BANK UP"},
}
PAGE_COLS = {
    "GEIGER": [("TONE", ORANGE, ["Gain", "Tone", "Mix", "Filter"]),
               ("CRUSH", ORANGE, ["Samples", "Bits", "Bank", "Table"]),
               ("OUTPUT", ORANGE, ["Level", "Master", "Width", "Morph"]),
               ("MODES", ORANGE, ["Tone On", "Dry", "Fine", "Mask"])],
    "CV": [("CV 1", ORANGE, ["CV1 Source", "CV1 Rate", "CV1 Depth", "CV1 Dest"]),
           ("CV 2", ORANGE, ["CV2 Source", "CV2 Rate", "CV2 Depth", "CV2 Dest"]),
           ("MORE", ORANGE, ["Pre WT", "Activate", "Bank Down", "Bank Up"])],
}
PAGES = [("GEIGER", 0, 0, "GEIGER"), ("CV", 1, 0, "CV")]
SW_H = 60                      # a deck switch / key plate


def geometry(key):
    """Cell width, column x list, row tops, cell height, knob size, name y, value y (all relative to the cell)."""
    cols = PAGE_COLS[key]
    cw, pitch = 140, 154
    n = len(cols)
    x0 = DX0 + (DX1 - DX0 - (pitch * (n - 1) + cw)) // 2
    return cw, [x0 + i * pitch for i in range(n)], tuple(MARGIN + 46 + 122 * i for i in range(4)), 117, 58, 74, 88


def deck_widgets(key):
    cw, xs, rows, ch, ks, name_y, val_y = geometry(key)
    wg = []
    for c, (_, _, params) in enumerate(PAGE_COLS[key]):
        for r, p in enumerate(params):
            x, y = xs[c], rows[r]
            if p in BOOLS:
                wg.append(dict(param=p, x=x, y=y, cw=cw, ch=ch, col=c, name_y=name_y, val_y=val_y, kind="button", tag="deck switch",
                               on="sw_on.png", off="sw_off.png", page=key))
            elif p in KEYS:
                word = "DOWN" if p == "Bank Down" else "UP"
                wg.append(dict(param=p, x=x, y=y, cw=cw, ch=ch, col=c, name_y=name_y, val_y=val_y, kind="button", tag="deck key",
                               on="key_%s.png" % word.lower(), off="key_%s.png" % word.lower(), word=word, page=key))
            else:
                wg.append(dict(param=p, x=x, y=y, cw=cw, ch=ch, col=c, name_y=name_y, val_y=val_y, size=ks, kind="knob",
                               kx=(cw - ks) // 2, ky=2, strip="knob_deck_%d.png" % ks, page=key))
    return wg


def display_box():
    q = ANCH["digits"][0] + ANCH["digits"][1]
    x0, x1 = min(p[0] for p in q), max(p[0] for p in q)
    y0, y1 = min(p[1] for p in q), max(p[1] for p in q)
    return touch_box((x0 + x1) / 2, (y0 + y1) / 2, max(64, int(x1 - x0) + 8), max(52, int(y1 - y0) + 8))


def face_widgets():
    """The live parts on the rendered pedal, in drawing order (images first, touch areas last)."""
    wg = []
    for k, (p, kind, s) in FACE_KNOBS.items():
        x, y = face_origin(k)
        wg.append(dict(kind="face", param=p, x=x, y=y, cw=s, ch=s, strip="face_%s.png" % k.lower(), frames=127))
    for i, (p, frames, _) in enumerate(DIGIT_PARAMS):
        _, box = digit_strip(i)
        wg.append(dict(kind="lamp", param=p, x=box[0], y=box[1], cw=box[2], ch=box[3], strip="digit_%d.png" % i, frames=frames))
    _, box = rad_strip()
    wg.append(dict(kind="lamp", param="Rad Lamp", x=box[0], y=box[1], cw=box[2], ch=box[3], strip="glow_rad.png", frames=8))
    for nm, (p, names, frames, lv, pad) in LED_GROUPS.items():
        box = group_box(names, "leds", pad)
        wg.append(dict(kind="lamp", param=p, x=box[0], y=box[1], cw=box[2], ch=box[3], strip="grp_%s.png" % nm, frames=frames))
    for led, p in SINGLE_LEDS.items():
        _, box = single_led_strip(led)
        wg.append(dict(kind="lamp", param=p, x=box[0], y=box[1], cw=box[2], ch=box[3], strip="led_%s.png" % led, frames=2))
    # touch: the display picks BANK (tap = Q-Link, double tap = the list), the push buttons toggle, the footswitches
    bx, by, bw, bh = display_box()
    wg.append(dict(kind="row", param="Bank", x=bx, y=by, cw=bw, ch=bh, strip="pick_%dx%d.png" % (bw, bh), frames=2, tag="display"))
    for k, (led, p) in FACE_TOGGLES.items():
        x, y, _, _ = lens(k, "buttons")
        lx, ly, _, _ = lens(led)
        bx, by, bw, bh = touch_box((x + lx) / 2, (y + ly) / 2, 48, 48)
        wg.append(dict(kind="button", param=p, x=bx, y=by, cw=bw, ch=bh, on="clear_%dx%d.png" % (bw, bh), off="clear_%dx%d.png" % (bw, bh),
                       tag="pedal button"))
    for k, p in (("Activate", "Activate"), ("BankDn", "Bank Down"), ("BankUp", "Bank Up")):
        x, y, w, h = fs_box(k)
        wg.append(dict(kind="button", param=p, x=x, y=y, cw=w, ch=h, on="clear_%dx%d.png" % (w, h), off="clear_%dx%d.png" % (w, h),
                       tag="footswitch"))
    return wg


# ------------------------------------------------------------------------------------------------------------------
# The pages
# ------------------------------------------------------------------------------------------------------------------
def desk():
    """Behind everything: the butcher-block desk, lit like the pedal (render_pedal.py --desk)."""
    im = Image.open(os.path.join(CHASSIS, "desk.png")).convert("RGBA")
    if im.size != (W, HT):
        raise ValueError("tools/chassis/desk.png must be %dx%d" % (W, HT))
    return im


def lay_panel(im, pan, x, y):
    """Lay the deck on the desk: a tight contact shadow and a wider soft one, thrown right and down like the pedal's."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def draw_page(key):
    plate = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
    if plate.size != (W, HT):
        raise ValueError("tools/chassis/pedal.png must be %dx%d" % (W, HT))
    im = desk()
    im.alpha_composite(plate)                    # before the deck: its shadow must not dim the deck's labels
    lay_panel(im, deck_panel(PW, PH), PX, PY)
    sc = screw(14)
    for sx, sy in ((PX + 20, PY + 20), (PX + PW - 20, PY + 20), (PX + 20, PY + PH - 20), (PX + PW - 20, PY + PH - 20)):
        im.alpha_composite(sc, (sx - 7, sy - 7))
    deck = deck_widgets(key)
    p = Print(W, HT)
    for wd in deck:
        if wd["kind"] == "knob":
            vw = wd["cw"] - 12
            im.alpha_composite(value_slot(vw, VAL_H), (wd["x"] + 6, wd["y"] + wd["val_y"]))
        nm = NAMES[key][wd["param"]]
        p.text((wd["x"] + wd["cw"] / 2, wd["y"] + wd["name_y"]), nm, 16 if len(nm) < 10 else 14, INK, track=1.4, path=FONT_ARCHIVO)
    cw, xs, rows, ch, ks, name_y, val_y = geometry(key)
    for c, (title, col, _) in enumerate(PAGE_COLS[key]):
        p.text((xs[c] + cw / 2, PY + 28), title, 17, col, track=2.2, path=FONT_SEMI)
    if key == "CV":
        x = xs[0]
        p.text((x, PY + PH - 27), "ADDED BY GREASYCRATEZ: two built-in CV sources stand in for the CV / EXP jacks", 15, GOLD_HI,
               track=0.5, anchor="lm", path=FONT_MED)
    im.alpha_composite(p.flat())
    return im


def switch_img(cw, ch, on):
    """A deck switch: a black plate with a yellow edge, a red lamp (lit when on) and the state."""
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    pw, ph = cw - 24, SW_H - 6
    big = Image.new("RGBA", (pw * SS, ph * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, pw * SS - 1, ph * SS - 1], radius=8 * SS, fill=(16, 16, 15, 255), outline=rgba(CREAM), width=2 * SS)
    lx, ly, r = ph * SS * 0.5, ph * SS / 2, ph * SS * 0.17
    d.ellipse([lx - r * 1.5, ly - r * 1.5, lx + r * 1.5, ly + r * 1.5], fill=(6, 6, 6, 255))
    if on:
        draw_lit(d, lx, ly, r, r, LIT["red"], 1.0)
    else:
        d.ellipse([lx - r, ly - r, lx + r, ly + r], fill=(70, 18, 14, 255))
    pl = downsample(big, pw, ph)
    pr = Print(pw, ph)
    pr.text((ph * 0.95 + (pw - ph * 0.95) / 2, ph / 2 + 0.5), "ON" if on else "OFF", 22, INK if on else INK_DIM, track=2.0,
            path=FONT_ARCHIVO)
    pl.alpha_composite(pr.flat())
    im.alpha_composite(pl, (12, 2))
    return im


def key_img(cw, ch, word):
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    im.alpha_composite(key_plate(cw - 24, SW_H - 6, word), (12, 2))
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def overlay_of(p):
    return "menu overlay" if p in CHOICES else "knob overlay"


def cell_name(wd):
    k = wd["kind"]
    if k == "face":
        return "face_" + wd["strip"].split(".")[0]
    if k == "row":
        return "row_%s_%s" % (wd["strip"].split(".")[0], "menu" if wd["param"] in CHOICES else "knob")
    return "deck_%s_%d_%d_%d" % (wd["strip"].split(".")[0], wd["cw"], wd["ch"], wd["val_y"])


def cell_def(wd):
    w, h = wd["cw"], wd["ch"]
    k = wd["kind"]
    if k == "face":
        children = [focus_child(w, h), entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    elif k == "row":
        children = [focus_child(w, h), entry("pick", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"]), "0 0 %d %d" % (w, h),
                                             "No", "Show", "Always")]
    else:
        vw = w - 12
        children = [focus_child(w, h),
                    entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (wd["kx"], wd["ky"], wd["size"], wd["size"]),
                          "No", "Show", "Always"),
                    entry("value", "Label", label("Value", argb(VALUE), 22.0), "6 %d %d %d" % (wd["val_y"] - 1, vw, VAL_H),
                          "No", "Show", "Always")]
    return component_definition(acts(overlay_of(wd["param"])), children, "00000000")


def lamp_data(wd):
    return obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
               ("numFrames", wd["frames"]), ("handleName", "Data"))


def children_for(widgets, cell_defs):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        bounds = "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"])
        k = wd["kind"]
        if k == "button":
            ch.append(entry("%s %s" % (p, wd["tag"]), "Button", button_data(wd["on"], wd["off"], 1, 1), bounds, "No", "Hide", "Always",
                            remap=remap))
        elif k == "radio":
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"], wd["img"], wd["idx"], wd["n"]), bounds, "No",
                            "Hide", "Always", remap=remap))
        elif k == "lamp":
            ch.append(entry("%s %s" % (p, wd["strip"].split(".")[0]), "Image", lamp_data(wd), bounds, "No", "Hide", "Always", remap=remap))
        else:
            name = cell_name(wd)
            if name not in cell_defs:
                cell_defs[name] = cell_def(wd)
            nm = p + (" pedal" if k == "face" else (" pick " + wd["tag"] if k == "row" else ""))
            ch.append(entry(nm, name, obj(("version", 1), ("handleName", "Data")), bounds, "Yes", "Hide", "Always", remap=remap))
    return ch


def column_rects(deck):
    rects = []
    for c in sorted({wd["col"] for wd in deck if wd["col"] >= 0}):
        boxes = [(wd["x"], wd["y"], wd["cw"], wd["ch"]) for wd in deck if wd["col"] == c]
        l = min(b[0] for b in boxes) - QPAD
        t = min(b[1] for b in boxes) - QPAD
        r = max(b[0] + b[2] for b in boxes) + QPAD
        btm = max(b[1] + b[3] for b in boxes) + QPAD
        rects.append("%d %d %d %d" % (l, t, r - l, btm - t))
    return rects


def build_tui():
    cell_defs = {}
    bgc = "ff141413"
    tabs = []          # the deck pages fall back to the desk's brown, not bgc, while the image loads
    fw = face_widgets()
    for name, fk, sub, key in PAGES:
        deck = deck_widgets(key)
        ch = children_for(fw + deck, cell_defs)
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", sub),
                        ("componentDefinition", component_definition([], ch, "ff5e4330", bg_image="bg_%s.png" % key.lower())),
                        ("qlinkBoundsData", column_rects(deck))))
    defs = list(cell_defs.items())
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 2), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, chs in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(chs))))
    for n in BOOLS:
        if n not in CHOICES:
            replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap_cols(cols):
        """Column c of the 4 x 4 grid, read top to bottom (Q-Links 13, 9, 5, 1 for the first)."""
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = []
    for _, fk, sub, key in PAGES:
        entries.append(obj(("Tab", fk + 1), ("SubTab", sub + 1), ("Bank Direction", "Column"),
                           ("Q-Links", qmap_cols([c for _, _, c in PAGE_COLS[key]]))))
    entries.append(obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"),
                       ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC)))))
    prog = qmap_cols([["Gain", "Tone", "Mix", "Filter"], ["Samples", "Bits", "Bank", "Table"], ["Level", "Master", "Width", "Morph"],
                      ["Activate", "Tone On", "Dry", "Fine"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        DEFAULTS[p["name"]] = float(p.get("default") or 0.0)
        DISPLAYS[p["name"]] = p.get("display", "")
        if p["name"] in MENU_PARAMS:
            if not p.get("choices"):
                sys.exit('make_skin: "%s" should list its choices in params.json' % p["name"])
            CHOICES[p["name"]] = list(p["choices"])


# ------------------------------------------------------------------------------------------------------------------
# Previews: the defaults the plugin reports (plus a lit demo of the geiger count)
# ------------------------------------------------------------------------------------------------------------------
DEMO_PLAIN = {"Rad Lamp": 5}
DEMO_MAX = {"Rad Lamp": 7}


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def norm_of(p, demo=True):
    if demo and p in DEMO_PLAIN:
        return DEMO_PLAIN[p] / DEMO_MAX[p]
    return DEFAULTS.get(p, 0.0)


def frame_of(p, frames, demo=True):
    return int(round(norm_of(p, demo) * (frames - 1)))


def render_preview(bg, widgets, assets, qrects=(), demo=True):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 22)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k in ("face", "row", "lamp"):
            im.alpha_composite(frame(assets[wd["strip"]], frame_of(p, wd["frames"], demo), wd["frames"]), (wd["x"], wd["y"]))
        elif k == "knob":
            im.alpha_composite(frame(assets[wd["strip"]], frame_of(p, 127), 127), (wd["x"] + wd["kx"], wd["y"] + wd["ky"]))
            cx, cy = wd["x"] + wd["cw"] / 2.0, wd["y"] + wd["val_y"] + VAL_H / 2.0
            tracked(d, (cx, cy), DISPLAYS.get(p, ""), vf, rgba(VALUE), track=0.3)
        else:
            im.alpha_composite(assets[wd["on"] if norm_of(p, demo) >= 0.5 else wd["off"]], (wd["x"], wd["y"]))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    a = ap.parse_args()
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    # the pedal
    for k in FACE_KNOBS:
        save("face_%s.png" % k.lower(), face_pointer_strip(k))
    for i in range(len(DIGIT_PARAMS)):
        save("digit_%d.png" % i, digit_strip(i)[0])
    save("glow_rad.png", rad_strip()[0])
    for nm, (p, names, frames, lv, pad) in LED_GROUPS.items():
        save("grp_%s.png" % nm, group_strip(names, frames, lv, "leds", pad)[0])
    for led in SINGLE_LEDS:
        save("led_%s.png" % led, single_led_strip(led)[0])
    for wd in face_widgets():
        if wd["kind"] == "button" and wd["on"] not in assets:
            save(wd["on"], Image.new("RGBA", (wd["cw"], wd["ch"]), (0, 0, 0, 0)))
        elif wd["kind"] == "row":
            save(wd["strip"], Image.new("RGBA", (wd["cw"], wd["ch"] * 2), (0, 0, 0, 0)))
    # the deck
    save("knob_deck_58.png", deck_knob_strip(58))
    cw, _, _, ch, _, _, _ = geometry("GEIGER")
    save("sw_on.png", switch_img(cw, ch, True))
    save("sw_off.png", switch_img(cw, ch, False))
    for key in PAGE_COLS:
        for wd in deck_widgets(key):
            if wd.get("tag") == "deck key" and wd["on"] not in assets:
                save(wd["on"], key_img(wd["cw"], wd["ch"], wd["word"]))
    bgs = {}
    for name, fk, sub, key in PAGES:
        bgs[key] = draw_page(key)
        bgs[key].convert("RGB").save(os.path.join(a.out, "bg_%s.png" % key.lower()), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui()) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        fw = face_widgets()
        for name, fk, sub, key in PAGES:
            deck = deck_widgets(key)
            render_preview(bgs[key], fw + deck, assets, column_rects(deck)).convert("RGB").save(
                os.path.join(a.preview, "Isotopez - %s.png" % name))
            render_preview(bgs[key], fw + deck, assets, demo=False).convert("RGB").save(
                os.path.join(a.preview, "Isotopez - %s (clean).png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Isotopez - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
