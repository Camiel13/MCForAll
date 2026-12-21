"""Finds parts that go through each other in a clip, and do not at rest.

It looks at points on every visible face, about one per pixel. A point counts when it is inside a solid box of another bone, was
not inside one of that bone at rest, and does not lie around the joint of the two. What is fixed to each other never counts:
only movement can be wrong here. An author can state that two parts belong in each other with `bone.touches(...)`.
"""
from dataclasses import dataclass, field

import numpy as np

from ..model import ir
from ..model.parts import branches
from ..model.pose import Surface, bone_poses, looking, on_base
from ..model.solid import Solids, closed

DEEP = 0.6         # pixels inside a box from which a point counts
AREA, SHOWS = 4.0, 1.0     # square pixels, and depth of the deepest point, that make a finding
RATE, FINE = 10, 20    # moments per second: to find something, and then to find its worst moment
COARSE = 4         # the first look takes one of so many points
SHOWN = 5          # findings per entity that `mcfa check` prints


@dataclass
class Hit:
    """Two parts that go through each other at their worst moment. also: other bones of the same two parts; clips: where else."""
    bone: str
    into: str
    clip: str
    time: float
    depth: float                                       # pixels
    area: float                                        # square pixels
    look: "tuple[float, float] | None" = None          # yaw and pitch of the head, when that is what does it
    also: list = field(default_factory=list)
    clips: list = field(default_factory=list)
    both: bool = False                                 # the other side of the body does the same

    @property
    def size(self) -> float:
        return self.area * self.depth


class Overlap:
    """The points and boxes of a model at rest, ready to be put in many poses."""

    def __init__(self, model: ir.Model):
        self.model, self.solids = model, Solids(model.bones)
        self.index = {b.name: i for i, b in enumerate(model.bones)}
        self.parent = [self.index[b.parent] if b.parent else -1 for b in model.bones]
        opaque = self._opaque()
        self.solids.solid = np.array([opaque[b, c] and closed(model.bones[b].cubes[c], model.bones[b].cubes)
                                      for b, c in zip(self.solids.bone, self.solids.cube)], bool)
        self.boxes = [np.nonzero((self.solids.bone == i) & self.solids.solid)[0] for i in range(len(model.bones))]
        self.points = self._points()
        self._rest: dict = {}
        self._joints: dict = {}
        n = len(model.bones)
        self.ball, self.block = np.zeros((n, 4)), np.zeros((n, 4))      # middle and radius of the points, and of the solid boxes
        corners = self.solids.corners()
        for i in range(n):
            for out, p in ((self.ball, self.points[i][0]), (self.block, corners[self.boxes[i]].reshape(-1, 3))):
                if len(p):
                    middle = (p.min(0) + p.max(0)) / 2
                    out[i] = *middle, np.linalg.norm(p - middle, axis=1).max()
        self.pairs = self._pairs()

    def _opaque(self) -> dict:
        alpha = self.model.texture[..., 3] == 255
        return {(i, j): all(alpha[v:v + h, min(u, u + w):max(u, u + w)].all() for u, v, w, h in c.uv.values())
                for i, b in enumerate(self.model.bones) for j, c in enumerate(b.cubes)}

    def _points(self) -> list:
        """Per bone: places on its visible faces, the area in square pixels and the direction of each."""
        s, out = Surface(self.model), [([], [], []) for _ in self.model.bones]
        for corners, normal, (u0, v0, w, h), i in zip(s.corners, s.normals, s.uv, s.bone):
            across, down = corners[1] - corners[0], corners[2] - corners[0]
            size = np.linalg.norm(across), np.linalg.norm(down)
            nu, nv = (max(1, round(float(x))) for x in size)
            # Not in the middle of every pixel but right at the edges too: corners are what goes into something first
            u, v = (g.ravel() for g in np.meshgrid(np.linspace(0.02, 0.98, nu + 1), np.linspace(0.02, 0.98, nv + 1)))
            ty = v0 + np.minimum((v * h).astype(int), h - 1)
            tx = np.minimum((u * abs(w)).astype(int), abs(w) - 1)
            shown = self.model.texture[ty, u0 + tx if w > 0 else u0 - 1 - tx, 3] >= 26
            if shown.any():
                points, areas, normals = out[i]
                points.append(corners[0] + u[shown, None] * across + v[shown, None] * down)
                areas.append(np.full(shown.sum(), size[0] * size[1] / len(u)))
                normals.append(np.broadcast_to(normal, (shown.sum(), 3)))
        return [tuple(np.concatenate(x) if x else np.zeros((0, 3) if k != 1 else 0) for k, x in enumerate(o)) for o in out]

    def _pairs(self) -> np.ndarray:
        """(points of, boxes of): which bones to compare. Not those that never show together, or that touch on purpose."""
        bones, n = self.model.bones, len(self.model.bones)
        above = [{i} for i in range(n)]
        for i, p in enumerate(self.parent):
            if p >= 0:
                above[i] |= above[p]
        meant = [{self.index[t] for k in above[i] for t in bones[k].touches if t in self.index} for i in range(n)]
        out = []
        for a in range(n):
            for b in range(n):
                when, other = bones[a].visible_when, bones[b].visible_when
                apart = when and other and when != other and when.lstrip("!") == other.lstrip("!")
                if a != b and len(self.points[a][0]) and len(self.boxes[b]) and not apart and b not in meant[a] and a not in meant[b]:
                    out.append((a, b))
        return np.array(out, int).reshape(-1, 2)

    def _thickness(self, i: int, at) -> float:
        """Half the thickness of a bone at a joint: from the middle of the box there to its long edges."""
        mine = self.boxes[i]
        if not len(mine):
            return 0.0
        depth = self.solids.depth([at], mine)[0]
        near = mine[depth > -1.0] if (depth > -1.0).any() else mine[[int(depth.argmax())]]
        return float(max(np.hypot(*np.sort(self.solids.half[k])[:2]) for k in near))

    def joints(self, a: int, b: int) -> list:
        """(bone that turns there, place at rest, radius) of the joints between two bones, around which they may go into each other.
        A bone shorter than it is thick does not keep the ones on both its sides apart, so then those joints count too."""
        key = (min(a, b), max(a, b))
        if key not in self._joints:
            line, k = [key[1]], key[1]
            while self.parent[k] >= 0 and k != key[0]:
                k = self.parent[k]
                line.append(k)
            found = []
            if k == key[0] and len(line) <= 3:
                pivots = [np.array(self.model.bones[j].pivot, float) for j in line[:-1]]
                short = all(np.linalg.norm(p - q) < 2 * self._thickness(j, q) for p, q, j in zip(pivots, pivots[1:], line[1:]))
                if len(line) == 2 or short:
                    thin, thick = sorted((self._thickness(a, pivots[0 if a == key[1] else -1]), self._thickness(b, pivots[0 if b == key[1] else -1])))
                    found = [(j, p, 1.25 * thin + 0.25 * thick + 1) for j, p in zip(line, pivots)]
            self._joints[key] = found
        return self._joints[key]

    def rest(self, a: int, b: int) -> np.ndarray:
        """Which points of a are already inside b at rest."""
        if (a, b) not in self._rest:
            self._rest[a, b] = (self.solids.depth(self.points[a][0], self.boxes[b]) > 0.05).any(1)
        return self._rest[a, b]

    def depth(self, a: int, b: int, poses, step: int = 1) -> np.ndarray:
        """(moments, points): how deep the points of a are in b, 0 where that does not count. poses: (moments, bones, 4, 4)."""
        points, boxes, s = self.points[a][0][::step], self.boxes[b], self.solids
        free = np.nonzero(~self.rest(a, b)[::step])[0]
        out = np.zeros((len(poses), len(points)))
        if not len(free):
            return out
        inverse = np.linalg.inv(poses[:, b])
        rel = inverse @ poses[:, a]
        at = np.einsum("tij,pj->tpi", rel[:, :3, :3], points[free]) + rel[:, None, :3, 3]
        # Which moments and points come near at all
        c, r = self.block[b, :3], self.block[b, 3]
        t, p = np.nonzero(((at - c) ** 2).sum(-1) < r * r)
        if not len(t):
            return out
        near = at[t, p]
        q = np.abs(np.einsum("ni,kij->nkj", near, s.turn[boxes]) - np.einsum("ki,kij->kj", s.center[boxes], s.turn[boxes]))
        grown = np.linalg.norm(poses[:, b, :3, :3], axis=1)[t]          # a box that a clip makes larger
        inside = np.where(np.abs(grown - 1).max() < 1e-3, 1.0, grown.min(1))
        d = (s.half[boxes] - q).min(-1).max(1) * inside
        deep = d > DEEP
        for j, pivot, radius in self.joints(a, b):
            world = (poses[:, j] @ np.append(pivot, 1))[:, :3]
            local = np.einsum("tij,tj->ti", inverse[:, :3, :3], world) + inverse[:, :3, 3]
            deep &= ((near - local[t]) ** 2).sum(1) > radius * radius
        out[t[deep], free[p[deep]]] = d[deep]
        return out

    def area(self, a: int, poses, deep, step: int = 1) -> np.ndarray:
        """Square pixels per moment of the points that count. A skin that a clip folds up has less of them."""
        _, areas, normals = self.points[a]
        m = poses[:, a, :3, :3]
        if np.abs(np.linalg.norm(m, axis=1) - 1).max() < 1e-3:
            return deep @ areas[::step] * step
        flat = np.linalg.det(m)[:, None, None] * np.linalg.inv(m).transpose(0, 2, 1)       # what a scale does to an area
        size = np.linalg.norm(np.einsum("tij,pj->tpi", flat, normals[::step]), axis=-1)
        return (deep * size * areas[::step]).sum(1) * step

    def near(self, poses) -> dict:
        """{(a, b): (moments, which of these every moment is like, all moments)} at which the bounds of two bones meet, in another way
        than at rest. Many moments of many clips are alike, and are looked at once."""
        a, b = self.pairs[:, 0], self.pairs[:, 1]
        ball = np.einsum("tbij,bj->tbi", poses[:, :, :3, :3], self.ball[:, :3]) + poses[:, :, :3, 3]
        block = np.einsum("tbij,bj->tbi", poses[:, :, :3, :3], self.block[:, :3]) + poses[:, :, :3, 3]
        grown = np.linalg.norm(poses[..., :3, :3], axis=2).max(-1)
        meet = ((ball[:, a] - block[:, b]) ** 2).sum(-1) < (self.ball[a, 3] * grown[:, a] + self.block[b, 3] * grown[:, b]) ** 2
        out = {}
        for k in np.nonzero(meet.any(0))[0]:
            i, j = int(a[k]), int(b[k])
            t = np.nonzero(meet[:, k])[0]
            rel = np.linalg.inv(poses[t, j]) @ poses[t, i]
            r = max(self.ball[i, 3], 1.0)
            shift = rel[:, :3, :3] @ self.ball[i, :3] + rel[:, :3, 3]
            moved = np.abs(rel - np.eye(4)).max((1, 2)) * r >= 0.1
            if moved.any():
                kind = np.round(np.column_stack([shift, (rel[:, :3, :3] * r).reshape(-1, 9)])[moved] / 0.15)
                _, first, like = np.unique(kind, axis=0, return_index=True, return_inverse=True)
                out[i, j] = t[moved][first], like.reshape(-1), t[moved]
        return out


def moments(e: ir.Entity):
    """(clip as the game shows it, its name, head or None): every clip, and the default clip with the head turned as far as it goes."""
    m, base = e.model, e.model.clips.get(e.default_clip)
    known = {b.name for b in m.bones}
    for c in m.clips.values():
        if set(c.tracks) <= known:
            yield on_base(c, base), c.name, None
    if e.look and e.look.bones and (base is None or base.look > 0):
        for yaw in (e.look.yaw, -e.look.yaw):
            for pitch in (e.look.pitch, -e.look.pitch):
                yield looking(base, e.look, yaw, pitch), base.name if base else "rest", (yaw, pitch)


def _times(clip: ir.Clip, rate: float) -> np.ndarray:
    return np.linspace(0, clip.length, max(2, int(np.ceil(clip.length * rate)) + 1))


def find(e: ir.Entity) -> list[Hit]:
    """Every pair of parts that goes through each other, the worst first. The result is kept on the model."""
    cached = getattr(e.model, "_overlap", None)
    if cached is not None:
        return cached
    o = Overlap(e.model)
    shown = list(moments(e))
    if not len(o.pairs) or not shown:
        return []
    times = [_times(c, RATE) for c, _, _ in shown]
    owner = np.concatenate([np.full(len(t), k) for k, t in enumerate(times)])
    when = np.concatenate(times)
    poses = np.concatenate([bone_poses(e.model, c, t) for (c, _, _), t in zip(shown, times)])
    names, hits = [b.name for b in e.model.bones], []
    for (a, b), (kinds, like, at) in o.near(poses).items():
        meets = np.nonzero((o.depth(a, b, poses[kinds], COARSE) > 0).any(1))[0]
        if not len(meets):
            continue
        area, most = np.zeros(len(kinds)), np.zeros(len(kinds))
        deep = o.depth(a, b, poses[kinds[meets]])
        area[meets], most[meets] = o.area(a, poses[kinds[meets]], deep > 0), deep.max(1)
        area, most = area[like], most[like]
        for k in np.unique(owner[at]):
            clip, name, head = shown[k]
            mine = np.nonzero(owner[at] == k)[0]
            worst = mine[int((area[mine] * most[mine]).argmax())]
            if area[worst] < AREA / 2 or {names[a], names[b]} & set(clip.loose):
                continue
            t = float(when[at[worst]])
            finer = np.clip(t + np.arange(-2, 3) / FINE, 0, clip.length)
            around = bone_poses(e.model, clip, finer)
            d = o.depth(a, b, around)
            size = o.area(a, around, d > 0)
            best = int((size * d.max(1)).argmax())
            if size[best] >= AREA and d[best].max() >= SHOWS:
                hits.append(Hit(names[a], names[b], name, round(float(finer[best]), 2), round(float(d[best].max()), 1), round(float(size[best])), head))
    hits = _joined(e.model, hits)
    e.model._overlap = hits
    return hits


def buried(e: ir.Entity, clip: "ir.Clip | None", times, only=None) -> list[np.ndarray]:
    """Per moment the places, in model pixels, that are inside another part. only: names of bones that have to take part."""
    o, poses = Overlap(e.model), bone_poses(e.model, clip, times)
    out = [[np.zeros((0, 3))] for _ in times]
    names = [b.name for b in e.model.bones]
    for a, b in o.near(poses):
        if clip and {names[a], names[b]} & set(clip.loose) or only and not {names[a], names[b]} <= set(only):
            continue
        for t, d in enumerate(o.depth(a, b, poses)):
            if (d > 0).any():
                out[t].append(o.points[a][0][d > 0] @ poses[t, a, :3, :3].T + poses[t, a, :3, 3])
    return [np.concatenate(p) for p in out]


def _joined(m: ir.Model, hits: list[Hit]) -> list[Hit]:
    """One finding per pair of parts: left and right, neighbours in one limb, and the same in other clips go together."""
    part = {b: p.name for p in branches(m) for b in p.bones}

    def side(name):
        return "left" if "left" in name else "right" if "right" in name else ""
    groups: dict = {}
    for h in hits:
        a, b = part.get(h.bone, h.bone), part.get(h.into, h.into)
        crossed = {side(h.bone), side(h.into)} == {"left", "right"}
        plain = tuple(sorted(x.replace("right", "left") for x in (a, b)))
        groups.setdefault((plain, crossed), []).append(h)
    out = []
    for group in groups.values():
        worst = max(group, key=lambda h: (h.look is None, h.size) if h.size * 1.5 > max(x.size for x in group) else (False, h.size))
        same = side(worst.bone) or side(worst.into)
        worst.also = [n for n in dict.fromkeys(x for h in sorted(group, key=lambda h: -h.size) for x in (h.bone, h.into))
                      if n not in (worst.bone, worst.into) and side(n) in ("", same)]
        worst.clips = [c for c in dict.fromkeys(h.clip for h in group) if c != worst.clip]
        worst.both = any(side(h.bone) != side(worst.bone) or side(h.into) != side(worst.into) for h in group)
        out.append(worst)
    return sorted(out, key=lambda h: (-h.size, h.bone, h.into))


def free_share(e: ir.Entity, hit: Hit) -> float:
    """How much of the turn between the two bones, 0 to 1, leaves them free of each other at that moment."""
    o, m = Overlap(e.model), e.model
    clip = next(c for c, name, head in moments(e) if (name, head) == (hit.clip, hit.look))
    a, b = o.index[hit.bone], o.index[hit.into]

    def line(k):
        out = [k]
        while o.parent[k] >= 0:
            k = o.parent[k]
            out.append(k)
        return out
    up, down = line(a), line(b)
    turning = [m.bones[k].name for k in (set(up) ^ set(down))]
    still = {n: clip.tracks[n] for n in clip.tracks if n not in turning}
    steps = np.linspace(0, 1, 11)
    from ..model.pose import sample
    poses = []
    for f in steps:
        tracks = {n: {c: [(0.0, tuple((1 if c == "scale" else 0) + (v - (1 if c == "scale" else 0)) * f for v in sample(keys, hit.time)))]
                      for c, keys in clip.tracks[n].items()} for n in turning if n in clip.tracks}
        held = {n: {c: [(0.0, sample(keys, hit.time))] for c, keys in tr.items()} for n, tr in still.items()}
        poses.append(bone_poses(m, ir.Clip("part", 1.0, "hold", {**held, **tracks}), [0.0])[0])
    poses = np.array(poses)
    area = o.area(a, poses, o.depth(a, b, poses) > 0) + o.area(b, poses, o.depth(b, a, poses) > 0)
    wrong = np.nonzero(area >= AREA)[0]
    return float(steps[max(0, wrong[0] - 1)]) if len(wrong) else 1.0
