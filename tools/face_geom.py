"""Isotopez face geometry, shared by the print (face_paint.py), the 3D bake (render_pedal.py) and the skin (make_skin.py).
No dependencies.

Face units = pixels of the flat print at K = 1: 600 wide x 492 tall (a landscape box, 5.8 x 4.75 in), origin top left.
Positions were laid out from the reference photo (briefs/Isotopez-ref/front.jpg: jacks along the top, the title, a top
row GAIN / TONE / 2-digit WAVETABLE display / MIX / FILTER, a row of six knobs SMPLS / BITS / BANK / TABLE / LEVEL /
MASTER, then the CV matrix, the radiation symbol, the one-digit display and three footswitches) and squared up, so it
reads like the real panel; the drawing is ours.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 600, 492
PED_W = 5.8                           # inches across
PED_L = PED_W * FH / FW               # 4.76 deep
PED_H = 1.45                          # box height
UNIT = PED_W / FW                     # inches per face unit
CX = FW / 2.0

ROW1, ROW2 = 148, 288                 # knob centre lines
KNOB_R = 22.5

# all ten knobs are the same black knurled knob with a white line: (u, v, radius)
KNOBS = {"Gain": (118, ROW1, KNOB_R), "Tone": (200, ROW1, KNOB_R), "Mix": (400, ROW1, KNOB_R), "Filter": (482, ROW1, KNOB_R),
         "Samples": (80, ROW2, KNOB_R), "Bits": (168, ROW2, KNOB_R), "Bank": (256, ROW2, KNOB_R), "Table": (344, ROW2, KNOB_R),
         "Level": (432, ROW2, KNOB_R), "Master": (520, ROW2, KNOB_R)}

# the 2-digit WAVETABLE display (bank, table) and the 1-digit COUNT display: glass windows and one cell per digit
DISPLAY = (262, 116, 338, 172)
DIGIT_W, DIGIT_H = 30, 44
DIGITS = [(268, 122, DIGIT_W, DIGIT_H), (302, 122, DIGIT_W, DIGIT_H)]
DISPLAY2 = (386, 346, 420, 398)
DIGIT2 = (390, 350, 26, 44)

# lamps: name -> (u, v, colour name)
LED_R = 5.0
LEDS = {
    "tone_on": (244, 104, "red"), "dry": (356, 104, "red"),
    "fine": (80, 206, "red"), "mask": (144, 206, "red"), "pre_wt": (192, 206, "red"), "morph": (300, 206, "red"),
    "activate": (40, 386, "white"),
}
# the CV matrix: two columns of eight small LEDs, one per destination (GAIN .. FILTER)
CV_ROWS = ["GAIN", "TONE", "SMPLS", "BITS", "BANK", "TABLE", "MIX", "FILTER"]
CV_BOX = (128, 334, 250, 428)
CV_COL = (146, 232)                   # the CV1 and CV2 LED columns
CV_Y0, CV_DY = 348, 10.6
CV_LED_R = 3.3
for _i, _n in enumerate(CV_ROWS):
    LEDS["cv1_%d" % _i] = (CV_COL[0], CV_Y0 + _i * CV_DY, "red")
    LEDS["cv2_%d" % _i] = (CV_COL[1], CV_Y0 + _i * CV_DY, "red")
LAMP_R = 6.4                          # the ACTIVATE lamp is a little bigger


def led_radius(name):
    if name.startswith("cv"):
        return CV_LED_R
    return LAMP_R if name == "activate" else LED_R


# small square-ish push buttons: name -> (u, v)
BTN_R = 8.2
BUTTONS = {"ToneOn": (244, 124), "Dry": (356, 124), "Fine": (80, 224), "Mask": (144, 224), "PreWt": (192, 224), "Morph": (300, 224)}

# the radiation symbol (printed; a live glow follows the COUNT)
RAD_C, RAD_R = (300, 372), 30
MARK_C, MARK_W = (466, 372), 82     # the Greasy.wtf mark

# footswitches (ACTIVATE, BANK down, BANK up)
FS = {"Activate": (84, 440), "BankDn": (300, 440), "BankUp": (516, 440)}
FS_ROT = {"Activate": -4.0, "BankDn": 7.0, "BankUp": 15.0}
WORD_C = (300, 56)                    # the wordmark's centre
# jacks along the back wall: (fraction across, big?) OUTPUT, INPUT, CV/EXP 1, CV/EXP 2, 9VDC, MIDI
JACKS = ((0.13, True), (0.30, True), (0.47, True), (0.62, True), (0.76, False), (0.90, False))


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
