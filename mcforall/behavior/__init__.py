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
SHAPES = ("box", "ball", "model", None)
EVENTS = ("used", "hurt", "kill", "target", "calm", "low", "near", "away", "spawn", "every", "day", "night", "hit")
ATTACKS = ("mcforall:melee", "mcforall:breath", "mcforall:throw", "mcforall:attack")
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

    def __post_init__(self):
        def named(v):                                  # a bone goes by its name
            return v.name if hasattr(v, "pivot") else v
        self.params, self.locators = {k: named(v) for k, v in self.params.items()}, tuple(named(v) for v in self.locators)

    def parts(self) -> list:
        """This one, and the steps that it is made of."""
        return [self, *self.params.get("steps", ())]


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
       item=(), use: "str | None" = None, cost: int = 1, gone: bool = False, within: float = 8, below: float = 0.5, every: float = 30, over: float = 5, chance: float = 1.0, cooldown: float = 0,
       when: "str | None" = None) -> Behavior:
    """When something happens, do something. Put as many of these in the list as you like.

    event: "used" (a player uses `item` on it: a name, a list, "empty" for a bare hand, or leave it out for anything), "hurt", "kill",
    "target" and "calm" (it gets an enemy; it has none any more), "low" (its health drops below the share `below`), "near" and "away" (a player
    comes within `within` blocks; the last one leaves), "spawn" (once in its life), "every" (so many seconds), "day", "night", and
    "hit" (something with `body` hits anything faster than `over` blocks per second).
    chance, cooldown in seconds, and when (a flag) decide whether it goes on. use: "consume" takes the item, "wear" wears it
    down, `cost` of them or of its uses: `on("used", item="shard", use="consume", cost=4, drop="lens")` is a trade,
    and `cost=("shard", 4)` says the same in short.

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
    if (isinstance(cost, str) or isinstance(cost, (list, tuple)) and len(cost) == 2) and not item and use is None:
        (item, cost), use = (cost, 1) if isinstance(cost, str) else cost, "consume"
    if not isinstance(cost, int) or not 1 <= cost <= 99:
        raise McfaError(where, f"cost={cost!r} is not possible", 'use 1 to 99, or what it costs: ("amethyst_shard", 4)')
    sets = tuple(_when(where, f).lstrip("!") for f in (flag, toggle) if f)
    return Behavior("mcforall:on", {
        "event": event, "clip": clip, "effect": effect, "sound": sound, "at": at, "flag": flag, "toggle": toggle,
        "drop": [drop.item, drop.least, drop.most, drop.chance, 0] if drop else None, "heal": heal,
        "summon": summon and _names(where, summon, own=True)[0], "count": count, "most": most, "become": become, "run": run and run.lstrip("/"),
        "item": _names(where, item, ("empty",), own=True), "use": use, "cost": cost, "gone": bool(gone), "within": within, "below": below, "every": every, "over": over, "chance": chance, "cooldown": cooldown,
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


def attack(clip: str, *steps, range=None, cooldown: float = 3, at: "str | None" = None, when: "str | None" = None) -> Behavior:
    """An attack that you put together yourself: at the marks of its clip it does what the steps say, each made with `behavior.at(mark, ...)`.

    range: how far away its enemy may be when it begins, in blocks from the locator `at`: the most, or (least, most). Default: what the steps can reach.
    cooldown: seconds after the clip before it does this again. at: the locator that things leave from, and the middle of what happens around it (default: its own middle).
    A jump that shakes the ground: `attack("slam", at("up", leap=True, until="down"), at("down", radius=4, damage=8, push=12, lift=8, effect=fx.wave(4)))`.
    A strike that can be seen coming: `attack("call", at("aim", to="spot", effect=fx.circle(2)), at("hit", to="spot", radius=2, damage=9, effect=fx.lightning()))`.
    """
    where = "behavior.attack"
    if not steps or not all(isinstance(s, Behavior) and s.type == "mcforall:step" for s in steps):
        raise McfaError(where, "it has no steps" if not steps else f"{next(s for s in steps if getattr(s, 'type', None) != 'mcforall:step')!r} is not a step",
                        'give what it does, for example behavior.at("hit", radius=3, damage=6)')
    if range is None:
        around = [s.params["radius"] for s in steps if s.params["to"] == "self" and s.params["radius"] and not s.params["dash"]]
        far = 16 if any(s.params["to"] != "self" or s.params["dash"] for s in steps) or not around else max(around) * 0.8
        range = (0, far)
    near, far = range if isinstance(range, (list, tuple)) and len(range) == 2 else (0, range)
    if not all(isinstance(v, (int, float)) for v in (near, far)) or not 0 <= near < far <= 128:
        raise McfaError(where, f"range={range!r} is not possible", "use the most, or (least, most), in blocks up to 128")
    return Behavior("mcforall:attack", {"clip": clip, "at": at, "range": [near, far], "cooldown": cooldown, "when": _when(where, when), "steps": list(steps)}, (clip,),
                    tuple(n for n in (at, *(s.params["from"] for s in steps)) if n), sets=tuple(n for s in steps for n in s.sets))


def at(mark, to: "str | None" = None, effect=None, at: "str | None" = None, ray=None, sound=None, damage: float = 0, heal: float = 0, burn: float = 0, inflict=(), push: float = 0,
       lift: float = 0, radius: float = 0, throw: "str | None" = None, speed: float = 24, spread: float = 0, summon: "str | None" = None, count: int = 1, most: int = 8, teleport: bool = False,
       leap: bool = False, dash: float = 0, until: "str | None" = None, every: float = 0, flag: "str | None" = None, run: "str | None" = None) -> Behavior:
    """One step of behavior.attack: what happens at a mark of its clip, a name or a list of names.

    to: who or what it is for: "target", its enemy, as long as no wall is in between; "self"; or "spot", the ground where its enemy stood when the clip began, so
    who keeps moving gets away. Default: "target" for what needs one, and "self" for a radius, a dash, and what it does to itself (heal, summon, flag, sounds). radius:
    everyone within so many blocks around that place instead; around itself that is around the locator.

    What it does, all that you give: effect: a name or `fx...`. at: where that comes out: a locator, and it goes to the target; "spot", the place that it is for; or
    "feet", on the ground there. Default: the ground for "spot" and for a radius around itself, the target for "target", else the locator of the attack. A thing that is thrown and a ray
    leave from the locator too. ray: an effect that comes in a row from there to the target: a small `fx.burst(...)` becomes a beam. sound: a name or `sound...`.
    damage, heal: points, two for a heart. burn: seconds on fire. inflict: `("poison", 5, 2)`, as in melee; on "self" a strength of its own, such as `("speed", 6, 2)`.
    push: blocks per second away from it, below 0 towards it. lift: the same, straight up. throw: `count` of an entity, in an arc to the target at `speed` blocks per second and up to `spread`
    degrees aside: one of this mod, such as a bomb with body(), or "arrow", "snowball", "small_fireball". summon: `count` creatures that fight along, while fewer than `most` are
    within 32 blocks. teleport: it goes there itself; behind its target when there is room. flag: on ("angry") or off ("!angry"). run: a command, as this creature at that place.

    until: another mark, up to which it goes on. leap: it jumps, and comes down at the target or the spot exactly at that mark. dash: it runs at so many blocks per second, straight
    to where its target was at the start. Something that flies or swims does those two only on the ground. With a radius everyone who comes that near in the meantime is touched once; with `every`, all of it happens again and again,
    so many seconds apart: a beam, a rain of arrows. The game itself counts at most two blows per second on one creature.
    It does nothing to its rider, to friends, or to creatures of its own mod that it does not fight. Players on Bedrock see and feel the same.
    """
    where = "behavior.at"
    marks = [mark] if isinstance(mark, str) else list(mark)
    if not marks or not all(isinstance(m, str) and m for m in marks):
        raise McfaError(where, f"{mark!r} is not a mark", 'use the name of a mark of the clip, such as "hit", or a list of names')
    aims = teleport or ray is not None or throw or leap or at == "spot" or (damage or burn or inflict or push or lift) and not radius
    to = to or ("self" if dash or not aims else "target")
    if to not in ("target", "self", "spot"):
        raise McfaError(where, f"to={to!r} is not known", 'use "target", "self" or "spot"')
    if (leap or dash or every) and not until:
        raise McfaError(where, f"{'leap' if leap else 'dash' if dash else 'every'} goes on for a while", 'say until which mark: until="land"')
    if leap and (to == "self" or damage or burn or push or lift or radius or inflict or dash):
        raise McfaError(where, "a leap goes to its target or to the spot, and does nothing else", 'put the blow in a step of its own at the mark where it lands: at("land", radius=3, damage=6)')
    if dash and to == "target":
        raise McfaError(where, "a dash goes to the target by itself", 'leave out to=, and use a radius for whom it runs into')
    if damage and to == "self" and not radius:
        raise McfaError(where, "damage with to='self' would hurt itself", 'use to="target", or a radius for everyone around it')
    if not (leap or dash or flag):
        _something(where, f"at {marks[0]!r}", effect, ray, sound, damage, heal, burn, inflict, push, lift, throw, summon, teleport, run)
    if ray is not None and to == "self" or teleport and to == "self":
        raise McfaError(where, f"{'teleport' if teleport else 'ray'} needs a place to go to", 'use to="target" or to="spot"')
    place = at or ("feet" if to == "spot" or to == "self" and radius else "spot" if to == "target" and not throw and ray is None else "hand")
    flag = _when(where, flag)
    params = {"marks": marks, "until": until, "every": _within(where, "every", every, 0, 60), "to": to, "from": at if at not in (None, "spot", "feet") else None, "leap": bool(leap),
              "dash": _within(where, "dash", dash, -100, 100), "flag": flag}
    return _deed(where, "mcforall:step", params, effect, place if place in ("spot", "feet") else "hand", ray, sound, damage, heal, burn, inflict, push, lift, throw, speed, spread, summon, count, most,
                teleport, run, radius, sets=(flag.lstrip("!"),) if flag else ())


def _something(where: str, moment: str, *given) -> None:
    if not any(g is not None and g != 0 and g != () and g is not False for g in given):
        raise McfaError(where, f"nothing happens {moment}", "give effect, ray, sound, damage, heal, burn, inflict, push, lift, throw, summon, teleport or run")


def _within(where: str, name: str, value, low: float, high: float):
    if not isinstance(value, (int, float)) or not low <= value <= high:
        raise McfaError(where, f"{name}={value!r} is not possible", f"use a number from {low} to {high}")
    return value


def _deed(where: str, type: str, params: dict, effect, at, ray, sound, damage, heal, burn, inflict, push, lift, throw, speed, spread, summon, count, most, teleport, run, radius, sets=()) -> Behavior:
    """What an item and an attack have in common: things that somebody does at one moment. Not for content files."""
    for name, value, low, high in (("damage", damage, 0, 1000), ("heal", heal, 0, 1000), ("burn", burn, 0, 600), ("push", push, -100, 100), ("lift", lift, -100, 100),
                                   ("speed", speed, 0, 200), ("radius", radius, 0, 32), ("spread", spread, 0, 90), ("count", count, 1, 32), ("most", most, 1, 64)):
        _within(where, name, value, low, high)
    return Behavior(type, {**params, "effect": effect, "at": at, "ray": ray, "sound": sound, "damage": damage, "heal": heal, "burn": burn, "inflict": _inflict(where, inflict),
                           "push": push, "lift": lift, "throw": throw and _names(where, throw, own=True)[0], "speed": speed, "summon": summon and _names(where, summon, own=True)[0],
                           "count": count, "most": most, "teleport": bool(teleport), "run": run and run.lstrip("/"), "radius": radius, "spread": spread},
                    effects=("effect", "ray"), sounds=("sound",), kinds=("throw", "summon"), sets=sets)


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
         shape="box", material="stone", density: "float | None" = None, drag: "float | None" = None, hurt: float = 0, knock=None,
         hang: "str | None" = None, axis=None, spring: float = 0, damping: float = 0.15, knockback: float = 1, pushed: bool = False) -> Behavior:
    """Physics instead of a will of its own: it falls, tumbles, bounces, rolls, stacks, floats and lies still.

    shape: "box" tumbles over its corners and comes to rest on a side, "ball" rolls; both as large as the hitbox, so put the
    model around the middle of it. (width, height, depth) in blocks is a box of another size, such as a trunk. "model" has the shape of the
    model itself, in a few boxes: a table stands on its legs and a hammer falls on its head. None stays upright: then its clips "walk" (as fast as their
    `speed` says) and "fly" have to show that it rolls. material: a name from physics.MATERIALS, such as stone, metal, wood, ice or rubber. bounce,
    friction, density, drag: change one number of the material, see physics.Material. gravity: blocks per second per second.
    life: seconds until it is gone (0: it stays). hurt: damage to whoever is in its way when it goes faster than hit_speed blocks per second; it throws them aside and goes
    on. on_hit: an effect (a name, or fx.explosion(...)) when it hits a block or a creature that fast; it is gone then. For anything else there is `on("hit", ...)`.
    knock: the sound of a blow, a name or `sound...`; None is that of the material, False is silent.
    hang: a locator that stays where it is while the rest swings: a lamp on its chain, a bell, a wrecking ball, a sign. axis: "x", "y" or "z", or a line such as (1, 0, 0): it
    turns only around that, as a door ("y"), a wheel or a swing ("x"). spring: how many times per second it wants to go back to how it was, for a post that sways or a door that
    closes; 0 does not. damping: 0 swings on and on, 1 stops at once.
    knockback: how hard a blow moves it, at the place where it is hit: 1 is what a fist can do to something of its weight, so a crate slides, a small stone jumps and a rock stays where it is;
    0 is never. pushed: True lets whoever walks into it push it along, such as a ball. Try numbers in the game with `/mcfa physics`."""
    where, size = "behavior.body", None
    if isinstance(shape, (tuple, list)):
        if len(shape) != 3 or not all(isinstance(v, (int, float)) and 0.05 <= v <= 16 for v in shape):
            raise McfaError(where, f"shape={shape!r} is not possible", "give (width, height, depth) in blocks, 0.05 to 16 each")
        shape, size = "box", tuple(float(v) for v in shape)
    if shape not in SHAPES:
        raise McfaError(where, f"unknown shape {shape!r}", 'use "box", "ball", "model", (width, height, depth) or None')
    if hang is None and (axis is not None or spring):
        raise McfaError(where, "only something that hangs has an axis or a spring", 'give hang="hook", a locator of the model that stays in its place')
    if hang is not None and shape is None:
        raise McfaError(where, "without a shape it stays upright, so it cannot swing", 'leave shape out, or use "model"')
    if isinstance(axis, str) or axis is not None and (len(axis) != 3 or not any(axis)):
        if axis not in ("x", "y", "z"):
            raise McfaError(where, f"axis={axis!r} is not a line", 'use "x", "y", "z" or a direction such as (1, 0, 0)')
        axis = tuple(float(axis == k) for k in "xyz")
    for name, value, high in (("spring", spring, 10), ("damping", damping, 5), ("hurt", hurt, 1000), ("knockback", knockback, 20)):
        if not 0 <= value <= high:
            raise McfaError(where, f"{name}={value!r} is not possible", f"use 0 to {high}")
    m = _material(material, bounce, friction, density, drag)
    return Behavior("mcforall:body", {
        "bounce": m.bounce, "friction": m.friction, "gravity": gravity, "life": life, "on_hit": on_hit, "hit_speed": hit_speed, "shape": shape, "size": size, "density": m.density,
        "drag": m.drag, "hurt": hurt, "knock": None if knock is False else knock or m.sound, "hang": hang, "axis": axis and list(axis), "spring": spring, "damping": damping, "knockback": knockback, "pushed": bool(pushed)},
        locators=(hang,) if hang else (), effects=("on_hit",), sounds=("knock",))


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


__all__ = ["Behavior", "Hitbox", "at", "attack", "body", "boss", "breath", "drop", "flee", "fly", "hitbox", "hunt", "java", "lure", "melee", "on", "ride", "scatter", "swim", "tame", "throw",
           "voice", "wander", "wild"]
