# Isotopez

![Isotopez](docs/screenshots/isotopez.png)

A **waveshaping bit crusher** for Akai MPC standalones, by GreasyCratez. A drive stage and a tilt tone feed a 12-bit
processor: sample rate reduction, bit depth (down to a single bit, or a noise gate past the 12-bit end), and 512
waveshaping tables in 32 banks of 16 that the signal is pushed through. After it, an anti-alias low-pass filter, a
dry / wet mixer and an output level. From warm fuzz and octave-up rectifier tones to broken 8-bit consoles, ring-mod
clang and full digital meltdown.

Modelled on the WMD Geiger Counter Pro (its online manual was the reference: controls, signal chain, the 32 x 16
tables, the CV matrix). None of its code, tables, art or name is used. Our own DSP, MIT licence.

## What it does

Signal path (as on the pedal): **preamp (GAIN) -> TONE -> 12-bit processor (SMPLS, BITS, wavetable) -> FILTER -> MIX ->
LEVEL -> MASTER**.

| Control | What |
|---|---|
| Gain | the preamp, 0 to +42 dB into the processor (an asymmetric soft clip on the way) |
| Tone | a tilt EQ round 650 Hz: dark to bright. **Tone On** switches it in or out |
| Smpls | sample & hold rate, 150 Hz to full rate (2x oversampled, so the aliasing is the clean digital kind). **Fine** = the top four octaves across the whole knob |
| Bits | 1 to 12 bits (8 marked), then GATE: the 12-bit end turns into a noise gate, -70 to -24 dB. **Mask** ANDs the 12-bit code with a fixed pattern (missing-bit grit). **Pre WT** crushes before the wavetable instead of after it |
| Bank / Table | 32 banks x 16 waveshaping tables. **Morph** glides between neighbouring tables instead of stepping |
| Filter | the anti-alias low-pass with a little resonance, 150 Hz to open |
| Mix | dry / wet. **Dry** off = the wet leg only on full Mix (a clean dry leg otherwise) |
| Level | wet level, 50 % = unity (a make-up gain follows GAIN so the crushed sound sits at the input's level) |
| Master | the output, 50 % = unity |
| Activate | the footswitch: a 10 ms fade, bit-exact dry when off |

The 32 banks (hex 0-F, then 0.-F. with the decimal point, the way the display shows them): Drive, Clip, Fold, Tri Fold,
Rectify, Harmonic, Odd Stack, Stairs, Tube, Sine, XOR, Pulse, Ripple, Curve, Drift, Noise, Wrap, Fold Harm, Gray, Ring,
Chirp, Reverse, Crossover, Spikes, Half Wave, Formant, Soft Steps, Logistic, Zigzag, Cheby Mix, Bit Mask, Meltdown.
Every table is ours (written from formulas in `src/iso_tables.h`), centred and peak-normalised so a bank change never
jumps in level; changing bank crossfades over 20 ms.

**The two displays**: WAVETABLE shows bank and table; COUNT is the geiger count of the signal (how hard you play),
and the radiation symbol glows with it.

### Ours (not on the pedal)

- **CV 1 / CV 2** (CV page): the pedal has two CV/EXP jacks you route to GAIN, TONE, SMPLS, BITS, BANK, TABLE, MIX or
  FILTER. An MPC has no CV in, so each is a built-in source: Sine, Triangle, Ramp Up, Ramp Down, Square, Random,
  Smooth random or Envelope (follows your playing), with Rate (0.02-20 Hz) and Depth (+/-). The CV matrix LEDs on the
  pedal show where each goes.
- **Width**: the right channel's sample clock runs up to 3.5 % faster, so the crush beats into stereo.
- **Bank Down / Bank Up** footswitches step the bank (the pedal's are preset up / down; the MPC keeps presets itself).
- **Level match**: a gain-following make-up and a wet-level governor (a K-weighting-like shelf, never louder than what
  comes in) keep every setting at the input's loudness (the house level-match rule).

### BENT page (GC-92)

The DSP board after a circuit bender got to it: **Jitter** (the sample clock wanders), **Swap** (two codec data lines
crossed: harsh bit splatter), **Addr** (a ROM address line lifted: the wavetable read jumps), **Loop** (output wired
back into the input, only while you play), **Stick** (a leaky hold cap: samples stick), **Rads** (geiger ticks that
follow how hard you play), **Core** Stock / Overclk / Brownout (random drop-outs), **Bend** (off = the stock plugin,
bit for bit).

## Pages and Q-Links

Q-Links in vertical columns of four.

- **GEIGER**: the pedal + deck. TONE (Gain, Tone, Mix, Filter) / CRUSH (Smpls, Bits, Bank, Table) / OUTPUT (Level,
  Master, Width, Morph) / MODES (Tone On, Dry, Fine, Mask). On the pedal: the six push buttons toggle, tapping the
  WAVETABLE display picks BANK (double tap = the list), the footswitches are ACTIVATE, BANK down, BANK up.
- **CV**: CV 1 (Source, Rate, Depth, Dest) / CV 2 / MORE (Pre WT, Activate, Bank Down, Bank Up).
- **BENT**: two columns, Bend last.

**MPC Sample (Knob FX)**: Gain / Table / Mix, SHIFT: Smpls / Bits / Bank. Program 0 "Isotope Init" crushes with those
six alone.

## Programs

25: Isotope Init, Fallout Fuzz, Half-Life, Gamma Gate, Octave Isotope, Ring Reactor, Overflow, 8-Bit Console,
Telephone Ghost, Robot Choir, Folded Sun, Breathing Tables, Chaos Theory, Dead Zone, Mask Off, Glass Steps, Analog
Blend, Sweep Lab, Meltdown, Fine Grain, Xenon XOR, and 4 Bent programs (Geiger Ticks, Address Fault, Feedback Core,
Brownout). All level-matched: `level_check` -2.0 .. +0.8 dB, `wet_check` 26 PASS.

## Not modelled

The pedal's 16 preset slots and preset footswitches (the MPC's own programs do that), its MIDI CC chart (the MPC maps
its own controls), the CV/EXP jacks (replaced by the two built-in CVs). The real tables are not published: ours are
our own set with the same idea (see `docs/DESIGN.md`).

## Install

Copy the folder `GreasyCratez - VST - Isotopez` into a `VST2 Plugins` folder on a drive of the MPC. Needs **MPC OS
3.10.1 or later** with **Preferences -> Enhancements (Beta) -> Enable Enhancements and External Plugin Support** on.
It is an effect, so it also runs on the **MPC Sample** as Knob FX (firmware 1.4.0 or later; MIDI Config -> Dev
Enhancements (Beta) -> Custom Plug-In Support), installed through the microSD card in SD Card Access mode.

## Status

0.1.0, 2026-12-18: first public release. Built and tested on the PC (DSP tests, stress test with NaN / storm input,
host_sim PASS 20/0/0, arm32 + arm64 validate 0/0, preset report PASS, level_check, wet_check 0 WARN, Knob FX check, UI
previews, desktop editor snapshots) and tested on an MPC Key 61 (MPC OS 3.11.0.12). Not tested on an MPC Sample, and
the Linux sanitizer run (`tools/check_linux.sh`) is not claimed: its CPU threshold fails under ASan on a slow WSL
machine (10x realtime against 40x required), the other checks were not completed. CPU: about 1 % of one PC core
(2x oversampled); expect a few percent of an MPC core.

Build: `python tools/build_all.py`. Tests: `python tools/run_tests.py`. Demo WAVs of every program (a plucked riff):
build `tests/render_demos.cpp` (command at its top), run `build/render_demos.exe build/demos`.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf) ·
[Reddit u/GreasyCratez](https://www.reddit.com/user/GreasyCratez/),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Changes

* **0.1.1** (2026-12-31): skin only: the pedal and its control deck lie on a butcher-block desk.
* **0.1.0** (2026-12-18): first public release.

## Licence

MIT, (c) 2026 GreasyCratez. Fonts in `tools/fonts/` are under their own free licences (SIL OFL 1.1, DejaVu), files beside them. The skin's 3D plate is our own
Blender model (`tools/render_pedal.py`); no maker artwork, logo or photo is shipped.
