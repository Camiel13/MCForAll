"""Blocks: ore, building blocks, plants that grow, chests and machines. `mod.block` adds one; these are the parts of it.

A block looks like whatever you give it: a color or a material for a whole block, `{"up": GRASS, "*": DIRT}` per side, `block.plant(picture)` for two crossing pictures, `block.glass(color)`, or a Model of at most
one block (16 pixels) with any shape. It is also an item with the same name, so recipes, drops, shops and chests of structures know it.
"""
import math
from dataclasses import dataclass

import numpy as np

from .behavior import Behavior, _deed, _drop, _names, _shared, _something, _within
from .errors import McfaError
from .model.ir import Grows, Vein

EVENTS = ("used", "stepped", "placed", "broken", "powered", "unpowered", "every", "grown")
SOMEBODY = ("used", "stepped", "placed", "broken")


def plant(picture, wide: float = 16):
    """Two pictures that cross each other, as a flower or a crop: `block.plant(item.draw(...))`. wide: pixels. Give it to `mod.block` as the look. picture: shapes of `art` or item.draw(...), or a list of
    pictures from below to above for a tall plant: each of them is a block."""
    from .item import Picture, _drawn
    from .model.builder import Model
    rows = [_drawn(p) for p in (picture if isinstance(picture, (list, tuple)) else [picture])]
    if not 1 <= len(rows) <= 3 or not all(isinstance(p, Picture) for p in rows) or not 4 <= wide <= 22 or len(rows) > 1 and wide != 16:
        raise McfaError("block.plant", f"{picture!r}, wide={wide!r} is not possible", "use shapes of art, or item.draw(...) with 1 to 64 rows, and 4 to 22 pixels; a list of 2 or 3 pictures is 16 pixels wide")

    def painter(art):
        n = len(art)

        def paint(p):
            j, i = (np.clip(((a + 0.5) * n / size).astype(int), 0, n - 1) for a, size in ((p.j, p.height), (p.i, p.width)))
            return art[j, i]
        return paint
    m = Model("plant", density=max(1.0, max(len(p.art) for p in rows) / wide), shade=0)
    bone = m.bone("leaves")
    for k, p in enumerate(rows):
        for turn in (45, -45):
            bone.box((wide, wide, 0.02), dict.fromkeys(("front", "back"), painter(p.art.astype(np.float32))), center=(0, 16 * k + wide / 2, 0), rotation=(0, turn, 0))
    m.plant = rows[-1]
    return m


def glass(material, clear: float = 0.65, frame=None):
    """A material that you can look through, only for blocks: `mod.block("window", block.glass("#f6c445", frame="#c9822b"))`. clear: 0 to 1, how much you see of what is behind it; 1 is a hole.
    frame: a color or material for the edge of every side, which nobody looks through."""
    from .model.mat import _material, _split
    under, edge = _material(material), None if frame is None else _material(frame)
    _within("block.glass", "clear", clear, 0, 1)

    def paint(p):
        color, light = _split(under(p))
        out = np.dstack([np.broadcast_to(np.asarray(color, np.float32)[..., :3], (*p.shape, 3)), np.full(p.shape, round(255 * (1 - clear)), np.float32)])
        if edge is not None:
            near = (np.minimum(p.i, p.width - 1 - p.i) < p.width / 16) | (np.minimum(p.j, p.height - 1 - p.j) < p.height / 16)
            out[near] = np.dstack([np.broadcast_to(np.asarray(_split(edge(p))[0], np.float32)[..., :3], (*p.shape, 3)), np.full(p.shape, 255, np.float32)])[near]
        return out if light is None else (out, light)
    return paint


@dataclass
class Joined:
    """What `block.joined` gives."""
    pieces: list
    to: list
    solid: bool
    high: bool = False


@dataclass
class Cornered:
    """What `block.cornered` gives."""
    straight: object
    outer: object
    inner: object
    flips: bool = False


def joined(middle, side=None, edge=None, corner=None, up=None, down=None, to=(), solid: bool = False) -> Joined:
    """A look that goes with what is beside the block, for `mod.block`: a fence, a pipe, a cable, a table that becomes longer, glass with a frame around the whole window. Each is a Model of one block.

    middle: what is always there. side: drawn to the north, shown towards every neighbor that it joins. edge: drawn to the north, shown on every side without one. corner: drawn at its front right, where x and z
    are below 0, shown where both sides have no neighbor, such as the leg of a table. up, down: shown towards a neighbor above and below; without them it does not look there. to: what it joins besides its own kind: names of
    blocks and tags, `["chest", "#fences"]`. solid: also every block with a whole side there, as a fence joins a wall."""
    from .model.builder import Model
    given = [("always", middle), ("side", side), ("edge", edge), ("corner", corner), ("up", up), ("down", down)]
    if wrong := ["middle" if n == "always" else n for n, m in given if m is not None and not isinstance(m, Model)] or ([] if middle is not None else ["middle"]):
        raise McfaError("block.joined", f"{wrong[0]} is not a model", "give a Model of one block: m = Model('post'); m.bone('post').box((4, 16, 4), mat.wood('#8a6a42'), center=(0, 8, 0))")
    if not any(m is not None for n, m in given[1:]):
        raise McfaError("block.joined", "it looks the same beside every block", "give side=, edge=, corner=, up= or down=")
    return Joined([(n, m) for n, m in given if m is not None], _names("block.joined", to, own=True), bool(solid))


def cornered(straight, outer, inner, flips: bool = False) -> Cornered:
    """A look that goes around corners, for `mod.block`: stairs, a roof, a bench, a counter, a gutter. Two of the same block that look different ways become a corner. Each is a Model of one block with its front to
    the north, which looks at who puts it down.

    straight: with nothing beside it. outer: the corner that you see from outside, with a front to the north and one to its right. inner: the corner that you stand in, open only at its
    front right, where x and z are below 0.
    flips: against a ceiling it hangs upside down."""
    from .model.builder import Model
    for name, m in (("straight", straight), ("outer", outer), ("inner", inner)):
        if not isinstance(m, Model):
            raise McfaError("block.cornered", f"{name} is not a model", "give three models of one block; block.stairs(material) makes those of stairs")
    return Cornered(straight, outer, inner, bool(flips))


def _boxes_of(name: str, material, *boxes, flips: bool = False):
    """A model of boxes in pixels, each (lowest corner, highest corner)."""
    from .model.builder import Model
    m = Model(name, shade=0, density=1)
    m.tile, bone = 16, m.bone("block")
    for low, high in boxes:
        bone.box(tuple(b - a for a, b in zip(low, high)), material, center=tuple((a + b) / 2 for a, b in zip(low, high)))
    m.flips = flips
    return m


def stairs(material) -> Cornered:
    """Stairs, for `mod.block`: with corners, and upside down against a ceiling. material: a color or a material."""
    slab_, back = ((-8, 0, -8), (8, 8, 8)), ((-8, 8, 0), (8, 16, 8))
    return cornered(_boxes_of("stairs", material, slab_, back), _boxes_of("outer", material, slab_, ((0, 8, 0), (8, 16, 8))), _boxes_of("inner", material, slab_, back, ((0, 8, -8), (8, 16, 0))), flips=True)


def slab(material, high: float = 8):
    """The lower half of a block, or the upper one against a ceiling, for `mod.block`. Let two of them become a whole block with `block.on("used", item="marble_slab", use="consume", become="marble")`.
    material: a color or a material. high: pixels."""
    return _boxes_of("slab", material, ((-8, 0, -8), (8, _within("block.slab", "high", high, 1, 15), 8)), flips=True)


def fence(material, rail=None, post: float = 4) -> Joined:
    """A fence, for `mod.block`: a post, and two rails to each fence and each whole block beside it. Nobody jumps over it. material: a color or a material. rail: another one for the rails. post: how thick, in pixels."""
    p, rail = _within("block.fence", "post", post, 2, 16) / 2, material if rail is None else rail
    out = joined(_boxes_of("post", material, ((-p, 0, -p), (p, 16, p))), _boxes_of("rails", rail, ((-1, 12, -8), (1, 15, -p)), ((-1, 6, -8), (1, 9, -p))) if p < 8 else None, to=["#fences"], solid=True)
    out.high = True
    return out


def pipe(material, wide: float = 6, to=()) -> Joined:
    """A pipe or a cable, for `mod.block`: it joins its own kind on all six sides. material: a color or a material. wide: pixels. to: what else it joins, `["hopper", "chest"]`."""
    p = _within("block.pipe", "wide", wide, 1, 14) / 2
    return joined(_boxes_of("knot", material, ((-p, 8 - p, -p), (p, 8 + p, p))), _boxes_of("arm", material, ((-p, 8 - p, -8), (p, 8 + p, -p))),
                  up=_boxes_of("up", material, ((-p, 8 + p, -p), (p, 16, p))), down=_boxes_of("down", material, ((-p, 0, -p), (p, 8 - p, p))), to=to)


def grows(minutes: float = 20, light: int = 9, bone_meal: bool = True) -> Grows:
    """How a plant grows, for `mod.block(grows=...)`: its look is then a list, one per stage, and it drops its `drops` in the last one and itself before that. minutes: from the first to the last
    stage, on average, while a player is near. light: how much it needs, 0 to 15. bone_meal: whether that helps."""
    return Grows(_within("block.grows", "minutes", minutes, 0.05, 10000), int(_within("block.grows", "light", light, 0, 15)), bool(bone_meal))


def vein(biomes="#is_overworld", size: int = 8, count: float = 8, height=(-64, 64), inside="stone") -> Vein:
    """Let a block lie in the ground of new land, as ore: `mod.block(wild=block.vein(size=6, count=4, height=(-60, 20)))`. size: how many blocks a vein has at most, about. count: how many veins in
    16 by 16 blocks; 0.1 is one in ten of those. height: (lowest, highest). inside: what it takes the place of: "stone" is also deepslate, or names and tags such as "netherrack", "#sand"."""
    where = "block.vein"
    if not 1 <= size <= 64 or not 0.001 <= count <= 200 or not -2032 <= height[0] <= height[1] <= 2031:
        raise McfaError(where, f"size={size!r}, count={count!r}, height={height!r} is not possible", "use a size of 1 to 64, 0.001 to 200 veins, and the lowest height first")
    return Vein(_names(where, biomes), int(size), float(count), int(height[0]), int(height[1]), _names(where, inside))


def patch(biomes, count: float = 0.1, size: int = 24, on="#dirt") -> Vein:
    """Let a plant or a stone stand on new land in groups: `mod.block(wild=block.patch(["plains", "#is_forest"], count=0.1))`. count: how many groups in 16 by 16 blocks; 0.1 is one in ten of those.
    size: how often it tries to put one within 7 blocks; about a third finds a place. on: the blocks that it may stand on."""
    where = "block.patch"
    if not 1 <= size <= 128 or not 0.001 <= count <= 32:
        raise McfaError(where, f"size={size!r}, count={count!r} is not possible", "use 1 to 128 tries, and 0.001 to 32 groups")
    return Vein(_names(where, biomes), int(size), float(count), 0, 0, _names(where, on), True)


def makes(gives, *of, seconds: float = 10) -> Behavior:
    """What a machine makes out of what is in it, for `mod.block(holds=9, makes=[...])`: `block.makes("iron_ingot", "raw_iron", ("coal", 1), seconds=8)`. Names, or (name, how many), of the game and of
    this mod. It goes on by itself as long as everything is there and the result fits; hoppers bring and take. With two looks the second one is for while it works.
    gives: the item that comes out, or (item, how many)."""
    where = "block.makes"

    def pair(x):
        name, n = (x, 1) if isinstance(x, str) else x if isinstance(x, (tuple, list)) and len(x) == 2 else (None, 0)
        if not isinstance(name, str) or name.startswith("#") or not isinstance(n, int) or not 1 <= n <= 64:
            raise McfaError(where, f"{x!r} is not possible", 'use a name, or a name and how many: ("coal", 2)')
        return _names(where, name, own=True)[0], n
    if not 1 <= len(of) <= 9:
        raise McfaError(where, f"{len(of)} things to make it of", 'use 1 to 9: block.makes("iron_ingot", "raw_iron", "coal")')
    (name, count), parts = pair(gives), [pair(x) for x in of]
    return Behavior("mcforall:makes", {"gives": name, "count": count, "of": [n for n, _ in parts], "counts": [n for _, n in parts], "seconds": _within(where, "seconds", seconds, 0.05, 86400)}, items=("gives", "of"))


def on(event: str, effect=None, sound=None, damage: float = 0, heal: float = 0, burn: float = 0, inflict=(), push: float = 0, lift: float = 0, radius: float = 0, summon: "str | None" = None,
       count: int = 1, most: int = 8, run: "str | None" = None, drop=None, become: "str | None" = None, item=(), use: "str | None" = None, every: float = 5, chance: float = 1.0,
       cooldown: float = 0, when: "str | None" = None, add=None, set=None, say=None, earn: "str | None" = None, opens: "str | None" = None) -> Behavior:
    """When something happens with the block, do something. Put as many of these in `does=[...]` as you like.

    event: "used" (right click or a tap; item: only with one of these in the hand, use: "consume" takes one, "wear" wears it down), "stepped" (somebody stands on it or in it), "placed", "broken" (by a
    player), "powered" and "unpowered" (redstone), "every" (each `every` seconds while a player is near), "grown" (a plant is ripe).

    effect: a name or `fx...`, which comes out of its top. sound: a name or `sound...`. damage, heal, burn, inflict, push, lift: as in item.on, for who used it or stepped on it, or with radius for
    everyone within so many blocks. summon: `count` creatures beside it, while fewer than `most` are within 32 blocks. run: a command at that place. drop: `behavior.drop("gem", (1, 2))` falls out.
    become: another block of this mod or of the game takes its place, looking the same way: a lamp that goes on, a stone that cracks; "air" for nothing. cooldown: seconds until it can again, for
    this block alone, up to a minute long. when, add, set: a condition on numbers of who did it, their team or the server, and what changes in those:
    `on("used", item="gem", use="consume", add="score.gems")`, `on("used", become="gate_open", when="world.bosses>=2")`. say: a line in the chat of who did it. earn: an advancement for them. opens: a screen of `mod.menu`; that of what the block holds opens by itself."""
    where = "block.on"
    if event not in EVENTS:
        raise McfaError(where, f"there is no event {event!r}", f"use {', '.join(EVENTS)}")
    _something(where, f"on {event!r}", effect, sound, damage, heal, burn, inflict, push, lift, summon, run, drop, become, add, set, say, earn, opens,
               ways="effect, sound, damage, heal, burn, inflict, push, lift, summon, run, drop, become, add, set, say, earn or opens")
    if (damage or heal or burn or inflict or push or lift) and not radius and event not in SOMEBODY:
        raise McfaError(where, f"on {event!r} there is nobody to do that to", "add a radius for everyone around it")
    if (item or use) and event != "used":
        raise McfaError(where, f"item= and use= are for on('used'), not {event!r}", "leave them out")
    if use not in (None, "consume", "wear"):
        raise McfaError(where, f"use={use!r} is not known", 'use "consume" or "wear"')
    for name, value, low, high in (("every", every, 0.05, 3600), ("chance", chance, 0, 1), ("cooldown", cooldown, 0, 60)):
        _within(where, name, value, low, high)
    made = _deed(where, "mcforall:block", {"event": event, "every": every, "chance": chance, "cooldown": cooldown, "use": use, "item": _names(where, item, ("empty",), own=True), "drop": _drop(where, drop),
                                           "become": become and _names(where, become, own=True)[0], **_shared(where, when, add, set, event in SOMEBODY, say, earn, opens)},
                 effect, "spot", None, sound, damage, heal, burn, inflict, push, lift, None, 0, 0, summon, count, most, False, run, radius)
    return Behavior(made.type, made.params, effects=made.effects, sounds=made.sounds, kinds=("summon",), items=("item",))


def shapes(model) -> "tuple[list, bool]":
    """What stops you: up to eight boxes in shares of a block, as it stands in the world, and whether it fills the whole block."""
    from .export.held import _boxes, ends
    out = []
    for cube, middle, turn in _boxes(model):
        half = np.array(cube.size) / 2 + cube.inflate
        if np.abs(turn - np.eye(3)).max() > 1e-6:                        # a turned box: what it fills when seen straight
            half = np.abs(turn) @ half
        out.append((*(middle - half + (8, 0, 8)), *(middle + half + (8, 0, 8))))
    if len(out) > 8:
        low, high = ends(model)
        out = [(*(low + (8, 0, 8)), *(high + (8, 0, 8)))]
    out = [tuple(min(1.0, max(0.0, round(v) / 16)) for v in box) for box in out]
    out = sorted({b for b in out if all(b[i] < b[i + 3] for i in range(3))}) or [(0.0, 0.0, 0.0, 1.0, 0.0625, 1.0)]
    return out, (0.0, 0.0, 0.0, 1.0, 1.0, 1.0) in out and layer([model]) == "solid"


def layer(models) -> str:
    """How the game has to draw it: "solid", "cutout" with holes, or "translucent" as colored glass. models: the looks of the block."""
    seen = set().union(*(_alphas(m) for m in models))
    return "translucent" if seen - {0, 255} else "cutout" if 0 in seen else "solid"


def _alphas(model) -> set:
    """How far every texel of a face can be looked through: 0 is a hole, 255 nothing."""
    out = set()
    for bone in model.bones:
        for cube in bone.cubes:
            for u, v, w, h in cube.uv.values():
                a, b, c, d = min(u, u + w), max(u, u + w), min(v, v + h), max(v, v + h)
                out |= set(np.unique(model.texture[math.floor(c):math.ceil(d), math.floor(a):math.ceil(b), 3]).tolist())
    return out


__all__ = ["cornered", "fence", "glass", "grows", "joined", "makes", "on", "patch", "pipe", "plant", "slab", "stairs", "vein"]
