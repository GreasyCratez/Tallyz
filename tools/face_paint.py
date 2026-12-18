#!/usr/bin/env python3
"""Tallyz prints: the flat artwork of each panel, painted from code for the 3D bake (render_pedal.py).

    python tools/face_paint.py        ->  tools/chassis/face_pedal.png, face_deck.png, face_hidden.png

Each print is the panel's enamel ground plus its lettering at SC pixels per face unit (fu). render_pedal.py lays it
straight down on the box's top (so bevels and walls stay plain enamel); the value windows are milled into the print
here, because a live value Label sits over them on the MPC screen. All lettering is the old skin's fat rounded letter
(Montserrat squeezed and softened, OFL) and the Greasy.wtf mark.
"""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import make_skin as MS  # noqa: E402
import gc_mark  # noqa: E402

SC = 4
OUT = os.path.join(HERE, "chassis")


def S(v):
    return int(round(v * SC))


class Panel:
    def __init__(self, name, ground):
        p = G.PANELS[name]
        self.name = name
        self.im = Image.new("RGBA", (S(p["w"]), S(p["h"])), MS.rgba(ground))

    def fat(self, u, v, text, cap, col=MS.INK, anchor="l", alpha=255, **kw):
        return MS.fat(self.im, S(u), S(v), text, S(cap), col, anchor=anchor, alpha=alpha, **kw) / SC

    def slot(self, u, v, colour):
        """A value window milled into the enamel, centred on (u, v)."""
        w, h = G.SLOT_W, G.SLOT_H
        tile = Image.new("RGBA", (w + 12, h + 12), MS.rgba(colour))
        MS.engraved_slot(tile, (w + 12) / 2.0, 6, w, h, colour)
        tile = tile.resize((tile.width * SC, tile.height * SC), Image.LANCZOS)
        self.im.alpha_composite(tile, (S(u - w / 2.0 - 6), S(v - h / 2.0 - 6)))

    def tally(self, u, v, h, **kw):
        MS.tally(self.im, S(u), S(v), S(h), **kw)

    def mark(self, u, v, width, col=MS.INK):
        """The Greasy.wtf mark, centred on (u, v), width in fu."""
        gc_mark.stamp(self.im, S(u - width / 2.0), S(v - width / gc_mark.ASPECT / 2.0), S(width), col + (235,))

    def scribe(self, u, v0, v1):
        from PIL import ImageDraw
        d = ImageDraw.Draw(self.im, "RGBA")
        d.line([(S(u), S(v0)), (S(u), S(v1))], fill=(60, 88, 58, 150), width=SC)
        d.line([(S(u) + SC, S(v0)), (S(u) + SC, S(v1))], fill=(214, 236, 206, 130), width=SC)

    def save(self):
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, "face_%s.png" % self.name)
        self.im.convert("RGB").save(path, optimize=True)
        print("face_paint:", path, self.im.size)


def labels(p, u, v, lines, cap=MS.LBL_CAP):
    pitch = cap * 1.34
    y0 = v - pitch * (len(lines) - 1) / 2.0
    for i, t in enumerate(lines):
        p.fat(u, y0 + i * pitch, t, cap)


def paint_pedal():
    p = Panel("pedal", MS.MINT)
    K = G.KNOBS
    for name, lines in (("Mix", ["MIX"]), ("Dir 1", ["DIR 1"]), ("Len / Dir 2", ["LEN B", "LEN S", "DIR 2"]),
                        ("Fbk / Rand / Dir 3", ["FBK", "RAND", "DIR 3"])):
        _, u, v, _ = K[name]
        labels(p, G.LBL_U, v, lines)
        p.slot(u, v + G.SLOT_DY, MS.MINT)
    for key, t in (("Mode", "M"), ("Quantize", "Q"), ("Heads", "E")):
        _, u, v, _ = G.TOGGLES[key]
        p.fat(u, K["Dir 1"][2], t, MS.LBL_CAP, anchor="m")
    _, ru, rv = G.REC
    p.fat(ru + G.REC_LBL_DU, rv, "REC", 15)
    p.fat(G.FEET["Tap"][1], G.FOOT_LBL_V, "TAP", 15, anchor="m")
    p.fat(G.FEET["Engage"][1], G.FOOT_LBL_V, "ENGAGE", 15, anchor="m")
    # where a maker's mark would sit: our tally and the Greasy.wtf mark
    p.tally(286, 52, 30, col=MS.INK, count=5, seed=31, alpha=235, rough=0.9)
    p.mark(286, 92, 104)
    p.save()


def paint_deck():
    p = Panel("deck", MS.MINT_SIDE)
    _, u, v, _ = G.KNOBS["Level"]
    labels(p, G.LEVEL_LABEL_U, v, ["LEVEL"])
    p.slot(u, v + G.SLOT_DY, MS.MINT_SIDE)
    L = G.DECK_LABEL_V
    p.fat(G.DECK_CU, L["cap"], "CAPTURE", 15, anchor="m")
    p.fat(G.DECK_CU, L["sync"], "SYNC", 15, anchor="m")
    p.fat(G.DECK_CU, L["trans"], "TRANSCEND", 15, anchor="m")
    p.fat(G.KEEP_UV[0], G.KEEP_UV[1], "KEEP", 13)
    p.fat(G.CLEAR_UV[0], G.CLEAR_UV[1], "CLEAR", 13)
    p.scribe(G.DECK_SEAM_U, 16, 574)
    # OURS, as an inspection stamp
    stamp = Image.new("RGBA", (200, 90), (0, 0, 0, 0))
    MS.ours_stamp(stamp, 100, 45)
    stamp = stamp.resize((stamp.width * SC, stamp.height * SC), Image.LANCZOS)
    p.im.alpha_composite(stamp, (S(G.DECK_CU - 100), S(L["stamp"] - 45)))
    p.save()


def paint_hidden():
    from PIL import ImageDraw
    p = Panel("hidden", MS.MINT)
    sub = MS.font(MS.FONT_SEMI, S(G.HID_CAP))
    d = ImageDraw.Draw(p.im, "RGBA")
    for c, names in enumerate(MS.HID_NAMES):
        for r, nm in enumerate(names):
            if not nm:
                continue
            u, v = G.HID_COLU[c], G.HID_ROWV[r]
            nu = G.HID_NAME_U[c]
            p.fat(nu, v - 10, nm[0], G.HID_CAP)
            MS.tracked(d, (S(nu + 1), S(v + 13)), nm[1], sub, MS.rgba(MS.INK_SOFT), track=0.6 * SC, anchor="lm")
            p.slot(u, v + G.SLOT_DY, MS.MINT)
    # a scribed line between the columns
    for u in (G.HID_COLU[1] - 60, G.HID_COLU[2] - 60):
        p.scribe(u, 26, 564)
    hu, hv = G.HID_HEADS_UV
    p.fat(hu, hv - 18, "HEADS", 15)
    MS.tracked(d, (S(hu + MS.fat_width("HEADS", S(15)) / SC + 10), S(hv - 17)), "THE E SWITCH", sub, MS.rgba(MS.INK_SOFT),
               track=1.0 * SC, anchor="lm")
    p.tally(664, 506, 26, col=MS.INK, count=5, seed=31, alpha=235, rough=0.9)
    p.mark(664, 548, 96)
    p.save()


if __name__ == "__main__":
    paint_pedal()
    paint_deck()
    paint_hidden()
