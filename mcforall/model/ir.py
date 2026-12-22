"""The intermediate model (IR). Checker, preview and every exporter read only this.

Space: model pixels (16 = one block), as in Bedrock geometry files. +Y is up and the model looks
towards -Z. The model's own right hand is at -X. Rotations are degrees in file convention, see pose.py.
"""
from dataclasses import dataclass, field
from enum import IntEnum

import numpy as np

from .geometry import FACES  # noqa: F401  (part of the IR vocabulary)

SCENE_FORMAT = 1
REST = {"rotation": (0.0, 0.0, 0.0), "position": (0.0, 0.0, 0.0), "scale": (1.0, 1.0, 1.0)}


class Detail(IntEnum):
    """Detail level of a project: lite, standard or epic."""
    LITE = 1
    STANDARD = 2
    EPIC = 3

    @property
    def density(self) -> int:
        """Texels per model pixel."""
        return {1: 1, 2: 2, 3: 4}[self.value]

    def pick(self, lite, standard, epic):
        """The value that belongs to this level."""
        return (lite, standard, epic)[self.value - 1]

    @property
    def cube_budget(self) -> int:
        """Guideline for the number of cubes of an ordinary creature."""
        return {1: 60, 2: 180, 3: 450}[self.value]

    @property
    def texture_budget(self) -> int:
        """Guideline for the longest side of the texture of an ordinary creature, in texels."""
        return {1: 256, 2: 512, 3: 1024}[self.value]


@dataclass
class Cube:
    origin: tuple[float, float, float]                 # minimum corner
    size: tuple[float, float, float]
    uv: dict[str, tuple[int, int, int, int]]           # face -> (u, v, width, height) in texels; a negative width
                                                       # runs from u to the left (a mirrored face)
    inflate: float = 0.0
    rotation: tuple[float, float, float] | None = None
    pivot: tuple[float, float, float] | None = None


@dataclass
class Bone:
    name: str
    pivot: tuple[float, float, float]
    parent: str | None = None
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    cubes: list[Cube] = field(default_factory=list)
    locators: dict[str, tuple[float, float, float]] = field(default_factory=dict)
    light: str | None = None                           # name of the light that sets the strength of its glow
    foot: bool = False                                 # stands on the ground; the checker watches it for sliding
    visible_when: str | None = None                    # entity flag condition ("flag" or "!flag") that shows this bone
    touches: list[str] = field(default_factory=list)   # bones that this one, and what hangs on it, may go through on purpose


def is_visible(visible_when: str | None, flags=None) -> bool:
    """Whether a bone with this visibility condition is shown for the active flags."""
    if visible_when is None:
        return True
    if flags is None:
        active = False
    elif isinstance(flags, dict):
        active = bool(flags.get(visible_when.lstrip("!"), False))
    else:
        active = visible_when.lstrip("!") in flags
    return (not active) if visible_when.startswith("!") else active


@dataclass
class Clip:
    """Tracks are linear between keys: {bone: {channel: [(time, (x, y, z)), ...]}}. Easing is already sampled.

    lights: strength of the glow per light name, as [(time, strength), ...]; 1 is the strength in the texture.
    speed: blocks per second at which the feet of a walking clip stand still; it plays faster when the entity does. 0 for
    clips that do not depend on movement. look: how much the head still turns towards a target, 0 to 1.
    """
    name: str
    length: float
    loop: str                                          # "loop", "once" or "hold"
    tracks: dict[str, dict[str, list[tuple[float, tuple[float, float, float]]]]]
    lights: dict[str, list[tuple[float, float]]] = field(default_factory=dict)
    speed: float = 0.0
    look: float = 1.0
    marks: dict[str, float] = field(default_factory=dict)                         # named moments, such as "hit"
    sounds: list[tuple[float, str, float, float]] = field(default_factory=list)  # time, sound, volume, pitch
    effects: list[tuple[float, float, str, str]] = field(default_factory=list)   # start, end, effect, locator
    loose: list[str] = field(default_factory=list)     # bones that physics lets fall, so they may end up in each other
    short: dict[str, tuple[float, float]] = field(default_factory=dict)          # foot or hand that cannot reach its place -> pixels, when
    fits: dict[str, float] = field(default_factory=dict)                         # foot that cannot take such long steps -> length of the clip that it can do


@dataclass
class Model:
    name: str
    detail: Detail
    bones: list[Bone]                                  # parents always come before their children
    clips: dict[str, Clip]
    texture: np.ndarray                                # (height, width, 4) uint8
    glow: np.ndarray | None = None                     # (height, width, 3) uint8: light added on top, same layout

    @property
    def cube_count(self) -> int:
        return sum(len(b.cubes) for b in self.bones)

    def bone(self, name: str) -> Bone:
        return next(b for b in self.bones if b.name == name)

    @property
    def lights(self) -> list[str]:
        """Names of all lights, in order of appearance."""
        return list(dict.fromkeys(b.light for b in self.bones if b.light))

    @property
    def flags(self) -> list[str]:
        """Names of all visibility flags of its bones, in order of appearance."""
        return list(dict.fromkeys(b.visible_when.lstrip("!") for b in self.bones if b.visible_when))

    def glows(self, cube: Cube) -> bool:
        """Does any face of this cube give light?"""
        return self.glow is not None and any(self.glow[v:v + h, min(u, u + w):max(u, u + w)].any() for u, v, w, h in cube.uv.values())


@dataclass
class Entity:
    name: str
    model: Model
    width: float                                       # hitbox in blocks
    height: float
    health: "float | None"                              # None: nothing breaks it
    speed: float
    default_clip: str | None
    seats: list[str]                                   # locator names
    moves: dict[str, str] = field(default_factory=dict)     # idle, walk, fly, hover -> clip name
    look: "Look | None" = None
    behavior: list = field(default_factory=list)       # mcforall.behavior.Behavior
    parts: list = field(default_factory=list)          # Part
    on_death: "str | None" = None                      # effect name
    hurt_clip: "str | None" = None
    death_clip: "str | None" = None
    attached: list = field(default_factory=list)       # fx.attached.Attached: lights and effects it always has
    fogs: list = field(default_factory=list)           # fx.attached.Around
    alive: bool = True                                 # False: a thing. It does not turn red, cry out, push or get pushed as a creature does
    scenery: bool = False                              # nobody can hit, push or aim at it
    solid: "tuple[int, int, int] | None" = None        # blocks that scenery fills: wide, high, deep
    title: dict = field(default_factory=dict)          # its name per language, such as {"en_us": "Fire fox"}
    voice: "Voice | None" = None
    drops: list = field(default_factory=list)          # Drop
    xp: int = 0
    wild: "Wild | None" = None
    attributes: dict = field(default_factory=dict)     # such as armor -> 4
    takes: dict = field(default_factory=dict)          # kind of damage -> what it counts for

    def turns_freely(self) -> bool:
        """Physics turn the whole of it, whatever its clips do."""
        return any(getattr(b, "type", None) == "mcforall:body" and b.params.get("shape") for b in self.behavior)


def flags(entity: Entity) -> list[str]:
    """Every flag that changes something about this entity: its bones, and the lights, effects and fog that it carries."""
    more = [a.when.lstrip("!") for a in (*entity.attached, *entity.fogs) if a.when]
    return list(dict.fromkeys([*entity.model.flags, *more]))


def states(entity: Entity) -> list[str]:
    """Flags that only its behavior uses. Nothing in the picture depends on them, so clients do not hear of them."""
    used = [n.lstrip("!") for b in entity.behavior for n in (getattr(b, "params", {}).get("when"), *getattr(b, "sets", ())) if n]
    return [n for n in dict.fromkeys(used) if n not in flags(entity)]


@dataclass
class Voice:
    """Names of its sounds, or None for what vanilla does. quiet: no steps. every: seconds between two calls, about."""
    ambient: "str | None" = None
    hurt: "str | None" = None
    death: "str | None" = None
    step: "str | None" = None
    quiet: bool = False
    every: float = 8.0
    volume: float = 1.0
    pitch: float = 1.0


@dataclass
class Drop:
    """looting: how many more at most for every level of that enchantment."""
    item: str
    least: int = 1
    most: int = 1
    chance: float = 1.0
    looting: int = 0


@dataclass
class Wild:
    """Where it appears by itself. biomes: ids, or tags with "#". light: any, dark or bright. low, high: the heights between which it lives."""
    biomes: list[str]
    weight: int
    least: int
    most: int
    monster: bool
    light: str
    low: int
    high: int
    water: bool = False
    chunks: float = 0                                  # scenery: in one of so many new chunks; the weight, monster and light do not count then
    cave: bool = False


@dataclass
class Item:
    """Something to carry. title: per language. picture: (size, size, 4) uint8. tool: held at its lower left corner. stack: how many go together. lasts: uses,
    or 0. damage, swings: of a blow and per second, or None as with a bare hand. food: (points, saturation, always), or None. does: what item.on made."""
    name: str
    title: dict
    picture: np.ndarray
    tool: bool = False
    lore: list = field(default_factory=list)
    glint: bool = False
    stack: int = 64
    lasts: int = 0
    damage: "float | None" = None
    swings: "float | None" = None
    food: "tuple[int, float, bool] | None" = None
    recipe: object = None
    does: list = field(default_factory=list)


@dataclass
class Part:
    """A hitbox that follows a bone. center: model pixels at rest. width, height: blocks."""
    name: str
    bone: str
    center: tuple[float, float, float]
    width: float
    height: float
    damage: float = 1.0


@dataclass
class Look:
    """bones: (name, share) of a turn of the head. yaw, pitch: the furthest it turns, in degrees."""
    bones: list[tuple[str, float]]
    yaw: float = 70.0
    pitch: float = 45.0


def scene_dict(entity: Entity, texture_file: str, glow_file: str | None = None) -> dict:
    """The fixed scene export that viewers read: geometry, texture and clips of one entity."""
    m = entity.model
    h, w = m.texture.shape[:2]
    return {
        "format": SCENE_FORMAT,
        "entity": {"name": entity.name, "width": entity.width, "height": entity.height,
                   "default_clip": entity.default_clip, "seats": entity.seats, "moves": entity.moves,
                   "look": {"bones": entity.look.bones, "yaw": entity.look.yaw, "pitch": entity.look.pitch} if entity.look else None},
        "model": {
            "name": m.name, "detail": m.detail.name.lower(),
            "texture": {"file": texture_file, "width": w, "height": h},
            "glow": glow_file if m.glow is not None else None,
            "flags": m.flags,
            "bones": [{
                "name": b.name, "parent": b.parent, "pivot": b.pivot, "rotation": b.rotation, "locators": b.locators,
                "light": b.light, "foot": b.foot, "visible_when": b.visible_when,
                "cubes": [{"origin": c.origin, "size": c.size, "inflate": c.inflate, "rotation": c.rotation,
                           "pivot": c.pivot, "uv": c.uv} for c in b.cubes],
            } for b in m.bones],
        },
        "clips": {n: {"length": c.length, "loop": c.loop, "speed": c.speed, "look": c.look, "tracks": c.tracks, "lights": c.lights,
                      "marks": c.marks, "sounds": c.sounds, "effects": c.effects} for n, c in m.clips.items()},
    }
