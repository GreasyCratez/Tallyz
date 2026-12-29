// tally_engine.h - the Tallyz sampler engine: a live buffer with read heads that play the recent past at other speeds.
//
// SPDX-License-Identifier: MIT
//
// Modelled on the Montreal Assembly Count to 5 (firmware 0.963 manual): numbers and behaviour only, no code or art.
//
// SIGNAL FLOW (per channel, the two channels share every position and timer, so a mono input stays mono):
//
//   in --+------------------------------------------------------------ dry --+
//        |                                                                    +--> mix --> level --> bypass xfade --> out
//        +--> [write head] --> ring buffer (8 s max) --> [read head(s)] --> wet --+
//                  ^                                          |   (bends: clock, latch, carry, dropout, rattle)
//                  +---- fbk * lowpass * dc-block * soft clip --+            (Mode 1 only)
//
// MODE 1 "Delay": a ring of LEN B samples (10 steps, each half of the one above) is written at the normal speed and read
//          back by a head whose speed and direction come from DIR 1. FBK feeds the read back into the write head. The
//          RECORD key mutes the write head (the ring loops). TAP, or an input onset above TRIG SENS, makes the read head
//          jump ahead by JUMP x the ring length.
// MODE 2 "Slicer": a recorded loop (4 s, or 8 s with Transcend) is played as short slices (LEN S) that start at random
//          places (RAND = how far from the start they may begin), each read at DIR 1's speed.
// MODE 3 "Looper": the loop is read by up to three heads at DIR 1 / 2 / 3's speeds, each with its own volume; the step
//          sequencer can re-pitch the heads at random in time with the tempo.
//
// CAPTURE: Foot = the pedal's way (hold RECORD, release plays what you recorded; Mode 3 layers over a loop). Auto = the
// ring is written all the time, so Modes 2 and 3 always play "the last 4 / 8 seconds"; RECORD then freezes it.
//
// Every read is windowed by its distance to the write head (or to the loop's seam), so a head that passes the write
// head, a loop that wraps or a head that starts never clicks. Heads that jump crossfade over 8 ms. Nothing here
// allocates after the constructor, locks, logs or reads files: process() is safe on the audio thread.

#pragma once

#include "gc_memory.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace tl {

constexpr double kMaxFs = 96000.0;       // buffers are sized for this once, in the constructor
constexpr double kMaxSeconds = 8.0;
constexpr int kStepsB = 10;              // LEN B: ten lengths, each half of the one above
constexpr float kFadeSec = 0.006f;       // window around the write head / the loop seam
constexpr float kXfadeSec = 0.008f;      // crossfade of a jumping head / a new slice
constexpr float kPi = 3.14159265358979f;

inline float clampf(float x, float lo, float hi) { return x < lo ? lo : (x > hi ? hi : x); }

// ---- control maps (shared with the plugin's value text and the tests) ---------------------------------------------
// Level: 0.5 = unity, +12 dB at 1, linear in dB down to 0.01, off below.
inline float levelGain(float v)
{
    if (v < 0.01f) return 0.0f;
    if (v == 0.5f) return 1.0f;
    const float db = v >= 0.5f ? (v - 0.5f) * 24.0f : -60.0f * (0.5f - v) / 0.49f;
    return std::pow(10.0f, db / 20.0f);
}

// The quantizer, in semitones. 0 None, 1 Chromatic, 2 Whole tone, 3 Diminished triad, 4 Augmented triad, 5 Fifths & octaves.
inline float quantSemis(float s, int q)
{
    switch (q)
    {
        case 1: return std::round(s);
        case 2: return 2.0f * std::round(s / 2.0f);
        case 3: return 3.0f * std::round(s / 3.0f);
        case 4: return 4.0f * std::round(s / 4.0f);
        case 5:
        {
            const float a = std::fabs(s);                       // symmetric: .. -12, -7, 0, +7, +12 ..
            const float o = std::floor(a / 12.0f);
            const float r = a - 12.0f * o;
            const float cand[3] = { 0.0f, 7.0f, 12.0f };
            float best = cand[0];
            for (float c : cand) if (std::fabs(r - c) < std::fabs(r - best)) best = c;
            const float qs = 12.0f * o + best;
            return s < 0.0f ? -qs : qs;
        }
        default: return s;
    }
}

// A DIR knob: 0 .. 1. Right of the middle plays forward, left of it backward; exactly at the middle (|2k-1| < 0.006) the head
// stops. Away from the middle the speed is 2^(semitones / 12) with the semitones running from -12 (just off the middle)
// through 0 (normal speed, at 3 and 9 o'clock) to +12 at either end: the manual quantizes DIR 1 across +-1 octave
// (the maker's blog, firmware discussion); the manual gives no speed map for the unquantized knob, so that is our reading.
inline float dirSemis(float k, int q)
{
    const float a = std::fabs(2.0f * k - 1.0f);
    return quantSemis((a - 0.5f) * 24.0f, q);
}
inline float dirRate(float k, int q)
{
    const float u = 2.0f * k - 1.0f;
    if (std::fabs(u) < 0.006f) return 0.0f;
    const float r = std::exp2(dirSemis(k, q) / 12.0f);
    return u < 0 ? -r : r;
}

inline int stepB(float knob) { return std::min(kStepsB - 1, std::max(0, (int)std::floor(knob * (float)kStepsB))); }

// LEN B in seconds: 8 s halved (9 - step) times, or, with a tempo, the longest power-of-two number of beats <= 8 s, halved.
inline double lenBSeconds(float knob, double bpm)
{
    const int k = kStepsB - 1 - stepB(knob);
    if (bpm > 0.0)
    {
        const double beat = 60.0 / bpm;
        double beats = 1.0;
        while (beats * 2.0 * beat <= kMaxSeconds) beats *= 2.0;
        while (beats * beat > kMaxSeconds) beats *= 0.5;
        return beats * beat / std::pow(2.0, k);
    }
    return kMaxSeconds / std::pow(2.0, k);
}

// LEN S in seconds: 10 ms .. 4 s exponential, or 1/16 .. 16 beats in powers of two with a tempo.
inline double lenSSeconds(float knob, double bpm)
{
    if (bpm > 0.0)
    {
        const int n = (int)std::lround(-4.0 + 8.0 * clampf(knob, 0.0f, 1.0f));
        return (60.0 / bpm) * std::pow(2.0, n);
    }
    return 0.01 * std::pow(400.0, (double)clampf(knob, 0.0f, 1.0f));
}

inline float fbkOf(float k) { return clampf(k, 0.0f, 1.0f) * 0.97f; }
inline float trigThreshold(float sens) { return 0.01f * std::pow(80.0f, clampf(sens, 0.0f, 1.0f)); }   // 1 = off (>= 0.995)
inline float filterHz(float f) { return 200.0f * std::pow(100.0f, clampf(f, 0.0f, 1.0f)); }            // 1 = open
inline float lfoHz(float r) { return 0.1f * std::pow(80.0f, clampf(r, 0.0f, 1.0f)); }                  // 0.1 .. 8 Hz
inline float seqHz(float t) { return 0.25f * std::pow(32.0f, clampf(t, 0.0f, 1.0f)); }                 // free: 0.25 .. 8 steps/s
inline double seqBeats(float t)                                                                       // synced: 1/4 .. 1/32 of a beat... in beats
{
    static const double d[4] = { 1.0, 0.5, 0.25, 0.125 };
    return d[std::min(3, (int)(clampf(t, 0.0f, 0.9999f) * 4.0f))];
}
inline int seqHeadsOf(float v) { return v <= 0.25f ? 0 : (v <= 0.5f ? 1 : (v <= 0.75f ? 2 : 3)); }       // heads stepped (from the last)

struct Settings
{
    float level = 0.5f, mix = 0.5f;
    int mode = 0;                       // 0 Delay, 1 Slicer, 2 Looper
    float dir1 = 0.75f, k2 = 0.6f, k3 = 0.3f;
    int quant = 0;
    bool engage = true, rec = false;
    bool tap = false;                   // an edge this block: trigger (Mode 1) / cancel (Modes 2, 3)
    float trigSens = 1.0f, jump = 0.5f, lfoRate = 0.3f, lfoDepth = 0.0f, filter = 1.0f;
    float seqTempo = 0.5f, seqVar = 0.5f, seqHeads = 0.0f;
    float vol[3] = { 1.0f, 1.0f, 1.0f };
    int heads = 3;
    bool transcend = false, autoCap = true;
    double bpm = 0.0;                   // > 0: lengths and the sequencer follow the tempo
    bool bend = false;
    float bBeads = 0, bCarry = 0, bSkew = 0, bLatch = 0, bDrop = 0, bRattle = 0;
    int bClock = 0;                     // 0 full, 1 half, 2 quarter memory clock
};

class Engine
{
public:
    Engine()
    {
        cap_ = (int)(kMaxFs * kMaxSeconds) + 16;
        buf_[0].assign((size_t)cap_, 0.0f);
        buf_[1].assign((size_t)cap_, 0.0f);
        rec_[0].assign((size_t)cap_, 0.0f);       // Mode 2 records a new sample here while the old one plays
        rec_[1].assign((size_t)cap_, 0.0f);
        prepare(48000.0f);
    }

    void prepare(float fs)
    {
        fs_ = std::min((double)fs, kMaxFs);
        if (fs_ < 8000.0) fs_ = 48000.0;
        maxLen_ = std::min(cap_ - 16, (int)(fs_ * kMaxSeconds));
        fade_ = std::max(16, (int)(kFadeSec * fs_));
        xfade_ = std::max(16, (int)(kXfadeSec * fs_));
        speedCoef_ = 1.0f - std::exp(-1.0f / (0.012f * (float)fs_));
        dcR_ = 1.0f - 2.0f * kPi * 15.0f / (float)fs_;
        reset();
    }

    void reset()
    {
        clearBuffer();
        wr_ = 0; ringLen_ = 0; hasLoop_ = false; recording_ = false; layering_ = false; recCount_ = 0;
        mode_ = -1; lenKey_ = -1; recSide_ = false; pendingSwap_ = false; loopLen_ = 0;
        for (auto& v : v_) v = Voice();
        for (int i = 0; i < 3; ++i) { spd_[i] = 0.0f; seqOff_[i] = 0.0f; }
        lpState_[0] = lpState_[1] = 0.0f; dcX_[0] = dcX_[1] = dcY_[0] = dcY_[1] = 0.0f;
        env_ = 0.0f; armed_ = true; sinceTrig_ = 1 << 20; trigCount_ = 0;
        sliceLeft_ = 0; seqLeft_ = 0; lfoPh_ = 0.0f; engAmt_ = 1.0f; lastRec_ = false;
        gMix_ = -1.0f; gLevel_ = -1.0f;
        holdL_ = holdR_ = 0.0f; holdN_ = 0; dropLeft_ = 0; dropG_ = 1.0f; ratPh_ = 0.0f; driftPh_ = 0.0f; driftV_ = 0.0f; ctl_ = 0;
        rng_ = 0x1234567u;
    }

    void set(const Settings& s) { s_ = s; }

    // Observation for tests / displays (audio thread values, read from tests only).
    int triggerCount() const { return trigCount_; }
    int ringLength() const { return ringLen_; }
    bool hasLoop() const { return hasLoop_; }
    int fadeSamples() const { return fade_; }
    int xfadeSamples() const { return xfade_; }
    double fs() const { return fs_; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        for (int k = 0; k < 2; ++k) { buf_[k].tend(); rec_[k].tend(); }
        modeAndLength();
        const Settings& s = s_;
        // --- record key edges ---
        if (s.rec != lastRec_) { onRecEdge(s.rec); lastRec_ = s.rec; }
        if (s.tap) onTap();
        if (!std::isfinite(s.level) || !std::isfinite(s.mix)) { std::memcpy(outL, inL, sizeof(float) * (size_t)n); std::memcpy(outR, inR, sizeof(float) * (size_t)n); return; }

        const float tgtMix = clampf(s.mix, 0.0f, 1.0f);
        const float cm = tgtMix <= 0.0f ? 1.0f : std::cos(tgtMix * kPi * 0.5f);
        const float sm = tgtMix <= 0.0f ? 0.0f : std::sin(tgtMix * kPi * 0.5f);
        const float tgtDry = cm * levelGain(s.level), tgtWet = sm * 0.85f * levelGain(s.level);   // 0.85: an echo of a steady sound adds coherently; keeps Init within 1 dB of bypass
        if (gMix_ < 0.0f) { gMix_ = tgtDry; gLevel_ = tgtWet; }
        const float dDry = (tgtDry - gMix_) / (float)n, dWet = (tgtWet - gLevel_) / (float)n;
        const float engTarget = s.engage ? 1.0f : 0.0f;
        const float engStep = 1.0f / (0.010f * (float)fs_);

        for (int i = 0; i < n; ++i)
        {
            if ((ctl_++ & 31) == 0) control();
            const float xl = inL[i], xr = inR[i];

            // input envelope (trigger)
            const float a = 0.5f * (std::fabs(xl) + std::fabs(xr));
            env_ += (a > env_ ? 0.4f : envRel_) * (a - env_);
            ++sinceTrig_; ++sinceJump_;
            if (trigOn_)
            {
                if (armed_ && env_ > trigThr_ && sinceTrig_ > (int)(0.04 * fs_)) { fireTrigger(); armed_ = false; }
                else if (!armed_ && env_ < trigThr_) armed_ = true;       // the manual: no new trigger while the input stays above the threshold
            }

            // --- heads ---
            float wl = 0.0f, wr = 0.0f;
            readHeads(wl, wr);

            // --- bends on the read (inert unless Bend is up) ---
            if (s.bend) bendSample(wl, wr);

            // --- write head ---
            writeSample(xl, xr, wl, wr);

            gMix_ += dDry; gLevel_ += dWet;
            const float pl = xl * gMix_ + wl * gLevel_, pr = xr * gMix_ + wr * gLevel_;
            if (engAmt_ < engTarget) engAmt_ = std::min(engTarget, engAmt_ + engStep);
            else if (engAmt_ > engTarget) engAmt_ = std::max(engTarget, engAmt_ - engStep);
            outL[i] = xl + engAmt_ * (pl - xl);
            outR[i] = xr + engAmt_ * (pr - xr);
        }
        gMix_ = tgtDry; gLevel_ = tgtWet;
        // keep the output finite whatever happened inside
        for (int i = 0; i < n; ++i)
        {
            if (!std::isfinite(outL[i])) outL[i] = 0.0f;
            if (!std::isfinite(outR[i])) outR[i] = 0.0f;
        }
    }

private:
    struct Voice
    {
        double pos = 0.0;
        float g = 0.0f, gt = 0.0f, step = 0.01f;
    };

    // ---------------------------------------------------------------------------------------------------------------
    uint32_t rnd() { rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5; return rng_; }
    float rnd01() { return (float)(rnd() >> 8) * (1.0f / 16777216.0f); }

    void clearBuffer()
    {
        buf_[0].clear();
        buf_[1].clear();
    }

    int ringFor(int mode, bool transcend) const
    {
        if (mode == 0)
        {
            int l = (int)(lenBSeconds(s_.k2, s_.bpm) * fs_);
            if (s_.transcend && loopLen_ > 0) l = std::min(l, loopLen_);   // the manual: a loop from Mode 2 / 3 caps LEN B
            return clampLen(l);
        }
        const double sec = mode == 1 ? (transcend ? 8.0 : 4.0) : 8.0;
        return clampLen((int)(sec * fs_));
    }
    int clampLen(int len) const { return std::max(256, std::min(maxLen_, len)); }

    // A change of mode (without Transcend) or of LEN B in Mode 1 (without Transcend) clears the buffer, as the pedal does.
    void modeAndLength()
    {
        const Settings& s = s_;
        const int key = s.mode == 0 ? stepB(s.k2) + (s.bpm > 0.0 ? 100 + (int)std::lround(s.bpm * 4.0) * 1000 : 0) : 0;
        const bool modeChanged = s.mode != mode_;
        const bool lenChanged = s.mode == 0 && key != lenKey_;
        if (!modeChanged && !lenChanged && !(s.autoCap != autoPrev_)) { if (s.transcend != transPrev_) { transPrev_ = s.transcend; if (s.mode == 1 && s.autoCap) applyRing(ringFor(1, s.transcend), false); } return; }
        const bool autoChanged = s.autoCap != autoPrev_;
        autoPrev_ = s.autoCap; transPrev_ = s.transcend;
        const bool keep = s.transcend && !autoChanged;
        mode_ = s.mode; lenKey_ = key;
        if (!keep) { clearBuffer(); hasLoop_ = false; recording_ = false; wr_ = 0; loopLen_ = 0; }
        recSide_ = false; pendingSwap_ = false;
        if (s.mode == 0 || s.autoCap)
        {
            applyRing(ringFor(s.mode, s.transcend), true);
            hasLoop_ = true;
        }
        else
        {
            if (!keep) ringLen_ = 0; else applyRing(std::max(ringLen_, 256), false);
        }
        for (auto& v : v_) { v.g = 0.0f; v.gt = 0.0f; }
        placeHeads();
        control();                                    // targets now, and start the heads at their speed (no glide)
        for (int i = 0; i < 3; ++i) spd_[i] = tgtSpd_[i];
    }

    void applyRing(int len, bool /*fresh*/)
    {
        ringLen_ = clampLen(len);
        if (wr_ >= ringLen_) wr_ %= ringLen_;
        for (auto& v : v_) { if (v.pos >= ringLen_) v.pos = std::fmod(v.pos, (double)ringLen_); }
    }

    // Start positions for the heads of the current mode.
    void placeHeads()
    {
        const int len = std::max(1, ringLen_);
        if (mode_ == 0)
        {
            v_[0].pos = wrapPos((double)wr_ - 0.5 * len, len); v_[0].g = 1.0f; v_[0].gt = 1.0f; cur_ = 0;
            v_[1].g = v_[1].gt = 0.0f;
        }
        else if (mode_ == 1)
        {
            v_[0].pos = 0.0; v_[0].g = 0.0f; v_[0].gt = 1.0f; v_[0].step = 1.0f / (float)xfade_; cur_ = 0;
            v_[1].g = v_[1].gt = 0.0f;
            sliceLeft_ = 0;
        }
        else
        {
            for (int i = 0; i < 3; ++i) { v_[i].pos = 0.0; v_[i].g = 0.0f; v_[i].gt = 1.0f; v_[i].step = 1.0f / (float)xfade_; }
            seqLeft_ = 0;
        }
    }

    static double wrapPos(double p, int len)
    {
        const double L = (double)len;
        while (p < 0.0) p += L;
        while (p >= L) p -= L;
        return p;
    }

    void onRecEdge(bool on)
    {
        if (mode_ == 0 || s_.autoCap) return;      // Mode 1 and Auto: RECORD only freezes the write head
        if (on)
        {
            recording_ = true; recCount_ = 0; wr_ = 0;
            layering_ = (mode_ == 2 && hasLoop_);     // Mode 3 layers over an existing loop, Mode 2 replaces it
            freshRec_ = !layering_;
            // Mode 2 without Transcend records the new sample on the side while the old one keeps playing (the manual);
            // with Transcend it records over the playing loop in the one buffer.
            recSide_ = freshRec_ && mode_ == 1 && !s_.transcend;
            pendingSwap_ = false;
        }
        else if (recording_)
        {
            recording_ = false;
            if (freshRec_)
            {
                if (recCount_ >= (int)(0.05 * fs_))
                {
                    const int newLen = clampLen(std::min(recCount_, recCap()));
                    loopLen_ = newLen;
                    if (recSide_)
                    {   // fade the heads out, then swap the buffers and start the new loop (see readHeads)
                        pendingLen_ = newLen; pendingSwap_ = true;
                        for (auto& v : v_) { v.gt = 0.0f; v.step = 1.0f / (float)xfade_; }
                    }
                    else
                    {
                        ringLen_ = newLen;
                        hasLoop_ = true;
                        for (auto& v : v_) { if (v.pos >= ringLen_) v.pos = 0.0; }
                        if (mode_ == 1) sliceLeft_ = 0;
                    }
                }
                else if (!hasLoop_) ringLen_ = 0;
            }
            layering_ = false; freshRec_ = false; recSide_ = false;
        }
    }

    int recCap() const { return (mode_ == 1 && !s_.transcend) ? std::min(maxLen_, (int)(4.0 * fs_)) : maxLen_; }

    void onTap()
    {
        if (mode_ == 0) { fireTrigger(); return; }
        if (s_.autoCap) clearBuffer();
        else { hasLoop_ = false; recording_ = false; pendingSwap_ = false; recSide_ = false; clearBuffer(); ringLen_ = 0; loopLen_ = 0; }
        for (auto& v : v_) { v.g = 0.0f; v.gt = 0.0f; }
        if (!s_.autoCap) return;
        placeHeads();
    }

    void fireTrigger()
    {
        ++trigCount_; sinceTrig_ = 0;
        if (mode_ != 0 || ringLen_ <= 0 || sinceJump_ < xfade_) return;     // a crossfade in progress finishes first
        sinceJump_ = 0;
        const int o = cur_ ^ 1;
        v_[o].pos = wrapPos(v_[cur_].pos + (double)clampf(s_.jump, 0.0f, 1.0f) * ringLen_, ringLen_);
        v_[o].g = 0.0f; v_[o].gt = 1.0f; v_[o].step = 1.0f / (float)xfade_;
        v_[cur_].gt = 0.0f; v_[cur_].step = 1.0f / (float)xfade_;
        cur_ = o;
    }

    // Control rate: every 32 samples.
    void control()
    {
        const Settings& s = s_;
        const float dt = 32.0f / (float)fs_;
        envRel_ = 1.0f - std::exp(-1.0f / (0.05f * (float)fs_));
        trigOn_ = s.mode == 0 && s.trigSens < 0.995f;
        trigThr_ = trigThreshold(s.trigSens);
        // filter in the feedback loop
        if (s.filter >= 0.995f) lpA_ = 1.0f;
        else lpA_ = 1.0f - std::exp(-2.0f * kPi * std::min(filterHz(s.filter), 0.45f * (float)fs_) / (float)fs_);
        // LFO on DIR 1 (Mode 1)
        lfoPh_ += lfoHz(s.lfoRate) * dt; if (lfoPh_ >= 1.0f) lfoPh_ -= 1.0f;
        lfoMod_ = s.lfoDepth <= 0.005f ? 1.0f : std::exp2(0.5f * s.lfoDepth * std::sin(2.0f * kPi * lfoPh_));
        // head speeds
        const float k[3] = { s.dir1, s.k2, s.k3 };
        float skew = 1.0f;
        if (s.bend && s.bSkew > 0.0f)
        {
            driftPh_ += 0.31f * dt; if (driftPh_ >= 1.0f) driftPh_ -= 1.0f;
            driftV_ += 0.02f * (rnd01() - 0.5f);
            driftV_ = clampf(driftV_, -1.0f, 1.0f);
            skew = 1.0f + s.bSkew * (0.05f + 0.06f * std::sin(2.0f * kPi * driftPh_) + 0.05f * driftV_);
        }
        for (int i = 0; i < 3; ++i)
        {
            float r = (s.mode == 2 || i == 0) ? dirRate(k[i], s.quant) : 1.0f;
            if (s.mode == 2) r *= std::exp2(seqOff_[i] / 12.0f);
            if (i == 0 && s.mode == 0) r *= lfoMod_;
            tgtSpd_[i] = r * skew;
        }
        // Mode 2: slice timer
        if (s.mode == 1 && hasLoop_ && ringLen_ > 0)
        {
            sliceLen_ = std::max(xfade_ * 2, (int)(lenSSeconds(s.k2, s.bpm) * fs_));
            sliceLen_ = std::min(sliceLen_, ringLen_ * 2);
        }
        // Mode 3: step sequencer
        if (s.mode == 2 && seqHeadsOf(s.seqHeads) > 0)
        {
            seqLeft_ -= 32;
            if (seqLeft_ <= 0)
            {
                const double period = s.bpm > 0.0 ? seqBeats(s.seqTempo) * 60.0 / s.bpm : 1.0 / (double)seqHz(s.seqTempo);
                seqLeft_ += std::max(64, (int)(period * fs_));
                const int nh = seqHeadsOf(s.seqHeads);
                for (int h = 0; h < 3; ++h)
                {
                    if (h >= 3 - nh) seqOff_[h] = quantSemis((rnd01() * 2.0f - 1.0f) * 12.0f * clampf(s.seqVar, 0.0f, 1.0f), std::max(0, s.quant));
                    else seqOff_[h] = 0.0f;
                }
            }
        }
        else { for (int h = 0; h < 3; ++h) seqOff_[h] = 0.0f; seqLeft_ = 0; }
        // bends at control rate
        if (s.bend)
        {
            if (dropLeft_ > 0) { dropLeft_ -= 32; if (dropLeft_ <= 0) dropTarget_ = 1.0f; }
            else if (s.bDrop > 0.0f && rnd01() < 0.02f * s.bDrop) { dropLeft_ = (int)((0.005f + 0.06f * rnd01()) * (float)fs_); dropTarget_ = 0.0f; }
            ratPh_ += (9.0f + 4.0f * rnd01()) * dt; if (ratPh_ >= 1.0f) ratPh_ -= 1.0f;
            ratTarget_ = 1.0f - s.bRattle * (0.5f + 0.5f * std::sin(2.0f * kPi * ratPh_)) * (0.6f + 0.4f * rnd01());
        }
    }

    // Read every head for this sample; adds its (windowed) output into wl / wr.
    void readHeads(float& wl, float& wr)
    {
        const Settings& s = s_;
        if (pendingSwap_)
        {
            if (v_[0].g <= 0.0f && v_[1].g <= 0.0f && v_[2].g <= 0.0f)
            {
                std::swap(buf_[0], rec_[0]); std::swap(buf_[1], rec_[1]);
                ringLen_ = pendingLen_; hasLoop_ = true; pendingSwap_ = false;
                placeHeads();
            }
        }
        const int len = ringLen_;
        if (len < 256) return;
        const bool seamBarrier = (mode_ != 0) && !s.autoCap;      // a recorded loop: its seam is the barrier
        const double bar = seamBarrier ? 0.0 : (double)wr_;
        const float gq = (s.bend && s.bBeads > 0.0f) ? std::max(1.0f, s.bBeads * 0.03f * (float)fs_) : 0.0f;
        int nh = 1;
        if (mode_ == 2) nh = std::max(1, std::min(3, s.heads));
        else if (mode_ == 1) nh = 2;
        else nh = 2;
        // smooth the speeds
        for (int i = 0; i < 3; ++i) spd_[i] += speedCoef_ * (tgtSpd_[i] - spd_[i]);
        if (mode_ == 1) sliceTick();
        const float norm = mode_ == 2 ? 1.0f / std::sqrt((float)nh) : 1.0f;
        for (int h = 0; h < (mode_ == 2 ? nh : 2); ++h)
        {
            if (mode_ == 2 && false) {}
            Voice& v = v_[h];
            if (v.g <= 0.0f && v.gt <= 0.0f) continue;
            if (mode_ != 0 && !hasLoop_) { v.g = v.gt; continue; }
            double rp = v.pos;
            if (gq > 0.0f) rp = std::floor(rp / gq) * gq;
            double dist = std::fabs(rp - bar);
            dist = std::min(dist, (double)len - dist);
            float win = 1.0f;
            if (dist < (double)fade_) { const float t = (float)(dist / (double)fade_); win = t * t * (3.0f - 2.0f * t); }
            const float sp = spd_[mode_ == 2 ? h : 0];
            const float gate = std::min(1.0f, std::fabs(sp) * 8.0f);
            const float vol = mode_ == 2 ? clampf(s.vol[h], 0.0f, 1.0f) * norm : 1.0f;
            const float sg = v.g * v.g * (3.0f - 2.0f * v.g);      // smoothstep: no slope kink where a crossfade ends
            const float gain = sg * win * gate * vol;
            if (gain > 0.0f)
            {
                const float* cl = buf_[0].clean();
                const float* cr = buf_[1].clean();
                if (cl != nullptr && cr != nullptr) { wl += gain * readCubic(cl, len, rp); wr += gain * readCubic(cr, len, rp); }
                else { wl += gain * readCubic(buf_[0], len, rp); wr += gain * readCubic(buf_[1], len, rp); }      // just after a preset pick
            }
            // advance
            v.pos += (double)sp;
            if (v.pos >= (double)len) v.pos -= (double)len;
            else if (v.pos < 0.0) v.pos += (double)len;
            if (v.g < v.gt) v.g = std::min(v.gt, v.g + v.step);
            else if (v.g > v.gt) v.g = std::max(v.gt, v.g - v.step);
        }
    }

    // Mode 2: start a new slice when the current one has played its length.
    void sliceTick()
    {
        if (!hasLoop_ || ringLen_ < 256 || pendingSwap_) return;
        if (sliceLeft_ > 0) { --sliceLeft_; return; }
        sliceLeft_ = std::max(xfade_ * 2, sliceLen_);
        const int o = cur_ ^ 1;
        const float rand = clampf(s_.k3, 0.0f, 1.0f);
        const double start = (double)rand * rnd01() * (double)ringLen_ * 0.98;
        v_[o].pos = wrapPos(start, ringLen_);
        v_[o].g = 0.0f; v_[o].gt = 1.0f; v_[o].step = 1.0f / (float)std::min(xfade_, sliceLeft_ / 3 + 1);
        v_[cur_].gt = 0.0f; v_[cur_].step = v_[o].step;
        cur_ = o;
    }

    template <class Buffer>      // a plain pointer or a gc::Memory
    static inline float readCubic(const Buffer& b, int len, double pos)
    {
        int i1 = (int)pos;
        const float f = (float)(pos - (double)i1);
        if (i1 >= len) i1 -= len;
        int i0 = i1 - 1; if (i0 < 0) i0 += len;
        int i2 = i1 + 1; if (i2 >= len) i2 -= len;
        int i3 = i2 + 1; if (i3 >= len) i3 -= len;
        const float y0 = b[i0], y1 = b[i1], y2 = b[i2], y3 = b[i3];
        const float c0 = y1, c1 = 0.5f * (y2 - y0);
        const float c2 = y0 - 2.5f * y1 + 2.0f * y2 - 0.5f * y3;
        const float c3 = 0.5f * (y3 - y0) + 1.5f * (y1 - y2);
        return ((c3 * f + c2) * f + c1) * f + c0;
    }

    static inline int16_t toI16(float x) { return (int16_t)std::lround(clampf(x, -1.0f, 1.0f) * 32767.0f); }

    void bendSample(float& wl, float& wr)
    {
        const Settings& s = s_;
        // clock: a slower memory clock holds each sample for 2 or 4 ticks
        if (s.bClock > 0)
        {
            const int hold = s.bClock == 1 ? 2 : 4;
            if (holdN_ <= 0) { holdL_ = wl; holdR_ = wr; holdN_ = hold; }
            --holdN_; wl = holdL_; wr = holdR_;
        }
        // latch: the low bits of the word stuck on
        if (s.bLatch > 0.0f)
        {
            const int bit = 13 - (int)(s.bLatch * 11.0f);           // 13 .. 2
            const int mask = (1 << bit) | ((1 << (bit)) - 1) * 0;   // one stuck-high bit
            wl = (float)(int16_t)(toI16(wl) | mask) * (1.0f / 32767.0f);
            wr = (float)(int16_t)(toI16(wr) | mask) * (1.0f / 32767.0f);
        }
        // carry: the adder overflows and wraps
        if (s.bCarry > 0.0f)
        {
            const float g = 1.0f + 3.0f * s.bCarry;
            wl = wrap1(wl * g) / (0.6f + 0.4f * g); wr = wrap1(wr * g) / (0.6f + 0.4f * g);
        }
        // dropout and rattle
        dropG_ += 0.02f * (dropTarget_ - dropG_);
        ratG_ += 0.01f * (ratTarget_ - ratG_);
        const float g = (s.bDrop > 0.0f ? dropG_ : 1.0f) * (s.bRattle > 0.0f ? ratG_ : 1.0f);
        wl *= g; wr *= g;
    }
    static float wrap1(float x) { return x - 2.0f * std::floor((x + 1.0f) * 0.5f); }

    // The write head: input (+ feedback in Mode 1), on the way into the ring.
    void writeSample(float xl, float xr, float wl, float wr_wet)
    {
        const Settings& s = s_;
        const int len = ringLen_;
        const bool frozen = s.rec && (mode_ == 0 || s.autoCap);
        if (mode_ != 0 && !s.autoCap)
        {
            if (!recording_) return;
            gc::Memory<float>* tb = recSide_ ? rec_ : buf_;
            if (layering_)
            {
                const int lw = recSide_ ? recCap() : len;
                if (lw < 256) return;
                const int pos = wr_ % lw;
                tb[0].put((size_t)pos, softLimit(tb[0][(size_t)pos] + xl));
                tb[1].put((size_t)pos, softLimit(tb[1][(size_t)pos] + xr));
                wr_ = pos + 1; if (wr_ >= lw) wr_ = 0;
                return;
            }
            const int cap = recCap();
            if (wr_ >= cap)
            {   // past the maximum: wrap and layer over the start, as the pedal does
                recCount_ = cap; wr_ = 0; layering_ = true; freshRec_ = true;
                if (!recSide_) { ringLen_ = clampLen(cap); hasLoop_ = true; }
                return;
            }
            tb[0].put((size_t)wr_, xl); tb[1].put((size_t)wr_, xr);
            ++wr_; ++recCount_;
            return;
        }
        if (len < 256) return;
        // Mode 1 and Auto: a ring
        if (!frozen)
        {
            float fl = 0.0f, fr = 0.0f;
            if (mode_ == 0)
            {
                const float f = fbkOf(s.k3);
                if (f > 0.0f)
                {
                    lpState_[0] += lpA_ * (wl - lpState_[0]); lpState_[1] += lpA_ * (wr_wet - lpState_[1]);
                    // one-pole DC blockers on the feedback
                    const float yl = lpState_[0] - dcX_[0] + dcR_ * dcY_[0]; dcX_[0] = lpState_[0]; dcY_[0] = yl;
                    const float yr = lpState_[1] - dcX_[1] + dcR_ * dcY_[1]; dcX_[1] = lpState_[1]; dcY_[1] = yr;
                    fl = f * yl; fr = f * yr;
                }
            }
            buf_[0].put((size_t)wr_, softLimit(xl + fl));
            buf_[1].put((size_t)wr_, softLimit(xr + fr));
        }
        if (++wr_ >= len) wr_ = 0;
    }

    static float softLimit(float x)
    {
        const float a = std::fabs(x);
        if (a < 0.8f) return x;
        const float y = 0.8f + 0.4f * std::tanh((a - 0.8f) * 2.5f);
        return x < 0.0f ? -y : y;
    }

    // ---------------------------------------------------------------------------------------------------------------
    Settings s_;
    double fs_ = 48000.0;
    int cap_ = 0, maxLen_ = 0, fade_ = 288, xfade_ = 384;
    gc::Memory<float> buf_[2], rec_[2];     // empty without a wipe: a preset pick stays cheap
    int pendingLen_ = 0, loopLen_ = 0;
    int wr_ = 0, ringLen_ = 0, recCount_ = 0, lenKey_ = -1, mode_ = -1, cur_ = 0;
    bool hasLoop_ = false, recording_ = false, layering_ = false, freshRec_ = false, recSide_ = false, pendingSwap_ = false, lastRec_ = false, autoPrev_ = true, transPrev_ = false;
    Voice v_[3];
    float spd_[3] = {}, tgtSpd_[3] = {}, seqOff_[3] = {};
    float speedCoef_ = 0.01f, dcR_ = 0.999f;
    float lpA_ = 1.0f, lpState_[2] = {}, dcX_[2] = {}, dcY_[2] = {};
    float env_ = 0.0f, envRel_ = 0.001f, trigThr_ = 1.0f;
    bool trigOn_ = false, armed_ = true;
    int sinceTrig_ = 1 << 20, sinceJump_ = 1 << 20, trigCount_ = 0;
    int sliceLeft_ = 0, sliceLen_ = 48000, seqLeft_ = 0;
    float lfoPh_ = 0.0f, lfoMod_ = 1.0f;
    float engAmt_ = 1.0f, gMix_ = -1.0f, gLevel_ = -1.0f;
    float holdL_ = 0, holdR_ = 0; int holdN_ = 0;
    int dropLeft_ = 0; float dropG_ = 1.0f, dropTarget_ = 1.0f, ratPh_ = 0.0f, ratTarget_ = 1.0f, ratG_ = 1.0f;
    float driftPh_ = 0.0f, driftV_ = 0.0f;
    uint32_t rng_ = 0x1234567u;
    uint32_t ctl_ = 0;
};

}  // namespace tl
