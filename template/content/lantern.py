"""A little walking lantern: one model with a skeleton, one looping clip, one entity."""
import math

import numpy as np

from mcforall import Detail, Model, mat, mod

IRON = mat.color("#4a4f5c", grain=0.12)
BRASS = mat.color("#c9983f", grain=0.08)
CAP = mat.color("#8a6128", grain=0.10)


def glass(p):
    """Warm light behind small panes: brightest in the middle, with an iron cross in front."""
    glow = np.clip(1.35 - 1.6 * np.hypot(p.u - 0.5, p.v - 0.6), 0, 1)[..., None]
    out = mat.rgb("#d4621a") * (1 - glow) + mat.rgb("#ffdc78") * glow
    bars = (abs(p.u - 0.5) < 0.5 / p.width + 0.01) | (abs(p.v - 0.36) < 0.5 / p.height) | p.edge()
    out[bars] = mat.rgb("#3a3e49")
    return out


def face(p):
    """The front: glass with two dark eyes."""
    out = glass(p)
    eyes = (abs(abs(p.u - 0.5) - 0.25) < 0.09) & (abs(p.v - 0.64) < 0.15)
    out[eyes] = mat.rgb("#2a1710")
    return out


lantern = Model("lantern")
body = lantern.bone("body", pivot=(0, 5, 0))
body.box((8, 1, 8), IRON, center=(0, 5.5, 0))
body.box((6, 7, 6), {"north": face, "south": glass, "east": glass, "west": glass}, center=(0, 9.5, 0))
body.box((8, 1, 8), IRON, center=(0, 13.5, 0))
body.box((5, 1.5, 5), CAP, center=(0, 14.75, 0))
if lantern.detail >= Detail.STANDARD:
    for x in (-3.25, 3.25):
        for z in (-3.25, 3.25):
            body.box((0.75, 7, 0.75), BRASS, center=(x, 9.5, z))

handle = body.bone("handle", pivot=(0, 15.5, 0))
handle.box((1, 3, 1), BRASS, center=(-2.5, 16.5, 0)).box((1, 3, 1), BRASS, center=(2.5, 16.5, 0))
handle.box((6, 1, 1), BRASS, center=(0, 18.5, 0))

for side, x in (("right", -2), ("left", 2)):
    leg = lantern.bone(f"{side}_leg", pivot=(x, 5, 0))
    leg.box((1.5, 4.9, 1.5), IRON, center=(x, 3.45, 0))  # ends inside the body, so no gap when it bobs
    leg.box((2.5, 1, 3.5), BRASS, center=(x, 0.5, -0.5))


def wave(t, height, shift=0.0):
    """A sine that fits exactly twice in the two-second clip."""
    return height * math.sin(math.tau * (t + shift))


lantern.clip("idle", length=2, loop=True) \
    .rotate("body", lambda t: (0, 0, wave(t / 2, 4))) \
    .move("body", lambda t: (0, 0.4 - wave(t, 0.4, 0.25), 0)) \
    .rotate("handle", lambda t: (wave(t / 2, 14, -0.15), 0, 0))

mod.entity("lantern", lantern, width=0.6, height=1.2, health=10)
