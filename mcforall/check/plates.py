"""Finds thin plates that cross each other in a clip: a cape and a tail fin, two sheets of paper, a blade and a shield. No point of a plate is inside another one, so clash.py does not see them.

Of every plate a net of points on its middle is laid over the other one. Where two neighbours of the net are on different sides of it, the two cross there.
"""
import numpy as np

from ..model.clash import Clash

THIN = 2.0         # pixels: what is thinner is a plate here
LEAST = 4.0        # pixels of the line on which two cross, that make a finding
STEEP = 0.5        # sine of the angle between them: feathers of one wing lie nearly flat on each other, and may cross
INSIDE = 0.5       # pixels from the edge that do not count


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
        self.radius = np.array([np.hypot(*p[3]) for p in self.found])
        self.nets = [self._net(p) for p in self.found]

    @staticmethod
    def _net(plate):
        """The points of the net (rows, columns, xyz) at rest, and which of them are not cut out."""
        _, middle, axes, half, shown = plate
        nu, nv = (max(2, round(2 * h)) + 1 for h in half)
        u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv))
        there = shown(np.clip(u.ravel(), 0.01, 0.99), np.clip(v.ravel(), 0.01, 0.99)).reshape(u.shape)
        return middle + ((u - 0.5) * 2 * half[0])[..., None] * axes[:, 0] + ((v - 0.5) * 2 * half[1])[..., None] * axes[:, 1], there

    def pairs(self):
        """Plates of two bones that may not cross: not on purpose, not at a joint, and not at rest already."""
        meant, out = self._meant(), []
        still = np.eye(4)[None, None].repeat(len(self.o.model.bones), 1)
        for p in range(len(self.found)):
            for q in range(p + 1, len(self.found)):
                a, b = self.found[p][0], self.found[q][0]
                if a != b and (min(a, b), max(a, b)) not in meant and not self.o.joints(a, b) and self.line(p, q, still)[0] == 0:
                    out.append((p, q))
        return out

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

    def near(self, p: int, q: int, poses) -> np.ndarray:
        """The moments at which they can meet."""
        a, b = (np.einsum("tij,j->ti", poses[:, self.found[k][0], :3, :3], self.found[k][1]) + poses[:, self.found[k][0], :3, 3] for k in (p, q))
        grown = max(1.0, float(np.linalg.norm(poses[:, [self.found[p][0], self.found[q][0]], :3, :3], axis=2).max()))
        return np.nonzero(np.linalg.norm(a - b, axis=1) < (self.radius[p] + self.radius[q]) * grown)[0]

    def line(self, p: int, q: int, poses) -> np.ndarray:
        """How long the line is on which two plates cross, in pixels, per moment. 0 when they lie nearly flat on each other."""
        (a, _, mine, _, _), (b, middle, axes, half, shown), (net, there) = self.found[p], self.found[q], self.nets[p]
        rel = np.linalg.inv(poses[:, b]) @ poses[:, a]
        at = np.einsum("tij,rcj->trci", rel[:, :3, :3], net) + rel[:, None, None, :3, 3] - middle
        x, y, z = (at @ axes[:, k] for k in range(3))
        normal = rel[:, :3, :3] @ mine[:, 2]
        steep = np.linalg.norm(np.cross(normal, axes[:, 2]), axis=1) > STEEP * np.linalg.norm(normal, axis=1)
        out = np.zeros((len(poses), 2))
        for k, (one, two) in enumerate((((slice(None), slice(None, -1)), (slice(None), slice(1, None))), ((slice(None, -1), slice(None)), (slice(1, None), slice(None))))):
            z0, z1 = z[(slice(None), *one)], z[(slice(None), *two)]
            cross = ((z0 < 0) != (z1 < 0)) & there[one] & there[two] & steep[:, None, None]
            if not cross.any():
                continue
            t, r, c = np.nonzero(cross)
            f = z0[t, r, c] / (z0[t, r, c] - z1[t, r, c])
            u, v = (w[(slice(None), *one)][t, r, c] * (1 - f) + w[(slice(None), *two)][t, r, c] * f for w in (x, y))
            hit = (np.abs(u) < half[0] - INSIDE) & (np.abs(v) < half[1] - INSIDE)
            hit[hit] = shown(np.clip(u[hit] / (2 * half[0]) + 0.5, 0, 0.99), np.clip(v[hit] / (2 * half[1]) + 0.5, 0, 0.99))
            size = np.linalg.norm(net[1, 0] - net[0, 0]) if k == 0 else np.linalg.norm(net[0, 1] - net[0, 0])      # between two of these lines of the net
            np.add.at(out[:, k], t[hit], size)
        return np.hypot(out[:, 0], out[:, 1])
