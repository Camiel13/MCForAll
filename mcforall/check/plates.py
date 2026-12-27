"""Finds thin plates that cross each other in a clip: a cape and a tail fin, two sheets of paper, a blade and a shield. No point of a plate is inside another one, so clash.py does not see them.

Two plates that are not parallel meet on a straight line. How much of it lies on both is one small sum, so all plates and all moments are done at once.
"""
import functools

import numpy as np

from ..model.clash import Clash

THIN = 2.0         # pixels: what is thinner is a plate here
LEAST = 4.0        # pixels of the line on which two cross, that make a finding
STEEP = 0.5        # sine of the angle between them: feathers of one wing lie nearly flat on each other, and may cross
INSIDE = 0.5       # pixels from the edge that do not count
MANY = 40000       # places in the table of who meets whom when, that are worked out at once: more takes a lot of memory


class Plates:
    def __init__(self, clash: Clash):
        self.o, s = clash, clash.solids
        self.found = []                                    # (bone, middle, axes: along, across, through, half sizes, shows)
        faces = [[] for _ in clash.model.bones]
        for i, corners, normal, shown in clash._painted():
            faces[i].append((corners, normal, shown))
        single = {(b, c) for b, bone in enumerate(clash.model.bones) for c, cube in enumerate(bone.cubes) if cube.edge}         # the skin of something round, no plate of its own
        for k in range(len(s)):
            thin = int(s.half[k].argmin())
            wide = [a for a in range(3) if a != thin]
            if 2 * s.half[k][thin] >= THIN or min(s.half[k][wide]) < 1:
                continue
            if (int(s.bone[k]), int(s.cube[k])) in single:
                continue
            i, through, middle = int(s.bone[k]), s.turn[k][:, thin], s.center[k]
            for corners, normal, shown in faces[i]:
                center = (corners[1] + corners[2]) / 2
                if abs(normal @ through) > 0.999 and np.linalg.norm(center - middle) <= s.half[k][thin] + 0.05:
                    along, across = corners[1] - corners[0], corners[2] - corners[0]
                    half = np.linalg.norm(along) / 2, np.linalg.norm(across) / 2
                    self.found.append((i, middle, np.column_stack([along / (2 * half[0]), across / (2 * half[1]), through]), half, shown))
                    break
        n = len(self.found)
        self.bone = np.array([f[0] for f in self.found], int)
        self.middle, self.axes = np.array([f[1] for f in self.found]).reshape(n, 3), np.array([f[2] for f in self.found]).reshape(n, 3, 3)
        self.half = np.array([f[3] for f in self.found]).reshape(n, 2)
        self.whole = np.array([self._whole(f) for f in self.found], bool)

    @staticmethod
    def _whole(plate) -> bool:
        """Nothing is cut out of it."""
        nu, nv = (max(2, round(2 * h)) + 1 for h in plate[3])
        u, v = np.meshgrid(np.linspace(0.01, 0.99, nu), np.linspace(0.01, 0.99, nv))
        return bool(plate[4](u.ravel(), v.ravel()).all())

    @functools.cached_property
    def pairs(self) -> np.ndarray:
        """(plate, plate) of two bones that may not cross: not on purpose, not at a joint, and not at rest already."""
        meant, n = self._meant(), len(self.found)
        out = np.array([(p, q) for p in range(n) for q in range(p + 1, n) if (a := self.bone[p]) != (b := self.bone[q]) and (min(a, b), max(a, b)) not in meant and not self.o.joints(a, b)], int).reshape(-1, 2)
        still = np.eye(4)[None, None].repeat(len(self.o.model.bones), 1)
        crossed = {(int(p), int(q)) for p, q, _, _ in self.meet(out, still, 1e-6)}
        return np.array([pair for pair in out.tolist() if tuple(pair) not in crossed], int).reshape(-1, 2)

    def _meant(self) -> set:
        bones, index, parent = self.o.model.bones, self.o.index, self.o.parent
        above = [{i} for i in range(len(bones))]
        for i, up in enumerate(parent):
            if up >= 0:
                above[i] |= above[up]
        touches = [{index[t] for k in above[i] for t in bones[k].touches if t in index} for i in range(len(bones))]
        out = set()
        for a in range(len(bones)):
            for b in range(a + 1, len(bones)):
                x, y = bones[a].visible_when, bones[b].visible_when
                if b in touches[a] or a in touches[b] or x and y and x != y and x.lstrip("!") == y.lstrip("!"):
                    out.add((a, b))
        return out

    def meet(self, pairs: np.ndarray, poses, least: float = LEAST):
        """Yield (plate, plate, moment, length in pixels) wherever two of these cross on a line of at least that length. poses: (moments, bones, 4, 4)."""
        if not len(pairs):
            return
        m = poses[:, self.bone]                            # (moments, plates, 4, 4)
        at = np.einsum("tpij,pj->tpi", m[..., :3, :3], self.middle) + m[..., :3, 3]
        reach = np.hypot(*self.half.T) * np.linalg.norm(m[..., :3, :3], axis=2).max(-1)
        for start in range(0, len(pairs), size := max(1, MANY // len(poses))):
            p, q = pairs[start:start + size].T
            t, k = np.nonzero(((at[:, p] - at[:, q]) ** 2).sum(-1) < (reach[:, p] + reach[:, q]) ** 2)
            if len(t):
                long = self._line(p[k], q[k], poses, t)
                for i in np.nonzero(long >= least)[0]:
                    yield int(p[k[i]]), int(q[k[i]]), int(t[i]), float(long[i])

    def _line(self, p, q, poses, t) -> np.ndarray:
        """Per row: how much of the line on which plates p and q meet at moment t lies on both, in pixels. 0 when they lie nearly flat on each other."""
        rel = np.linalg.inv(poses[t, self.bone[q]]) @ poses[t, self.bone[p]]
        base = self.axes[q].transpose(0, 2, 1)             # from here on everything is seen from q: x and y along it, z through it
        mid = np.einsum("nij,nj->ni", base, np.einsum("nij,nj->ni", rel[:, :3, :3], self.middle[p]) + rel[:, :3, 3] - self.middle[q])
        own = base @ rel[:, :3, :3] @ self.axes[p]         # one pixel along p, across it and through it
        normal = own[:, :, 2]
        steep = np.hypot(normal[:, 0], normal[:, 1]) > STEEP * np.linalg.norm(normal, axis=1)
        # A place on p is mid + a * own[0] + b * own[1]. It is on q where z = 0, and that is a line in (a, b)
        slope = own[:, 2, :2]
        flat = (slope ** 2).sum(1)
        steep &= flat > 1e-12
        flat = np.where(steep, flat, 1.0)
        begin = -mid[:, 2:] * slope / flat[:, None]
        way = np.column_stack([-slope[:, 1], slope[:, 0]]) / np.sqrt(flat)[:, None]
        there, along = mid[:, :2] + np.einsum("nij,nj->ni", own[:, :2, :2], begin), np.einsum("nij,nj->ni", own[:, :2, :2], way)
        low, high = np.full(len(t), -np.inf), np.full(len(t), np.inf)
        for place, step, limit in ((begin, way, self.half[p]), (there, along, self.half[q] - INSIDE)):
            for i in (0, 1):
                still = np.abs(step[:, i]) < 1e-9
                by = np.where(still, 1.0, step[:, i])
                one, two = (-limit[:, i] - place[:, i]) / by, (limit[:, i] - place[:, i]) / by
                never = still & (np.abs(place[:, i]) > limit[:, i])
                low = np.maximum(low, np.where(still, np.where(never, np.inf, -np.inf), np.minimum(one, two)))
                high = np.minimum(high, np.where(still, np.where(never, -np.inf, np.inf), np.maximum(one, two)))
        long = np.where(steep & (high > low), high - low, 0.0)
        for k in np.nonzero((long > 0) & ~(self.whole[p] & self.whole[q]))[0]:              # what is cut out of one of them does not count
            on = low[k] + (np.arange(n := max(2, int(np.ceil(2 * long[k])))) + 0.5) / n * long[k]
            seen = np.ones(n, bool)
            for plate, place, step in ((p[k], begin[k], way[k]), (q[k], there[k], along[k])):
                u, v = ((place[:, None] + step[:, None] * on) / (2 * self.half[plate][:, None]) + 0.5).clip(0.01, 0.99)
                seen &= self.found[plate][4](u, v)
            long[k] *= seen.mean()
        return long
