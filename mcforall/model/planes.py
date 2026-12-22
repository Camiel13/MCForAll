"""Finds faces that lie in the same plane: the game cannot tell which one is in front, so they flicker."""
import itertools

import numpy as np

from . import ir
from .pose import Surface

NEAR = 0.005     # pixels between two planes that still flicker
AREA = 0.02      # square pixels of overlap that count
HAIR = 0.03      # pixels that one of two such boxes grows, see apart


def _num(x: float) -> str:
    return f"{0.0 if abs(x) < 1e-6 else round(x, 2):g}"


def describe_box(model: ir.Model, ref: tuple[str, int]) -> str:
    """Format a (bone_name, cube_index) pair with its 1-based index, size and center."""
    cube = _cube(model, ref)
    size = "x".join(_num(v) for v in cube.size)
    center = ",".join(_num(o + s / 2) for o, s in zip(cube.origin, cube.size))
    return f"{ref[1] + 1} ({size} at {center})"


def flicker(model: ir.Model, surface: Surface | None = None):
    """Yield (bone and box, bone and box, face, clip name or None). In a clip only pairs that stay in one plane count."""
    surface = surface or Surface(model)
    seen = set()
    for clip, i, j in _moments(model, surface):
        if _never_together(*(model.bones[surface.bone[k]].visible_when for k in (i, j))):
            continue
        a, b = ((model.bones[surface.bone[k]].name, int(surface.cube[k])) for k in (i, j))
        if (a, b) in seen:
            continue
        seen.add((a, b))
        yield a, b, surface.face[i], clip


def apart(model: ir.Model) -> None:
    """Let the smaller one of two boxes that share a plane grow by a hair, so that it lies in front. What still shares one afterwards, `mcfa check` tells."""
    for _ in range(8):
        grown: set = set()
        for *pair, _, _ in list(flicker(model)):
            if grown & set(pair):                      # look again after that one
                continue
            small = min(pair, key=lambda ref: round(sum(a * b for a, b in itertools.combinations(_cube(model, ref).size, 2)), 3) - 1e-6 * pair.index(ref))
            _cube(model, small).inflate = round(_cube(model, small).inflate + HAIR, 4)
            grown.add(small)
        if not grown:
            return


def _cube(model: ir.Model, ref: tuple[str, int]) -> ir.Cube:
    return model.bone(ref[0]).cubes[ref[1]]


def _never_together(a: "str | None", b: "str | None") -> bool:
    """Shown under opposite conditions of one flag, such as an open and a closed lid."""
    return bool(a and b) and a != b and a.lstrip("!") == b.lstrip("!")


def _moments(model, surface):
    for pair in _pairs(surface, *surface.at()):
        yield None, *pair
    for clip in model.clips.values():
        if not set(clip.tracks) <= {b.name for b in model.bones}:
            continue
        first = set(_pairs(surface, *surface.at(clip, clip.length * 0.31)))
        if first:
            for pair in sorted(first & set(_pairs(surface, *surface.at(clip, clip.length * 0.74)))):
                yield clip.name, *pair


def _pairs(surface: Surface, corners, normals):
    """Index pairs of faces that share a plane and overlap."""
    n = len(corners)
    if not n:
        return
    middle = (corners[:, 1] + corners[:, 2]) / 2
    reach = np.linalg.norm(corners[:, 1] - corners[:, 2], axis=1) / 2
    offset = np.einsum("ij,ij->i", normals, middle)
    for start in range(0, n, 512):
        block = slice(start, start + 512)
        turn = normals[block] @ normals.T
        # Faces that look the other way only matter for skins without thickness
        same = turn > 0.99998
        either = surface.thin[block][:, None] | surface.thin[None, :]
        same |= either & (turn < -0.99998)
        same &= np.abs(normals[block] @ middle.T - offset[block][:, None]) < NEAR
        for i, j in zip(*np.nonzero(same)):
            i = int(i) + start
            j = int(j)
            if j <= i or (surface.bone[i] == surface.bone[j] and surface.cube[i] == surface.cube[j]):
                continue
            if np.linalg.norm(middle[i] - middle[j]) < reach[i] + reach[j] and _overlap(corners[i], corners[j]) > AREA:
                yield i, j


def _overlap(a, b) -> float:
    """Area that two rectangles in one plane have in common."""
    u, v = a[1] - a[0], a[2] - a[0]
    lu, lv = np.linalg.norm(u), np.linalg.norm(v)
    if lu < 1e-6 or lv < 1e-6:
        return 0.0
    axes = np.array([u / lu, v / lv])
    shape = [axes @ (p - a[0]) for p in (b[0], b[1], b[1] + b[2] - b[0], b[2])]
    for axis, limit, keep in ((0, 0.0, 1), (0, lu, -1), (1, 0.0, 1), (1, lv, -1)):
        out = []
        for p, q in zip(shape, shape[1:] + shape[:1]):
            dp, dq = (p[axis] - limit) * keep, (q[axis] - limit) * keep
            if dp >= 0:
                out.append(p)
            if dp * dq < 0:
                out.append(p + (q - p) * dp / (dp - dq))
        shape = out
        if len(shape) < 3:
            return 0.0
    x, y = np.array(shape).T
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)
