#!/usr/bin/env python3
"""Tallyz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

0.2.0 (reskin 2026-12-14): the house 3D pedal route (Howlz / Junkz / Chirpz / Rockz). tools/render_pedal.py bakes, in
Blender, a path-traced plate per page: a mint enamel pedal on a warm oak tabletop, with real fluted knobs, mini
toggles, lamps and footswitches (and, on the PEDAL page, the deck: the pedal's own lid lying beside it); face_paint.py
paints the lettering that is laid on the boxes, make_wood.py the boards. The checked-in results are in tools/chassis/
(plate_<page>.png, anchors_<page>.json, tog_<key>_<k>.png). This script draws only what moves, on top of the plate:
white pointer lines on the rendered knobs (turned in the plate's own perspective), the mini toggles' rendered
positions, the lit lamps and footswitch feedback, the slide switches, and the notebook pages lying on the table.

Ours, and marked as ours: the tally mark and the Greasy.wtf mark on the pedal, a deck stamped OURS with LEVEL, CAPTURE,
SYNC and TRANSCEND, and a pocket notebook page that explains the controls (live: the mode and the scale are ticked on it
with a highlighter; those are the Mode and Quantize touch keys). No brand, logo, product name or artwork of the real
pedal anywhere. Lettering is built from OFL fonts (Montserrat, Barlow Semi Condensed, Sedgwick Ave).

Three tabs (function keys), every Q-Link bank a vertical column of four read top to bottom:
  PEDAL   column A  MIX, DIR 1, LEN / DIR 2, FBK / RAND / DIR 3          (the pedal's four knobs)
          column B  MODE toggle, QUANTIZE toggle, REC lamp key, ENGAGE footswitch   (the E toggle sits beside them)
          column C  ours (the deck): LEVEL, CAPTURE (Foot / Auto), SYNC (Free / MPC), TRANSCEND
          free      TAP is the left footswitch (a touch key); Mode and Quantize tick boxes on the notebook
  HIDDEN  the pedal's secondary layers, each control its own knob, on a wide panel of the same enamel
  BENT    the circuit-bent memory board (tools/bent_board.py, shared by the family; tools/bent_spec.py)

Q-Links.json is unchanged from 0.1.x (same banks, same order).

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
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import face_geom as G  # noqa: E402

CHASSIS = os.path.join(HERE, "chassis")


# ------------------------------------------------------------------------------------------------------------------
# Palette, sampled from the reference photo (briefs/Tallyz-ref/photo_front.jpg; reference only, never shipped)
# ------------------------------------------------------------------------------------------------------------------
MINT = G.MINT                 # the enamel
MINT_SIDE = G.MINT_SIDE       # the deck (the box's side, a touch more in shade)
INK = (16, 18, 16)            # the black print
INK_SOFT = (44, 66, 44)       # small captions on the enamel
SLOT_TEXT = (22, 36, 24)      # live values in the milled slots
KNOB_COLS = G.KNOB_RGB
KNOB_LINE = {"ivory": (30, 30, 28)}             # pointer colour (white unless listed)
KNOB_ORDER = G.KNOB_ORDER
NICKEL = np.array([1.0, 0.975, 0.93], np.float32)
PAPER = (231, 241, 224)       # the notebook: the same mint, as paper
RULE = (178, 207, 174)
NOTE_INK = (24, 34, 28)
NOTE_SOFT = (84, 110, 88)
HILITE = (250, 212, 64)       # the highlighter (the yellow knob's colour)
LAMP = (255, 178, 70)         # the engage lamp, lit
REC_RED = (255, 58, 44)
W, HT = G.PAGE_W, G.PAGE_H
SS = 4

LBL_CAP = 16                      # cap height of the fat letter on the face
VAL_H = 22                        # live value label height
SLOT_PX = 96                      # live value label width
NOTE_X = 638
NOTE_Y0, NOTE_Y1 = 14, 614
NOTE_G = 23                       # ruled line pitch
NOTE_R0 = 86                      # centre of text row 0
HID_NOTE_X = 790
KF_W, KF_H = 64, 76               # a knob's pointer frame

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

def slide_cells(n, cw, ch, labels, cap=12, lbl_h=22, base=MINT):
    """An n-position slide switch let into the enamel, cut into n touch cells: cell k "on" shows the ribbed nickel
    thumb in its part of the slot and its legend in full ink, "off" the empty slot and a faint legend."""
    wb, hb = n * cw * SS, ch * SS
    xx, yy = grid(wb, hb)
    x, y = xx - wb / 2.0, yy - hb / 2.0
    d_rim = rrectd(x, y, wb / 2.0 - SS * 1.0, hb / 2.0 - SS * 1.0, SS * 7.0)
    d_body = rrectd(x, y, wb / 2.0 - SS * 4.0, hb / 2.0 - SS * 4.0, SS * 4.5)
    rim = lit(base, -bev(d_rim, SS * 3.0, SS * 3.2), amb=0.50, gloss=0.6, shin=18)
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

def paper_page(im, x0, y0, x1, y1, seed, margin):
    """A pocket notebook page, top-bound with a wire spiral: mint paper, ruled lines, a margin line, the sheets under it."""
    w, h = x1 - x0, y1 - y0
    soft_shadow(im, (x0 + 5, y0 + 9, x1 + 10, y1 + 11), kind="rect", blur=9.0, alpha=118, col=(20, 10, 0), radius=10)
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
M_X0, M_W = NOTE_TX + 34, 168
Q_X0, Q_W = NOTE_TX + 30, 84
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
    cols = ((("LEN B", "ring, ten steps,", yel), (None, "each half the last", None), ("FBK", "how much of the", gry), (None, "read goes back in", None)),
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
    w, h = frames_[0].size
    out = Image.new("RGBA", (w, h * len(frames_)), (0, 0, 0, 0))
    for i, f in enumerate(frames_):
        out.paste(f, (0, i * h))
    return out



# ------------------------------------------------------------------------------------------------------------------
# The plates: Blender's render of each page, and the homography that carries face units onto its screen pixels
# ------------------------------------------------------------------------------------------------------------------
ANCH = {}
PLANE = {}


def fit_h(src, dst):
    A, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return np.linalg.solve(np.array(A, float), np.array(b, float))


def load_anchors():
    for page in ("pedal", "hidden"):
        path = os.path.join(CHASSIS, "anchors_%s.json" % page)
        if not os.path.isfile(path):
            sys.exit("make_skin: %s is missing; run blender -b -P tools/render_pedal.py (see the header of that file)" % path)
        with open(path, encoding="utf-8") as f:
            a = json.load(f)
        ANCH[page] = a
        for pn, d in a["panels"].items():
            p = G.PANELS[pn]
            PLANE[pn] = fit_h([(0, 0), (p["w"], 0), (p["w"], p["h"]), (0, p["h"])], d["top"])


def proj(panel, u, v):
    """Face units of a panel (from its top left) -> screen pixels of its page's plate, on the panel's top plane."""
    h = PLANE[panel]
    d = h[6] * u + h[7] * v + 1.0
    return (h[0] * u + h[1] * v + h[2]) / d, (h[3] * u + h[4] * v + h[5]) / d


def rect_fu(panel, u0, v0, u1, v1):
    pts = [proj(panel, u, v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
    x0, y0 = math.floor(min(p[0] for p in pts)), math.floor(min(p[1] for p in pts))
    x1, y1 = math.ceil(max(p[0] for p in pts)), math.ceil(max(p[1] for p in pts))
    return (x0, y0, x1 - x0, y1 - y0)


def grade(arr, x0=0, y0=0):
    """The room's falloff, a soft vignette and a warm cast, so the table recedes into the corners. arr: float RGB of a
    region whose top left is page pixel (x0, y0): the plate and every patch rendered over it get the same grade."""
    h, w = arr.shape[:2]
    xx, yy = grid(w, h)
    nx, ny = (xx + x0) / W - 0.5, (yy + y0) / HT - 0.5
    r2 = (nx * 1.15) ** 2 + (ny * 1.45) ** 2
    v = 1.0 - 0.36 * np.clip((r2 - 0.10) / 0.55, 0.0, 1.0) ** 1.25
    return np.clip(arr * v[..., None] * np.array([1.0, 0.99, 0.97], np.float32)[None, None, :], 0, 255)


def plate(page):
    """The baked plate, graded."""
    im = Image.open(os.path.join(CHASSIS, "plate_%s.png" % page)).convert("RGB")
    return Image.fromarray(grade(np.asarray(im, np.float32)).astype(np.uint8), "RGB").convert("RGBA")


# ------------------------------------------------------------------------------------------------------------------
# Live parts on the rendered plate (positions from tools/chassis/anchors_<page>.json)
# ------------------------------------------------------------------------------------------------------------------
SIDE = [(1.00, 0.00), (1.10, 0.05), (1.16, 0.12), (1.21, 0.22), (1.235, 0.34)]      # a fluted cap's shoulder: (anchor radii, share of its height)


def slug(s):
    out = "".join(ch.lower() if ch.isalnum() else "_" for ch in s)
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_")


def knob_origin(page, name):
    c = ANCH[page]["knobs"][name]["c"]
    return int(round(c[0] - KF_W / 2.0)), int(round(c[1] - 29))


def pointer_strip(page, name, colour, frames=127, sweep=300.0):
    """The pointer line on a rendered knob: along its flat top, then down its flank where that flank faces the camera.
    The knob's plane comes from projected points (the cap's centre, one radius right, one radius back, one height
    down), so the line turns in the plate's own perspective."""
    a_ = ANCH[page]["knobs"][name]
    c = np.array(a_["c"])
    ex, ey, ez = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c, np.array(a_["ez"]) - c
    ox, oy = knob_origin(page, name)
    strip = Image.new("RGBA", (KF_W, KF_H * frames), (0, 0, 0, 0))
    line = KNOB_LINE.get(colour, (250, 250, 247))
    white = line + (255,)
    flank = mix(line, (0, 0, 0), 0.18) + (255,)

    def px(rho, ang, drop=0.0):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang)) + ez * drop
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    wd = 3.3 * SS
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (KF_W * SS, KF_H * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        top = [px(0.14, ang), px(0.95, ang)]
        d.line(top, fill=white, width=int(wd))
        for q in top:
            d.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=white)
        facing = -math.cos(ang)
        if facing > 0.02:
            al = int(255 * min(1.0, facing / 0.30))
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            side = [px(r_, ang, dz) for r_, dz in SIDE]
            ImageDraw.Draw(lay).line(side, fill=flank[:3] + (al,), width=int(wd * 0.85), joint="curve")
            im.alpha_composite(lay)
        strip.paste(down(im, KF_W, KF_H), (0, fi * KF_H))
    return strip


def toggle_patch(key, k):
    """One rendered toggle position, feathered into the plate at its edges."""
    page = "pedal"
    x0, y0, w, h = ANCH[page]["toggles"][key]["patch"]
    path = os.path.join(CHASSIS, "tog_%s_%d.png" % (key.lower(), k))
    im = Image.open(path).convert("RGBA")
    rgb = grade(np.asarray(im.convert("RGB"), np.float32), x0, y0)
    im = Image.fromarray(rgb.astype(np.uint8), "RGB").convert("RGBA")
    if im.size != (w, h):
        raise ValueError("%s is %s, anchors_pedal.json says %s" % (os.path.basename(path), im.size, (w, h)))
    xx, yy = grid(w, h)
    edge = np.minimum(np.minimum(xx, w - xx), np.minimum(yy, h - yy))
    im.putalpha(Image.fromarray((np.clip((edge - 1.0) / 6.0, 0, 1) * 255).astype(np.uint8), "L"))
    return im


def lamp_lit(size, r_lens, col):
    """The lit lens of a lamp, drawn over the plate's dark one: a hot core, a specular dot and a soft halo."""
    big = size * SS
    c = big / 2.0
    xx, yy = grid(big)
    rho = np.hypot(xx - c, yy - c)
    R = r_lens * SS
    lay = Layers(big)
    lay.put(col, 0.50 * np.exp(-(rho / (R * 2.1)) ** 2.2) * np.clip((big * 0.5 - rho) / (big * 0.12), 0.0, 1.0))
    core = np.clip(1.0 - rho / (R * 0.95), 0.0, 1.0) ** 1.4
    cc = np.asarray(col, np.float32)
    body = cc[None, None, :] * (0.88 + 0.12 * core[..., None]) + (255.0 - cc[None, None, :]) * (0.80 * core[..., None])
    Hl = 0.62 * np.sqrt(np.clip(R * R - rho * rho, 0.0, None))
    _, sp = shade(Hl, gloss=0.5, shin=30)
    lay.put(np.clip(body + sp[..., None], 0, 255), aa(R - rho))
    return down(lay.image(), size, size)


def foot_img(size, r, pressed):
    """Feedback on a rendered footswitch: nothing when up; when down the plunger darkens and sinks a little."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if not pressed:
        return im
    big = size * SS
    c = big / 2.0
    xx, yy = grid(big)
    x, y = xx - c, yy - c
    R = r * 0.60 * SS
    rho = np.hypot(x, y)
    a = 0.17 * aa(R - rho) + 0.14 * aa(R - np.hypot(x + SS * 1.4, y + SS * 2.2)) * (1.0 - aa(R - 3 * SS - np.hypot(x - SS, y - SS * 1.4)))
    lay = Layers(big)
    lay.put((18, 20, 18), np.clip(a, 0, 0.5))
    return down(lay.image(), size, size)


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
FACE_LABELS = {"Mix": ["MIX"], "Dir 1": ["DIR 1"], "Len / Dir 2": ["LEN B", "LEN S", "DIR 2"], "Fbk / Rand / Dir 3": ["FBK", "RAND", "DIR 3"],
               "Level": ["LEVEL"]}


def knob_widget(page, param, panel, u, v, colour, right_u):
    """A knob: its pointer frame on the rendered cap, the live value over the milled slot under it, and the touch cell
    (which also covers the printed name to the right, so a Q-Link frame around the cell encloses the name evenly)."""
    ox, oy = knob_origin(page, param)
    lc = proj(panel, u, v + G.SLOT_DY)
    lx, ly = int(round(lc[0] - SLOT_PX / 2.0)), int(round(lc[1] - VAL_H / 2.0))
    rx = int(math.ceil(proj(panel, right_u, v)[0]))
    x0, y0 = min(ox, lx), oy
    x1, y1 = max(ox + KF_W, lx + SLOT_PX, rx), max(oy + KF_H, ly + VAL_H)
    return dict(kind="knob", param=param, panel=panel, colour=colour, strip="knob_%s.png" % slug(param),
                x=x0, y=y0, w=x1 - x0, h=y1 - y0, ox=ox - x0, oy=oy - y0, lx=lx - x0, ly=ly - y0)


def lever_widget(page, key, param):
    t = ANCH[page]["toggles"][key]
    x, y, w, h = t["patch"]
    return dict(kind="lever", param=param, key=key, x=x, y=y, w=w, h=h, strip="tog_%s.png" % key.lower(), frames=t["n"])


def radio(param, texts, x, y, w, h, prefix, style, **kw):
    """One touch key per choice (a radio group on a choice parameter)."""
    return [dict(kind="legend", param=param, idx=k, n=len(texts), x=x + k * w, y=y, w=w, h=h, img="%s_%d" % (prefix, k), text=t,
                 style=style, **kw) for k, t in enumerate(texts)]


def pedal_widgets():
    wg = []
    A = ANCH["pedal"]
    # toggles first: a patch overlaps its neighbours' cells
    wg.append(lever_widget("pedal", "Mode", "Mode"))
    wg.append(lever_widget("pedal", "Quantize", "Quantize"))
    wg.append(lever_widget("pedal", "Heads", "Heads"))
    for p in ("Mix", "Dir 1", "Len / Dir 2", "Fbk / Rand / Dir 3"):
        panel, u, v, col = G.KNOBS[p]
        wg.append(knob_widget("pedal", p, panel, u, v, col, G.LBL_U + max(fat_width(t, LBL_CAP) for t in FACE_LABELS[p])))
    lm = A["lamps"]["engage"]
    s = int(round(lm["r"] * 2 * 1.9)) // 2 * 2
    wg.append(dict(kind="led", param="Engage", x=int(round(lm["c"][0] - s / 2)), y=int(round(lm["c"][1] - s / 2)), w=s, h=s,
                   strip="led_amber.png", frames=2, r=lm["r"]))
    rc = A["lamps"]["rec"]
    s = int(round(rc["r"] * 2 * 1.5)) // 2 * 2
    wg.append(dict(kind="pill", param="Record", idx=1, n=1, x=int(round(rc["c"][0] - s / 2)), y=int(round(rc["c"][1] - s / 2)), w=s, h=s,
                   img="rec", r=rc["r"], lamp=True))
    for name, param, img in (("Tap", "Tap", "stomp_tap"), ("Engage", "Engage", "stomp_eng")):
        f = A["feet"][name]
        s = int(round(f["r"] * 2)) // 2 * 2 + 2
        wg.append(dict(kind="pill", param=param, idx=1, n=1, x=int(round(f["c"][0] - s / 2)), y=int(round(f["c"][1] - s / 2)), w=s, h=s,
                       img=img, r=f["r"], foot=True))
    # the deck (ours)
    panel, u, v, col = G.KNOBS["Level"]
    wg.append(knob_widget("pedal", "Level", panel, u, v, col, G.LEVEL_LABEL_U + fat_width("LEVEL", LBL_CAP)))
    base = deck_base()
    for param, texts in (("Capture", ("FOOT", "AUTO")), ("Sync", ("FREE", "MPC"))):
        u0, v0 = G.DECK_SLIDES[param]
        px, py = proj("deck", u0, v0)
        wg += radio(param, texts, int(round(px)) - 60, int(round(py)), 60, 34 + 22, "sl_" + param.lower(), "slide", base=base)
    t = A["toggles"]["Transcend"]
    x, y, w, h = t["patch"]
    wg.append(dict(kind="pill", param="Transcend", idx=1, n=1, x=x - 8, y=y, w=w + 8 + 70, h=h, img="tr_keep", patch_xy=(8, 0)))
    # the notebook: the mode and the scale, ticked
    wg += radio("Mode", ("1 DELAY", "2 SLICER", "3 LOOPER"), M_X0, tick_y(M_ROW), M_W, TICK_H, "tk_mode", "tick", cap=14)
    wg += radio("Quantize", ("NONE", "SEMI", "TONE", "DIM", "AUG", "5THS"), Q_X0, tick_y(Q_ROW), Q_W, TICK_H, "tk_quant", "tick", cap=11)
    return wg


def hid_right_u(i):
    """Right-hand ink edge (face units) of the printed names and captions of HIDDEN column i."""
    sub = font(FONT_SEMI, G.HID_CAP)
    x = G.HID_NAME_U[i]
    r_ = max(x + max(fat_width(nm[0], G.HID_CAP), text_width(nm[1], sub, 0.6)) for nm in HID_NAMES[i] if nm)
    return r_ + 2


def hidden_widgets():
    wg = []
    for c, names in enumerate(G.HID_KNOBS):
        for r, p in enumerate(names):
            wg.append(knob_widget("hidden", p, "hidden", G.HID_COLU[c], G.HID_ROWV[r], G.KNOB_ORDER[r], hid_right_u(c)))
    hu, hv = G.HID_HEADS_UV
    px, py = proj("hidden", hu, hv)
    wg += radio("Heads", ("1", "2", "3"), int(round(px)), int(round(py)), HEADS_CW, HEADS_CH + 22, "sl_heads", "slide", base=deck_base("hidden"))
    return wg


_BASE = {}


def deck_base(page="pedal"):
    """The enamel tone the slide switches are let into: the median of the plate where the print is empty."""
    if page not in _BASE:
        im = np.asarray(plate(page).convert("RGB"), np.float32)
        panel, u, v = ("deck", 28, 232) if page == "pedal" else ("hidden", 280, 480)
        x, y = proj(panel, u, v)
        reg = im[int(y) - 5:int(y) + 6, int(x) - 5:int(x) + 6].reshape(-1, 3)
        _BASE[page] = tuple(int(c) for c in np.median(reg, axis=0))
    return _BASE[page]


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def knob_cell_def(wd):
    """Pointer film strip over the rendered cap + the live value over its slot (the slot is in the plate: an Image
    widget under the value label was not drawn on the MPC)."""
    w, h = wd["w"], wd["h"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (wd["ox"], wd["oy"], KF_W, KF_H), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(SLOT_TEXT), 21.0), "%d %d %d %d" % (wd["lx"], wd["ly"], SLOT_PX, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def lever_def(wd):
    w, h = wd["w"], wd["h"]
    children = [focus_child(w, h),
                entry("lever", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"], drag="Vertical"), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    return component_definition(acts("knob overlay", double_click=False), children, "00000000")


def cell_name(wd):
    return "%s_%s" % (wd["kind"], wd["strip"].split(".")[0])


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
            if k in ("knob", "lever"):
                ch.append(entry(p if k == "knob" else p + " lever", cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                nm = "%s %d" % (p, wd["idx"]) if wd["n"] > 1 or p == "Tap" else p
                if k == "legend" and wd.get("style") == "tick":
                    nm += " tick"
                ch.append(entry(nm, "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k == "led":
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always",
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
    for n, chs in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(chs))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def box_of(wd):
    return wd["x"], wd["y"], wd["w"], wd["h"]


def rect_of(boxes, gap=8):
    l = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in boxes) - gap
    r = max(b[0] + b[2] for b in boxes) + gap
    btm = max(b[1] + b[3] for b in boxes) + gap
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def pedal_qrects(pw):
    """Three vertical frames that enclose their controls AND their printed labels, and never touch one another.
    A: the knob column with the labels beside it. B: the right-hand half of the face (the toggles with their M Q E
    captions, the lamp, the REC lamp key, the ENGAGE footswitch and its caption). C: the deck.
    TAP (the left footswitch) and the notebook's tick boxes are touch keys outside the frames."""
    a = [box_of(w) for w in pw if w["kind"] == "knob" and w["panel"] == "pedal"]
    b = [box_of(w) for w in pw if w["kind"] in ("lever", "led") and w["param"] != "Transcend"]
    b += [box_of(w) for w in pw if w["kind"] == "pill" and w["param"] in ("Record", "Engage")]
    mu = [G.TOGGLES[k][1] for k in ("Mode", "Quantize", "Heads")]
    b.append(rect_fu("pedal", min(mu) - 12, G.KNOBS["Dir 1"][2] - 11, max(mu) + 12, G.KNOBS["Dir 1"][2] + 11))
    ru, rv = G.REC[1] + G.REC_LBL_DU, G.REC[2]
    b.append(rect_fu("pedal", ru, rv - 10, ru + fat_width("REC", 15), rv + 10))
    eu = G.FEET["Engage"][1]
    ew = fat_width("ENGAGE", 15) / 2.0
    b.append(rect_fu("pedal", eu - ew, G.FOOT_LBL_V - 10, eu + ew, G.FOOT_LBL_V + 10))
    c = [box_of(w) for w in pw if w["param"] in ("Level", "Capture", "Sync", "Transcend")]
    tw = fat_width("TRANSCEND", 15) / 2.0
    c.append(rect_fu("deck", G.DECK_CU - tw, G.DECK_LABEL_V["trans"] - 10, G.DECK_CU + tw, G.DECK_LABEL_V["trans"] + 10))
    return [rect_of(a, 6), rect_of(b, 6), rect_of(c, 6)]


def hidden_qrects(hw):
    rects = []
    for i, names in enumerate(G.HID_KNOBS):
        boxes = [box_of(w) for w in hw if w["kind"] == "knob" and w["param"] in names]
        if i == 2:
            boxes += [box_of(w) for w in hw if w["kind"] == "legend"]
        rects.append(rect_of(boxes, 5))
    return rects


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
    im = bg.copy().convert("RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["x"] + wd["ox"], wd["y"] + wd["oy"]))
            tracked(d, (wd["x"] + wd["lx"] + SLOT_PX / 2.0, wd["y"] + wd["ly"] + VAL_H / 2.0), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf,
                    rgba(SLOT_TEXT), track=0.5)
        elif k == "lever":
            fi = int(round(norm_of(p) * (wd["frames"] - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, wd["frames"]), (wd["x"], wd["y"]))
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "led":
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["x"], wd["y"]))
    for q in (qrects or []):
        x, y, w, h = map(int, q.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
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
    load_anchors()
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    pw, hw = pedal_widgets(), hidden_widgets()
    for wd in pw + hw:
        if wd["kind"] == "knob":
            page = "pedal" if wd["panel"] in ("pedal", "deck") else "hidden"
            save(wd["strip"], pointer_strip(page, wd["param"], wd["colour"]))
    for wd in pw:
        if wd["kind"] == "lever":
            save(wd["strip"], strip_of([toggle_patch(wd["key"], k) for k in range(wd["frames"])]))
    A = ANCH["pedal"]
    lm, rc = A["lamps"]["engage"], A["lamps"]["rec"]
    led = [wd for wd in pw if wd["kind"] == "led"][0]
    save("led_amber.png", strip_of([Image.new("RGBA", (led["w"], led["w"]), (0, 0, 0, 0)), lamp_lit(led["w"], lm["r"], LAMP)]))
    rec = [wd for wd in pw if wd["param"] == "Record"][0]
    save("rec_off.png", Image.new("RGBA", (rec["w"], rec["w"]), (0, 0, 0, 0)))
    save("rec_on.png", lamp_lit(rec["w"], rc["r"], REC_RED))
    for wd in pw:
        if wd.get("foot"):
            save(wd["img"] + "_off.png", foot_img(wd["w"], wd["r"], False))
            save(wd["img"] + "_on.png", foot_img(wd["w"], wd["r"], wd["param"] == "Tap" or True))
        if wd["param"] == "Transcend":
            for on in (0, 1):
                im = Image.new("RGBA", (wd["w"], wd["h"]), (0, 0, 0, 0))
                im.alpha_composite(toggle_patch("Transcend", on), wd["patch_xy"])
                save("tr_keep_%s.png" % ("on" if on else "off"), im)
    groups = {}
    for wd in pw + hw:
        if wd["kind"] == "legend":
            groups.setdefault(wd["img"].rsplit("_", 1)[0], []).append(wd)
    for prefix, wds in groups.items():
        if wds[0]["style"] == "slide":
            cells = slide_cells(len(wds), wds[0]["w"], wds[0]["h"] - 22, [w_["text"] for w_ in wds], base=wds[0]["base"])
            for wd, (on, off) in zip(wds, cells):
                save(wd["img"] + "_on.png", on)
                save(wd["img"] + "_off.png", off)
        else:
            for wd in wds:
                for on in (0, 1):
                    save(wd["img"] + ("_on.png" if on else "_off.png"),
                         tick_button(wd["text"], on, wd["w"], wd["h"], wd["cap"], 200 + 7 * wd["idx"] + len(prefix)))

    bg_pedal, bg_hidden = plate("pedal"), plate("hidden")
    draw_notebook(bg_pedal)
    draw_hidden_notebook(bg_hidden)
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
            cell_defs[cell_name(wd)] = knob_cell_def(wd)
        elif wd["kind"] == "lever":
            cell_defs[cell_name(wd)] = lever_def(wd)
    pq, hq = pedal_qrects(pw), hidden_qrects(hw)
    tui = build_tui([("PEDAL", 0, "bg_pedal.png", pw, pq), ("HIDDEN", 1, "bg_hidden.png", hw, hq)], cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, pw, pq), ("HIDDEN", bg_hidden, hw, hq)):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Tallyz - %s.png" % name))
            render_preview(bg, wg, assets, None).convert("RGB").save(os.path.join(a.preview, "Tallyz - %s (clean).png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Tallyz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
