"""The authoring side of a model: bones, boxes, locators and clips."""
import math
import re
from dataclasses import dataclass

import numpy as np

from ..anim.clip import ClipBuilder
from ..errors import McfaError
from ..kept import kept, mark
from . import ir, mat
from .bake import MIRROR, bake
from .geometry import OF_BODY
from .planes import apart
from .pose import euler, rotation_matrix
from .solid import Sides


def vec(value, where: str) -> tuple[float, float, float]:
    try:
        x, y, z = (round(float(v), 4) + 0.0 for v in value)
    except (TypeError, ValueError):
        raise McfaError(where, f"expected three numbers, got {value!r}", "write it as (x, y, z)") from None
    return x, y, z


def flip(v, turn: bool = False):
    """The same place, or the same turn, on the other side of the body."""
    if v is None:
        return None
    return (v[0], -v[1] + 0.0, -v[2] + 0.0) if turn else (-v[0] + 0.0, v[1], v[2])


def swap_side(name: str) -> str:
    """left_leg <-> right_leg."""
    return name.replace("left", "\0").replace("right", "left").replace("\0", "right")


def aim(direction, axis: str) -> tuple[float, float, float]:
    """Rotation that turns an axis of a box towards a direction: "z" its front (-Z), "y" its top (+Y), "x" its +X side."""
    n = math.sqrt(sum(v * v for v in direction))
    x, y, z = (v / n for v in direction)
    if axis == "z":
        return -math.degrees(math.asin(y)), math.degrees(math.atan2(-x, -z)), 0.0
    if axis == "y":
        return -math.degrees(math.asin(z)), 0.0, -math.degrees(math.atan2(-x, y))
    return 0.0, -math.degrees(math.asin(z)), -math.degrees(math.atan2(y, x))


@dataclass(eq=False)
class Box:
    origin: tuple
    size: tuple
    faces: dict
    inflate: float
    rotation: tuple | None
    pivot: tuple | None
    share: str | None = None
    mirror_of: "Box | None" = None
    soft: bool = False                                 # part of a rounded shape: its edges are steps of a curve
    way: str | None = None                             # "x", "y" or "z": how the whole shape runs that this box is a piece of, for wood grain
    run: "tuple | None" = None                         # for a piece of a horn: how far along it its low and its high end are along `way`, in pixels, and how long all of it is
    edge: "tuple | None" = None                        # for a box of which one side is there, as skin: the corners of what is left of that side, as (part of its width, part of its height)


class Bone:
    """Part of the skeleton. Boxes and child bones turn with it around its pivot."""

    def __init__(self, model: "Model", name: str, pivot, parent: "Bone | None", rotation, density=None, light=None, foot=False,
                 visible_when=None):
        self.model, self.name, self.parent = model, name, parent
        self.pivot = vec(pivot, f"bone {name!r} pivot")
        self.rotation = vec(rotation, f"bone {name!r} rotation")
        self.density = density if density is not None else (parent.density if parent else None)
        self.light = light if light is not None else (parent.light if parent else None)
        self.foot = foot
        self.visible_when = visible_when if visible_when is not None else (parent.visible_when if parent else None)
        self.cubes: list[Box] = []
        self.lofts: list[slice] = []                  # which of them are one shape in slices, from shape.loft
        self.waist: tuple | None = None               # how the last of those runs, for a belt around it: see shape.trim
        self.locators: dict[str, tuple] = {}
        self.looks: dict[str, tuple] = {}
        self.others: list[str] = []                    # bones that it may go through, see touches

    def bone(self, name: str, pivot, rotation=(0, 0, 0), density: "float | None" = None, light: "str | None" = None,
             foot: bool = False, visible_when: "str | None" = None) -> "Bone":
        """Add a child bone. Pivots are model coordinates, not relative to the parent. More in Model.bone."""
        return self.model.bone(name, pivot, rotation, self, density, light, foot, visible_when)

    def box(self, size, material, center=None, inflate: float = 0.0, rotation=None, pivot=None, share: "str | None" = None) -> "Bone":
        """Add a box of size (x, y, z) pixels, or one number for a cube, around `center` (default: the pivot of the bone).

        material: a color or a material for all faces, or {"front": ..., "up": ...} per face: front, back, left, right, up and down as
        the model itself has them (its left is +X); "*" is every other face, and without it those stay open.
        rotation: own rotation in degrees around `pivot` (default: the center of the box).
        share: boxes of the same size with the same share name use one piece of texture.
        """
        where = f"box on bone {self.name!r}"
        size, center = vec((size,) * 3 if isinstance(size, (int, float)) else size, where + " size"), vec(center if center is not None else self.pivot, where + " center")
        if not isinstance(material, dict):
            material = {"*": material}
        material = {OF_BODY.get(f, f): m for f, m in material.items()}
        if "*" in material:
            material = {**dict.fromkeys(ir.FACES, material["*"]), **{f: m for f, m in material.items() if f != "*"}}
        plain = {m: mat.color(m, grain=0.08) for m in dict.fromkeys(material.values()) if isinstance(m, str)}
        material = {f: plain.get(m, m) if isinstance(m, str) else m for f, m in material.items()}
        for face, m in material.items():
            if face not in ir.FACES:
                raise McfaError(where, f"unknown face {face!r}", "use front, back, left, right, up and down, and \"*\" for all others")
            if not callable(m):
                raise McfaError(where, f"material of the {face} face is not a material: {m!r}", 'for example "#88aa66" or mat.fur("#8a6")')
        if rotation is not None:
            rotation, pivot = vec(rotation, where + " rotation"), vec(pivot if pivot is not None else center, where + " pivot")
        origin = tuple(round(c - s / 2, 4) for c, s in zip(center, size))
        faces = {f: material[f] for f in ir.FACES if f in material}
        self.cubes.append(Box(origin, size, faces, float(inflate), rotation, pivot if rotation is not None else None, share))
        return self

    def beam(self, start, end, thickness, material, axis: str = "z", extend=0.0, inflate: float = 0.0,
             share: "str | None" = None) -> "Bone":
        """Add a box that runs from one point to another: necks, legs, horns, fingers.

        thickness: size across, one number or (first, second). axis: which side of the box lies along the line, so you know where its
        faces are: "z" front/back (thickness is width, height), "y" top/bottom (width, depth), "x" sides (height, depth).
        extend: pixels that it sticks out at both ends, or (at the start, at the end).
        """
        where = f"beam on bone {self.name!r}"
        a, b = vec(start, where + " start"), vec(end, where + " end")
        if math.dist(a, b) < 1e-3:
            raise McfaError(where, "start and end are the same point", "give it a length")
        if axis not in ("x", "y", "z"):
            raise McfaError(where, f"unknown axis {axis!r}", 'use "x", "y" or "z"')
        size, center, turn = along(a, b, (thickness,) * 2 if isinstance(thickness, (int, float)) else thickness, axis, extend)
        self.box(size, material, center, inflate, turn, share=share)
        self.cubes[-1].way = axis
        return self

    def joint(self, size, material, at=None, rotation=None) -> "Bone":
        """Add a rounded block around the pivot, so that a knee, an elbow or a neck shows a curve where two beams meet.

        size: pixels across, a number or (x, y, z); a little more than the beams makes a knob. at: another place than the
        pivot. rotation: as in box. Three boxes; `lite` gets one that is a little smaller.
        """
        return rounded(self, (size,) * 3 if isinstance(size, (int, float)) else size, material, at, rotation)

    def locator(self, name: str, at, looks=None) -> "Bone":
        """Mark a point that moves with this bone, for seats and effects. looks: the way that an effect goes from here: "forward" (default), "back", "up", "down", "left" or "right" as the
        model itself has them, or (x, y, z). An exhaust looks "back", a chimney "up"; it turns along with the bone. Smoke, steam and fire that something always carries go up when this says nothing."""
        where = f"locator {name!r}"
        self.locators[name] = vec(at, where)
        self.looks.pop(name, None)
        if looks is not None:
            if isinstance(looks, str) and looks not in LOOKS:
                raise McfaError(where, f"looks={looks!r} is not known", f"use {', '.join(LOOKS)}, or (x, y, z)")
            way = vec(LOOKS.get(looks) if isinstance(looks, str) else looks, where + " looks")
            if math.hypot(*way) < 1e-6:
                raise McfaError(where, "looks=(0, 0, 0) is no way", 'use "up", or (0, 1, -1) for a slant')
            self.looks[name] = tuple(round(v / math.hypot(*way), 5) + 0.0 for v in way)
        return self

    def touches(self, *bones) -> "Bone":
        """Say that this bone, and everything that hangs on it, goes through these other bones on purpose: a hand in a pocket, a
        sword in its sheath. `mcfa check` is then silent about it. bones: bones or their names."""
        self.others += [n for b in bones if (n := getattr(b, "name", b)) not in self.others]
        return self


def along(a, b, thickness, axis: str, extend=0.0):
    """(size, center, rotation or None) of a box that runs from point a to point b. See Bone.beam."""
    length, d = math.dist(a, b), [q - p for p, q in zip(a, b)]
    before, after = extend if isinstance(extend, (tuple, list)) else (extend, extend)
    center = [(p + q) / 2 + v / length * (after - before) / 2 for p, q, v in zip(a, b, d)]
    # The box keeps its own top up: take the line in the direction that its axis normally looks
    if (axis == "y" and d[1] < 0) or (axis == "x" and d[0] < 0) or (axis == "z" and d[2] > 0):
        d = [-v for v in d]
    long, (t0, t1) = length + before + after, thickness
    size = {"z": (t0, t1, long), "y": (t0, long, t1), "x": (long, t0, t1)}[axis]
    turn = tuple(round(v, 3) + 0.0 for v in aim(d, axis))
    return size, tuple(float(v) for v in center), turn if any(turn) else None


ROUND = 0.16       # part of the smallest side that a rounded block loses at every edge
BARREL = 0.27      # the same for one that is round around an axis: nearly an octagon


def settle(bone: Bone, size, material, center=None, rotation=None) -> Bone:
    """Add a box whose sides lie in no plane of a box that is already there: each side that would, moves in by a hair."""
    size, center = vec(size, f"box on bone {bone.name!r}"), vec(bone.pivot if center is None else center, f"box on bone {bone.name!r}")
    model = bone.model
    model._sides.update(model._bones)
    turn, half = rotation_matrix(*rotation) if rotation is not None else np.eye(3), np.array(size) / 2
    for _ in range(20):
        axes = model._sides.shared(np.array(center), turn, half)
        if not axes or half[axes].min() < 0.1:
            break
        half[axes] -= 0.03
    return bone.box(tuple(float(v) for v in half * 2), material, center, rotation=rotation)


def rounded(bone: Bone, size, material, center=None, rotation=None, axis: "str | None" = None, cut: "float | None" = None) -> Bone:
    """A block with slanting edges. axis: only those along this axis, such as for a wheel. cut: pixels off every edge; a little one stays sharp. One smaller box on `lite`."""
    size = vec((size,) * 3 if isinstance(size, (int, float)) else size, f"rounded block on bone {bone.name!r}")
    if axis not in (None, "x", "y", "z"):
        raise McfaError(f"rounded block on bone {bone.name!r}", f"unknown axis {axis!r}", 'use "x", "y" or "z", or leave it out to round every edge')
    around, detail = [k for k in range(3) if "xyz"[k] != axis], bone.model.detail
    asked = cut is not None
    cut = cut if asked else (BARREL if axis else ROUND) * min(size[k] for k in around)
    long = "xyz".index(axis) if axis else max(range(3), key=lambda k: (size[k], -k))
    if detail == ir.Detail.LITE and cut > 0:
        return settle(bone, [v - (0.6 * cut if k in around else 0) for k, v in enumerate(size)], material, center, rotation)
    if cut < (0.1 if asked else detail.pick(9, 0.4, 0.25) if axis else detail.pick(9, FINE, FINE * 0.7)):       # a ledge of half a pixel is no round edge, only a rough one
        return settle(bone, size, material, center, rotation)
    first, turn = len(bone.cubes), rotation_matrix(*rotation) if rotation is not None else np.eye(3)
    middle = np.array(vec(bone.pivot if center is None else center, f"rounded block on bone {bone.name!r}"))
    every = axis is None and cut >= detail.pick(9, 1.0, 0.6)
    off = {}                                           # around every axis: pixels off along both others
    for k in range(3) if every else [long]:
        i, j = (m for m in range(3) if m != k)
        off[k] = bevel(size[i], size[j], cut)
    for k in range(3) if every else [m for m in range(3) if m != long]:              # as far as it goes along one axis, and within the slanting sides along the others
        settle(bone, [v if j == k else v - 2 * _off(off, k, j) for j, v in enumerate(size)], material, tuple(middle), rotation)
    for k, (one, two) in off.items():
        i, j = (m for m in range(3) if m != k)
        for box, at, tilt in slants(size[i], size[j], one, two):
            extent, frame = [0.0] * 3, np.zeros((3, 3))
            extent[k] = size[k] - 1.8 * max(_off(off, i, k), _off(off, j, k))
            extent[i], extent[j] = box
            frame[k, k] = 1
            frame[[i, j], i], frame[[i, j], j] = (math.cos(tilt), math.sin(tilt)), (-math.sin(tilt), math.cos(tilt))
            shift = np.zeros(3)
            shift[[i, j]] = at
            if np.linalg.det(frame) < 0:
                frame[:, k] *= -1
            angles = tuple(float(np.round(v, 3)) + 0.0 for v in euler(turn @ frame))
            settle(bone, extent, material, tuple(middle + turn @ shift), angles)
    if every:                                          # and where three slanting sides meet
        from .taper import corner
        half = np.array(size) / 2
        for way in np.array(np.meshgrid((1, -1), (1, -1), (1, -1))).T.reshape(-1, 3):
            points = [way * [half[j] - (0 if j == k else _off(off, k, j)) for j in range(3)] for k in range(3)]
            corner(bone, material, [middle + turn @ p for p in points], turn @ way)
    for box in bone.cubes[first:]:
        box.soft, box.way = True, "xyz"[long]
    return bone


def _off(off: dict, k: int, j: int) -> float:
    """How much the box that is whole along k gives away along j."""
    third = 3 - k - j
    return off[third][0 if j < k else 1] if third in off else 0.0


FINE = 0.8         # pixels off an edge from which it is worth to make it round


def bevel(one: float, two: float, cut: float) -> tuple[float, float]:
    """How much to take off along both sides of a corner, so that one box through the middle makes the slanting side of this corner and of the one across."""
    small, large = min(one, two), max(one, two)
    cut = min(cut, small * 0.3)
    if large > 2 * small:
        return cut, cut
    other = (large - math.sqrt(max(0.0, large * large - 4 * cut * (small - cut)))) / 2
    return (cut, other) if one <= two else (other, cut)


def slants(one: float, two: float, a: float, b: float) -> list:
    """The turned boxes that make the four slanting sides of a block: [((size, size), middle, radians), ...]."""
    x, y, broad = (one - a) / 2, (two - b) / 2, math.hypot(a, b)
    if abs(math.atan2(y, x) - math.atan2(a, b)) < 0.02:          # straight through the middle: two boxes for four corners
        return [((2 * math.hypot(x, y), broad), (0.0, 0.0), sign * math.atan2(y, x)) for sign in (1, -1)]
    deep, way = min(broad, 0.8 * min(one, two) / 2), math.atan2(a, b)
    return [((deep, broad), (p * (x - math.cos(way) * deep / 2), q * (y - math.sin(way) * deep / 2)), p * q * way) for p in (1, -1) for q in (1, -1)]


LOOKS = {"forward": (0, 0, -1), "back": (0, 0, 1), "up": (0, 1, 0), "down": (0, -1, 0), "left": (1, 0, 0), "right": (-1, 0, 0)}
RESERVED_FLAGS = ("base", "action", "seq", "pose", "turn_x", "turn_y", "turn_z", "variant", "size")     # Bedrock properties that carry clips and turns


class Model:
    """A model made of bones with boxes, plus its animation clips.

    Units are pixels (16 = one block), +Y is up, the model looks towards -Z and its own right hand is at -X.
    `model.detail` tells which detail level is being built, so a model can add boxes on higher levels:
    `model.detail.pick(lite, standard, epic)`. density: texels per pixel, default 1, 2 or 4 by detail level.
    shade: strength of the light and shadow that is painted over all materials, 0 (none) to 2: darker in corners and at joints,
    lighter on upper edges, and a slow change over every part. It costs no texture, and looks the same on Bedrock.
    """

    def __init__(self, name: str, detail: "ir.Detail | None" = None, density: "float | None" = None, shade: float = 1.0):
        from ..project import active_detail
        self.name = name
        self.detail = detail if detail is not None else active_detail()
        self.density = density if density is not None else self.detail.density
        self.tile = 0                                  # 16 for what blocks are made of: patterns go on in the next one
        if not isinstance(shade, (int, float)) or not 0 <= shade <= 2:
            raise McfaError(f"model {name!r}", f"shade {shade!r} is not possible", "use 0 (none) to 2 (strong); 1 is the default")
        self.shade = float(shade)
        self._bones: list[Bone] = []
        self._sides = Sides()
        self._clips: list[ClipBuilder] = []
        self._poses: dict = {}
        self._light: list = []
        self._wings: list = []                         # what rig.wing and rig.feathered made
        self._chains: list = []                        # what rig.chain made
        self._told: list = []                          # what could not come along from a file
        self._paced = False                            # the speed of walking clips follows from the feet
        self._marked = None                            # its skeleton, while it is baked
        self._grid = False                             # blocks of the world, that never overlap: no planes to pull apart

    @staticmethod
    def from_file(path, texture=None, glow=None, animations=None, feet=(), without=(), shade: float = 0.0, name: "str | None" = None) -> "Model":
        """A model that was made in Blockbench: its bones, boxes, texture, locators and clips. It is a Model as any other: add bones, boxes, effects and clips to it, and use it for creatures, scenery, items and blocks.

        path: a project (.bbmodel), or geometry of Bedrock or GeckoLib (.geo.json) with its texture and .animation.json beside it under the same name. texture: another .png with the same layout, or the name of a texture that
        is in the project; so one model becomes several with `variants=`. glow: a .png as large as the texture with the pixels that give light. animations: a .animation.json, or a list of them.
        feet: names of the bones that stand on the ground, `["left_foot", "right_foot"]`: looping clips in which they walk get the speed at which they stand still, and `mcfa check` watches them.
        without: names of bones to leave out, with what is on them. What is hidden in Blockbench stays out by itself. shade: light and shadow of MCForAll painted over the texture, 0 to 2; a texture from a file mostly has its own. name: default that of the file.

        A clip loses what stands before the last dot of its name: "animation.fox.walk" is "walk". What cannot come along, such as meshes and the sounds of clips, is told by `mcfa check`. Use only what you may share.
        """
        from pathlib import Path

        from .files import leave_out, read
        name = name or re.sub(r"[^a-z0-9_]+", "_", Path(path).name.split(".")[0].lower()).strip("_") or "model"
        made = Model(name, shade=shade)
        made._told = read(made, path, texture, glow, animations)
        leave_out(made, [without] if isinstance(without, str) else without)
        for foot in [feet] if isinstance(feet, str) else feet:
            made.find(foot).foot = True
        made._paced = bool(feet)
        return made

    def bone(self, name: str, pivot=(0, 0, 0), rotation=(0, 0, 0), parent: "Bone | None" = None, density: "float | None" = None,
             light: "str | None" = None, foot: bool = False, visible_when: "str | None" = None) -> Bone:
        """Add a bone. rotation is its rest pose in degrees. Child bones take over density, light and visible_when.

        density: texels per pixel for its boxes. light: name of the light that clips use to change how strong it glows.
        foot: this bone stands on the ground; `mcfa check` then warns when it slides or sinks.
        visible_when: entity flag name (or "!flag" for negated) that controls whether this bone is visible.
        """
        if any(b.name == name for b in self._bones):
            raise McfaError(f"model {self.name!r}", f"there are two bones called {name!r}", "give every bone its own name")
        if density is not None and not 0 < density <= 16:
            raise McfaError(f"bone {name!r}", f"density {density!r} is not possible", "use 0.25 to 8 texels per pixel")
        if visible_when is not None and not re.fullmatch(r"!?[a-z][a-z0-9_]*", visible_when):
            raise McfaError(f"bone {name!r}", f"flag condition {visible_when!r} is not allowed",
                            'use lowercase letters, digits and _, optionally starting with "!"')
        if visible_when is not None and visible_when.lstrip("!") in RESERVED_FLAGS:
            raise McfaError(f"bone {name!r}", f"the flag name {visible_when.lstrip('!')!r} is taken: Bedrock gets the clips under it",
                            'use another name, such as "is_' + visible_when.lstrip("!") + '"')
        b = Bone(self, name, pivot, parent, rotation, density, light, foot, visible_when)
        self._bones.append(b)
        return b

    def mirror(self, bone: Bone) -> Bone:
        """Copy a finished bone with everything below it to the other side of the body. "left" and "right" in names
        swap. The copy uses the same texture, mirrored, so it costs nothing extra."""
        if swap_side(bone.name) == bone.name:
            raise McfaError(f"bone {bone.name!r}", "its name does not say which side it is on", 'call it for example "left_leg"')
        copies: dict[Bone, Bone] = {}
        for b in [b for b in self._bones if _below(b, bone)]:
            copy = self.bone(swap_side(b.name), flip(b.pivot), flip(b.rotation, True), copies.get(b.parent, b.parent), b.density,
                             swap_side(b.light) if b.light else None, b.foot, b.visible_when)
            for c in b.cubes:
                origin = (-c.origin[0] - c.size[0] + 0.0, *c.origin[1:])
                copy.cubes.append(Box(origin, c.size, {MIRROR[f]: m for f, m in c.faces.items()}, c.inflate, flip(c.rotation, True),
                                      flip(c.pivot), None, c, edge=c.edge and tuple((1 - u, v) for u, v in c.edge)))
            copy.locators = {swap_side(n): flip(p) for n, p in b.locators.items()}
            copy.looks = {swap_side(n): flip(p) for n, p in b.looks.items()}
            copy.others = [swap_side(n) for n in b.others]
            copies[b] = copy
        return copies[bone]

    def find(self, name: str) -> Bone:
        """The bone with this name."""
        for b in self._bones:
            if b.name == name:
                return b
        raise McfaError(f"model {self.name!r}", f"it has no bone {name!r}", f"use one of: {', '.join(b.name for b in self._bones)}")

    def pose(self, name: str, turns, move=None, base=None):
        """Name a stance of the body, to use in clips with clip.poses: a crouch, a raised fist, wings half open.

        turns: {bone: (x, y, z)} in degrees from rest, as in clip.rotate, or one number to nod: positive is down. The name of a chain
        without a number, such as "neck", shares the turn between all its bones. move: {bone: (x, y, z)} in pixels. base: a pose to start from; only what is given here differs.
        Returns a pose with .mirrored() for the other side and .part(0.5) for half of it.
        Example: m.pose("crouch", {"body": 8, "neck": -30, "left_arm_upper": (0, 0, 40)}, move={"body": (0, -3, 0)})
        """
        from ..anim.poses import make
        return make(self, name, turns, move, base)

    def clip(self, name: str, length: float, loop: "bool | str" = False, speed: float = 0.0, look: float = 1.0, blend: "float | None" = None) -> ClipBuilder:
        """Add an animation clip of `length` seconds. loop: True, False, or "hold" to stay on the last frame.

        speed: for walking: the speed in blocks per second at which the feet stand still on the ground. The game plays
        the clip faster or slower with the real speed. look: how much the head still follows a target meanwhile, 0 to 1. blend:
        seconds in which it goes over into whatever comes after it: 0 for a trap that snaps shut, 0.8 for somebody who gets up slowly (default: 0.25, and longer for something large). What begins always takes 0.25,
        so an attack is as fast as it was made.
        """
        if any(c.name == name for c in self._clips):
            raise McfaError(f"model {self.name!r}", f"there are two clips called {name!r}", "give every clip its own name")
        c = ClipBuilder(name, length, loop, speed, look, self, blend)
        self._clips.append(c)
        return c

    def find_clip(self, name: str) -> ClipBuilder:
        """The clip with this name, to add to it: `m.find_clip("bite").mark("hit", 0.4).sound("entity.fox.bite", 0.35)`."""
        for c in self._clips:
            if c.name == name:
                return c
        raise McfaError(f"model {self.name!r}", f"it has no clip {name!r}", f"use one of: {', '.join(c.name for c in self._clips) or 'none yet'}")

    def light_from(self, clip: str, *times: float, rest: bool = False) -> "Model":
        """Paint light and shadow as it falls at a moment of a clip, and not at rest: for a mouth that is mostly open, wings that are mostly spread, somebody who mostly sits.

        times: seconds in that clip, by default its start. With more of them, more calls, or rest=True it is the average, so that nothing looks wrong in any of these. A texture
        cannot change while something moves, so one of them has to be chosen. Example: m.light_from("fly", 0, 0.5, rest=True)
        """
        where = f"model {self.name!r}"
        made = next((c for c in self._clips if c.name == clip), None)
        if made is None:
            raise McfaError(where, f"light_from: there is no clip {clip!r}", f"make it first; there are: {', '.join(c.name for c in self._clips) or 'none yet'}")
        if any(not isinstance(t, (int, float)) or not 0 <= t <= made.length for t in times):
            raise McfaError(where, f"light_from: {clip!r} has no moment {times!r}", f"use seconds from 0 to {made.length:g}")
        self._light += [(clip, float(t)) for t in times or (0.0,)] + ([(None, 0.0)] if rest else [])
        return self

    def _so_far(self) -> "tuple[dict, dict]":
        """What bones and clips hold now, to see later whether something came after it was used: name -> numbers that change with it."""
        return {b.name: (len(b.cubes), len(b.locators)) for b in self._bones}, {c.name: c._so_far() for c in self._clips}

    def _known(self) -> dict:
        """What `skeleton` has the mark of: id -> its name. See kept.py."""
        return {id(self): "model", id(self._bones): "bones", **{id(b): f"bone {b.name}" for b in self._bones}, **{id(c): f"box {b.name} {i}" for b in self._bones for i, c in enumerate(b.cubes)}}

    def _skeleton(self):
        """The mark of everything in the bones that a movement can depend on. Colors are not in it, only what they cut out of something thin."""
        if self._marked is not None:
            return self._marked
        from .clash import cut
        sides = lambda b, c: [(f, cut(b, c, f)) for f in c.faces]                       # noqa: E731
        return mark(int(self.detail), [[{k: v for k, v in vars(b).items() if k not in ("model", "parent", "cubes", "density", "waist")}, b.parent,
                                        [[{k: v for k, v in vars(c).items() if k != "faces"}, sides(b, c)] for c in b.cubes]] for b in self._bones], known=self._known())

    def bake(self) -> ir.Model:
        """Paint and pack the texture and return the finished intermediate model."""
        self._marked = self._skeleton()
        try:
            clips = {c.name: c.build() for c in self._clips}
            looks = [self.name, self.detail, self.density, self.shade, self._light, self.tile]
            lit = {n: clips[n] for n, _ in self._light if n in clips}
            painted = [[b.density, [(c.faces, c.share) for c in b.cubes]] for b in self._bones]
            made = kept("texture", (self._marked, looks, {n: (c.length, c.loop, c.tracks) for n, c in lit.items()}, painted), lambda: bake(self.name, self.detail, self.density, self._bones, lit, self.shade, self._light, self.tile, self._marked, self._known()), self._known())
        finally:
            self._marked = None
        made.clips = clips
        made.chains = list(self._chains)
        made.wings = [[b.name for b in w.bones] for w in self._wings]
        if not self._grid:
            apart(made)
        made.told = list(self._told)
        for c in self._clips if self._paced else ():
            if c.loop == "loop" and not c.speed:
                from .files import pace
                made.clips[c.name].speed = pace(made, made.clips[c.name], [b.name for b in self._bones if b.foot])
        return made


def _below(bone: Bone, top: Bone) -> bool:
    while bone is not None:
        if bone is top:
            return True
        bone = bone.parent
    return False
