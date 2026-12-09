// tally_params.h - Tallyz parameter list (index order is FROZEN once released: append only).
//
// SPDX-License-Identifier: MIT
//
// Knobs are normalised 0..1 floats; the plugin turns them into times, speeds and amounts (see tally_engine.h).
// The real pedal has no MIDI CC chart, so there is no CC map.

#pragma once

namespace tl {

enum P
{
    kLevel,                                   // ours: output level (parameter 0 is nudged by the host on load; 0.5 = unity)
    // --- the pedal's face, strip by strip ---
    kMix, kDir1, kKnob2, kKnob3,              // strip 1: MIX, DIR 1, LEN B / LEN S / DIR 2, FBK / RAND / DIR 3
    kMode, kQuant, kRec, kEngage,             // strip 2: M switch, Q (quantizer), soft footswitch (RECORD / HOLD), bypass footswitch
    kTap,                                     // the soft footswitch's tap (any touch fires it)
    // --- the secondary layers (the pedal's Q-switch holds), HIDDEN page ---
    kTrigSens, kJump, kLfoRate, kLfoDepth,    // Q up in Mode 1 / Q down in Mode 1
    kFilter, kSeqTempo, kSeqVar, kSeqHeads,   // Q down (Mode 1 filter) / Q up (Mode 3 step sequencer)
    kVol1, kVol2, kVol3, kHeads,              // Q down in Mode 3 (head volumes) and the E switch's head count
    // --- ours (outboard) ---
    kTranscend, kCapture, kSync,
    // --- BENT page (circuit bends on the memory board), all inert while Bend is down ---
    kBBeads, kBCarry, kBSkew, kBLatch, kBDrop, kBRattle, kBClock, kBend,
    kNumParams
};

}  // namespace tl
