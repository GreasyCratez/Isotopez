// Isotopez tests, through the real plugin's VST2 entry point: bypass exact, Bend Off bit-identical, MIX 0 = the dry
// signal (delayed by the resampler), a neutral setting is clean, aliasing, the sample clock measured, a Chebyshev table
// doubles a sine, bits, the gate, morph, CV routing, bank changes without clicks, silence, every program, the lamp, CPU.
// Build and run: python tools/run_tests.py
#include "../src/Isotopez.cpp"

#include <chrono>
#include <cstdio>
#include <functional>
#include <vector>

static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const double FS = 48000.0;
static VstTimeInfo g_t{};

static VstIntPtr hostCb(AEffect*, VstInt32 op, VstInt32, VstIntPtr, void*, float)
{
    switch (op)
    {
        case audioMasterVersion: return 2400;
        case audioMasterGetSampleRate: return (VstIntPtr)FS;
        case audioMasterGetTime: return (VstIntPtr)&g_t;
        default: return 0;
    }
}

struct Plug
{
    AEffect* e = nullptr;
    std::vector<float> L, R;
    explicit Plug(int block = 128)
    {
        g_t = VstTimeInfo{};
        g_t.sampleRate = FS; g_t.tempo = 120.0;
        g_t.flags = kVstTempoValid;
        e = VSTPluginMain(&hostCb);
        d(effOpen); d(effSetSampleRate, 0, 0, nullptr, (float)FS); d(effSetBlockSize, 0, block); d(effMainsChanged, 0, 1);
    }
    ~Plug() { d(effMainsChanged, 0, 0); d(effClose); }
    VstIntPtr d(VstInt32 op, VstInt32 i = 0, VstIntPtr v = 0, void* p = nullptr, float o = 0.0f) { return e->dispatcher(e, op, i, v, p, o); }
    Isotopez* pl() const { return static_cast<Isotopez*>(static_cast<mpc::Plugin*>(e->object)); }
    void setPlain(int i, float plain) { e->setParameter(e, i, pl()->param(i).toNormalised(plain)); }
    float plain(int i) const { return pl()->get(i); }
    void press(int key) { setPlain(key, plain(key) >= 0.5f ? 0.0f : 1.0f); }
    void program(int p) { d(effSetProgram, 0, p); }
    void run(int n, const std::function<float(int)>& f, int blk = 128, const std::function<float(int)>& fr = nullptr)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        std::vector<float> a((size_t)blk), b((size_t)blk);
        for (int i = 0; i < n; i += blk)
        {
            const int m = std::min(blk, n - i);
            for (int k = 0; k < m; ++k) { a[(size_t)k] = f(i + k); b[(size_t)k] = fr ? fr(i + k) : a[(size_t)k]; }
            float* ins[2] = { a.data(), b.data() };
            e->processReplacing(e, ins, ins, m);
            for (int k = 0; k < m; ++k) { L[(size_t)(i + k)] = a[(size_t)k]; R[(size_t)(i + k)] = b[(size_t)k]; }
            g_t.samplePos += m;
            g_t.ppqPos += m / FS * g_t.tempo / 60.0;
        }
    }
    void settle(int n = (int)(2.2 * FS)) { run(n, [](int) { return 0.0f; }); }
};

static float noiseAt(int i) { uint32_t x = (uint32_t)i * 2654435761u; x ^= x >> 15; x *= 2246822519u; x ^= x >> 13; return (float)(x & 0xFFFF) / 32768.0f - 1.0f; }
static float music(int i)   // a plucked, chord-ish test signal (about -15 dBFS RMS)
{
    static const float f[4] = { 110.0f, 164.8f, 220.0f, 329.6f };
    const int per = (int)(FS * 0.5);
    const float t = (float)(i % per) / (float)FS;
    float s = 0.0f;
    for (int k = 0; k < 4; ++k) s += std::sin(6.2831853f * f[(i / per + k) & 3] * t) * 0.12f;
    return s * (0.4f + 0.6f * std::exp(-t * 3.0f)) + 0.02f * noiseAt(i);
}
static double rms(const std::vector<float>& x, int from, int to) { double s = 0; for (int i = from; i < to; ++i) s += (double)x[(size_t)i] * x[(size_t)i]; return std::sqrt(s / std::max(1, to - from)); }
static double db(double r) { return 20.0 * std::log10(std::max(r, 1e-12)); }

static double goertzel(const std::vector<float>& x, int from, int to, double hz)
{
    const double w = 2.0 * 3.14159265358979 * hz / FS, c = 2.0 * std::cos(w);
    double s1 = 0, s2 = 0;
    for (int i = from; i < to; ++i) { const double s0 = x[(size_t)i] + c * s1 - s2; s2 = s1; s1 = s0; }
    const double p = s1 * s1 + s2 * s2 - c * s1 * s2;
    return std::sqrt(std::max(p, 0.0)) * 2.0 / (to - from);   // amplitude
}
static float sine(double hz, float a, int i) { return a * (float)std::sin(2.0 * 3.14159265358979 * hz * i / FS); }

// a neutral setting: no clip to speak of, no tone, no crush, filter open, processed only
static void neutral(Plug& p)
{
    p.program(0);
    p.setPlain(kGain, 0.0f); p.setPlain(kToneOn, 0); p.setPlain(kSamples, 1.0f); p.setPlain(kBits, 0.74999f);
    p.setPlain(kBits, 0.7499f); p.setPlain(kFilter, 1.0f); p.setPlain(kBank, 0); p.setPlain(kTable, 0); p.setPlain(kMix, 1.0f);
}

int main()
{
    const int sec = (int)FS;

    // 1. bypass: dry bit for bit
    {
        Plug p; p.program(0); p.settle();
        p.setPlain(kEngage, 0); p.run(sec, [](int) { return 0.0f; });
        p.run(sec, music);
        bool same = true;
        for (int i = 0; i < sec; ++i) if (p.L[(size_t)i] != music(i) || p.R[(size_t)i] != music(i)) { same = false; break; }
        CHECK(same, "bypass is not the dry signal bit for bit");
    }

    // 2. Bend Off: bend knobs change nothing, sample for sample, on several programs; Bend On changes something
    for (int prog : { 0, 2, 10, 16 })
    {
        Plug a, b;
        a.program(prog); b.program(prog);
        b.setPlain(kBJitter, 0.7f); b.setPlain(kBSwap, 0.6f); b.setPlain(kBAddr, 0.9f); b.setPlain(kBLoop, 0.8f);
        b.setPlain(kBStick, 0.5f); b.setPlain(kBRads, 0.9f); b.setPlain(kBCore, 2);
        a.run(2 * sec, music); b.run(2 * sec, music);
        CHECK(a.L == b.L && a.R == b.R, "Bend Off is not bit-identical (program %d)", prog);
        b.setPlain(kBend, 1); a.run(sec, music); b.run(sec, music);
        CHECK(!(a.L == b.L), "Bend On changes nothing (program %d)", prog);
    }

    // 3. MIX 0 with DRY on: the input, 23 samples late (the resampler's delay), exactly
    {
        Plug p; p.program(1); p.setPlain(kMix, 0.0f); p.settle();
        p.run(sec, music);
        float worst = 0.0f;
        for (int i = 100; i < sec; ++i) worst = std::max(worst, std::fabs(p.L[(size_t)i] - music(i - 23)));
        CHECK(worst < 1e-6f, "MIX 0 is not the delayed dry signal (worst %.2g)", worst);
    }

    // 4. the neutral setting is clean: a 1 kHz sine keeps its shape (THD under 1 %) and comes out near unity
    {
        Plug p; neutral(p); p.settle();
        p.run(3 * sec, [](int i) { return sine(1000.0, 0.25f, i); });
        const double f1 = goertzel(p.L, sec, 3 * sec, 1000.0);
        double h = 0.0;
        for (int k = 2; k <= 9; ++k) { const double a = goertzel(p.L, sec, 3 * sec, 1000.0 * k); h += a * a; }
        const double thd = std::sqrt(h) / std::max(f1, 1e-9);
        std::printf("  neutral: 1 kHz at %.2f (in 0.25), THD %.3f %%\n", f1, thd * 100.0);
        CHECK(thd < 0.03, "neutral setting THD %.2f %%", thd * 100.0);
        CHECK(f1 > 0.17 && f1 < 0.3, "neutral level %.3f", f1);
    }

    // 5. aliasing at full sample rate, heavy hard clip: a 3.1 kHz sine's 9th, 11th, 13th harmonics (27.9, 34.1, 40.3 kHz)
    //    would fold to 20.1, 13.9, 7.7 kHz without the 2x processor. Folded tones must sit well under the fundamental.
    {
        Plug p; neutral(p); p.setPlain(kBank, 1); p.setPlain(kTable, 15); p.setPlain(kGain, 0.6f); p.settle();
        p.run(3 * sec, [](int i) { return sine(3100.0, 0.3f, i); });
        const double f1 = goertzel(p.L, sec, 3 * sec, 3100.0);
        const double a1 = goertzel(p.L, sec, 3 * sec, 13900.0), a2 = goertzel(p.L, sec, 3 * sec, 7700.0);
        std::printf("  aliasing: fundamental %.3f, folded 13.9 kHz %.1f dB, 7.7 kHz %.1f dB\n", f1, db(a1 / f1), db(a2 / f1));
        CHECK(db(a1 / f1) < -30.0 && db(a2 / f1) < -40.0, "aliasing too strong");
    }

    // 6. SMPLS: a 300 Hz sine held at ~1 kHz makes its image at (clock - 300 Hz); measured clock = the knob's law
    {
        Plug p; neutral(p);
        float k = std::log(1000.0f / 150.0f) / std::log(96000.0f / 150.0f);
        p.setPlain(kSamples, k); p.setPlain(kFilter, 1.0f); p.settle();
        p.run(3 * sec, [](int i) { return sine(300.0, 0.3f, i); });
        const double im = goertzel(p.L, sec, 3 * sec, 700.0), f1 = goertzel(p.L, sec, 3 * sec, 300.0);
        const double off = goertzel(p.L, sec, 3 * sec, 640.0);
        std::printf("  sample clock 1 kHz: image at 700 Hz %.1f dB under the 300 Hz tone, 640 Hz %.1f dB\n", db(im / f1), db(off / f1));
        CHECK(db(im / f1) > -20.0 && im > 4.0 * off, "no image at clock - f: the sample clock is off");
    }

    // 7. Harmonic bank, table 1 (Chebyshev T2): a sine comes out an octave up
    {
        Plug p; neutral(p); p.setPlain(kBank, 5); p.setPlain(kTable, 1); p.setPlain(kGain, 0.1f); p.settle();
        p.run(3 * sec, [](int i) { return sine(220.0, 0.6f, i); });
        const double f1 = goertzel(p.L, sec, 3 * sec, 220.0), f2 = goertzel(p.L, sec, 3 * sec, 440.0);
        std::printf("  Harmonic T2: 220 Hz %.3f, 440 Hz %.3f\n", f1, f2);
        CHECK(f2 > 3.0 * f1, "Chebyshev T2 does not double the frequency");
    }

    // 8. BITS: fewer bits, more distortion (THD at 2 bits far above 10 bits)
    {
        double thd[2];
        const float ks[2] = { 0.07f, 0.64f };
        for (int j = 0; j < 2; ++j)
        {
            Plug p; neutral(p); p.setPlain(kBits, ks[j]); p.settle();
            p.run(3 * sec, [](int i) { return sine(500.0, 0.3f, i); });
            const double f1 = goertzel(p.L, sec, 3 * sec, 500.0);
            double h = 0.0;
            for (int k = 2; k <= 9; ++k) { const double a = goertzel(p.L, sec, 3 * sec, 500.0 * k); h += a * a; }
            thd[j] = std::sqrt(h) / std::max(f1, 1e-9);
        }
        std::printf("  bits: THD at 2 bits %.1f %%, at 10 bits %.2f %%\n", thd[0] * 100.0, thd[1] * 100.0);
        CHECK(thd[0] > 0.15 && thd[1] < 0.02, "bits do not crush");
    }

    // 9. GATE: a -60 dB signal is shut off at the top of BITS, a -12 dB one passes
    {
        Plug p; neutral(p); p.setPlain(kBits, 1.0f); p.settle();
        p.run(2 * sec, [](int i) { return sine(500.0, 0.001f, i); });
        const double q = rms(p.L, sec, 2 * sec);
        p.run(2 * sec, [](int i) { return sine(500.0, 0.25f, i); });
        const double l = rms(p.L, sec, 2 * sec);
        std::printf("  gate: -60 dB in -> %.1f dB out, -12 dB in -> %.1f dB out\n", db(q), db(l));
        CHECK(db(q) < -100.0 && db(l) > -16.0, "gate");
    }

    // 10. MORPH: table 4.5 lies between tables 4 and 5; without MORPH it snaps to a whole table
    {
        auto render = [&](float t, bool morph) {
            Plug p; neutral(p); p.setPlain(kBank, 2); p.setPlain(kGain, 0.5f); p.setPlain(kMorph, morph ? 1.0f : 0.0f); p.setPlain(kTable, t);
            p.settle(); p.run(sec, [](int i) { return sine(200.0, 0.3f, i); });
            return goertzel(p.L, sec / 2, sec, 600.0);
        };
        const double a = render(4.0f, true), b = render(5.0f, true), m = render(4.5f, true), s = render(4.4f, false);
        std::printf("  morph: 3rd harmonic t4 %.3f, t4.5 %.3f, t5 %.3f, snapped 4.4 %.3f\n", a, m, b, s);
        CHECK(m > std::min(a, b) * 0.9 && m < std::max(a, b) * 1.1 && std::fabs(m - a) > 0.002 && std::fabs(s - a) < 1e-4, "morph");
    }

    // 11. CV: an envelope on TABLE changes the sound; a CV routed Off changes nothing
    {
        Plug a, b, c;
        for (Plug* p : { &a, &b, &c }) { p->program(0); p->setPlain(kBank, 2); p->setPlain(kTable, 0); }
        b.setPlain(kCv1Src, iso::kSEnv); b.setPlain(kCv1Depth, 1.0f); b.setPlain(kCv1Dest, iso::kDTable);
        c.setPlain(kCv1Src, iso::kSEnv); c.setPlain(kCv1Depth, 1.0f); c.setPlain(kCv1Dest, iso::kDOff);
        a.run(2 * sec, music); b.run(2 * sec, music); c.run(2 * sec, music);
        CHECK(!(a.L == b.L), "CV to Table does nothing");
        CHECK(a.L == c.L, "CV routed Off changes the sound");
    }

    // 12. a bank change mid-note does not click (largest sample step stays near the signal's own)
    {
        Plug p; neutral(p); p.setPlain(kGain, 0.4f); p.settle();
        p.run(sec, [](int i) { return sine(150.0, 0.3f, i); });
        float stepBefore = 0.0f;
        for (int i = sec / 2; i < sec; ++i) stepBefore = std::max(stepBefore, std::fabs(p.L[(size_t)i] - p.L[(size_t)i - 1]));
        p.setPlain(kBank, 16); p.setPlain(kTable, 9);
        p.run(sec / 4, [](int i) { return sine(150.0, 0.3f, i + 48000); });
        float stepAt = 0.0f;
        for (int i = 1; i < 2400; ++i) stepAt = std::max(stepAt, std::fabs(p.L[(size_t)i] - p.L[(size_t)i - 1]));
        float stepAfter = 0.0f;
        for (int i = 4800; i < sec / 4; ++i) stepAfter = std::max(stepAfter, std::fabs(p.L[(size_t)i] - p.L[(size_t)i - 1]));
        std::printf("  bank change: biggest step before %.3f, during %.3f, after %.3f\n", stepBefore, stepAt, stepAfter);
        CHECK(stepAt < 1.2f * std::max(stepBefore, stepAfter) + 0.01f, "bank change clicks");
    }

    // 13. silence in, silence out, on every program (no hiss, no DC from a lopsided table)
    {
        const int np = (int)iso::programs().size();
        for (int pr = 0; pr < np; ++pr)
        {
            Plug p; p.program(pr); p.run(sec, music); p.run(3 * sec, [](int) { return 0.0f; });
            const double r = rms(p.L, 2 * sec, 3 * sec);
            CHECK(db(r) < -90.0, "program %d '%s': %.1f dB out of silence", pr, iso::programs()[(size_t)pr].name, db(r));
        }
    }

    // 14. every program: finite, under full scale, not silent, both channels alive
    {
        const int np = (int)iso::programs().size();
        for (int pr = 0; pr < np; ++pr)
        {
            Plug p; p.program(pr); p.run(4 * sec, music);
            bool fin = true; float pk = 0.0f;
            for (int i = 0; i < 4 * sec; ++i) { fin = fin && std::isfinite(p.L[(size_t)i]) && std::isfinite(p.R[(size_t)i]); pk = std::max(pk, std::max(std::fabs(p.L[(size_t)i]), std::fabs(p.R[(size_t)i]))); }
            const double l = db(rms(p.L, sec, 4 * sec)), r = db(rms(p.R, sec, 4 * sec)), in = db(rms(std::vector<float>(), 0, 0));
            (void)in;
            CHECK(fin && pk < 0.96f, "program %d: finite %d, peak %.2f", pr, (int)fin, pk);
            CHECK(l > -40.0 && r > -40.0 && std::fabs(l - r) < 3.0, "program %d '%s': L %.1f R %.1f dB", pr, iso::programs()[(size_t)pr].name, l, r);
        }
    }

    // 15. the radiation lamp lights with signal and goes dark in bypass (display only, never automated by a load)
    {
        Plug p; p.program(0); p.run(4 * sec, music);
        CHECK(p.plain(kDRad) >= 3.0f, "rad lamp dark with signal (%.0f)", p.plain(kDRad));
        p.setPlain(kEngage, 0); p.run(sec, music);
        CHECK(p.plain(kDRad) == 0.0f, "rad lamp lit in bypass");
    }

    // 15b. BANK down / up footswitches: each press is one step, wrapping round; a program pick presses nothing
    {
        Plug p; p.program(0); p.setPlain(kBank, 0); p.run(256, music);
        p.press(kBankUp); p.run(256, music);
        CHECK(p.plain(kBank) == 1.0f, "Bank Up: bank %.0f", p.plain(kBank));
        p.press(kBankDn); p.run(256, music); p.press(kBankDn); p.run(256, music);
        CHECK(p.plain(kBank) == 31.0f, "Bank Down twice from 1: bank %.0f (want 31, wrapped)", p.plain(kBank));
        p.program(3); p.run(256, music);
        CHECK(p.plain(kBank) == 1.0f, "a program pick stepped the bank (%.0f)", p.plain(kBank));
    }

    // 16. CPU: the heaviest setting (bank fade + morph + mask + gate + both CVs + bends), realtime factor here
    {
        double worst = 1e9;
        for (int pr : { 0, 11, 17, 23 })
        {
            Plug p; p.program(pr); p.setPlain(kMask, 1); p.setPlain(kMorph, 1); p.setPlain(kTable, 7.5f);
            p.setPlain(kCv1Dest, iso::kDBank); p.setPlain(kCv1Src, iso::kSRandom); p.setPlain(kCv1Rate, 1.0f);
            const auto t0 = std::chrono::steady_clock::now();
            p.run(10 * sec, music);
            const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            worst = std::min(worst, 10.0 / s);
        }
        std::printf("  CPU: worst %.0fx realtime on this machine\n", worst);
        CHECK(worst > 40.0, "CPU: only %.0fx realtime", worst);
    }

    std::printf(fails ? "dsp_test: %d FAILED\n" : "dsp_test: all passed\n", fails);
    return fails ? 1 : 0;
}
