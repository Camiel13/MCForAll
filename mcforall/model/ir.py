"""The intermediate model (IR). Checker, preview and every exporter read only this.

Space: model pixels (16 = one block), as in Bedrock geometry files. +Y is up and the model looks
towards -Z. The model's own right hand is at -X. Rotations are degrees in file convention, see pose.py.
"""
import fnmatch
import math
import re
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
        """The value that belongs to this level. lite, standard, epic: the value for each level."""
        return (lite, standard, epic)[self.value - 1]

    @property
    def cube_budget(self) -> int:
        """Guideline for the number of cubes of an ordinary creature."""
        return {1: 60, 2: 240, 3: 600}[self.value]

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
    edge: tuple | None = None                          # one side of it is there, as skin: the corners of what is not cut out, as (part of its width, part of its height)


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
    looks: dict[str, tuple[float, float, float]] = field(default_factory=dict)         # which way a locator looks, for those that do not look ahead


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


BLEND = 0.25                                           # seconds between two clips, when nothing else was asked


MEANT = {                                              # what mcfa check says of a clip, and can be so on purpose
    "ground": "goes into the ground", "overlap": "goes through another part", "slide": "slides over the ground", "reach": "does not come where it should",
    "snap": "turns at once", "shake": "trembles", "jump": "jumps when the loop starts over", "wings": "stands or walks with its wings spread", "patter": "takes many small steps",
    "air": "keeps its legs in the air as if it stands, or still", "swoop": "dives on the ground and flies up again",
}


FADE = "_opacity"                                      # travels as a light that no bone has


@dataclass
class Clip:
    """Tracks are linear between keys: {bone: {channel: [(time, (x, y, z)), ...]}}. Easing is already sampled.

    lights: strength of the glow per light name, as [(time, strength), ...]; 1 is the strength in the texture. That of FADE is how much there is to see of the whole model.
    speed: blocks per second at which the feet of a walking clip stand still; it plays faster when the entity does. 0 for
    clips that do not depend on movement. look: how much the head still turns towards a target, 0 to 1. blend: seconds in
    which it goes over into what comes after it.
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
    blend: "float | None" = None                       # None: what fits the size of what has it
    aims: bool = False                                 # in the air the whole of it points where it goes: a dive
    ground: "tuple[float, float, float, float] | None" = None                    # what it falls on: how high the ground is in front, behind, left and right, in pixels
    meant: dict[str, list[str]] = field(default_factory=dict)                    # what is so on purpose, one of MEANT -> names of bones, with * for any text
    gate: "tuple[float, float, str, bool] | None" = None                         # start, end, locator, and whether it comes out of it: where the model is cut off, see ClipBuilder.gate

    def faded(self) -> "list[tuple[float, float]] | None":
        """How much there is to see of it for who cannot cut a model off at a gate: Bedrock. It fades as it goes through."""
        own = self.lights.get(FADE)
        if self.gate is None:
            return own
        from .pose import sample
        start, end, _, out = self.gate
        near, far = start + (end - start) * 0.4, start + (end - start) * 0.75
        through = [(near, 0.0), (far, 1.0)] if out else [(near, 1.0), (far, 0.0)]
        times = sorted({0.0, near, far, end, self.length, *(t for t, _ in own or ())})
        value = lambda keys, t: sample([(at, (v,)) for at, v in keys], t)[0]
        return [(t, round(value(through, t) * (value(own, t) if own else 1.0), 4)) for t in times]

    def means(self, what: str, bones=()) -> bool:
        """Whether this is so on purpose, for one of these bones."""
        return any(p == "*" or any(fnmatch.fnmatchcase(b, p) for b in bones) for p in self.meant.get(what, ()))


@dataclass
class Model:
    name: str
    detail: Detail
    bones: list[Bone]                                  # parents always come before their children
    clips: dict[str, Clip]
    texture: np.ndarray                                # (height, width, 4) uint8
    glow: np.ndarray | None = None                     # (height, width, 3) uint8: light added on top, same layout
    told: list = field(default_factory=list)           # (what, what to do): what could not come along from a file
    wings: list = field(default_factory=list)          # the bones of every wing that was made, its arm first
    chains: list = field(default_factory=list)         # (names of bones, the way that they point): every chain that was made

    @property
    def cube_count(self) -> int:
        return sum(len(b.cubes) for b in self.bones)

    @property
    def weight(self) -> int:
        """What it costs to draw, in boxes: four single sides, such as those of a rounded body, count as one."""
        return round(sum(0.25 if c.edge else 1 for b in self.bones for c in b.cubes))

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
class Variant:
    """The same skeleton with other boxes or other colors. weight: how often it comes; its own model has 1."""
    name: str
    model: Model
    weight: float = 1.0

    def file(self, entity: str) -> str:
        """The name of a file of this variant, without what comes behind it."""
        return f"{entity}.{self.name}" if self.name else entity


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
    lively: list = field(default_factory=list)         # fx.attached.Lively: parts that move by themselves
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
    variants: list = field(default_factory=list)       # Variant: other ways that it can look, besides its own model
    sizes: "tuple[float, float]" = (1.0, 1.0)          # one is made between these, 1 as the model is
    flinch: "float | None" = None                      # degrees that a blow throws it back, or None for what fits its size
    sways: list = field(default_factory=list)          # (names of bones, the way that they point): what swings after its body
    weight: float = 1.0                                # how heavy it moves, 1 for what fits its size
    replaces: "str | None" = None                      # the creature of the game that it comes instead of: "ender_dragon"

    def ways(self) -> list:
        """Every way that it can look: first its own model, without a name."""
        return [Variant("", self.model, 1.0), *self.variants]

    def flinches(self) -> float:
        """Degrees that it leans back from a blow, on top of its clips. Something large hardly moves; what has a hurt clip shows it in its own way."""
        if self.flinch is not None or not self.alive or self.hurt_clip or self.turns_freely():
            return self.flinch or 0.0
        return round(8 / max(1.0, self.width, self.height) ** 0.5, 1)

    def sized(self) -> bool:
        """Not all of them are equally large, or not all their lives."""
        return self.sizes != (1.0, 1.0) or any(getattr(b, "type", None) == "mcforall:breed" for b in self.behavior)

    def turns_freely(self) -> bool:
        """Physics turn the whole of it, whatever its clips do, or it leans when it dives."""
        return any(getattr(b, "params", {}).get("shape" if b.type == "mcforall:body" else "tilt") for b in self.behavior if getattr(b, "type", None) in ("mcforall:body", "mcforall:swim"))


def heavy(e: Entity) -> float:
    """Ticks that it takes to get up to speed on foot. A fox needs two, an elephant ten; under 1.2 nobody sees it."""
    ticks = min(14.0, 2.2 * (e.width * e.height) ** 0.5 * e.weight)
    return round(ticks, 2) if e.alive and ticks > 1.2 else 0.0


def leaving(e: Entity, c: Clip) -> float:
    """Seconds in which it goes over from this clip into the next one: longer for something large, when nothing else was asked."""
    return c.blend if c.blend is not None else round(BLEND * min(2.4, max(1.0, max(e.width, e.height) ** 0.5)), 2)


def entering(e: Entity, c: Clip) -> float:
    """Seconds in which it comes from what it did before into this action. Longer for something large, unless the clip hits or is over before that would be done."""
    slow = leaving(e, Clip(c.name, c.length, c.loop, {}))
    first = min([c.length * 0.6, *(t for t in c.marks.values() if t > BLEND)])                # what it does before that never waited for its pose
    return slow if c.loop != "loop" and first >= slow * 1.5 else BLEND


def looks(e: Entity) -> float:
    """How quickly its head follows somebody, per second: something large takes its time."""
    return round(14 / (1 + heavy(e) / 8), 2)


def roams(e: Entity) -> list[str]:
    """The actions that leave its legs alone, so that it can go on walking meanwhile. Legs are the bones with a foot, or else what walking moves and standing does not. An attack that does something
    at its own feet stands still: its warning on the ground would stay behind while the blow goes along."""
    clips, still = e.model.clips, e.moves.get("idle")
    legs = {b.name for b in e.model.bones if b.foot}
    if not legs and e.moves.get("walk") in clips:
        legs = set(clips[e.moves["walk"]].tracks) - set(clips[still].tracks if still in clips else ())
    stands = {b.params["clip"] for b in e.behavior if getattr(b, "type", None) == "mcforall:attack" for s in b.params["steps"] if _holds(s.params)}
    return [n for n, c in clips.items() if c.loop != "loop" and n not in stands and not legs & set(c.tracks)] if legs else []


def _holds(step: dict) -> bool:
    """Whether this step of an attack is about the place where the creature stands: an effect or a blow at its feet, or a command that counts from there."""
    return step["to"] == "self" and bool(step["effect"] and step["at"] == "feet" or step["radius"] or step["run"] and re.search(r"[~^]", step["run"]))


NECK, LEADS = 4, -0.5                                 # from so many bones, with the head, what looks around is a neck; and how much of the way up or down it goes ahead


def sway(e: Entity) -> "dict | None":
    """How its body answers to the way that it really moves, on top of every clip: the numbers for `rig/Sway.java` and for `export/swaying.py`. None for a thing."""
    kinds = {getattr(b, "type", None) for b in e.behavior}
    if not e.alive or "mcforall:body" in kinds or not (e.weight or e.sways):
        return None
    size, w, flies, tilts = max(1.0, e.width, e.height), min(1.5, e.weight), "mcforall:fly" in kinds, e.turns_freely()
    swing, falls = math.tau * max(0.6, 1.6 / size ** 0.5), math.tau * 2.6 / size ** 0.5
    bones = []
    for names, way in e.sways:
        n, long = len(names), math.sqrt(sum(v * v for v in way)) or 1.0
        shares = [1 + 0.6 * i / max(1, n - 1) for i in range(n)]
        much = (0.6 if n == 1 else 1.0) / sum(shares) / long
        bones += [(name, round(i / max(1, n - 1), 3), *(round(v * much * share, 4) for v in way)) for i, (name, share) in enumerate(zip(names, shares))]
    swung = {name for names, _ in e.sways for name in names}
    if e.look and e.weight and len(e.look.bones) >= NECK:                # a neck goes ahead: into the bend, up before it climbs and down before it dives
        shares = [1 - 0.5 * i / (len(e.look.bones) - 1) for i in range(len(e.look.bones))]
        bones += [(name, 0.0, 0.0, 0.0, round(-share * min(1.2, w) / sum(shares), 4), LEADS) for (name, _), share in zip(e.look.bones, shares)]
    return {"lean": 7 * w / max(1.0, e.width) ** 0.5, "bank": 30 * w / size ** 0.25, "climb": 0.7 * w if flies and not tilts else 0.0, "nod": 0.0 if tilts else 5 * w / size ** 0.25,
            "soft": 7 / size ** 0.5, "spring": swing * swing, "damp": 0.8 * swing, "late": swing * 0.8, "kick": 0.25 * w, "press": falls * falls, "press_damp": falls,
            "beat": 0.12 / size ** 0.5 if flies and w else 0.0, "middle": e.height / 2 if flies else 0.0, "bones": bones,
            "calm": [n for n, c in e.model.clips.items() if c.loop != "loop" and swung & set(c.tracks)], "aims": [n for n, c in e.model.clips.items() if c.aims]}


STIRS = ("hurt", "attack", "speed")                    # what livens something up, besides flags


def flags(entity: Entity) -> list[str]:
    """Every flag that changes something about this entity: its bones, and the lights, effects and fog that it carries."""
    more = [a.when.lstrip("!") for a in (*entity.attached, *entity.fogs, *entity.lively) if a.when]
    more += [n.lstrip("!") for a in (*entity.attached, *entity.lively) for n in a.stirs if n not in STIRS]
    return list(dict.fromkeys([*entity.model.flags, *more]))


def asked(when: "str | None") -> tuple[list[str], list[str]]:
    """The flags and the numbers in a condition such as "tame & fed>=3"."""
    parts = [p.strip() for p in when.split("&") if not p.strip().startswith(("is.", "!is."))] if when else []           # what it is doing is no flag of its own
    compared = {p: re.match(r"[a-z0-9_.-]+(?=\s*[<>=!])", p) for p in parts}
    return [p.lstrip("!") for p in parts if not compared[p]], [m[0] for m in compared.values() if m]


def states(entity: Entity) -> list[str]:
    """Flags that only its behavior uses. Nothing in the picture depends on them, so clients do not hear of them."""
    used = [n for one in entity.behavior for b in (one.parts() if hasattr(one, "parts") else [one]) for n in (*asked(getattr(b, "params", {}).get("when"))[0], *getattr(b, "sets", ()))]
    return [n for n in dict.fromkeys(used) if n not in flags(entity)]


@dataclass
class Voice:
    """Names of its sounds, or None for what vanilla does. silent: which of "hurt", "death" and "step" make no sound at all. every: seconds between two calls, about."""
    ambient: "str | None" = None
    hurt: "str | None" = None
    death: "str | None" = None
    step: "str | None" = None
    silent: tuple = ()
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
    old: bool = False                                  # scenery: also in land that was there before
    lava: bool = False


@dataclass
class Wear:
    """How an item is worn. slot: "head", "chest", "legs" or "feet". armor, tough: points as the game counts them. steady: share of a push that it takes away. speed: share
    faster. health: points more. art: the skin of the game for what is worn, (32 n, 64 n, 4) uint8, or None when the item itself is on the head."""
    slot: str
    armor: float = 0
    tough: float = 0
    steady: float = 0
    speed: float = 0
    health: float = 0
    art: "np.ndarray | None" = None


@dataclass
class Press:
    """What an item is while its button is held. full: seconds. guard: share of a blow from the front that it takes away. looks: pictures, (size, size, 4) uint8."""
    pose: str
    full: float
    guard: float = 0
    looks: list = field(default_factory=list)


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
    recipe: list = field(default_factory=list)
    does: list = field(default_factory=list)
    model: "Model | None" = None                       # its real shape, when the picture was made of a model
    held: float = 0                                    # how long that is in a hand, in pixels; 0: flat, as its picture
    wear: "Wear | None" = None
    press: "Press | None" = None
    block: bool = False                                # it puts the block with its name in the world
    drink: bool = False                                # food that is drunk
    leaves: "str | None" = None                        # the item that is left when one is used up
    arrow: bool = False                                # bows of the game shoot it
    enchants: "str | None" = None                      # an item of the game: it takes the same enchantments
    enchanted: dict = field(default_factory=dict)      # enchantment -> level, from the start
    disc: "str | None" = None                          # music of the mod or a record of the game


@dataclass
class MenuPart:
    """One thing on a screen. kind: slot, button, picture or bar. cells: [(column, row)]. picture: a name, or (size, size, 4) uint8 once it is part of a mod. value, most, way, wide, high, full, empty: of a bar."""
    kind: str
    cells: list
    picture: object = None
    title: object = None                               # a text, or one per language
    lore: list = field(default_factory=list)
    when: "str | None" = None
    only: list = field(default_factory=list)
    out: bool = False
    does: list = field(default_factory=list)
    costs: "list | None" = None                        # [item, how many]
    closes: bool = False
    value: "str | None" = None                         # "work", "fuel" or the name of a number
    most: str = "100"
    way: str = "right"
    wide: int = 1
    high: int = 1
    full: "np.ndarray | None" = None
    empty: "np.ndarray | None" = None


@dataclass
class Music:
    """tracks: Sounds, that play one after another; none is silence. title: per language. places: dimension, biome, structure as lists, and area. time: day, night or None. always: also without a place, a time or when.
    fade: seconds. pause: seconds between two tracks."""
    name: str
    title: dict
    tracks: list
    places: dict
    when: "str | None"
    time: "str | None"
    always: bool
    volume: float
    fade: float
    pause: float

    @property
    def by_itself(self) -> bool:
        """Whether it plays without something that asks for it."""
        return bool(self.always or self.when or self.time or any(self.places.values()))


@dataclass
class Menu:
    """A screen. title: per language. art: what is behind it on Java, (up to 114 + 18 * rows, 176, 4) uint8. light: whether its title is. keeps: every player has their own things in it."""
    name: str
    title: dict
    rows: int
    parts: list
    art: np.ndarray
    light: bool = False
    keeps: bool = False

    def slots(self) -> list:
        """(cell, its part) of every place for an item, in the order in which a block keeps them."""
        return sorted(((c, p) for p in self.parts if p.kind == "slot" for c in p.cells), key=lambda cp: cp[0][::-1])


@dataclass
class Enchantment:
    """title: per language. fits: words of FITS in project.py, items and tags. changes: as of a Status, per level. does: what item.on made. found: table, loot, trades, mobs. without: those that cannot be on it as well."""
    name: str
    title: dict
    fits: list
    levels: int = 1
    changes: dict = field(default_factory=dict)
    does: list = field(default_factory=list)
    rarity: str = "common"
    found: tuple = ()
    curse: bool = False
    without: list = field(default_factory=list)


@dataclass
class Status:
    """A status effect. title: per language. picture: (size, size, 4) uint8. bad: whether it is a harm. changes: what of who has it is how much more, per level, see status.CHANGES. does: what status.on made. milk: milk takes it away."""
    name: str
    title: dict
    picture: np.ndarray
    bad: bool = True
    changes: dict = field(default_factory=dict)
    does: list = field(default_factory=list)
    milk: bool = True


@dataclass
class Grows:
    """How a plant grows. minutes: from the first to the last stage. light: how much it needs."""
    minutes: float
    light: int
    bone_meal: bool


@dataclass
class Advancement:
    """Something to be proud of. icon: an item or a creature, by name. when: a condition of the player, or None when something gives it with earn=. parent: the one before it, or None for the first of a page of its own."""
    name: str
    title: "dict | str"
    text: "dict | str"
    icon: str
    when: "str | None"
    parent: "str | None"
    frame: str
    hidden: bool
    quiet: bool
    background: str

    def goal(self) -> "tuple[str, int] | None":
        """The number that is counted, and up to where, when that is all that it asks: players then see how far they are."""
        m = re.fullmatch(r"([a-z0-9_.-]+)>=(\d+)", self.when or "")
        return (m[1], int(m[2])) if m and 2 <= int(m[2]) <= 100 else None


@dataclass
class Found:
    """What a mod adds to loot of the game. tables: such as "chests/simple_dungeon". instead: one of drops comes in the place of what is there, and not beside it."""
    tables: list
    drops: list
    instead: bool


@dataclass
class Stall:
    """What a mod adds to what villagers sell. who: professions, or "wandering_trader". offers: of behavior.offer."""
    who: list
    offers: list
    level: int
    chance: float


@dataclass
class Vein:
    """Where a block lies in new land. inside: the blocks and tags that it takes the place of, or, when it is a patch, that it stands on."""
    biomes: list
    size: int
    count: float
    low: int
    high: int
    inside: list
    patch: bool = False


@dataclass
class Block:
    """looks: a model per stage: of a plant that grows, or of a machine at rest and at work. shapes: per stage the boxes that stop you, in shares of a block. full: per stage whether it fills all of it.
    tool: what breaks it fast, or None; level: what that has to be made of for it to drop anything, or None. like: the block of the game that it sounds like. drops: None is itself.
    ground: what it has to stand on. makes: what block.makes made; does: what block.on made. wild: Vein.
    corners: the looks (outer, inner) next to one of its kind around the corner, or none. joins: how it looks beside others, or None. flips: also hangs against a ceiling. high: nobody jumps over it.
    span: which blocks it takes: (first, last) for x, y and z, where (0, 0) is only the block that was put down."""
    name: str
    title: dict
    looks: list
    shapes: list
    full: list
    hardness: float
    tool: "str | None"
    level: "str | None"
    like: str
    drops: "list | None"
    light: list
    turns: bool
    solid: bool
    slide: float
    power: int
    ground: list
    holds: int
    makes: list
    grows: "Grows | None"
    wild: "Vein | None"
    does: list
    corners: list = field(default_factory=list)
    joins: "Joins | None" = None
    flips: bool = False
    high: bool = False
    span: list = field(default_factory=lambda: [(0, 0)] * 3)
    menu: "str | None" = None                          # the screen that it opens, with `holds` places
    fuel: dict = field(default_factory=dict)           # item or tag -> seconds that one of it burns; empty: it needs none
    mixed: bool = False                                # it lies turned one way here and another way there, so that a field of them shows no pattern

    @property
    def large(self) -> bool:
        return any(a != b for a, b in self.span)

    def models(self) -> list:
        return [*self.looks, *self.corners, *(m for _, m in self.joins.pieces)] if self.joins else [*self.looks, *self.corners]

    def file(self, stage: int) -> str:
        return self.name if len(self.looks) == 1 else f"{self.name}_{stage}"


@dataclass
class Joins:
    """Parts of a block that are there or not, after what is beside it. pieces: (when, Model) with when: "always", "side" towards a neighbor, "edge" where there is none, "corner" between two of those, "up", "down",
    drawn to the north, a corner to the north and the east. to: names and tags that it joins, besides its own kind. solid: also every whole side."""
    pieces: list
    to: list
    solid: bool


@dataclass
class Structure:
    """Blocks that stand in the world by themselves. plans: (structure.Plan, how often against the others). wild: in which land, or None when only a command puts it there.
    ground: what happens to the land around it, in the words of the game."""
    name: str
    plans: list
    wild: "Wild | None" = None
    ground: str = "beard_thin"
    rooms: dict = field(default_factory=dict)          # name -> [(Plan, how often)]: what the game puts against the doors
    ends: list = field(default_factory=list)           # the same, for doors where nothing else fits
    deep: int = 6                                      # how many rooms one after the other

    def every(self) -> list:
        """(what it is, Plan) of all that it can be made of."""
        return [*((f"plan {i + 1}", p) for i, (p, _) in enumerate(self.plans)), *((f"room {n!r} {i + 1}", p) for n, all_ in self.rooms.items() for i, (p, _) in enumerate(all_)), *((f"end {i + 1}", p) for i, (p, _) in enumerate(self.ends))]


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
                "name": b.name, "parent": b.parent, "pivot": b.pivot, "rotation": b.rotation, "locators": b.locators, **({"looks": b.looks} if b.looks else {}),
                "light": b.light, "foot": b.foot, "visible_when": b.visible_when,
                "cubes": [{"origin": c.origin, "size": c.size, "inflate": c.inflate, "rotation": c.rotation,
                           "pivot": c.pivot, "uv": c.uv} for c in b.cubes],
            } for b in m.bones],
        },
        "clips": {n: {"length": c.length, "loop": c.loop, "speed": c.speed, "look": c.look, "tracks": c.tracks, "lights": c.lights,
                      "marks": c.marks, "sounds": c.sounds, "effects": c.effects} for n, c in m.clips.items()},
    }
