"""Parts that stay out of each other: the smallest extra turn that brings a tail, an arm or a folded wing outside a body."""
import numpy as np

from ..errors import McfaError
from ..model.clash import Clash
from ..model.ir import Clip, REST
from ..model.pose import bone_poses, rotations

LIMIT = 45.0        # degrees that a bone may turn for it
ROUNDS, PUSHES = 5, 12   # every round smooths the turns in time and pushes out again what that brought back
MOST = 8             # points per moment that push at the same time
SPACING = 2.5       # pixels between the points that are looked at


def solid(model) -> Clash:
    """The boxes of a model that is being built, worked out once for all clips."""
    key = [(len(b.cubes), *b.others) for b in model._bones]
    if getattr(model, "_solid", (None,))[0] != key:
        model._solid = key, Clash(bones=model._bones)
    return model._solid[1]


def names_of(what, model, where: str) -> list[str]:
    """Bone names of a bone, a chain, a leg, an arm, a wing, a name, or a list of those."""
    if isinstance(what, str):
        if model.find(what) is None:
            raise McfaError(where, f"there is no bone {what!r}", f"use one of {', '.join(b.name for b in model._bones[:8])}")
        return [what]
    if hasattr(what, "webs") or hasattr(what, "joints"):
        return [b.name for b in what.bones]
    if hasattr(what, "cubes"):
        return [what.name]
    if hasattr(what, "__iter__"):
        return [n for w in what for n in names_of(w, model, where)]
    raise McfaError(where, f"{what!r} is not a part of the model", "give a bone, or what rig.chain, rig.leg, rig.arm or rig.wing returned")


def movers_of(what, model, where: str) -> list[str]:
    """The bones that may turn: all of a chain, a limb without its hand or foot, and the arm and forearm of a wing."""
    if hasattr(what, "webs"):
        return [what.arm.name, what.forearm.name]
    if hasattr(what, "joints"):
        return [b.name for b in what.bones[:-1]]
    if isinstance(what, (list, tuple)):
        return [n for w in what for n in movers_of(w, model, where)]
    return names_of(what, model, where)


def _smooth(w, loop: bool, reach: int) -> np.ndarray:
    """A running average over the moments (first axis) that a loop goes round in."""
    kernel = np.hanning(2 * reach + 3)[1:-1]
    kernel /= kernel.sum()
    n = len(w) - 1 if loop else len(w)
    out = np.zeros_like(w)
    for k, share in zip(range(-reach, reach + 1), kernel):
        at = (np.arange(n) + k) % n if loop else np.clip(np.arange(n) + k, 0, n - 1)
        out[:n] += share * w[at]
    if loop:
        out[-1] = out[0]
    return out


class _Contact:
    """Where the moving bones are inside the others, and which way is out."""

    def __init__(self, clash: Clash, movers, around, gap: float):
        self.clash, self.gap = clash, gap
        index = clash.index
        self.movers = [index[n] for n in movers]
        self.owner = {}                                # bone -> the last mover above it, which carries it
        for i, up in enumerate(clash.parent):
            if i in self.movers:
                self.owner[i] = self.movers.index(i)
            elif up in self.owner:
                self.owner[i] = self.owner[up]
        others = {index[n] for n in around} if around is not None else set(range(len(clash.parent)))
        self.points, self.pairs, self.middle = {}, [], {}
        for a, b in clash.pairs:
            a, b = int(a), int(b)
            if a in self.owner and b not in self.owner and b in others:
                points, allowed = self._free(a, b)
                if len(points):
                    # All boxes of b in one product, which is much faster than one by one
                    turn = clash.solids.turn[clash.boxes[b]]
                    self.pairs.append((a, b, points, allowed, turn.transpose(1, 0, 2).reshape(3, -1)))
                    self.middle[b] = np.einsum("ki,kij->kj", clash.solids.center[clash.boxes[b]], turn)
        self.which = np.array([p[0] for p in self.pairs], int), np.array([p[1] for p in self.pairs], int)

    def _free(self, a, b):
        """The points of a to look at for b, and how deep each of them may be: what is closer at rest may stay so."""
        if a not in self.points:
            points = self.clash.points[a][0]
            cell = np.round(points / SPACING)
            middle = points.mean(0)
            order = np.argsort(-np.linalg.norm(points - middle, axis=1), kind="stable")     # corners first
            _, first = np.unique(cell[order], axis=0, return_index=True)
            self.points[a] = order[np.sort(first)]
        rest = self.clash.rest(a, b)[self.points[a]]
        keep = rest <= 0.05
        return self.clash.points[a][0][self.points[a]][keep], np.maximum(0.0, rest[keep] + self.gap)

    def deepest(self, poses, moments):
        """The worst points per moment, at most one for every two bones that meet: how deep it is (0 is free), which mover carries it,
        where it is and the shift that brings it out."""
        found, c, s, gap = [], self.clash, self.clash.solids, self.gap
        poses = poses[moments]
        ball, block = ((poses[..., :3, :3] @ v[:, :3, None])[..., 0] + poses[..., :3, 3] for v in (c.ball, c.block))
        one, two = self.which
        close = ((ball[:, one] - block[:, two]) ** 2).sum(-1) < (c.ball[one, 3] + c.block[two, 3] + gap) ** 2
        for i in np.nonzero(close.any(0))[0]:
            a, b, points, allowed, flat = self.pairs[i]
            near = np.nonzero(close[:, i])[0]
            pa, pb = poses[:, a], poses[:, b]
            back = np.linalg.inv(pb[near])
            rel = back @ pa[near]
            at = points @ rel[:, :3, :3].transpose(0, 2, 1) + rel[:, None, :3, 3]
            boxes = c.boxes[b]
            m, p = np.nonzero(((at - c.block[b, :3]) ** 2).sum(-1) < (c.block[b, 3] + gap) ** 2)
            if not len(m):
                continue
            q = (at[m, p] @ flat).reshape(len(m), -1, 3) - self.middle[b]       # in the space of every box
            deep = (s.half[boxes] + gap - np.abs(q)).min(-1).max(1) - allowed[p]
            for j, pivot, radius in c.joints(a, b):
                world = np.einsum("tij,j->ti", poses[near, j], np.append(pivot, 1))[:, :3]
                local = np.einsum("tij,tj->ti", back[:, :3, :3], world) + back[:, :3, 3]
                deep = np.where(((at[m, p] - local[m]) ** 2).sum(1) > radius * radius, deep, 0.0)
            worst = np.zeros(len(near))
            np.maximum.at(worst, m, deep)
            rows = np.nonzero((deep > 1e-3) & (deep >= worst[m]))[0]
            _, first = np.unique(m[rows], return_index=True)
            rows = rows[first]
            if len(rows):
                u, depth, place, out = near[m[rows]], np.zeros(len(moments)), np.zeros((len(moments), 3)), np.zeros((len(moments), 3))
                depth[u] = deep[rows]
                shift = self._way_out(at[m[rows], p[rows]], points[p[rows]], boxes, allowed[p[rows]])
                place[u] = np.einsum("tij,tj->ti", pa[u][:, :3, :3], points[p[rows]]) + pa[u][:, :3, 3]
                out[u] = np.einsum("tij,tj->ti", pb[u][:, :3, :3], shift)
                found.append((depth, np.full(len(moments), self.owner[a]), place, out))
        if not found:
            return np.zeros((len(moments), 1)), np.zeros((len(moments), 1), int), *np.zeros((2, len(moments), 1, 3))
        depth, carrier, place, out = (np.stack(v, 1) for v in zip(*found))
        first = np.argsort(-depth, axis=1, kind="stable")[:, :MOST]
        return tuple(np.take_along_axis(v, first if v.ndim == 2 else first[..., None], 1) for v in (depth, carrier, place, out))

    def _way_out(self, at, home, boxes, allowed) -> np.ndarray:
        """The shortest shift along a side of one of the boxes after which a point is in none of them. One towards its place at rest
        counts as shorter: it came from there, and in the next moment the way out should be the same one."""
        s = self.clash.solids
        half, turn, center = s.half[boxes] + self.gap, s.turn[boxes], s.center[boxes]

        axes, middle = turn.transpose(1, 0, 2).reshape(3, -1), np.einsum("ki,kij->kj", center, turn)

        def inside(points):
            q = (points @ axes).reshape(len(points), -1, 3) - middle
            return q, (half - np.abs(q)).min(-1)
        q, deep = inside(at)
        some, box = np.nonzero(deep > 0)               # which points are in which boxes
        away = np.maximum(np.linalg.norm(home - at, axis=1), 1e-9)[:, None]
        best, cost = np.zeros_like(at), np.full(len(at), np.inf)
        for axis in range(3):
            for sign in (1.0, -1.0):
                far = half[box, axis] - sign * q[some, box, axis]
                move = sign * far[:, None] * turn[box, :, axis]
                left = inside(at[some] + move * 1.001)[1].max(-1).clip(0)            # still inside another box
                back = sign * ((home - at)[some] * turn[box, :, axis]).sum(-1) / away[some, 0]
                price, way = np.full(deep.shape, np.inf), np.zeros((*deep.shape, 3))
                price[some, box], way[some, box] = far * (1.75 - 0.75 * back) + 4 * left, move
                k, rows = price.argmin(1), np.arange(len(at))
                better = price[rows, k] < cost
                cost = np.where(better, price[rows, k], cost)
                best[better] = way[rows, k][better]
        size = np.linalg.norm(best, axis=1)
        return best * (np.maximum(size - allowed, 0) / np.maximum(size, 1e-9))[:, None]


def apart(model, movers: list[str], around: "list[str] | None", gap: float):
    """Solver: turn these bones as little as possible, so that they and what hangs on them stay outside the others."""

    def solver(scene):
        contact = _Contact(solid(model), movers, around, gap)
        if not contact.pairs:
            return {}
        names = [b.name for b in contact.clash.model.bones]
        world = np.array([[m[n] for n in names] for m in scene.matrices])
        parent, index, loop = contact.clash.parent, contact.clash.index, scene.loop
        mine = [i for i in range(len(names)) if i in contact.owner]
        link = {i: (np.linalg.inv(world[:, parent[i]]) if parent[i] >= 0 else np.eye(4)) @ world[:, i] for i in mine}
        # Angles as the clip writes them, so that what is smooth here is smooth in the game too. extra: what gets added, in degrees
        angles = np.array([np.array(scene.angles(names[i])) + scene.bones[names[i]].rotation for i in contact.movers]).transpose(1, 0, 2)
        extra = np.zeros_like(angles)

        def placed(t):
            """World matrices with the extra turns, of these moments."""
            out = world[t].copy()
            more = np.zeros((len(t), len(contact.movers), 4, 4))
            more[..., :3, :3] = rotations(angles[t]).transpose(0, 1, 3, 2) @ rotations(angles[t] + extra[t])
            more[..., 3, 3] = 1
            for k, i in enumerate(contact.movers):
                pivot = np.array(scene.bones[names[i]].pivot, float)
                more[:, k, :3, 3] = pivot - more[:, k, :3, :3] @ pivot
            for i in mine:
                out[:, i] = (out[:, parent[i]] if parent[i] >= 0 else np.eye(4)) @ link[i][t]
                if i in contact.movers:
                    out[:, i] = out[:, i] @ more[:, contact.movers.index(i)]
            return out
        above = np.array([[_over(parent, i, k) for i in contact.movers] for k in contact.movers])   # [k, i]: i carries k

        def push() -> float:
            """Turn a little until nothing is inside. Every step takes the worst points together. Returns how deep the worst still is."""
            t, worst = np.arange(len(world)), []
            for _ in range(PUSHES):
                poses = placed(t)
                full = np.zeros((len(world),) + poses.shape[1:])
                full[t] = poses
                depth, carrier, place, out = contact.deepest(full, t)
                busy = depth.max(1) > 0.02
                worst.append(float(depth.max()))
                if not busy.any() or len(worst) > 4 and worst[-1] > 0.9 * worst[-5]:
                    break
                t, carrier, place, out, poses = t[busy], carrier[busy], place[busy], out[busy], poses[busy]
                size = np.linalg.norm(out, axis=-1)
                normal = out / np.maximum(size, 1e-9)[..., None]
                pivots = np.stack([np.einsum("tij,j->ti", poses[:, i], np.append(scene.bones[names[i]].pivot, 1))[:, :3]
                                   for i in contact.movers], 1)
                lever = np.cross(place[:, :, None] - pivots[:, None], normal[:, :, None]) * above[carrier][..., None]   # (t, row, mover, 3)
                now = angles[t] + extra[t]
                r = poses[:, contact.movers][..., :3, :3]
                r = r / np.linalg.norm(r, axis=-2, keepdims=True)
                first, second = rotations(now * (0, 0, 1)), rotations(now * (0, 1, 1))
                parents = r @ rotations(now).transpose(0, 1, 3, 2)
                axes = parents @ np.stack([-second[..., 0], first[..., 1], np.broadcast_to((0.0, 0, -1), now.shape)], -1)     # of the angles x, y, z
                rows = np.einsum("tkmi,tmij->tkmj", lever, axes).reshape(len(t), size.shape[1], -1)
                most = rows @ rows.transpose(0, 2, 1) + np.eye(size.shape[1])
                step = np.einsum("tkm,tk->tm", rows, np.linalg.solve(most, np.minimum(size, 6.0)[..., None])[..., 0]).reshape(now.shape)
                step = np.degrees(step)
                step *= np.minimum(1.0, 15 / np.maximum(np.abs(step).max((1, 2)), 1e-9))[:, None, None]
                extra[t] = np.clip(extra[t] + step, -LIMIT, LIMIT)
            return worst[-1]
        for r in range(ROUNDS):
            left = push()
            if not extra.any():
                return {}
            if r < ROUNDS - 1 or left > gap + 0.5:     # there is no room for it: rather through something than with a jump. The checker tells
                # First over a long time, so that all moments choose the same way out, and then shorter
                extra = _smooth(extra, loop, max(3, len(world) // 5) if r < 2 else 3 if r != ROUNDS - 2 else 1)
        if loop:
            extra[-1] = extra[0]
        return {(names[i], "rotation"): [tuple(v) for v in extra[:, k]] for k, i in enumerate(contact.movers)}
    return solver


def _over(parent, i, k) -> bool:
    while k >= 0 and k != i:
        k = parent[k]
    return k == i


# What a folded wing may do to lie beside the body: degrees less roll, degrees that the fingers stay further out, part that is left of
# the width of the skin at the arm, and pixels that the shoulder shifts outward and up. With what one step of each costs
ROOM = (0.0, 0.0, 1.0, 0.0, 0.0)
CHOICES = (range(-15, 61, 5), range(-15, 41, 5), (1.0, 0.8, 0.6, 0.45, 0.3, 0.2), np.arange(0, 8.1, 0.5), np.arange(0, 5.1, 0.5))
PRICE = (0.1, 0.13, 6.0, 1.2, 1.5)


def fold_room(model, wing, pose, others, first=None, gap: float = 0.15) -> tuple:
    """What a folded wing needs to lie outside the body, as in ROOM. pose: function (these) -> {bone: (turn, scale, shift)}.
    others: wings, which do not count. first: where to begin, such as the answer for the wing on the other side."""
    clash = solid(model)
    named = {clash.index[n] for n in names_of(wing, model, "wings.fold")}
    mine = {i for i in range(len(clash.parent)) if any(_over(clash.parent, j, i) for j in named)}
    skip = {clash.index[n] for w in others for n in names_of(w, model, "wings.fold")}
    pairs = [(int(a), int(b)) for a, b in clash.pairs if a in mine and b not in mine and b not in skip]

    def cost(options):
        frames = [pose(v) for v in options]
        tracks = {n: {c: [(float(t), f[n][k] or REST[c]) for t, f in enumerate(frames)] for k, c in enumerate(("rotation", "scale", "position"))}
                  for n in frames[0]}
        poses = bone_poses(clash.model, Clip("fold", float(len(frames)), "hold", tracks), range(len(frames)))
        inside = sum((clash.depth(a, b, poses, 1 + len(clash.points[a][0]) // 400, gap).sum(1) for a, b in clash.meet(pairs, poses, gap)), np.zeros(len(options)))
        return inside * 20 + [sum((abs(v - r) * p) ** (1 if k > 1 else 2) for k, (v, r, p) in enumerate(zip(o, ROOM, PRICE))) for o in options]
    starts = [first] if first else [(lean, out, narrow, aside, up) for lean in (0.0, 25.0, 50.0) for out in (0.0, 15.0) for narrow in (1.0, 0.6, 0.3) for aside, up in ((0.0, 0.0), (0.0, 1.5), (3.0, 0.0))]
    best = starts[int(np.argmin(cost(starts)))]        # near the best of a few that differ much: from one place it would end in the first dip that it meets
    for _ in range(8):                                 # one choice at a time, until none gets better
        before = best
        for k, choices in enumerate(CHOICES):
            options = [best] + [(*best[:k], float(v), *best[k + 1:]) for v in choices if v != best[k]]
            best = options[int(np.argmin(cost(options)))]
        if best == before:
            break
    return best
