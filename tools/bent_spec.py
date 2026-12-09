"""bent_spec.py - Tallyz's BENT page: the memory board after a circuit bender got to it (drawn by tools/bent_board.py,
the family's shared board; this file only says what is on Tallyz's board).

The board: U1 the codec (ADC / DAC), U2 the sample RAM, U3 a binary counter (the thing that counts the beads: it makes
the addresses), Y1 the memory-clock crystal, a supply trimmer and the 9 V battery. The bends:
  BEADS    a bead stuck on the address wire                 -> the read position lands on stair steps (stutter)
  CARRY    a jumper on the counter's carry out              -> the adder overflows and the sample wraps round
  SKEW     brass body contacts on the clock crystal         -> the read clock drifts off the write clock
  LATCH    a bodge wire tying a data line high              -> one bit of every word stuck on
  DROPOUT  a cold joint on the RAM supply                   -> the memory drops out now and then
  RATTLE   a loose bead lead on the output                  -> the output level rattles
  CLOCK    three jumpers on the clock divider               -> full / half / quarter memory clock
  BEND     the toggle that switches all of it in (down = the stock sampler)
Chalkboard-green solder mask, an abacus in the copper, REV GC-42.

Q-Links in COLUMNS (the house direction): left column (bank 1) Beads, Carry, Skew, Latch; right column (bank 2)
Dropout, Rattle, Clock, BEND. The two-column layout is registered here at import (the Lost Hertz way), so bent_board.py
stays identical to MoodRing's master. The mask and the abacus are registered here too.
"""

import math

import bent_board as bb

# ---- Stutterz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("chalk", dict(sub=(22, 40, 34), pour=(58, 98, 82), hi=(76, 122, 102), hi2=(108, 156, 132),
                                  hatch=(124, 170, 148), panel=(14, 28, 24), line=(238, 246, 240),
                                  dim=(196, 218, 206), edge=(16, 32, 26), bevel=(92, 138, 116)))

_mascot_mask = bb.mascot_mask


def _abacus_mask(kind, x, y, s=1.0):
    """An abacus: a wooden frame, five rods and the beads pushed to the left (counted) and right (waiting)."""
    if kind != "abacus":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    poly([(0, 0), (270, 0), (270, 210), (0, 210)])                              # the frame
    poly([(20, 20), (250, 20), (250, 190), (20, 190)], 0)                       # the opening
    poly([(110, 20), (122, 20), (122, 190), (110, 190)])                        # the beam
    counts = (4, 2, 5, 1, 3)
    for k in range(5):
        ry = 44 + k * 32
        poly([(20, ry - 3), (250, ry - 3), (250, ry + 3), (20, ry + 3)])        # the rod
        for j in range(counts[k]):                                              # counted beads, left
            ell(36 + j * 17, ry, 9, 13)
        for j in range(4 - counts[k] % 4):                                      # waiting beads, right
            ell(236 - j * 17, ry, 9, 13)
    for k in range(5):                                                          # bead holes, cut out
        ry = 44 + k * 32
        for j in range(counts[k]):
            ell(36 + j * 17, ry, 2.5, 2.5, 0)
    poly([(-10, 210), (280, 210), (290, 224), (-20, 224)])                      # the foot
    return m, extras, dots


bb.mascot_mask = _abacus_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    """row 0 = the left column (spec "top"), row 1 = the right column (spec "bottom"); col = place, top to bottom."""
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    """One tall rectangle per Q-Link bank (each column of four panels)."""
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14             # left column: gold pads at x = 332, 14 px under each panel
RPAD = -14                        # right column: gold pads at x = 948, 14 px over each panel


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
U1 = (470, 112)          # codec
U2 = (790, 112)          # sample RAM
U3 = (790, 214)          # the binary counter
Y1 = (480, 300)          # memory-clock crystal
TRIM = (440, 440)        # the supply trimmer (DROPOUT's cold joint sits near it)
BATT = (770, 462)        # 9 V battery
CONTACTS = ((868, 330), (916, 330))   # the loose bead lead's pads (RATTLE)
JMP = (700, 330)         # the clock-divider jumpers (CLOCK)
CRYSTAL_CONTACTS = ((560, 292), (560, 330))


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U1[0], U1[1], 8, 112, 58, ["CODEC", "ADC/DAC"], print_size=14)
    bb.silk_text(d, (U1[0] - 90, U1[1] + 20), "U1", 14)
    bb.dip(d, U2[0], U2[1], 16, 150, 58, ["SRAM", "8 s"], print_size=14)
    bb.silk_text(d, (U2[0] - 110, U2[1] + 20), "U2", 14)
    bb.dip(d, U3[0], U3[1], 8, 112, 58, ["COUNT", "ADDR"], print_size=14)
    bb.silk_text(d, (U3[0] - 90, U3[1] + 20), "U3", 14)
    bb.crystal(d, Y1[0], Y1[1], "12.288")
    bb.silk_text(d, (Y1[0] - 10, Y1[1] - 32), "Y1", 13)
    bb.ceramic(d, Y1[0] + 50, Y1[1] - 6, 9, "22p")
    for c in CRYSTAL_CONTACTS:
        bb.body_contact(d, c[0], c[1], 10)
    bb.trimpot(d, TRIM[0], TRIM[1], 28, 60)
    bb.silk_text(d, (TRIM[0] - 12, TRIM[1] + 22), "RV1", 13)
    bb.battery_9v(d, BATT[0], BATT[1], 150, 84)
    bb.silk_text(d, (BATT[0] + 40, BATT[1] - 22), "BT1  9V", 14, bold=True)
    for c in CONTACTS:
        bb.body_contact(d, c[0], c[1])
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 34 - 12, JMP[1] - 10, JMP[0] - 30 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 40, JMP[1] + 16), "JP1  /1 /2 /4", 12)
    bb.film_box(d, 560, 520, 34, 18, "100n")
    bb.silk_text(d, (556, 544), "C7", 12)
    bb.resistor(d, 440, 520, 520)
    bb.silk_text(d, (470, 496), "R9", 13)
    bb.resistor(d, 380, 450, 300)


SPEC = dict(
    mask="chalk",
    title="TALLYZ",
    rev="REV GC-42",
    mascot=("abacus", 590, 236, 0.74),
    seed=42,
    top=[
        dict(kind="knob", param="Beads", name="Beads", pad_dx=LPAD, to=(U3[0] - 40, U3[1] - 40),
             path=bb.route_hv(lpad(0), (U3[0] - 40, U3[1] - 40))),
        dict(kind="knob", param="Carry", name="Carry", pad_dx=LPAD, to=(U3[0] + 40, U3[1] + 36),
             path=bb.route_hv(lpad(1), (U3[0] + 40, U3[1] + 36))),
        dict(kind="knob", param="Skew", name="Skew", pad_dx=LPAD, to=(Y1[0] - 30, Y1[1] + 12),
             path=bb.route_hv(lpad(2), (Y1[0] - 30, Y1[1] + 12))),
        dict(kind="knob", param="Latch", name="Latch", pad_dx=LPAD, to=(TRIM[0] + 14, TRIM[1] + 6),
             path=bb.route_hv(lpad(3), (TRIM[0] + 14, TRIM[1] + 6))),
    ],
    bottom=[
        dict(kind="knob", param="Dropout", name="Dropout", pad_dx=RPAD, to=(U2[0] + 66, U2[1]),
             path=bb.route_hv(rpad(0), (U2[0] + 66, U2[1]))),
        dict(kind="knob", param="Rattle", name="Rattle", pad_dx=RPAD, to=(CONTACTS[1][0], CONTACTS[1][1] - 12),
             path=bb.route_hv(rpad(1), (CONTACTS[1][0], CONTACTS[1][1] - 12))),
        dict(kind="seg", param="Clock", name="Clock", options=["Full", "Half", "Quarter"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U1[0] + 64, U1[1]), (U2[0] - 80, U2[1])],                              # codec -> RAM
        [(U2[0], U2[1] + 36), (U2[0], U3[1] - 36)],                              # RAM <- counter
        [(U1[0], U1[1] + 36), (U1[0], 250), (Y1[0] + 30, Y1[1])],                # codec <- clock
        [(Y1[0] + 30, Y1[1] + 6), (U3[0] - 64, U3[1])],                          # clock -> counter
        [(BATT[0] + 70, BATT[1]), (BATT[0] + 70, 400), (TRIM[0], 400), (TRIM[0], TRIM[1] - 14)],   # supply
    ],
    parts=parts,
    tape=[(520, 360, 70, 20, -8, 42)],
    wires=[
        ((U3[0] - 50, U3[1] - 34), (U3[0] - 70, U3[1] - 80), (U3[0] + 10, U3[1] - 80), (U3[0] + 20, U3[1] - 34), (240, 200, 40)),   # BEADS: a stuck bead
        ((U3[0] + 46, U3[1] + 30), (U3[0] + 80, U3[1] + 80), (U3[0] + 80, U3[1] + 10), (U3[0] + 56, U3[1] - 30), (60, 160, 236)),    # CARRY jumper
    ],
    leads=[((U2[0] + 70, U2[1] + 4), (CONTACTS[0][0] - 8, CONTACTS[0][1] - 6), -20, 160, (220, 40, 40), 50)],                 # RATTLE: the loose lead
    glue=[(TRIM[0] + 18, TRIM[1] + 8, 18, 12)],
    kapton=[(JMP[0] + 6, JMP[1] - 30, 56, 14, 8, 21)],
    sticker=(1190, 396),
    notes=[
        (404, 168, "count it wrong", 19, -3),
        (610, 160, "carry the one", 19, 3),
        (330, 340, "touch the xtal", 19, -4),
        (370, 488, "stick a bit", 19, 4),
        (860, 290, "loose bead", 19, -3),
        (712, 372, "slow the clock", 19, 4),
        (560, 60, "sums to nothing", 19, -3),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(360, 250), (944, 500)],
    tag=(840, 395),
    legend=(360, 560),
)

PRODUCT = "Tallyz"
TABS = ["PEDAL", "HIDDEN", "BENT"]
ACTIVE = 2
DEMO = {"Beads": (0.4, "40 %"), "Carry": (0.25, "25 %"), "Skew": (0.0, "Off"), "Latch": (0.35, "35 %"),
        "Dropout": (0.5, "50 %"), "Rattle": (0.15, "15 %"), "Clock": (1, ""), "Bend": (1, "")}
