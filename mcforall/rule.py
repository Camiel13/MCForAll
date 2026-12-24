"""Rules for a whole mod: what happens without a creature, an item or a block of it. `mod.rules(rule.on("kill", of="zombie", add="score.kills"), ...)`.

A player joins, dies, comes into a place, kills, gets, makes, breaks or places something, it becomes night, time passes, or a number is reached. What is done then has the same words as in
behavior.on, item.on and block.on. The server does it, so players of Java and Bedrock get the same.
"""
import re

from .behavior import Behavior, _deed, _drop, _names, _numbers, _shared, _something, _within
from .errors import McfaError

SOMEBODY = {"join": None, "back": None, "die": "entity", "kill": "entity", "got": "item", "made": "item", "used": "item", "broken": "block", "placed": "block", "enter": None, "leave": None}      # what of= names
EVENTS = (*SOMEBODY, "day", "night", "every", "when")
FOR = ("self", "team", "all")


def on(event: str, of=(), to: "str | None" = None, effect=None, sound=None, damage: float = 0, heal: float = 0, burn: float = 0, inflict=(), push: float = 0, lift: float = 0, radius: float = 0,
       drop=None, summon: "str | None" = None, count: int = 1, most: int = 8, run: "str | None" = None, when: "str | None" = None, add=None, set=None, first: bool = False, every: float = 60,
       chance: float = 1.0, cooldown: float = 0, dimension=(), biome=(), structure=(), area=None) -> Behavior:
    """When something happens anywhere, do something. Put them in `mod.rules(...)`.

    event, about one player: "join" (comes on the server), "die", "back" (stands up again after that), "kill" (a creature or a player), "got" (has more of an item than a moment ago, from wherever), "made"
    (took it out of a crafting table, a furnace or another place that makes it), "used" (with success, or a click with an item of this mod), "broken" and "placed" (a block), "enter" and "leave" (a place, see
    below). About nobody: "day" and "night" (it becomes that), "every" (so many seconds, `every`), and "when" (what `when` says becomes true: of a player for a number of theirs, or once for
    `when="world.bosses>=3"`).
    of: what it is about, a name, a tag or some of them: who is killed or who killed ("die"), the item, or the block. Default: anything.

    Where, for every event, and what "enter" and "leave" are about; with more than one, all of them have to fit. dimension: "the_nether", "the_end", "overworld" or one of another mod. biome: names or tags, as in
    behavior.wild. structure: of this mod or of the game, or a tag. area: two corners, `((10, 60, 10), (30, 80, 30))`, in the overworld when there is no dimension. An event about nobody asks this of
    every player for themselves.

    to: who gets what it does: "self" (who did it; the default), "team" or "all"; an event about nobody is for all who are there. effect, sound, damage, heal, burn, inflict, push, lift, summon with count and most: as in block.on, at the place where it
    happened, or at each of them. radius: everybody within so many blocks instead. drop: `behavior.drop("gem", (1, 2))` or a name, straight into the inventory of a player, or on the ground where something was
    killed or broken. run: a command, once, as who did it or as the server.

    when, add, set: numbers of a player, their team or the server, as in block.on: those of who did it. first: only the first time that a player does this, ever; it is remembered as a number, `score.first_join`,
    that /scoreboard can take away. cooldown: seconds, for each player. chance: how often it goes on."""
    where = "rule.on"
    if event not in EVENTS:
        raise McfaError(where, f"there is no event {event!r}", f"use {', '.join(EVENTS)}")
    of, somebody = [of] if isinstance(of, str) else list(of), event in SOMEBODY
    if of and not SOMEBODY.get(event):
        raise McfaError(where, f"of={of!r} says nothing for {event!r}", "leave it out; " + (f"for a place use dimension, biome, structure or area" if event in ("enter", "leave") else f"it is for {', '.join(e for e, what in SOMEBODY.items() if what)}"))
    places = {"dimension": _names(where, dimension), "biome": _names(where, biome), "structure": _names(where, structure, own=True)}
    if area is not None:
        area = _corners(where, area)
        places["dimension"] = places["dimension"] or ["minecraft:overworld"]
    if event in ("enter", "leave") and not any(places.values()):
        raise McfaError(where, f"{event!r} does not say what", 'give the place: dimension="the_nether", biome="#is_forest", structure="tower" or area=((x, y, z), (x, y, z))')
    if event == "when" and not when:
        raise McfaError(where, "it does not say when", 'give what has to become true: on("when", when="score.kills>=10", ...)')
    if to is not None and to not in FOR:
        raise McfaError(where, f"to={to!r} is not known", f"use {', '.join(FOR)}")
    about = somebody or event == "when" and bool(re.search(r"\b(score|team)\.", when))
    if to in ("self", "team") and not about:
        raise McfaError(where, f"to={to!r}: nobody did it on {event!r}", 'use to="all", or leave it out')
    _something(where, f"on {event!r}", effect, sound, damage, heal, burn, inflict, push, lift, summon, run, drop, add, set, ways="effect, sound, damage, heal, burn, inflict, push, lift, drop, summon, run, add or set")
    if type(first) is not bool:
        raise McfaError(where, f"first={first!r} is not possible", "use first=True")
    if first:
        said = [event, *of, *places["dimension"] * (area is None), *places["biome"], *places["structure"], *(map(str, area or ())), when or ""]
        once = "score." + re.sub(r"[^a-z0-9]+", "_", "first " + " ".join(s.removeprefix("minecraft:") for s in said)).strip("_")
        add = {**(_numbers(where, "add", add, "used") or {}), once: 1}
        when = f"{when} & {once}==0" if when else f"{once}==0"
    for name, value, low, high in (("every", every, 0.05, 86400), ("chance", chance, 0, 1), ("cooldown", cooldown, 0, 86400)):
        _within(where, name, value, low, high)
    kind = SOMEBODY.get(event)
    made = _deed(where, "mcforall:rule", {"event": event, "of": _names(where, of, ("players",), own=True), "to": to or ("self" if about else "all"), **places, "area": area, "every": every, "chance": chance,
                                          "cooldown": cooldown, "drop": _drop(where, drop), **_shared(where, when, add, set, True)},
                 effect, "spot", None, sound, damage, heal, burn, inflict, push, lift, None, 0, 0, summon, count, most, False, run, radius)
    return Behavior(made.type, made.params, effects=made.effects, sounds=made.sounds, kinds=("summon", "of") if kind == "entity" else ("summon",), items=("of",) if kind == "item" else ())


def _corners(where: str, area) -> list[int]:
    try:
        (a, b) = area
        a, b = [int(v) for v in a], [int(v) for v in b]
        assert len(a) == len(b) == 3
    except (TypeError, ValueError, AssertionError):
        raise McfaError(where, f"area={area!r} is not possible", "use two corners in blocks: area=((10, 60, 10), (30, 80, 30))") from None
    return [*map(min, a, b), *map(max, a, b)]
