# Tallyz: design notes

Modelled on the **Montreal Assembly Count to 5** (the live sampler / looper pedal), firmware 0.963 for board revisions
k / l, the newest manual on the maker's blog. Numbers and behaviour only: no code, text or artwork copied.

## Sources

- the maker's "Count to 5 manual (0.963 firmware)" page (mtlasm.blogspot.com, p/count-to-5-manual-0963-firmware.html)
- the maker's "Count To Five" product page and "Count to five firmwares" page (same blog)
- retailer and forum write-ups of the footswitch behaviour (the firmware 0.941k press-and-release recording)

## Panel: photo against the 0.1.0 PEDAL preview (written before the redraw, 2026-12-08)

Photo: `briefs/Tallyz-ref/photo_front.jpg` (the maker's sage-green colourway; reference only, never shipped). Differences
found in 0.1.0, and what 0.1.1 does about each:

| 0.1.0 | The real pedal | 0.1.1 |
|---|---|---|
| dark slate enclosure, chalk print | plain sage-green powder coat (~160,200,150), no print except the labels | sage face, soft top-to-bottom gradient, rounded corners, black labels |
| TALLYZ rotated on the left band, tally marks bottom left | no name, no logo, no artwork on the face | name and tally marks only on the outboard; a tiny GreasyCratez mark at the bottom of the face |
| two panels (A knobs, B switches) of equal width, centred names under each knob | one column of four knobs at the left edge, labels to the right of each knob; the right half carries the toggles | knobs hard left, labels right of each knob, toggles / LED / footswitches in the right half |
| wooden-bead knobs, cream pointer, dark cap | fluted ("Davies-style") plastic knobs, one colour per layer: amber, blue, yellow, grey, a white pointer line | four fluted knobs in those colours, white pointer; same four colours on the HIDDEN page |
| names centred below each knob, sub-line in grey, pills between | bold black condensed caps beside the knob: MIX / DIR 1 / LEN B, LEN S, DIR 2 (three lines) / FBK, RAND, DIR 3 (three lines) | the same, three-line labels exactly as printed; value pill directly under the knob, small and dark |
| one 3-way toggle + 3 legend buttons for Mode; Quantize as six buttons; E not drawn | three chrome mini toggles in a row, captions M Q E above (E is a toggle: expression / heads) | M, Q and E toggles, vertical lever, black rubber ring round each nut; M = Mode (3 positions), Q = Quantize (6 positions, one per scale), E = Heads (1 / 2 / 3) |
| RECORD LED and ENGAGE LED, big chrome stomps stacked in a column, TAP pill | one clear ringed LED under the toggles (bypass state); two chrome footswitches side by side at the bottom, pale-grey ring round each | one LED (Engage), two footswitches side by side (left RECORD / TAP, right ENGAGE), pale rings |
| CAPTURE / SYNC / TRANSCEND / LEVEL on a third panel | not on the pedal | stay on the outboard (restyled in the same sage / chalkboard materials) |

Not matched: (1) the real left footswitch sits under the knob column. Here both footswitches are inside the right-hand
Q-Link column, because Q-Link frames must be rectangles that never overlap, and the knob column frame has to enclose its
labels. (2) The jacks and the side jack on the enclosure are not drawn (no controls, no artwork on the face). (3) The
photo's Q switch is a 3-position toggle that cycles the scale by taps; the 6-position lever here is the touch-screen
equivalent. (4) Knobs are drawn at 80 px against about 77 px by proportion (the MPC touch target wins).

## The pedal's controls (manual) and what Tallyz does with them

| Pedal | Tallyz |
|---|---|
| MIX (dry .. wet) | `Mix`, equal power. Wet is 0.85x (an echo of a steady sound adds coherently; keeps Init within 1 dB of bypass) |
| M switch (Mode 1 / 2 / 3) | `Mode` |
| DIR 1 knob (read head direction + speed, quantized) | `Dir 1` |
| second knob: LEN B (M1), LEN S (M2), DIR 2 (M3) | `Len / Dir 2` |
| third knob: FBK (M1), RAND (M2), DIR 3 (M3) | `Fbk / Rand / Dir 3` |
| Q switch tap: cycles the quantizer (None, Chromatic, Whole tone, Diminished triad, Augmented triad, Fifths and octaves) | `Quantize` (the list is a user cheat sheet in the manual's comments, not official: our reading) |
| Q held up / down: secondary functions | the HIDDEN page, every function its own knob (a touch screen has no hold) |
| E switch: expression target (M1) / head count (M3) | no expression pedal on an MPC: `Heads` (1 / 2 / 3). Every knob is MIDI-mappable by the MPC itself |
| soft footswitch hold | `Record` (latching, like firmware 0.941k's press-and-release recording) |
| soft footswitch tap | `Tap` (any touch fires it) |
| bypass footswitch | `Engage` |
| "transcendence" (power-up gesture) | `Transcend` |

### Accuracy pass 0.1.1 (manual 0.963, "Count to 5 manual" page, re-read against the code)

- **DIR range**: the manual gives one octave each way, so the range is +-12 st (0.1.0 had -22 .. +24). Fifths and octaves
  is symmetric (up and down).
- **Trigger** (Mode 1, Q up layer): re-arms when the input falls back, so a held note fires once, not repeatedly.
- **Mode 2 recording without Transcend**: the manual's slicer records a new sample while the old one keeps playing; the
  new one takes over when recording ends (tested: 330 Hz loop plays on while a 660 Hz sample is recorded, then swaps).
- **LEN B under Transcend**: capped by the loop that is playing, as the manual says the ring cannot be longer than it.
- Memory: 12.4 MB per instance (two 8.1 s float rings sized for 96 kHz, stereo).
- The remaining "our reading" items below stay readings: the manual gives no number for them.

### Our reading (the manual gives no number)

- DIR 1 mapping: the middle of the knob stops the head, either side plays; the speed is 2^(st/12) with st running from
  -12 to +12 (the manual's octave each way; unison at 3 and 9 o'clock), snapped by Q. The manual does not give the speeds.
- LEN B: the manual says about ten steps, each half or double the next, longest 8 s. We use 8 s / 2^k, k = 0..9
  (15.6 ms .. 8 s). With a tempo: the longest power-of-two number of beats not above 8 s, halved.
- LEN S: 10 ms .. 4 s exponential (free), or 1/16 .. 16 beats in powers of two (tempo).
- Mode 1 starts with the read head half a ring behind the write head (the manual: "distance is half of LEN B").
- Mode 1 read head jump (trigger or tap): ahead by JUMP x ring (the manual: LEN B sets it, we give it its own knob).
- TRIG SENS: threshold 0.01 .. 0.8 of the input envelope (-40 .. -2 dB), fully right = off. Re-arms when the level falls
  below half the threshold, at most one trigger per 40 ms.
- LFO on DIR 1: a sine of 0.1 .. 8 Hz moving the speed by up to +-half an octave. FILTER: a one-pole low-pass,
  200 Hz .. 20 kHz, in the feedback path only.
- Mode 2 slices start at random between the loop start and RAND x the loop; each slice crossfades into the next.
- Mode 3 step sequencer: random steps, 0.25 .. 8 per second (or 1/4 .. 1/32 beat with a tempo), each stepped head moves
  by up to +-24 st x VAR, snapped by the quantizer. Heads stepped: off / head 3 / heads 2-3 / all.
- Mode 3: recording again over an existing loop layers (sums); Mode 2: it replaces. Recording past the maximum
  (4 s Mode 2, 8 s Mode 3 or Mode 2 with Transcend) wraps and layers over the start, as the manual says.
- A mode change clears the buffer unless Transcend is on; so does a LEN B change in Mode 1.
- The pedal's quantizer applies to DIR 1 only in Modes 1 and 2; in Mode 3 we quantize all three heads.

### Not implemented

- Expression input and the E switch's other assignments; the firmware's LED states (the skin draws its own lamps);
  the micro-USB firmware update; per-mode memory of the Q-hold layers.
- No time-stretch (the pedal has none): speed changes pitch, as a tape would.

## Ours (not on the pedal)

- `Capture` Foot / Auto. Foot is the pedal's way. **Auto** writes the ring all the time, so Modes 2 and 3 always play
  "the last 4 / 8 seconds"; RECORD then freezes it. The MPC Sample has no footswitches, so Init uses Auto.
- `Sync` Free / MPC (lengths and the sequencer follow the MPC tempo while it plays; free otherwise).
- `Level` (parameter 0, unity at 0.5).
- Mono-compatible stereo: both channels share every position and timer.

## Engine facts

- Ring buffers 8 s per channel at up to 96 kHz, allocated once in the constructor (about 12.4 MB per instance, stereo).
- Every read is windowed by its distance to the write head (or to the loop seam), 6 ms smoothstep; jumping heads and
  new slices crossfade over 8 ms with a smoothstep (a linear crossfade leaves a slope kink where it ends: measured).
- A head sweeps through zero speed smoothly (12 ms glide) and is gated near zero so it never holds a DC sample.
- Feedback: soft limit, one-pole low-pass and a 15 Hz DC blocker; a 70 s maximum-feedback render shows no DC build-up.
- Bypass is a 10 ms crossfade that ends bit-exact; Mix 0 is bit-exact dry.

## BENT (REV GC-42, chalkboard-green mask, abacus in the copper)

Memory board: U1 codec, U2 8 s SRAM, U3 address counter, Y1 crystal. Bends: Beads (read position lands on stair steps),
Carry (adder overflow wraps the sample), Skew (read clock drifts off the write clock), Latch (a data line stuck high),
Dropout (cold joint, now and then), Rattle (output level rattles), Clock (full / half / quarter memory clock), Bend.
Bend Off is bit-identical (tested in every mode).

## Q-Links on the Key 61

A (13/9/5/1) Mix, Dir 1, Len / Dir 2, Fbk / Rand / Dir 3. B (14/10/6/2) Mode, Quantize, Record, Engage.
C (15/11/7/3) Level, Capture, Sync, Transcend. HIDDEN: Trig Sens, Jump, LFO Rate, LFO Depth | Filter, Seq Tempo, Seq Var,
Seq Heads | Head 1, Head 2, Head 3, Heads. BENT: Beads, Carry, Skew, Latch | Dropout, Rattle, Clock, Bend.

## Reskin 2026-12-08

Photo (`briefs/Tallyz-ref/photo_front.jpg`) against the 0.1.1 face, then the 0.1.2 redraw (skin only; no parameter, Q-Link or
code change).

| Part | Real pedal | Ours before | Ours now (0.1.2) |
|---|---|---|---|
| Box | gloss mint enamel, rounded die-cast corners, jacks on the top edge and one on the right | flat fill | enamel height map (bevel, orange-peel mottle, soft sheen, right-edge highlight), colour matched to the photo (about 160/191/149), jack barrels and nuts on top and right, drop shadow |
| Knobs | fluted, ten shallow lobes, glossy top, darker wall below, thin white pointer to the rim | cartoon discs | 127-frame film strips, lit cap, visible side wall, thin pointer exact on every frame; amber, blue, yellow, charcoal; contact shadow on the paint |
| Lettering | fat black rounded sans, tight to the knob, stacked triples | plain Barlow | Montserrat squeezed, stroked and softened (`fat_mask`), no plates behind |
| Toggles | chrome hex nut on a thin black washer, short bat | hexagon-ish | washer, chamfered nut, threaded bushing, bat in 3 / 6 positions |
| Lamp | small chrome bezel, grey lens | flat dot | bezel + domed lens, amber when engaged; the REC lamp key is ours |
| Footswitches | round chrome nut, key slot, satin flat button, grey-white washer | hexagons | washer (grey, not white), chamfered nut, threaded collar with key slot, brushed button (TAP is momentary) |
| Ours | n/a | dark side panels | tally mark + GREASYCRATEZ stamped where a maker's mark sits; a strip in the pedal's own enamel stamped OURS (LEVEL, CAPTURE, SYNC, TRANSCEND); a pocket notebook page (ruled mint paper, spiral, tally marks in the margin, ticked and highlighted Mode / Quantize keys) for the help text |

Layout differences kept on purpose: the pedal is 368 x 590 (the real one is slimmer) so that it fills the 628 px screen; the
left footswitch sits beside the right one (column B) so the Q-Link frames do not cross; the REC lamp key and the value slots
under each knob are ours (the MPC needs them). Hidden page: same enamel and hardware in three columns.

Still different from the photo: the box is wider than the real one; the real lens is a dull grey when off (ours shows the lit
state in the preview); the real enamel has a softer, larger studio reflection; the real lettering is slightly lighter and
unevenly tracked.

## Reskin 2026-12-14: the 3D pedal on a table (0.2.0)

Skin only; no parameter, Q-Link or Knob FX mapping changed (`skins/Q-Links.json` is byte-identical to 0.1.4). Route of
Howlz / Junkz (handbook `references/pedal-3d-process.md`) with a tabletop instead of a dark floor: `tools/make_wood.py` paints
planked oak (flat-sawn figure, pores, seams, a hue per board), `tools/face_paint.py` the lettering of each panel, and
`tools/render_pedal.py` (Blender, `-- --page pedal|hidden`) path-traces `chassis/plate_<page>.png` (1280 x 628) plus
`anchors_<page>.json` and the mini-toggle patches. `tools/face_geom.py` is the single file of positions; `make_skin.py` fits a
homography from each panel's top corners to place printed labels, value windows and slide switches, draws the pointer lines
on the rendered caps from projected knob axes, and lays the notebook pages on the table. The PEDAL page has the pedal and the
deck (a low slab in the pedal's own enamel); HIDDEN is a wide panel. BENT is unchanged.
Traps met: tall knobs hide the value window of the knob above (knob height 0.36 in, window 47 fu below the cap); a big soft
light above the camera's mirror line washes out gloss enamel (key light kept low and to the left); the baked toggle patches must
get the same vignette as the plate or they show as light rectangles.
