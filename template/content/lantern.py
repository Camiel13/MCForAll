"""A little walking lantern: one model with a skeleton, two clips, one entity."""
import math

import numpy as np

from mcforall import Model, life, mat, mod, shape

IRON, BRASS = mat.metal("#4a4f5c"), mat.worn(mat.metal("#c9983f"))


def glass(p):
    """Warm light behind small panes: brightest in the middle, with an iron cross in front."""
    glow = np.clip(1.35 - 1.6 * np.hypot(p.u - 0.5, p.v - 0.6), 0, 1)[..., None]
    out = mat.rgb("#d4621a") * (1 - glow) + mat.rgb("#ffdc78") * glow
    bars = (abs(p.u - 0.5) < 0.5 / p.width + 0.01) | (abs(p.v - 0.36) < 0.5 / p.height)
    out[bars] = mat.rgb("#3a3e49")
    return out


lantern = Model("lantern")
body = lantern.bone("body", pivot=(0, 5, 0))
body.box((6, 7, 6), {"*": glass, "up": IRON, "down": IRON}, center=(0, 9.5, 0))
eyes = shape.eyes(body, (1.5, 2), mat.eye("#2a1710", glow=0), BRASS, u=0.5, v=-0.2)   # with lids, so that it can blink
shape.row(body, [(x, 5.5, z) for x in (-3.2, 3.2) for z in (-3.2, 3.2)], (0.9, 7, 0.9), BRASS)
shape.round(body, (8.4, 1.2, 8.4), IRON, center=(0, 5.4, 0), axis="y", cut=0.4)
shape.round(body, (8.4, 1.2, 8.4), IRON, center=(0, 13.4, 0), axis="y", cut=0.4)
shape.loft(body, [((0, 13.8, 0), 6.4, 6.4), ((0, 16.2, 0), 2.6, 2.6)], BRASS, steps=2)

handle = body.bone("handle", pivot=(0, 15.5, 0))
handle.box((0.8, 4.4, 0.8), IRON, center=(-2.4, 16, 0)).box((0.8, 4.4, 0.8), IRON, center=(2.4, 16, 0))
handle.box((6, 1, 1), BRASS, center=(0, 18.4, 0))

for side, x in (("right", -2), ("left", 2)):
    leg = lantern.bone(f"{side}_leg", pivot=(x, 5, 0))
    leg.box((1.5, 4.6, 1.5), IRON, center=(x, 3.3, 0))   # ends inside the body, so no gap when it bobs
    shape.round(leg, (2.6, 1.4, 3.6), BRASS, center=(x, 0.7, -0.5), axis="z")


def wave(t, height, shift=0.0):
    """A sine that fits exactly in the four-second clip."""
    return height * math.sin(math.tau * (t / 2 + shift))


idle = lantern.clip("idle", length=4, loop=True)
idle.rotate("body", lambda t: (0, 0, wave(t, 4))).move("body", lambda t: (0, 0.4 - 0.4 * math.cos(math.tau * t), 0))
idle.rotate("handle", lambda t: (wave(t, 14, -0.15), 0, 0))
life.blink(idle, eyes)

lantern.pose("crouch", {"body": 12, "handle": 25}, move={"body": (0, -1.4, 0)})
lantern.pose("jump", {"body": -14, "handle": -50}, move={"body": (0, 5, 0), "left_leg": (0, 4, 0), "right_leg": (0, 4, 0)})
lantern.clip("hop", length=0.9).poses({0.25: "crouch", 0.45: "jump", 0.65: "crouch"}, ease={0.9: "back"}, lag=0.03)

mod.entity("lantern", lantern, width=0.6, height=1.2, health=10)
