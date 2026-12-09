#!/usr/bin/env python3
"""Tallyz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The 0.1.2 face (reskin 2026-12-08). The PEDAL page is a product shot of the pedal on a dark bench: an upright box in
gloss mint enamel with jack nuts on its top edge, four fluted knobs in one column on the left (amber, blue, yellow,
charcoal, a white pointer line each), fat rounded black lettering beside them, three chrome mini toggles M Q E on black
washers, a small ringed lamp and two round chrome footswitches on white washers. Everything solid is a height map lit
by one top-left light (the family's fs_art.lit idea, re-written here on numpy alone) and rendered 4x, chrome reads an
environment gradient, and every part has a soft contact shadow baked into the paint under it.

Ours, and marked as ours: the tally mark (four strokes and a slash) stamped on the face with GREASYCRATEZ where a
maker's mark would sit, a slim strip in the same enamel (the pedal's own side, stamped OURS) with LEVEL, CAPTURE, SYNC
and TRANSCEND, and a pocket notebook page in the same mint and ink that explains the controls. The notebook is live:
the mode and the scale are ticked on it with a highlighter (those are the Mode and Quantize touch keys).

No brand, logo, product name or artwork of the real pedal anywhere. All lettering is built from OFL fonts
(Montserrat squeezed, stroked and softened into the fat rounded letter; Barlow Semi Condensed; Sedgwick Ave).

Three tabs (function keys), every Q-Link bank a vertical column of four read top to bottom:
  PEDAL   column A  MIX, DIR 1, LEN / DIR 2, FBK / RAND / DIR 3          (the pedal's four knobs)
          column B  MODE toggle, QUANTIZE toggle, REC lamp key, ENGAGE footswitch   (the E toggle sits beside them)
          column C  ours: LEVEL, CAPTURE (Foot / Auto), SYNC (Free / MPC), TRANSCEND
          free      TAP is the left footswitch (a touch key, as before); Mode and Quantize tick boxes on the notebook
  HIDDEN  the pedal's secondary layers (the Q-switch holds), each control its own knob:
          column D  TRIG SENS, JUMP, LFO RATE, LFO DEPTH     (Mode 1)
          column E  FILTER, SEQ TEMPO, SEQ VAR, SEQ HEADS    (Mode 1 filter / Mode 3 step sequencer)
          column F  HEAD 1, HEAD 2, HEAD 3 volume, HEADS     (Mode 3)
  BENT    the circuit-bent memory board (tools/bent_board.py, shared by the family; tools/bent_spec.py)

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws labels in Titillium Web).

Needs Pillow and numpy. Deterministic: every random texture has a fixed seed.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_FAT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")            # OFL; the base of the fat rounded letter
FONT_HAND = os.path.join(HERE, "fonts", "SedgwickAve-Regular.ttf")     # OFL; pencil notes on the notebook

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/tally_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Mix", "Dir 1", "Len / Dir 2", "Fbk / Rand / Dir 3", "Mode", "Quantize", "Record", "Engage", "Tap",
          "Trig Sens", "Jump", "LFO Rate", "LFO Depth", "Filter", "Seq Tempo", "Seq Var", "Seq Heads",
          "Head 1", "Head 2", "Head 3", "Heads", "Transcend", "Capture", "Sync",
          "Beads", "Carry", "Skew", "Latch", "Dropout", "Rattle", "Clock", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Mode": ["1 Delay", "2 Slicer", "3 Looper"], "Quantize": ["None", "Chromatic", "Whole tone", "Dim triad", "Aug triad", "Fifths"],
           "Heads": ["1 Head", "2 Heads", "3 Heads"], "Capture": ["Foot", "Auto"], "Sync": ["Free", "MPC"],
           "Clock": ["Full", "Half", "Quarter"]}
BOOLS = ["Record", "Engage", "Tap", "Transcend", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette, sampled from the reference photo (briefs/Tallyz-ref/photo_front.jpg; reference only, never shipped)
# ------------------------------------------------------------------------------------------------------------------
MINT = (166, 198, 155)        # the enamel
MINT_SIDE = (158, 191, 148)   # the strip (the box's side, a touch more in shade)
INK = (16, 18, 16)            # the black print
INK_SOFT = (44, 66, 44)       # small captions on the enamel
SLOT_TEXT = (22, 36, 24)      # live values in the engraved slots
KNOB_COLS = {"amber": (196, 128, 14), "blue": (24, 138, 232), "yellow": (246, 204, 58), "grey": (98, 102, 106),
             "ivory": (232, 226, 206)}
KNOB_LINE = {"ivory": (30, 30, 28)}             # pointer colour (white unless listed)
KNOB_ORDER = ("amber", "blue", "yellow", "grey")
NICKEL = np.array([1.0, 0.975, 0.93], np.float32)
PAPER = (231, 241, 224)       # the notebook: the same mint, as paper
RULE = (178, 207, 174)
NOTE_INK = (24, 34, 28)
NOTE_SOFT = (84, 110, 88)
HILITE = (250, 212, 64)       # the highlighter (the yellow knob's colour)
LAMP = (240, 178, 74)         # the engage lamp, lit
REC_RED = (236, 52, 40)
BG_TOP, BG_BOT = (27, 31, 29), (13, 16, 15)
W, HT = 1280, 628
SS = 4

# Geometry of the PEDAL page
FACE_X, FACE_Y, FACE_W, FACE_H = 14, 30, 368, 590
KNOB = 76
ROWS = [92, 194, 296, 398]        # knob centres of the face column
VAL_H = 22
SLOT_W, SLOT_DY = 96, 3           # value slot under a knob
KCX = FACE_X + 78                 # knob column centre on the face
LBL_X = FACE_X + 121              # left edge of the printed labels
LBL_CAP = 17                      # cap height of the fat letter on the face
TOG = 54
TOG_X = (FACE_X + 236, FACE_X + 288, FACE_X + 340)
TOG_Y = 245
LED_X, LED_Y, LED = TOG_X[1], 338, 42
REC_X, REC_Y, REC = TOG_X[1] - 22, 414, 48
FS = 100
FOOT_X = (FACE_X + 92, FACE_X + 289)
FOOT_Y = 553
FOOT_LBL_Y = 487
STRIP_X, STRIP_W = 404, 198
SCX = STRIP_X + STRIP_W // 2
NOTE_X = 618
NOTE_Y0, NOTE_Y1 = 12, 618
NOTE_G = 23                       # ruled line pitch
NOTE_R0 = 86                      # centre of text row 0
# HIDDEN page
HID_X, HID_W = 14, 746
HID_PITCH = 250
HID_COLX = [HID_X + 12 + HID_PITCH * i for i in range(3)]
HID_ROWS = [96, 216, 336, 456]
HID_NOTE_X = HID_X + HID_W + 16


def font(path, size):
    return ImageFont.truetype(path, size)


def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


_TMP = ImageDraw.Draw(Image.new("RGBA", (4, 4)))


def text_width(text, fnt, track=0.0):
    return sum(_TMP.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def down(im, w, h):
    """Downsample an RGBA render; premultiplied, so transparent pixels do not bleed their colour into the edge."""
    if im.mode == "RGBA":
        return im.convert("RGBa").resize((w, h), Image.LANCZOS).convert("RGBA")
    return im.resize((w, h), Image.LANCZOS)


def comp(im, layer, x, y):
    """alpha_composite that clips the layer to the canvas."""
    x, y = int(round(x)), int(round(y))
    sx, sy = max(0, -x), max(0, -y)
    ex, ey = min(layer.width, im.width - x), min(layer.height, im.height - y)
    if ex <= sx or ey <= sy:
        return
    im.alpha_composite(layer.crop((sx, sy, ex, ey)), (x + sx, y + sy))


# ------------------------------------------------------------------------------------------------------------------
# Relief shading: a height map under one top-left light (after plugins/Skullcrushz/tools/fs_art.py, numpy only)
# ------------------------------------------------------------------------------------------------------------------
_L = np.array([-0.46, -0.62, 0.64])
_L /= np.linalg.norm(_L)
_HV = _L + np.array([0.0, 0.0, 1.0])
_HV /= np.linalg.norm(_HV)


def gblur(a, sigma):
    """Gaussian blur of a float array (three box blurs by cumulative sums, edges repeated)."""
    if sigma <= 0.3:
        return a.astype(np.float32)
    w = max(1, int(round(math.sqrt(4.0 * sigma * sigma + 1.0))))
    if w % 2 == 0:
        w += 1
    r = w // 2
    out = a.astype(np.float32)
    for _ in range(3):
        for ax in (0, 1):
            pad = [(r + 1, r) if i == ax else (0, 0) for i in range(2)]
            cs = np.cumsum(np.pad(out, pad, mode="edge"), axis=ax, dtype=np.float64)
            n = out.shape[ax]
            out = ((np.take(cs, np.arange(w, w + n), axis=ax) - np.take(cs, np.arange(0, n), axis=ax)) / w).astype(np.float32)
    return out


def normals(Hm):
    gy, gx = np.gradient(Hm.astype(np.float32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    return -gx * inv, -gy * inv, inv


def shade(Hm, amb=0.55, gloss=0.12, shin=16):
    """(diffuse factor, specular add) of height map Hm; a flat surface gets (1, 0)."""
    nx, ny, nz = normals(Hm)
    diff = np.clip(nx * _L[0] + ny * _L[1] + nz * _L[2], 0.0, None)
    sh = (amb + (1.0 - amb) * diff) / (amb + (1.0 - amb) * _L[2])
    sp = np.clip(nx * _HV[0] + ny * _HV[1] + nz * _HV[2], 0.0, 1.0) ** shin - _HV[2] ** shin
    return sh.astype(np.float32), (255.0 * gloss * np.clip(sp, 0.0, None)).astype(np.float32)


def lit(A, Hm, amb=0.55, gloss=0.12, shin=16):
    """Shade albedo A (a colour or an (h, w, 3) array) by height map Hm; float RGB 0..255."""
    sh, sp = shade(Hm, amb, gloss, shin)
    A = np.asarray(A, np.float32)
    if A.ndim == 1:
        A = A[None, None, :]
    return np.clip(A * sh[..., None] + sp[..., None], 0, 255)


_ENV_S = [-1.0, -0.55, -0.22, -0.06, 0.12, 0.38, 0.64, 0.84, 0.95, 1.0]
_ENV_V = [168, 150, 96, 54, 76, 150, 208, 238, 252, 255]


def chrome(Hm, tint=NICKEL, gain=1.0):
    """Polished metal: the surface mirrors a studio (bright key at the top left, a dark band at the horizon, a soft
    bounce from below). A flat top reads light silver; a bevel turns through white, the dark band and the bounce."""
    nx, ny, nz = normals(Hm)
    rx, ry, rz = 2.0 * nz * nx, 2.0 * nz * ny, 2.0 * nz * nz - 1.0
    s = rx * _L[0] + ry * _L[1] + rz * _L[2]
    v = np.interp(s, _ENV_S, _ENV_V).astype(np.float32) * gain
    return np.clip(v[..., None] * np.asarray(tint, np.float32)[None, None, :], 0, 255)


def grid(w, h=None):
    h = w if h is None else h
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx + 0.5, yy + 0.5


def aa(d):
    """Coverage from a signed distance in pixels (positive inside)."""
    return np.clip(d + 0.5, 0.0, 1.0)


def bev(d, width, height, rounded=True):
    """Height of a raised shape from its inside distance d: 0 at the edge, `height` once `width` pixels inside."""
    t = np.clip(d / max(width, 1e-6), 0.0, 1.0)
    return (height * (np.sqrt(1.0 - (1.0 - t) ** 2) if rounded else t)).astype(np.float32)


def hexd(x, y, rf, rot_deg):
    """Inside distance of a hexagon with flat radius rf."""
    m = None
    for k in range(3):
        a = math.radians(rot_deg + 60.0 * k)
        v = np.abs(x * math.cos(a) + y * math.sin(a))
        m = v if m is None else np.maximum(m, v)
    return rf - m


def rrectd(x, y, hw, hh, r):
    """Inside distance of a rounded rectangle centred on the origin (half sizes hw, hh; corner radius r)."""
    qx, qy = np.abs(x) - (hw - r), np.abs(y) - (hh - r)
    return r - (np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0))


class Layers:
    """A float RGBA canvas that parts are stacked on."""

    def __init__(self, w, h=None):
        h = w if h is None else h
        self.rgb = np.zeros((h, w, 3), np.float32)
        self.a = np.zeros((h, w), np.float32)

    def put(self, rgb, a):
        a = np.clip(a, 0.0, 1.0).astype(np.float32)
        rgb = np.asarray(rgb, np.float32)
        if rgb.ndim == 1:
            rgb = np.broadcast_to(rgb[None, None, :], self.rgb.shape)
        oa = a + self.a * (1.0 - a)
        self.rgb = (rgb * a[..., None] + self.rgb * (self.a * (1.0 - a))[..., None]) / np.maximum(oa, 1e-6)[..., None]
        self.a = oa

    def darken(self, amount):
        """Shade what is already there (a contact shadow cast by the next part)."""
        self.rgb = self.rgb * (1.0 - np.clip(amount, 0.0, 1.0))[..., None]

    def image(self):
        arr = np.dstack([np.clip(self.rgb, 0, 255), np.clip(self.a, 0, 1) * 255.0]).astype(np.uint8)
        return Image.fromarray(arr, "RGBA")


def noise(shape, seed, sigma):
    """Smooth noise in -1..1 (fixed seed)."""
    n = gblur(np.random.default_rng(seed).standard_normal(shape).astype(np.float32), sigma)
    return n / max(1e-6, float(np.abs(n).max()))


# ------------------------------------------------------------------------------------------------------------------
# Lettering: the fat rounded hand-cut letter (Montserrat squeezed, stroked, then softened so every corner rounds),
# and ink drawn by hand (tally marks, tick boxes)
# ------------------------------------------------------------------------------------------------------------------
_FAT = {}


def fat_mask(text, cap, track=None, weight=560, squeeze=0.90, rough=0.0, seed=7):
    """(mask, x of the first ink column, y of the cap centre) for `text` with capitals `cap` pixels tall."""
    key = (text, cap, track, weight, squeeze, rough, seed)
    if key in _FAT:
        return _FAT[key]
    ss = 6 if cap <= 22 else 4
    size = cap / 0.70
    fnt = ImageFont.truetype(FONT_FAT, int(round(size * ss)))
    fnt.set_variation_by_axes([weight])
    tr = (cap * 0.10 if track is None else track) * ss / squeeze
    space = cap * 0.34 * ss / squeeze
    widths = [space if ch == " " else _TMP.textlength(ch, font=fnt) for ch in text]
    pad = int(cap * ss * 0.5)
    wb = int(sum(widths) + tr * (len(text) - 1)) + 2 * pad
    hb = int(cap * ss * 2.3)
    base = int(cap * ss * 1.6)
    im = Image.new("L", (wb, hb), 0)
    d = ImageDraw.Draw(im)
    x = float(pad)
    stroke = max(1, int(round(size * ss * 0.028)))
    for ch, w_ in zip(text, widths):
        if ch != " ":
            d.text((x, base), ch, font=fnt, fill=255, anchor="ls", stroke_width=stroke, stroke_fill=255)
        x += w_ + tr
    im = im.resize((max(1, int(wb * squeeze)), hb), Image.LANCZOS)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(size * ss * 0.046)), np.float32) / 255.0
    if rough:
        a = a + rough * 0.16 * noise(a.shape, seed + len(text) * 13 + int(cap), ss * 1.1)
    hard = Image.fromarray(((a > 0.5) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(ss * 0.42))
    mask = hard.resize((max(1, hard.width // ss), max(1, hb // ss)), Image.LANCZOS)
    out = (mask, pad * squeeze / ss, base / ss - cap / 2.0)
    _FAT[key] = out
    return out


def fat_width(text, cap, **kw):
    mask, x0, _ = fat_mask(text, cap, **kw)
    return mask.width - 2 * x0


def fat(im, x, y, text, cap, col=INK, anchor="l", alpha=255, **kw):
    """Print `text` in the fat letter: x = left ink edge (anchor 'l'), centre ('m') or right edge ('r'); y = cap centre."""
    mask, x0, yc = fat_mask(text, cap, **kw)
    wd = mask.width - 2 * x0
    left = x - x0 if anchor == "l" else (x - wd / 2 - x0 if anchor == "m" else x - wd - x0)
    layer = Image.new("RGBA", mask.size, rgba(col, 0))
    layer.putalpha(mask.point(lambda v: v * alpha // 255) if alpha < 255 else mask)
    comp(im, layer, left, y - yc)
    return wd


def ink_lines(w, h, strokes, rough=0.7, seed=5, ss=5):
    """Hand-inked strokes as an L mask: strokes = [(points, width)], coordinates in pixels of the w x h box."""
    im = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(im)
    for pts, wd in strokes:
        pp = [(px * ss, py * ss) for px, py in pts]
        d.line(pp, fill=255, width=max(1, int(round(wd * ss))), joint="curve")
        r = wd * ss / 2.0
        for px, py in (pp[0], pp[-1]):
            d.ellipse([px - r, py - r, px + r, py + r], fill=255)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(ss * 0.55)), np.float32) / 255.0
    a = a + rough * 0.20 * noise(a.shape, seed, ss * 1.0)
    hard = Image.fromarray(((a > 0.5) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(ss * 0.4))
    return hard.resize((w, h), Image.LANCZOS)


def wobble(p0, p1, rng, amp, n=5):
    """A hand-drawn straight line: n points from p0 to p1, each pushed a little off the line."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln, dx / ln
    pts = []
    for i in range(n):
        t = i / (n - 1)
        o = rng.uniform(-amp, amp) if 0 < i < n - 1 else rng.uniform(-amp, amp) * 0.4
        pts.append((p0[0] + dx * t + nx * o, p0[1] + dy * t + ny * o))
    return pts


def tally(im, cx, cy, h, col=INK, count=5, seed=3, alpha=255, rough=0.7, weight=0.12):
    """Our emblem: tally marks, four strokes and the slash through them (count < 5 draws that many strokes)."""
    rng = np.random.default_rng(seed)
    n = min(count, 4)
    gap = h * 0.30
    w = int(gap * 3 + h * 0.9) + 8
    hh = int(h * 1.3) + 8
    ox, oy = w / 2.0, hh / 2.0
    x0 = ox - (n - 1) * gap / 2.0
    strokes = []
    for k in range(n):
        x = x0 + k * gap + rng.uniform(-0.03, 0.03) * h
        lean = rng.uniform(-0.05, 0.05) * h
        strokes.append((wobble((x + lean, oy - h / 2 + rng.uniform(-0.04, 0.04) * h), (x - lean, oy + h / 2 + rng.uniform(-0.04, 0.04) * h),
                               rng, h * 0.012), h * weight))
    if count >= 5:
        strokes.append((wobble((x0 - gap * 0.75, oy + h * 0.30), (x0 + 3 * gap + gap * 0.75, oy - h * 0.30), rng, h * 0.015), h * weight))
    mask = ink_lines(w, hh, strokes, rough, seed)
    layer = Image.new("RGBA", mask.size, rgba(col, 0))
    layer.putalpha(mask.point(lambda v: v * alpha // 255) if alpha < 255 else mask)
    comp(im, layer, cx - ox, cy - oy)


# ------------------------------------------------------------------------------------------------------------------
# Hardware
# ------------------------------------------------------------------------------------------------------------------
def knob_strips(size, colours, frames=127, sweep=300.0, lobes=10):
    """Fluted ("Davies-style") plastic knobs, one film strip per colour: a scalloped cap with a flat satin top, the
    darker side wall showing below it (the camera sits a little under the knob column) and a pointer line that turns
    with the flutes. The shading is computed once per frame and coloured for each knob."""
    big = size * SS
    cx, cy = big * 0.5, big * 0.465
    xx, yy = grid(big)
    R = big * 0.445
    depth = 0.078
    drop, steps = big * 0.062, 7
    rho, th = np.hypot(xx - cx, yy - cy), np.arctan2(yy - cy, xx - cx)
    shifted = []
    for k in range(1, steps + 1):
        oy = cy + drop * k / steps
        shifted.append((np.hypot(xx - cx, yy - oy), np.arctan2(yy - oy, xx - cx)))
    sheen = 1.0 + 0.055 * (-(xx - cx) * 0.6 - (yy - cy) * 0.8) / R
    strips = {n: Image.new("RGBA", (size, size * frames), (0, 0, 0, 0)) for n in colours}
    for fi in range(frames):
        ang = math.radians(-90.0 - sweep / 2.0 + sweep * fi / (frames - 1))

        def edge(t):
            return R * (1.0 - depth * (0.5 - 0.5 * np.cos(lobes * (t - ang))))

        e = edge(th) - rho
        top_a = aa(e)
        Hm = bev(e, R * 0.13, R * 0.105) + bev(e, R * 0.9, R * 0.03)
        sh, sp = shade(Hm, amb=0.66, gloss=0.26, shin=10)
        sh = sh * sheen
        side_a = np.zeros_like(rho)
        for r_k, t_k in shifted:
            side_a = np.maximum(side_a, aa(edge(t_k) - r_k))
        r_n, t_n = shifted[-1]
        flute = np.cos(lobes * (t_n - ang))
        side_sh = 0.60 - 0.13 * np.cos(t_n - math.radians(40.0)) + 0.085 * flute
        side_sh = side_sh * (0.80 + 0.20 * np.clip((edge(t_n) - r_n) / (drop * 1.2), 0.0, 1.0))
        side_sp = 26.0 * np.clip(flute, 0.0, 1.0) ** 6 * np.clip(-np.cos(t_n - math.radians(60.0)), 0.0, 1.0)
        for name, col in colours.items():
            c = np.asarray(col, np.float32)
            lay = Layers(big)
            lay.put(np.clip(c[None, None, :] * side_sh[..., None] * np.array([1.0, 0.97, 0.90], np.float32) + side_sp[..., None], 0, 255), side_a)
            lay.put(np.clip(c[None, None, :] * sh[..., None] + sp[..., None], 0, 255), top_a)
            im = lay.image()
            d = ImageDraw.Draw(im)
            line = KNOB_LINE.get(name, (250, 250, 246))
            p0 = (cx + math.cos(ang) * R * 0.10, cy + math.sin(ang) * R * 0.10)
            p1 = (cx + math.cos(ang) * R * 0.84, cy + math.sin(ang) * R * 0.84)
            w_ = R * 0.078
            dark = rgba(mix(col, (0, 0, 0), 0.45), 110)
            for (ox, oy), fill, ww in (((SS * 0.35, SS * 0.45), dark, w_), ((0, 0), rgba(line), w_)):
                q0, q1 = (p0[0] + ox, p0[1] + oy), (p1[0] + ox, p1[1] + oy)
                d.line([q0, q1], fill=fill, width=int(round(ww)))
                for q in (q0, q1):
                    d.ellipse([q[0] - ww / 2, q[1] - ww / 2, q[0] + ww / 2, q[1] + ww / 2], fill=fill)
            strips[name].paste(down(im, size, size), (0, fi * size))
    return strips


def nut_height(x, y, rho, rf, hn, rot, edge):
    """A hex nut: flat top, vertical flats, the six corners cut by a cone (the turned chamfer every nut has)."""
    rc = rf / math.cos(math.radians(30.0))
    dh = hexd(x, y, rf, rot)
    cone = np.clip((rc * 0.93 - rho) * (hn / (0.105 * rc)), 0.0, None)
    return np.minimum(hn * np.clip(dh / edge, 0.0, 1.0), cone).astype(np.float32), aa(dh)


def toggle_frames(size, positions, rot=8.0):
    """Mini toggle from straight above: a black washer, a nickel hex nut, the threaded bushing and the bat, which
    leans up or down the face (positions: -1 up .. +1 down; 0 points at the viewer)."""
    big = size * SS
    c = big / 2.0
    xx, yy = grid(big)
    x, y = xx - c, yy - c
    rho = np.hypot(x, y)
    base = Layers(big)
    dw = big * 0.455 - rho
    base.put(lit((27, 29, 27), bev(dw, big * 0.035, big * 0.02), amb=0.6, gloss=0.5, shin=20), aa(dw))
    rf = big * 0.335
    Hn, an = nut_height(x, y, rho, rf, big * 0.055, rot, SS * 1.6)
    base.darken(0.55 * gblur(aa(hexd(x - SS * 1.0, y - SS * 1.8, rf + SS, rot)), SS * 1.4))
    base.put(chrome(Hn - 0.00045 * rho * rho), an)
    rb0, rb1 = big * 0.150, big * 0.245
    mid, hw = (rb0 + rb1) / 2.0, (rb1 - rb0) / 2.0
    Hb = 1.15 * np.sqrt(np.clip(hw * hw - (rho - mid) ** 2, 0.0, None))
    base.darken(0.35 * gblur(aa(rb1 + SS * 1.2 - np.hypot(x - SS * 0.6, y - SS * 1.2)), SS * 1.2) * (1.0 - aa(rb1 - rho)))
    base.put(chrome(Hb, gain=0.96), aa(rb1 - rho) * aa(rho - rb0))
    base.put((20, 20, 19), aa(rb0 - rho))
    out = []
    for pos in positions:
        lay = Layers(big)
        lay.rgb, lay.a = base.rgb.copy(), base.a.copy()
        ty = pos * big * 0.215
        r0, r1 = big * 0.088, big * 0.112
        seg = max(abs(ty), 1e-3)
        t = np.clip((y * (1.0 if ty >= 0 else -1.0)) / seg, 0.0, 1.0)
        dist = np.hypot(x, y - t * ty)
        rad = r0 + (r1 - r0) * t
        inside = rad - dist
        Hbat = big * 0.10 * t * abs(pos) + np.sqrt(np.clip(rad * rad - dist * dist, 0.0, None)) * (0.75 + 0.25 * t)
        sdist = np.hypot(x - SS * 1.6, y - t * ty - SS * 2.2)
        lay.darken(0.42 * gblur(aa(rad + SS - sdist), SS * 1.8))
        lay.put(chrome(Hbat, tint=(1.0, 0.99, 0.97), gain=1.04), aa(inside))
        out.append(down(lay.image(), size, size))
    return out


def stomp_img(size, rot=0.0, pressed=False):
    """A soft-touch footswitch from above: white nylon washer, nickel hex nut with a turned chamfer, the threaded
    collar with its key slot, and the satin button."""
    big = size * SS
    c = big / 2.0
    xx, yy = grid(big)
    x, y = xx - c, yy - c
    rho = np.hypot(x, y)
    lay = Layers(big)
    dw = big * 0.485 - rho
    lay.put(lit((203, 210, 202), bev(dw, big * 0.03, big * 0.022), amb=0.72, gloss=0.22, shin=14), aa(dw))
    rf = big * 0.385
    Hn, an = nut_height(x, y, rho, rf, big * 0.05, rot, SS * 1.8)
    lay.darken(0.34 * gblur(aa(hexd(x - SS * 1.4, y - SS * 2.4, rf + SS, rot)), SS * 2.2))
    lay.put(chrome(Hn - 0.00030 * rho * rho, gain=0.90), an)
    # the collar: a raised threaded ring
    rc0, rc1 = big * 0.245, big * 0.315
    dc = rc1 - rho
    Hc = bev(dc, big * 0.02, big * 0.03) + big * 0.0035 * np.cos(rho * 2.0 * math.pi / (big * 0.0125)) * np.clip(dc / (SS * 2.0), 0.0, 1.0)
    lay.darken(0.40 * gblur(aa(rc1 + SS * 1.5 - np.hypot(x - SS * 1.0, y - SS * 2.0)), SS * 1.8) * (1.0 - aa(dc)))
    lay.put(chrome(Hc, gain=0.97), aa(dc))
    lay.put((30, 28, 26), aa(np.minimum(big * 0.036 - np.abs(x), np.minimum(-(y + big * 0.232), y + big * 0.318))))    # key slot
    lay.put((34, 32, 30), aa(rc0 - rho))                                                                           # the gap
    rb = big * (0.228 if not pressed else 0.222)
    oy = SS * (1.4 if pressed else 0.0)
    rbt = np.hypot(x, y - oy)
    db = rb - rbt
    Hbt = bev(db, big * 0.035, big * 0.022) + bev(db, rb, big * 0.012)
    brushed = 1.0 + 0.020 * noise((1, big), 11, SS * 0.5).repeat(big, axis=0) + 0.012 * noise((big, big), 12, SS * 0.6)
    top = lit((188, 187, 181), Hbt, amb=0.58, gloss=0.5, shin=9) * 0.74 + chrome(Hbt) * 0.26
    top = top * brushed[..., None] * (0.955 if pressed else 1.0)
    lay.put(np.clip(top, 0, 255), aa(db))
    return down(lay.image(), size, size)


def lamp_frames(size, states, off_col, r_bezel=0.43, r_lens=0.295):
    """A small ringed panel lamp: a dull nickel bezel and a domed lens; states = None (dark) or the lit colour."""
    big = size * SS
    c = big / 2.0
    xx, yy = grid(big)
    x, y = xx - c, yy - c
    rho = np.hypot(x, y)
    out = []
    rb, rl = big * r_bezel, big * r_lens
    mid, hw = (rb + rl) / 2.0, (rb - rl) / 2.0 + SS
    Hbz = 1.25 * np.sqrt(np.clip(hw * hw - (rho - mid) ** 2, 0.0, None))
    Hl = 0.62 * np.sqrt(np.clip(rl * rl - rho * rho, 0.0, None))
    for col in states:
        lay = Layers(big)
        if col:
            lay.put(col, 0.62 * np.exp(-(rho / (big * 0.40)) ** 4 * 1.4) * np.clip((big * 0.5 - rho) / (big * 0.10), 0.0, 1.0))
        lay.put(chrome(Hbz, tint=(0.80, 0.78, 0.72), gain=0.92), aa(rb - rho))
        if col:
            core = np.clip(1.0 - rho / (rl * 0.95), 0.0, 1.0) ** 1.4
            cc = np.asarray(col, np.float32)
            body = cc[None, None, :] * (0.86 + 0.14 * core[..., None]) + (255.0 - cc[None, None, :]) * (0.80 * core[..., None])
            _, sp = shade(Hl, gloss=0.5, shin=30)
            lay.put(np.clip(body + sp[..., None], 0, 255), aa(rl - rho))
        else:
            lay.put(lit(off_col, Hl, amb=0.62, gloss=0.9, shin=34), aa(rl - rho))
        lay.put((26, 26, 24), aa(rl + SS * 0.9 - rho) * aa(rho - rl + SS * 0.2) * 0.75)       # the seam round the lens
        out.append(down(lay.image(), size, size))
    return out


def slide_cells(n, cw, ch, labels, cap=12, lbl_h=22):
    """An n-position slide switch let into the enamel, cut into n touch cells: cell k "on" shows the ribbed nickel
    thumb in its part of the slot and its legend in full ink, "off" the empty slot and a faint legend."""
    wb, hb = n * cw * SS, ch * SS
    xx, yy = grid(wb, hb)
    x, y = xx - wb / 2.0, yy - hb / 2.0
    d_rim = rrectd(x, y, wb / 2.0 - SS * 1.0, hb / 2.0 - SS * 1.0, SS * 7.0)
    d_body = rrectd(x, y, wb / 2.0 - SS * 4.0, hb / 2.0 - SS * 4.0, SS * 4.5)
    rim = lit(MINT, -bev(d_rim, SS * 3.0, SS * 3.2), amb=0.50, gloss=0.6, shin=18)
    floor = lit((24, 26, 24), -bev(d_body, SS * 2.5, SS * 2.0), amb=0.45, gloss=0.3, shin=12)
    floor = floor * (0.72 + 0.28 * np.clip(gblur(aa(rrectd(x - SS * 2.5, y - SS * 3.0, wb / 2.0 - SS * 4.0, hb / 2.0 - SS * 4.0, SS * 4.5)), SS * 2.0), 0, 1))[..., None]
    cells = []
    for k in range(n):
        full = {}
        for on in (False, True):
            lay = Layers(wb, hb)
            lay.put(rim, aa(d_rim))
            lay.put(floor, aa(d_body))
            if on:
                tx = (k + 0.5) * cw * SS - wb / 2.0
                thw, thh = cw * SS / 2.0 - SS * 7.5, hb / 2.0 - SS * 6.5
                dt = rrectd(x - tx, y, thw, thh, SS * 3.0)
                ribs = SS * 1.0 * np.cos((x - tx) * 2.0 * math.pi / (SS * 4.2)) * np.clip(dt / (SS * 3.0), 0.0, 1.0)
                Ht = bev(dt, SS * 2.4, SS * 3.4) + ribs
                lay.darken(0.5 * gblur(aa(rrectd(x - tx - SS * 1.5, y - SS * 2.2, thw + SS, thh + SS, SS * 3.0)), SS * 1.6) * aa(d_body))
                lay.put(chrome(Ht, gain=0.98), aa(dt))
            im = Image.new("RGBA", (cw, ch + lbl_h), (0, 0, 0, 0))
            im.alpha_composite(down(lay.image(), n * cw, ch).crop((k * cw, 0, (k + 1) * cw, ch)), (0, 0))
            fat(im, cw / 2.0, ch + lbl_h / 2.0 + 1, labels[k], cap, INK, anchor="m", alpha=255 if on else 120)
            full[on] = im
        cells.append((full[True], full[False]))
    return cells


def tick_button(text, on, w, h, cap, seed, box=16):
    """A notebook tick box and its hand-inked legend; ticked and run over with the highlighter when selected."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rng = np.random.default_rng(seed)
    cy = h / 2.0
    tw = fat_width(text, cap, rough=0.8, seed=seed)
    lx = 6 + box + 8
    if on:
        ss = 3
        hl = Image.new("L", (w * ss, h * ss), 0)
        d = ImageDraw.Draw(hl)
        y0, y1 = cy - cap * 0.95, cy + cap * 0.95
        pts = [(lx - 6, y0 + rng.uniform(-1, 1)), (lx + tw * 0.5, y0 + rng.uniform(-1.5, 0.5)), (lx + tw + 7, y0 + rng.uniform(-1, 1)),
               (lx + tw + 9, y1 + rng.uniform(-1, 1)), (lx + tw * 0.4, y1 + rng.uniform(-0.5, 1.5)), (lx - 4, y1 + rng.uniform(-1, 1))]
        d.polygon([(px * ss, py * ss) for px, py in pts], fill=255)
        a = np.asarray(hl.filter(ImageFilter.GaussianBlur(ss * 1.2)), np.float32) / 255.0
        a = np.clip((a + 0.10 * noise(a.shape, seed + 1, ss * 1.5) - 0.42) * 6.0, 0.0, 1.0) * (0.80 + 0.12 * noise(a.shape, seed + 2, ss * 5.0))
        layer = Image.new("RGBA", (w * ss, h * ss), rgba(HILITE, 0))
        layer.putalpha(Image.fromarray((np.clip(a, 0, 1) * 215).astype(np.uint8), "L"))
        im.alpha_composite(layer.resize((w, h), Image.LANCZOS))
    bx, by = 6.0, cy - box / 2.0
    c = [(bx, by), (bx + box, by), (bx + box, by + box), (bx, by + box)]
    strokes = [(wobble(c[i], c[(i + 1) % 4], rng, 0.55, 4), 1.7) for i in range(4)]
    if on:
        strokes.append(([(bx + 2.5, cy + 0.5), (bx + box * 0.42, by + box - 2.0), (bx + box + 5.0, by - 4.5)], 2.7))
    mask = ink_lines(w, h, strokes, 0.7, seed + 3)
    layer = Image.new("RGBA", (w, h), rgba(NOTE_INK, 0))
    layer.putalpha(mask if on else mask.point(lambda v: v * 200 // 255))
    im.alpha_composite(layer)
    fat(im, lx, cy, text, cap, NOTE_INK, alpha=255 if on else 190, rough=0.8, seed=seed)
    return im


# ------------------------------------------------------------------------------------------------------------------
# Enamel, shadows, paper
# ------------------------------------------------------------------------------------------------------------------
def enamel_panel(w, h, colour, seed, radius=22, bevel=6.0, ss=2):
    """A die-cast box in gloss enamel: rounded corners, a turned-over edge that catches the light on the top and left
    and falls into shade on the bottom and right, a faint orange-peel mottle and one soft sheen across the paint."""
    wb, hb = w * ss, h * ss
    xx, yy = grid(wb, hb)
    x, y = xx - wb / 2.0, yy - hb / 2.0
    d = rrectd(x, y, wb / 2.0, hb / 2.0, radius * ss)
    Hm = bev(d, bevel * ss, bevel * ss * 0.85)
    sh, sp = shade(Hm, amb=0.60, gloss=0.62, shin=22)
    mott = 0.011 * noise((hb, wb), seed, 14.0 * ss) + 0.0035 * noise((hb, wb), seed + 1, 1.2 * ss)
    u = (xx / wb * 0.8 + yy / hb * 1.0)
    sheen = 0.022 * np.exp(-((u - 0.42) / 0.16) ** 2) + 0.014 * (1.0 - yy / hb) - 0.006
    c = np.asarray(colour, np.float32)
    rgb = c[None, None, :] * (sh * (1.0 + mott + sheen))[..., None] + sp[..., None]
    # a thin second highlight along the right-hand roll-over, as a soft box leaves on gloss paint
    edge_r = np.exp(-((d - bevel * ss * 0.55) / (ss * 1.1)) ** 2) * np.clip(x / (wb * 0.5), 0.0, 1.0) ** 6
    rgb = rgb + 34.0 * edge_r[..., None]
    arr = np.dstack([np.clip(rgb, 0, 255), aa(d) * 255.0]).astype(np.uint8)
    return down(Image.fromarray(arr, "RGBA"), w, h)


def soft_shadow(im, box, kind="ellipse", blur=6.0, alpha=110, col=(30, 54, 32), radius=0):
    """A blurred shadow shape composited onto im."""
    x0, y0, x1, y1 = box
    pad = int(blur * 3) + 2
    m = Image.new("L", (int(x1 - x0) + 2 * pad, int(y1 - y0) + 2 * pad), 0)
    d = ImageDraw.Draw(m)
    b = [pad, pad, pad + (x1 - x0), pad + (y1 - y0)]
    if kind == "ellipse":
        d.ellipse(b, fill=alpha)
    else:
        d.rounded_rectangle(b, radius=radius, fill=alpha)
    layer = Image.new("RGBA", m.size, rgba(col, 0))
    layer.putalpha(m.filter(ImageFilter.GaussianBlur(blur)))
    comp(im, layer, x0 - pad, y0 - pad)


def contact(im, cx, cy, r, lift=1.0, col=(26, 50, 28)):
    """The shadow a round part leaves on the paint: a tight dark rim under it and a wider, softer fall to the lower right."""
    soft_shadow(im, (cx - r + 3 * lift, cy - r + 6 * lift, cx + r + 5 * lift, cy + r + 9 * lift), blur=5.0 * lift + 1.5, alpha=92, col=col)
    soft_shadow(im, (cx - r + 0.5, cy - r + 1.5, cx + r + 2.0, cy + r + 3.5), blur=2.0, alpha=118, col=col)


def engraved_slot(im, cx, y, w, h, colour):
    """The value window: a slot milled into the paint (the top-left wall in shade, the bottom-right wall catching light)."""
    wb, hb = (w + 6) * SS, (h + 6) * SS
    xx, yy = grid(wb, hb)
    x, yv = xx - wb / 2.0, yy - hb / 2.0
    d = rrectd(x, yv, w * SS / 2.0, h * SS / 2.0, h * SS / 2.0)
    c = np.asarray(colour, np.float32)
    t = np.clip(d / (SS * 2.2), 0.0, 1.0)
    alb = c[None, None, :] * (1.0 - 0.17 * t[..., None])
    rgb = lit(alb, -bev(d, SS * 2.4, SS * 2.6), amb=0.48, gloss=0.5, shin=16)
    inner = gblur(aa(rrectd(x - SS * 2.2, yv - SS * 2.8, w * SS / 2.0, h * SS / 2.0, h * SS / 2.0)), SS * 2.0)
    rgb = rgb * (0.80 + 0.20 * np.clip(inner, 0, 1) + 0.0 * t)[..., None]
    arr = np.dstack([np.clip(rgb, 0, 255), aa(d + SS * 1.2) * 255.0]).astype(np.uint8)
    comp(im, down(Image.fromarray(arr, "RGBA"), w + 6, h + 6), cx - w / 2.0 - 3, y - 3)


def jack_side(w, h, nut_w, nut_h, black=False):
    """A jack on the top edge seen from the front: the threaded barrel standing up and its hex nut on the box."""
    ss = SS
    im = Image.new("RGBA", (nut_w * ss, (h + nut_h) * ss), (0, 0, 0, 0))
    xx, yy = grid(nut_w * ss, (h + nut_h) * ss)
    lay = Layers(nut_w * ss, (h + nut_h) * ss)
    # barrel: a cylinder (shade across) with threads (ripple down)
    bx = (xx - nut_w * ss / 2.0) / (w * ss / 2.0)
    cyl = np.sqrt(np.clip(1.0 - bx * bx, 0.0, 1.0))
    thread = 0.5 + 0.5 * np.cos(yy * 2.0 * math.pi / (ss * 2.6))
    if black:
        v = 20.0 + 46.0 * cyl * (0.45 + 0.55 * thread) + 60.0 * np.exp(-((bx + 0.35) / 0.16) ** 2) * thread
        rgb = v[..., None] * np.array([1.0, 1.0, 1.0], np.float32)
    else:
        v = 70.0 + 150.0 * cyl * (0.55 + 0.45 * thread) + 50.0 * np.exp(-((bx + 0.35) / 0.18) ** 2)
        rgb = np.clip(v, 0, 255)[..., None] * NICKEL
    top = aa(yy - ss * 1.0) * aa(h * ss + ss - yy)
    lay.put(rgb, aa((1.0 - np.abs(bx)) * w * ss / 2.0) * top)
    # nut: three faces
    nx = (xx - nut_w * ss / 2.0) / (nut_w * ss / 2.0)
    face = np.where(np.abs(nx) < 0.46, 226.0, np.where(nx < 0, 176.0, 128.0))
    face = face * (0.86 + 0.14 * np.cos((yy - (h + nut_h / 2.0) * ss) / (nut_h * ss) * math.pi * 0.9))
    edge = np.exp(-((np.abs(nx) - 0.46) / 0.02) ** 2)
    nrgb = np.clip(face - 70.0 * edge, 0, 255)[..., None] * NICKEL
    cut = np.clip((1.0 - np.abs(nx)) * nut_w * ss / 2.0 - np.abs(yy - (h + nut_h / 2.0) * ss) * 0.55 + nut_h * ss * 0.20, 0.0, 1.0)
    lay.put(nrgb, aa(yy - h * ss) * cut)
    return down(lay.image(), nut_w, h + nut_h)


def paper_page(im, x0, y0, x1, y1, seed, margin):
    """A pocket notebook page, top-bound with a wire spiral: mint paper, ruled lines, a margin line, the sheets under it."""
    w, h = x1 - x0, y1 - y0
    soft_shadow(im, (x0 + 4, y0 + 8, x1 + 8, y1 + 9), kind="rect", blur=8.0, alpha=150, col=(0, 0, 0), radius=10)
    d = ImageDraw.Draw(im, "RGBA")
    for k, tone in ((2, 0.80), (1, 0.90)):                                            # the sheets underneath
        d.rounded_rectangle([x0 + k * 2, y0 + k * 2, x1 + k * 2, y1 + k * 2.5], radius=9, fill=rgba(mix((0, 0, 0), PAPER, tone)))
    ss = 2
    xx, yy = grid(w * ss, h * ss)
    dd = rrectd(xx - w * ss / 2.0, yy - h * ss / 2.0, w * ss / 2.0, h * ss / 2.0, 9.0 * ss)
    c = np.asarray(PAPER, np.float32)
    tone = 1.0 + 0.012 * noise((h * ss, w * ss), seed, 30.0) + 0.010 * noise((h * ss, w * ss), seed + 1, 0.8) + 0.018 * (1.0 - yy / (h * ss)) - 0.012 * xx / (w * ss)
    rgb = c[None, None, :] * tone[..., None]
    arr = np.dstack([np.clip(rgb, 0, 255), aa(dd) * 255.0]).astype(np.uint8)
    comp(im, down(Image.fromarray(arr, "RGBA"), w, h), x0, y0)
    d = ImageDraw.Draw(im, "RGBA")
    y = NOTE_R0 + 10
    while y < y1 - 10:
        d.line([(x0 + 7, y), (x1 - 7, y)], fill=rgba(RULE, 235), width=1)
        y += NOTE_G
    d.line([(x0 + 7, NOTE_R0 - NOTE_G + 9), (x1 - 7, NOTE_R0 - NOTE_G + 9)], fill=rgba(mix(RULE, NOTE_INK, 0.35), 255), width=2)
    for mx in (x0 + margin, x0 + margin + 3):
        d.line([(mx, y0 + 34), (mx, y1 - 8)], fill=rgba(mix(RULE, (120, 160, 120), 0.6), 230), width=1)
    # the spiral: punched holes and wire loops over the top edge
    n = int((w - 30) // 22)
    step = (w - 30) / n
    strip_h = 36
    big = Image.new("RGBA", (w * SS, strip_h * SS), (0, 0, 0, 0))
    bd = ImageDraw.Draw(big)
    for k in range(n + 1):
        hx = (15 + k * step) * SS
        hy = (y0 - (y0 - 12) + 26 - 12 + 4) * SS
        bd.ellipse([hx - 4.2 * SS, hy - 4.6 * SS, hx + 4.2 * SS, hy + 4.6 * SS], fill=(12, 16, 14, 255))
        bd.ellipse([hx - 4.2 * SS, hy - 3.6 * SS, hx + 4.2 * SS, hy + 5.4 * SS], outline=(255, 255, 255, 90), width=SS // 2)
        for dx, colr in ((-1.7, (92, 96, 98)), (-0.6, (236, 238, 240)), (0.7, (150, 154, 158)), (1.6, (70, 72, 76))):
            bd.line([(hx + dx * SS, 3 * SS), (hx + dx * SS, hy + 1.5 * SS)], fill=colr + (255,), width=int(SS * 1.2))
        bd.ellipse([hx - 2.4 * SS, 1.5 * SS, hx + 2.4 * SS, 6 * SS], fill=(196, 200, 204, 255))
    comp(im, down(big, w, strip_h), x0, y0 - 9)


# ------------------------------------------------------------------------------------------------------------------
# The pages
# ------------------------------------------------------------------------------------------------------------------
def backdrop():
    xx, yy = grid(W, HT)
    t = yy / HT
    v = 1.0 - 0.22 * ((xx / W - 0.5) ** 2 * 1.6 + (t - 0.45) ** 2)
    top, bot = np.asarray(BG_TOP, np.float32), np.asarray(BG_BOT, np.float32)
    rgb = (top[None, None, :] * (1.0 - t)[..., None] + bot[None, None, :] * t[..., None]) * v[..., None]
    rgb = rgb + 1.2 * noise((HT, W), 91, 0.7)[..., None]
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), np.full((HT, W), 255.0)]).astype(np.uint8), "RGBA")


def face_labels(im, x, y, lines, cap=LBL_CAP, pitch=None):
    """One to three label lines stacked, centred on y, to the right of a knob."""
    pitch = pitch or cap * 1.34
    y0 = y - pitch * (len(lines) - 1) / 2.0
    for i, t in enumerate(lines):
        fat(im, x, y0 + i * pitch, t, cap)


def maker_stamp(im, cx, cy, small=False):
    """Where a maker's mark would sit: the tally mark and GREASYCRATEZ, stamped in the label ink."""
    tally(im, cx, cy - 13, 30 if not small else 26, INK, 5, seed=31, alpha=235, rough=0.9)
    fat(im, cx, cy + 20, "GREASYCRATEZ", 11, INK, anchor="m", alpha=235, track=1.2, weight=600)


def ours_stamp(im, cx, cy):
    """OURS, as an inspection stamp: a ruled box, a little off square, the ink not quite even."""
    w, h = 118, 46
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rng = np.random.default_rng(77)
    c = [(9, 7), (w - 9, 7), (w - 9, h - 7), (9, h - 7)]
    mask = ink_lines(w, h, [(wobble(c[i], c[(i + 1) % 4], rng, 0.4, 4), 2.6) for i in range(4)], 0.9, 78)
    box = Image.new("RGBA", (w, h), rgba(INK, 0))
    box.putalpha(mask)
    lay.alpha_composite(box)
    fat(lay, w / 2.0, h / 2.0, "OURS", 17, INK, anchor="m", track=4.0, rough=0.9, seed=79)
    a = np.asarray(lay.getchannel("A"), np.float32) * (0.80 + 0.20 * np.clip(noise((h, w), 80, 1.4) * 1.6 + 0.55, 0, 1))
    lay.putalpha(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L"))
    lay = lay.rotate(4.0, resample=Image.BICUBIC, expand=True)
    comp(im, lay, cx - lay.width / 2.0, cy - lay.height / 2.0)


def draw_face(im):
    """The pedal: jacks on the top edge, the enamel box, the print, and every part's shadow."""
    # jacks first: the box covers their feet
    for fx, bw, bh, nw, nh, black in ((0.755, 28, 10, 40, 7, False), (0.625, 34, 13, 48, 8, False), (0.280, 44, 14, 58, 8, True)):
        j = jack_side(bw, bh, nw, nh, black)
        comp(im, j, FACE_X + FACE_W * fx - nw / 2.0, FACE_Y + 3 - (bh + nh))
    side = jack_side(34, 14, 40, 6, True).rotate(-90, expand=True)
    comp(im, side, FACE_X + FACE_W - 5, FACE_Y + FACE_H * 0.61 - 20)
    soft_shadow(im, (FACE_X + 5, FACE_Y + 10, FACE_X + FACE_W + 9, FACE_Y + FACE_H + 8), kind="rect", blur=9.0, alpha=165, col=(0, 0, 0), radius=24)
    comp(im, enamel_panel(FACE_W, FACE_H, MINT, 21), FACE_X, FACE_Y)
    for y in ROWS:
        contact(im, KCX, y + 1, KNOB * 0.46, 1.25)
    for x in TOG_X:
        contact(im, x, TOG_Y, TOG * 0.47, 0.6)
    contact(im, LED_X, LED_Y, LED * 0.42, 0.5)
    contact(im, REC_X, REC_Y, REC * 0.42, 0.5)
    for x in FOOT_X:
        contact(im, x, FOOT_Y, FS * 0.48, 0.9)
    face_labels(im, LBL_X, ROWS[0], ["MIX"])
    face_labels(im, LBL_X, ROWS[1], ["DIR 1"])
    face_labels(im, LBL_X, ROWS[2], ["LEN B", "LEN S", "DIR 2"])
    face_labels(im, LBL_X, ROWS[3], ["FBK", "RAND", "DIR 3"])
    for x, t in zip(TOG_X, ("M", "Q", "E")):
        fat(im, x, ROWS[1], t, LBL_CAP, anchor="m")
    fat(im, REC_X + REC // 2 + 4, REC_Y, "REC", 15)
    fat(im, FOOT_X[0], FOOT_LBL_Y, "TAP", 15, anchor="m")
    fat(im, FOOT_X[1], FOOT_LBL_Y, "ENGAGE", 15, anchor="m")
    maker_stamp(im, FACE_X + 286, 92)


STRIP_ROWS = dict(level=ROWS[0], cap=222, sync=330, trans=452, stamp=566)


def draw_strip(im):
    """Ours: a slim panel in the pedal's own enamel (its side, a touch more in shade), stamped OURS."""
    soft_shadow(im, (STRIP_X + 5, FACE_Y + 10, STRIP_X + STRIP_W + 9, FACE_Y + FACE_H + 8), kind="rect", blur=9.0, alpha=165, col=(0, 0, 0), radius=24)
    comp(im, enamel_panel(STRIP_W, FACE_H, MINT_SIDE, 22), STRIP_X, FACE_Y)
    d = ImageDraw.Draw(im, "RGBA")
    # the lid seam of the box, seen from the side: a fine groove down the right-hand edge
    gx = STRIP_X + STRIP_W - 15
    d.line([(gx, FACE_Y + 16), (gx, FACE_Y + FACE_H - 16)], fill=(60, 88, 58, 150), width=1)
    d.line([(gx + 1, FACE_Y + 16), (gx + 1, FACE_Y + FACE_H - 16)], fill=(214, 236, 206, 120), width=1)
    contact(im, STRIP_X + 48, STRIP_ROWS["level"] + 1, KNOB * 0.46, 1.25)
    face_labels(im, STRIP_X + 92, STRIP_ROWS["level"], ["LEVEL"])
    fat(im, SCX - 4, STRIP_ROWS["cap"] - 20, "CAPTURE", 15, anchor="m")
    fat(im, SCX - 4, STRIP_ROWS["sync"] - 20, "SYNC", 15, anchor="m")
    fat(im, SCX - 4, STRIP_ROWS["trans"] - 20, "TRANSCEND", 15, anchor="m")
    contact(im, SCX - 4 - 46, STRIP_ROWS["trans"] + 28, TOG * 0.47, 0.6)
    ours_stamp(im, SCX - 4, STRIP_ROWS["stamp"])


def wrap(text, fnt, maxw):
    words, lines, cur = text.split(" "), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if cur and text_width(t, fnt) > maxw:
            lines.append(cur)
            cur = wd
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


class Note:
    """Writes on the ruled lines of a notebook page."""

    def __init__(self, im, x0, x1, margin):
        self.im, self.x0, self.x1, self.margin = im, x0, x1, margin
        self.tx = x0 + margin + 13
        self.maxw = x1 - 14 - self.tx
        self.body = font(FONT_MED, 16)
        self.lead = font(FONT_SEMI, 16)
        self.d = ImageDraw.Draw(im, "RGBA")
        self.count = 0

    def y(self, row):
        return NOTE_R0 + NOTE_G * row

    def mark(self, row):
        """The next tally in the margin (the sections are counted off, one to five)."""
        self.count += 1
        tally(self.im, self.x0 + self.margin / 2.0 + 1, self.y(row) + 1, 17, NOTE_INK, self.count, seed=40 + self.count, rough=0.8, weight=0.13)

    def dot(self, x, row, colour):
        y = self.y(row)
        self.d.ellipse([x, y - 6, x + 12, y + 6], fill=rgba(colour), outline=rgba(mix(colour, (0, 0, 0), 0.45)), width=1)
        return 18

    def heading(self, row, text, dots=()):
        x = self.tx
        for c in dots:
            x += self.dot(x, row, c)
        fat(self.im, x, self.y(row) + 1, text, 14, NOTE_INK, rough=0.8, seed=60 + row)

    def line(self, row, text, lead=None, x=None, fnt=None, dot=None):
        x = self.tx if x is None else x
        y = self.y(row) + 9 - 21
        if dot:
            x += self.dot(x, row, dot) - 2
        if lead:
            self.d.text((x, y), lead, font=self.lead, fill=rgba(NOTE_INK))
            x += text_width(lead, self.lead) + 7
        self.d.text((x, y), text, font=fnt or self.body, fill=rgba(NOTE_INK))

    def para(self, row, text, lead=None):
        """A paragraph wrapped to the page; returns the next free row."""
        first = self.maxw - (text_width(lead, self.lead) + 7 if lead else 0)
        lines = wrap(text, self.body, first)
        if len(lines) > 1:
            rest = wrap(" ".join(lines[1:]), self.body, self.maxw)
            lines = lines[:1] + rest
        for i, t in enumerate(lines):
            self.line(row + i, t, lead if i == 0 else None)
        return row + len(lines)


def note_header(im, x0, x1, sub, page):
    fat(im, x0 + 20, 50, "TALLYZ", 23, NOTE_INK, rough=0.8, seed=51, track=4.0)
    wname = fat_width("TALLYZ", 23, rough=0.8, seed=51, track=4.0)
    tally(im, x0 + 20 + wname + 32, 50, 27, NOTE_INK, 5, seed=52, rough=0.8)
    d = ImageDraw.Draw(im, "RGBA")
    hf = font(FONT_HAND, 23)
    d.text((x0 + 20 + wname + 66, 34), sub, font=hf, fill=rgba(NOTE_SOFT))
    pf = font(FONT_HAND, 19)
    d.text((x1 - 16 - text_width(page, pf), 38), page, font=pf, fill=rgba(NOTE_SOFT))


M_ROW, Q_ROW = 4, 10
NOTE_MARGIN = 54
NOTE_TX = NOTE_X + NOTE_MARGIN + 13
M_X0, M_W = NOTE_TX + 34, 180
Q_X0, Q_W = NOTE_TX + 30, 92
TICK_H = 2 * NOTE_G - 10


def tick_y(row):
    return NOTE_R0 + NOTE_G * row - NOTE_G // 2 + 5


def draw_notebook(im):
    x0, x1 = NOTE_X, W - 12
    paper_page(im, x0, NOTE_Y0, x1, NOTE_Y1, 61, NOTE_MARGIN)
    note_header(im, x0, x1, "what the controls do", "p. 1")
    n = Note(im, x0, x1, NOTE_MARGIN)
    blue, yel, gry = KNOB_COLS["blue"], KNOB_COLS["yellow"], KNOB_COLS["grey"]
    n.mark(0)
    n.heading(0, "DIR 1", (blue,))
    n.line(1, "Speed and direction of the read head, in every mode.")
    n.line(2, "Right of centre plays forward, left plays backward, the middle stops.")
    n.line(3, "One octave each way. Q snaps it to musical steps (a unison sits at 3 and 9 o'clock).")
    n.mark(M_ROW)
    fat(im, n.tx, n.y(M_ROW) + NOTE_G / 2.0 + 1, "M", 19, NOTE_INK, rough=0.8, seed=62)
    small = font(FONT_MED, 15)
    cols = ((("LEN B", "the ring, ten steps,", yel), (None, "each half the last", None), ("FBK", "how much of the", gry), (None, "read goes back in", None)),
            (("LEN S", "length of a slice", yel), (None, "", None), ("RAND", "where a slice may", gry), (None, "begin, from the start", None)),
            (("DIR 2", "2nd head's speed", yel), ("E", "how many heads play", None), ("DIR 3", "3rd head's speed", gry), (None, "", None)))
    for c, rows in enumerate(cols):
        for r, (lead, text, dot) in enumerate(rows):
            if text:
                n.line(M_ROW + 2 + r, text, lead, x=M_X0 + c * M_W + (0 if dot or lead else 16), fnt=small, dot=dot)
    n.mark(Q_ROW)
    fat(im, n.tx, n.y(Q_ROW) + NOTE_G / 2.0 + 1, "Q", 19, NOTE_INK, rough=0.8, seed=63)
    n.line(Q_ROW + 2, "Snaps every speed to a scale: semitones, whole tones, diminished, augmented, fifths.")
    r = Q_ROW + 3
    n.mark(r)
    n.heading(r, "REC . TAP . ENGAGE")
    n.line(r + 1, "Mode 1: on = the write head stops, the ring loops.", "REC")
    n.line(r + 2, "Modes 2 / 3, Capture Foot: on records, off plays it back.")
    n.line(r + 3, "Capture Auto: the last 4 / 8 s are always there; on freezes them.")
    n.line(r + 4, "left foot. Mode 1 jumps the read head ahead; Modes 2 / 3 cancel the loop.", "TAP")
    n.line(r + 5, "right foot. The effect on or off; the lamp shows it.", "ENGAGE")
    r += 6
    n.mark(r)
    n.heading(r, "OURS")
    n.line(r + 1, "Foot: hold REC to sample, the pedal's way. Auto: always listening.", "CAPTURE")
    n.line(r + 2, "MPC: lengths and the sequencer follow the tempo.", "SYNC")
    n.line(r + 3, "Keep: a mode change or a new LEN B keeps the buffer.", "TRANSCEND")


HID_GUIDE = [
    ("TRIG SENS . JUMP", ("Mode 1, the pedal's Q-up layer. A hit above the threshold makes the read head jump ahead by JUMP x the ring. "
                          "Fully right = off. TAP does the same by hand.",)),
    ("LFO RATE . DEPTH", ("Mode 1. A slow sine on the head speed, up to half an octave. Depth 0 = off.",)),
    ("FILTER", ("Mode 1. A low-pass in the feedback path: the repeats get darker. Fully right is open.",)),
    ("SEQ TEMPO . VAR . HEADS", ("Mode 3. A random step sequencer on the heads' speeds. Heads: off / head 3 / heads 2-3 / all three.",
                                 "Var is how far a step may move a head (semitones, snapped by Q).")),
    ("HEAD 1 . 2 . 3  /  HEADS", ("Mode 3. The volume of each head, and how many of them play (the E switch).",)),
]

HID_NAMES = ((("TRIG SENS", "MODE 1 . Q UP"), ("JUMP", "HOW FAR AHEAD"), ("LFO RATE", "ON DIR 1"), ("LFO DEPTH", "0 = OFF")),
             (("FILTER", "IN THE FEEDBACK"), ("SEQ TEMPO", "MODE 3 . Q UP"), ("SEQ VAR", "STEP SIZE"), ("SEQ HEADS", "WHICH HEADS STEP")),
             (("HEAD 1", "MODE 3 . Q DOWN"), ("HEAD 2", "VOLUME"), ("HEAD 3", "VOLUME"), None))
HEADS_CW, HEADS_CH = 50, 34


def draw_hidden_face(im):
    """The secondary layers: the same enamel and hardware on a wide panel, three columns of four."""
    soft_shadow(im, (HID_X + 5, FACE_Y + 10, HID_X + HID_W + 9, FACE_Y + FACE_H + 8), kind="rect", blur=9.0, alpha=165, col=(0, 0, 0), radius=24)
    comp(im, enamel_panel(HID_W, FACE_H, MINT, 23), HID_X, FACE_Y)
    d = ImageDraw.Draw(im, "RGBA")
    sub = font(FONT_SEMI, 15)
    for col in range(3):
        for r in range(4):
            nm = HID_NAMES[col][r]
            if nm:
                contact(im, HID_COLX[col] + 50, HID_ROWS[r] + 1, KNOB * 0.46, 1.25)
                x = HID_COLX[col] + 90
                fat(im, x, HID_ROWS[r] - 11, nm[0], 15)
                tracked(d, (x + 1, HID_ROWS[r] + 14), nm[1], sub, rgba(INK_SOFT), track=0.6, anchor="lm")
    for i in (1, 2):                                                   # a scribed line between the columns
        xx = int((HID_COLX[i] - 6 + hid_right(i - 1) + 8) / 2)
        d.line([(xx, FACE_Y + 26), (xx, FACE_Y + FACE_H - 26)], fill=(60, 88, 58, 120), width=1)
        d.line([(xx + 1, FACE_Y + 26), (xx + 1, FACE_Y + FACE_H - 26)], fill=(214, 236, 206, 110), width=1)
    hx = HID_COLX[2] + 12
    fat(im, hx, HID_ROWS[3] - 36, "HEADS", 15)
    tracked(d, (hx + fat_width("HEADS", 15) + 10, HID_ROWS[3] - 35), "THE E SWITCH", sub, rgba(INK_SOFT), track=1.0, anchor="lm")
    maker_stamp(im, HID_X + HID_W - 96, FACE_Y + FACE_H - 62, small=True)


def draw_hidden_notebook(im):
    x0, x1 = HID_NOTE_X, W - 12
    paper_page(im, x0, NOTE_Y0, x1, NOTE_Y1, 62, 46)
    note_header(im, x0, x1, "the secondary layers", "p. 2")
    n = Note(im, x0, x1, 46)
    row = 0
    for head, paras in HID_GUIDE:
        n.mark(row)
        n.heading(row, head)
        row += 1
        for t in paras:
            row = n.para(row, t)
        row += 1
    return row


def draw_pedal_tab():
    im = backdrop()
    draw_face(im)
    draw_strip(im)
    draw_notebook(im)
    return im


def draw_hidden_tab():
    im = backdrop()
    draw_hidden_face(im)
    draw_hidden_notebook(im)
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
KPAD = 10                          # a knob cell reaches this far left of the knob (the value slot is wider than the knob)


def knob_w(param, cx, cy, colour="grey", base=MINT, lw=14):
    """lw: width of the printed label zone to the right of the knob, which the cell includes (knob, label and value slot
    are one component, so a Q-Link frame around the cell encloses the printed name evenly)."""
    return dict(kind="knob", param=param, cx=cx, cy=cy, size=KNOB, strip="knob_%s.png" % colour, pill=SLOT_DY, pw=SLOT_W,
                cw=KPAD + KNOB + int(math.ceil(lw)), kx=KPAD, vcol=SLOT_TEXT, base=base)


def radio(param, texts, x, y, w, h, prefix, style, **kw):
    """One touch key per choice (a radio group on a choice parameter)."""
    return [dict(kind="legend", param=param, idx=k, n=len(texts), x=x + k * w, y=y, w=w, h=h, img="%s_%d" % (prefix, k), text=t,
                 style=style, **kw) for k, t in enumerate(texts)]


LEV_TOP = 36                       # the lever cell reaches up over the printed M / Q / E letter


def lever_w(param, cx, cy, strip, frames):
    return dict(kind="lever", param=param, cx=cx, cy=cy, size=TOG, strip=strip, frames=frames, top=LEV_TOP)


def pedal_widgets():
    wg = []
    for p, y, col in zip(("Mix", "Dir 1", "Len / Dir 2", "Fbk / Rand / Dir 3"), ROWS, KNOB_ORDER):
        wg.append(knob_w(p, KCX, y, col, lw=label_right() - (KCX + KNOB / 2.0)))
    # the right-hand half of the face: M, Q, E toggles, the lamp, the REC lamp key, the two footswitches
    wg.append(lever_w("Mode", TOG_X[0], TOG_Y, "tog_v3.png", 3))
    wg.append(lever_w("Quantize", TOG_X[1], TOG_Y, "tog_v6.png", 6))
    wg.append(lever_w("Heads", TOG_X[2], TOG_Y, "tog_v3.png", 3))
    wg.append(dict(kind="led", param="Engage", cx=LED_X, cy=LED_Y, size=LED, strip="led_amber.png", frames=2))
    wg.append(dict(kind="pill", param="Record", idx=1, n=1, x=REC_X - REC // 2, y=REC_Y - REC // 2, w=REC, h=REC, img="rec"))
    wg.append(dict(kind="pill", param="Tap", idx=1, n=1, x=FOOT_X[0] - FS // 2, y=FOOT_Y - FS // 2, w=FS, h=FS, img="stomp_tap"))
    wg.append(dict(kind="pill", param="Engage", idx=1, n=1, x=FOOT_X[1] - FS // 2, y=FOOT_Y - FS // 2, w=FS, h=FS, img="stomp_eng"))
    # the strip (ours)
    wg.append(knob_w("Level", STRIP_X + 48, STRIP_ROWS["level"], "ivory", MINT_SIDE,
                 lw=STRIP_X + 92 + fat_width("LEVEL", LBL_CAP) - (STRIP_X + 48 + KNOB / 2.0)))
    wg += radio("Capture", ("FOOT", "AUTO"), SCX - 4 - 60, STRIP_ROWS["cap"], 60, 34 + 22, "sl_cap", "slide")
    wg += radio("Sync", ("FREE", "MPC"), SCX - 4 - 60, STRIP_ROWS["sync"], 60, 34 + 22, "sl_sync", "slide")
    wg.append(dict(kind="pill", param="Transcend", idx=1, n=1, x=SCX - 4 - 72, y=STRIP_ROWS["trans"], w=144, h=56, img="tr_keep"))
    # the notebook: the mode and the scale, ticked
    wg += radio("Mode", ("1 DELAY", "2 SLICER", "3 LOOPER"), M_X0, tick_y(M_ROW), M_W, TICK_H, "tk_mode", "tick", cap=14)
    wg += radio("Quantize", ("NONE", "SEMI", "TONE", "DIM", "AUG", "5THS"), Q_X0, tick_y(Q_ROW), Q_W, TICK_H, "tk_quant", "tick", cap=11)
    return wg


def hid_right(i):
    """Right-hand edge of the printed names (and captions) of HIDDEN column i."""
    sub = font(FONT_SEMI, 15)
    x = HID_COLX[i] + 90
    r_ = max(x + max(fat_width(nm[0], 15), text_width(nm[1], sub, 0.6)) for nm in HID_NAMES[i] if nm)
    if i == 2:
        hx = HID_COLX[2] + 12
        r_ = max(r_, hx + fat_width("HEADS", 15) + 10 + text_width("THE E SWITCH", sub, 1.0))
    return r_ + 2


def hidden_widgets():
    wg = []
    cols = (("Trig Sens", "Jump", "LFO Rate", "LFO Depth"), ("Filter", "Seq Tempo", "Seq Var", "Seq Heads"), ("Head 1", "Head 2", "Head 3"))
    for col, names in enumerate(cols):
        for p, y, kc in zip(names, HID_ROWS, KNOB_ORDER):
            wg.append(knob_w(p, HID_COLX[col] + 50, y, kc, lw=hid_right(col) - (HID_COLX[col] + 50 + KNOB / 2.0)))
    wg += radio("Heads", ("1", "2", "3"), HID_COLX[2] + 12, HID_ROWS[3] - 18, HEADS_CW, HEADS_CH + 22, "sl_heads", "slide")
    return wg


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_def(strip, size, vcol, pill_dy, pw, cw, kx):
    """Knob + value readout. The cell is the knob plus a strip below it (the printed name is in the background)."""
    w = cw
    h = size + pill_dy + VAL_H
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcol), 21.0), "%d %d %d %d" % (kx + size // 2 - pw // 2, size + pill_dy - 1, pw, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000"), w, h


def lever_def(strip, size, frames, drag="Vertical"):
    children = [focus_child(size, size + LEV_TOP),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag=drag), "0 %d %d %d" % (LEV_TOP, size, size),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay", double_click=False), children, "00000000")


cell_defs_size = {}


def cell_name(wd):
    return "knob_%s_%d_%d_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], wd["pw"], wd["cw"])


def build_tui(tabs_spec, cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff141a18"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            if k == "knob":
                name = cell_name(wd)
                cw, chh = cell_defs_size[name]
                ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - wd["size"] // 2 - wd["kx"], wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
            elif k == "lever":
                size = wd.get("size", TOG)
                name = "lever_%s" % wd["strip"].split(".")[0]
                ch.append(entry(p + " lever", name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - size // 2, wd["cy"] - size // 2 - LEV_TOP, size, size + LEV_TOP), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                nm = "%s %d" % (p, wd["idx"]) if wd["n"] > 1 or p == "Tap" else p
                if k == "legend" and wd.get("style") == "tick":
                    nm += " tick"
                ch.append(entry(nm, "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k == "led":
                s = wd["size"]
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                                remap=remap))
        return ch

    tabs = []
    for name, fk, bg, widgets, rects in tabs_spec:
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), "ff141a18", bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 2), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, "ff141a18", bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        return wd["cx"] - wd["size"] // 2 - wd["kx"], wd["cy"] - wd["size"] // 2, wd["cw"], wd["size"] + wd["pill"] + VAL_H
    if k == "lever":
        s = wd.get("size", TOG)
        return wd["cx"] - s // 2, wd["cy"] - s // 2 - LEV_TOP, s, s + LEV_TOP
    if k in ("led",):
        s = wd.get("size", TOG)
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def rect_of(boxes, gap=8):
    l = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in boxes) - gap
    r = max(b[0] + b[2] for b in boxes) + gap
    btm = max(b[1] + b[3] for b in boxes) + gap
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def label_right():
    """Right-hand ink edge of the widest label beside the face knobs."""
    return LBL_X + max(fat_width(t, LBL_CAP) for t in ("MIX", "DIR 1", "LEN B", "LEN S", "DIR 2", "FBK", "RAND", "DIR 3"))


def pedal_qrects():
    """Three vertical frames that enclose their controls AND their printed labels, and never touch one another.
    A: the knob column with the labels beside it. B: the right-hand half of the face (the toggles with their M Q E
    captions, the lamp, the REC lamp key, the ENGAGE footswitch and its caption). C: the strip's controls.
    TAP (the left footswitch) and the notebook's tick boxes are touch keys outside the frames."""
    pw = pedal_widgets()
    a = [widget_box(w) for w in pw if w["kind"] == "knob" and w["cx"] == KCX]
    b = [widget_box(w) for w in pw if w["kind"] in ("lever", "led")]
    b += [widget_box(w) for w in pw if w["kind"] == "pill" and w["param"] in ("Record", "Engage")]
    b += [(REC_X + REC // 2 + 4, REC_Y - 9, int(fat_width("REC", 15)) + 1, 18),
          (int(FOOT_X[1] - fat_width("ENGAGE", 15) / 2), FOOT_LBL_Y - 9, int(fat_width("ENGAGE", 15)) + 1, 18)]
    c = [widget_box(w) for w in pw if w["param"] in ("Level", "Capture", "Sync", "Transcend")]
    c += [(int(SCX - 4 - fat_width("TRANSCEND", 15) / 2), STRIP_ROWS["trans"] - 29, int(fat_width("TRANSCEND", 15)) + 1, 18)]
    return [rect_of(a, 7), rect_of(b, 7), rect_of(c, 7)]


def hidden_qrects():
    hw = hidden_widgets()
    rects = []
    for i in range(3):
        cx0 = HID_COLX[i]
        boxes = [widget_box(w) for w in hw if w["kind"] == "knob" and abs(w["cx"] - (cx0 + 50)) < 2]
        names = [nm[0] for nm in HID_NAMES[i] if nm]
        if i == 2:
            boxes += [widget_box(w) for w in hw if w["kind"] == "legend"]
        rects.append(rect_of(boxes, 8))
    return rects


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    face = [["Mix", "Dir 1", "Len / Dir 2", "Fbk / Rand / Dir 3"], ["Mode", "Quantize", "Record", "Engage"],
            ["Level", "Capture", "Sync", "Transcend"]]
    hidden = [["Trig Sens", "Jump", "LFO Rate", "LFO Depth"], ["Filter", "Seq Tempo", "Seq Var", "Seq Heads"],
              ["Head 1", "Head 2", "Head 3", "Heads"]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(face))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(hidden))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap([["Mix", "Dir 1", "Len / Dir 2", "Fbk / Rand / Dir 3"], ["Mode", "Quantize", "Level", "Trig Sens"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 0.5, "Mix": 0.35, "Dir 1": 0.75, "Len / Dir 2": 0.6, "Fbk / Rand / Dir 3": 0.25, "Mode": 0, "Quantize": 1,
        "Record": 0, "Engage": 1, "Trig Sens": 1.0, "Jump": 0.5, "LFO Rate": 0.3, "LFO Depth": 0.0, "Filter": 1.0, "Seq Tempo": 0.5,
        "Seq Var": 0.5, "Seq Heads": 0.0, "Head 1": 1.0, "Head 2": 1.0, "Head 3": 1.0, "Heads": 2, "Transcend": 0, "Capture": 1, "Sync": 1}
DEMO_TEXT = {"Level": "+0.0 dB", "Mix": "35 %", "Dir 1": "Fwd +0.0 st", "Len / Dir 2": "1.00 s", "Fbk / Rand / Dir 3": "25 %",
             "Trig Sens": "Off", "Jump": "50 %", "LFO Rate": "0.43 Hz", "LFO Depth": "Off", "Filter": "Open", "Seq Tempo": "1/16",
             "Seq Var": "12.0 st", "Seq Heads": "Off", "Head 1": "100 %", "Head 2": "100 %", "Head 3": "100 %"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    return float(v)


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k == "lever":
            s = wd.get("size", TOG)
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "led":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
    for q in (qrects or []):
        x, y, w, h = map(int, q.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def strip_of(frames_):
    s = frames_[0].width
    out = Image.new("RGBA", (s, s * len(frames_)), (0, 0, 0, 0))
    for i, f in enumerate(frames_):
        out.paste(f, (0, i * s))
    return out


def transcend_img(tog_frames, on):
    """TRANSCEND: one of the pedal's own toggles with its two legends; up = KEEP (the buffer), down = CLEAR."""
    im = Image.new("RGBA", (144, 56), (0, 0, 0, 0))
    im.alpha_composite(tog_frames[2 if on else 0], (0, 2))
    fat(im, 62, 16, "KEEP", 13, INK, alpha=255 if on else 110)
    fat(im, 62, 41, "CLEAR", 13, INK, alpha=110 if on else 255)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    pw, hw = pedal_widgets(), hidden_widgets()
    for nm, st in knob_strips(KNOB, KNOB_COLS).items():
        save("knob_%s.png" % nm, st)
    tog3 = toggle_frames(TOG, [1, 0, -1], rot=8.0)
    save("tog_v3.png", strip_of(tog3))
    save("tog_v6.png", strip_of(toggle_frames(TOG, [1, 0.6, 0.2, -0.2, -0.6, -1], rot=26.0)))
    tap = stomp_img(FS, rot=0.0)
    save("stomp_tap_off.png", tap)
    save("stomp_tap_on.png", tap)                    # TAP is momentary: any touch fires it, the switch does not stay down
    save("stomp_eng_off.png", stomp_img(FS, rot=14.0))
    save("stomp_eng_on.png", stomp_img(FS, rot=14.0, pressed=True))
    save("led_amber.png", strip_of(lamp_frames(LED, [None, LAMP], (203, 196, 180))))
    rec = lamp_frames(REC, [None, REC_RED], (112, 26, 22))
    save("rec_off.png", rec[0])
    save("rec_on.png", rec[1])
    save("tr_keep_off.png", transcend_img(tog3, False))
    save("tr_keep_on.png", transcend_img(tog3, True))
    groups = {}
    for wd in pw + hw:
        if wd["kind"] == "legend":
            groups.setdefault(wd["img"].rsplit("_", 1)[0], []).append(wd)
    for prefix, wds in groups.items():
        if wds[0]["style"] == "slide":
            cells = slide_cells(len(wds), wds[0]["w"], wds[0]["h"] - 22, [w_["text"] for w_ in wds])
            for wd, (on, off) in zip(wds, cells):
                save(wd["img"] + "_on.png", on)
                save(wd["img"] + "_off.png", off)
        else:
            for wd in wds:
                for on in (0, 1):
                    save(wd["img"] + ("_on.png" if on else "_off.png"),
                         tick_button(wd["text"], on, wd["w"], wd["h"], wd["cap"], 200 + 7 * wd["idx"] + len(prefix)))

    bg_pedal, bg_hidden = draw_pedal_tab(), draw_hidden_tab()
    # Value slots are milled into the backgrounds (an Image widget under the value label was not drawn on the MPC)
    for bg, widgets in ((bg_pedal, pw), (bg_hidden, hw)):
        for wd in widgets:
            if wd["kind"] == "knob":
                engraved_slot(bg, wd["cx"], wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pill"], wd["pw"], VAL_H, wd["base"])
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_hidden.png", bg_hidden)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in pw + hw:
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["vcol"], wd["pill"], wd["pw"], wd["cw"], wd["kx"])
                cell_defs[name] = cd
                cell_defs_size[name] = (cw, chh)
        if wd["kind"] == "lever":
            name = "lever_%s" % wd["strip"].split(".")[0]
            cell_defs[name] = lever_def(wd["strip"], wd.get("size", TOG), wd["frames"])
    tui = build_tui([("PEDAL", 0, "bg_pedal.png", pw, pedal_qrects()), ("HIDDEN", 1, "bg_hidden.png", hw, hidden_qrects())], cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, pw, pedal_qrects()), ("HIDDEN", bg_hidden, hw, hidden_qrects())):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Tallyz - %s.png" % name))
            render_preview(bg, wg, assets, None).convert("RGB").save(os.path.join(a.preview, "Tallyz - %s (clean).png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Tallyz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
