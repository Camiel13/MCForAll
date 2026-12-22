"""What a creature does: walking around, fighting, flying, being ridden or tamed, and what happens when something happens to it.

Every behavior is data that the runtime turns into goals on the server. Attacks do their damage at the marks of their
clip, wherever the clip puts the locator `at`, so what you see is what hits. Most behaviors take `when`: a flag such as
"angry", or "!angry", that has to be on, or off. `on(...)` sets flags, so a few blocks together make phases and moods.

Lists of items, creatures and biomes take names of the game with or without "minecraft:", and tags with "#".
"""
import re
from dataclasses import dataclass, field

from ..errors import McfaError
from ..materials import material as _material
from ..model.ir import Drop, Voice, Wild

PLAYERS = ("always", "hurt", "never")
SHAPES = ("box", "ball", None)
EVENTS = ("used", "hurt", "kill", "target", "calm", "low", "near", "away", "spawn", "every", "day", "night")
BAR_COLORS = ("pink", "blue", "red", "green", "yellow", "purple", "white")


@dataclass
class Behavior:
    """One entry of `behavior=[...]` in `mod.entity`. type: a name that the runtime or your own Java code registers."""
    type: str
    params: dict = field(default_factory=dict)
    clips: tuple = ()                                  # clips that it plays, for the checks
    locators: tuple = ()
    effects: tuple = ()                                # params that name an effect, or are one
    entities: tuple = ()                               # params that name an entity
    sounds: tuple = ()                                 # params that name a sound, or are one
    kinds: tuple = ()                                  # params that name any creature: of this mod, of the game, or a tag
    items: tuple = ()                                  # the same for items
    sets: tuple = ()                                   # flags that it changes


@dataclass
class Hitbox:
    """A box that follows bones. damage: what a blow on it counts for, 2 is double. size: (width, height) in blocks."""
    name: str
    bones: list
    damage: float = 1.0
    size: "tuple[float, float] | None" = None


def _names(where: str, names, words=(), own: bool = False) -> list[str]:
    """Ids and tags, with the namespace of the game when they have none. words: names with a meaning of their own.
    own: a name without a namespace may be of this mod, so it stays as it is until the build."""
    out = []
    for n in [names] if isinstance(names, str) else list(names):
        if not isinstance(n, str) or not re.fullmatch(r"#?([a-z0-9_.-]+:)?[a-z0-9_./-]+", n):
            raise McfaError(where, f"{n!r} is not a name of the game", 'use for example "minecraft:bone", or a tag such as "#minecraft:wool"')
        if n not in words and ":" not in n and not (own and n[0] != "#"):
            n = f"#minecraft:{n[1:]}" if n[0] == "#" else f"minecraft:{n}"
        out.append(n)
    return out


def _when(where: str, when: "str | None") -> "str | None":
    if when is not None and not re.fullmatch(r"!?[a-z][a-z0-9_]*", when):
        raise McfaError(where, f"when={when!r} is not a flag", 'use a name such as "angry", or "!angry" for when it is off')
    return when


def _inflict(where: str, inflict) -> list:
    """(effect, seconds) or (effect, seconds, level), or a list of those."""
    if not inflict:
        return []
    out = []
    for one in [inflict] if isinstance(inflict[0], str) else inflict:
        if len(one) not in (2, 3) or not 0 < one[1] <= 3600 or len(one) == 3 and not 1 <= one[2] <= 10:
            raise McfaError(where, f"inflict={one!r} is not possible", 'use (effect, seconds) or (effect, seconds, level), for example ("poison", 5)')
        out.append([_names(where, one[0])[0], one[1], one[2] if len(one) == 3 else 1])
    return out


def wander(speed: float = 1.0, fly: float = 0.0, swim: float = 0.5, when: "str | None" = None) -> Behavior:
    """Walk around and look about. fly: how often it goes for a flight of its own, 0 to 1 (needs fly()). swim: with swim(), how much of its time it is
    in the water when it can walk as well: 1 never leaves it by itself."""
    return Behavior("mcforall:wander", {"speed": speed, "fly": fly, "swim": swim, "when": _when("behavior.wander", when)})


def hunt(players: str = "hurt", also=(), within: "float | None" = None, when: "str | None" = None) -> Behavior:
    """Choose targets. players: "always" attacks players nearby, "hurt" only those who hurt it, "never" none. also: other
    creatures that it attacks when it sees them, such as `["sheep", "#undead"]` or an entity of this mod. within: blocks that it looks, and follows (default 32)."""
    if players not in PLAYERS:
        raise McfaError("behavior.hunt", f"players={players!r} is not known", f"use {', '.join(PLAYERS)}")
    if within is not None and not (isinstance(within, (int, float)) and 1 <= within <= 128):
        raise McfaError("behavior.hunt", f"within={within!r} is not possible", "use 1 to 128 blocks")
    return Behavior("mcforall:hunt", {"players": players, "also": _names("behavior.hunt", also, own=True), "within": within, "when": _when("behavior.hunt", when)}, kinds=("also",))


def flee(of=(), within: float = 8, hurt: bool = True, speed: float = 1.5, when: "str | None" = None) -> Behavior:
    """Run away, or fly when it has fly(). hurt: from whoever hurt it. of: also from these when they come within `within` blocks and
    it sees them, such as `["players", "wolf"]`; who sneaks gets closer. speed: times its walking speed."""
    return Behavior("mcforall:flee", {"of": _names("behavior.flee", of, ("players",), own=True), "within": within, "hurt": hurt, "speed": speed,
                                      "when": _when("behavior.flee", when)}, kinds=("of",))


def lure(item, speed: float = 1.2, when: "str | None" = None) -> Behavior:
    """Come to a player who holds one of these items, such as "wheat" or `["carrot", "#flowers"]`."""
    return Behavior("mcforall:lure", {"item": _names("behavior.lure", item, ("empty",), own=True), "speed": speed, "when": _when("behavior.lure", when)}, items=("item",))


def tame(item, chance: float = 0.33, follow: float = 1.3, sit: "str | None" = None, defend: bool = True) -> Behavior:
    """A player makes it theirs by using one of these items on it; each one works with this chance. Then its flag "tame" is on, so a
    collar can be `visible_when="tame"`. It follows its owner at `follow` times its speed (0: it stays), and appears beside them when
    they are far away. sit: a looping clip; the owner lets it sit and stand with an empty hand, sneaking when it has ride() too, and
    the flag "sitting" is on meanwhile. defend: with attacks, it fights who fights its owner."""
    return Behavior("mcforall:tame", {"item": _names("behavior.tame", item, own=True), "chance": chance, "follow": follow, "sit": sit, "defend": defend},
                    (sit,) if sit else (), sets=("tame", "sitting") if sit else ("tame",), items=("item",))


def boss(color: str = "purple", within: float = 40, parts: int = 1, when: "str | None" = None) -> Behavior:
    """A bar with its name and health, for everyone within so many blocks. parts: 1, or notches at 6, 10, 12 or 20."""
    if color not in BAR_COLORS or parts not in (1, 6, 10, 12, 20):
        raise McfaError("behavior.boss", f"color={color!r}, parts={parts!r} is not possible", f"colors: {', '.join(BAR_COLORS)}; parts: 1, 6, 10, 12, 20")
    return Behavior("mcforall:boss", {"color": color, "within": within, "parts": parts, "when": _when("behavior.boss", when)})


def on(event: str, clip: "str | None" = None, effect=None, sound=None, at: "str | None" = None, flag: "str | None" = None, toggle: "str | None" = None,
       drop=None, heal: float = 0, summon: "str | None" = None, count: int = 1, most: int = 8, become: "str | None" = None, run: "str | None" = None,
       item=(), use: "str | None" = None, cost: int = 1, gone: bool = False, within: float = 8, below: float = 0.5, every: float = 30, chance: float = 1.0, cooldown: float = 0,
       when: "str | None" = None) -> Behavior:
    """When something happens, do something. Put as many of these in the list as you like.

    event: "used" (a player uses `item` on it: a name, a list, "empty" for a bare hand, or leave it out for anything), "hurt", "kill",
    "target" and "calm" (it gets an enemy; it has none any more), "low" (its health drops below the share `below`), "near" and "away" (a player
    comes within `within` blocks; the last one leaves), "spawn" (once in its life), "every" (so many seconds), "day" and "night".
    chance, cooldown in seconds, and when (a flag) decide whether it goes on. use: "consume" takes the item, "wear" wears it
    down, `cost` of them or of its uses: `on("used", item="shard", use="consume", cost=4, drop="lens")` is a trade.

    What it does, all that you give: clip: play it. effect: a name or `fx...`, and sound: a name or `sound...`, at the locator `at` or its middle.
    flag: turn one on ("angry") or off ("!angry"); toggle: the other way around. Bones, lights and other behaviors can depend on it. drop: `drop(...)`.
    heal: health points. summon: `count` creatures beside it, while there are fewer than `most` within 32 blocks. become: turn into
    another entity of this mod, which keeps its owner and name: a creature that grows, a chest that bites, a troll that turns to stone. gone: it disappears, as something that is picked. run: a command, as this creature and without output.
    """
    where = "behavior.on"
    if event not in EVENTS:
        raise McfaError(where, f"there is no event {event!r}", f"use {', '.join(EVENTS)}")
    if use not in (None, "consume", "wear"):
        raise McfaError(where, f"use={use!r} is not known", 'use "consume" or "wear", or leave it out')
    if isinstance(drop, str):
        drop = Drop(_names(where, drop, own=True)[0])
    if drop is not None and not isinstance(drop, Drop):
        raise McfaError(where, f"drop={drop!r} is not something to drop", 'use a name such as "bone", or behavior.drop("bone", (1, 3))')
    if not any(x is not None for x in (clip, effect, sound, flag, toggle, drop, summon, become, run)) and not heal and not gone:
        raise McfaError(where, f"nothing happens on {event!r}", "give clip, effect, sound, flag, toggle, drop, heal, summon, become, gone or run")
    if not isinstance(cost, int) or not 1 <= cost <= 99:
        raise McfaError(where, f"cost={cost!r} is not possible", "use 1 to 99")
    sets = tuple(_when(where, f).lstrip("!") for f in (flag, toggle) if f)
    return Behavior("mcforall:on", {
        "event": event, "clip": clip, "effect": effect, "sound": sound, "at": at, "flag": flag, "toggle": toggle,
        "drop": [drop.item, drop.least, drop.most, drop.chance, 0] if drop else None, "heal": heal,
        "summon": summon and _names(where, summon, own=True)[0], "count": count, "most": most, "become": become, "run": run and run.lstrip("/"),
        "item": _names(where, item, ("empty",), own=True), "use": use, "cost": cost, "gone": bool(gone), "within": within, "below": below, "every": every, "chance": chance, "cooldown": cooldown,
        "when": _when(where, when)}, (clip,) if clip else (), (at,) if at else (), effects=("effect",), sounds=("sound",), kinds=("summon", "become"), items=("item",), sets=sets)


def melee(clip: str, damage: float = 6, reach: float = 2.0, at: "str | None" = None, cooldown: float = 1.5, knockback: float = 0.5, inflict=(),
          when: "str | None" = None) -> Behavior:
    """A bite or blow with its own clip. At the clip's mark "hit" everything within `reach` blocks of the locator `at`
    (the mouth, a claw) is hurt. cooldown: seconds after the clip before it bites again. inflict: an effect of the game on whom it
    hits, `("poison", 5)` for 5 seconds or `("slowness", 3, 2)` for level 2, or a list of those."""
    return Behavior("mcforall:melee", {"clip": clip, "damage": damage, "reach": reach, "at": at, "cooldown": cooldown, "knockback": knockback,
                                       "inflict": _inflict("behavior.melee", inflict), "when": _when("behavior.melee", when)}, (clip,), (at,) if at else ())


def breath(clip: str, damage: float = 3, range: float = 9, angle: float = 18, at: "str | None" = None, burn: float = 0,
           cooldown: float = 5, start: str = "fire", stop: str = "stop", inflict=(), when: "str | None" = None) -> Behavior:
    """Fire, frost or poison from the locator `at`: between the marks `start` and `stop` of its clip (or the whole
    clip) it hurts everything in a cone of `angle` degrees and `range` blocks, where the locator looks. burn: seconds on fire.
    inflict: as for melee()."""
    return Behavior("mcforall:breath", {"clip": clip, "damage": damage, "range": range, "angle": angle, "at": at, "burn": burn,
                                        "cooldown": cooldown, "from": start, "to": stop, "inflict": _inflict("behavior.breath", inflict),
                                        "when": _when("behavior.breath", when)}, (clip,), (at,) if at else ())


def fly(takeoff: "str | None" = None, land: "str | None" = None, speed: float = 12, turn: float = 120, low: float = 4, high: float = 14) -> Behavior:
    """Flying. takeoff, land: clips; the mark "lift" leaves the ground and "touch" ends the flight. speed: blocks per
    second. turn: degrees per second. low, high: blocks above the ground. It plays the moves "fly" and "hover"."""
    clips = tuple(c for c in (takeoff, land) if c)
    return Behavior("mcforall:fly", {"takeoff": takeoff, "land": land, "speed": speed, "turn": turn, "low": low, "high": high}, clips)


def swim(speed: float = 4, turn: float = 180, surface: bool = False, sink: float = 0.4, land: str = "walk") -> Behavior:
    """Swimming: fish, ducks, crocodiles, sea monsters, boats. In water it goes in every direction and plays the moves "swim" and "float"; it never drowns.

    speed: blocks per second. turn: degrees per second. surface: it stays on top of the water, with `sink` of its height below. land: what it does there: "walk"
    (it also climbs ashore), "gasp" (a fish: it jumps about and dies after a while) or "stay" (a boat). With wander(), hunt(), melee(), flee(), lure(), tame() and
    ride() it does all of that in the water too. For one that lives there: `wild=behavior.wild(["#is_ocean"], place="water")`."""
    if land not in ("walk", "gasp", "stay"):
        raise McfaError("behavior.swim", f"land={land!r} is not known", 'use "walk", "gasp" or "stay"')
    if not 0.05 <= sink <= 0.95 or not 0.2 <= speed <= 40:
        raise McfaError("behavior.swim", f"speed={speed}, sink={sink} is not possible", "use a speed of 0.2 to 40, and a sink of 0.05 to 0.95")
    return Behavior("mcforall:swim", {"speed": speed, "turn": turn, "surface": bool(surface), "sink": sink, "land": land})


def ride(item: "str | None" = "minecraft:saddle", walk: float = 5, fly: float = 0, turn: float = 140, attack: "str | None" = None, swim: float = 0) -> Behavior:
    """Riding on the seats of the entity. item: what a player uses on it to make it theirs (None: anyone rides it).
    walk, fly, swim: blocks per second (0 for fly and swim: the speed of fly() and swim()). turn: degrees per second. attack: a clip that a swing of
    the rider's arm plays, such as a breath. Keys: forward and back, jump to take off and climb, back in the air to sink
    and land, sprint for speed, sneak to get off."""
    return Behavior("mcforall:ride", {"item": item, "walk": walk, "fly": fly, "swim": swim, "turn": turn, "attack": attack}, (attack,) if attack else (), sets=("saddled",), items=("item",))


def throw(clip: str, what: str, at: "str | None" = None, speed: float = 16, range: float = 20, cooldown: float = 3, spread: float = 0.0,
          when: "str | None" = None) -> Behavior:
    """Throw an entity with the behavior body(), such as a rock: at the mark "throw" of its clip it leaves the locator `at`
    in an arc that ends at the target. what: its name. speed: blocks per second. spread: degrees that it may miss."""
    return Behavior("mcforall:throw", {"clip": clip, "what": what, "at": at, "speed": speed, "range": range, "cooldown": cooldown,
                                       "spread": spread, "when": _when("behavior.throw", when)}, (clip,), (at,) if at else (), entities=("what",))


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


def voice(ambient=None, hurt=None, death=None, step=None, every: float = 8, volume: float = 1.0, pitch: float = 1.0) -> Voice:
    """The sounds of a creature, for `mod.entity(voice=...)`: what it says now and then, when it is hurt, when it dies and at every step.

    Each one is a name of `mod.sound`, a sound of the game such as "entity.wolf.growl", a sound from `mcforall.sound`, or a list of
    those to pick from. None: as in vanilla. step=False: no steps, for something that flies, rolls or has steps in its clip.
    every: seconds between two calls, about. pitch: 0.5 is twice as low; every call differs a little by itself."""
    if not 0.5 <= pitch <= 2 or not 0 < volume <= 4 or every <= 0:
        raise McfaError("behavior.voice", f"every={every}, volume={volume}, pitch={pitch} is not possible", "pitch 0.5 to 2, volume up to 4")
    return Voice(ambient, hurt, death, step or None, step is False, float(every), float(volume), float(pitch))


def drop(item: str, count=1, chance: float = 1.0, looting: int = 0) -> Drop:
    """Something that it leaves behind, for `mod.entity(drops=[...])` and `on(drop=...)`. count: a number, or (least, most).
    chance: 0 to 1. looting: how many more at most for every level of that enchantment."""
    least, most = (count, count) if isinstance(count, int) else count
    if not 0 <= least <= most <= 640 or not 0 < chance <= 1 or not 0 <= looting <= 64:
        raise McfaError("behavior.drop", f"count={count!r}, chance={chance!r}, looting={looting!r} is not possible", "use a number or (least, most), and a chance above 0 and up to 1")
    return Drop(_names("behavior.drop", item, own=True)[0], int(least), int(most), float(chance), int(looting))



def wild(biomes, weight: int = 10, group=(1, 3), kind: str = "animal", light: "str | None" = None, height=(-64, 320), place: str = "land") -> Wild:
    """Let it appear by itself, for `mod.entity(wild=...)`. biomes: such as `["plains", "#is_forest"]`. weight: how often, next to the
    others there: a cow has 8, a zombie 95. group: (least, most) that come together. kind: "animal" comes with new land and stays, "monster"
    comes near players, goes away far from them and is not there in Peaceful. light: "bright", "dark" or "any" (default: bright for animals,
    dark for monsters, any in water). height: (lowest, highest) block. place: "land" or "water"; an animal in water goes away far from players, as fish do. `/mcfa wild <entity>` in the game says where it lives."""
    if kind not in ("animal", "monster"):
        raise McfaError("behavior.wild", f"kind={kind!r} is not known", 'use "animal" or "monster"')
    if place not in ("land", "water"):
        raise McfaError("behavior.wild", f"place={place!r} is not known", 'use "land" or "water"')
    light = light or ("any" if place == "water" else "dark" if kind == "monster" else "bright")
    least, most = (group, group) if isinstance(group, int) else group
    if light not in ("any", "dark", "bright") or not 1 <= least <= most <= 16 or not 1 <= weight <= 1000 or not height[0] < height[1]:
        raise McfaError("behavior.wild", f"weight={weight!r}, group={group!r}, light={light!r}, height={height!r} is not possible",
                        'weight 1 to 1000, group (least, most) up to 16, light "any", "dark" or "bright", and the lowest height first')
    return Wild(_names("behavior.wild", biomes), int(weight), int(least), int(most), kind == "monster", light, int(height[0]), int(height[1]), place == "water")


def scatter(biomes, chunks: float = 12, group=1, height=(-64, 320), place: str = "land") -> Wild:
    """Let scenery stand in the world by itself, for `mod.scenery(wild=...)`: crystals, plants, statues, nests. It comes with new land: where players were before, it
    does not appear. biomes: such as `["plains", "#is_forest"]`. chunks: it is in one of so many chunks of 16 by 16 blocks; 12 is now and then, 1 is
    everywhere. group: how many stand there, a number or (least, most). height: (lowest, highest) block. place: "land", "cave" or "water" (on the bottom). It looks for a flat
    place as wide as it is. `/mcfa wild <scenery>` in the game says where it stands."""
    where, (least, most) = "behavior.scatter", (group, group) if isinstance(group, int) else group
    if place not in ("land", "cave", "water"):
        raise McfaError(where, f"place={place!r} is not known", 'use "land", "cave" or "water"')
    if not 1 <= chunks <= 100000 or not 1 <= least <= most <= 16 or not height[0] < height[1]:
        raise McfaError(where, f"chunks={chunks!r}, group={group!r}, height={height!r} is not possible", "use 1 to 100000 chunks, a group up to 16, and the lowest height first")
    return Wild(_names(where, biomes), 1, int(least), int(most), False, "any", int(height[0]), int(height[1]), place == "water", float(chunks), place == "cave")


__all__ = ["Behavior", "Hitbox", "body", "boss", "breath", "drop", "flee", "fly", "hitbox", "hunt", "java", "lure", "melee", "on", "ride", "scatter", "swim", "tame", "throw",
           "voice", "wander", "wild"]
