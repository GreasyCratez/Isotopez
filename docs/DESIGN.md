# Isotopez: design

Modelled on a waveshaping bit-crusher pedal (a 12-bit processor with 512 tables, two CV/EXP inputs, a 2-digit
WAVETABLE display). Our own code, tables and art; the reference photo lives in `briefs/Isotopez-ref/` in the SDK
checkout and is never shipped. Name **Isotopez**, uid `Istp`, effect, BENT **GC-92**.

Sources: the maker's product page and online manual (controls, signal chain, the bank / table / morph scheme, the CV
destinations, the MIDI CC list). Tone3000 / captures: not searched; the drive is time-invariant enough that a capture
could be compared later.

## Sound (src/iso_engine.h)

- **Preamp**: 0 to +42 dB (knob law ^1.25), an asymmetric rational-tanh clip, a 25 Hz high-pass before it.
- **Tone**: a tilt round 650 Hz, Tone On bypasses it.
- **Processor, 2x oversampled** (47-tap Blackman half-band FIR up and down, 23 samples of latency; the dry and analog
  legs are delayed to match): sample & hold (150 Hz .. 2x the rate; Fine = the top four octaves), fractional bit
  quantising (1..12 bits; past 12 a gate, -70..-24 dB), Mask (AND 0xEDB on the 12-bit code), Pre WT (bits before the
  table), then the table lookup with linear interpolation; Morph smooths the table index over 30 ms, a bank change
  crossfades over 20 ms.
- **Tables** (src/iso_tables.h): 32 banks x 16 tables x 1025 points, built once from formulas, shared by every
  instance, each centred (no DC) and peak-normalised. The real tables are not published; ours follow the same idea
  (drive, folds, rectifiers, harmonics, steps, logic, noise...), table 0 of a bank gentle, table F the extreme.
- **After**: DC block (8 Hz), a TPT state-variable low-pass (Q 1.1) 150 Hz..open, Mix with a clean dry leg, Level and
  Master (50 % = unity each).
- **Level match**: make-up `max(1 / (0.92 g), 0.42)` follows the preamp gain; a governor with a K-weighting-like
  shelf (+4 dB above 1.5 kHz) holds the wet loudness at or under 0.94 of the input (30 ms attack), then a soft knee.
- **Safety**: NaN / Inf input is replaced by 0 before the processor, envelope, governor and dry delay; the table read
  clamps NaN-proof (`x < 1 ? (x > -1 ? x : -1) : 1`). Without that, a NaN became a wild table index (found by the
  stress test under UBSan).
- **CV 1 / 2** (ours, stand in for the jacks): 8 sources, 9 destinations, computed every 16 samples.
- **BENT**: Jitter, Swap (bit lines 10<->3 and 9<->5), Addr (address XOR masks), Loop (output into the preamp, gated
  by the input envelope so it never sings on its own), Stick, Rads (1.2 ms clicks, rate and size follow the input),
  Core Stock / Overclk / Brownout. Bend off is bit-identical to no bends.

## Face: real vs ours (3D route: tools/face_geom.py, face_paint.py, render_pedal.py, make_skin.py)

| Part | Real pedal | Isotopez |
|---|---|---|
| Enclosure | yellow box, jacks on the top edge | warning-yellow enamel under a clear coat, six jacks standing out of the back wall (OUTPUT, INPUT, CV/EXP 1, CV/EXP 2, 9VDC, MIDI IN) |
| Title | the product name in black pixel letters with a red outline | **ISOTOPEZ** in our own 5x7 pixel letters, black with a red shadow |
| Art | red / black pixel cascades | our own pixel cascades top left and bottom right |
| Knobs | black knurled knobs, white line | ten fluted black knobs with a smooth cap; the white line is a live film strip in the plate's perspective |
| Displays | red-framed 7-segment, 2-digit WAVETABLE and 1-digit PRESET | 2-digit WAVETABLE (bank hex with a decimal point for 16..31, table hex) and a 1-digit **COUNT** (ours: the geiger count of the signal), warped onto glass windows |
| Radiation symbol | red trefoil | a red trefoil that glows with the COUNT (8-frame strip) |
| CV matrix | CV1 / CV2 LED columns, eight destinations | the same; each column lights its CV's destination |
| Buttons + LEDs | small buttons with red LEDs | ON, DRY, FINE, MASK, PRE WT, MORPH: square black buttons, red LEDs (touch toggles) |
| Footswitches | ACTIVATE, PRESET down / up | ACTIVATE (white lamp), BANK down / up |
| Logo | maker logo | the Greasy.wtf mark and "WAVETABLE CRUSHER" |

## Pages and Q-Links (vertical columns of four)

- **GEIGER**: pedal + deck: TONE (Gain, Tone, Mix, Filter) / CRUSH (Smpls, Bits, Bank, Table) / OUTPUT (Level, Master,
  Width, Morph) / MODES (Tone On, Dry, Fine, Mask switches).
- **CV** (ours): CV 1 / CV 2 (Source, Rate, Depth, Dest) / MORE (Pre WT, Activate, Bank Down, Bank Up). The page says
  the CVs are ours.
- **BENT** (GC-92): black mask, a radiation trefoil in the copper, a Geiger-Mueller tube on the board. Two columns:
  Jitter, Swap, Addr, Loop / Stick, Rads, Core, Bend.
- Program Mode Q-Links: Gain Tone Mix Filter / Smpls Bits Bank Table / Level Master Width Morph / Activate Tone On Dry
  Fine.

## What still differs

No preset slots or preset footswitches, no MIDI CC chart, no CV jacks (built-in CVs instead), our own tables. The
deck's pages and the CV page are ours.
