"""What a creature does: walking around, fighting, flying, being ridden, and hitboxes for its body parts.

Every behavior is data that the runtime turns into goals on the server. Attacks do their damage at the marks of their
clip, wherever the clip puts the locator `at`, so what you see is what hits.
"""
from dataclasses import dataclass, field

from ..errors import McfaError
from ..materials import material as _material

PLAYERS = ("always", "hurt", "never")
SHAPES = ("box", "ball", None)


@dataclass
class Behavior:
    """One entry of `behavior=[...]` in `mod.entity`. type: a name that the runtime or your own Java code registers."""
    type: str
    params: dict = field(default_factory=dict)
    clips: tuple = ()                                  # clips that it plays, for the checks
    locators: tuple = ()
    effects: tuple = ()                                # params that name an effect, or are one
    entities: tuple = ()                               # params that name an entity


@dataclass
class Hitbox:
    """A box that follows bones. damage: what a blow on it counts for, 2 is double. size: (width, height) in blocks."""
    name: str
    bones: list
    damage: float = 1.0
    size: "tuple[float, float] | None" = None


def wander(speed: float = 1.0, fly: float = 0.0) -> Behavior:
    """Walk around and look about. fly: how often it goes for a flight of its own, 0 to 1 (needs fly())."""
    return Behavior("mcforall:wander", {"speed": speed, "fly": fly})


def hunt(players: str = "hurt") -> Behavior:
    """Choose targets. players: "always" attacks players nearby, "hurt" only those who hurt it, "never" none."""
    if players not in PLAYERS:
        raise McfaError("behavior.hunt", f"players={players!r} is not known", f"use {', '.join(PLAYERS)}")
    return Behavior("mcforall:hunt", {"players": players})


def melee(clip: str, damage: float = 6, reach: float = 2.0, at: "str | None" = None, cooldown: float = 1.5, knockback: float = 0.5) -> Behavior:
    """A bite or blow with its own clip. At the clip's mark "hit" everything within `reach` blocks of the locator `at`
    (the mouth, a claw) is hurt. cooldown: seconds after the clip before it bites again."""
    return Behavior("mcforall:melee", {"clip": clip, "damage": damage, "reach": reach, "at": at, "cooldown": cooldown,
                                       "knockback": knockback}, (clip,), (at,) if at else ())


def breath(clip: str, damage: float = 3, range: float = 9, angle: float = 18, at: "str | None" = None, burn: float = 0,
           cooldown: float = 5, start: str = "fire", stop: str = "stop") -> Behavior:
    """Fire, frost or poison from the locator `at`: between the marks `start` and `stop` of its clip (or the whole
    clip) it hurts everything in a cone of `angle` degrees and `range` blocks, where the locator looks. burn: seconds on fire."""
    return Behavior("mcforall:breath", {"clip": clip, "damage": damage, "range": range, "angle": angle, "at": at, "burn": burn,
                                        "cooldown": cooldown, "from": start, "to": stop}, (clip,), (at,) if at else ())


def fly(takeoff: "str | None" = None, land: "str | None" = None, speed: float = 12, turn: float = 120, low: float = 4, high: float = 14) -> Behavior:
    """Flying. takeoff, land: clips; the mark "lift" leaves the ground and "touch" ends the flight. speed: blocks per
    second. turn: degrees per second. low, high: blocks above the ground. It plays the moves "fly" and "hover"."""
    clips = tuple(c for c in (takeoff, land) if c)
    return Behavior("mcforall:fly", {"takeoff": takeoff, "land": land, "speed": speed, "turn": turn, "low": low, "high": high}, clips)


def ride(item: "str | None" = "minecraft:saddle", walk: float = 5, fly: float = 0, turn: float = 140, attack: "str | None" = None) -> Behavior:
    """Riding on the seats of the entity. item: what a player uses on it to make it theirs (None: anyone rides it).
    walk, fly: blocks per second (fly 0: the speed of fly()). turn: degrees per second. attack: a clip that a swing of
    the rider's arm plays, such as a breath. Keys: forward and back, jump to take off and climb, back in the air to sink
    and land, sprint for speed, sneak to get off."""
    return Behavior("mcforall:ride", {"item": item, "walk": walk, "fly": fly, "turn": turn, "attack": attack}, (attack,) if attack else ())


def throw(clip: str, what: str, at: "str | None" = None, speed: float = 16, range: float = 20, cooldown: float = 3, spread: float = 0.0) -> Behavior:
    """Throw an entity with the behavior body(), such as a rock: at the mark "throw" of its clip it leaves the locator `at`
    in an arc that ends at the target. what: its name. speed: blocks per second. spread: degrees that it may miss."""
    return Behavior("mcforall:throw", {"clip": clip, "what": what, "at": at, "speed": speed, "range": range, "cooldown": cooldown,
                                       "spread": spread}, (clip,), (at,) if at else (), entities=("what",))


def body(bounce: "float | None" = None, friction: "float | None" = None, gravity: float = 22, life: float = 20, on_hit=None, hit_speed: float = 5,
         shape: "str | None" = "box", material="stone", density: "float | None" = None, drag: "float | None" = None) -> Behavior:
    """Physics instead of a will of its own: it falls, tumbles, bounces, rolls, lies still, and moves when it is hit.

    shape: "box" tumbles over its corners and comes to rest on a side, "ball" rolls; both as large as the hitbox, so put the
    model around the middle of it. None stays upright: then its clips "walk" (as fast as their `speed` says) and "fly" have
    to show that it rolls. material: a name from physics.MATERIALS, such as stone, metal, wood, ice or rubber. bounce,
    friction, density, drag: change one number of the material, see physics.Material. gravity: blocks per second per second.
    life: seconds until it is gone (0: it stays). on_hit: an effect (a name, or fx.explosion(...)) when it hits a block or a
    creature faster than hit_speed blocks per second; it is gone then. Try numbers in the game with `/mcfa physics`."""
    if shape not in SHAPES:
        raise McfaError("behavior.body", f"unknown shape {shape!r}", 'use "box", "ball" or None')
    m = _material(material, bounce, friction, density, drag)
    return Behavior("mcforall:body", {"bounce": m.bounce, "friction": m.friction, "gravity": gravity, "life": life, "on_hit": on_hit,
                                      "hit_speed": hit_speed, "shape": shape, "density": m.density, "drag": m.drag}, effects=("on_hit",))


def java(type: str, **params) -> Behavior:
    """A behavior from your own Java code, registered with `Behaviors.register("my_mod:charge", ...)`."""
    if ":" not in type:
        raise McfaError("behavior.java", f"{type!r} has no namespace", 'use "my_mod:name"')
    return Behavior(type, params)


def hitbox(name: str, bones, damage: float = 1.0, size: "tuple[float, float] | None" = None) -> Hitbox:
    """A hitbox that follows a bone, one per bone in a list: hitbox("tail", tail). Its size comes from the
    boxes of the bone and the bones below it that no other hitbox has. damage: 1.5 counts a blow 1.5 times."""
    if damage <= 0:
        raise McfaError(f"hitbox {name!r}", f"damage {damage} is not possible", "use a number above 0")
    single = isinstance(bones, str) or hasattr(bones, "box")
    names = [getattr(b, "name", b) for b in ([bones] if single else list(bones))]
    return Hitbox(name, names, float(damage), size)


__all__ = ["Behavior", "Hitbox", "body", "breath", "fly", "hitbox", "hunt", "java", "melee", "ride", "throw", "wander"]
