"""Movement that follows from other movement: feet that stay where they stand, and tails that swing after a body."""
import math

import numpy as np

from ..model import ir
from ..model.pose import around, bone_matrices, rotation_matrix


class Scene:
    """The skeleton of a clip that is being finished, at every sample. `matrices[i][bone name]` is the world matrix."""

    def __init__(self, clip, tracks, times):
        self.times, self.loop = times, clip.loop == "loop"
        bones = [ir.Bone(b.name, b.pivot, b.parent.name if b.parent else None, b.rotation) for b in clip.model._bones]
        self.bones = {b.name: b for b in bones}
        self._model = ir.Model("", clip.model.detail, bones, {}, None)
        self._clip = ir.Clip(clip.name, clip.length, "hold", tracks)
        self.matrices = [bone_matrices(self._model, self._clip, t) for t in times]

    def still(self, bone: str) -> "Scene":
        """The same moments with this bone in its rest place."""
        other = object.__new__(Scene)
        other.times, other.loop, other.bones = self.times, self.loop, self.bones
        other.matrices = [{bone: np.eye(4)}] * len(self.times)
        return other


def euler(m: np.ndarray) -> tuple[float, float, float]:
    """Rotation in degrees, in file convention, of a rotation matrix (the reverse of rotation_matrix)."""
    y = math.asin(max(-1.0, min(1.0, -m[2, 0])))
    if abs(m[2, 0]) > 0.99999:
        return 0.0, math.degrees(y), -math.degrees(math.atan2(-m[0, 1], m[1, 1]))
    return -math.degrees(math.atan2(m[2, 1], m[2, 2])), math.degrees(y), -math.degrees(math.atan2(m[1, 0], m[0, 0]))


def plant(leg, path):
    """Solver: bend a rig.Leg so that its foot follows a path while the body moves freely.

    path: function (seconds) -> (x, y, z, pitch): shift of the foot from its rest place in pixels, and how far its toes
    point down in degrees. The foot itself stays level with the ground, and its boxes never go into it.

    A leg under the body (dog, horse) swings forward and back in its own plane. A leg that stands out sideways (spider,
    crab, lizard) turns around its hip instead, and bends in the plane from its hip to its foot.
    """
    names = [b.name for b in leg.bones]
    joints = [np.array(j, float) for j in leg.joints]
    hock = len(joints) == 4
    sole = _corners(leg.bones[-1]) - joints[-1]

    out = sideways(joints)
    axis = None if out is None else np.cross((0.0, 1.0, 0.0), out)        # what a leg that stands out bends around

    # A knee bends to one side only: between straight and folded up
    upper, lower = joints[1] - joints[0], joints[2] - joints[1]
    if out is None:
        (_, uy, uz), (_, ly, lz) = upper, lower
        straight = (math.degrees(math.atan2(lz, ly) - math.atan2(uz, uy)) + 180) % 360 - 180
    else:
        straight = (math.degrees(math.atan2(upper @ out, upper[1]) - math.atan2(lower @ out, lower[1])) + 180) % 360 - 180
    knee = sorted((straight - math.copysign(4, straight), straight - math.copysign(168, straight)))

    def lowest(pitch):
        return (sole @ rotation_matrix(pitch, 0, 0).T)[:, 1].min() if len(sole) else 0.0

    def solver(scene):
        turned = {(n, "rotation"): [] for n in names}
        guess = np.zeros(3)                            # hip in the plane of the leg, hip out of it, knee
        parent = scene.bones[names[0]].parent
        frames = list(zip(scene.times, scene.matrices))
        if scene.loop:                                 # come in from the end of the loop, so that both ends are the same
            frames = frames[len(frames) // 2:-1] + frames
        for t, mats in frames:
            body = mats[parent]
            x, y, z, pitch = path(t)
            y += lowest(0) - lowest(pitch)
            target = np.linalg.solve(body, np.append(joints[-1] + (x, y, z), 1.0))[:3]

            def place(v, joints=joints, pitch=pitch):
                """Where the foot joint ends up, and the turns of the bones above it."""
                if out is None:
                    turns = [rotation_matrix(v[0], 0, v[1]), rotation_matrix(v[2], 0, 0)]
                    if hock:                           # the part above the foot keeps its own slope, and lifts with the toes
                        turns.append(rotation_matrix(-(v[0] + v[2]) + pitch * 0.6, 0, 0))
                else:
                    turns = [rotation_matrix(0, v[1], 0) @ about(axis, v[0]), about(axis, v[2])]
                    if hock:
                        turns.append(about(axis, -(v[0] + v[2])))
                at, turn = joints[0].copy(), np.eye(3)
                for k, r in enumerate(turns):
                    turn = turn @ r
                    at = at + turn @ (joints[k + 1] - joints[k])
                return at, turns, turn
            for _ in range(12):
                at, turns, turn = place(guess)
                miss = target - at
                if np.abs(miss).max() < 1e-3:
                    break
                slope = np.column_stack([(place(guess + d)[0] - at) / 0.01 for d in np.eye(3) * 0.01])
                step = np.linalg.solve(slope.T @ slope + np.eye(3) * 2e-5, slope.T @ miss)
                guess = guess + np.clip(step, -25, 25)
                guess[0], guess[2] = np.clip(guess[0], -120, 120), np.clip(guess[2], *knee)
            at, turns, turn = place(guess)
            level = np.linalg.solve(body[:3, :3] @ turn, rotation_matrix(pitch, 0, 0))
            for name, r in zip(names, [*turns, level]):
                turned[name, "rotation"].append(euler(r))
        return {k: v[-len(scene.times):] for k, v in turned.items()}
    return solver


def sideways(joints) -> "np.ndarray | None":
    """The level direction from hip to foot of a leg that stands out sideways, or None for a leg under the body."""
    hip, end = np.array(joints[0], float), np.array(joints[-1], float)
    level = (end - hip) * (1, 0, 1)
    size = np.linalg.norm(level)
    # Further out than it is high, and more to the side than to the front
    if size < 1e-6 or size < 0.6 * abs(end[1] - hip[1]) or abs(level[0]) < abs(level[2]):
        return None
    return level / size


def about(axis, degrees: float) -> np.ndarray:
    """Turn around any axis (a unit vector), counter-clockwise when it points at you."""
    x, y, z = axis
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    a = math.radians(degrees)
    return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k


def _corners(bone) -> np.ndarray:
    """Corners of all boxes of a bone in the rest pose."""
    out = []
    for box in bone.cubes:
        low, size = np.array(box.origin) - box.inflate, np.array(box.size) + 2 * box.inflate
        points = np.array([low + size * (i & 1, i >> 1 & 1, i >> 2) for i in range(8)])
        if box.rotation:
            points = (points - box.pivot) @ rotation_matrix(*box.rotation).T + box.pivot
        out.append(points)
    return np.concatenate(out) if out else np.zeros((0, 3))


def trail(chain, stiffness: float = 1.6, damping: float = 0.55, weight: float = 0.6, sway: float = 0.5, pin: float = 0.0):
    """Solver: let a rig.Chain swing after the body that carries it, as a row of springs.

    stiffness: swings per second of the first bone; later bones are slower. damping: 1 stops without swinging back.
    weight: how much it lags behind turns, sway: behind shifts. pin: 0..1, holds the far end back (a neck with a heavy head).
    """
    names = [b.name for b in chain.bones]
    start = np.array(chain.points[0], float)
    along = np.array(chain.points[-1], float) - start
    side = -1.0 if along[2] > 0 else 1.0               # a tail points backwards: the same lag turns it the other way
    size = np.linalg.norm(along) / len(names)

    def solver(scene):
        parent = scene.bones[names[0]].parent
        mats = [m[parent] for m in scene.matrices] if parent else [np.eye(4)] * len(scene.times)
        turn = np.unwrap(np.array([_heading(m) for m in mats]), axis=0, period=360)
        place = np.array([(m @ np.append(start, 1))[:3] for m in mats])
        drive = np.column_stack([turn, place[:, 1], place[:, 0]])
        dt, length = 1 / 120, scene.times[-1]
        steps = max(2, round(length / dt))
        rounds = 5 if scene.loop else 1
        at = np.linspace(0, length, steps + 1)
        fine = np.column_stack([np.interp(at, scene.times, drive[:, k]) for k in range(4)])
        fine = _soft(fine, 9, scene.loop)
        h = length / steps
        if scene.loop:
            ring = fine[:-1]
            acc = (np.roll(ring, -1, 0) - 2 * ring + np.roll(ring, 1, 0)) / h ** 2
        else:
            acc = np.vstack([np.zeros((1, 4)), (fine[2:] - 2 * fine[1:-1] + fine[:-2]) / h ** 2])
        n = len(names)
        angle, speed = np.zeros((n, 2)), np.zeros((n, 2))
        log = np.zeros((steps + 1, n, 2))
        k = (2 * np.pi * stiffness * np.linspace(1, 0.72, n)) ** 2
        c = 2 * damping * np.sqrt(k)
        for r in range(rounds):
            for s in range(steps):
                if r == rounds - 1:
                    log[s] = angle
                a = acc[s]
                world = a[:2] * weight
                # Shifts pull on the whole chain; pixels per second squared over its length give a turn
                world = world + side * np.degrees(a[2:] / size) * np.array([-1, 1]) * sway * 0.06
                for i in range(n):
                    force = -k[i] * angle[i] - c[i] * speed[i] - world
                    speed[i] = speed[i] + force * h
                    angle[i] = angle[i] + speed[i] * h
                    world = world + force * 0.35
        log[steps] = log[0] if scene.loop else angle
        hold = 1 - pin * np.linspace(0, 1, n)
        out = {}
        for i, name in enumerate(names):
            v = np.column_stack([np.interp(scene.times, at, log[:, i, j]) for j in (0, 1)]) * hold[i]
            out[name, "rotation"] = [(float(p), float(y), 0.0) for p, y in np.clip(v, -35, 35)]
        return out
    return solver


def lie(bones, floor: float = 0.3, ease: float = 0.5, limit: float = 60.0):
    """Solver: bend a row of bones up wherever it would go through the ground, so that it comes to lie on it.

    floor: height in pixels at which the last bone rests; every earlier one stays `ease` pixels higher, which makes a
    curve instead of a corner. limit: most degrees per bone.
    """
    names = [b.name for b in bones]
    up = 1.0 if bones[-1].pivot[2] > bones[0].pivot[2] else -1.0   # a tail points backwards, a neck forwards
    shapes = []
    for b in bones:
        points = _corners(b)
        away = np.linalg.norm(points - b.pivot, axis=1)
        shapes.append(np.c_[points[away >= away.max() * 0.6], np.ones((away >= away.max() * 0.6).sum())])

    def solver(scene):
        out = {(n, "rotation"): [] for n in names}
        for mats in scene.matrices:
            parent = scene.bones[names[0]].parent
            before = np.linalg.inv(mats[parent])
            carry = mats[parent]
            for i, (name, shape) in enumerate(zip(names, shapes)):
                local = before @ mats[name]                # from the parent bone to this one, as the clip has it
                before = np.linalg.inv(mats[name])
                pivot = np.array(scene.bones[name].pivot, float)
                wanted = floor + ease * (len(names) - 1 - i)

                def height(turn):
                    return (shape @ (carry @ local @ around(pivot, rotation_matrix(turn, 0, 0))).T)[:, 1].min() - wanted
                turn = 0.0
                if height(0.0) < 0:
                    steps = [up * limit * k / 12 for k in range(13)]
                    k = next((k for k in range(1, 13) if height(steps[k]) >= 0), None)
                    # Not possible with this bone alone: take its highest place, the next one bends further
                    low, turn = (steps[k - 1], steps[k]) if k else (0.0, max(steps, key=height))
                    for _ in range(10 if k else 0):
                        half = (low + turn) / 2
                        low, turn = (low, half) if height(half) >= 0 else (half, turn)
                carry = carry @ local @ around(pivot, rotation_matrix(turn, 0, 0))
                out[name, "rotation"].append((turn, 0.0, 0.0))
        return out
    return solver


def _heading(m) -> tuple[float, float]:
    """(pitch, yaw) in file convention of the way that a bone looks."""
    d = m[:3, :3] @ np.array([0.0, 0.0, -1.0])
    return -math.degrees(math.asin(max(-1.0, min(1.0, d[1])))), math.degrees(math.atan2(-d[0], -d[2]))


def _soft(v, size: int, loop: bool):
    """Samples are straight lines with corners; take those off before looking at acceleration."""
    pad = size
    ends = np.vstack([v[-pad - 1:-1], v, v[1:pad + 1]]) if loop else np.vstack([np.repeat(v[:1], pad, 0), v, np.repeat(v[-1:], pad, 0)])
    if loop:                                           # a full turn per loop has to go on, not jump back
        drift = v[-1] - v[0]
        ends[:pad] -= drift
        ends[-pad:] += drift
    kernel = np.hanning(size + 2)[1:-1]
    kernel /= kernel.sum()
    out = np.column_stack([np.convolve(ends[:, k], kernel, "same") for k in range(v.shape[1])])
    return out[pad:-pad]
