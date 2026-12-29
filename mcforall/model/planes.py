"""Finds faces that lie in the same plane: the game cannot tell which one is in front, so they flicker."""
import itertools
from dataclasses import replace

import numpy as np

from ..kept import UNKNOWN, kept, mark
from . import ir
from .pose import Surface

NEAR = 0.005     # pixels between two planes that still flicker, and less for what is made smaller: at a fiftieth of its size everything lies that near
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


def flicker(model: ir.Model, surface: Surface | None = None, only: "set | None" = None):
    """Yield (bone and box, bone and box, face, clip name or None). In a clip only pairs that stay in one plane count. only: boxes (bone, number) of which one has to be in the pair."""
    surface = surface or Surface(model)
    rows = np.arange(len(surface.bone)) if only is None else np.array([k for k, (b, c) in enumerate(zip(surface.bone, surface.cube)) if (model.bones[b].name, int(c)) in only], int)
    seen = set()
    for clip, i, j in _moments(model, surface, rows):
        if _never_together(*(model.bones[surface.bone[k]].visible_when for k in (i, j))):
            continue
        a, b = ((model.bones[surface.bone[k]].name, int(surface.cube[k])) for k in (i, j))
        if (a, b) in seen:
            continue
        seen.add((a, b))
        yield a, b, surface.face[i], clip


def apart(model: ir.Model) -> None:
    """Let the smaller one of two boxes that share a plane grow by a hair, so that it lies in front. What still shares one afterwards, `mcfa check` tells."""
    for ref, size in kept("apart", (shape(model), [(c.name, c.length, c.loop, c.tracks) for c in model.clips.values()]), lambda: _apart(model)).items():
        _cube(model, ref).inflate = size


def shape(model: ir.Model):
    """The mark of where all boxes are at rest, for kept.py."""
    return mark([[b.name, b.pivot, b.parent, b.rotation, b.visible_when, [(c.origin, c.size, c.inflate, c.rotation, c.pivot, c.edge, tuple(c.uv)) for c in b.cubes]] for b in model.bones])


def _apart(real: ir.Model) -> dict:
    """{(bone, box): its new inflate}"""
    model, out = replace(real, bones=[replace(b, cubes=[replace(c) for c in b.cubes]) for b in real.bones]), {}
    last = None                                        # a box that did not grow in the last round is as it was: it cannot be in a new pair with another one of those
    for _ in range(8):
        grown: set = set()
        for *pair, _, _ in list(flicker(model, only=last)):
            if grown & set(pair):                      # look again after that one
                continue
            small = min(pair, key=lambda ref: round(sum(a * b for a, b in itertools.combinations(_cube(model, ref).size, 2)), 3) - 1e-6 * pair.index(ref))
            out[small] = _cube(model, small).inflate = round(_cube(model, small).inflate + HAIR, 4)
            grown.add(small)
        if not grown:
            break
        last = grown
    return out


def _cube(model: ir.Model, ref: tuple[str, int]) -> ir.Cube:
    return model.bone(ref[0]).cubes[ref[1]]


def _never_together(a: "str | None", b: "str | None") -> bool:
    """Shown under opposite conditions of one flag, such as an open and a closed lid."""
    return bool(a and b) and a != b and a.lstrip("!") == b.lstrip("!")


def _moments(model, surface, rows):
    here = shape(model) if len(rows) == len(surface.bone) else UNKNOWN                      # of a few boxes it is quick enough
    for pair in kept("planes", (here,), lambda: list(_pairs(surface, *surface.at(), rows))):
        yield None, *pair
    for clip in model.clips.values():
        if set(clip.tracks) <= {b.name for b in model.bones}:
            for pair in kept("planes", (here, clip.length, clip.loop, clip.tracks), lambda: _in_clip(surface, clip, rows)):
                yield clip.name, *pair


def _in_clip(surface, clip, rows) -> list:
    first = set(_pairs(surface, *surface.at(clip, clip.length * 0.31), rows))
    return sorted(first & set(_pairs(surface, *surface.at(clip, clip.length * 0.74), rows))) if first else []


def _pairs(surface: Surface, corners, normals, rows):
    """Index pairs of faces that share a plane and overlap, of which one is in rows."""
    n = len(corners)
    if not n:
        return
    middle = (corners[:, 1] + corners[:, 2]) / 2
    reach = _spread(corners) / 2
    offset = np.einsum("ij,ij->i", normals, middle)
    near, mine = NEAR * np.minimum(1, _spread(corners) / np.maximum(_spread(surface.corners), 1e-9)), np.zeros(n, bool)
    mine[rows] = True
    whole, found = mine.all(), []
    for i, j, turned in _alike(normals, offset, middle, surface.thin):
        use = (i != j) & mine[i] & ((j > i) | (not whole)) & ((surface.bone[i] != surface.bone[j]) | (surface.cube[i] != surface.cube[j]))
        i, j = i[use], j[use]
        turn = np.einsum("ij,ij->i", normals[i], normals[j])
        # Faces that look the other way only matter for skins without thickness
        same = (turn < -0.99998) & (surface.thin[i] | surface.thin[j]) if turned else turn > 0.99998
        same &= np.abs(np.einsum("ij,ij->i", normals[i], middle[j]) - offset[i]) < np.minimum(near[i], near[j])
        same &= np.linalg.norm(middle[i] - middle[j], axis=1) < reach[i] + reach[j]
        for i, j in zip(i[same].tolist(), j[same].tolist()):
            i, j = min(i, j), max(i, j)
            if _overlap(corners[i], corners[j], *(surface.model.bones[surface.bone[k]].cubes[surface.cube[k]].edge for k in (i, j))) > AREA:
                found.append((i, j))
    yield from sorted(set(found))


def _alike(normals, offset, middle, thin):
    """Pairs of faces whose planes may be one and the same, a few of all that there are: (i, j, whether they look the other way). Every plane gets a number of its way and its place, and only
    those with nearly the same number are compared."""
    way = 100 * (normals @ (0.267, 0.535, 0.802))
    wide = NEAR + 0.0064 * (100 + float(np.linalg.norm(middle, axis=1).max()))
    for turned, own, other in ((False, np.arange(len(offset)), np.arange(len(offset))), (True, np.arange(len(offset)), np.nonzero(thin)[0]), (True, np.nonzero(thin)[0], np.nonzero(~thin)[0])):
        key, theirs = (offset + way)[own], (offset + way)[other] * (-1 if turned else 1)
        order = np.argsort(theirs, kind="stable")
        low, high = np.searchsorted(theirs[order], key - wide), np.searchsorted(theirs[order], key + wide)
        many = high - low
        if many.sum():
            at = np.arange(many.sum()) - np.repeat(np.cumsum(many) - many, many) + np.repeat(low, many)
            yield np.repeat(own, many), other[order][at], turned


def _spread(corners) -> np.ndarray:
    """How large every face is, as the diagonal in pixels."""
    return np.linalg.norm(corners[:, 1] - corners[:, 2], axis=1)


def _overlap(a, b, cut=None, other=None) -> float:
    """Area that two faces in one plane have in common. cut, other: the corners of what is left of a and of b, as parts of it; None is the whole rectangle."""
    u, v = a[1] - a[0], a[2] - a[0]
    lu, lv = np.linalg.norm(u), np.linalg.norm(v)
    if lu < 1e-6 or lv < 1e-6:
        return 0.0
    axes = np.array([u / lu, v / lv])
    shape = [axes @ (b[0] + (b[1] - b[0]) * x + (b[2] - b[0]) * y - a[0]) for x, y in other or WHOLE]
    border = [np.array((x * lu, y * lv)) for x, y in cut or WHOLE]
    turn = 1 if _area(border) > 0 else -1
    for one, two in zip(border, border[1:] + border[:1]):
        way, out = (two - one) * turn, []
        if abs(way[0]) + abs(way[1]) < 1e-9:
            continue
        for p, q in zip(shape, shape[1:] + shape[:1]):
            dp, dq = (float(way[0] * (r[1] - one[1]) - way[1] * (r[0] - one[0])) for r in (p, q))
            if dp >= 0:
                out.append(p)
            if dp * dq < 0:
                out.append(p + (q - p) * dp / (dp - dq))
        shape = out
        if len(shape) < 3:
            return 0.0
    return abs(_area(shape))


WHOLE = ((0, 0), (1, 0), (1, 1), (0, 1))


def _area(shape) -> float:
    """Of a polygon; below 0 when its corners go round the other way."""
    x, y = np.array(shape).T
    return float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2
