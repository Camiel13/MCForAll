"""An item in its real shape: the model of its picture as boxes in a hand, on a head, and the skin of what somebody wears."""
import math

import numpy as np

from ..model import ir
from ..model.geometry import FACES, face_corners
from ..model.pose import around, bone_matrices, rotation_matrix
from .geometry import number, numbers

FLIP = np.diag([-1.0, 1.0, 1.0])           # our files are mirrored in X compared to the world
ROOM = 23.5                                # a box of an item may lie this far from the middle
SHINES = 64          # a texel that gives this much light, of 255, is as bright at night as by day
# How the game itself holds a flat item: turned, moved, and how large. A tool, then something else
TOOL = {"thirdperson": ((0, -90, 55), (0, 4, 0.5), 0.85), "firstperson": ((0, -90, 25), (1.13, 3.2, 1.13), 0.68)}
SMALL = {"thirdperson": ((0, 0, 0), (0, 3, 1), 0.55), "firstperson": ((0, -90, 25), (1.13, 3.2, 1.13), 0.68)}
NEAR = 0.52                                # before the own eyes a thing is so much smaller, or it fills the screen
INWARD = -3.2                              # pixels
GRIP = 0.16                                # where a hand holds a tool, as a share of its length from below


def turned(x, y, z) -> np.ndarray:
    """What the game makes of three angles of an item: around X, then Y, then Z, each on the axes that the ones before left."""
    a, b, c = map(math.radians, (x, y, z))
    rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return rx @ ry @ rz


def angles(m: np.ndarray) -> tuple[float, float, float]:
    """The reverse of `turned`."""
    y = math.asin(max(-1.0, min(1.0, m[0, 2])))
    if abs(m[0, 2]) > 0.99999:
        return math.degrees(math.atan2(m[2, 1], m[1, 1])), math.degrees(y), 0.0
    return math.degrees(math.atan2(-m[1, 2], m[2, 2])), math.degrees(y), math.degrees(math.atan2(-m[0, 1], m[0, 0]))


def _box_angles(m: np.ndarray) -> tuple[float, float, float]:
    """A turn of a box in an item: here the game goes around Z of the result last."""
    y = math.asin(max(-1.0, min(1.0, -m[2, 0])))
    if abs(m[2, 0]) > 0.99999:
        return 0.0, math.degrees(y), math.degrees(math.atan2(-m[0, 1], m[1, 1]))
    return math.degrees(math.atan2(m[2, 1], m[2, 2])), math.degrees(y), math.degrees(math.atan2(m[1, 0], m[0, 0]))


def _boxes(model: ir.Model, flags=()):
    """(cube, middle, turn) of every box as it stands in the world, with X as in the world."""
    poses = bone_matrices(model)
    for bone in model.bones:
        if bone.visible_when and (bone.visible_when.lstrip("!") in flags) == bone.visible_when.startswith("!"):
            continue
        for cube in bone.cubes:
            m = poses[bone.name] @ (around(cube.pivot, rotation_matrix(*cube.rotation)) if cube.rotation else np.eye(4))
            middle = np.array([o + s / 2 for o, s in zip(cube.origin, cube.size)] + [1.0])
            yield cube, FLIP @ (m @ middle)[:3], FLIP @ m[:3, :3] @ FLIP


def _rotation(turn: np.ndarray, middle, since) -> "dict | None | bool":
    """How an item writes the turn of a box: None without one, False when this version of the game cannot do it."""
    x, y, z = (round(v, 3) + 0.0 for v in _box_angles(turn))
    if max(map(abs, (x, y, z))) < 0.01:
        return None
    out = {"origin": numbers(middle)}
    ways = [(k, v) for k, v in zip("xyz", (x, y, z)) if abs(v) >= 0.01]
    if since("1.21.11"):
        return out | ({"axis": ways[0][0], "angle": number(ways[0][1])} if len(ways) == 1 and abs(ways[0][1]) <= 45 else {"x": number(x), "y": number(y), "z": number(z)})
    if len(ways) > 1 or abs(ways[0][1]) > 45 or not since("1.21.6") and abs(ways[0][1]) not in (22.5, 45.0):
        return False
    return out | {"axis": ways[0][0], "angle": number(ways[0][1])}


def ends(model: ir.Model) -> tuple[np.ndarray, np.ndarray]:
    """The lowest and highest place of everything that is seen, in pixels, with X as in the world."""
    points = []
    for cube, middle, turn in _boxes(model):
        half = np.array(cube.size) / 2 + cube.inflate
        points += [middle + turn @ (half * (sx, sy, sz)) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    return np.min(points, 0), np.max(points, 0)


def sheet(model: ir.Model) -> np.ndarray:
    """The texture with its light in it, for items and blocks."""
    out = model.texture.copy()
    if model.glow is not None:
        out[..., :3] = np.round(in_hue(out[..., :3].astype(float) + model.glow))
    return out


def in_hue(color: np.ndarray) -> np.ndarray:
    """Colors that may be brighter than a screen can show: a little whiter in the same hue. Cut off per channel, orange would jump to yellow."""
    over = 255 / np.maximum(color.max(-1, keepdims=True), 255)
    return color * over + (255 - color * over) * (1 - over) / 2


def shining(model: ir.Model) -> np.ndarray:
    """Only the texels of `sheet` that give light, for a second layer that is as bright at night as by day."""
    out = sheet(model)
    out[..., 3] = np.where(model.glow.max(-1) >= SHINES, out[..., 3], 0)
    return out


def shape(model: ir.Model, texture: str, tool: bool, held: float, on_head: bool, since) -> "dict | None":
    """The model as an item of Java: boxes, and how a hand and a head hold it. None when this version of the game cannot turn a box as the model does.
    held: how long its longest side is in a hand, in pixels."""
    low, high = ends(model)
    middle, long = (low + high) / 2, float((high - low).max())
    boxes = list(_boxes(model))
    far = max(float(np.abs(np.abs(at - middle) + np.array(c.size) / 2 + c.inflate).max()) for c, at, _ in boxes)
    fit = min(ROOM / far, 32 / long)
    elements = _elements(model, middle, fit, (8, 8, 8), since)
    return elements and {"textures": _textures(texture, elements), "elements": elements, "display": _display(tool, held / long / fit, (low, middle, high), fit, on_head)}


def block(model: ir.Model, texture: str, since) -> dict:
    """The model as a block of Java, where it stands. A box that this version of the game cannot turn stays straight."""
    elements = _elements(model, np.zeros(3), 1.0, (8, 0, 8), since, True)
    return {"parent": "minecraft:block/block", "textures": _textures(texture, elements), "elements": elements}


def _textures(texture: str, elements) -> dict:
    two = any(f["texture"] == "#glow" for e in elements for f in e["faces"].values())
    return {"all": texture, "particle": texture, **({"glow": f"{texture}_glow"} if two else {})}


def _elements(model: ir.Model, middle, fit: float, to, since, as_block: bool = False) -> "list | None":
    height, width = model.texture.shape[:2]
    elements = []
    for cube, at, turn in _boxes(model):
        at, half = (at - middle) * fit + to, (np.array(cube.size) / 2 + cube.inflate) * fit
        quarters = next((k for k in (1, 2, 3) if np.abs(turn - turned(0, -90 * k, 0)).max() < 1e-6), 0)          # the game writes those with other faces, not with a turn
        half = np.abs(turn) @ half if quarters else half
        rotation = None if quarters else _rotation(turn, at, since)
        if rotation is False:
            if not as_block:
                return None
            rotation = None
        faces, light = {}, {}
        for face in FACES:
            if face not in cube.uv:
                continue
            u, v, w, h = cube.uv[face]
            uv = [u, v, u + w, v + h] if face not in ("up", "down") else [u + w, v + h, u, v]
            faces[_around(face, quarters)] = {"uv": [number(n * 16 / side) for n, side in zip(uv, (width, height) * 2)], "texture": "#all",
                                              **({"rotation": (90 * quarters if face == "up" else 360 - 90 * quarters) % 360} if quarters and face in ("up", "down") else {})}
            if model.glow is not None:
                x0, x1, y0, y1 = min(u, u + w), max(u, u + w), min(v, v + h), max(v, v + h)
                light[_around(face, quarters)] = float((model.glow[math.floor(y0):math.ceil(y1), math.floor(x0):math.ceil(x1)].max(-1) >= SHINES).mean())
        if as_block and not rotation:                      # a side that lies against the next block is not drawn when that hides it
            for face, side in {"west": at[0] - half[0], "down": at[1] - half[1], "north": at[2] - half[2], "east": 16 - at[0] - half[0], "up": 16 - at[1] - half[1], "south": 16 - at[2] - half[2]}.items():
                if face in faces and abs(side) < 0.01:
                    faces[face]["cullface"] = face
        element = {"from": numbers(at - half), "to": numbers(at + half), "faces": faces}
        if rotation:
            element["rotation"] = rotation
        if as_block and min(cube.size) < 0.05:             # a leaf has no dark side
            element["shade"] = False
        elements.append(element)
        if not since("1.21.2") or not any(light.values()):  # an older game cannot do this
            continue
        if min(light.values()) > 0.9:
            element["light_emission"] = 15
        else:                                              # the parts that shine once more, over the rest, as the grass on the side of a block of grass
            elements.append(element | {"faces": {f: faces[f] | {"texture": "#glow"} for f, much in light.items() if much}, "light_emission": 15, "shade": False})
    return elements


def _around(face: str, quarters: int) -> str:
    """Which side a side is after so many quarters to the right."""
    ways = ("north", "east", "south", "west")
    return ways[(ways.index(face) + quarters) % 4] if face in ways else face


def straightened(model: ir.Model, since) -> int:
    """How many boxes of a block this version cannot turn as they are in the model."""
    return sum(_rotation(turn, at, since) is False for _, at, turn in _boxes(model) if not any(np.abs(turn - turned(0, 90 * k, 0)).max() < 1e-6 for k in (1, 2, 3)))


def _display(tool: bool, size: float, ends_, fit: float, on_head: bool) -> dict:
    low, middle, high = ends_
    grip = (np.array([middle[0], low[1] + GRIP * (high[1] - low[1]), middle[2]]) - middle) * fit if tool else np.array([0, (low[1] - middle[1]) * fit * 0.8, 0])
    out = {}
    for view, (angle, move, scale) in (TOOL if tool else SMALL).items():
        real = size * (NEAR if view == "firstperson" else 1)
        for hand, side in (("righthand", 1), ("lefthand", -1)):
            if tool:                       # its top where the top of a flat tool is, its front where the edge of a flat axe is
                turn = turned(*angle) @ turned(0, 0, -45) @ turned(0, 90, 0)
                at = np.array(move) + turned(*angle) @ (np.array([-4.5, -4.5, 0]) * scale) - turn @ (grip * real)
            else:
                turn = turned(0, 180, 0) if view == "thirdperson" else turned(0, 200, 0)
                at = np.array([0, 1.5, 0.5]) - turn @ (grip * real) if view == "thirdperson" else np.array(move)
            if view == "firstperson":      # a shape is wider than a picture seen from its edge, so it comes a little inward
                at = at + (INWARD, 0, 0)
            x, y, z = angles(turn)
            out[f"{view}_{hand}"] = _placed((x, y * side, z * side), (at[0], at[1], at[2]), real)
    out["ground"] = _placed((0, 0, 0), (0, 3, 0), min(size, 0.5))
    out["gui"] = _placed((15, 155, 0), (0, 0, 0), 14 / float((high - low).max()) / fit)
    out["fixed"] = _placed((0, 0, 0), (0, 0, 0), 14 / float((high - low).max()) / fit)
    if on_head:                            # (0, 0, 0) of the model is the middle of the neck; the game puts an item in the middle of the head and at 0.625
        out["head"] = _placed((0, 0, 0), (middle - (0, 4, 0)) / 0.625, 1 / fit / 0.625)
    return out


def _placed(rotation, translation, scale) -> dict:
    return {"rotation": numbers(np.round(rotation, 2)), "translation": numbers(np.clip(np.round(translation, 3), -80, 80)), "scale": [number(min(4.0, scale))] * 3}


# ---- what somebody wears ----

# Per part of a body: where its boxes are in the skin of the game, and how large. (u, v), (width, height, depth)
PLACES = {"head": ((0, 0), (8, 8, 8)), "body": ((16, 16), (8, 12, 4)), "arm": ((40, 16), (4, 12, 4)), "leg": ((0, 16), (4, 12, 4))}


def skin(parts: dict, density: int) -> np.ndarray:
    """(32 * density, 64 * density, 4): pictures of the sides of parts of a body, at the places where the game looks for them.
    parts: {part: (pixels below its top, {face: picture})}"""
    out = np.zeros((32 * density, 64 * density, 4), np.uint8)
    for part, (below, faces) in parts.items():
        (u, v), (w, h, d) = PLACES[part]
        at = {"up": (u + d, v), "down": (u + d + w, v), "east": (u, v + d), "north": (u + d, v + d), "west": (u + d + w, v + d), "south": (u + 2 * d + w, v + d)}
        for face, art in faces.items():
            x, y = (n * density for n in at[face])
            y += below * density if face not in ("up", "down") else 0
            out[y:y + art.shape[0], x:x + art.shape[1]] = art[::-1] if face == "down" else art
    return out


__all__ = ["PLACES", "angles", "block", "ends", "face_corners", "shape", "sheet", "skin", "turned"]
