"""The boxes of a model as solid things: which points lie inside them, and which of them touch.

Works for bones of the builder and of the IR alike: both have `cubes` with an origin, size, inflate, rotation and pivot.
"""
import numpy as np

from .geometry import NORMALS, face_corners, outline
from .pose import around, rotation_matrix

THIN = 0.05        # pixels from the middle to a side below which a box is a skin


class Solids:
    """Every box as arrays. bone, cube (n): which one it is. center (n, 3), turn (n, 3, 3), half (n, 3): its place at rest."""

    def __init__(self, bones):
        bone, cube, center, turn, half = [], [], [], [], []
        self.skins = {}                                # box -> (corners of the one side that it has, the way that this looks)
        for i, b in enumerate(bones):
            for j, c in enumerate(b.cubes):
                m = around(c.pivot, rotation_matrix(*c.rotation)) if c.rotation else np.eye(4)
                if c.edge:
                    face = next(iter(getattr(c, "uv", None) or c.faces))
                    self.skins[len(bone)] = outline(c) @ m[:3, :3].T + m[:3, 3], m[:3, :3] @ np.array(NORMALS[face], float)
                bone.append(i)
                cube.append(j)
                center.append(m[:3, :3] @ (np.array(c.origin) + np.array(c.size) / 2) + m[:3, 3])
                turn.append(m[:3, :3])
                half.append(np.array(c.size) / 2 + c.inflate)
        self.bones = list(bones)
        self.bone, self.cube = np.array(bone, int), np.array(cube, int)
        self.center, self.half = np.array(center, float).reshape(-1, 3), np.array(half, float).reshape(-1, 3)
        self.turn = np.array(turn, float).reshape(-1, 3, 3)

    def __len__(self):
        return len(self.bone)

    def depth(self, points, which=None) -> np.ndarray:
        """(points, boxes): how far every point lies inside every box, in pixels; negative is outside."""
        k = np.arange(len(self)) if which is None else np.asarray(which)
        q = np.einsum("pki,kij->pkj", np.asarray(points, float)[:, None] - self.center[k], self.turn[k])
        return (self.half[k] - np.abs(q)).min(-1)

    def beside(self, k: int):
        """What lies around box k, for Patch.rim: a function (points in the space of that box) -> whether they lie inside another box."""
        turn = self.turn[k]
        middle = np.array(self.bones[self.bone[k]].cubes[self.cube[k]].origin) + np.array(self.bones[self.bone[k]].cubes[self.cube[k]].size) / 2
        near = np.linalg.norm(self.center - self.center[k], axis=1) < np.linalg.norm(self.half, axis=1) + np.linalg.norm(self.half[k]) + 1
        near[k] = False
        near = np.nonzero(near)[0]
        return lambda points: (self.depth((points - middle) @ turn.T + self.center[k], near) > 0).any(1) if len(near) else np.zeros(len(points), bool)

    def corners(self) -> np.ndarray:
        """(n, 8, 3): the corners of every box. Of skin: those of the side that is there, some of them more than once."""
        signs = np.array([[1 if i >> a & 1 else -1 for a in range(3)] for i in range(8)], float)
        out = self.center[:, None] + np.einsum("nij,nkj->nki", self.turn, signs * self.half[:, None])
        for k, (shape, _) in self.skins.items():
            if len(shape) <= 8:
                out[k] = shape[np.minimum(np.arange(8), len(shape) - 1)]
        return out

    def touching(self, gap: float = 0.3) -> np.ndarray:
        """(n, n): which boxes touch or come within `gap` pixels of each other (separating axes)."""
        n = len(self)
        near = np.ones((n, n), bool)
        between = self.center[None] - self.center[:, None]
        axes = self.turn.transpose(0, 2, 1)                # (n, axis, xyz)

        def split(direction, size=None):
            """Is there room between two boxes along these directions? direction: (n, n, 3)."""
            reach = sum(np.abs(np.einsum("ijk,ik->ij", direction, axes[:, a])) * self.half[:, a, None]
                        + np.abs(np.einsum("ijk,jk->ij", direction, axes[:, a])) * self.half[None, :, a] for a in range(3))
            return np.abs((direction * between).sum(-1)) > reach + gap * (1 if size is None else size)
        for a in range(3):
            near &= ~split(np.broadcast_to(axes[:, None, a], (n, n, 3)))
            near &= ~split(np.broadcast_to(axes[None, :, a], (n, n, 3)))
        for a in range(3):
            for b in range(3):
                cross = np.cross(axes[:, None, a], axes[None, :, b])
                size = np.linalg.norm(cross, axis=-1)
                near &= ~(split(cross, size) & (size > 1e-6))
        return near

    def groups(self, gap: float = 0.3) -> list[list[int]]:
        """Boxes that hang together, the largest group first."""
        near, left, out = self.touching(gap), set(range(len(self))), []
        while left:
            todo, group = [min(left)], []
            while todo:
                k = todo.pop()
                if k in left:
                    left.discard(k)
                    group.append(k)
                    todo += [int(j) for j in np.nonzero(near[k])[0] if int(j) in left]
            out.append(sorted(group))
        return sorted(out, key=lambda g: (-len(g), g[0]))


def closed(cube, others) -> bool:
    """Is a box solid? A missing face means a bowl or a mouth, unless it lies inside one of the other boxes, which is why
    the texture left it out."""
    faces = getattr(cube, "uv", None) or getattr(cube, "faces", {})
    if min(cube.size) / 2 + cube.inflate < THIN:
        return False
    for face in NORMALS:
        if face in faces:
            continue
        a, b, c = np.array(face_corners(cube.origin, cube.size, cube.inflate, face), float)
        corners = np.array([a, b, c, b + c - a])
        for o in others:
            if o is not cube and (o.rotation, o.pivot if o.rotation else None) == (cube.rotation, cube.pivot if cube.rotation else None):
                low = np.array(o.origin) - o.inflate - 1e-3
                if (corners >= low).all() and (corners <= low + np.array(o.size) + 2 * o.inflate + 2e-3).all():
                    break
        else:
            return False
    return True


def opaque(model) -> dict[tuple[int, int], bool]:
    """(bone, cube) -> whether nothing in the texture of a box is cut out or see-through. For a finished model (IR)."""
    alpha = model.texture[..., 3] == 255
    return {(i, j): all(alpha[v:v + h, min(u, u + w):max(u, u + w)].all() for u, v, w, h in c.uv.values()) for i, b in enumerate(model.bones) for j, c in enumerate(b.cubes)}


def blocks(model) -> set[tuple[int, int]]:
    """(bone, cube) of every box that nobody can look into: closed, and nothing cut out of it or of what closes it."""
    whole = opaque(model)
    return {(i, j) for i, b in enumerate(model.bones) for j, c in enumerate(b.cubes) if whole[i, j] and closed(c, [o for k, o in enumerate(b.cubes) if whole[i, k]])}


APART = 0.02       # pixels between two sides that face the same way: any closer and they flicker


class Sides:
    """The sides of all boxes of a model that is being built, to keep new ones out of the same planes."""

    def __init__(self):
        self.seen: dict = {}                               # bone -> boxes looked at
        self.count = 0
        self.center, self.turn, self.half = np.zeros((64, 3)), np.zeros((64, 3, 3)), np.zeros((64, 3))

    def update(self, bones) -> None:
        for b in bones:
            for c in b.cubes[self.seen.get(b, 0):]:
                if self.count == len(self.center):
                    self.center, self.turn, self.half = (np.concatenate([v, np.zeros_like(v)]) for v in (self.center, self.turn, self.half))
                m = around(c.pivot, rotation_matrix(*c.rotation)) if c.rotation else np.eye(4)
                self.center[self.count] = m[:3, :3] @ (np.array(c.origin) + np.array(c.size) / 2) + m[:3, 3]
                self.turn[self.count], self.half[self.count] = m[:3, :3], np.array(c.size) / 2 + c.inflate
                self.count += 1
            self.seen[b] = len(b.cubes)

    def shared(self, center, turn, half) -> list[int]:
        """The axes of a new box along which one of its sides lies in the plane of another box that it touches there."""
        n = self.count
        far, others = self.center[:n] - center, self.half[:n]
        along = np.einsum("ia,nib->nab", turn, self.turn[:n])                  # (box, own axis, axis of the other)
        reach = np.einsum("nab,nb->na", np.abs(along), others)
        shift = far @ turn                                                     # (box, own axis)
        beside = np.abs(shift) < half + reach
        level = (np.abs(along) > 0.99998).any(2)
        close = np.minimum(np.abs(shift + reach - half), np.abs(shift - reach + half)) < APART
        return [a for a in range(3) if (level[:, a] & close[:, a] & beside[:, (a + 1) % 3] & beside[:, (a + 2) % 3]).any()]
