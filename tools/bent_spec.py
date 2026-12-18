"""bent_spec.py - Isotopez's BENT page: the wavetable crusher's board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Isotopez's board).

The board is a small 12-bit DSP box: a DSP chip (crystal Y1) runs the sample & hold, the bit crusher and the wavetable
lookup, a ROM holds the 512 tables, a codec turns the audio to numbers and back, an MCU runs the knobs, the displays and
the sample clock, an op-amp buffers the output, and a little Geiger-Mueller tube sits by the COUNT display. The bends:
  JITTER   a cap pulled on the MCU's sample-clock timer   -> the sample & hold clock wanders: grainy, unsteady crush
  SWAP     two codec data lines crossed                    -> bits trade places: harsh digital splatter
  ADDR     a ROM address line lifted                       -> the wavetable lookup skips: tables break up into steps
  LOOP     a wire from the output buffer back to the input -> the crusher feeds itself (only while you play)
  STICK    a leaky hold cap on the sample & hold           -> samples stick and stretch
  RADS     the tube's click line patched into the audio    -> geiger ticks that follow how hard you play
  CORE     three taped jumpers on the clock lines          -> Stock, Overclk (the processor runs hot), Brownout (drop-outs)
  BEND     the toggle that switches all of it in (down = the stock pedal)
Black solder mask, a radiation trefoil in the copper, REV GC-92.

Q-Links in COLUMNS (the house direction): left column (bank 1) Jitter, Swap, Addr, Loop; right column (bank 2) Stick,
Rads, Core, BEND. The two-column layout and the trefoil mascot are registered here at import, so bent_board.py stays
identical to the master.
"""

import math

import bent_board as bb

# ---- Isotopez's own mascot (added to the shared board's tables at import)
_mascot_mask = bb.mascot_mask


def _trefoil_mask(kind, x, y, s=1.0):
    """A radiation trefoil inside a ring, like a warning badge."""
    if kind != "trefoil":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    K = bb.K
    cx, cy = x + 150 * s, y + 100 * s

    def ell(r, fill):
        d.ellipse([(cx - r * s) * K, (cy - r * s) * K, (cx + r * s) * K, (cy + r * s) * K], fill=fill)

    ell(66, 255)
    ell(58, 0)
    R = 50
    for centre in (90.0, 210.0, 330.0):
        pts = []
        for k in range(25):
            a = math.radians(centre - 30 + 60 * k / 24)
            pts.append((cx + R * s * math.cos(a), cy + R * s * math.sin(a)))
        for k in range(25):
            a = math.radians(centre + 30 - 60 * k / 24)
            pts.append((cx + R * 0.32 * s * math.cos(a), cy + R * 0.32 * s * math.sin(a)))
        d.polygon([(px * K, py * K) for px, py in pts], fill=255)
    ell(R * 0.2, 255)
    return m, [], [(cx, cy, 3.0 * s)]


bb.mascot_mask = _trefoil_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


_control_layout = bb.control_layout


def _layout_48(ctl, row, col):
    """The CORE segments at 50 px tall (the shared board draws them 40 px, under the 48 px touch minimum)."""
    out = _control_layout(ctl, row, col)
    for wd in out:
        if wd["kind"] == "bseg":
            wd["y"] -= 3
            wd["h"] = 50
    return out


bb.control_layout = _layout_48


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
MCU = (500, 100)         # the MCU: knobs, displays, the sample clock (JITTER on its timer cap)
CODEC = (720, 104)       # the audio codec (SWAP crosses two of its data lines)
DSP = (500, 214)         # the 12-bit DSP: sample & hold, bits, wavetable lookup
XTAL = (660, 214)        # the DSP's crystal
ROM = (720, 300)         # the wavetable ROM (ADDR on an address line)
REG = (420, 334)         # the regulator
AMP = (560, 350)         # the output op-amp (LOOP takes its output back to the input)
TCAP = (446, 428)        # the MCU timer cap (JITTER): pulled
HOLD = (364, 214)        # the sample & hold cap (STICK): a leaky one swapped in
TUBE = (330, 478)        # the Geiger-Mueller tube (RADS)


def parts(d, lyr):
    _ = lyr
    bb.dip(d, MCU[0], MCU[1], 14, 140, 48, ["MCU", "S/H CLK"], print_size=14)
    bb.silk_text(d, (MCU[0] - 92, MCU[1] - 14), "U3", 14)
    bb.dip(d, DSP[0], DSP[1], 14, 120, 44, ["DSP12", "CRUSH"], print_size=13)
    bb.silk_text(d, (DSP[0] - 82, DSP[1] - 14), "U1", 14)
    bb.dip(d, CODEC[0], CODEC[1], 8, 96, 40, ["CODEC", "A/D D/A"], print_size=12)
    bb.silk_text(d, (CODEC[0] + 56, CODEC[1] - 14), "U2", 14)
    bb.crystal(d, XTAL[0], XTAL[1], "24.576")
    bb.silk_text(d, (XTAL[0] - 30, XTAL[1] - 34), "Y1", 13)
    bb.dip(d, ROM[0], ROM[1], 8, 96, 40, ["WT ROM", "512"], print_size=12)
    bb.silk_text(d, (ROM[0] + 56, ROM[1] - 14), "U4", 14)
    bb.electrolytic(d, REG[0], REG[1], 20, "220u", col=(30, 30, 34))
    bb.silk_text(d, (REG[0] + 26, REG[1] - 18), "3V3", 12)
    bb.dip(d, AMP[0], AMP[1], 8, 80, 36, ["OP AMP"], print_size=12)
    bb.silk_text(d, (AMP[0] + 48, AMP[1] - 6), "U5", 13)
    bb.dip(d, TCAP[0], TCAP[1], 4, 44, 24, ["TMR"], print_size=11)
    bb.silk_text(d, (TCAP[0] - 76, TCAP[1] - 8), "TIMER", 12)
    bb.ceramic(d, HOLD[0], HOLD[1], 8, "222")
    bb.silk_text(d, (HOLD[0] - 14, HOLD[1] + 18), "S/H", 12)
    bb.axial(d, TUBE[0], TUBE[0] + 120, TUBE[1], (210, 226, 220), bands=(), length=120, height=22, glass=True)
    bb.silk_text(d, (TUBE[0] + 30, TUBE[1] + 18), "GM TUBE", 13)
    bb.ceramic(d, TCAP[0] + 50, TCAP[1], 8, "104")


def on_tape(d, lyr):
    _ = lyr
    # CORE: three taped jumpers on the clock lines (Stock, Overclk, Brownout)
    for x, label, col in ((640, "STK", (30, 60, 140)), (724, "OVR", (220, 110, 40)), (808, "BRN", (200, 60, 50))):
        bb.film_box(d, x, 540, 46, 24, label, col)
        bb.leads(d, (x - 12, 552), (x - 16, 564), 2)
        bb.leads(d, (x + 12, 552), (x + 16, 564), 2)


PRODUCT = "Isotopez"
TABS = ["GEIGER", "CV", "BENT"]
ACTIVE = 2
DEMO = {"Jitter": (0.25, "25 %"), "Swap": (0.0, "Off"), "Addr": (0.3, "30 %"), "Loop": (0.2, "20 %"),
        "Stick": (0.0, "Off"), "Rads": (0.4, "40 %"), "Core": (0, ""), "Bend": (1, "")}

SPEC = dict(
    mask="black",
    title="ISOTOPEZ",
    rev="REV GC-92",
    mascot=("trefoil", 618, 364, 0.70),
    seed=92,
    top=[
        dict(kind="knob", param="Jitter", name="Jitter", pad_dx=LPAD, to=(TCAP[0] - 10, TCAP[1] + 22),
             path=bb.route_hv(lpad(0), (TCAP[0] - 10, TCAP[1] + 22))),
        dict(kind="knob", param="Swap", name="Swap", pad_dx=LPAD, to=(CODEC[0] - 40, CODEC[1] + 26),
             path=bb.route_hv(lpad(1), (CODEC[0] - 40, CODEC[1] + 26))),
        dict(kind="knob", param="Addr", name="Addr", pad_dx=LPAD, to=(ROM[0] - 44, ROM[1] + 12),
             path=bb.route_hv(lpad(2), (ROM[0] - 44, ROM[1] + 12))),
        dict(kind="knob", param="Loop", name="Loop", pad_dx=LPAD, to=(AMP[0] - 36, AMP[1] + 12),
             path=bb.route_hv(lpad(3), (AMP[0] - 36, AMP[1] + 12))),
    ],
    bottom=[
        dict(kind="knob", param="Stick", name="Stick", pad_dx=RPAD, to=(HOLD[0] + 8, HOLD[1] + 4),
             path=bb.route_hv(rpad(0), (HOLD[0] + 8, HOLD[1] + 4))),
        dict(kind="knob", param="Rads", name="Rads", pad_dx=RPAD, to=(TUBE[0] + 118, TUBE[1]),
             path=bb.route_hv(rpad(1), (TUBE[0] + 118, TUBE[1]))),
        dict(kind="seg", param="Core", name="Core", options=["Stock", "Overclk", "Brownout"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(MCU[0] + 72, MCU[1]), (CODEC[0] - 50, CODEC[1])],
        [(DSP[0] + 62, DSP[1] - 8), (600, DSP[1] - 8), (600, MCU[1] + 14), (MCU[0] + 72, MCU[1] + 14)],
        [(XTAL[0] - 30, XTAL[1]), (DSP[0] + 62, DSP[1] + 8)],
        [(ROM[0] - 50, ROM[1]), (640, ROM[1]), (640, DSP[1] + 20), (DSP[0] + 62, DSP[1] + 20)],
        [(AMP[0] + 42, AMP[1]), (ROM[0] - 50, ROM[1] + 12)],
        [(MCU[0] - 72, MCU[1] + 8), (420, MCU[1] + 8), (420, DSP[1] - 8), (DSP[0] - 62, DSP[1] - 8)],
        [(TCAP[0] + 24, TCAP[1]), (AMP[0] - 42, TCAP[1]), (AMP[0] - 42, AMP[1] + 12)],
    ],
    parts=parts,
    tape=[(724, 544, 262, 46, 0.8, 90), (REG[0] + 10, REG[1] + 30, 84, 24, -4.0, 18)],
    on_tape=on_tape,
    wires=[
        ((CODEC[0] - 30, CODEC[1] + 22), (690, 160), (770, 160), (CODEC[0] + 26, CODEC[1] + 22), (226, 60, 60)),   # SWAP: data lines crossed
        ((AMP[0] + 30, AMP[1] + 16), (620, 420), (420, 420), (REG[0] + 30, REG[1] - 10), (240, 200, 40)),       # LOOP: output to input
        ((TUBE[0] + 120, TUBE[1] - 6), (520, 440), (640, 300), (DSP[0] + 40, DSP[1] + 24), (236, 236, 236)),     # RADS: tube clicks to audio
    ],
    leads=[],
    glue=[(HOLD[0], HOLD[1], 24, 20), (TUBE[0] + 60, TUBE[1], 40, 22)],
    kapton=[(ROM[0] + 30, ROM[1] + 34, 56, 14, 6, 21)],
    notes=[
        (640, 40, "data lines crossed", 19, -2),
        (780, 196, "rom skips", 19, 3),
        (338, 262, "leaky hold cap", 19, 3),
        (462, 270, "output into input", 19, -3),
        (420, 520, "tube clicks in", 19, -2),
        (520, 452, "clock cap pulled", 19, 2),
        (616, 500, "clock jumpers", 19, -3, bb.PAINT_RED),
        (866, 566, "half-life: forever", 20, -5),
    ],
    arrows=[],
    skulls=[(1150, 120, 10)],
    stars=[(372, 52), (944, 440)],
    tag=(856, 330),
    legend=(360, 570),
)
