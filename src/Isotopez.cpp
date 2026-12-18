// Isotopez.cpp - Isotopez: a waveshaping bit crusher for standalone MPCs. An analog-style gain circuit, a tone tilt and
// a 12-bit "processor" (sample rate, bit depth, a gate and 512 wavetables in 32 banks) with morph, mask, a dry or
// analog blend, a resonant anti-alias filter and two built-in CV modulators. Modelled on the Geiger Counter Pro.
//
// SPDX-License-Identifier: MIT
//
// Files: src/iso_engine.h (the audio; signal flow at its top), src/iso_tables.h (the wavetables), src/iso_params.h
// (the parameter list), src/iso_programs.h (defaults + factory programs).
//
// This file reads the parameters every block, hands them to the engine and lights the radiation lamp (a display-only
// parameter, reported at most 12 times a second and never in the 2 s after a load), and turns the BANK down / up keys
// (the pedal's two PRESET footswitches) into steps. No threads, no allocation, no
// locks or I/O in process(); prepare() / reset() only raise flags.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "iso_engine.h"
#include "iso_params.h"
#include "iso_programs.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace isp;

class Isotopez : public mpc::Plugin
{
public:
    Isotopez() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        const float* d = iso::defaults().v;
        auto knob = [&](const char* id, const char* name, int i) { addParam(floatParam(id, name, 0.0f, 1.0f, d[i], "", 3)); };
        auto sw = [&](const char* id, const char* name, int i) { addParam(boolParam(id, name, d[i] >= 0.5f)); };
        std::vector<std::string> banks;
        for (int b = 0; b < iso::kBanks; ++b) banks.push_back(bankCode(b) + " " + iso::kBankNames[b]);
        const std::vector<std::string> srcs = { "Sine", "Triangle", "Ramp Up", "Ramp Down", "Square", "Random", "Smooth", "Envelope" };
        const std::vector<std::string> dests = { "Off", "Gain", "Tone", "Samples", "Bits", "Bank", "Table", "Mix", "Filter" };
        knob("master", "Master", kMaster);
        knob("gain", "Gain", kGain);
        knob("tone", "Tone", kTone);
        knob("mix", "Mix", kMix);
        knob("filter", "Filter", kFilter);
        knob("samples", "Samples", kSamples);
        knob("bits", "Bits", kBits);
        addParam(choiceParam("bank", "Bank", banks, (int)d[kBank]));
        addParam(floatParam("table", "Table", 0.0f, 15.0f, d[kTable], "", 2));
        knob("level", "Level", kLevel);
        sw("tone_on", "Tone On", kToneOn);
        sw("dry", "Dry", kDry);
        sw("fine", "Fine", kFine);
        sw("mask", "Mask", kMask);
        sw("pre_wt", "Pre WT", kPreWt);
        sw("morph", "Morph", kMorph);
        sw("engage", "Activate", kEngage);
        knob("width", "Width", kWidth);
        addParam(choiceParam("cv1_src", "CV1 Source", srcs, (int)d[kCv1Src]));
        knob("cv1_rate", "CV1 Rate", kCv1Rate);
        knob("cv1_depth", "CV1 Depth", kCv1Depth);
        addParam(choiceParam("cv1_dest", "CV1 Dest", dests, (int)d[kCv1Dest]));
        addParam(choiceParam("cv2_src", "CV2 Source", srcs, (int)d[kCv2Src]));
        knob("cv2_rate", "CV2 Rate", kCv2Rate);
        knob("cv2_depth", "CV2 Depth", kCv2Depth);
        addParam(choiceParam("cv2_dest", "CV2 Dest", dests, (int)d[kCv2Dest]));
        addParam(boolParam("bank_dn", "Bank Down", false));
        addParam(boolParam("bank_up", "Bank Up", false));
        {
            Param p = intParam("d_rad", "Rad Lamp", 0, 7, 0);
            p.automatable = false;
            addParam(p);
        }
        // BENT page: the processor board after a circuit bender got to it. Plugin-only; inert while Bend is off.
        knob("b_jitter", "Jitter", kBJitter);   // the sample clock's crystal swapped for a wobbly RC: the clock wanders
        knob("b_swap", "Swap", kBSwap);         // two pairs of data lines crossed: codes jump around
        knob("b_addr", "Addr", kBAddr);         // table ROM address lines crossed: the read jumps
        knob("b_loop", "Loop", kBLoop);         // the processor's output wired back to its input
        knob("b_stick", "Stick", kBStick);      // the hold switch sticks: samples are missed, steps get longer
        knob("b_rads", "Rads", kBRads);         // the counter's tick circuit in the audio: geiger clicks that follow you
        addParam(choiceParam("b_core", "Core", { "Stock", "Overclk", "Brownout" }, 0));
        addParam(boolParam("b_bend", "Bend", false));   // the master toggle: off = stock, bit for bit
        if (numParams() != kNumParams) mpc::log("Isotopez: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }
    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = (float)newFs; engine_.prepare(fs_); }
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = get(i);
        if (resetPending_.exchange(false, std::memory_order_acq_rel) || first_) { resync(); for (int i = 0; i < kNumParams; ++i) v[i] = get(i); }

        // BANK down / up footswitches: a flip of either key is one step; our own write of BANK is reported to the host
        for (int k : { kBankDn, kBankUp })
            if (std::fabs(v[k] - last_[k]) > 0.25f)
            {
                const int b = ((int)std::lround(v[kBank]) + (k == kBankUp ? 1 : iso::kBanks - 1)) % iso::kBanks;
                v[kBank] = (float)b;
                set(kBank, (float)b);
                bankReport_ = true;
            }
        for (int i = 0; i < kNumParams; ++i) last_[i] = v[i];
        if (bankReport_ && clock_ >= quietUntil_) { bankReport_ = false; notifyHostParameterChanged(kBank); requestDisplayUpdate(); }

        auto on = [&](int i) { return v[i] >= 0.5f; };
        auto pick = [&](int i, int n) { return std::clamp((int)std::lround(v[i]), 0, n - 1); };
        iso::Settings s;
        s.engaged = on(kEngage);
        s.gain = v[kGain]; s.tone = v[kTone]; s.mix = v[kMix]; s.filter = v[kFilter];
        s.samples = v[kSamples]; s.bits = v[kBits];
        s.bank = pick(kBank, iso::kBanks);
        s.table = std::clamp(v[kTable], 0.0f, 15.0f);
        s.level = v[kLevel]; s.master = v[kMaster]; s.width = v[kWidth];
        s.toneOn = on(kToneOn); s.dry = on(kDry); s.fine = on(kFine); s.mask = on(kMask); s.preWt = on(kPreWt); s.morph = on(kMorph);
        s.cvSrc[0] = pick(kCv1Src, iso::kNumCvSrc); s.cvRate[0] = v[kCv1Rate]; s.cvDepth[0] = v[kCv1Depth]; s.cvDest[0] = pick(kCv1Dest, iso::kNumCvDest);
        s.cvSrc[1] = pick(kCv2Src, iso::kNumCvSrc); s.cvRate[1] = v[kCv2Rate]; s.cvDepth[1] = v[kCv2Depth]; s.cvDest[1] = pick(kCv2Dest, iso::kNumCvDest);
        s.bend = on(kBend);
        s.bJitter = iso::u01(v[kBJitter]); s.bSwap = iso::u01(v[kBSwap]); s.bAddr = iso::u01(v[kBAddr]);
        s.bLoop = iso::u01(v[kBLoop]); s.bStick = iso::u01(v[kBStick]); s.bRads = iso::u01(v[kBRads]);
        s.bCore = pick(kBCore, 3);
        engine_.set(s);

        const int n = ctx.numFrames;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.render(inL, inR, outL, outR, n);
        clock_ += (uint64_t)n;
        lamp(s, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(iso::u01(x) * 100.0f)); return std::string(buf); };
        auto db = [&](float g) {
            if (g <= 0.0f) return std::string("Off");
            const float d = 20.0f * std::log10(g);
            if (std::fabs(d) < 0.05f) return std::string("Unity");
            std::snprintf(buf, sizeof buf, "%+.1f dB", (double)d); return std::string(buf);
        };
        auto hz = [&](float f) {
            if (f >= 1000.0f) std::snprintf(buf, sizeof buf, "%.1f kHz", (double)f / 1000.0);
            else if (f >= 10.0f) std::snprintf(buf, sizeof buf, "%d Hz", (int)std::lround(f));
            else std::snprintf(buf, sizeof buf, "%.2f Hz", (double)f);
            return std::string(buf);
        };
        switch (index)
        {
            case kMaster: case kLevel: out = db(iso::volGain(v)); return true;
            case kGain: std::snprintf(buf, sizeof buf, "+%.1f dB", (double)iso::gainDb(v)); out = buf; return true;
            case kTone:
            {
                const int t = (int)std::lround((2.0f * iso::u01(v) - 1.0f) * 100.0f);
                if (t == 0) { out = "Flat"; return true; }
                std::snprintf(buf, sizeof buf, t < 0 ? "Dark %d" : "Bright %d", std::abs(t)); out = buf; return true;
            }
            case kFilter:
                if (v >= 0.995f) { out = "Open"; return true; }
                out = hz(iso::filterHz(v, fs_)); return true;
            case kSamples:
            {
                const bool fine = get(kFine) >= 0.5f;
                const float f = iso::sampleHz(v, fine, 2.0f * fs_);
                if (f >= 2.0f * fs_ * 0.999f) { out = "Full"; return true; }
                out = hz(f); return true;
            }
            case kBits:
                if (iso::isGate(v)) { std::snprintf(buf, sizeof buf, "Gate %d dB", (int)std::lround(iso::gateDb(v))); out = buf; return true; }
                std::snprintf(buf, sizeof buf, "%.1f bit", (double)iso::bitsOf(v)); out = buf; return true;
            case kTable:
            {
                const float t = std::clamp(v, 0.0f, 15.0f);
                const int i = (int)t;
                const int f = (int)((t - (float)i) * 10.0f);
                if (get(kMorph) >= 0.5f && f > 0) std::snprintf(buf, sizeof buf, "%X.%d", i, f);
                else std::snprintf(buf, sizeof buf, "%X", (int)std::lround(t));
                out = buf; return true;
            }
            case kCv1Rate: case kCv2Rate: out = hz(iso::cvHz(v)); return true;
            case kCv1Depth: case kCv2Depth:
                std::snprintf(buf, sizeof buf, "%+d %%", (int)std::lround((2.0f * iso::u01(v) - 1.0f) * 100.0f)); out = buf; return true;
            case kBJitter: case kBSwap: case kBAddr: case kBLoop: case kBStick: case kBRads:
                out = v <= 0.004f ? "Off" : pct(v); return true;
            default: break;
        }
        if (isKey(index)) { out = "Press"; return true; }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float) { out = pct(v); return true; }
        return false;
    }

private:
    static std::string bankCode(int b)
    {
        static const char* hex = "0123456789ABCDEF";
        std::string s(1, hex[b & 15]);
        if (b >= 16) s += ".";
        return s;
    }

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Isotopez";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('I', 's', 't', 'p');   // == "uid" in plugin.json
        i.version = 1000;                               // 0.1.0
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void addPrograms()
    {
        for (const iso::ProgDef& pd : iso::programs())
        {
            std::vector<float> pv((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) pv[(size_t)i] = param(i).def;
            for (const iso::KV& x : pd.kv) pv[(size_t)x.p] = x.v;
            addProgram(pd.name, pv);
        }
    }

    // after a resume, a state load or a program pick: every value is the new baseline (no key is pressed by a load)
    void resync()
    {
        for (int i = 0; i < kNumParams; ++i) last_[i] = get(i);
        bankReport_ = false;
        if (first_) engine_.prepare(fs_);
        engine_.reset();
        quietUntil_ = clock_ + (uint64_t)(2.0f * fs_);
        dispWait_ = 0;
        shown_ = -1;
        first_ = false;
    }

    // the radiation lamp: 0..7 from the input level while active (dark in bypass), at most 12 reports a second
    void lamp(const iso::Settings& s, int frames)
    {
        int want = 0;
        if (s.engaged) want = std::clamp((int)((engine_.envDb() + 54.0f) / 6.0f), 0, 7);
        dispWait_ -= frames;
        if (dispWait_ > 0 || clock_ < quietUntil_) return;
        if (want == shown_ && want == getInt(kDRad)) return;
        shown_ = want;
        set(kDRad, (float)want);
        notifyHostParameterChanged(kDRad);
        dispWait_ = (int)(fs_ / 12.0f);
    }

    iso::Engine engine_;
    float fs_ = 48000.0f;
    uint64_t clock_ = 0, quietUntil_ = 0;
    int dispWait_ = 0, shown_ = -1;
    bool first_ = true, bankReport_ = false;
    float last_[kNumParams] = {};
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Isotopez)
