"""Light and shadow that is painted into a finished texture: darker in corners and at joints, lighter on edges that stand out, and a
slow change from the top of a part to its bottom.

It only changes colors that are there. Faces that share a piece of texture keep sharing it and get the average, so the texture never grows.
"""
from types import SimpleNamespace

import numpy as np

from .geometry import NORMALS, face_corners
from .paint import bright
from .pose import around, rotation_matrix
from .solid import THIN, Solids

CORNER = 0.58                  # how much darker the deepest corner is, at shade=1
EDGE = 0.24                    # how much lighter an edge that looks up
SLOPE = 0.40                   # difference between the top and the bottom of a part
REACH = (1.6, 3.0, 6.0)        # how far from a face something still takes light away, in pixels
WEIGHT = (0.20, 0.45, 0.35)      # little for what is close: small steps between boxes should not look like ribs
TINT = np.array([1.12, 1.0, 0.84], np.float32)      # shadow is a little cooler than the color itself, and light a little warmer
FINE = 2.0                     # texels per pixel above which it is worked out for every second texel


def ranges(bones, turned: bool = True, rest: "dict | None" = None) -> dict:
    """Bone -> lowest and highest corner of the part that it belongs to, such as a whole leg or tail. turned: as it stands at rest;
    otherwise as it was built, which is what a material sees. rest: see light."""
    from .parts import branches
    rest = rest or _rest(bones) if turned else dict.fromkeys(bones, np.eye(4))
    solids = Solids(bones)
    corners, out = solids.corners(), {}
    placed = np.concatenate([corners, np.ones((len(corners), 8, 1))], -1)
    places = {b.name: np.einsum("ij,nkj->nki", rest[b], placed[solids.bone == i])[..., :3].reshape(-1, 3) for i, b in enumerate(bones)}
    shim = SimpleNamespace(bones=[SimpleNamespace(name=b.name, parent=b.parent.name if b.parent else None, cubes=b.cubes) for b in bones])
    for branch in branches(shim):
        points = np.concatenate([places[n] for n in branch.bones])
        for n in branch.bones:
            out[n] = points.min(0), points.max(0)
    return out


def _rest(bones) -> dict:
    """Bone -> its place at rest, as a matrix."""
    out = {}
    for b in bones:
        out[b] = (out[b.parent] if b.parent else np.eye(4)) @ around(b.pivot, rotation_matrix(*b.rotation))
    return out


def moment(bones, clip, t: float) -> dict:
    """Bone -> its place at a moment of a clip, as light wants it."""
    from . import ir
    from .pose import bone_matrices
    made = bone_matrices(ir.Model("", None, [ir.Bone(b.name, b.pivot, b.parent.name if b.parent else None, b.rotation, []) for b in bones], {}, None), clip, t)
    return {b: made[b.name] for b in bones}


def light(bones, uses, blocks: set, strength: float, rest: "dict | None" = None) -> list:
    """How light every texel becomes, per use: arrays (height, width) around 1.

    uses: (bone, box, face, height, width, texels per pixel). blocks: ids of the boxes that take light away.
    rest: bone -> its place as a matrix, when that is another moment than that of rest.
    """
    rest = rest or _rest(bones)
    solids, parts = Solids(bones), ranges(bones, rest=rest)
    of_box = {(id(b), id(c)): k for k, (b, c) in enumerate((bones[i], bones[i].cubes[j]) for i, j in zip(solids.bone, solids.cube))}
    dark = np.array([id(bones[i].cubes[j]) in blocks for i, j in zip(solids.bone, solids.cube)], bool)
    size = np.linalg.norm(solids.half, axis=1)
    index = {b: i for i, b in enumerate(bones)}
    near = {b: [(o, p) for o, p in _joints(b, bones) if o.visible_when == b.visible_when or o.visible_when is None] for b in bones}
    thick = _Thickness(solids, dark)
    out: list = [None] * len(uses)
    groups: dict = {}
    for n, (bone, box, *_) in enumerate(uses):
        groups.setdefault((id(bone), id(box)), []).append(n)
    for mine in groups.values():
        bone, box = uses[mine[0]][:2]
        k = of_box[id(bone), id(box)]
        faces = [_Face(box, face, h, w, density, solids.turn[k], solids.center[k]) for _, _, face, h, w, density in (uses[n] for n in mine)]
        points, normals = np.concatenate([f.points for f in faces]), np.concatenate([f.normals for f in faces])
        thin = solids.half[k].min() < THIN
        own = dark & (solids.bone == index[bone]) & (np.linalg.norm(solids.center - solids.center[k], axis=1) < size + size[k] + REACH[-1])
        own[k] = False
        own = np.nonzero(own)[0]
        around_it = solids.center[own], solids.turn[own], solids.half[own]
        taken = _taken(points, normals, around_it, thin)
        for other, pivot in near[bone]:
            theirs = np.nonzero(dark & (solids.bone == index[other]))[0]
            if not len(theirs):
                continue
            move = np.linalg.inv(rest[bone]) @ rest[other]
            pivot = np.array(pivot, float) if other.parent is bone else np.array(bone.pivot, float)
            radius = thick.radius(index[bone], index[other], pivot, move)
            if np.linalg.norm(solids.center[k] - pivot) > size[k] + radius:
                continue
            boxes = solids.center[theirs] @ move[:3, :3].T + move[:3, 3], move[:3, :3] @ solids.turn[theirs], solids.half[theirs]
            fade = np.clip(1.5 * (1 - np.linalg.norm(points - pivot, axis=1) / radius), 0, 1)
            # What is inside the other part now only shows when it comes out, and then nothing is near it any more
            fade *= _distance(points, boxes) > -0.02
            taken = 1 - (1 - taken) * (1 - fade * _taken(points, normals, boxes, thin))
        value = 1 - CORNER * strength * taken
        up = rest[bone][1, :3]                                             # how much a direction on this bone looks up in the world
        height = points @ up + rest[bone][1, 3]
        low, high = (v[1] for v in parts[bone.name])
        value *= 1 + SLOPE * strength * min(1.0, (high - low) / 10) * ((height - low) / max(high - low, 1e-6) - 0.5)
        start = 0
        for f, n in zip(faces, mine):
            part = value[start:start + f.count].reshape(f.shape)
            if not thin:
                shown = 1 - taken[start:start + f.count].reshape(f.shape)
                part = part * (1 + EDGE * strength * f.edges(up, around_it) * shown ** 2)
            out[n] = f.full(part)
            start += f.count
    return out


def apply(art: np.ndarray, value: np.ndarray) -> np.ndarray:
    """The texels in this light. What gives light by itself stays as bright as it is."""
    glow = art[..., 4:].max(-1) / 255.0
    value = value * (1 - glow) + glow
    out = art.copy()
    out[..., :3] = np.round(bright(art[..., :3] * np.maximum(value, 0.05)[..., None] ** TINT)).astype(np.uint8)
    return out


class _Face:
    """The places on one face where the light is worked out."""

    def __init__(self, box, face, h, w, density, turn, center):
        self.whole = h, w
        coarse = 2 if density > FINE else 1
        self.shape = max(1, -(-h // coarse)), max(1, -(-w // coarse))
        a, b, c = (np.array(p, float) for p in face_corners(box.origin, box.size, box.inflate, face))
        middle = np.array(box.origin) + np.array(box.size) / 2
        a, b, c = (turn @ (p - middle) + center for p in (a, b, c))
        self.across, self.down = b - a, c - a
        self.pixels = [max(float(np.linalg.norm(v)), 1e-6) for v in (self.down, self.across)]
        v, u = ((np.arange(n) + 0.5) / n for n in self.shape)
        self.points = (a + v[:, None, None] * self.down + u[None, :, None] * self.across).reshape(-1, 3)
        self.normal = turn @ np.array(NORMALS[face], float)
        self.count = len(self.points)
        self.normals = np.broadcast_to(self.normal, (self.count, 3))
        # An edge is about half a pixel wide, and always at least one texel
        self.wide = max(1, round(0.5 * density / coarse))

    def edges(self, up, boxes) -> np.ndarray:
        """0..1: how much every place is on an edge that catches light: one that looks up, with nothing going on behind it."""
        out = np.zeros(self.shape)
        points = self.points.reshape(*self.shape, 3)
        for axis, way, size in ((0, self.down, self.pixels[0]), (1, self.across, self.pixels[1])):
            count = self.shape[axis]
            if count < 3:
                continue
            for sign in (-1, 1):
                outward = sign * way / size
                looks = float(np.clip((outward + self.normal) @ up, 0, 1.4)) / 1.4
                if looks < 0.05:
                    continue
                rows = range(self.wide) if sign < 0 else range(count - self.wide, count)
                for i in rows:
                    line = points[i] if axis == 0 else points[:, i]
                    far = (i + 0.5) / count * size if sign < 0 else (1 - (i + 0.5) / count) * size
                    beyond = line + outward * (far + 0.4) - self.normal * 0.8      # goes on here at (nearly) the same height: no edge
                    value = looks * (_distance(beyond, boxes) > 0) if len(boxes[0]) else np.full(len(line), looks)
                    if axis == 0:
                        out[i] = np.maximum(out[i], value)
                    else:
                        out[:, i] = np.maximum(out[:, i], value)
        return out

    def full(self, value) -> np.ndarray:
        """From every second texel back to all of them."""
        if value.shape == self.whole:
            return value
        for axis, n in enumerate(self.whole):
            m = value.shape[axis]
            at = np.clip((np.arange(n) + 0.5) * m / n - 0.5, 0, m - 1)
            low = np.minimum(at.astype(int), max(0, m - 2))
            f = (at - low).reshape((-1, 1) if axis == 0 else (1, -1))
            value = np.take(value, low, axis) * (1 - f) + np.take(value, np.minimum(low + 1, m - 1), axis) * f
        return value


def _distance(points, boxes) -> np.ndarray:
    """From every point to the nearest of these boxes (center, turn, half), in pixels; negative is inside."""
    center, turn, half = boxes
    axes = turn.transpose(1, 0, 2).reshape(3, -1)          # one product for all boxes at once, which is much faster
    q = np.abs(points @ axes - (center[:, None] @ turn).reshape(-1)) - half.reshape(-1)
    x, y, z = q[:, 0::3], q[:, 1::3], q[:, 2::3]
    outside = np.maximum(x, 0) ** 2 + np.maximum(y, 0) ** 2 + np.maximum(z, 0) ** 2
    return (np.sqrt(outside) + np.minimum(np.maximum(np.maximum(x, y), z), 0)).min(1)


def _taken(points, normals, boxes, thin: bool) -> np.ndarray:
    """0..1 per point: how much light the boxes keep away from it. A skin has light from both sides and gets the average."""
    if not len(boxes[0]):
        return np.zeros(len(points))
    sides = (1, -1) if thin else (1,)
    total = np.zeros(len(points))
    for side in sides:
        for far, weight in zip(REACH, WEIGHT):
            total += weight * np.clip(1 - _distance(points + side * far * normals, boxes) / far, 0, 1)
    return total / len(sides)


def _joints(bone, bones):
    """(other bone, pivot of the joint) for the bone above and those below."""
    if bone.parent is not None:
        yield bone.parent, bone.pivot
    for b in bones:
        if b.parent is bone:
            yield b, b.pivot


class _Thickness:
    """How thick bones are at a joint, from their boxes."""

    def __init__(self, solids, dark):
        self.solids, self.dark = solids, dark

    def _half(self, i: int, at) -> float:
        mine = np.nonzero((self.solids.bone == i) & self.dark)[0]
        if not len(mine):
            return 0.0
        k = mine[int(self.solids.depth([at], mine)[0].argmax())]
        return float(np.hypot(*np.sort(self.solids.half[k])[:2]))

    def radius(self, a: int, b: int, pivot, move) -> float:
        """Around the joint, in which the two bones take light from each other. move: from the space of b to that of a."""
        thin, thick = sorted((self._half(a, pivot), self._half(b, (np.linalg.inv(move) @ [*pivot, 1])[:3])))
        return 1.25 * thin + 0.25 * thick + 1
