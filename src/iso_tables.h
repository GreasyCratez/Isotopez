// iso_tables.h - Isotopez wavetables: 32 banks of 16 waveshaping tables, all made from maths at start-up.
//
// SPDX-License-Identifier: MIT
//
// A table is a transfer curve: the processor's input sample (-1 .. +1) is the read position, the table's value at that
// position is the output. So the same table makes soft drive at a low GAIN and a wall of harmonics at a high one.
// Every table is built from its bank's recipe with a "step" s = 0 .. 1 (table 0 .. F), then centred (silence in =
// silence out: the value at 0 is subtracted) and scaled to a peak of 1. Banks 0..F are "classic" shapes, banks
// 0...F. (the dotted ones on the display) are the wilder digital ones. None of this is copied from any pedal: the
// recipes below are textbook shaping functions (tanh, folding, Chebyshev polynomials, bit tricks, the logistic map).
//
// 512 tables x 1025 points x 4 bytes = 2.1 MB, built once (about 30 ms on a PC) and shared by every instance.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace iso {

constexpr int kBanks = 32, kTables = 16, kTabN = 1024;   // 1024 intervals, 1025 points

inline const char* const kBankNames[kBanks] = {
    "Drive", "Clip", "Fold", "Tri Fold", "Rectify", "Harmonic", "Odd Stack", "Stairs",
    "Tube", "Sine", "XOR", "Pulse", "Ripple", "Curve", "Drift", "Noise",
    "Wrap", "Fold Harm", "Gray", "Ring", "Chirp", "Reverse", "Crossover", "Spikes",
    "Half Wave", "Formant", "Soft Steps", "Logistic", "Zigzag", "Cheby Mix", "Bit Mask", "Meltdown" };

class Tables
{
public:
    static const Tables& get() { static const Tables t; return t; }
    const float* table(int bank, int t) const
    {
        bank = std::clamp(bank, 0, kBanks - 1);
        t = std::clamp(t, 0, kTables - 1);
        return data_[bank * kTables + t];
    }

private:
    float data_[kBanks * kTables][kTabN + 1];

    Tables()
    {
        for (int b = 0; b < kBanks; ++b)
            for (int t = 0; t < kTables; ++t)
            {
                float* y = data_[b * kTables + t];
                for (int i = 0; i <= kTabN; ++i)
                {
                    const double x = -1.0 + 2.0 * i / kTabN;
                    double v = shape(b, t, x);
                    if (!std::isfinite(v)) v = 0.0;
                    y[i] = (float)v;
                }
                finish(y);
            }
    }

    static void finish(float* y)
    {
        const float c = y[kTabN / 2];
        float mx = 0.0f;
        for (int i = 0; i <= kTabN; ++i) { y[i] -= c; mx = std::max(mx, std::fabs(y[i])); }
        if (mx < 1e-6f) { for (int i = 0; i <= kTabN; ++i) y[i] = -1.0f + 2.0f * i / kTabN; return; }
        const float g = 1.0f / mx;
        for (int i = 0; i <= kTabN; ++i) y[i] *= g;
    }

    // ---- helpers ----
    static constexpr double kPi = 3.14159265358979323846;
    static double clamp1(double x) { return x < -1.0 ? -1.0 : x > 1.0 ? 1.0 : x; }
    static double sgn(double x) { return x < 0.0 ? -1.0 : 1.0; }
    static double cheb(int n, double x) { return std::cos(n * std::acos(clamp1(x))); }
    static double triFold(double x)   // folds anything into -1..1 with straight slopes
    {
        double u = std::fmod(x + 1.0, 4.0);
        if (u < 0.0) u += 4.0;
        return u < 2.0 ? u - 1.0 : 3.0 - u;
    }
    static double wrap(double x)      // digital overflow: anything past +-1 comes back round the other side
    {
        double u = std::fmod(x + 1.0, 2.0);
        if (u < 0.0) u += 2.0;
        return u - 1.0;
    }
    static uint32_t hash(uint32_t a)
    {
        a ^= a >> 16; a *= 0x7feb352dU; a ^= a >> 15; a *= 0x846ca68bU; a ^= a >> 16;
        return a;
    }
    static double rnd(uint32_t seed, uint32_t i) { return (hash(seed * 0x9E3779B9U + i * 0x85EBCA6BU + 1U) & 0xFFFFFF) / 8388607.5 - 1.0; }
    static int code(double x) { return std::clamp((int)std::lround((x + 1.0) * 2047.5), 0, 4095); }
    static double uncode(int c) { return c / 2047.5 - 1.0; }
    static double knots(uint32_t seed, int n, double x)   // smooth random curve through n+1 knots (cosine steps)
    {
        const double p = (x + 1.0) * 0.5 * n;
        const int i = std::clamp((int)p, 0, n - 1);
        const double f = p - i, w = 0.5 - 0.5 * std::cos(f * kPi);
        return rnd(seed, (uint32_t)i) * (1.0 - w) + rnd(seed, (uint32_t)i + 1) * w;
    }

    static double shape(int b, int t, double x)
    {
        const double s = t / 15.0;
        switch (b)
        {
            // ---------------- classic banks 0..F ----------------
            case 0:   // Drive: clean -> heavy tanh
            {
                if (t == 0) return x;
                const double g = 1.0 + 14.0 * std::pow(s, 1.5);
                return std::tanh(g * x);
            }
            case 1:   // Clip: hard clip, harder and harder
                return clamp1((1.0 + 15.0 * s * s) * x);
            case 2:   // Fold: sine folding, more folds each table
                return std::sin(0.5 * kPi * (1.0 + 11.0 * s) * x);
            case 3:   // Tri Fold: straight-line wavefolder
                return triFold((1.0 + 9.0 * s) * x);
            case 4:   // Rectify: towards full wave (octave up), then folded rectifiers
                if (s <= 0.5) { const double a = 2.0 * s; return (1.0 - a) * x + a * std::fabs(x); }
                return std::fabs(std::sin(0.5 * kPi * x * (1.0 + 8.0 * (s - 0.5))));
            case 5:   // Harmonic: Chebyshev T(n) puts a sine onto its n-th harmonic
                return cheb(t + 1, x);
            case 6:   // Odd Stack: odd harmonics piling up, 1/k weights
            {
                double v = 0.0;
                for (int k = 1; k <= 2 * t + 1; k += 2) v += cheb(k, x) / k;
                return v;
            }
            case 7:   // Stairs: 32 steps down to 2
            {
                const double n = std::round(32.0 * std::pow(1.0 / 16.0, s));
                return std::round(x * n * 0.5) / (n * 0.5);
            }
            case 8:   // Tube: asymmetric bias, even harmonics
            {
                const double bias = 0.65 * s, g = 1.5 + 5.0 * s;
                return std::tanh(g * (x + bias)) - std::tanh(g * bias);
            }
            case 9:   // Sine: sin(k pi x), a ring-modulator-like bloom
                return std::sin(kPi * (0.5 + 0.75 * t) * x);
            case 10:  // XOR: the code XORed with a pattern that reaches higher bits each table
            {
                const int m = (int)(hash(1000U + (uint32_t)t) & ((1u << (3 + (t * 9) / 15)) - 1u));
                return uncode(code(x) ^ m);
            }
            case 11:  // Pulse: a comparator whose threshold walks across, soft to razor edges
            {
                const double c = -0.6 + 1.2 * s, sharp = 6.0 + 60.0 * s;
                return std::tanh(sharp * (x - c * 0.25)) * (0.4 + 0.6 * std::fabs(x));
            }
            case 12:  // Ripple: a wobble written on the straight line
                return x + 0.6 * s * std::sin(2.0 * kPi * (4.0 + t) * x);
            case 13:  // Curve: power law, from expanded to crushed
            {
                const double p = std::pow(2.0, 2.5 - 5.0 * s);
                return sgn(x) * std::pow(std::fabs(x), p);
            }
            case 14:  // Drift: smooth random bends, more knots and further from straight each table
                return (1.0 - 0.75 * s) * x + (0.25 + 0.75 * s) * knots(500U + (uint32_t)t, 6 + 2 * t, x);
            case 15:  // Noise: from straight to a scatter of points
                return (1.0 - s) * x + s * (0.6 * knots(900U + (uint32_t)t, 64 + 32 * t, x) + 0.4 * rnd(77U + (uint32_t)t, (uint32_t)code(x)));

            // ---------------- dotted banks 0...F. ----------------
            case 16:  // Wrap: overflow, a sawtooth staircase of wraps
                return wrap((1.0 + 15.0 * s) * x);
            case 17:  // Fold Harm: a sine folder feeding a Chebyshev polynomial
                return cheb(2 + t / 3, std::sin(0.5 * kPi * (1.0 + 3.0 * s) * x));
            case 18:  // Gray: the code turned to Gray code with the top bits only
            {
                const int c = code(x), keep = 4 + (t * 8) / 15;
                const int sh = 12 - keep, q = c >> sh, g = q ^ (q >> 1);
                return uncode(g << sh);
            }
            case 19:  // Ring: x times a cosine of itself
                return x * std::cos(kPi * (1.0 + t) * x);
            case 20:  // Chirp: the sine speeds up towards the edges
                return std::sin(kPi * (1.0 + 1.5 * t) * x * std::fabs(x));
            case 21:  // Reverse: the bit order of the code reversed, blended in
            {
                int c = code(x), r = 0;
                for (int k = 0; k < 12; ++k) if (c & (1 << k)) r |= 1 << (11 - k);
                return (1.0 - s) * std::tanh(2.0 * x) + s * uncode(r);
            }
            case 22:  // Crossover: a dead zone round zero (a dying class B amp)
            {
                const double w = 0.02 + 0.6 * s;
                return sgn(x) * std::max(std::fabs(x) - w, 0.0) / (1.0 - w);
            }
            case 23:  // Spikes: narrow spikes standing on the line
            {
                double v = x;
                for (int k = 0; k < t + 2; ++k)
                {
                    const double c = rnd(300U + (uint32_t)t, (uint32_t)k), a = 1.2 * rnd(400U + (uint32_t)t, (uint32_t)k);
                    const double d = (x - c) * 40.0;
                    v += a * std::exp(-d * d);
                }
                return v;
            }
            case 24:  // Half Wave: one side folded, the other side thinned
                return x > 0.0 ? std::sin(0.5 * kPi * (1.0 + 6.0 * s) * x) : x * (1.0 - 0.9 * s);
            case 25:  // Formant: a windowed sine, the window keeps the edges tame
                return std::sin(kPi * (2.0 + t) * x) * (1.0 - 0.5 * x * x);
            case 26:  // Soft Steps: rounded stairs
            {
                const double n = 3.0 + t, v = (x + 1.0) * 0.5 * n, fl = std::floor(v), f = v - fl;
                const double sh = 8.0, st = 0.5 + 0.5 * std::tanh(sh * (f - 0.5)) / std::tanh(sh * 0.5);
                return (fl + st) / n * 2.0 - 1.0;
            }
            case 27:  // Logistic: the logistic map iterated, order -> chaos
            {
                double u = (x + 1.0) * 0.5;
                const double r = 2.9 + 1.1 * s;
                for (int k = 0; k < 3; ++k) u = r * u * (1.0 - u);
                return 2.0 * u - 1.0 + 0.5 * x;
            }
            case 28:  // Zigzag: straight segments at random heights
            {
                const int n = 3 + t;
                const double p = (x + 1.0) * 0.5 * n;
                const int i = std::clamp((int)p, 0, n - 1);
                const double f = p - i;
                const double a = i == 0 ? -1.0 : rnd(600U + (uint32_t)t, (uint32_t)i);
                const double c = i == n - 1 ? 1.0 : rnd(600U + (uint32_t)t, (uint32_t)i + 1);
                return a + (c - a) * f;
            }
            case 29:  // Cheby Mix: random blends of the first eight harmonics
            {
                double v = cheb(1, x);
                for (int k = 2; k <= 8; ++k) v += rnd(700U + (uint32_t)t, (uint32_t)k) * (0.3 + 0.7 * s) * cheb(k, x) / std::sqrt((double)k);
                return v;
            }
            case 30:  // Bit Mask: the code with more and more bit lines held low
            {
                const int m = 0xFFF & ~(int)(hash(800U + (uint32_t)t) & ((1u << (2 + (t * 8) / 15)) - 1u) & 0x7FF);
                return uncode(code(std::tanh(1.5 * x)) & m);
            }
            default:  // Meltdown: wrap, fold and scatter all at once
            {
                const double a = wrap((1.0 + 6.0 * s) * x) * 0.6 + std::sin(kPi * (1.0 + 2.0 * t) * x) * 0.4;
                return a + 0.3 * s * rnd(1200U + (uint32_t)t, (uint32_t)code(x) >> 2);
            }
        }
    }
};

}  // namespace iso
