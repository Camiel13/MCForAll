"""What of one bone lies inside the boxes of another, in any pose. The checker finds mistakes with it, and `chains.keep_clear`
avoids them."""
import math

import numpy as np

from . import ir
from .bake import MIRROR, _beyond, _paint
from .geometry import NORMALS, face_corners
from .pose import Surface, around, rotation_matrix
from .solid import Solids, closed, opaque

AT_ONCE = 500_000                                  # points times boxes in one go
MOST = 90_000                                       # places on the outside of a model, about
DEEP = 0.6         # pixels inside a box from which a point counts


def cut(bone, box, face: str) -> "np.ndarray | None":
    """Which pixels of a side are there, before there is a texture, or None for all of it. Only skins without thickness are painted for it: those are what gets cut."""
    if min(box.size) + 2 * box.inflate >= 1e-3:
        return None
    a, b, c = np.array(face_corners(box.origin, box.size, box.inflate, face), float)
    wide, high = (float(np.linalg.norm(p - a)) for p in (b, c))
    if wide < 1e-3 or high < 1e-3:
        return None
    source, flip = box, False
    while source.mirror_of is not None:
        source, flip = source.mirror_of, not flip
    art = _paint("", bone, source, MIRROR[face] if flip else face, max(1, round(wide)), max(1, round(high)), 1.0)[..., 3] > 0
    return art[:, ::-1] if flip else art


class Clash:
    """The points and boxes of a model at rest, ready to be put in many poses. For a finished model (IR), or while building
    for the bones of the builder: `Clash(bones=model._bones)`."""

    def __init__(self, model: "ir.Model | None" = None, bones=None):
        self.model = model or ir.Model("", None, [ir.Bone(b.name, b.pivot, b.parent.name if b.parent else None, b.rotation, b.cubes,
                                                          visible_when=b.visible_when, touches=b.others) for b in bones], {}, None)
        self._made_from = (model or bones, bones and [len(b.cubes) for b in bones])            # for kept.py
        model = self.model
        self.solids = Solids(model.bones)
        self.index = {b.name: i for i, b in enumerate(model.bones)}
        self.parent = [self.index[b.parent] if b.parent else -1 for b in model.bones]
        whole = opaque(self.model) if bones is None else None
        solid = np.array([(whole is None or whole[b, c]) and closed(model.bones[b].cubes[c], model.bones[b].cubes)
                          for b, c in zip(self.solids.bone, self.solids.cube)], bool)
        self.boxes = [np.nonzero((self.solids.bone == i) & solid)[0] for i in range(len(model.bones))]
        self.points = self._points(self._painted() if bones is None else self._unpainted())
        self._rest: dict = {}
        self._joints: dict = {}
        n = len(model.bones)
        self.ball, self.block = np.zeros((n, 4)), np.zeros((n, 4))      # middle and radius of the points, and of the solid boxes
        self.bounds = np.zeros((n, 2, 3))                               # the lowest and highest corner of the solid boxes: a skin or a long limb fills little of its ball
        corners = self.solids.corners()
        for i in range(n):
            if len(self.boxes[i]):
                own = corners[self.boxes[i]].reshape(-1, 3)
                self.bounds[i] = own.min(0), own.max(0)
            for out, p in ((self.ball, self.points[i][0]), (self.block, corners[self.boxes[i]].reshape(-1, 3))):
                if len(p):
                    middle = (p.min(0) + p.max(0)) / 2
                    out[i] = *middle, np.linalg.norm(p - middle, axis=1).max()
        self.pairs = self._pairs()

    def _painted(self):
        """(bone, three corners, normal, function that says which places are not cut out) of every face in the texture."""
        s = Surface(self.model)
        for corners, normal, (u0, v0, w, h), i in zip(s.corners, s.normals, s.uv, s.bone):
            def shown(u, v, u0=u0, v0=v0, w=w, h=h):
                tx = np.minimum((u * abs(w)).astype(int), abs(w) - 1)
                return self.model.texture[v0 + np.minimum((v * h).astype(int), h - 1), u0 + tx if w > 0 else u0 - 1 - tx, 3] >= 26
            yield i, corners, normal, shown

    def _unpainted(self):
        """The same before there is a texture. Only skins without thickness are painted for it: those are what gets cut."""
        for i, b in enumerate(self.model.bones):
            for c in b.cubes:
                m = around(c.pivot, rotation_matrix(*c.rotation)) if c.rotation else np.eye(4)
                for face in c.faces:
                    corners = np.array(face_corners(c.origin, c.size, c.inflate, face), float)
                    across, down = (float(np.linalg.norm(corners[k] - corners[0])) for k in (1, 2))
                    if across < 1e-3 or down < 1e-3:
                        continue
                    art = cut(b, c, face)
                    if c.edge:
                        art = ~_beyond(c.edge, 4 * max(1, round(across)), 4 * max(1, round(down)))

                    def shown(u, v, art=art):
                        if art is None:
                            return np.ones(len(u), bool)
                        return art[np.minimum((v * art.shape[0]).astype(int), art.shape[0] - 1), np.minimum((u * art.shape[1]).astype(int), art.shape[1] - 1)]
                    yield i, corners @ m[:3, :3].T + m[:3, 3], m[:3, :3] @ np.array(NORMALS[face], float), shown

    def _points(self, faces) -> list:
        """Per bone: places on its visible faces, the area in square pixels and the direction of each."""
        out, faces = [([], [], []) for _ in self.model.bones], list(faces)
        sizes = [(np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[2] - c[0])) for _, c, _, _ in faces]
        apart = max(1.0, math.sqrt(sum(a * b for a, b in sizes) / MOST))         # a pixel, and more on a giant: one that covers four times as much is not looked at four times as closely
        for (i, corners, normal, visible), size in zip(faces, sizes):
            across, down = corners[1] - corners[0], corners[2] - corners[0]
            nu, nv = (max(1, round(float(x) / apart)) for x in size)
            # Not in the middle of every pixel but right at the edges too: corners are what goes into something first
            u, v = (g.ravel() for g in np.meshgrid(np.linspace(0.02, 0.98, nu + 1), np.linspace(0.02, 0.98, nv + 1)))
            shown = visible(u, v)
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
        A bone shorter than it is thick does not keep the ones on both its sides apart, so then those joints count too. Two that turn around the same
        point of one parent are a joint as well."""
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
            elif self.parent[a] == self.parent[b]:     # two parts that hang on one point, as a neck and a tail without a body in between
                at, other = (np.array(self.model.bones[j].pivot, float) for j in key)
                if np.linalg.norm(at - other) < 1:
                    thin, thick = sorted((self._thickness(a, at), self._thickness(b, at)))
                    found = [(key[0], at, 1.25 * thin + 0.25 * thick + 1)]
            self._joints[key] = found
        return self._joints[key]

    def rest(self, a: int, b: int) -> np.ndarray:
        """How deep the points of a are inside b at rest; negative is outside."""
        if (a, b) not in self._rest:
            self._rest[a, b] = self.solids.depth(self.points[a][0], self.boxes[b]).max(1, initial=-1e9)
        return self._rest[a, b]

    def depth(self, a: int, b: int, poses, step: int = 1, gap: "float | None" = None) -> np.ndarray:
        """(moments, points): how deep the points of a are in b, 0 where that does not count. poses: (moments, bones, 4, 4).
        gap: count what comes this close too, and add it to the depth."""
        points, boxes, s, least = self.points[a][0][::step], self.boxes[b], self.solids, DEEP if gap is None else -gap
        rest = self.rest(a, b)[::step]
        free = np.nonzero(rest <= 0.05)[0]
        out = np.zeros((len(poses), len(points)))
        if not len(free) or not len(boxes):
            return out
        inverse = np.linalg.inv(poses[:, b])
        rel = inverse @ poses[:, a]
        # Which moments and points come near at all
        c, r = self.block[b, :3], self.block[b, 3] + (gap or 0)
        ball = rel[:, :3, :3] @ self.ball[a, :3] + rel[:, :3, 3]
        meet = np.nonzero(((ball - c) ** 2).sum(1) < (r + self.ball[a, 3] * np.linalg.norm(rel[:, :3, :3], axis=1).max(1)) ** 2)[0]
        at = points[free] @ rel[meet, :3, :3].transpose(0, 2, 1) + rel[meet, None, :3, 3]
        low, high = self.bounds[b] + np.array([[-1.0], [1.0]]) * 1.75 * (gap or 0)       # a turned box with a gap around it sticks out that much further at its corners
        t, p = np.nonzero(((at > low) & (at < high)).all(-1))
        if not len(t):
            return out
        near, t = at[t, p], meet[t]
        turn, middle, half = s.turn[boxes].transpose(1, 0, 2).reshape(3, -1), np.einsum("ki,kij->kj", s.center[boxes], s.turn[boxes]), s.half[boxes]
        some = max(1, AT_ONCE // len(boxes))                            # a large model has hundreds of thousands of points here: all of them together take gigabytes
        d = np.concatenate([(half - np.abs((near[k:k + some] @ turn).reshape(-1, len(boxes), 3) - middle)).min(-1).max(1) for k in range(0, len(near), some)])
        grown = np.linalg.norm(poses[:, b, :3, :3], axis=1)[t]          # a box that a clip makes larger
        inside = np.where(np.abs(grown - 1).max() < 1e-3, 1.0, grown.min(1))
        d = d * inside
        deep = d > (least if gap is None else np.maximum(least, rest[free[p]] + 0.05))    # what is closer at rest may stay so
        for j, pivot, radius in self.joints(a, b):
            world = (poses[:, j] @ np.append(pivot, 1))[:, :3]
            local = np.einsum("tij,tj->ti", inverse[:, :3, :3], world) + inverse[:, :3, 3]
            deep &= ((near - local[t]) ** 2).sum(1) > radius * radius
        out[t[deep], free[p[deep]]] = d[deep] + (gap or 0)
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

    def meet(self, pairs, poses, gap: float = 0.0) -> list:
        """Those of these pairs whose bounds come within the gap of each other at any moment."""
        a, b = np.array(pairs, int).reshape(-1, 2).T
        ball = np.einsum("tbij,bj->tbi", poses[:, :, :3, :3], self.ball[:, :3]) + poses[:, :, :3, 3]
        block = np.einsum("tbij,bj->tbi", poses[:, :, :3, :3], self.block[:, :3]) + poses[:, :, :3, 3]
        grown = np.linalg.norm(poses[..., :3, :3], axis=2).max(-1)
        close = ((ball[:, a] - block[:, b]) ** 2).sum(-1) < (self.ball[a, 3] * grown[:, a] + self.block[b, 3] * grown[:, b] + gap) ** 2
        return [pairs[k] for k in np.nonzero(close.any(0))[0]]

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
