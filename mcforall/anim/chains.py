"""Necks and tails: waves that run through them, swinging after the body, and staying out of it."""
import functools
import math

import numpy as np

from ..errors import McfaError
from ..model.pose import euler, rotations
from .arms import _arc, _blend, _path
from .clear import apart, movers_of, names_of
from .solve import _soft, lie, nearest, trail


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


def reach(clip, chain, to, point=None, look=None, amount=1.0, ease: str = "smooth"):
    """Bring the end of a neck, a tail, a trunk or a tentacle to a point or along a path: jaws that snap at the ground, a head that drinks, a tail that whips round. All its bones
    bend for it, each as little as possible. Call it after the movement of the body.

    chain: what rig.chain returned. to: (x, y, z) in pixels where the model stands, {seconds: (x, y, z)}, or a function seconds -> (x, y, z). point: what has to come there: a locator such as "mouth", on
    the chain or on what hangs on it, or a place (x, y, z) at rest (default: the end of the chain). look: the direction in which the bone with that point goes on looking, as `to`; the
    front is (0, 0, -1). Default: it goes along with the chain. amount: 0 leaves the chain to the rest of the clip and 1 is there; a number or a function of the time, such as motion.bump(.2, .5, 1).
    ease: between keys. `mcfa check` tells when a point is out of reach.
    Example: chains.reach(bite, neck, {0: (0, 90, -90), .6: (0, 104, -70), .7: (0, 14, -120), 1.4: (0, 90, -90)}, point="mouth", look=(0, -0.3, -1))
    """
    where = f"clip {clip.name!r}, reach of a chain"
    bones = list(chain)
    points = getattr(chain, "points", None)
    if len(bones) < 2 or not all(hasattr(b, "pivot") for b in bones):
        raise McfaError(where, "this is not a chain of two bones or more", "use what rig.chain returned; an arm goes to a point with arms.reach")
    carrier = bones[-1]
    if isinstance(point, str):
        carrier = next((b for b in clip.model._bones if point in b.locators), None)
        if carrier is None:
            raise McfaError(where, f"there is no locator {point!r}", 'make one, as in head.locator("mouth", (0, 20, -12)), or give a place (x, y, z)')
        place = carrier.locators[point]
    elif point is None:
        if not points:
            raise McfaError(where, "it is not known where this row of bones ends", "say it with point=(x, y, z), or give what rig.chain returned")
        place = points[-1]
    else:
        place = tuple(float(v) for v in point)
    line = [carrier]                                   # from the bone with the point up to the chain
    while line[-1] is not None and line[-1] not in bones:
        line.append(line[-1].parent)
    if line[-1] is not bones[-1]:
        raise McfaError(where, f"{carrier.name!r} does not hang on the end of this chain", "give a point on its last bone, or on something that hangs on that")
    turns = None
    if look is not None:                               # the bone that turns for it: the first one after the chain, or else its last one
        turns = line[-2] if len(line) > 1 else bones.pop()
    share = amount if callable(amount) else (lambda t: amount)
    return clip.solve(_reach(bones, np.array(place, float), carrier, turns, _path(where, to, ease), None if look is None else _path(where, look, ease), share))


BENDS = 75.0        # degrees that one bone of a chain bends at most to reach a point


def _reach(bones, place, carrier, turns, path, look, share):
    names = [b.name for b in bones]
    pivots = [np.array(b.pivot, float) for b in bones]
    end = np.array(turns.pivot, float) if turns else place
    # Two directions square to each bone: it bends that way, and never turns around itself
    square = []
    for a, b in zip(pivots, [*pivots[1:], end]):
        along = (b - a) / max(1e-9, float(np.linalg.norm(b - a)))
        first = np.cross(along, min(np.eye(3), key=lambda v: abs(v @ along)))
        first /= np.linalg.norm(first)
        square.append(np.stack([first, np.cross(along, first)], 1))
    most = math.radians(BENDS)

    def solver(scene):
        times, mats, count = scene.times, scene.matrices, len(scene.times)
        part = np.array([min(1.0, max(0.0, float(share(t)))) for t in times])
        parent = scene.bones[names[0]].parent
        rows = np.array([[np.linalg.inv(m[a]) @ m[b] for a, b in zip([parent, *names], names)] for m in mats])      # from each bone to the next, as the clip has it
        back = np.array([np.linalg.inv(m[parent]) for m in mats])

        def tip(m, point):
            return (m @ np.append(point, 1.0))[:3]
        out, heads, goals, held = {}, [], [], []
        for k, (t, m) in enumerate(zip(times, mats)):
            now = tip(m[carrier.name], place)
            goal = now + part[k] * (np.array(path(t), float) - now)
            if turns:                                  # first the turn of the head, then the neck brings its pivot to where that leaves it
                free = m[turns.name][:3, :3]
                size = np.linalg.norm(free, axis=0)
                rest = scene.rest(turns.name)[:3, :3]
                way = np.array(look(t), float)
                wanted = _arc(rest @ (0, 0, -1.0), way / max(1e-9, float(np.linalg.norm(way)))) @ rest
                turned = _blend(free / size, wanted, part[k])
                heads.append(turned)
                inside = tip(np.linalg.inv(m[turns.name]) @ m[carrier.name], place) - turns.pivot         # the point seen from the head, with a jaw as the clip has it
                goal = goal - turned @ (inside * size)
            goals.append(tip(back[k], goal))
            held.append(turns.pivot if turns else tip(np.linalg.inv(m[names[-1]]) @ m[carrier.name], place))
        goals, held = np.array(goals), np.array(held)
        # Not further than it can be, or it would shake at full stretch
        far = goals - pivots[0]
        size = np.linalg.norm(far, axis=1, keepdims=True)
        longest = 0.985 * sum(float(np.linalg.norm(b - a)) for a, b in zip(pivots, [*pivots[1:], end]))
        own = np.linalg.norm([(b @ m[names[-1]] @ np.append(h, 1.0))[:3] - pivots[0] for b, m, h in zip(back, mats, held)], axis=1, keepdims=True)
        room = np.maximum(longest, own)                # a chain that is straight at rest may stay so
        goals = pivots[0] + far * np.minimum(1.0, room / np.maximum(size, 1e-9))

        def bent(angles):
            """Matrix of the last bone, and where the end is. angles: (moments, bones, 2) in radians."""
            whole = np.tile(np.eye(4), (count, 1, 1))
            for i, pivot in enumerate(pivots):
                turn = np.tile(np.eye(4), (count, 1, 1))
                turn[:, :3, :3] = _turns(angles[:, i] @ square[i].T)
                turn[:, :3, 3] = pivot - turn[:, :3, :3] @ pivot
                whole = whole @ rows[:, i] @ turn
            return whole, np.einsum("tij,tj->ti", whole[:, :3, :3], held) + whole[:, :3, 3]
        angles = np.zeros((count, len(names), 2))
        step = 1e-4
        near, wide = np.minimum(1.0, part * 5)[:, None], min(7, count - 2)
        for k in range(64):                            # the smallest turns, all together, that bring the end there; and then so that no moment bends another way than the ones around it
            _, at = bent(angles)
            slope = np.zeros((count, 3, len(names) * 2))
            for j in range(len(names) * 2):
                more = angles.copy()
                more[:, j // 2, j % 2] += step
                slope[:, :, j] = (bent(more)[1] - at) / step
            flat = angles.reshape(count, -1)
            before = near * _soft(flat, wide, scene.loop) if k > 15 and wide > 1 else np.zeros_like(flat)
            wanted = goals - at + np.einsum("tij,tj->ti", slope, flat - before)
            square_ = slope @ slope.transpose(0, 2, 1) + np.eye(3) * (longest * 0.005) ** 2 * 0.05
            new = np.einsum("tji,tj->ti", slope, np.linalg.solve(square_, wanted[..., None])[..., 0])
            move = new + before - flat
            move *= np.minimum(1.0, 0.5 / np.maximum(np.abs(move).max(1, keepdims=True), 1e-9))
            angles = np.clip(flat + move, -most, most).reshape(angles.shape)
        whole, at = bent(angles)
        scene.missed[carrier.name] = [float(v) for v in np.linalg.norm(goals - at, axis=1) + np.maximum(0, (size - room)[:, 0])]
        for i, name in enumerate(names):
            rest = np.array(scene.bones[name].rotation, float)
            was = np.array(scene.angles(name), float)
            full = rotations(rest + was) @ _turns(angles[:, i] @ square[i].T)
            out[name, "rotation"] = _smooth_angles(full, rest, was)
        if turns:
            rest, was = np.array(scene.bones[turns.name].rotation, float), np.array(scene.angles(turns.name), float)
            between = np.array([np.linalg.inv(m[names[-1]]) @ m[turns.parent.name] for m in mats])[:, :3, :3]
            base = np.array([m[parent][:3, :3] if parent else np.eye(3) for m in mats]) @ whole[:, :3, :3] @ between
            base /= np.linalg.norm(base, axis=1, keepdims=True)
            out[turns.name, "rotation"] = _smooth_angles(base.transpose(0, 2, 1) @ np.array(heads), rest, was)
        return out
    return solver


def _smooth_angles(matrices, rest, was) -> list:
    """What to add to the angles that a bone has already, without a jump of half a turn on the way."""
    last, out = None, []
    for m, before in zip(matrices, was):
        last = nearest(euler(m), rest + before if last is None else last)
        out.append(tuple(last - rest - before))
    return out


def _turns(vectors) -> np.ndarray:
    """(n, 3, 3): turns around an axis, whose length is how far in radians."""
    size = np.linalg.norm(vectors, axis=1)
    x, y, z = (vectors / np.maximum(size, 1e-12)[:, None]).T
    zero = np.zeros_like(x)
    k = np.stack([np.stack([zero, -z, y], -1), np.stack([z, zero, -x], -1), np.stack([-y, x, zero], -1)], -2)
    return np.eye(3) + np.sin(size)[:, None, None] * k + (1 - np.cos(size))[:, None, None] * (k @ k)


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
