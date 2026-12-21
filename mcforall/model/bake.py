"""Turns a built model into the IR: paints every face and packs what is left into one texture."""
import math

import numpy as np

from ..errors import McfaError
from . import ir
from .geometry import FACE_SIZE, NORMALS, face_corners
from .paint import Patch

MIRROR = {"north": "north", "south": "south", "up": "up", "down": "down", "east": "west", "west": "east"}
MAX_SIDE = 4096


def _pack(sizes: list[tuple[int, int]]) -> tuple[list[tuple[int, int]], int, int]:
    """Shelf packing, tallest first. Returns the places and the smallest power-of-two texture that fits."""
    order = sorted(range(len(sizes)), key=lambda i: (-sizes[i][1], -sizes[i][0], i))
    best = None
    width = 16
    while width <= MAX_SIDE:
        if width >= max(w for w, _ in sizes):
            places, x, y, shelf = [(0, 0)] * len(sizes), 0, 0, 0
            for i in order:
                w, h = sizes[i]
                if x + w > width:
                    x, y, shelf = 0, y + shelf, 0
                places[i] = (x, y)
                x, shelf = x + w, max(shelf, h)
            height = 1 << max(4, math.ceil(math.log2(y + shelf)))
            key = (width * height, abs(width - height), width)
            if height <= MAX_SIDE and (best is None or key < best[0]):
                best = (key, places, width, height)
        width *= 2
    if best is None:
        raise McfaError("texture", f"the model does not fit in {MAX_SIDE}x{MAX_SIDE} texels",
                        "use a lower density, mirrored parts or share=..., or a lower detail level")
    return best[1:]


def _paint(model: str, bone, box, face: str, width: int, height: int, density: float) -> np.ndarray:
    """Texels of one face: (height, width, 7) with color, alpha and glow."""
    out = np.zeros((height, width, 7), np.float32)
    try:
        made = box.faces[face](Patch(box.origin, box.size, box.inflate, face, width, height, density))
        paint, glow = made if isinstance(made, tuple) else (made, None)
        paint = np.asarray(paint, np.float32)
        if paint.ndim != 3 or paint.shape[:2] != (height, width) or paint.shape[-1] not in (3, 4):
            raise McfaError(
                f"model {model!r}, bone {bone.name!r}, {face} face",
                f"material returned colors with shape {paint.shape}, expected ({height}, {width}, 3) or ({height}, {width}, 4)",
                "return an array of shape (height, width, 3 or 4) with values 0..255, or (colors_rgb, glow_rgb)",
            )
        out[..., :3] = paint[..., :3]
        out[..., 3] = paint[..., 3] if paint.shape[-1] == 4 else 255
        if glow is not None:
            glow_arr = np.asarray(glow, np.float32)
            if glow_arr.ndim != 3 or glow_arr.shape[:2] != (height, width) or glow_arr.shape[-1] < 3:
                raise McfaError(
                    f"model {model!r}, bone {bone.name!r}, {face} face",
                    f"material returned glow with shape {glow_arr.shape}, expected ({height}, {width}, 3)",
                    "return (colors_rgb, glow_rgb) where both are (height, width, 3) RGB arrays in 0..255 (colors may have 4 channels)",
                )
            out[..., 4:] = glow_arr[..., :3]
    except McfaError:
        raise
    except Exception as e:
        raise McfaError(f"model {model!r}, bone {bone.name!r}, {face} face", f"its material failed: {e!r}",
                        "a material returns (height, width, 3 or 4) colors in 0..255, or (colors_rgb, glow_rgb) with (height, width, 3) RGB arrays in 0..255") from e
    out = np.round(np.clip(out, 0, 255)).astype(np.uint8)
    out[out[..., 3] < 26] = 0                          # below the game's cutout limit nothing is drawn
    return out


def _hidden(bone, solid: dict[int, bool]) -> set[tuple[int, str]]:
    """Faces that always sit inside another solid box of the same bone."""
    def space(b):
        return (b.rotation, b.pivot) if b.rotation else None
    spans = [(id(b), space(b), [(o - b.inflate, o + s + b.inflate) for o, s in zip(b.origin, b.size)]) for b in bone.cubes]
    out = set()
    for box in bone.cubes:
        for face in box.faces:
            corners = np.array(face_corners(box.origin, box.size, box.inflate, face))
            corners = np.vstack([corners, corners[1] + corners[2] - corners[0]])
            low, high = corners.min(0), corners.max(0)
            axis = next(a for a in range(3) if NORMALS[face][a])
            for other, place, span in spans:
                if other == id(box) or place != space(box) or not solid[other]:
                    continue
                if any(low[a] < span[a][0] - 1e-4 or high[a] > span[a][1] + 1e-4 for a in range(3)):
                    continue
                # On the surface it is only hidden when it looks inward
                at, outward = low[axis], NORMALS[face][axis]
                if (abs(at - span[axis][0]) < 1e-4 and outward < 0) or (abs(at - span[axis][1]) < 1e-4 and outward > 0):
                    continue
                out.add((id(box), face))
                break
    return out


def bake(name: str, detail: ir.Detail, density: float, bones, clips: dict[str, ir.Clip]) -> ir.Model:
    """bones: builder bones (see builder.py), parents first."""
    painted: dict[tuple[int, str], np.ndarray] = {}    # (box, face) -> texels
    shared: dict[tuple, np.ndarray] = {}
    for bone in bones:
        texels = bone.density or density
        for box in bone.cubes:
            if box.mirror_of is not None:
                continue
            for face in box.faces:
                w, h = FACE_SIZE[face]([s + 2 * box.inflate for s in box.size])
                if w <= 0 or h <= 0:
                    continue
                tw, th = (max(1, math.ceil(v * texels - 1e-6)) for v in (w, h))
                key = (box.share, face, tw, th)
                if box.share is None or key not in shared:
                    shared[key] = _paint(name, bone, box, face, tw, th, texels)
                painted[id(box), face] = shared[key]

    # Which texels does every face of the final model use, and from which side?
    uses: list[tuple[object, str, np.ndarray, bool]] = []
    for bone in bones:
        mine = {}
        for box in bone.cubes:
            source, flip = box, False
            while source.mirror_of is not None:
                source, flip = source.mirror_of, not flip
            for face in box.faces:
                art = painted.get((id(source), MIRROR[face] if flip else face))
                if art is not None:
                    mine[id(box), face] = (box, face, art, flip)
        solid = {}
        for box in bone.cubes:
            arts = [mine[id(box), f][2] for f in ir.FACES if (id(box), f) in mine]
            solid[id(box)] = len(arts) == 6 and all((a[..., 3] == 255).all() for a in arts)
        gone = _hidden(bone, solid)
        uses += [u for k, u in mine.items() if k not in gone and u[2][..., 3].any()]
    if not uses:
        raise McfaError(f"model {name!r}", "it has no visible faces", "add at least one bone with a box")

    # Equal pictures, also when mirrored, get one place in the texture
    areas: list[np.ndarray] = []
    index: dict[tuple, tuple[int, bool]] = {}
    spots = []
    for _, _, art, flip in uses:
        key = (art.shape, art.tobytes())
        if key not in index:
            index[key] = (len(areas), False)
            index.setdefault((art.shape, art[:, ::-1].tobytes()), (len(areas), True))
            areas.append(art)
        area, mirrored = index[key]
        spots.append((area, mirrored != flip))
    places, width, height = _pack([(a.shape[1], a.shape[0]) for a in areas])
    sheet = np.zeros((height, width, 7), np.uint8)
    for art, (x, y) in zip(areas, places):
        sheet[y:y + art.shape[0], x:x + art.shape[1]] = art
    uvs: dict[int, dict] = {}
    for (box, face, art, _), (area, flip) in zip(uses, spots):
        (x, y), (h, w) = places[area], art.shape[:2]
        uvs.setdefault(id(box), {})[face] = (x + w, y, -w, h) if flip else (x, y, w, h)
    out = [ir.Bone(b.name, b.pivot, b.parent.name if b.parent else None, b.rotation,
                   [ir.Cube(c.origin, c.size, uvs[id(c)], c.inflate, c.rotation, c.pivot) for c in b.cubes if id(c) in uvs],
                   dict(b.locators), b.light, b.foot, b.visible_when, list(b.others)) for b in bones]
    glow = sheet[..., 4:].copy()
    return ir.Model(name, detail, out, clips, sheet[..., :4].copy(), glow if glow.any() else None)
