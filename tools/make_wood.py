#!/usr/bin/env python3
"""The tabletop of the plate: warm oak boards painted from code (numpy only, fixed seeds), tools/chassis/wood.png.

    python tools/make_wood.py

The picture covers 18 x 10 inches of table at 200 px per inch: three and a half boards 3.9 in wide with their seams,
flat-sawn figure (growth rings warped by slow noise along the board), fine grain streaks, open pores, a hue of its own
for every board. render_pedal.py maps it (colour and, through its brightness, a bump) onto the table plane.
"""
import os

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PPI = 200
W_IN, H_IN = 18.0, 10.0
W, H = int(W_IN * PPI), int(H_IN * PPI)
BOARD = 3.9


def aniso_noise(seed, sx, sy, shape=(H, W)):
    """Smooth noise in -1..1 with correlation length sx inches along x and sy across (FFT gaussian)."""
    rng = np.random.default_rng(seed)
    n = rng.standard_normal(shape).astype(np.float32)
    fy = np.fft.fftfreq(shape[0], 1.0 / PPI)[:, None]
    fx = np.fft.fftfreq(shape[1], 1.0 / PPI)[None, :]
    g = np.exp(-2.0 * (np.pi ** 2) * ((fx * sx) ** 2 + (fy * sy) ** 2)).astype(np.float32)
    out = np.fft.ifft2(np.fft.fft2(n) * g).real.astype(np.float32)
    out -= out.mean()
    return out / max(1e-6, float(np.abs(out).max()))


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def main():
    yy = (np.arange(H, dtype=np.float32) + 0.5) / PPI
    Y = np.repeat(yy[:, None], W, axis=1)
    off = 0.9
    idx = np.floor((Y + off) / BOARD).astype(np.int32)
    local = (Y + off) - idx * BOARD
    rng = np.random.default_rng(11)
    boards = {}
    for i in range(int(idx.min()), int(idx.max()) + 1):
        boards[i] = dict(tint=rng.uniform(0.80, 1.10), hue=rng.uniform(-0.06, 0.06), phase=rng.uniform(0, 50),
                         freq=rng.uniform(4.2, 6.5), warp=rng.uniform(1.6, 2.6))
    phase = np.zeros((H, W), np.float32)
    freq = np.zeros((H, W), np.float32)
    warpk = np.zeros((H, W), np.float32)
    tint = np.zeros((H, W), np.float32)
    hue = np.zeros((H, W), np.float32)
    for i, b in boards.items():
        m = idx == i
        phase[m], freq[m], warpk[m], tint[m], hue[m] = b["phase"], b["freq"], b["warp"], b["tint"], b["hue"]
    slow = aniso_noise(1, 3.2, 0.8)                      # the board's flowing figure
    mid = aniso_noise(2, 1.6, 0.16)
    t = local * freq + phase + warpk * (slow * 2.6 + mid * 0.7)
    ring = t - np.floor(t)
    late = smoothstep(0.55, 0.93, ring) * (1.0 - smoothstep(0.93, 1.0, ring))     # the dark late wood of each ring
    late = (late ** 1.3) * (0.35 + 0.65 * (0.5 + 0.5 * aniso_noise(9, 2.5, 0.25)))
    streak = aniso_noise(3, 2.2, 0.012) * 0.6 + aniso_noise(4, 0.9, 0.006) * 0.4   # long fine lines
    pores = aniso_noise(5, 0.07, 0.006)
    pore = smoothstep(0.34, 0.62, pores) * (0.5 + 0.5 * aniso_noise(6, 1.0, 0.1))
    cloud = aniso_noise(7, 3.0, 0.9)

    light = np.array([0.70, 0.455, 0.245], np.float32)         # honey oak
    dark = np.array([0.37, 0.195, 0.085], np.float32)
    base = light[None, None, :] * (1.0 - late[..., None] * 0.72) + dark[None, None, :] * (late[..., None] * 0.72)
    shade = 1.0 + 0.22 * streak + 0.14 * cloud - 0.34 * pore - 0.06 * (1.0 - late)
    base = base * (shade * tint)[..., None]
    base[..., 0] *= 1.0 + hue
    base[..., 2] *= 1.0 - hue * 1.6
    # the seams: a dark hairline with a lit edge on its far side
    d = np.minimum(local, BOARD - local)
    seam = 1.0 - smoothstep(0.0, 0.030, d)
    lip = smoothstep(0.030, 0.050, local) * (1.0 - smoothstep(0.050, 0.075, local))
    base = base * (1.0 - 0.80 * seam)[..., None] * (1.0 + 0.10 * lip)[..., None]
    # a little dust of wear, large and faint
    base = base * (1.0 + 0.05 * aniso_noise(8, 2.5, 2.5))[..., None]
    out = np.clip(base, 0.0, 1.0)
    Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8), "RGB").save(
        os.path.join(HERE, "chassis", "wood.png"), optimize=True)
    height = np.clip(0.55 + 0.35 * streak - 0.5 * pore - 0.5 * seam + 0.2 * late, 0, 1)
    Image.fromarray((height * 255).astype(np.uint8), "L").save(os.path.join(HERE, "chassis", "wood_bump.png"), optimize=True)
    print("make_wood: chassis/wood.png", (W, H))


if __name__ == "__main__":
    main()
