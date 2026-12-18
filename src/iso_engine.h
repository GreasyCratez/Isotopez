// iso_engine.h - Isotopez audio: a waveshaping bit crusher with 512 wavetables.
//
// SPDX-License-Identifier: MIT
//
// Signal flow (per channel; the processor runs at twice the host rate):
//
//   in --HP 25 Hz--+--------------------------------------------------------------- dry (delayed to line up) --+
//                  |                                                                                           |
//                  +--> GAIN: the analog gain circuit (asymmetric soft clip) ------- "analog" leg (1x) ------+  |
//                  |                                                                                        |  |
//                  +--> 2x up --> GAIN circuit --> [TONE ON: tilt EQ] --> PROCESSOR --> 2x down --> DC block |  |
//                                                                                                 |         |  |
//                                                    FILTER: resonant low pass (anti alias) <-----+         |  |
//                                                                 |                                         |  |
//                       MIX: DRY on = dry <-> processed, DRY off = analog leg <-> processed  <--------------+--+
//                                                                 |
//            [BENT: Rads] --> LEVEL x MASTER --> governor (never louder than the input) --> ACTIVATE --> knee --> out
//
//   PROCESSOR, in the order of the pedal's block diagram:
//     SMPLS   sample and hold at 150 Hz .. the full 2x rate (FINE: the top four octaves only). Aliasing on purpose: low
//             rates make the pseudo ring modulation and digital noise of a starved converter.
//     BITS    1 .. 8 .. 12 bits (fractional in between, so the knob turns smoothly), then GATE: 12 bits and a noise
//             gate on the input level whose threshold rises from -70 to -24 dB. MASK: the 12-bit code is ANDed with
//             0xEDB, three bit lines held low, so some codes can never come out. PRE WT: this stage runs in front of
//             the wavetable instead of after it.
//     TABLE   the sample reads a transfer curve (iso_tables.h): bank 0..31, table 0..15. MORPH: the table position is
//             continuous and neighbouring tables blend; off, it snaps to whole tables with a 3 ms glide. A bank
//             change crossfades over 20 ms.
//
//   The 2x resampler is a 47-tap half-band FIR pair (Blackman window), 23 samples of delay at the host rate, so the
//   dry and analog legs are delayed by the same 23 samples before the MIX. Bypass gives the input itself, bit for bit.
//
//   CV 1 / CV 2 (ours, standing in for the two CV/EXP jacks): an LFO (sine, triangle, ramps, square, random steps,
//   smooth random) or the input's envelope, routed like the pedal's matrix to GAIN, TONE, SMPLS, BITS, BANK, TABLE,
//   MIX or FILTER, added to the knob. Worked out every 16 samples.
//
// No allocation, locks or I/O: every buffer is a fixed member array; the wavetables are built once at start-up.

#pragma once

#include "iso_tables.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace iso {

constexpr int kTick = 16;
constexpr float kPi = 3.14159265358979f;
constexpr int kNumCvSrc = 8, kNumCvDest = 9;
enum CvDest { kDOff, kDGain, kDTone, kDSamples, kDBits, kDBank, kDTable, kDMix, kDFilter };
enum CvSrc { kSSine, kSTri, kSRampUp, kSRampDown, kSSquare, kSRandom, kSSmooth, kSEnv };
enum Core { kStock, kOverclk, kBrownout };

// ---- knob laws (shared with formatValue and the tests) ----
inline float u01(float x) { return std::clamp(x, 0.0f, 1.0f); }
inline float volGain(float v)   // 50 % = unity, 100 % = +12 dB (the governor still keeps the effect at the input level)
{
    v = u01(v);
    if (v <= 0.0f) return 0.0f;
    if (v < 0.5f) { const float t = v / 0.5f; return t * t; }
    return std::pow(10.0f, ((v - 0.5f) / 0.5f * 12.0f) / 20.0f);
}
inline float gainDb(float k) { return 42.0f * std::pow(u01(k), 1.25f); }                   // 0 .. +42 dB
inline float sampleHz(float k, bool fine, float fs2)                                        // the sample clock
{
    k = u01(k);
    if (fine) return fs2 / 16.0f * std::pow(16.0f, k);
    return 150.0f * std::pow(fs2 / 150.0f, k);
}
inline float bitsOf(float k)                       // 1 .. 8 at half way, 12 at three quarters, then GATE (12 bits)
{
    k = u01(k);
    if (k < 0.5f) return 1.0f + 7.0f * k / 0.5f;
    if (k < 0.75f) return 8.0f + 4.0f * (k - 0.5f) / 0.25f;
    return 12.0f;
}
inline bool isGate(float k) { return u01(k) >= 0.75f; }
inline float gateDb(float k) { return -70.0f + 46.0f * u01((u01(k) - 0.75f) / 0.25f); }   // -70 .. -24 dB
inline float filterHz(float k, float fs) { return 150.0f * std::pow(std::min(20000.0f, 0.45f * fs) / 150.0f, u01(k)); }
inline float cvHz(float k) { return 0.02f * std::pow(1000.0f, u01(k)); }                    // 0.02 .. 20 Hz
inline float tanhA(float x)                                                                 // rational tanh
{
    if (x > 4.0f) return 1.0f;
    if (x < -4.0f) return -1.0f;
    const float x2 = x * x;
    return x * (27.0f + x2) / (27.0f + 9.0f * x2);
}
inline float knee(float x)   // transparent up to 0.8, then a soft shoulder that never passes 0.95
{
    const float a = std::fabs(x);
    if (a <= 0.8f) return x;
    const float y = 0.8f + 0.15f * tanhA((a - 0.8f) / 0.15f);
    return x < 0.0f ? -y : y;
}
// the analog gain circuit: asymmetric (a little bias, so even harmonics), its output stays inside +-1
inline float preamp(float x, float g)
{
    constexpr float b = 0.12f;
    return (tanhA(g * x + b) - tanhA(b)) * 0.92f;
}

struct Settings
{
    bool engaged = true;
    float gain = 0.5f, tone = 0.5f, mix = 1.0f, filter = 1.0f, samples = 1.0f, bits = 0.6f, table = 0.0f;
    int bank = 0;
    float level = 0.5f, master = 0.5f, width = 0.25f;
    bool toneOn = true, dry = true, fine = false, mask = false, preWt = false, morph = false;
    int cvSrc[2] = { kSSine, kSEnv }, cvDest[2] = { kDOff, kDOff };
    float cvRate[2] = { 0.4f, 0.4f }, cvDepth[2] = { 0.5f, 0.5f };
    // BENT
    bool bend = false;
    float bJitter = 0, bSwap = 0, bAddr = 0, bLoop = 0, bStick = 0, bRads = 0;
    int bCore = kStock;
};

class Engine
{
public:
    Engine() : tabs_(Tables::get()) { makeFir(); }

    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? fs : 48000.0f;
        fs2_ = 2.0f * fs_;
        gA_ = 1.0f - std::exp(-1.0f / (0.4f * fs_));          // 400 ms power
        gHold_ = std::exp(-1.0f / (4.0f * fs_));              // the input's level is held, decaying over 4 s
        gAtk_ = 1.0f - std::exp(-1.0f / (0.03f * fs_));
        kwA_ = 1.0f - std::exp(-2.0f * kPi * 1500.0f / fs_);
        gRel_ = 1.0f - std::exp(-1.0f / (0.8f * fs_));
        hpA_ = std::exp(-2.0f * kPi * 25.0f / fs_);
        dcA_ = std::exp(-2.0f * kPi * 8.0f / fs_);
        toneA_ = 1.0f - std::exp(-2.0f * kPi * 650.0f / fs2_);
        envAtk_ = 1.0f - std::exp(-1.0f / (0.002f * fs_));
        envRel_ = 1.0f - std::exp(-1.0f / (0.12f * fs_));
        gateAtk_ = 1.0f - std::exp(-1.0f / (0.0008f * fs_));
        gateRel_ = 1.0f - std::exp(-1.0f / (0.035f * fs_));
        smA_ = 1.0f - std::exp(-1.0f / (0.012f * fs_));
        tabFast_ = 1.0f - std::exp(-1.0f / (0.003f * fs2_));
        tabSlow_ = 1.0f - std::exp(-1.0f / (0.03f * fs2_));
        reset();
    }

    void reset()
    {
        for (int c = 0; c < 2; ++c)
        {
            Ch& h = ch_[c];
            h = Ch{};
            h.shPh = c == 0 ? 0.0f : 0.5f;
        }
        std::memset(dlyD_, 0, sizeof dlyD_);
        std::memset(dlyA_, 0, sizeof dlyA_);
        dW_ = 0;
        xfade_ = set_.engaged ? 1.0f : 0.0f;
        inP_ = wetP_ = held_ = 0.0f; gov_ = 1.0f;
        for (float& k : kwLp_) k = 0.0f;
        for (int k = 0; k < 2; ++k) { cvPh_[k] = 0.0f; cvHold_[k] = cvPrev_[k] = 0.0f; cvOut_[k] = 0.0f; }
        env_ = 0.0f;
        sub_ = 0;
        first_ = true;
        curBank_ = oldBank_ = set_.bank; bankFade_ = 1.0f;
        brown_ = 0; clickLeft_ = 0;
    }

    void set(const Settings& s) { set_ = s; }
    float envDb() const { return 20.0f * std::log10(std::max(env_, 1e-6f)); }
    float cvValue(int k) const { return cvOut_[k]; }
    int latency() const { return kDelay; }

    void render(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        for (int i = 0; i < n; ++i)
        {
            if (sub_ == 0) tick();
            sub_ = (sub_ + 1) % kTick;
            float yl, yr;
            frame(inL[i], inR[i], yl, yr);
            outL[i] = yl;
            outR[i] = yr;
        }
    }

private:
    // ------------------------------------------------------------------------------------------------ constants
    static constexpr int kFirN = 47, kHalf = 24, kDelay = 23;   // taps; even taps used; latency at the host rate
    static constexpr int kDl = 32;                              // dry delay line (power of two > kDelay)
    static constexpr uint32_t kMaskPat = 0xEDB;                 // MASK: bit lines 2, 5 and 8 held low

    struct Ch
    {
        float hp = 0, hpX = 0;                    // input high pass
        float up[2 * kHalf] = {}; int upW = 0;        // upsampler history (host rate)
        float dnE[2 * kHalf] = {}; float dnO[16] = {}; int dnW = 0, dnOW = 0;   // downsampler history (2x, even / odd)
        float toneLp = 0;
        float shPh = 0, shV = 0;                  // sample and hold
        float dc = 0, dcX = 0;                    // DC blocker
        float ic1 = 0, ic2 = 0;                   // filter
        float gate = 1;
        float last = 0;                           // BENT Loop
    };

    struct Ctl   // smoothed controls
    {
        float g = 1, mk = 1, tiltLo = 1, tiltHi = 1, mix = 1, vol = 1, width = 0.25f;
    };

    void makeFir()
    {
        const int c = (kFirN - 1) / 2;
        double h[kFirN];
        for (int n = 0; n < kFirN; ++n)
        {
            const int d = n - c;
            const double sinc = d == 0 ? 0.5 : std::sin(0.5 * 3.14159265358979 * d) / (3.14159265358979 * d);
            const double w = 0.42 - 0.5 * std::cos(2.0 * 3.14159265358979 * n / (kFirN - 1)) + 0.08 * std::cos(4.0 * 3.14159265358979 * n / (kFirN - 1));
            h[n] = sinc * w;
        }
        double sum = 0.0;
        for (int n = 0; n < kFirN; ++n) sum += h[n];
        for (int n = 0; n < kFirN; ++n) h[n] /= sum;            // unity DC gain
        for (int i = 0; i < kHalf; ++i) hE_[i] = (float)h[2 * i];
        hC_ = (float)h[c];
    }

    // ------------------------------------------------------------------------------------------------ control tick
    float modded(int dest, float knob) const
    {
        float v = knob;
        for (int k = 0; k < 2; ++k) if (set_.cvDest[k] == dest) v += cvOut_[k];
        return v;
    }

    void tick()
    {
        // CV modulators
        const float dt = (float)kTick / fs_;
        for (int k = 0; k < 2; ++k)
        {
            float o = 0.0f;
            if (set_.cvDest[k] != kDOff)
            {
                float& ph = cvPh_[k];
                ph += cvHz(set_.cvRate[k]) * dt;
                bool wrapped = false;
                if (ph >= 1.0f) { ph -= std::floor(ph); wrapped = true; }
                if (wrapped || first_) { cvPrev_[k] = cvHold_[k]; cvHold_[k] = rnd() * 2.0f - 1.0f; }
                const float depth = 2.0f * u01(set_.cvDepth[k]) - 1.0f;   // -100 .. +100 %
                switch (set_.cvSrc[k])
                {
                    case kSSine: o = std::sin(2.0f * kPi * ph); break;
                    case kSTri: o = ph < 0.5f ? 4.0f * ph - 1.0f : 3.0f - 4.0f * ph; break;
                    case kSRampUp: o = 2.0f * ph - 1.0f; break;
                    case kSRampDown: o = 1.0f - 2.0f * ph; break;
                    case kSSquare: o = ph < 0.5f ? 1.0f : -1.0f; break;
                    case kSRandom: o = cvHold_[k]; break;
                    case kSSmooth: { const float w = 0.5f - 0.5f * std::cos(kPi * ph); o = cvPrev_[k] + (cvHold_[k] - cvPrev_[k]) * w; break; }
                    default: o = 2.0f * u01((envDb() + 48.0f) / 42.0f); break;   // envelope 0 .. 2 (half range = 1)
                }
                o *= 0.5f * depth;   // LFOs: +-half the knob's range at full depth; the envelope: up to the whole range
            }
            cvOut_[k] = o;
        }

        // targets for this tick
        const float gk = modded(kDGain, set_.gain);
        tgt_.g = std::pow(10.0f, gainDb(gk) / 20.0f);
        tgt_.mk = makeup(tgt_.g);
        const float tk = set_.toneOn ? 2.0f * u01(modded(kDTone, set_.tone)) - 1.0f : 0.0f;
        const float lo = std::pow(10.0f, -10.0f * tk / 20.0f), hi = std::pow(10.0f, 10.0f * tk / 20.0f);
        const float nrm = 1.0f / std::sqrt(std::max(lo, hi));
        tgt_.tiltLo = set_.toneOn ? lo * nrm : 1.0f;
        tgt_.tiltHi = set_.toneOn ? hi * nrm : 1.0f;
        tgt_.mix = u01(modded(kDMix, set_.mix));
        tgt_.vol = volGain(set_.level) * volGain(set_.master);
        tgt_.width = u01(set_.width);

        const bool bend = set_.bend;
        float sk = u01(modded(kDSamples, set_.samples));
        shHz_ = sampleHz(sk, set_.fine, fs2_);
        if (bend && set_.bCore == kOverclk) shHz_ *= 2.0f;
        const float bk = modded(kDBits, set_.bits);
        bits_ = bitsOf(bk);
        if (bend && set_.bCore == kOverclk) bits_ = std::min(12.0f, bits_ + 1.0f);
        if (brown_ > 0) bits_ = std::min(bits_, 3.0f);
        q_ = std::exp2(bits_ - 1.0f);
        crushOn_ = bits_ < 11.999f || set_.mask || (bend && set_.bSwap > 0.0f);
        gateOn_ = isGate(bk);
        gateThr_ = std::pow(10.0f, gateDb(bk) / 20.0f);

        // table position (morph: continuous, else whole tables)
        float tp = std::clamp(set_.table + (modded(kDTable, 0.0f)) * 15.0f, 0.0f, 15.0f);
        if (!set_.morph) tp = std::round(tp);
        tabTarget_ = tp;
        const int bankNow = std::clamp((int)std::lround(set_.bank + modded(kDBank, 0.0f) * 31.0f), 0, kBanks - 1);
        if (first_) { curBank_ = oldBank_ = bankNow; bankFade_ = 1.0f; tabPos_ = tp; }
        else if (bankNow != curBank_ && bankFade_ >= 1.0f) { oldBank_ = curBank_; curBank_ = bankNow; bankFade_ = 0.0f; }

        // filter coefficients (zero-delay-feedback SVF, Q 1.1)
        const float fk = u01(modded(kDFilter, set_.filter));
        const float g = std::tan(kPi * std::min(filterHz(fk, fs_), 0.45f * fs_) / fs_);
        fK_ = 1.0f / 1.1f;
        fA1_ = 1.0f / (1.0f + g * (g + fK_));
        fA2_ = g * fA1_;
        fA3_ = g * fA2_;

        // BENT tick events
        if (bend && set_.bCore == kBrownout && brown_ <= 0 && rnd() < 0.0002f)
            brown_ = (int)((0.03f + 0.1f * rnd()) * fs_);

        if (first_) { cur_ = tgt_; first_ = false; }
    }

    // ------------------------------------------------------------------------------------------------ one frame
    void frame(float xl, float xr, float& yl, float& yr)
    {
        // smooth the controls
        cur_.g += (tgt_.g - cur_.g) * smA_;
        cur_.mk += (tgt_.mk - cur_.mk) * smA_;
        cur_.tiltLo += (tgt_.tiltLo - cur_.tiltLo) * smA_;
        cur_.tiltHi += (tgt_.tiltHi - cur_.tiltHi) * smA_;
        cur_.mix += (tgt_.mix - cur_.mix) * smA_;
        cur_.vol += (tgt_.vol - cur_.vol) * smA_;
        cur_.width += (tgt_.width - cur_.width) * smA_;

        // input envelope (the gate and the envelope CV), mid of both channels
        const float a = std::isfinite(xl + xr) ? std::min(4.0f, 0.5f * (std::fabs(xl) + std::fabs(xr))) : 0.0f;
        env_ += (a - env_) * (a > env_ ? envAtk_ : envRel_);
        if (brown_ > 0) --brown_;

        // the processor never sees a NaN or an infinity (a host glitch would otherwise stick in every filter)
        const float pl = std::isfinite(xl) ? xl : 0.0f, pr = std::isfinite(xr) ? xr : 0.0f;
        float wl = channel(0, pl), wr = channel(1, pr);

        // dry and analog legs, delayed by the resampler's latency
        const float pg = cur_.g;
        dlyD_[0][dW_] = pl; dlyD_[1][dW_] = pr;
        dlyA_[0][dW_] = preamp(ch_[0].hp, pg); dlyA_[1][dW_] = preamp(ch_[1].hp, pg);
        const int rp = (dW_ - kDelay) & (kDl - 1);
        dW_ = (dW_ + 1) & (kDl - 1);
        const float dl = dlyD_[0][rp], dr = dlyD_[1][rp];

        // BENT: Rads, geiger ticks that follow the input
        if (set_.bend && set_.bRads > 0.0f)
        {
            if (clickLeft_ <= 0 && rnd() < (2.0f + 90.0f * set_.bRads * set_.bRads) / fs_)
            { clickLeft_ = (int)(0.0012f * fs_); clickAmp_ = std::min(1.0f, env_ * 6.0f) * (0.3f + 0.7f * rnd()) * set_.bRads; clickSign_ = rnd() < 0.5f ? -1.0f : 1.0f; }
            if (clickLeft_ > 0)
            {
                const float c = clickSign_ * clickAmp_ * (float)clickLeft_ / (0.0012f * fs_);
                clickSign_ = -clickSign_;
                --clickLeft_;
                wl += c; wr += c;
            }
        }

        // MIX: DRY on = dry <-> processed; DRY off = the analog gain circuit <-> processed
        const float m = cur_.mix;
        float el, er;
        if (set_.dry) { el = wl; er = wr; }
        else { const float al = dlyA_[0][rp] * cur_.mk, ar = dlyA_[1][rp] * cur_.mk; el = al + m * (wl - al); er = ar + m * (wr - ar); }

        // LEVEL x MASTER, then the governor (house rule: the effect never ends up louder than what comes in)
        el *= cur_.vol; er *= cur_.vol;
        {
            // both legs heard through a K-weighting-like shelf (+4 dB above ~1.5 kHz, as loudness meters and ears do),
            // so the treble a crusher adds counts against it
            const float kil = kw(0, pl), kir = kw(1, pr), kel = kw(2, el), ker = kw(3, er);
            const float pin = 0.5f * (kil * kil + kir * kir), pw = 0.5f * (kel * kel + ker * ker);
            inP_ += (pin - inP_) * gA_;
            wetP_ += (pw - wetP_) * gA_;
            held_ = std::max(inP_, held_ * gHold_);
            float want = 1.0f;
            if (wetP_ > 1e-12f && held_ * 0.94f < wetP_) want = std::sqrt(held_ * 0.94f / wetP_);
            gov_ += (want - gov_) * (want < gov_ ? gAtk_ : gRel_);
            el *= gov_; er *= gov_;
        }
        float ol, orr;
        if (set_.dry) { ol = dl + m * (el - dl); orr = dr + m * (er - dr); }
        else { ol = el; orr = er; }

        // ACTIVATE (10 ms fade; fully off = the input itself)
        const float tgt = set_.engaged ? 1.0f : 0.0f;
        if (xfade_ != tgt)
        {
            const float step = 1.0f / (0.01f * fs_);
            xfade_ = xfade_ < tgt ? std::min(tgt, xfade_ + step) : std::max(tgt, xfade_ - step);
        }
        if (xfade_ <= 0.0f) { yl = xl; yr = xr; return; }
        if (xfade_ < 1.0f) { ol = dl + xfade_ * (ol - dl); orr = dr + xfade_ * (orr - dr); }
        yl = knee(ol);
        yr = knee(orr);
    }

    // make-up after the gain circuit: small signals come out at unity (1 / its small-signal gain); once GAIN drives it
    // into clipping the output no longer grows, so the make-up stops at 0.42 and the governor does the rest
    static float makeup(float g) { return std::max(1.0f / (0.92f * g), 0.42f); }

    // one channel: input high pass -> 2x -> gain circuit, tone, processor -> 1x -> DC block -> filter
    float channel(int c, float x)
    {
        Ch& h = ch_[c];
        // 25 Hz high pass: keeps the clip and the tables away from rumble and DC
        h.hp = hpA_ * (h.hp + x - h.hpX);
        h.hpX = x;
        // up: y[2m] = 2 * sum hE[i] x[m-i], y[2m+1] = 2 * hC * x[m-11]
        // (each history is written twice, kHalf apart, so a read never wraps: no modulo per tap)
        h.up[h.upW] = h.up[h.upW + kHalf] = h.hp;
        const float* u = h.up + h.upW + kHalf;
        float even = 0.0f;
        for (int i = 0; i < kHalf; ++i) even += hE_[i] * u[-i];
        const float odd = hC_ * u[-11];
        if (++h.upW == kHalf) h.upW = 0;
        const float v0 = proc(c, 2.0f * even), v1 = proc(c, 2.0f * odd);
        // down: z[m] = hC * v[2m-23] + sum hE[i] v[2m-2i]   (even samples: v0; v[2m-23] is an odd one, 12 back)
        h.dnE[h.dnW] = h.dnE[h.dnW + kHalf] = v0;
        h.dnO[h.dnOW] = v1;
        const float* e = h.dnE + h.dnW + kHalf;
        float z = 0.0f;
        for (int i = 0; i < kHalf; ++i) z += hE_[i] * e[-i];
        z += hC_ * h.dnO[(h.dnOW - 12) & 15];
        if (++h.dnW == kHalf) h.dnW = 0;
        h.dnOW = (h.dnOW + 1) & 15;
        // DC block (the tables and the mask can be lopsided)
        const float d = z - h.dcX + dcA_ * h.dc;
        h.dcX = z; h.dc = d;
        // FILTER: resonant low pass (TPT SVF)
        const float v3 = d - h.ic2;
        const float v1f = fA1_ * h.ic1 + fA2_ * v3;
        const float v2f = h.ic2 + fA2_ * h.ic1 + fA3_ * v3;
        h.ic1 = 2.0f * v1f - h.ic1;
        h.ic2 = 2.0f * v2f - h.ic2;
        return v2f * cur_.mk;
    }

    // the processor at the 2x rate
    float proc(int c, float x)
    {
        Ch& h = ch_[c];
        // GAIN: the analog gain circuit
        float s = preamp(x, cur_.g);
        // BENT Loop: the processed output fed back into its own input
        if (set_.bend && set_.bLoop > 0.0f) s = tanhA(s + 1.52f * set_.bLoop * std::min(1.0f, env_ * 30.0f) * h.last);   // dies with the input
        // TONE: a tilt round 650 Hz, dark .. bright (TONE ON off: straight through)
        h.toneLp += (s - h.toneLp) * toneA_;
        s = h.toneLp * cur_.tiltLo + (s - h.toneLp) * cur_.tiltHi;
        // SMPLS: sample and hold
        float hz = shHz_ * (c == 1 ? 1.0f + 0.035f * cur_.width : 1.0f);
        if (hz < fs2_)
        {
            if (set_.bend && set_.bJitter > 0.0f) hz *= 1.0f + set_.bJitter * 1.6f * (rnd() - 0.5f);
            h.shPh += hz / fs2_;
            if (h.shPh >= 1.0f)
            {
                h.shPh -= std::floor(h.shPh);
                if (!(set_.bend && set_.bStick > 0.0f && rnd() < 0.9f * set_.bStick)) h.shV = s;
            }
            s = h.shV;
        }
        // BITS / MASK / GATE (in front of the table with PRE WT)
        if (set_.preWt) s = crush(c, s);
        s = lookup(s);
        if (!set_.preWt) s = crush(c, s);
        if (brown_ > 0) s *= 0.2f;
        h.last = s;
        return s;
    }

    float crush(int c, float s)
    {
        Ch& h = ch_[c];
        if (crushOn_)
        {
            s = std::round(std::clamp(s, -1.0f, 1.0f) * q_) / q_;
            if (set_.mask || (set_.bend && set_.bSwap > 0.0f))
            {
                int cd = std::clamp((int)std::lround((s + 1.0f) * 2047.5f), 0, 4095);
                if (set_.mask) cd &= (int)kMaskPat;
                float y = cd / 2047.5f - 1.0f;
                if (set_.bend && set_.bSwap > 0.0f)   // BENT Swap: bit lines 10 <-> 3 and 9 <-> 5 crossed
                {
                    int sw = cd & ~((1 << 10) | (1 << 3) | (1 << 9) | (1 << 5));
                    sw |= ((cd >> 10) & 1) << 3 | ((cd >> 3) & 1) << 10 | ((cd >> 9) & 1) << 5 | ((cd >> 5) & 1) << 9;
                    y += set_.bSwap * ((sw / 2047.5f - 1.0f) - y);
                }
                s = y;
            }
        }
        if (gateOn_)   // GATE: on the input's level; closes over 35 ms, opens in under a millisecond
        {
            const float want = env_ > gateThr_ ? 1.0f : (env_ < gateThr_ * 0.7f ? 0.0f : h.gate);
            h.gate += (want - h.gate) * (want > h.gate ? gateAtk_ : gateRel_);
            s *= h.gate;
        }
        return s;
    }

    float read(int bank, float pos, float x) const
    {
        x = x < 1.0f ? (x > -1.0f ? x : -1.0f) : 1.0f;   // a NaN lands on -1, never on a wild index
        const float p = (x + 1.0f) * (0.5f * kTabN);
        int i = (int)p;
        if (i >= kTabN) i = kTabN - 1;
        float f = p - (float)i;
        int ia = i;
        if (set_.bend && set_.bAddr > 0.0f)   // BENT Addr: address lines crossed, the read jumps around
        {
            static const int masks[6] = { 8, 40, 72, 200, 328, 840 };
            ia = (i ^ masks[std::min(5, (int)(set_.bAddr * 5.99f))]) & (kTabN - 1);
        }
        const int t0 = (int)pos;
        const float tf = pos - (float)t0;
        const float* A = tabs_.table(bank, t0);
        float y = A[i] + f * (A[i + 1] - A[i]);
        if (ia != i) y += std::min(1.0f, set_.bAddr * 1.5f) * (A[ia] - y);
        if (tf > 1e-4f && t0 < kTables - 1)
        {
            const float* B = tabs_.table(bank, t0 + 1);
            const float yb = B[i] + f * (B[i + 1] - B[i]);
            y += tf * (yb - y);
        }
        return y;
    }

    float lookup(float x)
    {
        tabPos_ += (tabTarget_ - tabPos_) * (set_.morph ? tabSlow_ : tabFast_);
        float y = read(curBank_, tabPos_, x);
        if (bankFade_ < 1.0f)
        {
            const float yo = read(oldBank_, tabPos_, x);
            y = yo + bankFade_ * (y - yo);
            bankFade_ = std::min(1.0f, bankFade_ + 1.0f / (0.02f * fs2_));
        }
        return y;
    }

    float kw(int i, float x) { kwLp_[i] += (x - kwLp_[i]) * kwA_; return x + 0.585f * (x - kwLp_[i]); }

    float rnd() { rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5; return (rng_ & 0xFFFFFF) / 16777216.0f; }

    const Tables& tabs_;
    float fs_ = 48000.0f, fs2_ = 96000.0f;
    Settings set_;
    Ctl cur_{}, tgt_{};
    Ch ch_[2];
    float hE_[kHalf] = {}, hC_ = 0.5f;
    float dlyD_[2][kDl], dlyA_[2][kDl];
    int dW_ = 0, sub_ = 0;
    bool first_ = true;
    // controls
    float shHz_ = 96000.0f, bits_ = 12.0f, q_ = 2048.0f, gateThr_ = 0.0f;
    bool crushOn_ = false, gateOn_ = false;
    float tabTarget_ = 0.0f, tabPos_ = 0.0f, bankFade_ = 1.0f;
    int curBank_ = 0, oldBank_ = 0;
    float fK_ = 0.9f, fA1_ = 1.0f, fA2_ = 0.0f, fA3_ = 0.0f;
    float hpA_ = 0.997f, dcA_ = 0.999f, toneA_ = 0.04f, envAtk_ = 0.01f, envRel_ = 0.001f, gateAtk_ = 0.02f, gateRel_ = 0.001f;
    float smA_ = 0.002f, tabFast_ = 0.003f, tabSlow_ = 0.0003f;
    float env_ = 0.0f;
    // CV
    float cvPh_[2] = {}, cvHold_[2] = {}, cvPrev_[2] = {}, cvOut_[2] = {};
    // out
    float xfade_ = 1.0f;
    float kwLp_[4] = {}, kwA_ = 0.18f;
    float inP_ = 0, wetP_ = 0, held_ = 0, gov_ = 1.0f, gA_ = 1e-4f, gHold_ = 0.99999f, gAtk_ = 1e-3f, gRel_ = 1e-4f;
    // bent
    uint32_t rng_ = 0x2545F491u;
    int brown_ = 0, clickLeft_ = 0;
    float clickAmp_ = 0.0f, clickSign_ = 1.0f;
};

}  // namespace iso
