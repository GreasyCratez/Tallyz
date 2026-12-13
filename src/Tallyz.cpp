// Tallyz.cpp - Tallyz: a live sampler / looper insert effect for standalone MPCs, modelled on the Count to 5 pedal.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/tally_engine.h, the parameter list in src/tally_params.h, the defaults / settings map / factory
// programs in src/tally_map.h (all shared with the tests). This file feeds the engine, follows the MPC tempo, and
// formats the values for the screen.
//
// Threads (the MoodRing 0.1.3 way): Tallyz never calls the host (the one exception: after a preset pick, see gc_preset_report.h), never writes its own parameters and starts no
// threads. Footswitches are plain latching parameters; TAP acts on any change of its parameter. prepare() / reset()
// can arrive on the UI thread while process() runs (host contract), so they only raise a flag and the engine is
// reset at the start of the next block, on the audio thread. The engine's 6 MB of buffers are allocated once, in the
// constructor.
//
// MIDI: the MPC gives effects no MIDI and the pedal has no CC chart, so there is no MIDI code.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "tally_engine.h"
#include "tally_map.h"
#include "tally_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace tl;

class Tallyz : public mpc::Plugin
{
public:
    Tallyz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 1.0f, kDef[idx], "", 3)); };
        auto tri = [&](const char* id, const char* name, std::vector<std::string> c, int idx) { addParam(choiceParam(id, name, std::move(c), (int)kDef[idx])); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        knob("level", "Level", kLevel);
        // pedal face
        knob("mix", "Mix", kMix);
        knob("dir1", "Dir 1", kDir1);
        knob("knob2", "Len / Dir 2", kKnob2);
        knob("knob3", "Fbk / Rand / Dir 3", kKnob3);
        tri("mode", "Mode", { "1 Delay", "2 Slicer", "3 Looper" }, kMode);
        tri("quant", "Quantize", { "None", "Chromatic", "Whole tone", "Dim triad", "Aug triad", "Fifths" }, kQuant);
        sw("rec", "Record", kRec);
        sw("engage", "Engage", kEngage);
        sw("tap", "Tap", kTap);
        // secondary layers
        knob("trig", "Trig Sens", kTrigSens);
        knob("jump", "Jump", kJump);
        knob("lforate", "LFO Rate", kLfoRate);
        knob("lfodepth", "LFO Depth", kLfoDepth);
        knob("filter", "Filter", kFilter);
        knob("seqtempo", "Seq Tempo", kSeqTempo);
        knob("seqvar", "Seq Var", kSeqVar);
        knob("seqheads", "Seq Heads", kSeqHeads);
        knob("vol1", "Head 1", kVol1);
        knob("vol2", "Head 2", kVol2);
        knob("vol3", "Head 3", kVol3);
        tri("heads", "Heads", { "1 Head", "2 Heads", "3 Heads" }, kHeads);
        // ours
        sw("transcend", "Transcend", kTranscend);
        tri("capture", "Capture", { "Foot", "Auto" }, kCapture);
        tri("sync", "Sync", { "Free", "MPC" }, kSync);
        // BENT page: circuit bends on the memory board. Plugin-only; inert while Bend is down.
        knob("b_beads", "Beads", kBBeads);       // a bead stuck on the wire: the read position lands on stair steps
        knob("b_carry", "Carry", kBCarry);       // the adder's carry overflows: the sample wraps round
        knob("b_skew", "Skew", kBSkew);          // finger on the clock: the read clock drifts off the write clock
        knob("b_latch", "Latch", kBLatch);       // a data line stuck high
        knob("b_drop", "Dropout", kBDrop);       // a cold joint: the memory drops out now and then
        knob("b_rattle", "Rattle", kBRattle);    // a loose bead rattles the output level
        tri("b_clock", "Clock", { "Full", "Half", "Quarter" }, kBClock);   // memory clock divider
        addParam(boolParam("b_bend", "Bend", false));                      // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Tallyz: parameter count mismatch");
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
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel))
        {
            engine_.reset();
            lastTap_ = getNormalised(kTap);
        }
        const int n = ctx.numFrames;
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = get(i);
        Settings s = toSettings(v);
        double bpm = 0.0;
        if (getInt(kSync) == 1 && ctx.transport.playing && ctx.transport.tempoValid) bpm = std::clamp(ctx.transport.bpm, 20.0, 400.0);
        s.bpm = bpm;
        lastBpm_.store((float)bpm, std::memory_order_relaxed);
        const float t = getNormalised(kTap);
        s.tap = t != lastTap_;
        lastTap_ = t;
        engine_.set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        auto secs = [&](double t) {
            if (t < 1.0) std::snprintf(buf, sizeof buf, "%.0f ms", t * 1000.0);
            else std::snprintf(buf, sizeof buf, "%.2f s", t);
            return std::string(buf);
        };
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x * 100.0f)); return std::string(buf); };
        const int mode = getInt(kMode);
        const int quant = getInt(kQuant);
        const double bpm = lastBpm_.load(std::memory_order_relaxed);
        auto dirText = [&](float k) {
            const float r = dirRate(k, quant);
            if (r == 0.0f) return std::string("Stop");
            const float semis = 12.0f * std::log2(std::fabs(r));
            std::snprintf(buf, sizeof buf, "%s %+.1f st", r < 0 ? "Rev" : "Fwd", (double)semis);
            return std::string(buf);
        };
        switch (index)
        {
            case kLevel:
            {
                const float g = levelGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kMix: out = pct(v); return true;
            case kDir1: out = dirText(v); return true;
            case kKnob2:
                if (mode == 0) { out = secs(lenBSeconds(v, bpm)); return true; }
                if (mode == 1) { out = secs(lenSSeconds(v, bpm)); return true; }
                out = dirText(v); return true;
            case kKnob3:
                if (mode == 0) { out = pct(fbkOf(v) / 0.97f); return true; }
                if (mode == 1) { out = v < 0.01f ? "Start" : pct(v); return true; }
                out = dirText(v); return true;
            case kTrigSens:
                if (v >= 0.995f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%.0f dB", 20.0 * std::log10((double)trigThreshold(v)));
                out = buf; return true;
            case kJump: out = pct(v); return true;
            case kLfoRate: std::snprintf(buf, sizeof buf, "%.2f Hz", (double)lfoHz(v)); out = buf; return true;
            case kLfoDepth: out = v <= 0.005f ? "Off" : pct(v); return true;
            case kFilter:
                if (v >= 0.995f) { out = "Open"; return true; }
                std::snprintf(buf, sizeof buf, "%.0f Hz", (double)filterHz(v)); out = buf; return true;
            case kSeqTempo:
                if (bpm > 0.0) { static const char* nm[4] = { "1/4", "1/8", "1/16", "1/32" }; out = nm[std::min(3, (int)(std::min(v, 0.9999f) * 4.0f))]; return true; }
                std::snprintf(buf, sizeof buf, "%.2f Hz", (double)seqHz(v)); out = buf; return true;
            case kSeqVar:
                std::snprintf(buf, sizeof buf, "%.1f st", 24.0 * (double)v); out = buf; return true;
            case kSeqHeads:
            {
                static const char* nm[4] = { "Off", "Head 3", "Heads 2-3", "All" };
                out = nm[seqHeadsOf(v)]; return true;
            }
            case kVol1: case kVol2: case kVol3: out = pct(v); return true;
            case kBBeads: case kBCarry: case kBSkew: case kBLatch: case kBDrop: case kBRattle:
                out = v <= 0.005f ? "Off" : pct(v); return true;
            case kTap: out = ""; return true;
            default: break;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Tallyz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('T', 'l', 'y', 'z');   // == "uid" in plugin.json
        i.version = 1040;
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
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    tl::Engine engine_;
    double fs_ = 48000.0;
    float lastTap_ = 0.0f;
    std::atomic<float> lastBpm_{ 0.0f };
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Tallyz)
