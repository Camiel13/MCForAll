"""Blocks: ore, building blocks, plants that grow, chests and machines. `mod.block` adds one; these are the parts of it.

A block looks like whatever you give it: a color or a material for a whole block, `{"up": GRASS, "*": DIRT}` per side, `block.plant(picture)` for two crossing pictures, `block.glass(color)`, or a Model of at most
one block (16 pixels) with any shape. It is also an item with the same name, so recipes, drops, shops and chests of structures know it.
"""
import math

import numpy as np

from .behavior import Behavior, _deed, _drop, _names, _shared, _something, _within
from .errors import McfaError
from .model.ir import Grows, Vein

EVENTS = ("used", "stepped", "placed", "broken", "powered", "unpowered", "every", "grown")
SOMEBODY = ("used", "stepped", "placed", "broken")


def plant(picture, wide: float = 16):
    """Two pictures that cross each other, as a flower or a crop: `block.plant(item.draw(...))`. wide: pixels. Give it to `mod.block` as the look. picture: from item.draw(...)."""
    from .item import Picture
    from .model.builder import Model
    if not isinstance(picture, Picture) or not 4 <= wide <= 22:
        raise McfaError("block.plant", f"{picture!r}, wide={wide!r} is not possible", "use item.draw(...) with 8 to 32 rows, and 4 to 22 pixels")
    art = picture.art.astype(np.float32)
    n = len(art)

    def paint(p):
        j, i = (np.clip(((a + 0.5) * n / size).astype(int), 0, n - 1) for a, size in ((p.j, p.height), (p.i, p.width)))
        return art[j, i]
    m = Model("plant", density=max(1.0, n / wide), shade=0)
    bone = m.bone("leaves")
    for turn in (45, -45):
        bone.box((wide, wide, 0.02), {"front": paint, "back": paint}, center=(0, wide / 2, 0), rotation=(0, turn, 0))
    m.plant = picture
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
       cooldown: float = 0, when: "str | None" = None, add=None, set=None, say=None, earn: "str | None" = None) -> Behavior:
    """When something happens with the block, do something. Put as many of these in `does=[...]` as you like.

    event: "used" (right click or a tap; item: only with one of these in the hand, use: "consume" takes one, "wear" wears it down), "stepped" (somebody stands on it or in it), "placed", "broken" (by a
    player), "powered" and "unpowered" (redstone), "every" (each `every` seconds while a player is near), "grown" (a plant is ripe).

    effect: a name or `fx...`, which comes out of its top. sound: a name or `sound...`. damage, heal, burn, inflict, push, lift: as in item.on, for who used it or stepped on it, or with radius for
    everyone within so many blocks. summon: `count` creatures beside it, while fewer than `most` are within 32 blocks. run: a command at that place. drop: `behavior.drop("gem", (1, 2))` falls out.
    become: another block of this mod or of the game takes its place, looking the same way: a lamp that goes on, a stone that cracks; "air" for nothing. cooldown: seconds until it can again, for
    this block alone, up to a minute long. when, add, set: a condition on numbers of who did it, their team or the server, and what changes in those:
    `on("used", item="gem", use="consume", add="score.gems")`, `on("used", become="gate_open", when="world.bosses>=2")`. say: a line in the chat of who did it. earn: an advancement for them."""
    where = "block.on"
    if event not in EVENTS:
        raise McfaError(where, f"there is no event {event!r}", f"use {', '.join(EVENTS)}")
    _something(where, f"on {event!r}", effect, sound, damage, heal, burn, inflict, push, lift, summon, run, drop, become, add, set, say, earn,
               ways="effect, sound, damage, heal, burn, inflict, push, lift, summon, run, drop, become, add, set, say or earn")
    if (damage or heal or burn or inflict or push or lift) and not radius and event not in SOMEBODY:
        raise McfaError(where, f"on {event!r} there is nobody to do that to", "add a radius for everyone around it")
    if (item or use) and event != "used":
        raise McfaError(where, f"item= and use= are for on('used'), not {event!r}", "leave them out")
    if use not in (None, "consume", "wear"):
        raise McfaError(where, f"use={use!r} is not known", 'use "consume" or "wear"')
    for name, value, low, high in (("every", every, 0.05, 3600), ("chance", chance, 0, 1), ("cooldown", cooldown, 0, 60)):
        _within(where, name, value, low, high)
    made = _deed(where, "mcforall:block", {"event": event, "every": every, "chance": chance, "cooldown": cooldown, "use": use, "item": _names(where, item, ("empty",), own=True), "drop": _drop(where, drop),
                                           "become": become and _names(where, become, own=True)[0], **_shared(where, when, add, set, event in SOMEBODY, say, earn)},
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


__all__ = ["glass", "grows", "makes", "on", "patch", "plant", "vein"]
