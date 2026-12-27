"""Small movement that makes a creature look alive while it only stands there: breathing, blinking, and weight that shifts."""
import math

from ..errors import McfaError
from ..model.paint import hash01
from . import chains, gait


def _cycles(clip, every: float, what: str) -> float:
    """Seconds per cycle, near `every`, so that a whole number of them fits in the clip."""
    if not every > 0:
        raise McfaError(f"{what} in clip {clip.name!r}", f"every={every!r} is not possible", "use seconds above 0")
    return clip.length / max(1, round(clip.length / every))


def _row(bones) -> list:
    """One bone or name, a chain, or a list of them."""
    return [] if bones is None else [bones] if isinstance(bones, str) or hasattr(bones, "cubes") else list(bones)


def _size(clip, bone) -> float:
    """1 for something with its hips at 12 pixels, such as a person: large animals shift further."""
    pivot = getattr(bone, "pivot", None) or clip.model.find(bone).pivot
    return min(4.0, max(0.4, pivot[1] / 12))


def breathe(clip, chest, then=(), amount: float = 1.0, every: float = 3.0, lag: float = 0.12):
    """Breathing: the chest comes up, and what is on it follows a moment later while the head stays nearly level.

    chest: the bone that breathes: the chest of somebody on two legs, or the body of an animal. then: bones or a chain on it, from the chest
    outwards: a neck and a head. amount: 1 is calm, 2 is out of breath. every: seconds per breath. lag: seconds that each next bone is
    later. Feet move along with a body that breathes: call gait.stand(clip, legs) after it. Example: life.breathe(idle, chest, [neck, head])
    """
    period = _cycles(clip, every, "breathe")

    def full(t):
        """0..1: in takes a little less time than out."""
        u = (t / period) % 1.0
        w = u / 0.42 * 0.5 if u < 0.42 else 0.5 + (u - 0.42) / 0.58 * 0.5
        return 0.5 - 0.5 * math.cos(2 * math.pi * w)
    far = 0.45 * amount * _size(clip, chest)
    clip.add(chest, rotate=lambda t: (-1.6 * amount * full(t), 0, 0), move=lambda t: (0, far * full(t), 0))
    then = _row(then)
    for i, bone in enumerate(then):
        def back(t, late=lag * (i + 1)):
            return (2.6 * amount * full(t - late) / len(then), 0, 0)
        first = back(0.0)[0]                           # the same at both ends, and at rest when it starts
        clip.add(bone, rotate=lambda t, back=back, first=first: (back(t)[0] - first, 0, 0))
    return clip


def blink(clip, eyes, every: float = 3.2, seed: int = 0, shut: float = 0.08):
    """Close the lids of shape.eyes at moments that look like chance. The same seed gives the same moments.

    eyes: what shape.eyes returned. every: seconds between two blinks, about; now and then there are two in a row. shut: seconds that
    the eyes stay closed. Give the clip some length, 4 seconds or more, or the blinks come at regular times. Example: life.blink(idle, eyes)
    """
    where = f"blink in clip {clip.name!r}"
    if not getattr(eyes, "lids", None):
        raise McfaError(where, "these eyes have no lids", "make them with shape.eyes(..., lids=True) and give what it returned")
    gap = _cycles(clip, every, "blink")
    if gap < 0.6 + shut:
        raise McfaError(where, "the clip is too short to blink in", "make it longer than a second, or leave the blinking to the idle clip")
    keys, move = {0.0: 0.0, clip.length: 0.0}, 0.06
    for k in range(round(clip.length / gap)):
        chance, double = (float(hash01(k + 11, seed + 7 * i)) for i in (1, 2))
        start = (k + 0.15 + 0.5 * chance) * gap
        for again in range(2 if double > 0.7 and gap > 1.6 else 1):
            t = start + again * (2 * move + shut + 0.08)
            if t + 2 * move + shut > clip.length:      # no time left for a second one
                break
            keys |= {t: 0.0, t + move: 1.0, t + move + shut: 1.0, t + 2 * move + shut: 0.0}
    for lid, side in zip(eyes.lids, (1, -1)):
        x, y, z = eyes.shut
        clip.add(lid, move={t: (side * x * v, y * v, z * v) for t, v in keys.items()}, ease="linear")
    return clip


def sway(clip, body, legs=(), amount: float = 1.0, every: float = 6.0):
    """Shift the weight from one side to the other over feet that stay where they are, with a rest on each side.

    legs: rig.Leg parts that stand; the knees follow. amount: 1 is about a pixel for something as large as a person. every: seconds to
    the other side and back. Example: life.sway(idle, body, legs)
    """
    period = _cycles(clip, every, "sway")

    def side(t):
        u = 2 * math.pi * t / period
        return 1.12 * (math.sin(u) + math.sin(3 * u) / 7)
    far = 0.9 * amount * _size(clip, body)
    clip.add(body, rotate=lambda t: (0, 1.4 * amount * side(t - period / 12), -1.3 * amount * side(t)),
             move=lambda t: (far * side(t), -0.25 * far * side(t) ** 2, 0))
    return gait.stand(clip, legs) if legs else clip


def idle(clip, body, legs=(), neck=None, tail=None, eyes=None, amount: float = 1.0, seed: int = 0):
    """All of it in one call, for a creature that stands: it breathes, shifts its weight, looks around a little, waves its tail and blinks.

    neck, tail: chains or bones; neck may be just the head. eyes: from shape.eyes. amount: 1 is calm, 0.5 is asleep, 2 is restless.
    seed: other moments, so that two kinds of creatures do not move alike. Call it before chains.rest_on_ground and keep_clear.
    Example: life.idle(model.clip("idle", 6, loop=True), body, legs, neck=neck, tail=tail, eyes=eyes)
    """
    if clip.loop != "loop":
        raise McfaError(f"idle in clip {clip.name!r}", "standing goes on and on", "make the clip with loop=True")
    row = _row(neck)
    breathe(clip, body, row, amount)
    if row:
        # It looks at one place after another, and rests there
        spots = max(2, round(clip.length / 2.2))
        chance = [[2 * float(hash01(3 + k, 5 * j, seed)) - 1 for k in range(spots)] for j in range(3)]
        for i, bone in enumerate(row):
            def look(t, late=0.05 * i):
                u = ((t - late) / clip.length * spots) % spots
                k, f = int(u) % spots, min(1.0, (u % 1.0) / 0.38)
                f = f * f * (3 - 2 * f)
                return tuple(size * (at[k - 1] + (at[k] - at[k - 1]) * f) for size, at in zip((4.0, 15.0, 4.0), chance))
            first = look(0.0)
            clip.add(bone, rotate=lambda t, look=look, first=first, n=len(row): tuple((v - w) * amount / n for v, w in zip(look(t), first)))
    if tail is not None:
        tail = _row(tail)
        chains.wave(clip, tail, yaw=26.0 * amount / len(tail), cycles=max(1, round(clip.length / 4)), lag=0.09, grow=1.12, phase=float(hash01(9, seed)))
    if eyes is not None:
        blink(clip, eyes, seed=seed)
    return sway(clip, body, legs, amount)
