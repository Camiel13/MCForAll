"""Skeleton parts: chains for necks and tails, legs, arms and wings. They make the bones; you dress them with boxes.

Every part remembers its joints, so the clips in `anim` know how to move it."""
import math
from dataclasses import dataclass, field

import numpy as np

from ..errors import McfaError
from . import ir
from .builder import Bone, along, flip, rounded, settle, swap_side, vec
from .paint import hash01
from .taper import Slice, skin


def _dress(bones, parts, sizes, material, bend, axis, joints, name, muscle: float = 0.0) -> None:
    """Tapering pieces along all parts, from the first size to the last, with as much overlap as their joints need. muscle: how much a bone swells below its joint."""
    rows = [sizes] if isinstance(sizes, (int, float)) else list(sizes)
    rows = [vec((*((r, r) if isinstance(r, (int, float)) else r), 0), f"dress {name!r} sizes")[:2] for r in rows]
    if not rows or any(min(r) < 0 or max(r) <= 0 for r in rows):
        raise McfaError(f"dress {name!r}", f"sizes={sizes!r} is not possible", "use pixels above 0, such as [8, 5] or [(9, 8), (3, 3)]; (6, 0) is flat, for cloth")
    detail, last = bones[0].model.detail, len(parts) - 1
    points = [np.array(p[0], float) for p in parts] + [np.array(parts[-1][1], float)]
    axis = axis or "xyz"[int(np.abs(points[-1] - points[0]).argmax())]
    line = [(b - a) / max(np.linalg.norm(b - a), 1e-6) for a, b in zip(points, points[1:])]
    flat = any(min(r) < 0.05 for r in rows)
    kinds = list(material) if isinstance(material, (list, tuple)) and not isinstance(material[0], (int, float)) else [material]
    kinds = [kinds[min(len(kinds) - 1, i)] for i in range(len(parts))]

    def size(u):
        """The size of a part; 0 is the middle of the first one, and halves are the joints."""
        u = u / max(1, last) * (len(rows) - 1)
        return np.array([np.interp(u, range(len(rows)), [r[j] for r in rows]) for j in (0, 1)])

    if flat or detail == ir.Detail.LITE:
        for i, (a, b) in enumerate(zip(points, points[1:])):
            more = [0.0, 0.0]
            for k, other in enumerate((i - 1, i + 1)):          # what two pieces need at a joint to stay closed on the outside when they bend; a block in the joint does that by itself
                turn = math.degrees(math.acos(max(-1.0, min(1.0, float(line[i] @ line[other]))))) if 0 <= other <= last else 0.0
                more[k] = max(size(i)) / 8 if joints and 0 <= other <= last else max(size(i)) / 2 * math.tan(math.radians(min(90.0, bend + turn)) / 2)
            bones[i].beam(a, b, tuple(size(i)), kinds[i], axis=axis, extend=tuple(more))
            if joints and i:
                across = (np.minimum(size(i - 1), size(i)) + size(i)) / 2 * 1.02
                block = {"z": (*across, across[1]), "y": (across[0], across[1], across[1]), "x": (across[1], *across)}[axis]
                bones[i].joint(tuple(float(v) for v in block), kinds[i - 1], rotation=along((0, 0, 0), tuple(line[i - 1] + line[i]), (1, 1), axis)[2])
    else:
        pieces = []                                    # (bone, slice): one skin over all of them, that bends in the joints
        for i, (a, b) in enumerate(zip(points, points[1:])):
            if not muscle:
                pieces.append((i, Slice(a, b, size(i - 0.5), size(i + 0.5), axis)))
                continue
            # A limb: thick below the joint, where its muscle is, and thin where the next one begins
            thin = np.minimum(size(i), size(min(last, i + 1))) * (1 - muscle * 0.12)
            begin = np.minimum(size(i - 1), size(i)) * (1 - muscle * 0.12) if i else size(0) * (1 + muscle * 0.3)
            thick = size(i) * (1 + muscle * (0.3 if i == 0 else 0.15))
            if i == 0 and joints:                      # a haunch or a shoulder that runs out into the body, instead of a post that stands beside it
                pieces.append((0, Slice(a - line[0] * max(thick) * 0.38, a, begin * 0.72, begin, axis)))
            if np.linalg.norm(b - a) > 1.2 * max(thick) and np.abs(thick - thin).max() > 0.4:
                middle = a + (b - a) * (0.3 if i else 0.4)
                pieces += [(i, Slice(a, middle, begin, thick, axis)), (i, Slice(middle, b, thick, thin, axis))]
            else:
                pieces.append((i, Slice(a, b, begin, thin, axis)))
        skin([(bones[i], kinds[i], one) for i, one in pieces], 0.14, bend=0.0 if joints else bend)
        for k, (i, one) in enumerate(pieces):
            if joints and k and pieces[k - 1][0] != i:          # a round hinge within the skin: nothing of it shows before the limb bends
                wide, deep = (float(v) for v in one.first)
                around = {"y": "x", "z": "x", "x": "z"}[axis]
                block = {"y": (wide * 0.86, deep * 0.9, deep * 0.9), "z": (wide * 0.86, deep * 0.9, deep * 0.9), "x": (wide * 0.9, wide * 0.9, deep * 0.86)}[axis]
                rounded(bones[i], block, kinds[i - 1], None, along((0, 0, 0), tuple(line[i - 1] + line[i]), (1, 1), axis)[2], around, 0.27 * min(block))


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
        """Start and end point of a bone. i: which one, 0 for the first."""
        i = i % len(self.bones)
        return self.points[i], self.points[i + 1]

    def dress(self, sizes, material, bend: float = 30.0, joints: bool = False, axis: "str | None" = None) -> "Chain":
        """Put a tapering beam along every bone, with just enough overlap that no gap opens when the chain bends.

        sizes: from the first bone to the last, as many as you like: 8, [8, 5] or [(9, 8), (6, 5), (2, 2)]; two numbers are
        (from side to side, the other way). material: one, or a list from the first bone to the last. bend: degrees that a joint turns in clips on top of the rest pose. joints: a rounded
        block at every joint as well. axis: which side of the beams lies along the chain, as in Bone.beam (default: the
        direction of the whole chain). Example: rig.chain(body, "tail", points).dress([7, 2], SKIN)
        """
        _dress(self.bones, [self.part(i) for i in range(len(self.bones))], sizes, material, bend, axis, joints, self.name)
        return self


@dataclass
class Limb:
    """One to three bones with a foot or a hand at the end. joints: where each bone starts."""
    name: str
    bones: list[Bone]
    joints: list[tuple]

    def part(self, i: int) -> tuple:
        """Start and end point of a bone above the foot or the hand. i: which one, 0 for the first."""
        return self.joints[i], self.joints[i + 1]

    def dress(self, sizes, material, bend: float = 60.0, joints: bool = True, axis: "str | None" = None, muscle: float = 0.4):
        """Put a beam along every bone above the foot or the hand, thinner towards the end, with a rounded knee or elbow.

        sizes: from the hip or shoulder down: 4, [6, 3] or [(5, 7), (4, 4), (3, 3)]; two numbers are (from side to side, the
        other way). material: one, or a list from the hip down, such as [FEATHERS, SCALES] for the leg of a bird; the last one goes on. bend, axis: as in Chain.dress. The foot or the hand is yours. joints: whether knees and elbows get a rounded block, and the hip or shoulder a
        round end that runs into the body. muscle: how much every part swells below its joint and thins out above the next one, 0 (a straight post, for a table or a robot) to 1.
        Example: leg.dress([(5, 6), 3], SKIN)
        """
        _dress(self.bones, [self.part(i) for i in range(len(self.joints) - 1)], sizes, material, bend, axis, joints, self.name, muscle)
        return self


@dataclass
class Leg(Limb):
    """A leg with a hip, a knee, an optional hock and a foot. joints: where each bone starts; the last one is the foot."""

    @property
    def foot(self) -> Bone:
        return self.bones[-1]

    def mirrored(self) -> "Leg":
        """The same leg on the other side, with its boxes."""
        model = self.bones[0].model
        model.mirror(self.bones[0])
        return Leg(swap_side(self.name), [model.find(swap_side(b.name)) for b in self.bones], [flip(j) for j in self.joints])


@dataclass
class Arm(Limb):
    """An arm with a shoulder, an elbow and a hand. joints: where each bone starts; the last one is the wrist. fingers: chains."""
    fingers: list[Chain] = field(default_factory=list)

    @property
    def hand(self) -> Bone:
        return self.bones[-1]

    def mirrored(self) -> "Arm":
        """The same arm on the other side, with its boxes."""
        model, swap = self.bones[0].model, lambda b: self.bones[0].model.find(swap_side(b.name))
        model.mirror(self.bones[0])
        fingers = [Chain(swap_side(c.name), [swap(b) for b in c.bones], [flip(p) for p in c.points]) for c in self.fingers]
        return Arm(swap_side(self.name), [swap(b) for b in self.bones], [flip(j) for j in self.joints], fingers)


@dataclass
class Feather:
    """One feather of a wing, on a bone of its own. row: "hand", "forearm" or "arm". angle: how far it points backwards, in degrees. share: 0 for the first of its row, the one
    furthest out, to 1 for the last."""
    bone: Bone
    row: str
    angle: float
    share: float


@dataclass
class Wing:
    """A wing with an arm and a forearm, modelled flat and spread: with fingers of two bones each and skin between them, or with a hand and feathers.

    side: +1 for the left wing, -1 for the right one. angles: how far every finger points backwards, in degrees.
    """
    name: str
    side: int
    arm: Bone
    forearm: Bone
    fingers: list[Chain]
    angles: list[float]
    webs: list[Bone] = field(default_factory=list)     # skin of every finger and then of the forearm and the arm
    hand: "Bone | None" = None
    feathers: list[Feather] = field(default_factory=list)

    def __post_init__(self):
        self.arm.model._wings.append(self)

    @property
    def bones(self) -> list[Bone]:
        """All its bones."""
        return [self.arm, self.forearm, *([self.hand] if self.hand else ()), *(b for f in self.fingers for b in f), *self.webs, *(f.bone for f in self.feathers)]

    def mirrored(self) -> "Wing":
        """The same wing on the other side, with its boxes."""
        model, swap = self.arm.model, lambda b: self.arm.model.find(swap_side(b.name))
        model.mirror(self.arm)
        fingers = [Chain(swap_side(c.name), [swap(b) for b in c.bones], [flip(p) for p in c.points]) for c in self.fingers]
        return Wing(swap_side(self.name), -self.side, swap(self.arm), swap(self.forearm), fingers, self.angles, [swap(b) for b in self.webs],
                    swap(self.hand) if self.hand else None, [Feather(swap(f.bone), f.row, f.angle, f.share) for f in self.feathers])


def chain(parent: Bone, name: str, points, light: "str | None" = None, density: "float | None" = None) -> Chain:
    """A row of bones from point to point: `name`1, `name`2, ... Each hangs on the one before it.

    Returns a `Chain` supporting `len(c)`, `c[i]`, and iteration over its bones (`for bone in c:`). `c.dress(sizes, material)`
    puts tapering boxes along it. Use `c.bones` for the bone list, `c.points` for the joint coordinates, and `c.part(i)`
    for the `(start, end)` pair of bone `i` (e.g. `bone.beam(*c.part(i), ...)`).
    """
    made = _row(parent, name, points, light, density)
    parent.model._chains.append(([b.name for b in made], tuple(b - a for a, b in zip(made.points[0], made.points[-1]))))
    return made


def _row(parent: Bone, name: str, points, light=None, density=None) -> Chain:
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
    """A leg through its joints: `(hip, knee, foot)` or `(hip, knee, hock, foot)`, or without a knee `(hip, foot)` for something short. The foot
    joint is where the foot turns.

    Returns a `Leg` with `.bones` (`[upper, (lower, (hock,)) foot]`), `.joints`, `.foot` (the last bone, marked as a foot, for
    your own boxes), `.dress(sizes, material)` (boxes for the bones above it, with a rounded knee), `.part(i)` (the `(start, end)` coordinate pair for bone `i` above the foot), and `.mirrored()` (mirrors the leg and
    all its boxes to the opposite side of the body).
    """
    joints = [vec(j, f"leg {name!r}") for j in joints]
    if len(joints) not in (2, 3, 4):
        raise McfaError(f"leg {name!r}", f"it has {len(joints)} joints", "give hip, knee and foot, or hip, knee, hock and foot, or only hip and foot")
    bones = []
    for part, at in zip(("upper", "lower", "hock"), joints[:-1]):
        parent = parent.bone(f"{name}_{part}", at, light=light, density=density)
        bones.append(parent)
    bones.append(parent.bone(f"{name}_foot", joints[-1], foot=True))
    return Leg(name, bones, joints)


def arm(parent: Bone, name: str, joints, fingers=(), light: "str | None" = None, density: "float | None" = None) -> Arm:
    """An arm through its joints: `(shoulder, elbow, wrist)`. fingers: points of every finger or claw, such as
    `[[(6, 8, -1), (6, 6, -2)], ...]`; each becomes a chain on the hand.

    Returns an `Arm` with `.bones` (`[upper, lower, hand]`), `.hand`, `.fingers`, `.part(i)`, `.dress(...)` and `.mirrored()`.
    `arms.reach` brings its hand to a point, and `arms.swing` lets it swing while walking.
    """
    joints = [vec(j, f"arm {name!r}") for j in joints]
    if len(joints) != 3:
        raise McfaError(f"arm {name!r}", f"it has {len(joints)} joints", "give shoulder, elbow and wrist")
    bones = []
    for part, at in zip(("upper", "lower", "hand"), joints):
        parent = parent.bone(f"{name}_{part}", at, light=light, density=density)
        bones.append(parent)
    return Arm(name, bones, joints, [_row(parent, f"{name}_finger{k + 1}_", points) for k, points in enumerate(fingers)])


def wing(parent: Bone, name: str, shoulder, arm: float, forearm: float, fingers, angles, bone, skin, thickness: float = 3.0,
         depth: float = 30.0, scallop: float = 0.22, claw=None, light: "str | None" = None, density: "float | None" = None, ragged: float = 0.0) -> Wing:
    """A bat wing on the left side, spread flat. Use `.mirrored()` for the right one and `wings.fold` to fold it.

    arm, forearm: lengths in pixels. fingers: length of every finger. angles: their direction in degrees, 0 is outward and
    90 is straight back. bone, skin: materials. depth: how far the skin runs back along the arm. scallop: how deep the
    skin curves in between the fingers, 0..1. claw: material of a claw on the wrist. shoulder: where it is fixed to the body, (x, y, z).
    ragged: how torn the skin is along its edge and near it, 0 (whole) to 1, for something old, dead or that has fought a lot.
    """
    if not 0 <= ragged <= 1:
        raise McfaError(f"wing {name!r}", f"ragged={ragged!r} is not possible", "use 0, for whole skin, to 1")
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

    def torn(p, u, out, seed):
        """True where skin is left. u: 0..1 along the edge, out: 0 at the bones to 1 at the edge."""
        if not ragged:
            return True
        at = np.clip(u, 0, 1) * 14 + 40.0
        i = np.floor(at).astype(int)
        nick = hash01(i, np.full(p.shape, seed)) * (1 - np.abs(at - i - 0.5) * 2) * 0.11            # small teeth all along it
        for k in range(3):                                                                     # and a few slits that run up into the skin
            a, b, c = (float(hash01(np.array([seed * 7 + k]), np.array([90 + j]))[0]) for j in range(3))
            nick = np.maximum(nick, (0.16 + 0.3 * b) * np.clip(1 - np.abs(u - (k + 0.2 + 0.6 * a) / 3 - 0.05 * (1 - out)) / (0.02 + 0.03 * c), 0, 1) ** 0.6)
        hole = (p.cloud(6, seed + 7) > 1.0 - 0.09 * ragged) & (out > 0.45)
        return (out <= 1 - nick * ragged) & ~hole

    upper = parent.bone(f"{name}_arm", shoulder, light=light, density=density)
    elbow, wrist = (x + arm, y, z), (x + arm + forearm, y, z)
    upper.beam(shoulder, elbow, (t * 1.25, t * 1.35), bone, axis="x", extend=t * 0.2)
    lower = upper.bone(f"{name}_forearm", elbow)
    lower.beam(elbow, wrist, (t, t * 1.1), bone, axis="x", extend=t * 0.3)
    if claw:
        lower.beam((wrist[0] - t * 0.2, y, z - t * 0.4), (wrist[0] + t * 0.5, y + t * 0.4, z - t * 2.3), (t * 0.55, t * 0.55), claw)

    back = fingers[-1] * math.sin(math.radians(angles[-1]))
    parts = []
    pieces = parent.model.detail.pick(1, 2, 3)
    for k, (length, angle) in enumerate(zip(fingers, angles)):
        # Small steps in height keep folded fingers and their skin out of each other's plane
        fy, half = y - 0.16 * k, round(length * 0.52, 2)
        points = [(wrist[0], fy, z), (wrist[0] + half, fy, z), (wrist[0] + length, fy, z)]
        base = lower.bone(f"{name}_finger{k + 1}", points[0], rotation=(0, -angle, 0))
        tip = base.bone(f"{name}_finger{k + 1}_tip", points[1])
        for part, (a, b), (thick, thin) in ((base, points[:2], (0.7, 0.52)), (tip, points[1:], (0.46, 0.2))):         # they run out into a point
            for i in range(pieces):
                at = [tuple(p + (q - p) * v / pieces for p, q in zip(a, b)) for v in (i, i + 1)]
                size = t * (thick + (thin - thick) * (i + 0.5) / pieces if pieces > 1 else thick * 0.9)
                part.beam(*at, (size * 0.9, size), bone, axis="x", inflate=-0.01 * k)
        parts.append(Chain(f"{name}_finger{k + 1}", [base, tip], points))
        if k + 1 < len(fingers):
            gap, after = math.radians(angles[k + 1] - angle), fingers[k + 1]
            wide = min(length, after) * math.sin(gap) * 1.02 if gap < math.pi / 2 else after

            def shape(p, x0=wrist[0], length=length, after=after, gap=gap, seed=k + 1):
                dx, dz = p.x - x0, p.z - z
                f = np.arctan2(dz, np.maximum(dx, 1e-6)) / gap
                far = np.hypot(dx, dz) / ((length + (after - length) * f) * edge(f))
                return (f <= 1.02) & (far <= 1) & torn(p, f, far, seed)
            webs.append(sheet(base, "web", (wrist[0], z), (points[1][0], z + wide), fy - 0.5, shape))
            webs.append(sheet(tip, "web", (points[1][0], z), (points[2][0], z + wide), fy - 0.5, shape))

    end = wrist[0] + fingers[-1] * math.cos(math.radians(angles[-1]))

    def trailing(p):
        f = (p.x - x) / (end - x)
        far = (depth + (back - depth) * np.clip(f, 0, 1)) * edge(f) + 0.5
        return (p.z - z <= far) & torn(p, f, (p.z - z) / far, 11)
    far = max(back, depth) + 1
    low = y - 0.16 * len(fingers) - 0.5
    webs.append(sheet(lower, "web", (elbow[0], z), (max(wrist[0], end), z + far), low, trailing))
    # Runs on under the skin of the forearm, so that no gap opens when the elbow bends
    webs.append(sheet(upper, "web", (x, z), (elbow[0] + depth * 0.5, z + far), low - 0.16, trailing))
    for one in (*webs, *(b for part in parts for b in part)):          # closed they lie against each other, as a fan does
        one.touches(*(o for o in (lower, *webs, *(b for part in parts for b in part)) if o is not one))
    return Wing(name, 1, upper, lower, parts, list(angles), webs)


def feathered(parent: Bone, name: str, shoulder, arm: float, forearm: float, length: float, bone, feather, covert=None, count=(7, 6, 3), thickness: float = 3.0,
              light: "str | None" = None, density: "float | None" = None) -> Wing:
    """A wing with feathers on the left side, spread flat: a bird, a griffin, a winged horse, an angel. Use `.mirrored()` for the right one. `wings.beat`, `wings.fold` and
    `wings.pose` move it like any wing: every feather has a bone of its own, so it closes like a fan.

    arm, forearm: lengths in pixels, about as long as each other. length: of the longest feather, near the tip; the others follow from it. bone: material of the arm, such as
    mat.feathers. feather: material of the long feathers, such as mat.feather. covert: material of the short row on top of them (default: the same), which `lite` leaves out. count: how
    many on the hand, the forearm and the arm. thickness: of the arm. Long and narrow glides, short and broad flutters.
    Example: `rig.feathered(body, "left_wing", (3, 18, -4), 9, 10, 22, mat.feathers("#6b4a32"), mat.feather("#54382a", "#2a1c16"), mat.feather("#8a6448"))`
    shoulder: where it is fixed to the body, (x, y, z).
    """
    where = f"wing {name!r}"
    count, short_row = tuple(count), parent.model.detail != ir.Detail.LITE
    if len(count) != 3 or not all(isinstance(n, int) and 1 <= n <= 14 for n in count) or count[0] < 2:
        raise McfaError(where, f"count={count!r} is not possible", "use three whole numbers up to 14: feathers on the hand (2 or more), the forearm and the arm")
    for what, value in (("arm", arm), ("forearm", forearm), ("length", length), ("thickness", thickness)):
        if not value > 0:
            raise McfaError(where, f"{what}={value!r} is not possible", "use a number above 0")
    x, y, z = shoulder = vec(shoulder, f"{where} shoulder")
    t, reach = thickness, length * 0.3
    elbow, wrist, end = (x + arm, y, z), (x + arm + forearm, y, z), (x + arm + forearm + reach, y, z)
    upper = parent.bone(f"{name}_arm", shoulder, light=light, density=density)
    upper.beam(shoulder, elbow, (t * 1.1, t * 1.7), bone, axis="x", extend=t * 0.3)
    lower = upper.bone(f"{name}_forearm", elbow)
    lower.beam(elbow, wrist, (t, t * 1.45), bone, axis="x", extend=t * 0.35, inflate=-0.02)
    hand = lower.bone(f"{name}_hand", wrist)
    hand.beam(wrist, end, (t * 0.8, t * 1.1), bone, axis="x", extend=t * 0.2, inflate=-0.04)
    owners, feathers = {"hand": hand, "forearm": lower, "arm": upper}, []
    high, step, total = y + t * 0.55, 0.08, 0          # above the arm, each a hair over the one before it, and the short row over all of them
    # Per row: the way of the first and the last feather, their lengths, and where they stand on the bone, from its end to its beginning
    rows = {"hand": ((4, 74), lambda u: 1 - 0.18 * max(0, 0.25 - u) / 0.25 - 0.34 * max(0, u - 0.25) ** 1.3, (end[0] - t * 0.2, wrist[0])),
            "forearm": ((80, 92), lambda u: 0.7 - 0.08 * u, (wrist[0] - forearm / count[1] * 0.6, elbow[0] + forearm / count[1] * 0.2)),
            "arm": ((93, 96), lambda u: 0.58 - 0.2 * u, (elbow[0] - arm / count[2] * 0.3, x + arm * 0.45))}
    for (row, (angles, size, (first, last))), n in zip(rows.items(), count):
        for k in range(n):
            u = k / max(1, n - 1)
            angle, long, at = angles[0] + (angles[1] - angles[0]) * u ** 0.85, length * size(u), first + (last - first) * u
            wide = max(abs(first - last) / max(1, n - 1) * 1.7, long * math.tan(math.radians((angles[1] - angles[0]) / max(1, n - 1))) * 0.75, t * 0.9)
            root = (at, high + step * total, z + t * 0.2)
            total += 1
            one = owners[row].bone(f"{name}_{row}_feather{k + 1}", root, rotation=(0, -angle, 0))
            one.box((long, 0, wide), {"up": feather}, center=(at + long / 2 - t * 0.2, root[1], root[2]))
            short = long * (0.42 if row == "hand" else 0.5)
            if short_row:
                one.box((short, 0, wide * 1.04), {"up": covert if covert is not None else feather}, center=(at + short / 2 - t * 0.2, root[1] + step * sum(count), root[2]))
            feathers.append(Feather(one, row, angle, u))
    lower.touches(upper)                               # folded they lie against each other
    hand.touches(upper, lower)
    return Wing(name, 1, upper, lower, [], [], [], hand, feathers)
