"""Physics that is worked out while building and saved as keyframes: falling apart, going limp, hanging and flapping.

It costs nothing in the game and looks the same on Java and Bedrock. The other side of it: a clip always falls the same way,
over the ground that it was made for, so make a few of them and let the game choose. For things that react to the world, see `behavior.body`; what those are made of is here too.
"""
import fnmatch
import math

import numpy as np

from ..errors import McfaError
from ..materials import MATERIALS, Material, material
from ..model.pose import rotation_matrix
from .solve import _corners, euler, nearest

__all__ = ["MATERIALS", "Material", "collapse", "hang", "material", "ragdoll"]
PIXELS = 16.0
STEPS = 12          # small steps per sample of the clip
CREEP, TIPS = 24.0, 9.0   # pixels and radians per second that a loose piece gets at most from what pushes it out: enough to slide off and to fall over
SIDES, EDGE = ("front", "back", "left", "right"), 8.0           # where the ground may differ, and how far from the middle that begins
MOST_TURN = 55.0    # degrees per sample; `mcfa check` calls more a jump


def collapse(clip, bones=None, start: float = 0.0, push=(0.0, 0.0, 0.0), burst: float = 1.5, spin: float = 90.0, bounce: float = 0.25,
             friction: float = 0.6, gravity: float = 20.0, seed: int = 1, ground: "dict[str, float] | None" = None, keep=()):
    """Let a model fall apart: from `start` every bone in the list comes loose, with the smaller bones below it, and falls.

    bones: loose pieces; leave out what should stay with its parent (default: every bone with boxes, except those of `keep`: names, such as ["*_eye", "*_lid"]). push: blocks per second that all pieces get. burst:
    how hard they fly away from the middle. spin: most degrees per second. bounce, friction: 0 to 1. gravity: blocks per
    second per second. The movement of the clip up to `start` goes on in the pieces. Call it last. For "once" or "hold" clips.
    seed: another number is another fall. ground: how high it is beside the middle block, in pixels, on the sides "front", "back", "left" and "right": {"front": -16} falls over the edge of a
    block. For dying, the game chooses between the clips death, death_2, death_3 and so on: those whose ground looks most like what is there, and one of them at random.
    """
    if bones is None:
        bones = [b for b in clip.model._bones if b.cubes and not any(fnmatch.fnmatchcase(b.name, k) for k in ([keep] if isinstance(keep, str) else keep))]
    clip._loose += _names(clip, bones, "collapse")
    clip._ground = _sides(clip, ground, "collapse")
    return clip.solve(_fall(clip, bones, start, push, burst, spin, bounce, friction, gravity, seed, None, clip._ground))


def ragdoll(clip, bones, start: float = 0.0, push=(0.0, 0.0, 0.0), bend: float = 70.0, spin: float = 20.0, bounce: float = 0.1,
            friction: float = 0.8, gravity: float = 20.0, seed: int = 1, ground: "dict[str, float] | None" = None):
    """Let a creature go limp and fall: like collapse, but the bones stay joined.

    bones: the ones that move by themselves, such as the body, the neck, the head and the parts of the legs. bend: degrees
    that a joint can turn away from how it was at `start`. ground: as in collapse.
    """
    clip._loose += _names(clip, bones, "ragdoll")
    clip._ground = _sides(clip, ground, "ragdoll")
    return clip.solve(_fall(clip, bones, start, push, 0.0, spin, bounce, friction, gravity, seed, bend, clip._ground))


def hang(clip, chain, stiffness: float = 0.0, damping: float = 0.12, wind=(0.0, 0.0, 0.0), gusts: float = 0.5, gravity: float = 20.0,
         floor: "float | None" = None, seed: int = 1):
    """Let a chain, a rope or a strip of cloth hang from its first bone, and swing with whatever the body does.

    chain: bones from the fixed end to the loose one (`rig.chain`). stiffness: 0 is a chain, 0.3 leather, 1 hardly bends.
    damping: how fast it comes to rest. wind: blocks per second. gusts: 0 is an even wind, 1 a wild one. floor: height in
    pixels that it does not go through. For cloth, hang a few strips next to each other. A looping clip ends as it starts.
    """
    if not 0 <= stiffness <= 1 or not 0 < damping <= 1:
        raise McfaError(f"clip {clip.name!r}, physics.hang", f"stiffness {stiffness} and damping {damping} are not possible", "use 0 to 1, and a damping above 0")
    return clip.solve(_hang(clip, list(chain), stiffness, damping, wind, gusts, gravity, floor, seed))


def _names(clip, bones, what):
    names = [getattr(b, "name", b) for b in bones]
    known = {b.name for b in clip.model._bones}
    for n in names:
        if n not in known:
            raise McfaError(f"clip {clip.name!r}, physics.{what}", f"there is no bone {n!r}", "use bones of this model")
    if not names:
        raise McfaError(f"clip {clip.name!r}, physics.{what}", "it has no bones", "give the bones that should move")
    return names


def _cross(w):
    x, y, z = w
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])


def _turn(w) -> np.ndarray:
    """Rotation matrix for a turn of |w| radians around w."""
    a = float(np.linalg.norm(w))
    if a < 1e-12:
        return np.eye(3)
    k = _cross(np.asarray(w) / a)
    return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k


def _axis(m) -> np.ndarray:
    """The turn of a rotation matrix as axis times radians."""
    a = math.acos(max(-1.0, min(1.0, (np.trace(m) - 1) / 2)))
    v = np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]])
    n = np.linalg.norm(v)
    return v * 0 if n < 1e-9 else v / n * a


def _rigid(m) -> np.ndarray:
    """The rotation of a matrix, without the scale."""
    u, _, v = np.linalg.svd(m[:3, :3])
    return u @ np.diag([1, 1, np.sign(np.linalg.det(u @ v))]) @ v


def _sides(clip, ground, what):
    if not ground:
        return None
    if not isinstance(ground, dict) or set(ground) - set(SIDES) or not all(isinstance(v, (int, float)) and -32 <= v <= 32 for v in ground.values()):
        raise McfaError(f"clip {clip.name!r}, physics.{what}", f"ground={ground!r} is not possible", 'give pixels, -32 to 32, for "front", "back", "left" or "right": {"front": -16}')
    return tuple(float(ground.get(k, 0)) for k in SIDES)


def _high(at, ground) -> float:
    """How high the ground is here: 0 on the block in the middle, and beside it what was said of that side."""
    x, z = at[0], at[2]
    if max(abs(x), abs(z)) <= EDGE:
        return 0.0
    return ground[(0 if z < 0 else 1) if abs(z) >= abs(x) else 2 if x > 0 else 3]           # the model looks to -Z, and its left is +X


def _out(at, ground):
    """How deep a point is in the ground, and the shortest way out: up, or through the side of a step."""
    depth, up = _high(at, ground) - at[1], np.array([0.0, 1.0, 0.0])
    if depth <= 0:
        return 0.0, up
    x, z = at[0], at[2]
    if max(abs(x), abs(z)) > EDGE:                                             # beside the middle block, in a step up
        far = max(abs(x), abs(z)) - EDGE
        way = np.array([0.0, 0.0, -np.sign(z)]) if abs(z) >= abs(x) else np.array([-np.sign(x), 0.0, 0.0])
        return (far, way) if far < depth and at[1] >= 0 else (depth, up)
    for high, far, way in ((ground[0], EDGE + z, (0.0, 0.0, -1.0)), (ground[1], EDGE - z, (0.0, 0.0, 1.0)), (ground[2], EDGE - x, (1.0, 0.0, 0.0)), (ground[3], EDGE + x, (-1.0, 0.0, 0.0))):
        if high < at[1] and far < depth:
            depth, up = far, np.array(way)
    return depth, up


class _Piece:
    """A box that falls. at: its middle in the world. turn: its rotation. points: its corners from the middle, untwisted."""

    def __init__(self, name, corners, mat, before, dt, random, burst, spin, push, middle):
        self.name = name
        low, high = corners.min(0), corners.max(0)
        self.center = (low + high) / 2                 # in the model at rest
        size = np.maximum(high - low, 0.5)
        grid = np.array([[i & 1, i >> 1 & 1, i >> 2] for i in range(8)]) - 0.5
        self.points = grid * size
        self.round = float(np.sort(size)[1]) * 0.42    # as a ball, for keeping pieces out of each other
        self.mass = float(np.prod(np.maximum(size, 1.0)))
        self.inertia = self.mass / 12 * (np.sum(size ** 2) - size ** 2)
        self.turn, self.at = _rigid(mat), (mat @ np.append(self.center, 1))[:3]
        was = (before @ np.append(self.center, 1))[:3]
        away = self.at - middle
        away = away / max(np.linalg.norm(away), 1e-6)
        self.v = (self.at - was) / dt + np.asarray(push, float) * PIXELS + (away + (0, 0.5, 0)) * burst * PIXELS * (0.6 + 0.8 * random.random())
        self.w = _axis(self.turn @ _rigid(before).T) / dt + random.normal(size=3) * math.radians(spin) * 0.5
        self.start = self.turn.copy()

    def moment(self, direction, arm):
        """How easily a push along `direction` at `arm` moves it."""
        r = self.turn.T @ _lever(arm, direction)
        return 1 / self.mass + float(np.sum(r * r / self.inertia))

    def nudge(self, push, arm):
        turn = self.turn @ ((self.turn.T @ _lever(arm, push)) / self.inertia)
        self.at = self.at + push / self.mass
        self.turn = _turn(turn) @ self.turn


def _fall(clip, bones, start, push, burst, spin, bounce, friction, gravity, seed, bend, ground):
    what = "collapse" if bend is None else "ragdoll"
    names = _names(clip, bones, what)
    if clip.loop == "loop":
        raise McfaError(f"clip {clip.name!r}, physics.{what}", "it is a looping clip, and nothing falls in a loop", 'make the clip with loop=False or loop="hold"')
    if not 0 <= start < clip.length:
        raise McfaError(f"clip {clip.name!r}, physics.{what}", f"start {start} is outside the clip", f"use 0 up to {clip.length:g}")
    model = {b.name: b for b in clip.model._bones}

    def owner(name):
        """The listed bone that this one goes along with, or None."""
        while name is not None and name not in chosen:
            name = model[name].parent.name if model[name].parent else None
        return name
    chosen = set(names)

    def solver(scene):
        random = np.random.default_rng(seed)
        order = [n for n in scene.bones if n in chosen]                       # parents first
        first = next(i for i, t in enumerate(scene.times) if t >= start - 1e-6)
        dt = scene.times[1] - scene.times[0]
        now, before = scene.matrices[first], scene.matrices[max(first - 1, 0)]
        corners = {n: [] for n in order}
        for b in clip.model._bones:
            if (o := owner(b.name)) is not None and b.cubes:
                # Where the boxes of a bone that goes along are, seen from its owner
                rel = np.linalg.solve(now[o], now[b.name])
                p = _corners(b)
                corners[o].append(p @ rel[:3, :3].T + rel[:3, 3])
        for n, c in corners.items():
            if not c:
                raise McfaError(f"clip {clip.name!r}, physics.{what}", f"bone {n!r} has no boxes, so it cannot fall", "leave it out of the list")
        boxes = {n: np.concatenate(c) for n, c in corners.items()}
        middle = np.mean([(now[n] @ np.append(b.mean(0), 1))[:3] for n, b in boxes.items()], 0)
        pieces = [_Piece(n, boxes[n], now[n], before[n], dt, random, burst, spin, push, middle) for n in order]
        index = {n: i for i, n in enumerate(order)}
        joints = []
        if bend is not None:
            for n in order:
                p = owner(model[n].parent.name) if model[n].parent else None
                if p is not None:
                    a, b, at = pieces[index[p]], pieces[index[n]], (now[n] @ np.append(model[n].pivot, 1))[:3]
                    joints.append((a, b, a.turn.T @ (at - a.at), b.turn.T @ (at - b.at), a.turn.T @ b.turn))
        joined = {(index[a.name], index[b.name]) for a, b, *_ in joints}
        gaps = {(i, k): min(pieces[i].round + pieces[k].round, float(np.linalg.norm(pieces[i].at - pieces[k].at)))
                for i in range(len(pieces)) for k in range(i + 1, len(pieces)) if (i, k) not in joined and (k, i) not in joined}
        world = {n: [now[n]] for n in order}
        h = dt / STEPS
        for _ in range(first + 1, len(scene.times)):
            for _ in range(STEPS):
                _advance(pieces, joints, gaps, h, gravity * PIXELS, bounce, friction, bend, ground)
            for p in pieces:
                m = np.eye(4)
                m[:3, :3] = p.turn @ p.start.T @ now[p.name][:3, :3]          # keeps a scale that the clip had
                m[:3, 3] = p.at - m[:3, :3] @ p.center
                world[p.name].append(m)
        return _tracks(scene, clip.model._bones, order, first, world, boxes, ground)
    return solver


def _advance(pieces, joints, gaps, h, gravity, bounce, friction, bend, ground):
    old, spun = [(p.at, p.turn, p.v.copy()) for p in pieces], [p.w.copy() for p in pieces]
    for p in pieces:
        p.v[1] -= gravity * h
        p.v *= 1 - 0.05 * h
        p.w *= 1 - 0.4 * h
        p.at = p.at + p.v * h
        p.turn = _turn(p.w * h) @ p.turn
    for a, b, ra, rb, rest in joints:
        arm_a, arm_b = a.turn @ ra, b.turn @ rb
        gap = (b.at + arm_b) - (a.at + arm_a)
        size = np.linalg.norm(gap)
        if size > 1e-9:
            n = gap / size
            force = size / (a.moment(n, arm_a) + b.moment(n, arm_b)) * n
            a.nudge(force, arm_a)
            b.nudge(-force, arm_b)
        # A joint does not turn further than `bend` away from how it was
        twist = _axis(b.turn @ (a.turn @ rest).T)
        far = np.linalg.norm(twist) - math.radians(bend)
        if far > 0:
            fix, share = twist / np.linalg.norm(twist) * far * 0.5, a.mass / (a.mass + b.mass)
            a.turn, b.turn = _turn(fix * (1 - share)) @ a.turn, _turn(-fix * share) @ b.turn
    for (i, k), gap in gaps.items():                                           # as balls: enough to make a pile
        a, b = pieces[i], pieces[k]
        d = b.at - a.at
        far = float(np.linalg.norm(d))
        if 1e-6 < far < gap:
            share, n = a.mass / (a.mass + b.mass), d / far * (gap - far) * 0.3
            a.at, b.at = a.at - n * (1 - share), b.at + n * share
    touching = []
    for i, p in enumerate(pieces):
        arms = p.points @ p.turn.T
        for arm in arms:
            depth, up = (-(p.at[1] + arm[1]), np.array([0.0, 1.0, 0.0])) if ground is None else _out(p.at + arm, ground)
            if depth <= 0:
                continue
            weight = p.moment(up, arm)
            p.nudge(up * depth / weight, arm)
            # Friction: what touches the ground goes back where it was, as far as the pressure allows
            was = old[i][0] + old[i][1] @ (p.turn.T @ arm)
            slide = (p.at + arm - was) * (1 - np.abs(up))
            size = np.linalg.norm(slide)
            if size > 1e-9:
                n = slide / size
                p.nudge(-n * min(size, friction * depth * 1.5) / p.moment(n, arm), arm)
        if ((p.points @ p.turn.T)[:, 1].min() + p.at[1] if ground is None else min(c[1] - _high(c, ground) for c in p.points @ p.turn.T + p.at)) < 0.02:
            touching.append(i)
    for i, p in enumerate(pieces):
        at, turn, v = old[i]
        p.v = (p.at - at) / h
        p.w = _axis(p.turn @ turn.T) / h
        if bend is None:                               # what comes out of the ground or out of another piece is put there, and not shot away
            for now, most in ((p.v, max(float(np.linalg.norm(v)) + gravity * h, CREEP)), (p.w, max(float(np.linalg.norm(spun[i])), TIPS))):
                if (fast := float(np.linalg.norm(now))) > most:
                    now *= most / fast
        if i in touching:
            if v[1] < -40:                             # a real fall, not lying there
                p.v[1] = max(p.v[1], -v[1] * bounce)
            p.w *= 1 - 5 * friction * h
            p.v[[0, 2]] *= 1 - 3 * friction * h
            if np.linalg.norm(p.v) < 5 and np.linalg.norm(p.w) < 0.5:          # comes to rest instead of trembling
                p.v *= 0.9
                p.w *= 0.9


def _tracks(scene, bones, order, first, world, boxes, ground):
    """What to add to the tracks of these bones so that they are where `world` says, from sample `first`."""
    out = {}
    done = [dict(m) for m in scene.matrices]
    for b in bones:                                                            # parents first
        parent = b.parent.name if b.parent else None
        if b.name not in order:
            if parent is not None:                                             # goes along with its parent
                for i in range(first, len(done)):
                    done[i][b.name] = done[i][parent] @ np.linalg.solve(scene.matrices[i][parent], scene.matrices[i][b.name])
            continue
        turns, moves, last = [], [], None
        for i in range(len(scene.times)):
            base = done[i][parent] if parent else np.eye(4)
            here = np.linalg.solve(scene.matrices[i][parent] if parent else np.eye(4), scene.matrices[i][b.name])
            if i <= first:
                turns.append((0.0, 0.0, 0.0))
                moves.append((0.0, 0.0, 0.0))
                last = np.array(euler(_rigid(here)))
                if i == first:
                    zero = last
                continue
            target = world[b.name][i - first]
            local = np.linalg.solve(base, target)
            angles = nearest(np.array(euler(_rigid(local))), last)
            # Near a turn of 90 degrees sideways these numbers can run away; then it takes a moment longer to catch up
            angles = last + np.clip(angles - last, -MOST_TURN, MOST_TURN)
            last = angles
            own = nearest(np.array(euler(_rigid(here))), zero)
            pivot = np.append(np.asarray(b.pivot, float), 1)
            placed = base @ _placed(b, angles, local)
            corners = boxes[b.name] @ placed[:3, :3].T + placed[:3, 3]
            low = corners[:, 1].min() if ground is None else -max((d for d, way in (_out(c, ground) for c in corners) if way[1]), default=0.0)
            if low < 0:
                placed[1, 3] -= low
            done[i][b.name] = placed
            turns.append(tuple(angles - own))
            moves.append(tuple((np.linalg.solve(base, placed) @ pivot - here @ pivot)[:3]))
        out[b.name, "rotation"], out[b.name, "position"] = turns, moves
    return out


def _placed(bone, angles, local):
    """The matrix with these angles and the pivot where `local` has it."""
    pivot, m = np.asarray(bone.pivot, float), local.copy()
    m[:3, :3] = rotation_matrix(*angles) @ (_rigid(local).T @ local[:3, :3])
    m[:3, 3] = (local @ np.append(pivot, 1))[:3] - m[:3, :3] @ pivot
    return m


def _hang(clip, chain, stiffness, damping, wind, gusts, gravity, floor, seed):
    names = _names(clip, chain, "hang")
    model = {b.name: b for b in clip.model._bones}
    for a, b in zip(names, names[1:]):
        if model[b].parent is None or model[b].parent.name != a:
            raise McfaError(f"clip {clip.name!r}, physics.hang", f"bone {b!r} does not hang on {a!r}", "give the bones of one chain in order, from rig.chain")
    pivots = [np.array(model[n].pivot, float) for n in names]
    last = _corners(model[names[-1]])
    if len(last):                                                              # its loose end: the far side of the last box
        end = last[np.argsort(-np.linalg.norm(last - pivots[-1], axis=1))[:4]].mean(0)
    else:
        end = pivots[-1] + (pivots[-1] - pivots[-2] if len(pivots) > 1 else (0, -4, 0))
    rest = [*pivots, end]
    lengths = [float(np.linalg.norm(b - a)) for a, b in zip(rest, rest[1:])]
    if min(lengths) < 1e-3:
        raise McfaError(f"clip {clip.name!r}, physics.hang", "two bones of the chain turn around the same point", "give every bone its own pivot")

    def solver(scene):
        random = np.random.default_rng(seed)
        phase, parent = random.random(3) * math.tau, model[names[0]].parent
        mats = [m[parent.name] if parent else np.eye(4) for m in scene.matrices]
        n, dt = len(scene.times) - 1, scene.times[1] - scene.times[0]
        h, blow = dt / STEPS, np.array(wind, float) * PIXELS

        def pose(m, points=rest):
            return np.array([(m @ np.append(p, 1))[:3] for p in points])

        def air(t):
            """Wind that is the same again at the end of a loop."""
            u = math.tau * t / clip.length
            return blow * (1 + gusts * (0.6 * math.sin(2 * u + phase[0]) + 0.4 * math.sin(5 * u + phase[1]))) \
                + np.array([blow[2], 0, -blow[0]]) * gusts * 0.35 * math.sin(3 * u + phase[2])
        at = pose(mats[0])
        old, seen = at.copy(), []
        rounds = 4 if scene.loop else 1
        if not scene.loop:                                                     # it already hangs when the clip begins
            for _ in range(80 * STEPS):
                at, old = move(at, old, mats[0], air(0), h, pose)
        for turn in range(rounds):
            seen = [at.copy()]
            for i in range(n):
                for k in range(STEPS):
                    u = (k + 1) / STEPS
                    m = mats[i] * (1 - u) + mats[i + 1] * u
                    at, old = move(at, old, m, air((i + u) * dt), h, pose)
                seen.append(at.copy())
        if scene.loop:                                                         # what little is left goes away over the loop
            miss = seen[-1] - seen[0]
            seen = [p - miss * (i / n) for i, p in enumerate(seen)]
        out = {(name, "rotation"): [] for name in names}
        previous = {}
        for i, points in enumerate(seen):
            base = mats[i]
            for k, name in enumerate(names):
                here = np.linalg.solve(scene.matrices[i][model[name].parent.name] if model[name].parent else np.eye(4), scene.matrices[i][name])
                rel = here @ np.append(rest[k + 1], 1) - here @ np.append(rest[k], 1)
                goal = np.linalg.solve(_rigid(base), points[k + 1] - points[k])
                own = _rigid(here)
                target = _between(rel[:3], goal) @ own
                angles = np.array(euler(target))
                angles = nearest(angles, previous.get(name, np.zeros(3)))
                if name in previous:
                    angles = previous[name] + np.clip(angles - previous[name], -MOST_TURN, MOST_TURN)
                    target = rotation_matrix(*angles)
                previous[name] = angles
                out[name, "rotation"].append(tuple(angles - nearest(np.array(euler(own)), np.zeros(3))))
                step = np.eye(4)
                step[:3, :3] = target
                pivot = here @ np.append(model[name].pivot, 1)
                step[:3, 3] = pivot[:3] - target @ np.asarray(model[name].pivot, float)
                base = base @ step
        return out

    def move(at, old, m, air, h, pose):
        v = (at - old) / h
        v = v * (1 - min(1.0, damping * 6 * h * 3))
        new = at + v * h
        new[1:, 1] -= gravity * PIXELS * h * h
        new[1:] += (air - v[1:]) * h * h * 1.5
        still = pose(m)
        new[0] = still[0]
        for _ in range(4):
            for k, size in enumerate(lengths):
                d = new[k + 1] - new[k]
                far = float(np.linalg.norm(d))
                fix = d / max(far, 1e-9) * (far - size)
                if k == 0:
                    new[1] -= fix
                else:
                    new[k] += fix / 2
                    new[k + 1] -= fix / 2
        if stiffness:
            new[1:] += (still[1:] - new[1:]) * (1 - (1 - stiffness) ** (h * 60))
        if floor is not None:
            new[1:, 1] = np.maximum(new[1:, 1], floor)
        return new, at
    return solver


def _lever(a, b) -> np.ndarray:
    """np.cross for two single directions, ten times as fast."""
    (x, y, z), (u, v, w) = a, b
    return np.array([y * w - z * v, z * u - x * w, x * v - y * u])


def _between(a, b) -> np.ndarray:
    """The smallest turn that brings direction a to direction b."""
    a, b = a / max(np.linalg.norm(a), 1e-9), b / max(np.linalg.norm(b), 1e-9)
    axis, cos = np.cross(a, b), float(np.clip(a @ b, -1, 1))
    size = np.linalg.norm(axis)
    if size < 1e-9:
        return np.eye(3) if cos > 0 else _turn(np.cross(a, (1, 0, 0) if abs(a[0]) < 0.9 else (0, 1, 0)) * math.pi)
    return _turn(axis / size * math.atan2(size, cos))


