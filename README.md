# Tallyz

![Tallyz](docs/screenshots/tallyz.png)

A live sampler and looper effect for Akai MPC standalones, by GreasyCratez. It listens to you, keeps the recent past in an
8-second buffer and plays it back at other speeds: forward, backward, an octave up, a fifth down, in random slices or with
three heads at once. At heart it is a delay whose read head you can drive.

Modelled on the Montreal Assembly Count to 5 pedal (firmware 0.963 manual); numbers and behaviour only. Effect, stereo in /
out (mono-compatible: both channels share every position). Needs MPC OS 3.10.1 or later with External Plugin Support on
(Preferences, Enhancements (Beta)). On the MPC Sample it runs as Knob FX (below). Manufacturer GreasyCratez, uid `Tlyz`.

## Modes and controls

| Control | Mode 1 Delay | Mode 2 Slicer | Mode 3 Looper |
|---|---|---|---|
| DIR 1 | head speed + direction, one octave each way | same | head 1 speed |
| LEN . DIR 2 | LEN B: ring 15.6 ms .. 8 s in ten halvings | LEN S: slice 10 ms .. 4 s | head 2 speed |
| FBK . RAND . DIR 3 | FBK: read back into the buffer | RAND: how far from the start a slice may begin | head 3 speed |
| RECORD | hold: write head stops, the ring loops | Capture Foot: record / play. Auto: freeze | same |
| TAP | the read head jumps ahead | cancels the loop | cancels the loop |

MIX, MODE, QUANTIZE (None, Chromatic, Whole tone, Diminished, Augmented, Fifths and octaves: snaps every speed to musical
steps), ENGAGE (bypass; bit-exact when off). Ours: LEVEL, CAPTURE (Foot: hold RECORD to sample, the pedal's way. Auto: the
buffer is always recording, so Modes 2 and 3 play the last 4 / 8 s), SYNC (lengths and the sequencer follow the MPC tempo),
TRANSCEND (a mode or LEN B change keeps the buffer).

HIDDEN page (the pedal's Q-switch layers, each its own knob): TRIG SENS (a hit makes the head jump), JUMP, LFO RATE / DEPTH on
the speed, FILTER in the feedback, SEQ TEMPO / VAR / HEADS (Mode 3 random step sequencer), HEAD 1-3 volumes, HEADS playing.
Not on the pedal: time stretch (speed changes pitch, as on tape) and the expression input.

## Pages and Q-Links (Key 61)

Three function keys, every bank a vertical column of four read top to bottom.

| Page | Column 1 (Q-Links 13/9/5/1) | Column 2 | Column 3 |
|---|---|---|---|
| PEDAL | Mix, Dir 1, Len / Dir 2, Fbk / Rand / Dir 3 | Mode, Quantize, Record, Engage (TAP key beside Record) | Level, Capture, Sync, Transcend |
| HIDDEN | Trig Sens, Jump, LFO Rate, LFO Depth | Filter, Seq Tempo, Seq Var, Seq Heads | Head 1, Head 2, Head 3, Heads |
| BENT | Beads, Carry, Skew, Latch | Dropout, Rattle, Clock, Bend | |

BENT (REV GC-42, chalkboard-green board, an abacus in the copper): Beads (the read position lands on stair steps), Carry
(overflow wraps the sample), Skew (the read clock drifts), Latch (a data line stuck high), Dropout, Rattle, Clock (full / half /
quarter memory clock). Bend Off is bit-identical to the stock sampler.

## Programs (18)

Init, Slow Count, Octave Up Echo, Octave Down Tail, Backwards Room, Fifths Cascade, Wobble Loop, Dark Repeater, Hit Jumper,
Random Slices, Tiny Granules, Three Heads, Sequenced Heads, and five bent: Bent: Stuck Beads, Bent: Overflow, Bent: Loose Bead,
Bent: Slow Memory, Bent: Skewed Clock. Init is level-matched (the load defaults sit +0.0 / +0.7 dB from bypass on a plucked saw /
a saw pad; every program between -2.6 and +2.2 dB by the family's K-weighted check).

## MPC Sample (Knob FX)

Six parameters are the whole pedal there. Program 0 ("Init") is Mode 1, engaged, Capture Auto, Sync MPC, nothing held, so the
knobs alone make it play; nothing waits for a footswitch.

| Knob | Normal | SHIFT |
|---|---|---|
| 1 | Speed (DIR 1) | Fbk (FBK) |
| 2 | Time (LEN B; ring length, ten steps) | Mode |
| 3 | Mix | Quant |

Everything else stays at Init's values on the Sample. Modes 2 and 3 work there too (Capture Auto means they always have audio
to play), Mode 3's three heads are then Speed, Time and Fbk (SHIFT knob 1), and RAND in Mode 2 is Fbk too. Needs firmware v1.4.0 or later and Custom Plug-In Support, installed through the microSD card.

## Look

0.2.0: the pedal as a 3D object on a warm oak tabletop (house 3D route: Howlz / Junkz / Chirpz). The PEDAL page shows an upright gloss
mint enamel box with four real fluted knobs in one column (MIX amber, DIR 1 blue, LEN B / LEN S / DIR 2 yellow, FBK / RAND / DIR 3
charcoal, a white pointer line that turns with the value), fat rounded black lettering beside them, three chrome mini toggles M
(mode), Q (scale) and E (heads), a ringed engage lamp, a REC lamp key and two chrome footswitches on white washers (left TAP, right
ENGAGE), with the tally mark and the Greasy.wtf mark where a maker's mark would sit. Beside it lies the deck, a slim slab in the
same enamel stamped OURS (LEVEL, CAPTURE, SYNC, TRANSCEND), and a pocket notebook page in mint and ink that explains the controls (the
mode and the scale are ticked on it with a highlighter). Everything is lit by one soft window light and casts a shadow on the boards.
HIDDEN is the same enamel and knobs on a wide panel, with its own notebook page; BENT is unchanged. Q-Link frames are vertical
columns: A the four knobs with their labels, B the toggles, lamps, REC and ENGAGE, C the deck. Not matched: the real left footswitch
sits under the knob column; here both are in column B so the frames do not overlap. The plates are baked once with Blender
(`tools/render_pedal.py`, `tools/make_wood.py`, `tools/face_paint.py`; results checked in under `tools/chassis/`), so the normal build
needs only Python, Pillow and numpy.

## CPU and memory

PC figure (one instance, stereo, 48 kHz, host_sim and the DSP test): about 0.2 % of a core in the host simulator at defaults,
0.35 - 0.45 % with every bend on in any mode. The MPC is much slower; expect a few percent per instance. Memory: two 8.1 s float
rings sized for 96 kHz allocated once in the constructor, about 12.4 MB per instance (stereo). No allocation, lock, log or I/O in `process()`;
no threads.

## Measured (tests/dsp_test.cpp, PC)

- ring delay at speed 1 equals half the LEN B ring in all 10 free steps and the synced steps (error 0.000 ms, one-sample resolution)
- pitch of the read head vs the quantized interval: worst error 0.02 cents over 12 settings (every quantizer scale)
- reverse is a true reverse: correlation 1.00000 against the time-reversed input
- seams, jumps and speed sweeps: largest 2nd difference 0.8 - 2.3x that of the same sine alone (no clicks); window 6 ms,
  crossfade 8 ms; trigger latency 6 samples (0.12 ms)
- hold: a frozen ring drifts 0.00 dB over 10 s; 70 s of maximum feedback leaves no DC; random-parameter stress in every mode,
  Foot and Auto capture, stays finite and below full scale

## What is not implemented, or is our reading

See `docs/DESIGN.md`: the DIR knob's exact speed map, the quantizer list, the step lengths and the trigger numbers are our
reading (the manual gives none), no expression input, no E switch other than the head count, a head crossing the write head
dips for about 12 ms (a gate, not a click). The PEDAL face follows a photo of the real pedal; the Q-Link frames group it into columns (see Look).

## Status

0.2.1 (2026-12-28): switching presets quickly is much lighter on the MPC. Sound, parameters and presets unchanged. Tested on the MPC Key 61 (MPC OS 3.11.0.12) on 2026-12-28.

0.2.0 (2026-12-14): skin only: the 3D pedal on a wooden table (see Look). Sound, parameters, Q-Links and Knob FX mapping unchanged. Built and checked offline 2026-12-14; not yet seen or tried on an MPC.

0.1.3 (2026-12-10): skin only: the status LEDs glow when on and stay dark when off, so a footswitch's state reads at a glance (`tools/led_glow.py`). Built and tested offline 2026-12-10 (validator 0 errors / 0 warnings, host_sim PASS, Q-Links unchanged), released on GitHub 2026-12-10; tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.

0.1.2 was installed on the MPC Key 61 2026-12-08 (app restarted). 0.1.1: accuracy pass against the manual (DIR one octave each way, symmetric fifths, trigger re-arm, Mode 2 records on the side, LEN B capped by a Transcend loop) and the new pedal-face skin. 0.1.2: skin only (new enamel, hardware and notebook page); built and tested offline 2026-12-08, then installed on the Key 61. Tests: DSP tests, validator 0 errors / 0 warnings, native + arm32 + arm64, host_sim PASS, desktop snapshot.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT licence. Copyright (c) 2026 GreasyCratez. No third-party DSP code; Barlow Semi Condensed, Barlow Black Italic and Sedgwick Ave (OFL) are used
for the skin art (licences in tools/fonts).

## Changes

* **0.2.1** (2026-12-28): switching presets quickly is much lighter on the MPC. A pick no longer clears the long sound memories in one go, and only the knobs that changed are sent to the screen, once you stop on a preset. The sound, the parameters and the presets are the same. Tested on the MPC Key 61 (MPC OS 3.11.0.12).
* **0.2.0** (2026-12-14): a new 3D skin: the pedal rendered as a real object on an oak tabletop, real knobs, toggles, lamps and
  footswitches, the deck and the notebook lying beside it. Skin only: sound, parameters and Q-Links unchanged.
* **0.1.4** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.3** (2026-12-10): The status LED now glows when the pedal is on and stays dark when it is off, so the
  footswitch's state reads at a glance on the MPC screen. Skin only: sound, parameters and Q-Links unchanged.
* **0.1.2** (2026-12-09): First release: pedal face, Delay / Slicer / Looper modes, six quantize settings, MPC tempo sync, BENT page.
