// DSP tests for src/tally_engine.h (no plugin framework). Build: python tools/run_tests.py (or tools/build_all.py).
//
// Measures the core effect (head delay vs LEN B free and synced, pitch interval accuracy per quantizer setting, true
// reverse, click metric at jumps / loop seams / speed sweeps, trigger latency), checks bypass and Bend Off, renders every
// factory program, level-matches Init against bypass and stresses every mode with random parameters.
#include "tally_map.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <vector>

using namespace tl;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float FS = 48000.0f;
static const int B = 128;

struct Run
{
    Engine e;
    std::vector<float> L, R;
    Run() { e.prepare(FS); }
    void feed(int n, const std::function<float(int)>& f, const std::function<Settings(int)>& g)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        static const int sizes[] = { 128, 32, 512, 64, 256, 100, 128, 480 };   // the host's block size varies
        std::vector<float> a(512), oa(512), ob(512);
        int bi = 0;
        for (int i = 0; i < n;)
        {
            const int m = std::min(sizes[bi++ & 7], n - i);
            for (int k = 0; k < m; ++k) a[k] = f(i + k);
            e.set(g(i));
            e.process(a.data(), a.data(), oa.data(), ob.data(), m);
            for (int k = 0; k < m; ++k) { L[i + k] = oa[k]; R[i + k] = ob[k]; }
            i += m;
        }
    }
    void feed(int n, const std::function<float(int)>& f, const Settings& s) { feed(n, f, [&](int) { return s; }); }
    float rms(int from, int to) const
    {
        double s = 0; int c = 0;
        for (int i = from; i < to && i < (int)L.size(); ++i) { s += (double)L[i] * L[i]; ++c; }
        return (float)std::sqrt(s / std::max(1, c));
    }
    bool finite(float lim) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
};

static Settings base()
{
    Settings s = toSettings(kDef);
    s.mix = 1.0f;            // wet only, so the measurement sees the sampler alone
    s.k3 = 0.0f;             // no feedback
    return s;
}

static uint32_t hash(uint32_t i) { uint32_t x = i * 2654435761u; x ^= x >> 15; x *= 2246822519u; x ^= x >> 13; return x; }
static float noiseAt(int i) { return (float)(hash((uint32_t)i) & 0xFFFF) / 32768.0f - 1.0f; }
static std::function<float(int)> sine(float hz, float amp) { return [=](int i) { return amp * std::sin(2.0f * kPi * hz * (float)i / FS); }; }

// positive-going zero crossings with sub-sample positions
static std::vector<double> crossings(const std::vector<float>& x, int from, int to)
{
    std::vector<double> c;
    for (int i = std::max(1, from); i < to && i < (int)x.size(); ++i)
        if (x[i - 1] < 0.0f && x[i] >= 0.0f) c.push_back((double)(i - 1) + (double)(-x[i - 1]) / (double)(x[i] - x[i - 1]));
    return c;
}
static double medianFreq(const std::vector<float>& x, int from, int to)
{
    const auto c = crossings(x, from, to);
    std::vector<double> p;
    for (size_t i = 1; i < c.size(); ++i) p.push_back(c[i] - c[i - 1]);
    if (p.size() < 8) return 0.0;
    std::sort(p.begin(), p.end());
    return (double)FS / p[p.size() / 2];
}

// largest second difference of x, in a stretch
static float maxDiff2(const std::vector<float>& x, int from, int to)
{
    float m = 0.0f;
    for (int i = std::max(2, from); i < to && i < (int)x.size(); ++i) m = std::max(m, std::fabs(x[i] - 2.0f * x[i - 1] + x[i - 2]));
    return m;
}

static void testDelays()
{
    std::printf("-- head delay vs LEN B (Mode 1, speed 1x, impulse in, wet only)\n");
    double worst = 0.0;
    for (int bpm : { 0, 120, 100 })
    {
        for (int step = 0; step < 10; ++step)
        {
            if (bpm == 100 && step != 9 && step != 5) continue;
            if (bpm == 0 && (step == 1 || step == 2)) continue;
            Settings s = base();
            s.k2 = (step + 0.5f) / 10.0f;
            s.bpm = (double)bpm;
            const double Lsec = lenBSeconds(s.k2, (double)bpm);
            const int imp = (int)(0.1 * FS);
            const int total = imp + (int)(Lsec * 0.5 * FS) + (int)(0.5 * FS);
            Run r;
            r.feed(total, [&](int i) { return i == imp ? 1.0f : 0.0f; }, s);
            int pk = 0; float best = 0.0f;
            for (int i = imp + 100; i < total; ++i) if (std::fabs(r.L[i]) > best) { best = std::fabs(r.L[i]); pk = i; }
            const double ms = (double)(pk - imp) / FS * 1000.0, want = Lsec * 500.0;
            worst = std::max(worst, std::fabs(ms - want));
            std::printf("   step %d  bpm %3d  ring %8.2f ms  echo at %8.2f ms (want %8.2f)\n", step + 1, bpm, Lsec * 1000.0, ms, want);
            CHECK(std::fabs(ms - want) < 0.2 + want * 0.001, "delay %.2f vs %.2f", ms, want);
        }
    }
    std::printf("   worst error %.3f ms\n", worst);
}

static void testPitch()
{
    std::printf("-- pitch of the read head (Mode 1, sine in, wet only), cents error vs the quantized interval\n");
    struct C { int q; float knob; const char* name; };
    auto K = [](float semis) { return 0.5f + 0.5f * (0.5f + semis / 24.0f); };
    const C cs[] = {
        { 1, K(0.0f), "chromatic unison" }, { 1, 1.0f, "chromatic +12" }, { 1, K(7.0f), "chromatic +7" },
        { 1, K(-5.0f), "chromatic -5" }, { 1, 0.51f, "chromatic -12" },
        { 2, K(6.1f), "whole tone ~+6" }, { 3, K(9.2f), "diminished ~+9" },
        { 4, K(8.2f), "augmented ~+8" }, { 5, K(7.3f), "fifths ~+7" },
        { 5, K(10.5f), "fifths ~+12" }, { 5, K(-5.5f), "fifths ~-7" }, { 0, K(3.3f), "none +3.3" },
        { 0, K(-9.0f), "none -9" },
    };
    double worst = 0.0;
    for (const C& c : cs)
    {
        Settings s = base();
        s.dir1 = c.knob; s.quant = c.q; s.k2 = 0.55f;
        Run r;
        r.feed((int)(5.0 * FS), sine(440.0f, 0.5f), s);
        const double f = medianFreq(r.L, (int)(3.0 * FS), (int)(5.0 * FS));
        const double wantSemis = dirSemis(c.knob, c.q);
        const double cents = 1200.0 * std::log2(f / 440.0);
        const double err = cents - wantSemis * 100.0;
        worst = std::max(worst, std::fabs(err));
        std::printf("   %-18s knob %.3f  want %+7.2f st  got %+8.2f st  error %+6.2f cents\n", c.name, c.knob, wantSemis, cents / 100.0, err);
        CHECK(std::fabs(err) < 6.0, "pitch error %.2f cents (%s)", err, c.name);
    }
    std::printf("   worst error %.2f cents\n", worst);
}

static float revIn(int i)
{
    const float t = (float)i / FS;
    return 0.2f * std::sin(2.0f * kPi * 310.0f * t) + 0.15f * std::sin(2.0f * kPi * 777.0f * t + 1.0f) + 0.1f * std::sin(2.0f * kPi * 1330.0f * t + 2.0f);
}

static void testReverse()
{
    std::printf("-- reverse is a true reverse of the captured audio (Mode 1, speed -1x)\n");
    Settings s = base();
    s.dir1 = 0.25f; s.k2 = 0.45f;        // step 5: 250 ms ring
    const int len = (int)std::lround(lenBSeconds(s.k2, 0) * FS);
    Run r;
    const int total = (int)(3.0 * FS);
    r.feed(total, revIn, s);
    // wet[t] should be in[t_w] where buffer index = (p0 - t + shift) mod len (shift: the head's 12 ms speed glide at the start)
    const int p0 = ((0 - len / 2) % len + len) % len;
    double bestC = -2; int bestShift = 0; int used = 0;
    for (int shift = -1500; shift <= 100; ++shift)
    {
        double sxy = 0, sxx = 0, syy = 0; used = 0;
        for (int t = (int)(2.0 * FS); t < total; t += 3)
        {
            const int idx = (((p0 - t + shift) % len) + len) % len;
            const int wr = t % len;
            int dist = std::abs(idx - wr); dist = std::min(dist, len - dist);
            if (dist < 600) continue;
            const int tw = ((t - idx) / len) * len + idx;
            const double x = revIn(tw), y = r.L[(size_t)t];
            sxy += x * y; sxx += x * x; syy += y * y; ++used;
        }
        const double c = sxy / std::sqrt(sxx * syy + 1e-30);
        if (c > bestC) { bestC = c; bestShift = shift; }
    }
    std::printf("   correlation with the time-reversed input over %d samples: %.5f (head glide offset %d samples)\n", used, bestC, bestShift);
    CHECK(bestC > 0.99, "reverse correlation %.5f", bestC);
}

static void testClicks()
{
    std::printf("-- click metric: largest 2nd difference of the wet output / that of the sine alone (a smooth sound reads < 3)\n");
    const float sineD2 = 0.5f * (2.0f * kPi * 220.0f / FS) * (2.0f * kPi * 220.0f / FS);
    auto report = [&](const char* name, const Run& r, int from, float speedMax = 1.0f) {
        const float m = maxDiff2(r.L, from, (int)r.L.size()) / (sineD2 * speedMax * speedMax);
        std::printf("   %-34s %6.2f\n", name, m);
        CHECK(m < 4.0f, "click metric %.2f (%s)", m, name);
    };
    {   // jumps: a tap every 0.3 s
        Settings s = base(); s.k2 = 0.55f;
        Run r;
        r.feed((int)(6.0 * FS), sine(220.0f, 0.5f), [&](int i) { Settings q = s; static int lastBucket = -1; const int bk = i / (int)(0.3 * FS); q.tap = bk != lastBucket && i > 0; lastBucket = bk; return q; });
        report("Mode 1: trigger jumps", r, (int)(1.0 * FS));
    }
    {   // the head crossing the write head (speed 2x) and the ring wrapping
        Settings s = base(); s.dir1 = 1.0f; s.quant = 1; s.k2 = 0.35f;
        Run r; r.feed((int)(6.0 * FS), sine(220.0f, 0.5f), s);
        report("Mode 1: head passes the write head", r, (int)(1.0 * FS), 2.0f);
    }
    {   // sweep the DIR knob through the middle (forward to reverse) and back
        Settings s = base(); s.k2 = 0.6f;
        Run r;
        r.feed((int)(8.0 * FS), sine(220.0f, 0.5f), [&](int i) { Settings q = s; const float ph = (float)i / FS * 0.5f; q.dir1 = 0.5f + 0.5f * std::cos(2.0f * kPi * ph); return q; });
        report("Mode 1: DIR swept through zero", r, (int)(1.0 * FS), 2.0f);
    }
    {   // a Mode 3 loop recorded by hand, played by three heads with the loop seam inside
        Settings s = base(); s.mode = 2; s.autoCap = false; s.quant = 1; s.heads = 3;
        s.dir1 = 0.75f; s.k2 = 0.75f; s.k3 = 0.75f;
        Run r;
        r.feed((int)(8.0 * FS), sine(220.0f, 0.5f), [&](int i) { Settings q = s; q.rec = i >= (int)(0.5 * FS) && i < (int)(1.5 * FS); return q; });
        report("Mode 3: loop seam, three heads", r, (int)(2.0 * FS));
        CHECK(std::fabs((double)r.e.ringLength() / FS - 1.0) < 0.01, "recorded loop length %d", r.e.ringLength());
    }
    {   // Mode 2 slices
        Settings s = base(); s.mode = 1; s.k2 = 0.3f; s.k3 = 0.8f;
        Run r; r.feed((int)(8.0 * FS), sine(220.0f, 0.5f), s);
        report("Mode 2: random slices", r, (int)(5.0 * FS));
    }
    std::printf("   crossfade windows: seam / write head %.1f ms, jump and slice %.1f ms\n",
                1000.0 * Engine().fadeSamples() / FS, 1000.0 * Engine().xfadeSamples() / FS);
}

static void testTrigger()
{
    std::printf("-- trigger latency (onset of a burst to the jump)\n");
    Settings s = base(); s.trigSens = 0.5f; s.k2 = 0.6f;
    Engine e; e.prepare(FS);
    std::vector<float> in(1), o1(1), o2(1);
    const int onset = (int)(0.5 * FS);
    int fired = -1;
    for (int i = 0; i < (int)(1.0 * FS); ++i)
    {
        in[0] = i >= onset ? 0.5f * std::sin(2.0f * kPi * 330.0f * (float)(i - onset) / FS) : 0.0f;
        e.set(s);
        const int before = e.triggerCount();
        e.process(in.data(), in.data(), o1.data(), o2.data(), 1);
        if (e.triggerCount() != before && fired < 0) fired = i;
    }
    std::printf("   trigger fired %d samples (%.2f ms) after the onset, threshold %.1f dB\n", fired - onset, 1000.0 * (fired - onset) / FS,
                20.0 * std::log10((double)trigThreshold(s.trigSens)));
    CHECK(fired >= onset && fired - onset < (int)(0.005 * FS), "trigger latency %d", fired - onset);
}

static void testBypassAndBend()
{
    std::printf("-- bypass and bend off\n");
    Settings s = base(); s.engage = false;
    Run r; r.feed((int)(2.0 * FS), [](int i) { return 0.4f * noiseAt(i); }, s);
    bool exact = true;
    for (int i = (int)(1.0 * FS); i < (int)(2.0 * FS); ++i) if (r.L[i] != 0.4f * noiseAt(i) || r.R[i] != r.L[i]) exact = false;
    CHECK(exact, "bypass is not bit-exact");
    Settings d = toSettings(kDef); d.mix = 0.0f;
    Run r0; r0.feed((int)(1.0 * FS), [](int i) { return 0.4f * noiseAt(i); }, d);
    exact = true;
    for (int i = 0; i < (int)(1.0 * FS); ++i) if (r0.L[i] != 0.4f * noiseAt(i)) exact = false;
    CHECK(exact, "Mix 0 is not bit-exact dry");
    std::printf("   bypass and Mix 0: bit-exact %s\n", exact ? "yes" : "NO");
    for (int mode = 0; mode < 3; ++mode)
    {
        Settings a = toSettings(kDef); a.mode = mode; a.mix = 0.6f; a.k3 = 0.5f;
        Settings b = a; b.bend = false; b.bBeads = 0.7f; b.bCarry = 0.6f; b.bSkew = 0.8f; b.bLatch = 0.5f; b.bDrop = 0.7f; b.bRattle = 0.9f; b.bClock = 2;
        Run ra, rb;
        ra.feed((int)(3.0 * FS), [](int i) { return 0.4f * noiseAt(i); }, a);
        rb.feed((int)(3.0 * FS), [](int i) { return 0.4f * noiseAt(i); }, b);
        bool same = true;
        for (size_t i = 0; i < ra.L.size(); ++i) if (ra.L[i] != rb.L[i] || ra.R[i] != rb.R[i]) same = false;
        CHECK(same, "Bend Off is not bit-identical in mode %d", mode + 1);
        std::printf("   Bend Off bit-identical, mode %d: %s\n", mode + 1, same ? "yes" : "NO");
        Settings c = b; c.bend = true;
        Run rc; rc.feed((int)(3.0 * FS), [](int i) { return 0.4f * noiseAt(i); }, c);
        bool diff = false; for (size_t i = 0; i < ra.L.size(); ++i) if (ra.L[i] != rc.L[i]) diff = true;
        CHECK(diff && rc.finite(2.0f), "bend on does nothing or is not finite in mode %d", mode + 1);
    }
}

// plucked saw notes, a few of them, then a pad
static std::function<float(int)> pluck()
{
    return [](int i) {
        const float t = (float)i / FS;
        const int note = (int)(t / 0.5f);
        const float tn = t - 0.5f * (float)note;
        static const float hz[8] = { 110, 146.8f, 164.8f, 196, 220, 164.8f, 146.8f, 110 };
        const float f = hz[note & 7];
        const float ph = std::fmod(f * t, 1.0f);
        return 0.35f * (2.0f * ph - 1.0f) * std::exp(-tn * 5.0f);
    };
}

static double dbRms(const std::vector<float>& x, int from, int to)
{
    double s = 0; for (int i = from; i < to; ++i) s += (double)x[i] * x[i];
    return 10.0 * std::log10(s / std::max(1, to - from) + 1e-20);
}

static void testLevelAndPrograms()
{
    std::printf("-- level of Init against bypass, and every factory program\n");
    const int n = (int)(16.0 * FS);
    std::vector<float> ref((size_t)n);
    for (int i = 0; i < n; ++i) ref[(size_t)i] = pluck()(i);
    const double refDb = dbRms(ref, (int)(2.0 * FS), n);
    int idx = 0;
    for (const ProgDef& pd : programs())
    {
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i];
        for (const KV& x : pd.kv) v[x.p] = x.v;
        Settings s = toSettings(v);
        s.bpm = (idx & 1) ? 120.0 : 0.0;
        Run r; r.feed(n, pluck(), s);
        const double db = dbRms(r.L, (int)(2.0 * FS), n) - refDb;
        float peak = 0; for (float x : r.L) peak = std::max(peak, std::fabs(x));
        std::printf("   %-20s %+6.2f dB vs bypass   peak %.3f\n", pd.name, db, peak);
        CHECK(r.finite(1.0f), "program %s not finite / over full scale (peak %.3f)", pd.name, peak);
        CHECK(r.rms((int)(4.0 * FS), n) > 1e-4f, "program %s is silent", pd.name);
        if (idx == 0) CHECK(std::fabs(db) < 1.0, "Init is %+.2f dB from bypass", db);
        else CHECK(db > -6.0 && db < 4.0, "program %s is %+.2f dB from bypass", pd.name, db);
        ++idx;
    }
}

static void testHoldAndManual()
{
    std::printf("-- hold (RECORD in Mode 1) and manual capture\n");
    {
        Settings s = base(); s.k2 = 0.45f; s.dir1 = 0.75f;
        Run r;
        r.feed((int)(14.0 * FS), [](int i) { return i < (int)(1.0 * FS) ? 0.4f * noiseAt(i) : 0.0f; },
               [&](int i) { Settings q = s; q.rec = i >= (int)(0.9 * FS); return q; });
        const double a = dbRms(r.L, (int)(2.0 * FS), (int)(3.0 * FS)), b = dbRms(r.L, (int)(12.0 * FS), (int)(13.0 * FS));
        std::printf("   frozen ring level at 2 s %.2f dB, at 12 s %.2f dB (drift %.2f dB)\n", a, b, b - a);
        CHECK(std::fabs(b - a) < 0.5 && a > -60.0, "hold drifts %.2f dB", b - a);
    }
    {
        Settings s = base(); s.mode = 1; s.autoCap = false; s.k2 = 0.5f; s.k3 = 0.5f; s.heads = 1;
        Run r;
        r.feed((int)(6.0 * FS), sine(330.0f, 0.4f), [&](int i) { Settings q = s; q.rec = i >= (int)(1.0 * FS) && i < (int)(2.5 * FS); return q; });
        CHECK(r.e.hasLoop() && std::fabs((double)r.e.ringLength() / FS - 1.5) < 0.01, "slicer loop %d", r.e.ringLength());
        CHECK(r.rms((int)(3.0 * FS), (int)(6.0 * FS)) > 0.01f, "slicer silent after recording");
        // a tap cancels the loop
        Run r2; Settings t = s;
        r2.feed((int)(4.0 * FS), sine(330.0f, 0.4f), [&](int i) { Settings q = t; q.rec = i >= (int)(1.0 * FS) && i < (int)(2.0 * FS); q.tap = i >= (int)(3.0 * FS) && i < (int)(3.0 * FS) + B; return q; });
        CHECK(!r2.e.hasLoop() && r2.rms((int)(3.5 * FS), (int)(4.0 * FS)) < 1e-4f, "tap did not cancel the loop");
        std::printf("   slicer loop %d samples, tap cancels it\n", r.e.ringLength());
    }
}

static void testSideRecording()
{
    std::printf("-- Mode 2 records a new sample on the side while the old one plays (no Transcend)\n");
    Settings s = base(); s.mode = 1; s.autoCap = false; s.k2 = 0.5f; s.k3 = 0.0f;
    Run r;
    auto in = [](int i) { return 0.4f * std::sin(2.0f * kPi * (i < (int)(3.0 * FS) ? 330.0f : 660.0f) * (float)i / FS); };
    r.feed((int)(8.0 * FS), in, [&](int i) { Settings q = s; q.rec = (i >= (int)(0.5 * FS) && i < (int)(1.5 * FS)) || (i >= (int)(3.0 * FS) && i < (int)(4.0 * FS)); return q; });
    // second recording ran 3 s .. 4 s: the 330 Hz loop must still play in 3.3 .. 3.9 s, the 660 Hz loop from 4.3 s on
    const double f1 = medianFreq(r.L, (int)(3.3 * FS), (int)(3.9 * FS)), f2 = medianFreq(r.L, (int)(4.5 * FS), (int)(7.5 * FS));
    std::printf("   while recording %.1f Hz (old loop), afterwards %.1f Hz (new loop)\n", f1, f2);
    CHECK(std::fabs(f1 - 330.0) < 6.0 && std::fabs(f2 - 660.0) < 12.0, "side recording: %.1f / %.1f Hz", f1, f2);
}

static void testStress()
{
    std::printf("-- stress: random parameters every block, 25 s per mode, Auto and Foot capture\n");
    for (int cap = 0; cap < 2; ++cap)
        for (int mode = 0; mode < 3; ++mode)
        {
            Run r;
            uint32_t seed = 7u + (uint32_t)(mode * 13 + cap * 101);
            auto rd = [&]() { seed = seed * 1664525u + 1013904223u; return (float)(seed >> 8) / 16777216.0f; };
            const int n = (int)(25.0 * FS);
            r.feed(n, [](int i) { return 0.5f * noiseAt(i) * (0.4f + 0.6f * std::sin((float)i * 0.0003f)); },
                   [&](int i) {
                       Settings s = toSettings(kDef);
                       s.mode = mode; s.autoCap = cap == 1;
                       s.mix = rd(); s.dir1 = rd(); s.k2 = rd(); s.k3 = rd(); s.quant = (int)(rd() * 5.99f);
                       s.rec = rd() > 0.8f; s.tap = rd() > 0.98f; s.engage = rd() > 0.05f;
                       s.trigSens = rd(); s.jump = rd(); s.lfoRate = rd(); s.lfoDepth = rd(); s.filter = rd();
                       s.seqTempo = rd(); s.seqVar = rd(); s.seqHeads = rd();
                       s.vol[0] = rd(); s.vol[1] = rd(); s.vol[2] = rd(); s.heads = 1 + (int)(rd() * 2.99f);
                       s.transcend = rd() > 0.5f; s.bpm = rd() > 0.5f ? 60.0 + 100.0 * rd() : 0.0;
                       s.bend = rd() > 0.5f; s.bBeads = rd(); s.bCarry = rd(); s.bSkew = rd(); s.bLatch = rd(); s.bDrop = rd(); s.bRattle = rd();
                       s.bClock = (int)(rd() * 2.99f); s.level = 0.3f + 0.4f * rd();
                       if (i % (B * 40) != 0) { // hold most settings for a while: change a few things per block
                           s.mode = mode;
                       }
                       return s;
                   });
            float peak = 0; for (float x : r.L) peak = std::max(peak, std::fabs(x));
            std::printf("   mode %d, %s capture: peak %.3f\n", mode + 1, cap ? "auto" : "foot", peak);
            CHECK(r.finite(6.0f), "stress mode %d cap %d not finite / runaway (peak %.3f)", mode + 1, cap, peak);
        }
    // a long steady feedback run: no DC build-up
    Settings s = toSettings(kDef); s.k3 = 1.0f; s.mix = 0.6f;
    Run r; r.feed((int)(70.0 * FS), pluck(), s);
    double mean = 0; for (int i = (int)(60.0 * FS); i < (int)(70.0 * FS); ++i) mean += r.L[i];
    mean /= 10.0 * FS;
    std::printf("   70 s of maximum feedback: mean (DC) %.5f, peak ok %d\n", mean, r.finite(1.5f) ? 1 : 0);
    CHECK(std::fabs(mean) < 0.01 && r.finite(1.5f), "feedback runs away / builds DC");
}

static void testCpu()
{
    std::printf("-- CPU (PC figure, one instance, stereo, 48 kHz)\n");
    for (int mode = 0; mode < 3; ++mode)
    {
        Settings s = toSettings(kDef); s.mode = mode; s.k3 = 0.5f; s.mix = 0.5f; s.dir1 = 0.9f; s.heads = 3; s.bend = true;
        s.bBeads = 0.3f; s.bCarry = 0.3f; s.bLatch = 0.3f; s.bDrop = 0.3f; s.bRattle = 0.3f; s.bSkew = 0.3f; s.bClock = 1;
        Engine e; e.prepare(FS);
        std::vector<float> in(B), o1(B), o2(B);
        for (int i = 0; i < B; ++i) in[i] = 0.3f * noiseAt(i);
        const int blocks = (int)(30.0 * FS / B);
        const auto t0 = std::chrono::steady_clock::now();
        for (int b = 0; b < blocks; ++b) { e.set(s); e.process(in.data(), in.data(), o1.data(), o2.data(), B); }
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("   mode %d with every bend on: %.1f x real time (%.2f %% of a core)\n", mode + 1, 30.0 / sec, 100.0 * sec / 30.0);
    }
}

int main()
{
    testDelays();
    testPitch();
    testReverse();
    testClicks();
    testTrigger();
    testBypassAndBend();
    testHoldAndManual();
    testSideRecording();
    testLevelAndPrograms();
    testStress();
    testCpu();
    std::printf(fails ? "\n%d FAILURES\n" : "\nALL DSP TESTS PASSED\n", fails);
    return fails ? 1 : 0;
}
