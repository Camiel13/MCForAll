"""Skeleton parts: chains for necks and tails, legs and wings. They make the bones; you dress them with boxes.

Every part remembers its joints, so the clips in `anim` know how to move it."""
import math
from dataclasses import dataclass, field

import numpy as np

from ..errors import McfaError
from .builder import Bone, flip, swap_side, vec


@dataclass
class Chain:
    """Bones in a row, such as a neck or a tail. points: where every bone starts, plus the end."""
    name: str
    bones: list[Bone]
    points: list[tuple]

    def __iter__(self):
        return iter(self.bones)

    def __len__(self):
        return len(self.bones)

    def __getitem__(self, i):
        return self.bones[i]

    def part(self, i: int) -> tuple:
        """Start and end point of a bone."""
        i = i % len(self.bones)
        return self.points[i], self.points[i + 1]


@dataclass
class Leg:
    """A leg with a hip, a knee, an optional hock and a foot. joints: where each bone starts; the last one is the foot."""
    name: str
    bones: list[Bone]
    joints: list[tuple]

    @property
    def foot(self) -> Bone:
        return self.bones[-1]

    def part(self, i: int) -> tuple:
        """Start and end point of a bone above the foot."""
        return self.joints[i], self.joints[i + 1]

    def mirrored(self) -> "Leg":
        """The same leg on the other side, with its boxes."""
        model = self.bones[0].model
        model.mirror(self.bones[0])
        return Leg(swap_side(self.name), [model.find(swap_side(b.name)) for b in self.bones], [flip(j) for j in self.joints])


@dataclass
class Wing:
    """A wing with an arm, a forearm, fingers of two bones each and skin between them, modelled flat and spread.

    side: +1 for the left wing, -1 for the right one. angles: how far every finger points backwards, in degrees.
    """
    name: str
    side: int
    arm: Bone
    forearm: Bone
    fingers: list[Chain]
    angles: list[float]
    webs: list[Bone] = field(default_factory=list)     # skin of every finger and then of the forearm and the arm

    def mirrored(self) -> "Wing":
        """The same wing on the other side, with its boxes."""
        model, swap = self.arm.model, lambda b: self.arm.model.find(swap_side(b.name))
        model.mirror(self.arm)
        fingers = [Chain(swap_side(c.name), [swap(b) for b in c.bones], [flip(p) for p in c.points]) for c in self.fingers]
        return Wing(swap_side(self.name), -self.side, swap(self.arm), swap(self.forearm), fingers, self.angles, [swap(b) for b in self.webs])


def chain(parent: Bone, name: str, points, light: "str | None" = None, density: "float | None" = None) -> Chain:
    """A row of bones from point to point: `name`1, `name`2, ... Each hangs on the one before it.

    Returns a `Chain` supporting `len(c)`, `c[i]`, and iteration over its bones (`for bone in c:`).
    Use `c.bones` for the bone list, `c.points` for the joint coordinates, and `c.part(i)` for the `(start, end)` pair
    of bone `i` (e.g. `bone.beam(*c.part(i), ...)`).
    """
    points = [vec(p, f"chain {name!r}") for p in points]
    if len(points) < 2:
        raise McfaError(f"chain {name!r}", "it has fewer than two points", "give the start and the end of every bone")
    bones = []
    for i, p in enumerate(points[:-1]):
        parent = parent.bone(f"{name}{i + 1}", p, light=light, density=density)
        bones.append(parent)
    return Chain(name, bones, points)


def curve(*points, count: int) -> list[tuple]:
    """`count` + 1 points at equal distances along a smooth line through the given points."""
    p = np.array(points, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    line = []
    for i in range(1, len(p) - 2):
        for u in np.linspace(0, 1, 40, endpoint=False):
            a, b, c, d = p[i - 1:i + 3]
            line.append(0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (3 * b - a - 3 * c + d) * u ** 3))
    line = np.array(line + [p[-2]])
    run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    return [tuple(round(float(np.interp(s, run, line[:, k])), 3) for k in range(3)) for s in np.linspace(0, run[-1], count + 1)]


def leg(parent: Bone, name: str, joints, light: "str | None" = None, density: "float | None" = None) -> Leg:
    """A leg through its joints: `(hip, knee, foot)` or `(hip, knee, hock, foot)`. The foot joint is where the foot turns.

    Returns a `Leg` with `.bones` (`[upper, lower, (hock,) foot]`), `.joints`, `.foot` (the last bone, marked as a foot),
    `.part(i)` (the `(start, end)` coordinate pair for bone `i` above the foot), and `.mirrored()` (mirrors the leg and
    all its boxes to the opposite side of the body).
    """
    joints = [vec(j, f"leg {name!r}") for j in joints]
    if len(joints) not in (3, 4):
        raise McfaError(f"leg {name!r}", f"it has {len(joints)} joints", "give hip, knee and foot, or hip, knee, hock and foot")
    bones = []
    for part, at in zip(("upper", "lower", "hock") if len(joints) == 4 else ("upper", "lower"), joints):
        parent = parent.bone(f"{name}_{part}", at, light=light, density=density)
        bones.append(parent)
    bones.append(parent.bone(f"{name}_foot", joints[-1], foot=True))
    return Leg(name, bones, joints)


def wing(parent: Bone, name: str, shoulder, arm: float, forearm: float, fingers, angles, bone, skin, thickness: float = 3.0,
         depth: float = 30.0, scallop: float = 0.22, claw=None, light: "str | None" = None, density: "float | None" = None) -> Wing:
    """A bat wing on the left side, spread flat. Use `.mirrored()` for the right one and `wings.fold` to fold it.

    arm, forearm: lengths in pixels. fingers: length of every finger. angles: their direction in degrees, 0 is outward and
    90 is straight back. bone, skin: materials. depth: how far the skin runs back along the arm. scallop: how deep the
    skin curves in between the fingers, 0..1. claw: material of a claw on the wrist.
    """
    if len(fingers) != len(angles) or len(fingers) < 2:
        raise McfaError(f"wing {name!r}", "fingers and angles do not match", "give one angle per finger, and at least two fingers")
    x, y, z = shoulder = vec(shoulder, f"wing {name!r} shoulder")
    webs, t = [], thickness

    def sheet(owner, label, low, high, height, shape):
        """Skin without thickness, a little below the bones. Its own bone, so that it can shrink when the wing folds."""
        web = owner.bone(f"{owner.name}_{label}", owner.pivot)
        from . import mat
        web.box((high[0] - low[0], 0, high[1] - low[1]), {"up": mat.cut(skin, shape)},
                center=((low[0] + high[0]) / 2, height, (low[1] + high[1]) / 2))
        return web

    def edge(u):
        """Scallop: 1 at both ends and deeper halfway."""
        return 1 - scallop * np.sin(np.pi * np.clip(u, 0, 1))

    upper = parent.bone(f"{name}_arm", shoulder, light=light, density=density)
    elbow, wrist = (x + arm, y, z), (x + arm + forearm, y, z)
    upper.beam(shoulder, elbow, (t * 1.25, t * 1.35), bone, axis="x", extend=t * 0.2)
    lower = upper.bone(f"{name}_forearm", elbow)
    lower.beam(elbow, wrist, (t, t * 1.1), bone, axis="x", extend=t * 0.3)
    if claw:
        lower.beam((wrist[0] - t * 0.2, y, z - t * 0.4), (wrist[0] + t * 0.5, y + t * 0.4, z - t * 2.3), (t * 0.55, t * 0.55), claw)

    back = fingers[-1] * math.sin(math.radians(angles[-1]))
    parts = []
    for k, (length, angle) in enumerate(zip(fingers, angles)):
        # Small steps in height keep folded fingers and their skin out of each other's plane
        fy, half = y - 0.16 * k, round(length * 0.52, 2)
        points = [(wrist[0], fy, z), (wrist[0] + half, fy, z), (wrist[0] + length, fy, z)]
        base = lower.bone(f"{name}_finger{k + 1}", points[0], rotation=(0, -angle, 0))
        tip = base.bone(f"{name}_finger{k + 1}_tip", points[1])
        base.beam(points[0], points[1], (t * 0.62, t * 0.7), bone, axis="x", inflate=-0.01 * k)
        tip.beam(points[1], points[2], (t * 0.4, t * 0.45), bone, axis="x", inflate=-0.01 * k)
        parts.append(Chain(f"{name}_finger{k + 1}", [base, tip], points))
        if k + 1 < len(fingers):
            gap, after = math.radians(angles[k + 1] - angle), fingers[k + 1]
            wide = min(length, after) * math.sin(gap) * 1.02 if gap < math.pi / 2 else after

            def shape(p, x0=wrist[0], length=length, after=after, gap=gap):
                dx, dz = p.x - x0, p.z - z
                f = np.arctan2(dz, np.maximum(dx, 1e-6)) / gap
                return (f <= 1.02) & (np.hypot(dx, dz) <= (length + (after - length) * f) * edge(f))
            webs.append(sheet(base, "web", (wrist[0], z), (points[1][0], z + wide), fy - 0.5, shape))
            webs.append(sheet(tip, "web", (points[1][0], z), (points[2][0], z + wide), fy - 0.5, shape))

    end = wrist[0] + fingers[-1] * math.cos(math.radians(angles[-1]))

    def trailing(p):
        f = (p.x - x) / (end - x)
        return p.z - z <= (depth + (back - depth) * np.clip(f, 0, 1)) * edge(f) + 0.5
    far = max(back, depth) + 1
    low = y - 0.16 * len(fingers) - 0.5
    webs.append(sheet(lower, "web", (elbow[0], z), (max(wrist[0], end), z + far), low, trailing))
    # Runs on under the skin of the forearm, so that no gap opens when the elbow bends
    webs.append(sheet(upper, "web", (x, z), (elbow[0] + depth * 0.5, z + far), low - 0.16, trailing))
    return Wing(name, 1, upper, lower, parts, list(angles), webs)
