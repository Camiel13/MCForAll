"""Necks and tails: waves that run through them, swinging after the body, and staying out of it."""
import functools
import math

import numpy as np

from ..errors import McfaError
from .clear import apart, movers_of, names_of
from .solve import lie, trail


def wave(clip, chain, yaw: float = 0.0, pitch: float = 0.0, cycles: int = 1, lag: float = 0.1, grow: float = 1.0, phase: float = 0.0):
    """A wave that runs from the first bone to the last. yaw, pitch: degrees per bone. cycles: per loop of the clip.
    lag: how much later every next bone moves, as part of a cycle. grow: factor per bone, above 1 swings more at the end."""
    for i, bone in enumerate(chain):
        size = grow ** i

        def turn(t, i=i, size=size):
            u = 2 * math.pi * (cycles * t / clip.length - lag * i + phase)
            return pitch * size * math.cos(u), yaw * size * math.sin(u), 0.0
        clip.add(bone, rotate=turn)
    return clip


def slither(clip, chain, wide: "float | None" = None, waves: float = 1.2, way: str = "side", cycles: "int | None" = None, phase: float = 0.0):
    """Go forward without legs, as a snake, an eel or a flying dragon: every part follows the same track, and that track stays where it is on the ground. The first
    bone keeps its place, so a head or a neck in front of it stays calm.

    chain: from front to back, what rig.chain returned. wide: pixels that it swings to each side (default: from its length). waves: about how many bends lie in it. way: "side", or
    "up" for a wave up and down. cycles: how many bends pass per loop (default: so many that the track lies still at the speed of the clip). Without speed it lies still in its bends.
    """
    where = f"slither in clip {clip.name!r}"
    points = [np.array(p, float) for p in getattr(chain, "points", None) or [b.pivot for b in chain]]
    bones = list(chain)
    if len(bones) < 3 or way not in ("side", "up"):
        raise McfaError(where, f"{len(bones)} bones, way={way!r} is not possible", 'use a chain of three bones or more, with way="side" or "up"')
    if len(points) == len(bones):
        points.append(2 * points[-1] - points[-2])
    sizes = [float(np.linalg.norm((b - a) * (1, 0, 1))) or 1e-6 for a, b in zip(points, points[1:])]
    whole, back = sum(sizes), math.copysign(1.0, points[-1][2] - points[0][2])
    if not waves > 0:
        raise McfaError(where, f"waves={waves!r} is not possible", "use a number above 0: how many bends it has from its head to its end")
    wide = whole * 0.11 / max(waves, 0.5) if wide is None else wide
    passed = clip.speed * 16 * clip.length             # how far the ground goes by in one loop
    if cycles is None:
        cycles = max(1, round(passed * waves / whole)) if passed else 0
    size = passed / cycles if passed and cycles else whole / waves            # pixels from bend to bend

    def aside(far, t):
        grown = min(1.0, max(0.0, far / (0.3 * whole)))
        return wide * grown * grown * (3 - 2 * grown) * math.sin(2 * math.pi * (back * far / size - cycles * t / clip.length + phase))

    @functools.cache
    def slopes(t):
        far, out = 0.0, [0.0]
        for long in sizes:
            step = long
            for _ in range(12):                        # so far along the track that the bone fits between two points of it
                step = long * math.cos(math.atan2(aside(far + step, t) - aside(far, t), step))
            out.append(math.degrees(math.atan2(aside(far + step, t) - aside(far, t), step)))
            far += step
        return out
    for i, bone in enumerate(bones):
        def turn(t, i=i):
            angle = (slopes(t)[i + 1] - slopes(t)[i]) * back
            return (0.0, angle, 0.0) if way == "side" else (-angle, 0.0, 0.0)
        clip.add(bone, rotate=turn)
    return clip


def bend(clip, chain, keys, ease: str = "smooth", spread=None):
    """Bend the whole chain: keys {seconds: (x, y, z)} are the total turn, shared by its bones. spread: share per bone."""
    n = len(chain)
    spread = spread or [1 / n] * n
    for bone, share in zip(chain, spread):
        if callable(keys):
            clip.add(bone, rotate=lambda t, s=share: tuple(v * s for v in keys(t)))
        else:
            clip.add(bone, rotate={t: tuple(v * share for v in value) for t, value in dict(keys).items()}, ease=ease)
    return clip


def follow(clip, chain, stiffness: float = 1.6, damping: float = 0.55, weight: float = 0.6, sway: float = 0.5, pin: float = 0.0):
    """Let a tail or neck swing after whatever the body does in this clip. Call it after the movement of the body.

    stiffness: swings per second. damping: 1 does not swing back. weight: how much turns make it lag, sway: shifts.
    pin: 0..1, keeps the far end calm, for a neck with a head on it.
    """
    return clip.solve(trail(chain, stiffness, damping, weight, sway, pin))


def rest_on_ground(clip, bones, floor: float = 0.3, ease: float = 0.5, amount=1.0):
    """Bend a tail or neck up wherever it would go through the ground, with what hangs on it: a club, a lantern, a head. Call it after all other movement.
    floor: height at which the last bone lies, in pixels. ease: how much higher every earlier bone stays. amount: 1 does it, 0 leaves it; a number or a function of the time, for a clip that is only
    partly on the ground: `amount=lambda t: t < 0.4 or t > 1.8` for a jump. In a clip of flying or swimming, leave this out."""
    return clip.solve(lie(list(bones), floor, ease, amount=amount))


def keep_clear(clip, parts, around=None, gap: float = 0.5):
    """Turn a tail, neck, arm, leg or wing as little as possible, so that it stays outside other parts. Call it after all other
    movement, once for all parts of one kind: chains.keep_clear(swipe, tail, [body, legs]).

    parts: what rig.chain, rig.leg, rig.arm or rig.wing returned, a bone, or a list of those; what hangs on them comes along.
    around: bones or parts to stay out of (default: everything else). gap: pixels in between. The turn is shared by the
    bones and is smooth in time. What touches at rest may keep touching, and joints may bend. Not for legs that walk or stand: their
    feet would slide.
    """
    where = f"keep_clear in clip {clip.name!r}"
    others = None if around is None else names_of(around, clip.model, where)
    for part in parts if isinstance(parts, (list, tuple)) and not all(hasattr(p, "cubes") for p in parts) else [parts]:
        clip.solve(apart(clip.model, movers_of(part, clip.model, where), others, gap))
    return clip
