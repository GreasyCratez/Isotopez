// iso_params.h - Isotopez parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.

#pragma once

namespace isp {

enum P
{
    kMaster,                        // MASTER: output volume (50 % = unity). Param 0: nudged by the host on load
    // --- the face, row by row, as on the pedal -------------------------------------------------------------------
    kGain,                          // GAIN: the analog gain circuit in front of the processor
    kTone,                          // TONE: dark .. bright tilt in front of the processor (TONE ON switches it in)
    kMix,                           // MIX: dry (or the analog gain circuit, DRY off) .. processed
    kFilter,                        // FILTER: the anti-alias low pass after the processor, 150 Hz .. open
    kSamples,                       // SMPLS: the processor's sample rate
    kBits,                          // BITS: 1 .. 8 .. 12 bits, then GATE (12 bits + a noise gate whose threshold rises)
    kBank,                          // BANK: 32 banks of wavetables, 0..F then 0...F. (the dotted ones)
    kTable,                         // TABLE: 16 tables a bank (0..15; with MORPH on, in-between values blend)
    kLevel,                         // LEVEL: the preset's own volume (50 % = unity)
    kToneOn,                        // TONE ON button
    kDry,                           // DRY button: MIX blends dry <-> processed (off: analog gain circuit <-> processed)
    kFine,                          // FINE button: SMPLS covers only the top of its range
    kMask,                          // MASK button: the bit pattern is ANDed, some codes never come out
    kPreWt,                         // PRE WT button: bits / mask / gate in front of the wavetable instead of after it
    kMorph,                         // MORPH button: TABLE blends smoothly between neighbouring tables
    kEngage,                        // ACTIVATE footswitch (on = effect)
    // --- ours (CV page): the two CV / EXP jacks become two built-in modulators with the pedal's routing matrix -----
    kWidth,                         // the right channel's sample clock runs a little off the left's: stereo grit
    kCv1Src, kCv1Rate, kCv1Depth, kCv1Dest,
    kCv2Src, kCv2Rate, kCv2Depth, kCv2Dest,
    // --- the two PRESET footswitches become BANK down / up (the MPC's programs replace the pedal's presets) ----------
    kBankDn, kBankUp,               // keys: any flip = one step (wraps round 32 banks)
    // --- display only (written by the plugin; a host write is ignored) ------------------------------------------
    kDRad,                          // the radiation lamp: 0..7, how hard the processor is working (geiger ticks)
    // --- BENT page: the processor board after a circuit bender; inert while Bend is off ----------------------------
    kBJitter, kBSwap, kBAddr, kBLoop, kBStick, kBRads, kBCore, kBend,
    kNumParams
};

inline bool isDisplay(int i) { return i == kDRad; }
inline bool isKey(int i) { return i == kBankDn || i == kBankUp; }

}  // namespace isp
