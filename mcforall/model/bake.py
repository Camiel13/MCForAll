"""Turns a built model into the IR: paints every face and packs what is left into one texture."""
import math

import numpy as np

from ..errors import McfaError
from ..kept import UNKNOWN, kept
from . import ir, shade
from .geometry import FACE_SIZE, NORMALS, face_corners
from .paint import Beside, Patch
from .solid import THIN, Solids
from .tones import few

MIRROR = {"north": "north", "south": "south", "up": "up", "down": "down", "east": "west", "west": "east"}
MAX_SIDE = 4096
CUT = 3                # times as many texels in a side that is cut, each way
TILE_COLORS = 10       # on a side of a block; half of those of the game have 9 or fewer
UNDER_LIGHT = 0.2      # how much of a color stays below its own light. The game adds the two, so with all of it orange turns yellow, and purple white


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


def _paint(model: str, bone, box, face: str, width: int, height: int, density: float, part=None, shaded: bool = False,
           beside=None, tile: int = 0) -> np.ndarray:
    """Texels of one face: (height, width, 7) with color, alpha and glow. part, shaded, beside: see Patch."""
    out = np.zeros((height, width, 7), np.float32)
    try:
        made = box.faces[face](Patch(box.origin, box.size, box.inflate, face, width, height, density, part, shaded, beside, box.way, bone.pivot, tile, box.run, box.rotation))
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
            out[..., 4:] = np.clip(glow_arr[..., :3], 0, 255)
            out[..., :3] -= (1 - UNDER_LIGHT) * out[..., 4:]                    # np.clip below keeps it from going under 0
    except McfaError:
        raise
    except Exception as e:
        raise McfaError(f"model {model!r}, bone {bone.name!r}, {face} face", f"its material failed: {e!r}",
                        "a material returns (height, width, 3 or 4) colors in 0..255, or (colors_rgb, glow_rgb) with (height, width, 3) RGB arrays in 0..255") from e
    if tile and not getattr(box.faces[face], "exact", False):     # as few colors as blocks of the game, or it looks blurred beside them
        still = (out[..., 3] > 0) & (out[..., 4:].max(-1) == 0)
        out[..., :3] = few(np.clip(out[..., :3], 0, 255), TILE_COLORS, still)
    out = np.round(np.clip(out, 0, 255)).astype(np.uint8)
    out[out[..., 3] < 26] = 0                          # below the game's cutout limit nothing is drawn
    if box.edge:                                       # with smaller texels along an edge that runs askew, or it has teeth
        fine = CUT if max(width, height) * CUT <= 1024 else 1
        gone = _beyond(box.edge, width * fine, height * fine)
        rough = gone.reshape(height, fine, width, fine).any((1, 3))
        if (rough == gone.reshape(height, fine, width, fine).all((1, 3))).all():
            out[rough] = 0
        else:
            out = out.repeat(fine, 0).repeat(fine, 1)
            out[gone] = 0
    return out


def _beyond(edge, width: int, height: int) -> np.ndarray:
    """(height, width): the texels of a side that lie outside its edge."""
    u, v = np.meshgrid((np.arange(width) + 0.5) / width, (np.arange(height) + 0.5) / height)
    points = np.array(edge)
    side = [(q[0] - p[0]) * (v - p[1]) - (q[1] - p[1]) * (u - p[0]) for p, q in zip(np.roll(points, 1, 0), points)]
    return ~(np.all([s >= -1e-9 for s in side], axis=0) | np.all([s <= 1e-9 for s in side], axis=0))


def _hidden(bone, solid: dict[int, bool]) -> set[tuple[int, str]]:
    """Faces that always sit inside another solid box of the same bone."""
    def space(b):
        return (b.rotation, b.pivot) if b.rotation else None
    spans = [(id(b), space(b), [(o - b.inflate, o + s + b.inflate) for o, s in zip(b.origin, b.size)]) for b in bone.cubes]
    out: set = set()
    low_, high_ = (np.array([[end[k] for end in span] for *_, span in spans]) for k in (0, 1))
    full = np.array([solid[i] for i, *_ in spans])
    for box, low, high in zip(bone.cubes, low_, high_):
        near = [spans[i] for i in np.flatnonzero(full & (low_ <= high + 1e-3).all(1) & (high_ >= low - 1e-3).all(1))]      # one that hides a face touches the box
        if len(near) < 2 and (not near or near[0][0] == id(box)):
            continue
        for face in box.faces:
            corners = np.array(face_corners(box.origin, box.size, box.inflate, face))
            corners = np.vstack([corners, corners[1] + corners[2] - corners[0]])
            low, high = corners.min(0), corners.max(0)
            axis = next(a for a in range(3) if NORMALS[face][a])
            for other, place, span in near:
                if other == id(box) or place != space(box):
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


def _unique(arts, flips) -> tuple[list[np.ndarray], list[tuple[int, bool]]]:
    """Equal pictures, also when mirrored, get one place in the texture: the different ones, and for every picture (which one, mirrored)."""
    areas: list[np.ndarray] = []
    index: dict[tuple, tuple[int, bool]] = {}
    spots = []
    for art, flip in zip(arts, flips):
        key = (art.shape, art.tobytes())
        if key not in index:
            index[key] = (len(areas), False)
            index.setdefault((art.shape, art[:, ::-1].tobytes()), (len(areas), True))
            areas.append(art)
        area, mirrored = index[key]
        spots.append((area, mirrored != flip))
    return areas, spots


def _shaded(arts, groups, fields) -> list[np.ndarray]:
    """The pictures with light on them. Those of one group (number, mirrored) share a picture, and get the average."""
    total: dict = {}
    for (group, flip), field in zip(groups, fields):
        total.setdefault(group, []).append(field[:, ::-1] if flip else field)
    done: dict = {}
    for (group, _), art in zip(groups, arts):
        if group not in done:
            done[group] = shade.apply(art, sum(total[group]) / len(total[group]))
    return [done[group] for group, _ in groups]


def bake(name: str, detail: ir.Detail, density: float, bones, clips: dict[str, ir.Clip], strength: float = 0.0, moments=(), tile: int = 0, marked=UNKNOWN, known=None) -> ir.Model:
    """bones: builder bones (see builder.py), parents first. strength: of the light and shadow painted over it, see shade.py. moments: (clip or None for rest, seconds) to work that
    out at, and take the average of; without them it is that of rest. marked, known: the mark of these bones and what it calls them, see kept.py."""
    parts = shade.ranges(bones, turned=False)
    painted: dict[tuple[int, str], np.ndarray] = {}    # (box, face) -> texels
    shared: dict[tuple, np.ndarray] = {}
    for bone in bones:
        texels, solids = bone.density or density, Solids([bone])
        for k, box in enumerate(bone.cubes):
            if box.mirror_of is not None:
                continue
            beside = Beside(box.soft, solids.beside(k))
            for face in box.faces:
                w, h = FACE_SIZE[face]([s + 2 * box.inflate for s in box.size])
                if w <= 0 or h <= 0:
                    continue
                tw, th = getattr(box.faces[face], "texels", None) or (max(1, math.ceil(v * texels - 1e-6)) for v in (w, h))      # a piece of a texture from a file stays as it is
                key = (box.share, face, tw, th, repr(box.edge))
                if box.share is None or key not in shared:
                    shared[key] = _paint(name, bone, box, face, tw, th, texels, parts.get(bone.name), strength > 0, beside, tile)
                painted[id(box), face] = shared[key]

    # Which texels does every face of the final model use, and from which side?
    uses: list[tuple[object, str, np.ndarray, bool]] = []
    owners, blocks = [], set()                         # the bone of every use, and the boxes that keep light away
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
            whole = all((a[..., 3] == 255).all() for a in arts)
            solid[id(box)] = len(arts) == 6 and whole
            if arts and whole and min(box.size) / 2 + box.inflate >= THIN:
                blocks.add(id(box))
        gone = _hidden(bone, solid)
        shown = [u for k, u in mine.items() if k not in gone and u[2][..., 3].any()]
        uses += shown
        owners += [bone] * len(shown)
    if not uses:
        raise McfaError(f"model {name!r}", "it has no visible faces", "add at least one bone with a box")

    arts = [art for _, _, art, _ in uses]
    areas, spots = _unique(arts, [flip for *_, flip in uses])
    places, width, height = _pack([(a.shape[1], a.shape[0]) for a in areas])
    if strength:
        lights = [(b, box, face, *art.shape[:2], b.density or density) for b, (box, face, art, _) in zip(owners, uses)]
        # Another color does not change the light, and this takes the longest
        every = [kept("light", (marked, lights, sorted((known or {}).get(i, "") for i in blocks), strength, clip and (clips[clip].length, clips[clip].loop, clips[clip].tracks), t),
                      lambda: shade.light(bones, lights, blocks, strength, clip and shade.moment(bones, clips[clip], t)), known) for clip, t in moments or [(None, 0.0)]]
        fields = [sum(f) / len(every) for f in zip(*every)]
        # Faces that are only equal by chance get light of their own, when the texture stays as large as it is
        groups: dict = {}
        own = [(groups.setdefault(id(art), len(groups)), flip) for _, _, art, flip in uses]
        lit = _shaded(arts, own, fields)
        split, there = _unique(lit, [flip for *_, flip in uses])
        placed = _pack([(a.shape[1], a.shape[0]) for a in split])
        if placed[1] * placed[2] <= width * height:
            areas, spots, (places, width, height) = split, there, placed
        else:
            lit = _shaded(arts, spots, fields)
            areas = [lit[next(i for i, (k, _) in enumerate(spots) if k == n)] for n in range(len(areas))]
    sheet = np.zeros((height, width, 7), np.uint8)
    for art, (x, y) in zip(areas, places):
        sheet[y:y + art.shape[0], x:x + art.shape[1]] = art
    uvs: dict[int, dict] = {}
    for (box, face, art, _), (area, flip) in zip(uses, spots):
        (x, y), (h, w) = places[area], art.shape[:2]
        uvs.setdefault(id(box), {})[face] = (x + w, y, -w, h) if flip else (x, y, w, h)
    out = [ir.Bone(b.name, b.pivot, b.parent.name if b.parent else None, b.rotation,
                   [ir.Cube(c.origin, c.size, uvs[id(c)], c.inflate, c.rotation, c.pivot, c.edge) for c in b.cubes if id(c) in uvs],
                   dict(b.locators), b.light, b.foot, b.visible_when, list(b.others), dict(b.looks)) for b in bones]
    glow = sheet[..., 4:].copy()
    return ir.Model(name, detail, out, clips, sheet[..., :4].copy(), glow if glow.any() else None)
