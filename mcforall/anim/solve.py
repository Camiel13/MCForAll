"""Movement that follows from other movement: feet that stay where they stand, and tails that swing after a body."""
import math

import numpy as np

from ..model import ir
from ..model.geometry import outline
from ..model.pose import around, bone_poses, euler, rotation_matrix, sample


class Scene:
    """The skeleton of a clip that is being finished, at every sample. `matrices[i][bone name]` is the world matrix."""

    def __init__(self, clip, tracks, times, missed=None):
        self.times, self.loop = times, clip.loop == "loop"
        self.missed: dict[str, list[float]] = {} if missed is None else missed     # per foot or hand and sample: pixels from its place
        self.before: dict[str, dict] = {}              # per bone of a leg: its tracks as an earlier solver left them, when this one takes over from it
        self.fits: dict[str, float] = {}               # per foot that cannot take these steps: the length of the cycle that it can do
        bones = [ir.Bone(b.name, b.pivot, b.parent.name if b.parent else None, b.rotation) for b in clip.model._bones]
        self.bones = {b.name: b for b in bones}
        self._model = ir.Model("", clip.model.detail, bones, {}, None)
        self._clip = ir.Clip(clip.name, clip.length, "hold", tracks)
        names = [b.name for b in bones]
        self.matrices = [{None: np.eye(4), **dict(zip(names, m))} for m in bone_poses(self._model, self._clip, times)]        # None: what hangs on nothing

    def angles(self, bone: str) -> list[tuple]:
        """What the clip already turns this bone, per sample, in degrees on top of its rest pose."""
        keys = self._clip.tracks.get(bone, {}).get("rotation", [(0.0, ir.REST["rotation"])])
        return [sample(keys, t) for t in self.times]

    def rest(self, bone: str) -> np.ndarray:
        """The world matrix of a bone in the rest pose."""
        return bone_poses(self._model, ir.Clip("", 1.0, "hold", {}), [0.0])[0][list(self.bones).index(bone)]

    def still(self, bone: str) -> "Scene":
        """The same moments with this bone in its rest place."""
        other = object.__new__(Scene)
        other.times, other.loop, other.bones, other.missed = self.times, self.loop, self.bones, self.missed
        other.matrices = [{None: np.eye(4), bone: np.eye(4)}] * len(self.times)
        return other


CROUCH, ROOM = 0.2, 0.25      # share of its legs that a body comes down for long steps, and pixels that a foot may miss before it does


def _limits(legs):
    """Per leg its joints, how far its foot can be from its hip, and where it ends; and how far a body on them comes down at most."""
    joints = [[np.array(j, float) for j in leg.joints] for leg in legs]
    most = np.array([math.sqrt(a * a + b * b + 2 * a * b * math.cos(math.radians(FOLDED[0]))) if b else a * (1 + STRETCH) for a, b in
                     ((float(np.linalg.norm(j[1] - j[0])), float(np.linalg.norm(j[2] - j[1])) if len(j) > 2 else 0.0) for j in joints)])
    ends = [j[-1] - (j[3] - j[2]) if len(j) == 4 else j[-1] for j in joints]           # a hock keeps its slope, so the bone below it does not count
    limit = CROUCH * max(j[0][1] - j[-1][1] for j in joints)
    return joints, most, ends, limit


def longest_step(legs, down: float = CROUCH) -> float:
    """Pixels that the ground can pass under a foot that stands, from as far in front as every leg reaches to as far behind. down: share of its legs that the body comes down for it."""
    joints, most, ends, _ = _limits(legs)
    lower = down * max(j[0][1] - j[-1][1] for j in joints)
    return max(0.0, 2 * min(math.sqrt(max(0.0, (0.95 * m) ** 2 - (e[0] - j[0][0]) ** 2 - (j[0][1] - e[1] - lower) ** 2)) - abs(e[2] - j[0][2]) for m, e, j in zip(most, ends, joints)))


def crouch(legs, paths, pace: float):
    """Solver: a body whose legs are too short for these steps comes down, as people and animals do, but not further than CROUCH. pace: pixels that the
    ground passes per second of the cycle while a foot stands. When it is still not enough, `Scene.fits` gets the length of a cycle that would be."""
    joints, most, ends, limit = _limits(legs)

    def solver(scene):
        hang = [scene.bones[leg.bones[0].name].parent for leg in legs]
        away, up = [], []
        for t, mats in zip(scene.times, scene.matrices):
            for j, end, path, parent in zip(joints, ends, paths, hang):
                away.append(np.linalg.solve(mats[parent], np.append(end + path(t)[:3], 1.0))[:3] - j[0])
                up.append(mats[parent][1, :3])
        away, up, longest = np.array(away), np.array(up), np.tile(most, len(scene.times))

        def short(down):
            return float((np.linalg.norm(away + down * up, axis=1) - longest).max())
        if short(0) <= ROOM or limit <= 0:
            return {}
        loose = None in hang                           # legs that hang on nothing have no body to bring down
        down = 0.0 if loose else next((d for d in np.arange(0.25, limit, 0.25) if short(d) <= -0.03 * most.min()), limit)      # not quite straight, or a knee snaps
        if short(down) > 0.1:
            half = min(math.sqrt(max(0.0, (0.95 * m) ** 2 - (e[0] - j[0][0]) ** 2 - (j[0][1] - e[1] - down) ** 2)) - abs(e[2] - j[0][2]) for m, e, j in zip(most, ends, joints))
            scene.fits.update({leg.bones[-1].name: max(0.0, 2 * half / pace) for leg in legs})
        return {} if loose else {(b, "position"): [(0.0, -float(down), 0.0)] * len(scene.times) for b in _carry(scene.bones, hang)}
    return solver


def _carry(bones, names) -> list[str]:
    """The nearest bone that carries all of these, or the topmost ones when there is none."""
    lines = []
    for n in dict.fromkeys(names):
        lines.append([])
        while n is not None:
            lines[-1].append(n)
            n = bones[n].parent
    return next(([n] for n in lines[0] if all(n in line for line in lines)), list(dict.fromkeys(line[-1] for line in lines)))


HIP = 120.0         # degrees that a hip or shoulder turns from its rest pose
FOLDED = (4.0, 168.0)   # degrees that a knee is bent: never quite straight, and never flat against the bone above it


def plant(leg, path):
    """Solver: bend a rig.Leg so that its foot follows a path while the body moves freely.

    path: function (seconds) -> (x, y, z, pitch): shift of the foot from its rest place in pixels, and how far its toes
    point down in degrees. The foot itself stays level with the ground, and its boxes never go into it.

    A leg under the body (dog, horse) swings forward and back in its own plane. A leg that stands out sideways (spider,
    crab, lizard) turns around its hip instead, and bends in the plane from its hip to its foot. Where a foot cannot go, it
    comes as near as it can, and `Scene.missed` remembers by how much, for `mcfa check`.
    """
    names = [b.name for b in leg.bones]
    joints = [np.array(j, float) for j in leg.joints]
    if len(joints) == 2:
        return whole(leg, _post(names, joints, path, _corners(leg.bones[-1]) - joints[-1]))
    sole = _corners(leg.bones[-1]) - joints[-1]

    def lowest(pitch):
        return (sole @ rotation_matrix(pitch, 0, 0).T)[:, 1].min() if len(sole) else 0.0
    bend = limb(joints)

    def solver(scene):
        parent = scene.bones[names[0]].parent
        turned, last, missed = {(n, "rotation"): [] for n in names}, None, []
        for t, mats in zip(scene.times, scene.matrices):
            body = mats[parent]
            x, y, z, pitch = path(t)
            y += lowest(0) - lowest(pitch)
            target = np.linalg.solve(body, np.append(joints[-1] + (x, y, z), 1.0))[:3]
            turns, turn, miss = bend(target, pitch * 0.6, last)
            level = np.linalg.solve(body[:3, :3] @ turn, rotation_matrix(pitch, 0, 0))
            last = [nearest(euler(r), last[k] if last else np.zeros(3)) for k, r in enumerate([*turns, level])]
            missed.append(miss)
            for name, angles in zip(names, last):
                turned[name, "rotation"].append(tuple(angles))
        scene.missed[names[-1]] = missed
        return turned
    return whole(leg, solver)


def whole(leg, solver):
    """Marks a solver that says how a whole leg stands, so that it takes over from an earlier one."""
    solver.whole = [b.name for b in leg.bones]
    return solver


SHRINK, STRETCH = 0.55, 0.12     # shares of its length that a leg without a knee goes up into the body, and comes out of it


def _post(names, joints, path, sole):
    """Solver for a leg without a knee, as most animals of the game have: it turns at the hip, and slides up into the body as
    far as the foot comes nearer. Its top is out of sight there."""
    rest = joints[1] - joints[0]
    size = float(np.linalg.norm(rest))

    def lowest(pitch):
        return (sole @ rotation_matrix(pitch, 0, 0).T)[:, 1].min() if len(sole) else 0.0

    def solver(scene):
        parent = scene.bones[names[0]].parent
        out, last, missed = {(names[0], "rotation"): [], (names[0], "position"): [], (names[1], "rotation"): []}, None, []
        for t, mats in zip(scene.times, scene.matrices):
            body = mats[parent]
            x, y, z, pitch = path(t)
            y += lowest(0) - lowest(pitch)
            away = np.linalg.solve(body, np.append(joints[1] + (x, y, z), 1.0))[:3] - joints[0]
            far = float(np.linalg.norm(away)) or 1e-6
            axis = np.cross(rest, away)
            sine = float(np.linalg.norm(axis))
            turn = about(axis / sine, math.degrees(math.atan2(sine, float(rest @ away)))) if sine > 1e-9 else np.eye(3)
            slide = min(STRETCH, max(-SHRINK, far / size - 1)) * size
            level = np.linalg.solve(body[:3, :3] @ turn, rotation_matrix(pitch, 0, 0))
            last = [nearest(euler(r), last[k] if last else np.zeros(3)) for k, r in enumerate((turn, level))]
            out[names[0], "rotation"].append(tuple(last[0]))
            out[names[0], "position"].append(tuple(away / far * slide))
            out[names[1], "rotation"].append(tuple(last[1]))
            missed.append(abs(far - size - slide))
        scene.missed[names[-1]] = missed
        return out
    return solver


def triangle(a: float, b: float, far: float) -> tuple[float, float]:
    """Two bones of length a and b whose end is `far` from their start: how far the second one is bent, and how far the first one
    points past the end. In radians. Never quite straight and never folded flat; then the end comes as near as it can."""
    longest, shortest = (math.sqrt(a * a + b * b + 2 * a * b * math.cos(math.radians(k))) for k in FOLDED)
    far = min(longest, max(shortest, far))
    bent = math.acos(max(-1.0, min(1.0, (far * far - a * a - b * b) / (2 * a * b))))
    return bent, math.atan2(b * math.sin(bent), a + b * math.cos(bent))


def limb(joints):
    """How two bones, with an optional third one that keeps its slope, bring their end to a point. Worked out from the triangle
    that they make, so the same point always gives the same pose, and a point that moves smoothly gives a smooth turn.

    Returns a function (target in the space of the parent, degrees that the third bone tips, the angles before this) ->
    (matrix per bone, their product, pixels that the end stays away from the target).
    """
    joints = [np.array(j, float) for j in joints]
    hip, end = joints[0], joints[-1]
    out = sideways(joints)
    # The plane in which it bends: `up` and `ahead` lie in it and `axis` is square to it. A leg under the body tilts that
    # plane around Z, one that stands out sideways turns it around Y. sign: which way the angles of the file run
    up, ahead, axis, sign = (np.array([0.0, 1, 0]), np.array([0.0, 0, 1]), np.array([1.0, 0, 0]), -1.0) if out is None else \
        (np.array([0.0, 1, 0]), out, np.cross((0.0, 1.0, 0.0), out), 1.0)

    def turn(degrees):
        return rotation_matrix(degrees, 0, 0) if out is None else about(axis, degrees)

    def flat(v):
        return np.array([v @ up, v @ ahead])
    upper, lower = flat(joints[1] - hip), flat(joints[2] - joints[1])
    third = joints[3] - joints[2] if len(joints) == 4 else None
    beside = (joints[2] - hip) @ axis                  # how far the foot stands next to the plane through the hip
    a, b = float(np.hypot(*upper)), float(np.hypot(*lower))
    slope = math.atan2(upper[1], upper[0])
    rest = _wrap(math.degrees(math.atan2(lower[1], lower[0]) - slope))
    # A knee bends to one side only. When it is drawn straight: forward under a body, and up when the leg stands out sideways
    side = math.copysign(1.0, rest) if abs(rest) > 0.5 else -1.0 if out is None else 1.0

    def solve(target, tip=0.0, last=None):
        more = turn(tip) @ third if third is not None and out is None else third if third is not None else np.zeros(3)
        away, wide = target - hip, beside + more @ axis
        # First the plane: tilt it until the point lies in it
        if out is None:
            level = np.array([away[0], away[1]])
            size = math.sqrt(max(0.0, level @ level - wide * wide))
            tilt = _wrap(math.degrees(math.atan2(away[1], away[0]) - math.atan2(-size, wide)))
            # Above the hip there is no such tilt; let it go to 0 on the way there
            tilt *= _soft_step(-away[1] / (0.25 * (a + b)))
            plane = rotation_matrix(0, 0, -tilt)
        else:
            level = np.array([away @ ahead, away @ axis])
            size = math.sqrt(max(0.0, level @ level - wide * wide))
            tilt = _wrap(math.degrees(math.atan2(level[1], level[0]) - math.atan2(wide, size)))
            tilt = max(-HIP, min(HIP, tilt))
            plane = rotation_matrix(0, tilt, 0)
        # Then the triangle of the two bones in it
        point = flat(plane.T @ away - more)
        knee, ahead_of = triangle(a, b, float(np.hypot(*point)))
        first = _wrap(math.degrees(math.atan2(point[1], point[0]) - side * ahead_of - slope))
        if last is not None:                           # go on from where it was, instead of around the other way
            before = sign * last[0][0 if out is None else 2] if out is None else first
            first += 360 * round((before - first) / 360)
        if abs(first) > HIP:                           # the hip stops here; the knee comes as near as it can
            first = math.copysign(HIP, first)
            at = point - a * np.array([math.cos(math.radians(first) + slope), math.sin(math.radians(first) + slope)])
            bent = side * _wrap(math.degrees(math.atan2(at[1], at[0]) - slope) - first)
            knee = math.radians(max(FOLDED[0], min(FOLDED[1], bent if bent > -90 else bent + 360)))
        second = side * math.degrees(knee) - rest
        turns = [plane @ turn(sign * first), turn(sign * second)]
        if third is not None:
            turns.append(turn(-sign * (first + second) + (tip if out is None else 0.0)))
        whole, place = np.eye(3), hip.copy()
        for k, r in enumerate(turns):
            whole = whole @ r
            place = place + whole @ (joints[k + 1] - joints[k])
        return turns, whole, float(np.linalg.norm(target - place))
    return solve


def _wrap(degrees: float) -> float:
    return (degrees + 180.0) % 360.0 - 180.0


def _soft_step(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def nearest(angles, last) -> np.ndarray:
    """The same rotation as other numbers, so that it goes on smoothly from the last one."""
    x, y, z = angles
    options = [np.array(o, float) for o in ((x, y, z), (x + 180, 180 - y, z + 180))]
    options = [o - 360 * np.round((o - last) / 360) for o in options]
    return min(options, key=lambda o: float(np.abs(o - last).sum()))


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
        points = outline(box) if box.edge else np.array([low + size * (i & 1, i >> 1 & 1, i >> 2) for i in range(8)])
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


def _hangs(bone, after) -> list:
    """What moves along with a bone of a row, without the rest of that row."""
    out, inside = [], {bone.name}
    for b in bone.model._bones:
        if b.parent is not None and b.parent.name in inside and (after is None or b.name != after.name):
            out.append(b)
            inside.add(b.name)
    return out


def lie(bones, floor: float = 0.3, ease: float = 0.5, limit: float = 60.0, amount=1.0):
    """Solver: bend a row of bones up wherever it would go through the ground, so that it comes to lie on it.

    floor: height in pixels at which the last bone rests; every earlier one stays `ease` pixels higher, which makes a
    curve instead of a corner. But what lies lower than that at rest, as a snake does, may stay so low. limit: most degrees per bone.
    amount: how much of it is done, 0 to 1, or a function of the time. What hangs on a bone counts as a part of it.
    """
    names = [b.name for b in bones]
    up = 1.0 if bones[-1].pivot[2] > bones[0].pivot[2] else -1.0   # a tail points backwards, a neck forwards
    much = amount if callable(amount) else (lambda t: amount)
    shapes, hanging = [], []
    for b, after in zip(bones, [*bones[1:], None]):
        points = _corners(b)
        along = np.array(after.pivot if after else points.mean(0) if len(points) else b.pivot, float) - b.pivot
        away = (points - b.pivot) @ along
        far = away >= away.max(initial=0) * 0.6        # its end: what lies at its own joint it cannot lift
        shapes.append(np.c_[points[far], np.ones(far.sum())])
        reach, more = away.max(initial=0) * 0.6, []
        for h in _hangs(b, after):
            there = np.c_[_corners(h), np.ones(len(_corners(h)))]
            keep = (there[:, :3] - b.pivot) @ along >= reach
            if keep.any():
                more.append((h.name, there[keep]))
            if hanging and not keep.all():                 # what hangs around its own joint only the bone before it lifts
                hanging[-1].append((h.name, there[~keep]))
        hanging.append(more)

    lowest = [min([float(s[:, 1].min(initial=np.inf)), *(float(p[:, 1].min()) for _, p in more)]) for s, more in zip(shapes, hanging)]
    wants = [max(floor, min(floor + ease * (len(names) - 1 - i), low)) for i, low in enumerate(lowest)]

    def solver(scene):
        out = {(n, "rotation"): [] for n in names}
        for t, mats in zip(scene.times, scene.matrices):
            part = min(1.0, max(0.0, much(t)))
            parent = scene.bones[names[0]].parent
            before = np.linalg.inv(mats[parent])
            carry = mats[parent]
            for i, (name, shape) in enumerate(zip(names, shapes)):
                if part and hanging[i]:                    # as it hangs now, seen from this bone
                    here = np.linalg.inv(mats[name])
                    shape = np.concatenate([shape, *(p @ (here @ mats[n]).T for n, p in hanging[i])])
                local = before @ mats[name]                # from the parent bone to this one, as the clip has it
                before = np.linalg.inv(mats[name])
                pivot = np.array(scene.bones[name].pivot, float)

                def height(turn, wanted=wants[i], shape=shape):
                    return (shape @ (carry @ local @ around(pivot, rotation_matrix(turn, 0, 0))).T)[:, 1].min() - wanted
                turn = 0.0
                if part and height(0.0) < 0:
                    steps = [up * limit * k / 12 for k in range(13)]
                    k = next((k for k in range(1, 13) if height(steps[k]) >= 0), None)
                    # Not possible with this bone alone: take its highest place, the next one bends further
                    low, turn = (steps[k - 1], steps[k]) if k else (0.0, max(steps, key=height))
                    for _ in range(10 if k else 0):
                        half = (low + turn) / 2
                        low, turn = (low, half) if height(half) >= 0 else (half, turn)
                turn *= part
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
