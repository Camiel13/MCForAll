"""Models of blocks in pieces: cut where one block ends and the next begins, turned, upside down, and several put together. All of them share one texture, so nothing is painted twice."""
import math
from dataclasses import replace

import numpy as np

from . import ir
from .geometry import NORMALS, face_corners
from .pose import around, bone_matrices, euler, rotation_matrix

OUT = 7.01                                                 # pixels that a part may stick out of its block: more is not possible on Bedrock
SIDES = ("north", "east", "south", "west")


def _straight(model: ir.Model):
    """Per bone whether its boxes stand as they are written."""
    return {n: np.abs(m - np.eye(4)).max() < 1e-6 for n, m in bone_matrices(model).items()}


def _reach(model: ir.Model):
    """(bone, cube, whether it is straight, lowest and highest corner in the file, with X mirrored) of every box."""
    poses, straight = bone_matrices(model), _straight(model)
    for bone in model.bones:
        for cube in bone.cubes:
            low, high = np.array(cube.origin) - cube.inflate, np.array(cube.origin) + cube.size + cube.inflate
            if straight[bone.name] and not (cube.rotation and any(cube.rotation)):
                yield bone, cube, True, low, high
                continue
            m = poses[bone.name] @ (around(cube.pivot, rotation_matrix(*cube.rotation)) if cube.rotation else np.eye(4))
            points = np.array([(m @ (x, y, z, 1))[:3] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
            yield bone, cube, False, points.min(0), points.max(0)


def ranges(models) -> list[tuple[int, int]]:
    """Which blocks the models take: the first and the last on each axis, with X as in the world. The block that is put down is 0."""
    found = [(low, high) for m in models for *_, low, high in _reach(m)]
    low, high = np.min([a for a, _ in found], 0), np.max([b for _, b in found], 0)
    low[0], high[0] = -high[0], -low[0]
    first = [-max(0, math.ceil((start - OUT - v) / 16)) for v, start in zip(low, (-8, 0, -8))]
    last = [max(0, math.ceil((v - end - OUT) / 16)) for v, end in zip(high, (8, 16, 8))]
    return list(zip(first, last))


def cells(span) -> list[tuple[int, int, int]]:
    """All blocks of the whole, the one that is put down first."""
    all_ = [(x, y, z) for y in range(span[1][0], span[1][1] + 1) for z in range(span[2][0], span[2][1] + 1) for x in range(span[0][0], span[0][1] + 1)]
    return sorted(all_, key=lambda c: c != (0, 0, 0))


def _room(cell, span) -> tuple[np.ndarray, np.ndarray]:
    """Where a block of the whole is, in the file; the outer ones go on, for what sticks out."""
    low, high = [], []
    for n, (first, last), start in zip(cell, span, (-8, 0, -8)):
        low.append(-1e6 if n == first else start + 16 * n)
        high.append(1e6 if n == last else start + 16 * (n + 1))
    return np.array([-high[0], low[1], low[2]]), np.array([-low[0], high[1], high[2]])


def _cut(cube: ir.Cube, low, high) -> "ir.Cube | None":
    """The part of a straight box between two corners, with its part of the picture on every side. Sides where it was cut are not there."""
    a, b = np.array(cube.origin) - cube.inflate, np.array(cube.origin) + cube.size + cube.inflate
    c, d = np.maximum(a, low), np.minimum(b, high)
    flat = b - a < 0.05
    if any((d - c <= 0.01) & ~flat) or any(flat & (((a + b) / 2 < low) | ((a + b) / 2 >= high))):
        return None
    if np.allclose(a, c) and np.allclose(b, d):
        return replace(cube)
    uv = {}
    for face, (u, v, w, h) in cube.uv.items():
        old, new = (np.array(face_corners(p, q - p, 0, face)) for p, q in ((a, b), (c, d)))
        across, down = (int(np.argmax(np.abs(old[k] - old[0]))) for k in (1, 2))
        still = next(i for i in range(3) if i not in (across, down))
        if abs(old[0][still] - new[0][still]) > 0.01:
            continue
        far = lambda p, axis, to: (p[axis] - old[0][axis]) / (old[to][axis] - old[0][axis])                 # noqa: E731
        at = [u + w * far(new[0], across, 1), v + h * far(new[0], down, 2), u + w * far(new[1], across, 1), v + h * far(new[2], down, 2)]
        whole = [int(round(n)) if abs(n - round(n)) < 1e-3 else round(float(n), 3) for n in at]
        uv[face] = (whole[0], whole[1], whole[2] - whole[0], whole[3] - whole[1])
    return ir.Cube(tuple(map(float, c)), tuple(map(float, d - c)), uv)


def _moved(model: ir.Model, by, keep) -> ir.Model:
    """The model with every part so far away, with only the boxes that `keep` gives back."""
    by = np.array(by, float)
    shift = lambda p: None if p is None else tuple(map(float, np.array(p) + by))                              # noqa: E731
    bones = []
    for bone in model.bones:
        cubes = [k for c in bone.cubes if (k := keep(bone, c)) is not None]
        bones.append(replace(bone, pivot=shift(bone.pivot), cubes=[replace(c, origin=shift(c.origin), pivot=shift(c.pivot)) for c in cubes], locators={}))
    return replace(model, bones=bones, clips={})


def cell(model: ir.Model, at, span) -> ir.Model:
    """What the model has in one of its blocks, moved to where a single block stands."""
    low, high = _room(at, span)
    straight = {id(c): s for _, c, s, _, _ in _reach(model)}
    middle = {id(c): (a + b) / 2 for _, c, _, a, b in _reach(model)}

    def keep(bone, cube):
        if straight[id(cube)]:
            return _cut(cube, low, high)
        return cube if all(low <= middle[id(cube)]) and all(middle[id(cube)] < high) else None
    return _moved(model, (16 * at[0], -16 * at[1], -16 * at[2]), keep)


def crossing(model: ir.Model) -> bool:
    """Whether a turned box, which cannot be cut, sticks too far out of the block."""
    return any(not s and (min(a[0], a[2]) < -8 - OUT or max(b[0], b[2]) > 8 + OUT or a[1] < -OUT or b[1] > 16 + OUT) for _, _, s, a, b in _reach(model))


def _flipped(cube: ir.Cube) -> ir.Cube:
    """Skin of which a part is cut out keeps its picture as it is: turned halfway round and mirrored is upside down, and the cut is where it was."""
    if not cube.edge:
        return cube
    face, (u, v, w, h) = next(iter(cube.uv.items()))
    turn = rotation_matrix(*cube.rotation) if cube.rotation else np.eye(3)
    center = np.array(cube.origin) + np.array(cube.size) / 2
    if cube.rotation:
        center = turn @ (center - cube.pivot) + cube.pivot
    half = np.diag([1.0 if n else -1.0 for n in NORMALS[face]])
    return replace(cube, origin=tuple(float(c - s / 2) for c, s in zip(center, cube.size)), pivot=tuple(map(float, center)),
                   rotation=tuple(float(np.round(a, 4)) + 0.0 for a in euler(turn @ half)), uv={face: (u + w, v, -w, h)}, edge=tuple((1 - a, b) for a, b in cube.edge))


def upside_down(model: ir.Model) -> ir.Model:
    """Mirrored from above to below, with the pictures on its sides upright."""
    up = lambda p: None if p is None else (p[0], 16 - p[1], p[2])                                            # noqa: E731
    turn = lambda r: None if r is None else (-r[0], r[1], -r[2])                                             # noqa: E731
    return replace(model, clips={}, bones=[replace(b, pivot=up(b.pivot), rotation=turn(b.rotation), locators={}, cubes=[
        _flipped(replace(c, origin=(c.origin[0], 16 - c.origin[1] - c.size[1], c.origin[2]), pivot=up(c.pivot), rotation=turn(c.rotation),
                uv={{"up": "down", "down": "up"}.get(f, f): x for f, x in c.uv.items()})) for c in b.cubes]) for b in model.bones])


def turned(model: ir.Model, quarters: int) -> ir.Model:
    """So many quarters to the right, seen from above: its front goes from north to east."""
    if not quarters % 4:
        return model
    top = ir.Bone("turn", (0.0, 0.0, 0.0), rotation=(0.0, 90.0 * (quarters % 4), 0.0))
    return replace(model, clips={}, bones=[top, *(b if b.parent else replace(b, parent="turn") for b in model.bones)])


def one_texture(models: list) -> list:
    """The same models with one picture for all of them."""
    if len(models) < 2:
        return list(models)
    wide = max(m.texture.shape[1] for m in models)
    glow = any(m.glow is not None for m in models)
    art, light, out, top = [], [], [], 0
    for m in models:
        h, w = m.texture.shape[:2]
        art.append(np.pad(m.texture, ((0, 0), (0, wide - w), (0, 0))))
        light.append(np.pad(m.glow if m.glow is not None else np.zeros((h, w, 3), np.uint8), ((0, 0), (0, wide - w), (0, 0))))
        out.append([replace(b, cubes=[replace(c, uv={f: (u, v + top, a, d) for f, (u, v, a, d) in c.uv.items()}) for c in b.cubes]) for b in m.bones])
        top += h
    sheet, shine = np.concatenate(art), np.concatenate(light) if glow else None
    return [replace(m, bones=bones, texture=sheet, glow=shine) for m, bones in zip(models, out)]


def together(models: list) -> ir.Model:
    """One model out of several with the same texture."""
    bones = []
    for i, m in enumerate(models):
        bones += [replace(b, name=f"p{i}_{b.name}", parent=b.parent and f"p{i}_{b.parent}") for b in m.bones]
    return replace(models[0], bones=bones, clips={})


def beside(joins: ir.Joins, sides=(), up: bool = False, down: bool = False) -> ir.Model:
    """A block that joins others, with neighbors on these sides."""
    out = []
    for when, m in joins.pieces:
        for i, side in enumerate(SIDES):
            if when == "side" and side in sides or when == "edge" and side not in sides or when == "corner" and side not in sides and SIDES[(i + 1) % 4] not in sides:
                out.append(turned(m, i))
        if when == "always" or when == "up" and up or when == "down" and down:
            out.append(m)
    return together(out)
