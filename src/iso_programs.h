// iso_programs.h - Isotopez defaults and factory programs (shared with the tests).
//
// SPDX-License-Identifier: MIT
//
// Program 0 "Isotope Init" is a working, engaged pedal that only needs the six MPC Sample Knob FX knobs (Gain, Table,
// Mix; SHIFT: Samples, Bits, Bank). The others each show off a different corner of the box, then the "Bent:" ones.
// Names and settings are ours.

#pragma once

#include "iso_engine.h"
#include "iso_params.h"

#include <vector>

namespace iso {

using namespace isp;

struct KV { int p; float v; };
struct ProgDef { const char* name; std::vector<KV> kv; };

struct Defaults
{
    float v[kNumParams];
    Defaults()
    {
        for (float& x : v) x = 0.0f;
        v[kMaster] = 0.5f;
        v[kGain] = 0.55f; v[kTone] = 0.55f; v[kMix] = 1.0f; v[kFilter] = 0.85f;
        v[kSamples] = 0.85f; v[kBits] = 0.62f; v[kBank] = 0; v[kTable] = 7.0f; v[kLevel] = 0.5f;
        v[kToneOn] = 1; v[kDry] = 1; v[kFine] = 0; v[kMask] = 0; v[kPreWt] = 0; v[kMorph] = 0; v[kEngage] = 1;
        v[kWidth] = 0.25f;
        v[kCv1Src] = kSSine; v[kCv1Rate] = 0.4f; v[kCv1Depth] = 0.75f; v[kCv1Dest] = kDOff;
        v[kCv2Src] = kSEnv; v[kCv2Rate] = 0.4f; v[kCv2Depth] = 0.75f; v[kCv2Dest] = kDOff;
        v[kBCore] = kStock; v[kBend] = 0;
    }
};
inline const Defaults& defaults() { static const Defaults d; return d; }

inline const std::vector<ProgDef>& programs()
{
    static const std::vector<ProgDef> p = {
        { "Isotope Init", {} },
        { "Fallout Fuzz", { { kGain, 0.78f }, { kTone, 0.6f }, { kBank, 0 }, { kTable, 11 }, { kSamples, 0.92f }, { kBits, 0.7f }, { kFilter, 0.78f } } },
        { "Half-Life", { { kGain, 0.5f }, { kBank, 7 }, { kTable, 6 }, { kSamples, 0.6f }, { kBits, 0.4f }, { kFilter, 0.75f } } },
        { "Gamma Gate", { { kGain, 0.85f }, { kBank, 1 }, { kTable, 12 }, { kSamples, 0.9f }, { kBits, 0.9f }, { kTone, 0.45f }, { kFilter, 0.8f } } },
        { "Octave Isotope", { { kGain, 0.34f }, { kLevel, 0.82f }, { kBank, 5 }, { kTable, 1 }, { kSamples, 1.0f }, { kBits, 0.75f }, { kTone, 0.68f }, { kFilter, 0.9f } } },
        { "Ring Reactor", { { kGain, 0.45f }, { kBank, 9 }, { kTable, 5 }, { kSamples, 0.55f }, { kBits, 0.72f }, { kFilter, 0.7f } } },
        { "Overflow", { { kGain, 0.5f }, { kBank, 16 }, { kTable, 6 }, { kSamples, 0.8f }, { kBits, 0.7f }, { kFilter, 0.72f } } },
        { "8-Bit Console", { { kGain, 0.6f }, { kBank, 11 }, { kTable, 9 }, { kSamples, 0.45f }, { kBits, 0.5f }, { kFilter, 0.68f } } },
        { "Telephone Ghost", { { kGain, 0.4f }, { kBank, 0 }, { kTable, 3 }, { kSamples, 0.38f }, { kBits, 0.55f }, { kTone, 0.8f }, { kFilter, 0.45f }, { kMix, 0.9f } } },
        { "Robot Choir", { { kGain, 0.4f }, { kBank, 25 }, { kTable, 6 }, { kSamples, 0.32f }, { kBits, 0.68f }, { kWidth, 0.8f }, { kFilter, 0.62f } } },
        { "Folded Sun", { { kGain, 0.55f }, { kBank, 2 }, { kTable, 6 }, { kMorph, 1 }, { kSamples, 0.9f }, { kBits, 0.72f },
                          { kCv1Src, kSSmooth }, { kCv1Rate, 0.42f }, { kCv1Depth, 0.85f }, { kCv1Dest, kDTable } } },
        { "Breathing Tables", { { kGain, 0.5f }, { kBank, 17 }, { kTable, 0 }, { kMorph, 1 }, { kSamples, 0.88f }, { kBits, 0.7f }, { kFilter, 0.78f },
                                { kCv1Src, kSEnv }, { kCv1Depth, 0.9f }, { kCv1Dest, kDTable } } },
        { "Chaos Theory", { { kGain, 0.55f }, { kBank, 27 }, { kTable, 8 }, { kSamples, 0.75f }, { kBits, 0.66f }, { kFilter, 0.7f },
                            { kCv1Src, kSRandom }, { kCv1Rate, 0.55f }, { kCv1Depth, 1.0f }, { kCv1Dest, kDTable } } },
        { "Dead Zone", { { kGain, 0.55f }, { kBank, 22 }, { kTable, 8 }, { kSamples, 0.95f }, { kBits, 0.86f }, { kTone, 0.6f } } },
        { "Mask Off", { { kGain, 0.6f }, { kBank, 30 }, { kTable, 7 }, { kMask, 1 }, { kSamples, 0.8f }, { kBits, 0.62f }, { kFilter, 0.72f } } },
        { "Glass Steps", { { kGain, 0.45f }, { kBank, 26 }, { kTable, 9 }, { kPreWt, 1 }, { kSamples, 0.85f }, { kBits, 0.45f }, { kTone, 0.7f }, { kFilter, 0.8f } } },
        { "Analog Blend", { { kGain, 0.7f }, { kBank, 8 }, { kTable, 9 }, { kDry, 0 }, { kMix, 0.5f }, { kSamples, 0.7f }, { kBits, 0.55f }, { kFilter, 0.75f } } },
        { "Sweep Lab", { { kGain, 0.55f }, { kBank, 3 }, { kTable, 5 }, { kSamples, 0.7f }, { kBits, 0.7f }, { kFilter, 0.6f },
                         { kCv1Src, kSTri }, { kCv1Rate, 0.35f }, { kCv1Depth, 0.85f }, { kCv1Dest, kDFilter },
                         { kCv2Src, kSSine }, { kCv2Rate, 0.3f }, { kCv2Depth, 0.8f }, { kCv2Dest, kDSamples } } },
        { "Meltdown", { { kGain, 0.9f }, { kBank, 31 }, { kTable, 12 }, { kSamples, 0.5f }, { kBits, 0.35f }, { kFilter, 0.65f } } },
        { "Fine Grain", { { kGain, 0.45f }, { kBank, 0 }, { kTable, 5 }, { kFine, 1 }, { kSamples, 0.3f }, { kBits, 0.7f } } },
        { "Xenon XOR", { { kGain, 0.55f }, { kBank, 10 }, { kTable, 8 }, { kSamples, 0.75f }, { kBits, 0.75f }, { kFilter, 0.7f } } },
        { "Bent: Geiger Ticks", { { kGain, 0.6f }, { kBank, 1 }, { kTable, 6 }, { kSamples, 0.7f }, { kBits, 0.6f },
                                  { kBend, 1 }, { kBRads, 0.7f }, { kBStick, 0.2f } } },
        { "Bent: Address Fault", { { kGain, 0.55f }, { kBank, 2 }, { kTable, 5 }, { kSamples, 0.85f }, { kBits, 0.7f },
                                   { kBend, 1 }, { kBAddr, 0.6f }, { kBSwap, 0.5f } } },
        { "Bent: Feedback Core", { { kGain, 0.5f }, { kFilter, 0.68f }, { kLevel, 0.36f }, { kBank, 9 }, { kTable, 3 }, { kSamples, 0.8f }, { kBits, 0.7f },
                                   { kBend, 1 }, { kBLoop, 0.42f }, { kBCore, kOverclk } } },
        { "Bent: Brownout", { { kGain, 0.65f }, { kBank, 7 }, { kTable, 4 }, { kSamples, 0.75f }, { kBits, 0.6f },
                              { kBend, 1 }, { kBCore, kBrownout }, { kBJitter, 0.5f }, { kBStick, 0.4f } } },
    };
    return p;
}

}  // namespace iso
