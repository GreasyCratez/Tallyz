// tally_map.h - defaults, plain values -> engine Settings, and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and the tests, so the tests render exactly the programs the user gets.

#pragma once

#include "tally_engine.h"
#include "tally_params.h"

#include <algorithm>
#include <cmath>
#include <initializer_list>

namespace tl {

// Plain defaults in parameter order. Knobs 0..1, choices = index, switches 0/1.
constexpr float kDef[kNumParams] = {
    0.5f,                                  // Level (unity)
    0.35f, 0.75f, 0.6f, 0.25f,             // Mix, Dir 1 (normal speed forward), Knob 2 (LEN B step 6 = 1 s), Knob 3 (FBK 25 %)
    0, 0, 0, 1,                            // Mode 1, Quantize none, Rec off, Engage on
    0,                                     // Tap
    1.0f, 0.5f, 0.3f, 0.0f,                // Trig Sens (off), Jump, LFO Rate, LFO Depth (off)
    1.0f, 0.5f, 0.5f, 0.0f,                // Filter (open), Seq Tempo, Seq Var, Seq Heads (off)
    1.0f, 1.0f, 1.0f, 2,                   // Vol 1-3, Heads (index 2 = all three)
    0, 1, 1,                               // Transcend off, Capture Auto, Sync MPC
    0, 0, 0, 0, 0, 0, 0, 0,                // BENT
};

inline Settings toSettings(const float* v)
{
    Settings s;
    s.level = v[kLevel]; s.mix = v[kMix];
    s.mode = std::clamp((int)std::lround(v[kMode]), 0, 2);
    s.dir1 = v[kDir1]; s.k2 = v[kKnob2]; s.k3 = v[kKnob3];
    s.quant = std::clamp((int)std::lround(v[kQuant]), 0, 5);
    s.rec = v[kRec] >= 0.5f; s.engage = v[kEngage] >= 0.5f;
    s.trigSens = v[kTrigSens]; s.jump = v[kJump]; s.lfoRate = v[kLfoRate]; s.lfoDepth = v[kLfoDepth];
    s.filter = v[kFilter]; s.seqTempo = v[kSeqTempo]; s.seqVar = v[kSeqVar]; s.seqHeads = v[kSeqHeads];
    s.vol[0] = v[kVol1]; s.vol[1] = v[kVol2]; s.vol[2] = v[kVol3];
    s.heads = std::clamp((int)std::lround(v[kHeads]), 0, 2) + 1;
    s.transcend = v[kTranscend] >= 0.5f; s.autoCap = v[kCapture] >= 0.5f;
    s.bend = v[kBend] >= 0.5f;
    s.bBeads = v[kBBeads]; s.bCarry = v[kBCarry]; s.bSkew = v[kBSkew]; s.bLatch = v[kBLatch]; s.bDrop = v[kBDrop]; s.bRattle = v[kBRattle];
    s.bClock = std::clamp((int)std::lround(v[kBClock]), 0, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Factory programs, each built around a different part of the pedal. Program 0 is Init: engaged, Mode 1, Auto capture,
// nothing held, no footswitch needed. The last five carry bends.
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Slow Count", { { kKnob2, 0.78f }, { kKnob3, 0.45f }, { kMix, 0.45f } } },
        { "Octave Up Echo", { { kDir1, 1.0f }, { kQuant, 1 }, { kKnob2, 0.5f }, { kKnob3, 0.35f }, { kMix, 0.45f } } },
        { "Octave Down Tail", { { kDir1, 0.51f }, { kQuant, 1 }, { kKnob2, 0.7f }, { kKnob3, 0.5f }, { kMix, 0.5f } } },
        { "Backwards Room", { { kDir1, 0.25f }, { kKnob2, 0.65f }, { kKnob3, 0.4f }, { kMix, 0.5f } } },
        { "Fifths Cascade", { { kDir1, 0.9f }, { kQuant, 5 }, { kKnob2, 0.6f }, { kKnob3, 0.62f }, { kMix, 0.5f } } },
        { "Wobble Loop", { { kLfoDepth, 0.5f }, { kLfoRate, 0.35f }, { kKnob2, 0.6f }, { kKnob3, 0.55f }, { kMix, 0.5f } } },
        { "Dark Repeater", { { kFilter, 0.35f }, { kKnob2, 0.6f }, { kKnob3, 0.72f }, { kMix, 0.45f } } },
        { "Hit Jumper", { { kTrigSens, 0.35f }, { kJump, 0.33f }, { kKnob2, 0.7f }, { kKnob3, 0.3f }, { kMix, 0.5f } } },
        { "Random Slices", { { kMode, 1 }, { kKnob2, 0.4f }, { kKnob3, 0.9f }, { kMix, 0.55f } } },
        { "Tiny Granules", { { kMode, 1 }, { kKnob2, 0.12f }, { kKnob3, 1.0f }, { kDir1, 0.75f }, { kMix, 0.6f } } },
        { "Three Heads", { { kMode, 2 }, { kDir1, 0.75f }, { kKnob2, 0.896f }, { kKnob3, 0.645f }, { kQuant, 1 }, { kMix, 0.55f } } },
        { "Sequenced Heads", { { kMode, 2 }, { kQuant, 5 }, { kSeqHeads, 1.0f }, { kSeqVar, 0.45f }, { kSeqTempo, 0.3f }, { kMix, 0.55f } } },
        { "Bent: Stuck Beads", { { kBend, 1 }, { kBBeads, 0.55f }, { kKnob2, 0.6f }, { kKnob3, 0.4f }, { kMix, 0.5f } } },
        { "Bent: Overflow", { { kBend, 1 }, { kBCarry, 0.5f }, { kKnob2, 0.55f }, { kKnob3, 0.45f }, { kMix, 0.45f }, { kLevel, 0.47f } } },
        { "Bent: Loose Bead", { { kBend, 1 }, { kBRattle, 0.7f }, { kBDrop, 0.35f }, { kKnob2, 0.7f }, { kKnob3, 0.5f }, { kMix, 0.5f } } },
        { "Bent: Slow Memory", { { kBend, 1 }, { kBClock, 2 }, { kBLatch, 0.3f }, { kKnob2, 0.6f }, { kKnob3, 0.5f }, { kMix, 0.5f } } },
        { "Bent: Skewed Clock", { { kBend, 1 }, { kBSkew, 0.8f }, { kMode, 2 }, { kQuant, 1 }, { kDir1, 0.75f }, { kKnob2, 0.875f }, { kMix, 0.55f } } },
    };
    return p;
}

}  // namespace tl
