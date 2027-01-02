"""What a creature does: walking around, fighting, flying, being ridden or tamed, and what happens when something happens to it.

Every behavior is data that the runtime turns into goals on the server. Attacks do their damage at the marks of their
clip, wherever the clip puts the locator `at`, so what you see is what hits. Most behaviors take `when`: a flag such as
"angry", or "!angry", that has to be on, or off, or a number that it remembers, such as "fed>=3". `on(...)` changes both, so a few blocks together make phases and moods.

Lists of items, creatures and biomes take names of the game with or without "minecraft:", and tags with "#".
"""
import inspect as _inspect
import re
from dataclasses import dataclass, field
from dataclasses import replace as _replace

from ..errors import McfaError
from ..materials import material as _material
from ..model.ir import Drop, Voice, Wild
from . import program as _mind
from .me import Me, Someone

PLAYERS = ("always", "hurt", "never")
SHAPES = ("box", "ball", "model", None)
EVENTS = ("used", "hurt", "kill", "target", "calm", "low", "near", "away", "spawn", "every", "day", "night", "hit", "when", "dying", "battered")
ABOUT = ("used", "hurt", "kill", "target", "near", "away", "dying", "battered")   # events that can be about one player
NAME = r"[a-z][a-z0-9_]*"
SHARED = r"(?:score|team|world)\.(?:[a-z][a-z0-9_-]*\.)?"      # numbers that belong to no creature: of a player, a team or the server, and of which mod
OF_SOMEBODY = ("player.", "score.", "team.")
FILLED = rf"\{{(?:(?:best|time) )?({SHARED}{NAME})\}}"            # a number in a text; {{player}} is a name
ATTACKS = ("mcforall:melee", "mcforall:breath", "mcforall:throw", "mcforall:attack")
DOING = ("is.busy", "is.flying", "is.swimming", "is.fighting")    # conditions that nothing has to turn on
PICKS = ("mix", "other", "turns", "first")
# Ways to fight, as the settings that they stand for
STYLES = {"brute": {"circle": 0, "rest": (0.6, 1.6)},
          "skirmish": {"keep": (3, 6), "circle": 0.9, "rest": (0.2, 0.8)},
          "shoot": {"keep": (7, 13), "circle": 0.5, "rest": (0.4, 1.2)},
          "swoop": {"air": 1, "rest": (0.4, 1.4)},
          "pack": {"keep": (3, 6), "circle": 0.8, "rest": (0.3, 1), "pack": 1}}
OWN = rf"\{{(?:time )?((?:player\.)?{NAME})\}}"                  # the same of the creature itself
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
    think: object = field(default=None, repr=False, compare=False)          # the function of a mind itself, for tests without the game: lab/alone.py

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


def _when(where: str, when: "str | None", player: bool = False, creature: bool = True) -> "str | None":
    """A condition: a flag, "!flag", a number that is compared, or some of those with "&". player: it may be about what is remembered of a player. creature: it may be about what a
    creature is doing."""
    if when is None:
        return None
    parts = [re.sub(r"\s*([<>=!]=|[<>])\s*", r"\1", p.strip()) for p in when.split("&")] if isinstance(when, str) else [""]
    for p in parts:
        if p.startswith(("is.", "!is.")):
            if creature and p.lstrip("!") in DOING:
                continue
            raise McfaError(where, f"when={when!r}: {p.lstrip('!')!r} " + ("is not known" if creature else "is about what a creature does, and this is none"),
                            f"use one of: {', '.join(DOING)}" if creature else "use a flag or a number")
        if not re.fullmatch(rf"!?{NAME}|(player\.|{SHARED})?{NAME}(>=|<=|==|!=|>|<)-?\d{{1,9}}", p):
            raise McfaError(where, f"when={when!r} is not a condition", 'use a flag such as "angry", "!angry" for when it is off, a number such as "fed>=3", or some of those: "angry & fed<3"')
        if p.startswith(OF_SOMEBODY) and not player:
            raise McfaError(where, f"when={when!r} is about a player, and there is none here", f"use it in behavior.on with one of the events {', '.join(ABOUT)}, which can turn on a flag for this")
    return "&".join(parts)


def _place(name: str, where: "str | None", when: "str | None") -> "str | None":
    """The condition of an attack that is only for in the air or only for on the ground."""
    if where is None:
        return _when(name, when)
    if where not in ("air", "ground"):
        raise McfaError(name, f"where={where!r} is not known", 'use "air" or "ground", or leave it out for both')
    if when and "is.flying" in when:
        raise McfaError(name, f"where={where!r} and when={when!r} both say whether it flies", "leave is.flying out of when=")
    return _when(name, ("" if where == "air" else "!") + "is.flying" + (f" & {when}" if when else ""))


def _numbers(where: str, what: str, given, event: str) -> "dict | None":
    """{name: number} of "fed", ("fed", 2) or {"fed": 2}."""
    if given is None:
        return None
    out = {given: 1} if isinstance(given, str) and what == "add" else dict([given]) if isinstance(given, (tuple, list)) and len(given) == 2 and isinstance(given[0], str) else given
    if not isinstance(out, dict) or not out or not all(isinstance(n, str) and re.fullmatch(rf"(player\.|{SHARED})?{NAME}", n) and type(v) is int and abs(v) < 1e9 for n, v in out.items()):
        raise McfaError(where, f"{what}={given!r} is not possible", f'use a name with a whole number, such as {what}=("fed", 1), or some of them: {{"fed": 1, "player.visits": 2}}')
    if any(n.startswith(OF_SOMEBODY) for n in out) and event not in ABOUT:
        raise McfaError(where, f"{what}={given!r} is about a player, and {event!r} has none", f"use one of the events {', '.join(ABOUT)}")
    return out


def _shared(where: str, when, add, set, player: bool, say=None, earn: "str | None" = None, opens: "str | None" = None) -> dict:
    """The condition and the numbers of what is no creature: it remembers nothing itself. player: whether there is one it can be about."""
    out = {"when": _when(where, when, True, False), "add": _numbers(where, "add", add, "used"), "set": _numbers(where, "set", set, "used"), "say": _say(where, say, player), "earn": _earn(where, earn, player), "opens": _opens(where, opens, player)}
    names = [re.match(r"!?[a-z0-9_.-]+", p)[0] for p in out["when"].split("&")] if out["when"] else []
    for n in (*names, *(out["add"] or ()), *(out["set"] or ())):
        if not player and n.startswith(OF_SOMEBODY):
            raise McfaError(where, f"{n!r} is about a player, and there is none here", f'use a number of the server: "world.{n.split(".")[-1]}"')
        if not re.match(SHARED, n):
            raise McfaError(where, f"{n!r} is something that a creature remembers, and this is none", f'use a number of the player, "score.{n.lstrip("!").split(".")[-1]}", of their team, "team.{n.lstrip("!").split(".")[-1]}", or of the server, "world.{n.lstrip("!").split(".")[-1]}"')
    return out


def _inflict(where: str, inflict) -> list:
    """(effect, seconds) or (effect, seconds, level), or a list of those."""
    if not inflict:
        return []
    out = []
    for one in [inflict] if isinstance(inflict[0], str) else inflict:
        if len(one) not in (2, 3) or not 0 <= one[1] <= 3600 or len(one) == 3 and not 1 <= one[2] <= 10:
            raise McfaError(where, f"inflict={one!r} is not possible", 'use (effect, seconds) or (effect, seconds, level), for example ("poison", 5), and 0 seconds to take it away')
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


def wears(item, flag: str = "worn", armor: float = 0, tough: float = 0, sound=None) -> Behavior:
    """A player puts one of these items on it: a saddle, armor, a pack, a collar. `flag` is on for as long as it wears that, so what it looks like is a bone with
    `visible_when="worn"`, and other behaviors can wait for it with `when="worn"`. armor, tough: points that it protects with, as in item.wear. sound: when it goes on or off.
    Sneaking with an empty hand takes it off, and it falls when the creature dies. Only the owner can do this with a tamed one. Use one of these per flag.
    Put it before tame() and ride() in the list when those also react to that item or to an empty hand."""
    where = "behavior.wears"
    names = _names(where, item, own=True)
    if not names or not isinstance(flag, str) or not flag or flag.startswith("!"):
        raise McfaError(where, f"item={item!r}, flag={flag!r} is not possible", 'use for example wears("barding", flag="armored", armor=8)')
    _when(where, flag, creature=False)
    return Behavior("mcforall:wears", {"item": names, "flag": flag, "armor": _within(where, "armor", armor, 0, 30), "tough": _within(where, "tough", tough, 0, 20), "sound": sound},
                    sounds=("sound",), sets=(flag,), items=("item",))


def home(within: float = 16, chase: "float | None" = None, patrol=(), pause: float = 3, speed: float = 1.0, when: "str | None" = None) -> Behavior:
    """It belongs somewhere: where it appeared, until `/mcfa home` gives it another place. wander() keeps it within so many blocks of there, and it comes back when something
    took it further away. chase: how far from its home an enemy may be: whoever is further away is left alone (default twice `within`), so `hunt(players="always")` with `home(12, chase=12)`
    defends a territory. patrol: a round that it walks instead of wandering, as places seen from its home, (x, z) or (x, y, z) in blocks: `patrol=[(8, 0), (8, 8), (0, 8), (0, 0)]`.
    pause: seconds that it waits at each. speed: times its walking speed. when: only then; it goes where it likes at other times, as in `home(when="!tame")`.
    What swims or flies does the same in the water and in the air."""
    where = "behavior.home"
    _within(where, "within", within, 1, 128)
    chase = within * 2 if chase is None else _within(where, "chase", chase, 1, 256)
    places = []
    for p in patrol:
        if not isinstance(p, (tuple, list)) or len(p) not in (2, 3) or not all(isinstance(v, (int, float)) and abs(v) <= 64 for v in p):
            raise McfaError(where, f"patrol: {p!r} is not a place", "use (x, z) or (x, y, z), at most 64 blocks from its home")
        places.append([p[0], 0, p[1]] if len(p) == 2 else list(p))
    return Behavior("mcforall:home", {"within": within, "chase": chase, "patrol": places or None, "pause": _within(where, "pause", pause, 0, 3600), "speed": _within(where, "speed", speed, 0.1, 5),
                                      "when": _when(where, when)})


def guard(of, within: float = 16, follow: float = 1.0, when: "str | None" = None) -> Behavior:
    """Watch over others: creatures of this mod or of the game, a thing such as a shrine, or "players": `guard("villager")`, `guard(["sheep", "shrine"])`. It fights whoever hurts one of
    them within `within` blocks, or is after them, so it needs an attack. follow: it stays near the closest one at so many times its speed; 0 leaves it where it is.
    Of its own owner, tame(defend=True) does this already, and home(chase=...) with hunt(players="always") guards a place."""
    where = "behavior.guard"
    names = _names(where, of, ("players",), own=True)
    if not names:
        raise McfaError(where, "it guards nobody", 'name them: guard("villager")')
    return Behavior("mcforall:guard", {"of": names, "within": _within(where, "within", within, 1, 48), "follow": _within(where, "follow", follow, 0, 5), "when": _when(where, when)}, kinds=("of",))


def herd(leader: "str | None" = None, within: float = 24, near: float = 7, help: bool = True, speed: float = 1.1, when: "str | None" = None) -> Behavior:
    """Live together with those of its own kind within `within` blocks. One of them leads, and the others stay within `near` blocks of it, also in the air or in the water.
    leader: another entity of this mod that leads them, such as "wolf_king"; give everyone in the group, the leader too, the same herd(leader="wolf_king"). While there is none, one of themselves leads.
    help: who hurts one of them has hurt them all: those with hunt() fight back, those with flee() run, and they join in when one has an enemy. They never fight each other.
    speed: times its walking speed on the way to the leader; 0 for a group without one. when: only then, such as "!tame"."""
    where = "behavior.herd"
    leader = _names(where, leader, own=True)[0] if leader else None
    return Behavior("mcforall:herd", {"leader": leader, "within": _within(where, "within", within, 2, 64), "near": _within(where, "near", near, 1, 64), "help": bool(help),
                                      "speed": _within(where, "speed", speed, 0, 5), "when": _when(where, when)}, kinds=("leader",))


def breed(item, grow: float = 1200, young: float = 0.5, wait: float = 300) -> Behavior:
    """They have young: a player gives one of these items to two of them, they come together, and there is a small one. It starts at `young` times the size of its parents and
    grows for `grow` seconds; the same food helps it along. It looks as one of its parents (`variants` in mod.entity) and has their owner. The flag "young" is on until it is
    grown, so horns can be `visible_when="!young"` and a bite can wait with `when="!young"`. wait: seconds before a parent can have another."""
    where = "behavior.breed"
    names = _names(where, item, own=True)
    if not names:
        raise McfaError(where, "nobody can feed it", 'name what it eats: breed("wheat")')
    return Behavior("mcforall:breed", {"item": names, "grow": _within(where, "grow", grow, 1, 86400), "young": _within(where, "young", young, 0.1, 1), "wait": _within(where, "wait", wait, 0, 86400)},
                    items=("item",), sets=("young",))


def boss(color: str = "purple", within: float = 40, parts: int = 1, when: "str | None" = None) -> Behavior:
    """A bar with its name and health, for everyone within so many blocks. parts: 1, or notches at 6, 10, 12 or 20. For another number of it: behavior.bar."""
    if color not in BAR_COLORS or parts not in (1, 6, 10, 12, 20):
        raise McfaError("behavior.boss", f"color={color!r}, parts={parts!r} is not possible", f"colors: {', '.join(BAR_COLORS)}; parts: 1, 6, 10, 12, 20")
    return Behavior("mcforall:boss", {"color": color, "within": within, "parts": parts, "when": _when("behavior.boss", when)})


def bar(text, value: str, most: "int | str" = 100, color: str = "white", parts: int = 1, within: float = 40, when: "str | None" = None) -> Behavior:
    """A bar at the top of the screen with a number of this creature, for everyone within so many blocks: crystals that are left, how far its shield is, how hungry it is.
    `bar("Totems {totems}/4", "totems", 4, parts=...)`; below the one of behavior.boss when it comes after it in the list. rule.bar is for a number of nobody.

    text: above it, one or one per language, with numbers of this creature in it when you like, "{totems}" or "{time left}" for minutes and seconds, and of who reads it, "{score.tasks}". value: the number that fills it, and most:
    with how much it is full, or the name of a number. color: pink, blue, red, green, yellow, purple or white. parts: 1, or notches at 6, 10, 12 or 20. within: up to 256. when: under which condition it is there.
    Players of Java and Bedrock both see it."""
    where = "behavior.bar"
    if color not in BAR_COLORS or parts not in (1, 6, 10, 12, 20):
        raise McfaError(where, f"color={color!r}, parts={parts!r} is not possible", f"colors: {', '.join(BAR_COLORS)}; parts: 1, 6, 10, 12, 20")
    for name, one in (("value", value), ("most", most)):
        if not (name == "most" and type(one) is int and one > 0) and not (isinstance(one, str) and re.fullmatch(rf"(?:{SHARED}|player\.)?{NAME}", one)):
            raise McfaError(where, f"{name}={one!r} is not possible", 'use the name of a number that it remembers, such as "totems"' + (", or a whole number above 0" if name == "most" else ""))
    out = _words(where, "text", text, 120)
    for name in (n for one in (out.values() if isinstance(out, dict) else [out]) for n in re.findall(r"\{[^{}]*\}", one)):
        if name != "{player}" and not re.fullmatch(FILLED, name) and not re.fullmatch(OWN, name):
            raise McfaError(where, f"text: {name} is not possible in a text", "use {totems} for a number that it remembers, {time left} for minutes and seconds, or {score.tasks} for one of the player")
    return Behavior("mcforall:bar", {"text": out, "value": value, "most": str(most), "color": color, "parts": parts, "within": _within(where, "within", within, 4, 256), "when": _when(where, when, True)})


def count(on, number: str, within: float = 48, when: "str | None" = None) -> Behavior:
    """Keeps a number at how many of something there are: `count("end_crystal", "crystals", within=90)`. Then behavior.bar shows it, `on("when", when="guards==0")` does something when the last one is gone, and `when=` elsewhere asks for it.

    on: what it counts: a name or a list, of this mod or of the game, a tag, or "players". number: the name of the number, that it remembers; two times a second it is right again. within: blocks around the place where it came into
    the world, or its home with behavior.home, 128 at most: so not around itself, and it can go far away from them. when: only then, and else the number stays as it was."""
    where = "behavior.count"
    if not on:
        raise McfaError(where, "there is nothing to count", 'name it: count("end_crystal", "crystals")')
    if not isinstance(number, str) or not re.fullmatch(NAME, number):
        raise McfaError(where, f"number={number!r} is not the name of a number", 'use small letters, digits and _: count("end_crystal", "crystals")')
    return Behavior("mcforall:count", {"on": _names(where, on, ("players",), own=True), "number": number, "within": _within(where, "within", within, 1, 128), "when": _when(where, when)}, kinds=("on",))


def crowd(more: float = 0.75, within: float = 48, stays: float = 120) -> Behavior:
    """Stronger with more players, for a boss that is a match for one and for ten: every player more counts for `more` of the first one, as if it had that much more health.

    Its health stays the same number, and a blow takes off less instead: with 0.75 half of it for two players, a third for four. So the bar does not jump when somebody comes, `heal` stays the same share,
    and the 1024 health that the game allows is no limit. Each player also gets a pause of their own between two blows. The game counts about two blows per second on one creature, of everybody together: without that five
    players hardly hit harder than two. Its own damage stays as it is. within: blocks around it in which a player takes part, not in creative or as a spectator. stays: seconds that somebody who left or died still counts."""
    return Behavior("mcforall:crowd", {"more": _within("behavior.crowd", "more", more, 0, 10), "within": _within("behavior.crowd", "within", within, 4, 256), "stays": _within("behavior.crowd", "stays", stays, 0, 3600)})


def feed(on, heal: float = 1, every: float = 1, within: float = 32, ray=None, loses: float = 0, clip: "str | None" = None, effect=None, sound=None, when: "str | None" = None,
         breaks: bool = True, at: "str | None" = None) -> Behavior:
    """It draws strength from something near, until somebody breaks that: a crystal, a totem, an egg, a priest who prays for it.

    on: what feeds it: a name or a list, of this mod or of the game, such as "end_crystal". The nearest one within `within` blocks gives it `heal` health every so many seconds, and only one at a time.
    ray: an effect from there to it, such as `fx.ray("#c79bff")`; a crystal of the End also shows the beam that it has in the game. loses: health that it loses when the one that feeds it is broken, though never the last.
    at: the locator where the ray or the beam comes in, such as "heart"; by itself the middle of its body. On Bedrock the beam of a crystal goes to the block there.
    clip, effect, sound: what it does then. The clip breaks off the attack that it was busy with; breaks=False leaves the clip out when it is busy, so that it finishes what it announced. when: only then."""
    if not on:
        raise McfaError("behavior.feed", "there is nothing that feeds it", 'name it: feed("end_crystal")')
    return Behavior("mcforall:feed", {"on": _names("behavior.feed", on, own=True), "heal": _within("behavior.feed", "heal", heal, 0, 1000), "every": _within("behavior.feed", "every", every, 0.05, 600),
                                      "within": _within("behavior.feed", "within", within, 1, 128), "ray": ray, "loses": _within("behavior.feed", "loses", loses, 0, 1000), "clip": clip, "effect": effect, "sound": sound,
                                      "when": _when("behavior.feed", when), **({} if breaks else {"breaks": False}), **({"at": at} if at else {})}, locators=(at,) if at else (), clips=(clip,) if clip else (), effects=("ray", "effect"), sounds=("sound",), kinds=("on",))


def peace(*who) -> Behavior:
    """It has peace with some creatures: they never fight it, also not when it hits them by accident, and its blows spare them. `peace("enderman")` for something that lives in the End.

    who: names of creatures, of this mod or of the game, or of a thing that its blasts have to leave whole, such as "end_crystal" that `behavior.feed` lives on; a tag such as "#minecraft:undead", "monsters", "animals" or "any". Never players: for those there is behavior.tame."""
    if not who or "players" in who or "minecraft:player" in who or "player" in who:
        raise McfaError("behavior.peace", "there is nobody that it has peace with" if not who else "players are not creatures", 'name them: peace("enderman"). Whoever tames it with behavior.tame has peace with it too')
    return Behavior("mcforall:peace", {"with": _names("behavior.peace", list(who), own=True, words=("monsters", "animals", "any"))}, kinds=("with",))


def toughen(after: int = 4, within: float = 1.5, to: float = 0.25, flag: "str | None" = None, effect=None, sound=None, when: "str | None" = None) -> Behavior:
    """Whoever keeps hitting it gets less out of that, so that nobody beats a boss by standing before it and hitting as fast as they can.

    after: so many blows of one player in a row count in full. within: seconds after a blow in which the next one belongs to the same row; who leaves it alone for that long begins anew. A sword is ready again after 0.6 seconds and an axe
    after 1 to 1.25. to: what each blow after those counts for, 0.25 is a quarter and 0 nothing. Every player has a row of their own.
    flag: is on while somebody hits it in vain, for a part of the model with `visible_when` or a condition. effect, sound: at every blow that counts for less, where it lands: show it, or players think that something is broken. when: only then.
    `me.blows(3)` in behavior.mind lets it do something about them as well."""
    where = "behavior.toughen"
    if not isinstance(after, int) or not 1 <= after <= 100:
        raise McfaError(where, f"after={after!r} is not possible", "use a whole number from 1 to 100")
    flag = _when(where, flag, creature=False)
    return Behavior("mcforall:toughen", {"after": after, "within": _within(where, "within", within, 0.1, 60), "to": _within(where, "to", to, 0, 1), "flag": flag, "effect": effect, "sound": sound, "when": _when(where, when)},
                    effects=("effect",), sounds=("sound",), sets=(flag,) if flag else ())


def might(pierce: float = 0, most: float = 0, within: float = 0) -> Behavior:
    """How hard everything lands that comes from it, whatever somebody wears: its blows, what it throws, its blasts and its breath. So one attack can be felt in the best armor, and leave somebody without any alive.

    pierce: the share of what armor, enchantments and resistance would stop that comes through anyway: 0 is as always, and with 1 they stop nothing. In full netherite with Protection IV 18 points of damage are 2.2, and with pierce=0.7 they are 11.7.
    most: no blow takes more than this share of all the health that a player can have, 0.85 is 17 of 20 points; 0 sets no end to it. So nobody who is unhurt dies at once, on Hard neither. The fall after a blow that throws them up counts with it. What stops a blow entirely, such as a shield, still does.
    within: most holds for all that it takes from somebody in so many seconds, instead of for every blow: three quick claws or a ray that burns do not kill either then. 2 to 3 is about one attack."""
    where = "behavior.might"
    if not pierce and not most:
        raise McfaError(where, "this changes nothing", "give pierce=0.5, most=0.85 or both")
    if within and not most:
        raise McfaError(where, "within says for how long most holds", "give most=0.85 with it")
    return Behavior("mcforall:might", {"pierce": _within(where, "pierce", pierce, 0, 1), "most": _within(where, "most", most, 0, 1), "within": _within(where, "within", within, 0, 60)})


def music(name: str, within: float = 40, fight: bool = True, when: "str | None" = None) -> Behavior:
    """Music of `mod.music` for everyone within so many blocks, above all other music: of a boss, a dancer, a parade. fight: only while it has an enemy; False: as long as it lives and `when` holds. It goes on for a few seconds after
    that. The music of a place comes back when it stops. name: of the music."""
    if not 1 <= within <= 256:
        raise McfaError("behavior.music", f"within={within!r} is not possible", "use 1 to 256 blocks")
    return Behavior("mcforall:music", {"name": name, "within": within, "fight": bool(fight), "when": _when("behavior.music", when)})


def on(event: str, clip: "str | None" = None, effect=None, sound=None, at: "str | None" = None, flag: "str | None" = None, toggle: "str | None" = None,
       drop=None, heal: float = 0, summon: "str | None" = None, count: int = 1, most: int = 8, become: "str | None" = None, run: "str | None" = None,
       item=(), use: "str | None" = None, cost: int = 1, gone: bool = False, within: float = 8, below: float = 0.5, every: float = 30, over: float = 5, chance: float = 1.0, cooldown: float = 0,
       add=None, set=None, variant: "str | None" = None, when: "str | None" = None, stay: bool = False, say=None, earn: "str | None" = None, opens: "str | None" = None, keep=True, one_of=(),
       lost: float = 0.1, during: float = 3, breaks: bool = True) -> Behavior:
    """When something happens, do something. Put as many of these in the list as you like.

    event: "used" (a player uses `item` on it: a name, a list, "empty" for a bare hand, or leave it out for anything; the first in the list that fits is the only one that a click gets), "hurt", "kill",
    "target" and "calm" (it gets an enemy; it has none any more), "low" (its health drops below the share `below`; who kills it with one blow skips that), "dying" (a blow would kill it, and it does not: it keeps one point of health and what `heal` adds, does this, and goes on. It happens once, or with
    `cooldown` again after so many seconds: a knight that kneels, a robot that has to be repaired, `on("dying", become="second_form")`. `/kill` and the void do kill it), "near" and "away" (a player
    comes within `within` blocks; the last one leaves), "spawn" (once in its life), "every" (so many seconds), "day", "night",
    "battered" (it lost the share `lost` of all its health in `during` seconds, whoever did it: throw everybody off that gets too much done, with an effect that has an `fx.Blast`),
    "hit" (something with `body` hits anything faster than `over` blocks per second, or something with `collide` runs into somebody), and "when" (what `when` says becomes true: `on("when", when="fed>=3", become="big_slime")`).
    chance, cooldown in seconds, and when decide whether it goes on: a flag ("angry", "!angry"), a number that it remembers ("fed>=3"), or some of those ("tame & fed<3"). use: "consume" takes the item, "wear" wears it
    down, `cost` of them or of its uses: `on("used", item="shard", use="consume", cost=4, drop="lens")` is a trade,
    and `cost=("shard", 4)` says the same in short.

    What it does, all that you give: clip: play it; it does not attack until that ends. stay=True: it stands still for that long, for a clip that stays
    in its place, such as waking up or a roar; without it, it can walk meanwhile and its feet slide. breaks: False lets it finish what it is busy with, such as an attack that it announced: the clip is left out then, and the rest happens.
    effect: a name or `fx...`, and sound: a name or `sound...`, at the locator `at` or its middle.
    flag: turn one on ("angry") or off ("!angry"); toggle: the other way around. Bones, lights and other behaviors can depend on it. drop: `drop(...)`.
    add, set: whole numbers that it remembers, which all start at 0: `add="fed"` is one more, `add=("fed", -2)`, `set=("phase", 2)`, or `{"fed": 1, "phase": 2}`. A name that begins with
    "player." belongs to the player who uses, hurts, meets or fights it: `on("used", add="player.gifts")`, and `on("near", when="player.gifts>=5", flag="glad")`. Bones only know flags.
    variant: from now on it looks like this one of its `variants`, so a player can dye it: `on("used", item="black_dye", use="consume", variant="black")`.
    heal: health points. summon: `count` creatures beside it, while there are fewer than `most` within 32 blocks. become: turn into
    another entity of this mod: a creature that grows, a chest that bites, a troll that turns to stone. It keeps its owner, name, enemy and variant, but not its flags and its health. keep: which numbers that it remembers go along: True for all, so with add="turn"
    in both the second one goes on counting where the first one was; False for none; or names, "fed" or ("fed", "player.gifts"). gone: it disappears, as something that is picked. run: a command, as this creature and without output.
    stay: it stands still while its clip plays. say: a line in the chat of the player that it is about, with numbers in it when you like: `say="{score.tasks} tasks done"`, see `rule.board`.
    earn: that player gets an advancement, one of `mod.advancement` or of the game. opens: a screen of `mod.menu` for that player.
    one_of: things to do of which it does one each time, never the same twice in a row, with the names of above: `on("every", every=12, one_of=[{"clip": "roll"}, {"clip": "jump", "sound": "hop"}, {"add": "naps"}])`.
    """
    where = "behavior.on"
    if event not in EVENTS:
        raise McfaError(where, f"there is no event {event!r}", f"use {', '.join(EVENTS)}")
    if not any(x is not None for x in (clip, effect, sound, flag, toggle, drop, summon, become, run, add, set, variant, say, earn, opens)) and not heal and not gone and not one_of:
        raise McfaError(where, f"nothing happens on {event!r}", "give clip, effect, sound, flag, toggle, add, set, variant, say, earn, opens, drop, heal, summon, become, gone or run")
    if event == "when" and not when:
        raise McfaError(where, "it does not say when", 'give what has to become true: on("when", when="fed>=3", ...)')
    if stay and not clip:
        raise McfaError(where, "it stays, but there is no clip to stay for", 'give the clip as well: on("spawn", clip="wake", stay=True)')
    if one_of and (not isinstance(one_of, (list, tuple)) or len(one_of) < 2 or not all(isinstance(x, dict) and x for x in one_of)):
        raise McfaError(where, f"one_of={one_of!r} is not possible", 'use a list of two or more things to do, such as [{"clip": "spin"}, {"clip": "jump", "say": "Hop!"}]')
    steps = [_act(x, event in ABOUT, where) for x in one_of]
    more = {**({"lost": _within(where, "lost", lost, 0.001, 1), "during": _within(where, "during", during, 0.05, 600)} if event == "battered" else {}), **({} if breaks else {"breaks": False})}
    b = _reaction(where, "mcforall:on", {"stay": bool(stay), "within": within, "below": below, "every": every, "over": over, "chance": chance, "cooldown": cooldown, **more}, event, clip, effect, sound, at, flag, toggle, drop, heal, summon, count,
                     most, become, run, item, use, cost, gone, add, set, variant, when, say, earn, opens, keep)
    return _replace(b, params={**b.params, "steps": steps}) if steps else b


def _reaction(where: str, type: str, params: dict, event, clip, effect, sound, at, flag, toggle, drop, heal, summon, count, most, become, run, item, use, cost, gone, add, set, variant, when, say, earn, opens, keep) -> Behavior:
    """What `on` and a choice in a conversation have in common: things that a creature does at once. Not for content files."""
    if use not in (None, "consume", "wear"):
        raise McfaError(where, f"use={use!r} is not known", 'use "consume" or "wear", or leave it out')
    if (isinstance(cost, str) or isinstance(cost, (list, tuple)) and len(cost) == 2) and not item and use is None:
        (item, cost), use = (cost, 1) if isinstance(cost, str) else cost, "consume"
    if not isinstance(cost, int) or not 1 <= cost <= 99:
        raise McfaError(where, f"cost={cost!r} is not possible", 'use 1 to 99, or what it costs: ("amethyst_shard", 4)')
    for f in (flag, toggle):
        if f is not None and not re.fullmatch(rf"!?{NAME}", str(f)):
            raise McfaError(where, f"{f!r} is not a flag", 'use a name such as "angry", or flag="!angry" to turn it off')
    add, set = _numbers(where, "add", add, event), _numbers(where, "set", set, event)
    if keep is not True and become is None:
        raise McfaError(where, "keep says what goes along when it becomes something else, and it becomes nothing", "give become= as well, or leave out keep")
    if not isinstance(keep, bool):
        keep = [keep] if isinstance(keep, str) else list(keep)
        if wrong := [n for n in keep if not isinstance(n, str) or not re.fullmatch(rf"(player\.)?{NAME}", n)]:
            raise McfaError(where, f"keep: {wrong[0]!r} is not a number that it remembers", 'use names such as "fed" or "player.gifts", or True for all and False for none')
    sets = tuple(f.lstrip("!") for f in (flag, toggle) if f)
    return Behavior(type, {
        **params, "event": event, "clip": clip, "effect": effect, "sound": sound, "at": at, "flag": flag, "toggle": toggle,
        "drop": _drop(where, drop), "heal": heal,
        "summon": summon and _names(where, summon, own=True)[0], "count": count, "most": most, "become": become, **({} if keep is True else {"keep": keep or []}), "run": run and run.lstrip("/"),
        "item": _names(where, item, ("empty",), own=True), "use": use, "cost": cost, "gone": bool(gone),
        "add": add, "set": set, "variant": variant, "when": _when(where, when, event in ABOUT), "say": _say(where, say, event in ABOUT), "earn": _earn(where, earn, event in ABOUT), "opens": _opens(where, opens, event in ABOUT)}, (clip,) if clip else (), (at,) if at else (), effects=("effect",), sounds=("sound",), kinds=("summon", "become"), items=("item",), sets=sets)


def choice(label, to: "str | None" = None, shop: bool = False, cost=None, clip: "str | None" = None, effect=None, sound=None, at: "str | None" = None, flag: "str | None" = None,
           toggle: "str | None" = None, drop=None, heal: float = 0, summon: "str | None" = None, count: int = 1, most: int = 8, become: "str | None" = None, run: "str | None" = None,
           gone: bool = False, add=None, set=None, variant: "str | None" = None, when: "str | None" = None, say=None, earn: "str | None" = None, opens: "str | None" = None, keep=True) -> Behavior:
    """One answer that a player can give in behavior.talk. label: what stands on the button, a text or one per language, `{"en_us": "Yes", "nl_nl": "Ja"}`.

    to: the page that comes next; shop=True: open its behavior.trade; without those two the conversation is over. cost: what the player pays for it, `("emerald", 3)` or "bread": the button names the
    price, and nothing happens for who does not have it. when: only there under a condition, also about this player: `when="player.gifts>=3"`.
    All others do what they do in behavior.on: `choice("I will help", add="player.quest", to="thanks")`, `choice("A lens", cost=("amethyst_shard", 4), drop="lens")`.
    shop: True opens its behavior.trade."""
    where = "behavior.choice"
    if to is not None and shop:
        raise McfaError(where, f"it goes to the page {to!r} and to the shop", "use to= or shop=True")
    pays = {} if cost is None else {"item": cost, "cost": 1} if isinstance(cost, str) else {"item": cost[0], "cost": cost[1]} if isinstance(cost, (tuple, list)) and len(cost) == 2 else None
    if pays is None or pays and (not isinstance(pays["item"], str) or pays["item"][:1] == "#"):
        raise McfaError(where, f"cost={cost!r} is not possible", 'use one item with how many, such as ("emerald", 3)')
    return _reaction(where, "mcforall:choice", {"label": _words(where, "label", label, 60), "to": to, "shop": bool(shop)}, "used", clip, effect, sound, at, flag, toggle, drop, heal, summon, count, most, become, run,
                     pays.get("item", ()), "consume" if pays else None, pays.get("cost", 1), gone, add, set, variant, when, say, earn, opens, keep)


def talk(pages, *choices, title=None, item=(), when: "str | None" = None) -> Behavior:
    """A conversation with the player who uses it: a text, and choices that do something, sell something, or go to another page. It stands still and looks at the player meanwhile.

    pages: `{"hello": ("Good day!", [choice("Who are you?", to="who"), choice("Bye")]), "who": ("A miller.", [choice("Back", to="hello")])}`; the first one is where it begins. For a single page:
    `talk("Good day!", choice("Bye"))`. A text may have several lines, and may be one per language. title: above it (default: its name). item: only with this in the hand (default: anything that no
    other behavior asks for). when: a condition; with more than one talk() in the list, the first that fits is used, so an enemy or a friend gets another one.
    Players see a dialog of the game, on Bedrock a form; before 1.21.6 a chest with a book and papers to click on."""
    where = "behavior.talk"
    if pages == {}:
        raise McfaError(where, "it has no pages", 'use {"hello": ("Good day!", [choice("Bye")])}')
    pages = pages if isinstance(pages, dict) and "en_us" not in pages else {"start": (pages, list(choices))}
    if choices and list(pages) != ["start"]:
        raise McfaError(where, "it has pages, and choices beside them", 'put them in a page: {"hello": ("Good day!", [choice(...)])}')
    out, steps = [], []
    for name, page in pages.items():
        text, own = page if isinstance(page, (tuple, list)) and len(page) == 2 else (page, [])
        own = [own] if isinstance(own, Behavior) else own
        if not isinstance(own, (list, tuple)) or not all(isinstance(c, Behavior) and c.type == "mcforall:choice" for c in own):
            raise McfaError(where, f"page {name!r}: {own!r} is not a list of choices", '(text, [choice("Bye")])')
        if len(own) > 9:
            raise McfaError(where, f"page {name!r} has {len(own)} choices; there is room for 9", "divide them over two pages")
        for c in own:
            if c.params["to"] is not None and c.params["to"] not in pages:
                raise McfaError(where, f"page {name!r} goes to {c.params['to']!r}, which is not there", f"use one of: {', '.join(map(str, pages))}")
        out.append({"name": str(name), "text": _words(where, f"page {name!r}", text, 1000, lines=True), "choices": list(range(len(steps), len(steps) + len(own)))})
        steps += own
    reached, todo = {next(iter(pages))}, [0]
    while todo:
        for k in out[todo.pop()]["choices"]:
            if (to := steps[k].params["to"]) is not None and to not in reached:
                reached.add(to)
                todo.append(list(pages).index(to))
    if lost := [n for n in pages if n not in reached]:
        raise McfaError(where, f"nobody can come to page {lost[0]!r}", f"add choice(..., to={lost[0]!r}) to a page")
    return Behavior("mcforall:talk", {"pages": out, "title": None if title is None else _words(where, "title", title, 60), "item": _names(where, item, ("empty",), own=True), "when": _when(where, when, True), "steps": steps},
                    items=("item",), sets=tuple(dict.fromkeys(n for c in steps for n in c.sets)))


def offer(cost, gives, also=None, most: int = 0) -> Behavior:
    """One line of behavior.trade: for `cost` a player gets `gives`, both a name or a name with how many, `("emerald", 3)`; also: a second thing to pay. most: how often, before the
    stock is empty (default: always)."""
    where, out = "behavior.offer", {}
    for key, value in (("cost", cost), ("also", also), ("gives", gives)):
        name, n = (value, 1) if isinstance(value, str) or value is None else value if isinstance(value, (tuple, list)) and len(value) == 2 else (None, None)
        if value is not None and (not isinstance(name, str) or name[:1] == "#" or not isinstance(n, int) or not 1 <= n <= 64):
            raise McfaError(where, f"{key}={value!r} is not possible", 'use one item with 1 to 64 of it, such as ("emerald", 3)')
        out[key], out[f"{key}_count"] = None if value is None else _names(where, name, own=True)[0], n
    if not isinstance(most, int) or not 0 <= most <= 1000:
        raise McfaError(where, f"most={most!r} is not possible", "use 1 to 1000, or 0 for always")
    return Behavior("mcforall:offer", {**out, "most": most}, items=("cost", "also", "gives"))


def trade(*offers, title=None, again: float = 1200, sound=None, item=(), when: "str | None" = None) -> Behavior:
    """A shop, in the trading screen of the game: `trade(offer(("emerald", 2), "lamp"), offer("lamp", "emerald", most=4))`, with items of the game and of this mod.

    again: seconds after the first sale until the stock of `most` is full again; everybody buys from the same stock. title: above it (default: its name). sound: at every sale (default: that of a villager).
    It opens for who uses it, with `item` in the hand and under the condition `when`, both as in talk(). When a talk() of the same creature has a choice with shop=True, that is the only door.
    offers: one behavior.offer(...) for each line."""
    where = "behavior.trade"
    if not offers or not all(isinstance(o, Behavior) and o.type == "mcforall:offer" for o in offers):
        raise McfaError(where, "it sells nothing" if not offers else f"{next(o for o in offers if getattr(o, 'type', None) != 'mcforall:offer')!r} is not an offer", 'use offer(("emerald", 2), "bread")')
    return Behavior("mcforall:trade", {"title": None if title is None else _words(where, "title", title, 60), "again": _within(where, "again", again, 1, 86400), "sound": sound,
                                       "item": _names(where, item, ("empty",), own=True), "when": _when(where, when, True), "steps": list(offers)}, items=("item",), sounds=("sound",))


def _asked(b: Behavior) -> "tuple[set[str], set[str]]":
    """(what it looks at, what it changes) of the numbers of players, teams and the server. Not for content files."""
    p, texts = b.params, [b.params.get(k) for k in ("say", "text", "title", "label")] + [x["text"] for x in b.params.get("pages") or ()] + [*(b.params.get("lore") or ())]
    said = [s for t in texts for s in (t.values() if isinstance(t, dict) else [t]) if isinstance(s, str)]
    ways = [p.get("when"), p.get("best") and p["best"].lstrip("-"), p.get("value"), p.get("most"), p.get("to")]
    looks = {m[0] for w in ways if isinstance(w, str) for m in re.finditer(rf"(?<![a-z0-9_.]){SHARED}{NAME}", w)} | {n for s in said for n in re.findall(FILLED, s)}
    return looks, {n for k in ("add", "set") for n in b.params.get(k) or () if re.match(SHARED, n)}


def _say(where: str, say, somebody: bool = True):
    """A line for the chat, with numbers in it."""
    if say is None:
        return None
    if not somebody:
        raise McfaError(where, "say: there is no player here to say it to", 'use rule.on("when", when="world.x>=1", say=...) for everybody')
    return _filled(where, "say", say, 400)


def _earn(where: str, earn, somebody: bool = True):
    """An advancement of this mod by its name, or of the game or another mod by its folder and name."""
    if earn is None:
        return None
    if not somebody:
        raise McfaError(where, "earn: there is no player here who could get it", 'use rule.on("when", when="world.x>=1", earn=...) for everybody')
    if not isinstance(earn, str) or not re.fullmatch(r"([a-z0-9_.-]+:)?[a-z0-9_./-]+", earn):
        raise McfaError(where, f"earn={earn!r} is not an advancement", 'use the name of a mod.advancement, or one of the game such as "story/mine_diamond"')
    return earn


def _opens(where: str, opens, somebody: bool = True):
    """A screen of mod.menu."""
    if opens is None:
        return None
    if not somebody:
        raise McfaError(where, "opens: there is no player here who could see it", 'use rule.on("when", when="world.x>=1", opens=...) for everybody')
    if not isinstance(opens, str) or not re.fullmatch(r"([a-z0-9_.-]+:)?[a-z0-9_]+", opens):
        raise McfaError(where, f"opens={opens!r} is not a screen", "use the name of a mod.menu")
    return opens


def _filled(where: str, what: str, text, most: int):
    """A text for players in which numbers may stand. A name between braces that is none of those is a mistake."""
    out = _words(where, what, text, most)
    for one in out.values() if isinstance(out, dict) else [out]:
        for name in re.findall(r"\{[^{}]*\}", one):
            if name != "{player}" and not re.fullmatch(FILLED, name):
                raise McfaError(where, f"{what}: {name} is not possible in a text", 'use {score.tasks}, {team.points} or {world.left}, {time world.left} for minutes and seconds, {best score.points} for who has the most, or {player}')
    return out


def _words(where: str, what: str, text, most: int, lines: bool = False):
    """A text for players, or one per language with English among them."""
    all = text if isinstance(text, dict) else {"en_us": text}
    for language, one in all.items():
        if not isinstance(one, str) or not one.strip() or len(one) > most or "\n" in one and not lines or not re.fullmatch(r"[a-z]{2,3}_[a-z]{2,4}", str(language)):
            raise McfaError(where, f"{what}: {one!r} is not possible", f"use {'a text' if lines else 'one line'} of at most {most} characters, or one per language such as {{\"en_us\": \"Yes\", \"nl_nl\": \"Ja\"}}")
    if "en_us" not in all:
        raise McfaError(where, f"{what} has no English", 'add "en_us": players of other languages read that')
    return dict(all) if isinstance(text, dict) else text


def fight(style: "str | None" = None, keep=None, circle: "float | None" = None, air: "float | None" = None, height=None, rest=None, pick: "str | None" = None, area: float = 0,
          pack: "int | None" = None, when: "str | None" = None) -> Behavior:
    """How it fights, with the attacks that it has. Without this it fights as fits its size and its attacks; everything that you leave out stays that way.

    Whoever fights first chooses which attack comes next and then goes to where that one works, so `range=` of an attack says where it goes. All of this is about the time in between.

    style: a set to begin with, of which you can change every part: "brute" comes straight at you, "skirmish" circles close by and jumps in and out, "shoot" stays at a distance, "swoop" stays
    in the air, "pack" circles while one of them attacks. keep: blocks between it and its enemy, (least, most). circle: how much it steps around its enemy instead of standing and looking,
    0 to 1. air: the part of a fight that something with fly() spends in the air, 0 to 1 (default 0.6): 0 only takes off when there is no other way, 1 does not land.
    height: blocks above the ground there, (least, most). rest: seconds between two attacks, (least, most).
    pick: how it chooses the next attack: "mix" takes what suits the moment and what it did not do for a while, and `weight=` of an attack makes that come more or less often; "other" does the same and never takes the same one twice in a row, while there is another; "turns" goes through
    them in the order of the list; "first" always takes the first of the list that is ready.
    area: blocks from its home(), or from where the fight began, that it does not leave by itself; 0 for no limit. pack: how many of its kind attack the same enemy at the same time, 0 for all.
    when: this way only holds then. Give more than one for phases, the one with a condition first: `fight("swoop", when="angry"), fight("brute")`."""
    where = "behavior.fight"
    if style is not None and style not in STYLES:
        raise McfaError(where, f"style={style!r} is not known", f"use {', '.join(STYLES)}")
    if pick is not None and pick not in PICKS:
        raise McfaError(where, f"pick={pick!r} is not known", f"use {', '.join(PICKS)}")
    given = {k: v for k, v in (("keep", keep), ("circle", circle), ("air", air), ("height", height), ("rest", rest), ("pick", pick), ("pack", pack)) if v is not None}
    p = {"keep": None, "circle": None, "air": None, "height": None, "rest": None, "pick": "mix", "pack": 0, **STYLES.get(style, {}), **given}
    for name, most in (("keep", 64), ("height", 64), ("rest", 60)):
        if p[name] is not None:
            pair = p[name] if isinstance(p[name], (list, tuple)) else (p[name], p[name])
            if len(pair) != 2 or not all(isinstance(v, (int, float)) for v in pair) or not 0 <= pair[0] <= pair[1] <= most:
                raise McfaError(where, f"{name}={p[name]!r} is not possible", f"use (least, most), from 0 to {most}")
            p[name] = list(pair)
    if p["circle"] is not None:
        _within(where, "circle", p["circle"], 0, 1)
    if p["air"] is not None:
        _within(where, "air", p["air"], 0, 1)
    return Behavior("mcforall:fight", {**p, "area": _within(where, "area", area, 0, 128), "pack": int(_within(where, "pack", p["pack"], 0, 16)), "when": _when(where, when)})


def _act(what: dict, somebody: bool, where: str = "me.do") -> Behavior:
    """What me.do(...) in a mind does, and one of the things in on(one_of=...). Not for content files."""
    known = list(_inspect.signature(Me.do).parameters)[2:]
    if not set(what) <= set(known):
        raise McfaError(where, f"it does not know {', '.join(sorted(set(what) - set(known)))}", f"use {', '.join(known)}")
    if not somebody and (what.get("say") or what.get("earn") or what.get("opens")):
        raise McfaError(where, "say, earn and opens are for a player, and it does not know which", "give that player first: me.do(me.enemy, say=...)" if where == "me.do" else f"use an event with a player: {', '.join(ABOUT)}")
    b = on("used", **what)
    return Behavior("mcforall:act", {k: v for k, v in b.params.items() if k not in ("event", "within", "below", "every", "over", "chance", "cooldown", "item", "use", "cost", "when")}, b.clips, b.locators, b.effects, b.entities, b.sounds, b.kinds, (), b.sets)


def mind(think, every: float = 0, when: "str | None" = None, **remembers) -> Behavior:
    """A will of its own, that you write yourself: a function in Python that says what it does. It runs in the game, for Java and Bedrock players, without any Java.

    think: a function that gets the creature, `def think(me)`. `mcfa describe behavior.Me` shows all that it can ask and do, and `mcfa describe behavior.Someone` what it can ask about others. It runs 20 times
    per second, and the last thing that it was told holds: `if me.enemy: me.circle(me.enemy, 6)`, and else it stands still. With `yield` in it, it is a plan with steps instead: `yield 1.5` waits so many
    seconds, `yield` waits for the next moment, `yield from sneak(me)` does another function that waits, and at its end it begins again.
    `me.usual()` leaves it to the rest of its behavior, so you only write what is special: `if me.health < 0.3: me.away(me.enemy)` and `else: me.usual()`.

    It can use if, for, while, numbers, texts, lists, places, min, max, sorted, len and the like, math, other functions of the file, and names outside of it that do not change. Mistakes are told with
    their line while the mod is built. What only shows in the game is in the log with its line, and in `mcfa lab behave`; that creature then does what is usual for a moment.
    every: seconds between two thoughts, for something heavy. when: it only thinks for itself while that holds; give more than one for phases, the first that holds is used.
    remembers: names with what they begin with, such as `mind(think, mood="calm", count=0)`: it reads and changes them as `me.mood`, and they are kept with the creature. A creature in such a name is forgotten when the world
    is loaded again. Attacks, hunt(), fly(), swim() and all others work beside it."""
    where = "behavior.mind"
    if not _inspect.isfunction(think):
        raise McfaError(where, f"{think!r} is not a function", "write def think(me): ... and give behavior.mind(think)")
    for name, v in remembers.items():
        if not re.fullmatch(NAME, name) or name in _mind.MINE or name in _mind.METHODS:
            raise McfaError(where, f"it cannot remember {name!r}: " + ("that is something it already has" if name in _mind.MINE or name in _mind.METHODS else "use small letters"), f"use another name, such as my_{name.lower().strip('_')}")
        if not _mind.constant(v):
            raise McfaError(where, f"{name}={v!r} cannot be remembered", "begin with a number, a text, True, False, None or a list of those")
    p, waits = _mind.program(think, remembers)
    return Behavior("mcforall:mind", {"every": _within(where, "every", every, 0, 60), "when": _when(where, when), "remembers": remembers, "waits": waits, "functions": p.functions, "attacks": p.attacks, "perhaps": sorted(p.texts) if p.loose else [], "kinds": p.kinds,
                                      "blocks": p.blocks, "flags": p.flags, "numbers": p.numbers, "does": sorted(p.does), "steps": p.acts}, kinds=("kinds",), think=think)


def melee(clip: str, damage: float = 6, reach: float = 2.0, at: "str | None" = None, cooldown: float = 1.5, knockback: float = 0.5, inflict=(),
          weight: float = 1, when: "str | None" = None, where: "str | None" = None) -> Behavior:
    """A bite or blow with its own clip. At the clip's mark "hit" everything within `reach` blocks of the locator `at`
    (the mouth, a claw) is hurt. cooldown: seconds after the clip before it bites again. inflict: an effect of the game or of `mod.status` on whom it
    hits, `("poison", 5)` for 5 seconds or `("slowness", 3, 2)` for level 2, or a list of those. weight: how often it comes against its other attacks, 2 is twice as often. where: "air" or "ground", as in attack()."""
    return Behavior("mcforall:melee", {"weight": _within("behavior.melee", "weight", weight, 0.01, 100), "clip": clip, "damage": damage, "reach": reach, "at": at, "cooldown": cooldown, "knockback": knockback,
                                       "inflict": _inflict("behavior.melee", inflict), "when": _place("behavior.melee", where, when)}, (clip,), (at,) if at else ())


def breath(clip: str, damage: float = 3, range: float = 9, angle: float = 18, at: "str | None" = None, burn: float = 0,
           cooldown: float = 5, start: str = "fire", stop: str = "stop", inflict=(), weight: float = 1, when: "str | None" = None, where: "str | None" = None) -> Behavior:
    """Fire, frost or poison from the locator `at`: between the marks `start` and `stop` of its clip (or the whole
    clip) it hurts everything in a cone of `angle` degrees and `range` blocks, where the locator looks. burn: seconds on fire.
    inflict, weight, where: as for melee()."""
    return Behavior("mcforall:breath", {"weight": _within("behavior.breath", "weight", weight, 0.01, 100), "clip": clip, "damage": damage, "range": range, "angle": angle, "at": at, "burn": burn,
                                        "cooldown": cooldown, "from": start, "to": stop, "inflict": _inflict("behavior.breath", inflict),
                                        "when": _place("behavior.breath", where, when)}, (clip,), (at,) if at else ())


def attack(clip: str, *steps, range=None, cooldown: float = 3, at: "str | None" = None, weight: float = 1, when: "str | None" = None, where: "str | None" = None,
           stays: bool = False) -> Behavior:
    """An attack that you put together yourself: at the marks of its clip it does what the steps say, each made with `behavior.at(mark, ...)`.

    range: how far away its enemy may be when it begins, in blocks from the locator `at`: the most, or (least, most). Default: what the steps can reach.
    cooldown: seconds after the clip before it does this again. While the clip plays it looks at its enemy and its body turns along, unless all of it happens around itself; what flies glides on. weight: how often it comes against its other attacks, 2 is twice as often. at: the locator that things leave from, and the middle of what happens around it (default: its own middle).
    where: "air" or "ground" for an attack that it only does there: it then takes off or comes down when it has nothing to do where it is. Without it, both.
    stays: it first looks at its enemy, and then stays where it is and does not turn along: for a breath from one side to the other or a tail that goes around, where the place of the blow is seen from how it stands. A warning at
    its own feet does that by itself.
    A jump that shakes the ground: `attack("slam", at("up", leap=True, until="down"), at("down", radius=4, damage=8, push=12, lift=8, effect=fx.wave(4)))`.
    A strike that can be seen coming: `attack("call", at("aim", to="spot", effect=fx.circle(2)), at("hit", to="spot", radius=2, damage=9, effect=fx.lightning()))`.
    """
    name = "behavior.attack"
    if not steps or not all(isinstance(s, Behavior) and s.type == "mcforall:step" for s in steps):
        raise McfaError(name, "it has no steps" if not steps else f"{next(s for s in steps if getattr(s, 'type', None) != 'mcforall:step')!r} is not a step",
                        'give what it does, for example behavior.at("hit", radius=3, damage=6)')
    if range is None:
        around = [s.params["radius"] for s in steps if s.params["to"] == "self" and s.params["radius"] and not s.params["dash"]]
        far = 16 if any(s.params["to"] != "self" or s.params["dash"] for s in steps) or not around else max(around) * 0.8
        range = (0, far)
    near, far = range if isinstance(range, (list, tuple)) and len(range) == 2 else (0, range)
    if not all(isinstance(v, (int, float)) for v in (near, far)) or not 0 <= near < far <= 128:
        raise McfaError(name, f"range={range!r} is not possible", "use the most, or (least, most), in blocks up to 128")
    return Behavior("mcforall:attack", {"weight": _within(name, "weight", weight, 0.01, 100), "clip": clip, "at": at, "range": [near, far], "cooldown": cooldown, "when": _place(name, where, when), **({"stays": True} if stays else {}), "steps": list(steps)}, (clip,),
                    tuple(n for n in (at, *(s.params["from"] for s in steps), *(s.params.get("hold") for s in steps)) if n), sets=tuple(n for s in steps for n in s.sets))


def at(mark, to: "str | None" = None, effect=None, at: "str | None" = None, ray=None, sound=None, damage: float = 0, heal: float = 0, burn: float = 0, inflict=(), push: float = 0,
       lift: float = 0, radius: float = 0, throw: "str | None" = None, speed: float = 24, spread: float = 0, summon: "str | None" = None, count: int = 1, most: int = 8, teleport: bool = False,
       leap: bool = False, dash: float = 0, until: "str | None" = None, every: float = 0, flag: "str | None" = None, run: "str | None" = None, fly: "str | None" = None,
       climb: float = 0, ahead: float = 0, aside: float = 0, line: bool = False, cover: bool = False, cone: float = 0, wave: float = 0, each: float = 0, again: bool = False, hold: "str | None" = None,
       lead: float = 0, chase: float = 0, above: float = 0, sight: "float | None" = None,
       apart: float = 0) -> Behavior:
    """One step of behavior.attack: what happens at a mark of its clip, a name or a list of names.

    to: who or what it is for: "target", its enemy, as long as no wall is in between; "self"; "spot", the ground where its enemy stood when the clip began, so
    who keeps moving gets away; or "look", the first block that the locator `at` of this step or of the attack looks at, within its range: where the fire out of its mouth comes down, so that
    it burns nobody who does not stand in it, `at("fire", to="look", every=0.1, until="stop", effect="burns", line=True, radius=1, damage=3)`. Where there is no block nothing shows, and only who is on the way feels it. Default: "target" for what needs one, and "self" for a radius, a dash, and what it does to itself (heal, summon, flag, sounds). radius:
    everyone within so many blocks around that place instead, all with the same damage; around itself that is around the locator.
    ahead, aside: the place is so many blocks further on, seen from the creature, and to its right; below 0 back, and to its left. With leap=True and to="spot" it comes down there: ahead=-3 is three blocks short of it, where its claws or its mouth reach the spot. For "self" that is on the ground there: `at("slam", ahead=4, aside=-2, radius=2,
    damage=8, effect=fx.wave(2))`. line: everyone between it and that place, within `radius` of the line, up to the first wall: a beam, a crack in the ground: `at("fire", ahead=16, line=True, radius=0.8, damage=6, ray=fx.burst())`.
    cover: who stands behind a block does not feel it. cone: only who is in front of it, within so many degrees: a gust of wind, a shout. wave: the radius does not come all at once but runs out over the ground, so many
    blocks per second, and who jumps over it feels nothing: `at("slam", radius=12, wave=14, damage=8, lift=10, effect=fx.wave(12, seconds=12 / 14))`.
    each: not for its enemy alone but for every player within so many blocks, each with a spot of their own: `at("aim", to="spot", each=48, effect=fx.warn(2, 1.2))`. apart: with `each`, who stands closer than this to another shares the spot of that one, so that a group in one place
    does not get all of it on top of each other. again: the spot is where its enemy stands at this mark, for this step and those
    after it: a long attack that takes aim twice. lead: with `again`, the spot is where they will be so many seconds later when they go on like that, so running straight on does not help and turning does: `at("aim", to="spot", again=True, lead=0.8, effect=fx.warn(3, 1.2))`.
    chase: with `until`, the spot goes after its enemy at so many blocks per second meanwhile, for all steps: a ray that follows them over the ground. A player walks 4.3 and sprints 5.6.

    What it does, all that you give: effect: a name or `fx...`. at: where that comes out: a locator, and it goes to the target; "spot", the place that it is for; or
    "feet", on the ground there. Default: the ground for "spot" and for a radius around itself, the target for "target", else the locator of the attack. A thing that is thrown and a ray
    leave from the locator too. ray: an effect that comes in a row from there to the target: a small `fx.burst(...)` becomes a beam. sound: a name or `sound...`.
    damage, heal: points, two for a heart. burn: seconds on fire. inflict: `("poison", 5, 2)`, as in melee; on "self" a strength of its own, such as `("speed", 6, 2)`.
    push: blocks per second away from it, below 0 towards it. lift: the same, straight up. throw: `count` of an entity, in an arc to the target at `speed` blocks per second and up to `spread`
    degrees aside: one of this mod, such as a bomb with body(), or "arrow", "snowball", "small_fireball". summon: `count` creatures that fight along, while fewer than `most` are
    within 32 blocks. teleport: it goes there itself; behind its target when there is room. flag: on ("angry") or off ("!angry"). run: a command, as this creature at that place.
    fly: for something with fly(): "up" takes it off the ground at that mark, and "down" lets it come down after that; the clip of the attack goes on.
    So a dive that ends on the ground has fly="down" at the mark where it lands. Without that it sweeps up again at once, whatever its clip shows.

    until: another mark, up to which it goes on. leap: it jumps, and comes down at the target or the spot exactly at that mark. dash: it runs at so many blocks per second, straight
    to where its target was at the start. In the air and in the water both go straight through it, also down on its enemy; above: there a leap ends so many blocks over them and it stays, instead of sweeping on. climb: in the air or in the water it goes
    so many blocks up by that mark, below 0 down, such as before a dive. With a radius everyone who comes that near in the meantime is touched once; with `every`, all of it happens again and again,
    so many seconds apart: a beam, a rain of arrows. The game itself counts at most two blows per second on one creature.
    hold: whom it reaches within `radius` of this locator, its enemy before others, hangs there from that mark on: a claw, a mouth, a tentacle. With `until` it lets go at that mark, without it that is up to its mind: `me.holds` and
    `me.let_go(place)`, which throws them there. After 15 seconds it lets go anyway. They cannot get off, but they can hit it: `at("snatch", hold="claw", radius=3)`.
    sight: from how many blocks away a player whom it holds sees both of them meanwhile, all around with the mouse; from between its claws they would see the inside of it. Default: what fits its size. 0: through their own eyes.
    It does nothing to its rider, to friends, or to creatures of its own mod that it does not fight. Players on Bedrock see and feel the same.
    """
    where = "behavior.at"
    marks = [mark] if isinstance(mark, str) else list(mark)
    if not marks or not all(isinstance(m, str) and m for m in marks):
        raise McfaError(where, f"{mark!r} is not a mark", 'use the name of a mark of the clip, such as "hit", or a list of names')
    moved = bool(ahead or aside)
    aims = not moved and (teleport or ray is not None or throw or leap or at == "spot") or (damage or burn or inflict or push or lift) and not radius
    to = to or ("spot" if leap and moved else "self" if dash or not aims else "target")
    if to not in ("target", "self", "spot", "look"):
        raise McfaError(where, f"to={to!r} is not known", 'use "target", "self", "spot" or "look"')
    if to == "look" and (leap or dash or each or moved or teleport or wave):
        raise McfaError(where, "to='look' is a place that its fire or its ray reaches, not one to go to", "use it with line=True or a radius, and an effect, and leave out leap=, dash=, each=, ahead=, wave= and teleport=")
    if climb and (leap or dash):
        raise McfaError(where, "a climb goes straight up, and does nothing else", 'give the leap or the dash a step of its own, from the mark where the climb ends: at("up", climb=6, until="drop"), at("drop", leap=True, until="land")')
    if (leap or dash or every or climb) and not until:
        raise McfaError(where, f"{'leap' if leap else 'dash' if dash else 'climb' if climb else 'every'} goes on for a while", 'say until which mark: until="land"')
    if each and (to == "self" or leap or dash or climb):
        raise McfaError(where, "each is for what comes down on others, and this moves itself" if leap or dash or climb else "each is for the others, and to='self' is not", 'use to="spot", or to="target"')
    if (wave or cone) and not radius:
        raise McfaError(where, f"{'a wave' if wave else 'cone'} needs a radius", "say how far it comes, such as radius=10")
    if wave and (line or until or not (damage or burn or inflict or push or lift)):
        raise McfaError(where, "a wave is a ring over the ground that somebody feels", 'give it damage=, push= or lift=, and leave out line and until: it runs on by itself')
    if lead and not again:
        raise McfaError(where, "lead is for a spot that it looks for at this mark", 'give it again=True as well: at("aim", to="spot", again=True, lead=0.8)')
    if chase and (not until or to != "spot"):
        raise McfaError(where, "a spot that goes after its enemy needs a mark until which it does", 'use to="spot" and until="out"')
    if above and not leap:
        raise McfaError(where, "above says where a leap ends", "use it with leap=True")
    if leap and (to == "self" or damage or burn or push or lift or radius or inflict or dash):
        raise McfaError(where, "a leap goes to its target or to the spot, and does nothing else", 'put the blow in a step of its own at the mark where it lands: at("land", radius=3, damage=6)')
    if dash and to == "target":
        raise McfaError(where, "a dash goes to the target by itself", 'leave out to=, and use a radius for whom it runs into')
    if moved and (to == "target" or dash or climb):
        raise McfaError(where, "ahead and aside are for a place, and this goes to somebody", 'use to="spot", where its enemy stood when the clip began, or to="self" with a radius')
    if (line or cover) and not radius:
        raise McfaError(where, f"{'line' if line else 'cover'} needs a radius", "say how far from it somebody still feels it, such as radius=0.8")
    if line and not (moved or to in ("spot", "look")):
        raise McfaError(where, "a line needs a place to go to", 'use ahead=16, to="spot" or to="look"')
    if damage and to == "self" and not radius:
        raise McfaError(where, "damage with to='self' would hurt itself", 'use to="target", or a radius for everyone around it')
    if fly not in (None, "up", "down"):
        raise McfaError(where, f"fly={fly!r} is not known", 'use "up" or "down"')
    if hold and (not radius or to != "self" or wave or line or moved):
        raise McfaError(where, f"hold={hold!r} takes whom it reaches around that locator", "say how far it reaches, such as radius=3, and leave out to=, ahead=, line= and wave=")
    if apart and (not each or to != "spot"):
        raise McfaError(where, "apart is for a group that each have a spot of their own", 'use it with each=48 and to="spot"')
    if sight is not None and not hold:
        raise McfaError(where, "sight is for a player whom it holds", 'give the locator where they hang with it: hold="claw"')
    if not (leap or dash or flag or fly or climb or again or hold or chase):
        _something(where, f"at {marks[0]!r}", effect, ray, sound, damage, heal, burn, inflict, push, lift, throw, summon, teleport, run)
    if not moved and to == "self" and (ray is not None or teleport):
        raise McfaError(where, f"{'teleport' if teleport else 'ray'} needs a place to go to", 'use to="target" or to="spot"')
    place = at or ("spot" if to == "look" else "feet" if to == "spot" or to == "self" and radius else "spot" if to == "target" and not throw and ray is None else "hand")
    flag = _when(where, flag, creature=False)
    params = {"marks": marks, "until": until, "every": _within(where, "every", every, 0, 60), "to": to, "from": at if at not in (None, "spot", "feet") else None, "leap": bool(leap),
              "dash": _within(where, "dash", dash, -100, 100), "flag": flag, "fly": fly, **({"climb": _within(where, "climb", climb, -40, 40)} if climb else {}),
              **({"ahead": _within(where, "ahead", ahead, -64, 64), "aside": _within(where, "aside", aside, -64, 64)} if moved else {}), **({"line": True} if line else {}), **({"cover": True} if cover else {}),
              **{k: _within(where, k, v, 0, most) for k, v, most in (("cone", cone, 360), ("wave", wave, 100), ("each", each, 128), ("apart", apart, 32), ("lead", lead, 5), ("chase", chase, 40), ("above", above, 32)) if v}, **({"again": True} if again else {}), **({"hold": hold} if hold else {}),
              **({"sight": _within(where, "sight", sight, 0, 64)} if sight is not None else {})}
    return _deed(where, "mcforall:step", params, effect, place if place in ("spot", "feet") else "hand", ray, sound, damage, heal, burn, inflict, push, lift, throw, speed, spread, summon, count, most,
                teleport, run, radius, sets=(flag.lstrip("!"),) if flag else ())


def _drop(where: str, drop) -> "list | None":
    if isinstance(drop, str):
        drop = Drop(_names(where, drop, own=True)[0])
    if drop is not None and not isinstance(drop, Drop):
        raise McfaError(where, f"drop={drop!r} is not something to drop", 'use a name such as "bone", or behavior.drop("bone", (1, 3))')
    return [drop.item, drop.least, drop.most, drop.chance, 0] if drop else None


def _something(where: str, moment: str, *given, ways: str = "effect, ray, sound, damage, heal, burn, inflict, push, lift, throw, summon, teleport or run") -> None:
    if not any(g is not None and g != 0 and g != () and g is not False for g in given):
        raise McfaError(where, f"nothing happens {moment}", f"give {ways}")


def _within(where: str, name: str, value, low: float, high: float):
    if not isinstance(value, (int, float)) or not low <= value <= high:
        raise McfaError(where, f"{name}={value!r} is not possible", f"use a number from {low} to {high}")
    return value


def _deed(where: str, type: str, params: dict, effect, at, ray, sound, damage, heal, burn, inflict, push, lift, throw, speed, spread, summon, count, most, teleport, run, radius, sets=()) -> Behavior:
    """What an item and an attack have in common: things that somebody does at one moment. Not for content files."""
    for name, value, low, high in (("damage", damage, 0, 1000), ("heal", heal, 0, 1000), ("burn", burn, 0, 600), ("push", push, -100, 100), ("lift", lift, -100, 100),
                                   ("speed", speed, 0, 200), ("radius", radius, 0, 96), ("spread", spread, 0, 90), ("count", count, 1, 32), ("most", most, 1, 64)):
        _within(where, name, value, low, high)
    return Behavior(type, {**params, "effect": effect, "at": at, "ray": ray, "sound": sound, "damage": damage, "heal": heal, "burn": burn, "inflict": _inflict(where, inflict),
                           "push": push, "lift": lift, "throw": throw and _names(where, throw, own=True)[0], "speed": speed, "summon": summon and _names(where, summon, own=True)[0],
                           "count": count, "most": most, "teleport": bool(teleport), "run": run and run.lstrip("/"), "radius": radius, "spread": spread},
                    effects=("effect", "ray"), sounds=("sound",), kinds=("throw", "summon"), sets=sets)


def fly(takeoff: "str | None" = None, land: "str | None" = None, speed: float = 12, turn: float = 120, low: float = 4, high: float = 14, drift: bool = False) -> Behavior:
    """Flying. takeoff, land: clips; the mark "lift" leaves the ground and "touch" ends the flight. speed: blocks per
    second. turn: degrees per second. low, high: blocks above the ground. It plays the moves "fly" and "hover", "glide" on its way down and in turns with beats, and "narrow"
    where its wings have no room: it feels for walls beside them, and goes where there is most room. With a looping clip "plunge" it comes down first when it dies in the air, to flat ground nearby, and its clip "death" begins
    when it lies there; without one it falls while that plays.
    It flies where its nose points, in curves, and hangs still for a moment to aim. drift: it goes any way without turning, sideways and backwards too, such as a ghost, a drone or a balloon."""
    clips = tuple(c for c in (takeoff, land) if c)
    return Behavior("mcforall:fly", {"takeoff": takeoff, "land": land, "speed": speed, "turn": turn, "low": low, "high": high, "drift": bool(drift)}, clips)


def swim(speed: float = 4, turn: float = 180, surface: bool = False, sink: float = 0.4, land: str = "walk", tilt: "float | None" = None, liquid: str = "water", drift: bool = False) -> Behavior:
    """Swimming: fish, ducks, crocodiles, sea monsters, boats, and what lives in lava. In water it goes in every direction and plays the moves "swim" and "float"; it never drowns, and it finds its way
    around what is in the water.

    speed: blocks per second. turn: degrees per second. surface: it stays on top of the water, with `sink` of its height below. land: what it does there: "walk"
    (it also climbs ashore), "gasp" (a fish: it jumps about and dies after a while) or "stay" (a boat). tilt: how far its whole body leans up and down when it dives, in degrees (default 45, and 0 on the surface). With wander(), hunt(), melee(), flee(), lure(), tame() and
    ride() it does all of that in the water too. liquid: what it swims in, "water", "lava" or "any", which also takes liquids of other mods. In lava it does not burn, unless `takes={"fire": 1}` says so; with surface=True and a small sink
    it walks over it like a strider. drift: it goes any way without turning, such as a jellyfish. For one that lives there: `wild=behavior.wild(["#is_ocean"], place="water")`."""
    if liquid not in ("water", "lava", "any"):
        raise McfaError("behavior.swim", f"liquid={liquid!r} is not known", 'use "water", "lava" or "any"')
    if land not in ("walk", "gasp", "stay"):
        raise McfaError("behavior.swim", f"land={land!r} is not known", 'use "walk", "gasp" or "stay"')
    if not 0.05 <= sink <= 0.95 or not 0.2 <= speed <= 40:
        raise McfaError("behavior.swim", f"speed={speed}, sink={sink} is not possible", "use a speed of 0.2 to 40, and a sink of 0.05 to 0.95")
    tilt = (0 if surface else 45) if tilt is None else _within("behavior.swim", "tilt", tilt, 0, 85)
    return Behavior("mcforall:swim", {"speed": speed, "turn": turn, "surface": bool(surface), "sink": sink, "land": land, "tilt": tilt, "liquid": liquid, "drift": bool(drift)})


def ride(item: "str | None" = "minecraft:saddle", walk: float = 5, fly: float = 0, turn: float = 140, attack: "str | None" = None, swim: float = 0) -> Behavior:
    """Riding on the seats of the entity. item: what a player uses on it to make it theirs (None: anyone rides it).
    walk, fly, swim: blocks per second (0 for fly and swim: the speed of fly() and swim()). turn: degrees per second. attack: a clip that a swing of
    the rider's arm plays, such as a breath. Keys: forward and back, jump to take off and climb, back in the air to sink
    and land, sprint for speed, sneak to get off."""
    return Behavior("mcforall:ride", {"item": item, "walk": walk, "fly": fly, "swim": swim, "turn": turn, "attack": attack}, (attack,) if attack else (), sets=("saddled",), items=("item",))


def throw(clip: str, what: str, at: "str | None" = None, speed: float = 16, range: float = 20, cooldown: float = 3, spread: float = 0.0,
          weight: float = 1, when: "str | None" = None, where: "str | None" = None) -> Behavior:
    """Throw an entity with the behavior body(), such as a rock: at the mark "throw" of its clip it leaves the locator `at`
    in an arc that ends at the target. what: its name. speed: blocks per second. spread: degrees that it may miss.
    weight: how often it comes against its other attacks, 2 is twice as often. where: "air" or "ground", as in attack()."""
    return Behavior("mcforall:throw", {"weight": _within("behavior.throw", "weight", weight, 0.01, 100), "clip": clip, "what": what, "at": at, "speed": speed, "range": range, "cooldown": cooldown,
                                       "spread": spread, "when": _place("behavior.throw", where, when)}, (clip,), (at,) if at else (), entities=("what",))


def body(bounce: "float | None" = None, friction: "float | None" = None, gravity: float = 22, life: float = 20, on_hit=None, hit_speed: float = 5,
         shape="box", material="stone", density: "float | None" = None, drag: "float | None" = None, hurt: float = 0, knock=None,
         hang: "str | None" = None, axis=None, spring: float = 0, damping: float = 0.15, knockback: float = 1, returns: bool = False, pushed: bool = False,
         carries: bool = False, seeks: float = 0) -> Behavior:
    """Physics instead of a will of its own: it falls, tumbles, bounces, rolls, stacks, floats and lies still.

    shape: "box" tumbles over its corners and comes to rest on a side, "ball" rolls; both as large as the hitbox, so put the
    model around the middle of it. (width, height, depth) in blocks is a box of another size, such as a trunk. "model" has the shape of the
    model itself, in a few boxes: a table stands on its legs and a hammer falls on its head. None stays upright: then its clips "walk" (as fast as their
    `speed` says) and "fly" have to show that it rolls. material: a name from physics.MATERIALS, such as stone, metal, wood, ice or rubber. bounce,
    friction, density, drag: change one number of the material, see physics.Material. gravity: blocks per second per second.
    life: seconds until it is gone (0: it stays). hurt: damage to whoever is in its way when it goes faster than hit_speed blocks per second; it throws them aside and goes
    on; for damage that grows with the speed, and more to choose, give it collide() as well. on_hit: an effect (a name, or fx.explosion(...)) when it hits a block or a creature that fast; it is gone then. For anything else there is `on("hit", ...)`.
    knock: the sound of a blow, a name or `sound...`; None is that of the material, False is silent.
    hang: a locator that stays where it is while the rest swings: a lamp on its chain, a bell, a wrecking ball, a sign. axis: "x", "y" or "z", or a line such as (1, 0, 0): it
    turns only around that, as a door ("y"), a wheel or a swing ("x"). spring: how many times per second it wants to go back to how it was, for a post that sways or a door that
    closes; 0 does not. damping: 0 swings on and on, 1 stops at once.
    knockback: how hard a blow moves it, at the place where it is hit: 1 is what a fist can do to something of its weight, so a crate slides, a small stone jumps and a rock stays where it is;
    0 is never. returns: True sends it back when somebody hits it in its flight, as the fire ball of a ghast: as fast as it came, the way that they look, and from then on it is theirs, so it hurts who threw it.
    seeks: degrees per second that it bends in its flight towards whom it was thrown at: the enemy of who threw it, or whom a player looked at. Once it is past them it goes straight on, so who jumps aside late gets away: 40 is gentle, 90 hard at 20 blocks per second. Sent back it seeks who threw it. pushed: True lets whoever walks into it push it along, such as a ball. carries: True lets everybody stand on it and go along with it: a raft, a lift, a crate. They
    stand on its hitbox, which stays level when the thing itself tilts, and it is a wall from the side. Try numbers in the game with `/mcfa physics`."""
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
    for name, value, high in (("spring", spring, 10), ("damping", damping, 5), ("hurt", hurt, 1000), ("knockback", knockback, 20), ("seeks", seeks, 720)):
        if not 0 <= value <= high:
            raise McfaError(where, f"{name}={value!r} is not possible", f"use 0 to {high}")
    m = _material(material, bounce, friction, density, drag)
    return Behavior("mcforall:body", {
        "bounce": m.bounce, "friction": m.friction, "gravity": gravity, "life": life, "on_hit": on_hit, "hit_speed": hit_speed, "shape": shape, "size": size, "density": m.density,
        "drag": m.drag, "hurt": hurt, "knock": None if knock is False else knock or m.sound, "hang": hang, "axis": axis and list(axis), "spring": spring, "damping": damping, "knockback": knockback, "returns": bool(returns), **({"seeks": seeks} if seeks else {}), "pushed": bool(pushed), "carries": bool(carries)},
        locators=(hang,) if hang else (), effects=("on_hit",), sounds=("knock",))


def collide(damage: float = 1, above: float = 6, most: float = 20, push: float = 0.6, who: str = "all", hitbox=(), cooldown: float = 1, burn: float = 0, inflict=(), effect=None, sound=None,
            when: "str | None" = None) -> Behavior:
    """Whoever it runs into, or falls on, gets hurt, more when it goes faster. Only what has this does so: a rock that a golem throws, a bull that charges, a wrecking ball.

    damage: points for every block per second above `above`, up to `most`: with damage=1 and above=6 a rock at 16 blocks per second takes 10 points, five hearts. What counts is how fast the
    two come together: running away from it helps, and running into it is worse. It has to go faster than `above` itself, 1 to 100: a player walks 4.3 blocks per second and sprints 5.6. Below that
    nothing happens, and it takes the server no time. push: how much of that speed they get, 0 to 5. Something light with body() gives less, and bounces off.
    who: "all", "players" or "creatures". hitbox: the names of the hitboxes that count, such as "horns" or ["claw", "tail"]: then it is how fast that bone goes that counts, so a tail that sweeps
    around hits as well. Default: its whole body. cooldown: seconds before the same one can be hit again. burn, inflict: as in at(). effect, sound: where they touch, such as `fx.burst(...)`.
    when: only while this holds, such as a flag that is on during a charge.
    `on("hit", over=8, ...)` does anything else at such a moment. It leaves alone who threw it, riders, friends, and creatures of its own mod that it does not fight. The same on Bedrock.
    """
    where = "behavior.collide"
    for name, value, low, high in (("damage", damage, 0, 100), ("above", above, 1, 100), ("most", most, 0, 1000), ("push", push, 0, 5), ("cooldown", cooldown, 0, 60)):
        _within(where, name, value, low, high)
    if who not in ("all", "players", "creatures"):
        raise McfaError(where, f"who={who!r} is not known", 'use "all", "players" or "creatures"')
    _something(where, "to whom it hits", damage, push, burn, inflict, effect, sound, ways="damage, push, burn, inflict, effect or sound")
    names = [hitbox] if isinstance(hitbox, str) else list(hitbox)
    if not all(isinstance(n, str) for n in names):
        raise McfaError(where, f"hitbox={hitbox!r} is not possible", 'use the name that you gave it: hitbox="horns" for behavior.hitbox("horns", bone)')
    params = {"per": damage, "above": above, "limit": most, "throws": push, "who": who, "hitboxes": names, "again": cooldown, "when": _when(where, when)}
    return _deed(where, "mcforall:collide", params, effect, "spot", None, sound, 0, 0, burn, inflict, 0, 0, None, 0, 0, None, 1, 1, False, None, 0)


def java(type: str, **params) -> Behavior:
    """A behavior from your own Java code, registered with `Behaviors.register("my_mod:charge", ...)`. type: the id that your Java registered. params: what your Java reads."""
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
    those to pick from. None: as in vanilla. False: silence, such as step=False for something that flies, rolls or has steps in its clip,
    and death=False when the clip `death` has the sound.
    every: seconds between two calls, about. pitch: 0.5 is twice as low; every call differs a little by itself. ambient: what it says now and then."""
    if not 0.5 <= pitch <= 2 or not 0 < volume <= 4 or every <= 0:
        raise McfaError("behavior.voice", f"every={every}, volume={volume}, pitch={pitch} is not possible", "pitch 0.5 to 2, volume up to 4")
    said = {"ambient": ambient, "hurt": hurt, "death": death, "step": step}
    return Voice(*(None if s is False else s for s in said.values()), tuple(k for k, s in said.items() if s is False and k != "ambient"), float(every), float(volume), float(pitch))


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
    dark for monsters, any in water and lava). height: (lowest, highest) block. place: "land", "water" or "lava"; an animal in water or lava goes away far from players, as fish do. `/mcfa wild <entity>` in the game says where it lives."""
    if kind not in ("animal", "monster"):
        raise McfaError("behavior.wild", f"kind={kind!r} is not known", 'use "animal" or "monster"')
    if place not in ("land", "water", "lava"):
        raise McfaError("behavior.wild", f"place={place!r} is not known", 'use "land", "water" or "lava"')
    light = light or ("any" if place != "land" else "dark" if kind == "monster" else "bright")
    least, most = (group, group) if isinstance(group, int) else group
    if light not in ("any", "dark", "bright") or not 1 <= least <= most <= 16 or not 1 <= weight <= 1000 or not height[0] < height[1]:
        raise McfaError("behavior.wild", f"weight={weight!r}, group={group!r}, light={light!r}, height={height!r} is not possible",
                        'weight 1 to 1000, group (least, most) up to 16, light "any", "dark" or "bright", and the lowest height first')
    return Wild(_names("behavior.wild", biomes), int(weight), int(least), int(most), kind == "monster", light, int(height[0]), int(height[1]), place == "water", lava=place == "lava")


def scatter(biomes, chunks: float = 12, group=1, height=(-64, 320), place: str = "land", old: bool = False) -> Wild:
    """Let scenery stand in the world by itself, for `mod.scenery(wild=...)`: crystals, plants, statues, nests. It comes with new land; with
    old=True also where players were before, once, but not where they spent more than 20 minutes: there it could end up in somebody's house. biomes: such as `["plains", "#is_forest"]`. chunks: it is in one of so many chunks of 16 by 16 blocks; 12 is now and then, 1 is
    everywhere. group: how many stand there, a number or (least, most). height: (lowest, highest) block. place: "land", "cave" or "water" (on the bottom). It looks for a flat
    place as wide as it is. `/mcfa wild <scenery>` in the game says where it stands. old: also in land that was there before the mod."""
    where, (least, most) = "behavior.scatter", (group, group) if isinstance(group, int) else group
    if place not in ("land", "cave", "water"):
        raise McfaError(where, f"place={place!r} is not known", 'use "land", "cave" or "water"')
    if not 1 <= chunks <= 100000 or not 1 <= least <= most <= 16 or not height[0] < height[1]:
        raise McfaError(where, f"chunks={chunks!r}, group={group!r}, height={height!r} is not possible", "use 1 to 100000 chunks, a group up to 16, and the lowest height first")
    return Wild(_names(where, biomes), 1, int(least), int(most), False, "any", int(height[0]), int(height[1]), place == "water", float(chunks), place == "cave", bool(old))


__all__ = ["Behavior", "Hitbox", "Me", "Someone", "at", "attack", "bar", "body", "boss", "breath", "breed", "choice", "collide", "count", "crowd", "drop", "feed", "fight", "flee", "fly", "guard", "herd", "hitbox", "home", "hunt", "java", "lure", "melee", "might", "mind", "music", "offer", "on", "peace", "ride", "scatter", "swim", "talk", "tame", "throw", "toughen", "trade", "voice", "wander", "wears", "wild"]
