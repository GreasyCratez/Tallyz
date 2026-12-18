"""Tallyz geometry, shared by the painter (face_paint.py), the 3D bake (render_pedal.py) and the skin (make_skin.py).
No dependencies.

Face units (fu): the old 2D layout's pixels. Every panel is measured from its own top left corner. Model space
(Blender): inches, x to the right, y to the back, z up. The whole table scene is laid out in "page" coordinates, the
1280 x 628 screen of the old flat layout, and PAGE_TO_MODEL turns a page point into inches, so the pedal, the deck
and the hidden-options panel keep their relative places on both pages.
"""
FW, FH = 368, 590                    # the pedal's face
PED_W = 2.75                         # inches across
UNIT = PED_W / FW                    # inches per fu
PED_L = FH * UNIT                    # 4.41 long
PED_H = 1.22                         # box height
SLAB_H = 0.30                        # the deck: the pedal's own lid lying beside it
PX_PER_FU = 0.90                     # nominal screen scale of the plate (the render's pixels per fu at the pedal's top)

PAGE_W, PAGE_H = 1280, 628
PAGE_CX, PAGE_CY = 640.0, 314.0

# panels: origin (page px of the old flat layout), size (fu), height, enamel
PANELS = {
    "pedal": dict(x=14, y=30, w=368, h=590, hgt=PED_H),
    "deck": dict(x=398, y=30, w=224, h=590, hgt=SLAB_H),
    "hidden": dict(x=14, y=30, w=760, h=590, hgt=PED_H),
}
PAGES = {"pedal": ("pedal", "deck"), "hidden": ("hidden",)}

# ---- the pedal, fu from the face's top left
KNOB_R = 32                          # knob cap radius
KNOB_H = 0.36                        # inches
SLOT_DY = 47                         # value slot centre below the knob centre
SLOT_W, SLOT_H = 108, 24             # value slot, fu
KNOBS = {                            # name -> (panel, u, v, colour)
    "Mix": ("pedal", 78, 62, "amber"),
    "Dir 1": ("pedal", 78, 164, "blue"),
    "Len / Dir 2": ("pedal", 78, 266, "yellow"),
    "Fbk / Rand / Dir 3": ("pedal", 78, 368, "grey"),
    "Level": ("deck", 66, 62, "ivory"),
}
LBL_U = 129                          # left edge of the printed names beside the face knobs
TOGGLES = {                          # key -> (panel, u, v, positions)
    "Mode": ("pedal", 250, 215, 3),
    "Quantize": ("pedal", 297, 215, 6),
    "Heads": ("pedal", 344, 215, 3),
    "Transcend": ("deck", 62, 451, 2),
}
LAMP = ("pedal", 288, 308)           # engage lamp
REC_LBL_DU = 36                      # REC legend, fu right of the lamp
REC = ("pedal", 266, 384)            # REC lamp key
FEET = {"Tap": ("pedal", 92, 523), "Engage": ("pedal", 289, 523)}
FOOT_LBL_V = 457
# deck
DECK_CU = 112                        # centre line of the deck
DECK_SLIDES = {"Capture": (DECK_CU, 192), "Sync": (DECK_CU, 300)}      # centre u, top v of the slide cells (two cells of 60 wide)
DECK_LABEL_V = {"cap": 172, "sync": 280, "trans": 402, "stamp": 536}
KEEP_UV, CLEAR_UV = (96, 438), (96, 463)
# hidden panel: columns of knobs (u of the knob centre) and rows (v)
HID_COLU = [70, 324, 578]
HID_ROWV = [66, 186, 306, 426]
HID_NAME_U = [122, 376, 630]
HID_CAP = 14                         # the hidden page's printed names
HID_HEADS_UV = (540, 408)            # top left of the three HEADS cells (50 wide each)
HID_KNOBS = (("Trig Sens", "Jump", "LFO Rate", "LFO Depth"), ("Filter", "Seq Tempo", "Seq Var", "Seq Heads"),
             ("Head 1", "Head 2", "Head 3"))
KNOB_ORDER = ("amber", "blue", "yellow", "grey")
KNOB_RGB = {"amber": (196, 128, 14), "blue": (24, 138, 232), "yellow": (246, 204, 58), "grey": (98, 102, 106),
            "ivory": (232, 226, 206)}
MINT = (166, 198, 155)
MINT_SIDE = (158, 191, 148)
LEVEL_LABEL_U = 118
DECK_SEAM_U = 210

# screws are not used; the jacks sit on the box's right wall
JACK_V = (220, 340)                  # fu from the top, input and output on the right wall
JACK_Z = 0.62


def page_to_model(px, py):
    """Page px (old flat layout) -> model x, y in inches."""
    return (px - PAGE_CX) * UNIT, (PAGE_CY - py) * UNIT


def panel_model(panel, u, v):
    """A point of a panel's face (fu from its top left) -> model x, y."""
    p = PANELS[panel]
    return page_to_model(p["x"] + u, p["y"] + v)
