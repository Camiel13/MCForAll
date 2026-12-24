"""Rules for a whole mod: what happens without a creature, an item or a block of it, and what players see of it. `mod.rules(rule.on("kill", of="zombie", add="score.kills"), rule.board("Zombies", "{score.kills}"))`.

A player joins, dies, comes into a place, kills, gets, makes, breaks or places something, it becomes night, time passes, or a number is reached. What is done then has the same words as in
behavior.on, item.on and block.on. The server does it, so players of Java and Bedrock get the same.
"""
import re

from .behavior import BAR_COLORS, NAME, SHARED, Behavior, _deed, _drop, _earn, _filled, _names, _numbers, _shared, _something, _within
from .errors import McfaError

SOMEBODY = {"join": None, "back": None, "die": "entity", "kill": "entity", "got": "item", "made": "item", "used": "item", "broken": "block", "placed": "block", "enter": None, "leave": None, "earned": "advancement", "clicked": None}      # what of= names
EVENTS = (*SOMEBODY, "day", "night", "every", "when")
FOR = ("self", "team", "all")


def on(event: str, of=(), to: "str | None" = None, effect=None, sound=None, damage: float = 0, heal: float = 0, burn: float = 0, inflict=(), push: float = 0, lift: float = 0, radius: float = 0,
       drop=None, summon: "str | None" = None, count: int = 1, most: int = 8, run: "str | None" = None, when: "str | None" = None, add=None, set=None, first: bool = False, every: float = 60,
       chance: float = 1.0, cooldown: float = 0, dimension=(), biome=(), structure=(), area=None, say=None, go=None, take=None, team=None, best: "str | None" = None, earn: "str | None" = None, opens: "str | None" = None) -> Behavior:
    """When something happens anywhere, do something. Put them in `mod.rules(...)`.

    event, about one player: "join" (comes on the server), "die", "back" (stands up again after that), "kill" (a creature or a player), "got" (has more of an item than a moment ago, from wherever), "made"
    (took it out of a crafting table, a furnace or another place that makes it), "used" (with success, or a click with an item of this mod), "broken" and "placed" (a block), "earned" (an advancement of this mod or of the game), "enter" and "leave" (a place, see
    below), and "clicked", only for a button of `mod.menu`: `menu.button(..., rule.on("clicked", ...))`. About nobody: "day" and "night" (it becomes that), "every" (so many seconds, `every`), and "when" (what `when` says becomes true: of a player for a number of theirs, or once for
    `when="world.bosses>=3"`).
    of: what it is about, a name, a tag or some of them: who is killed or who killed ("die"), the item, or the block. Default: anything.

    Where, for every event, and what "enter" and "leave" are about; with more than one, all of them have to fit. dimension: "the_nether", "the_end", "overworld" or one of another mod. biome: names or tags, as in
    behavior.wild. structure: of this mod or of the game, or a tag. area: two corners, `((10, 60, 10), (30, 80, 30))`, in the overworld when there is no dimension. An event about nobody asks this of
    every player for themselves.

    to: who gets what it does: "self" (who did it; the default), "team", "all", or those for whom something holds: `to="score.playing==1"`; an event about nobody is for all who are there. best: of those only
    who has the most of a number, or with a "-" before it the least, such as a time: `best="score.points"`; with the same number all of them, and nobody who has 0. effect, sound, damage, heal, burn, inflict, push, lift, summon with count and most: as in block.on, at the place where it
    happened, or at each of them. radius: everybody within so many blocks instead. drop: `behavior.drop("gem", (1, 2))` or a name, straight into the inventory of a player, or on the ground where something was
    killed or broken. take: an item that they lose, `("ticket", 2)`, or by its name alone all that they have of it. say: a line in the chat, with numbers in it when you like, see `board`; "{player}" and the numbers are
    of who did it. go: a place that they are brought to, `(0, 80, 0)` in the overworld or `(0, 80, 0, "the_nether")`, or "back": where they were before the first time. team: a team of the game that they
    come in, "red", or `("red", "blue")`: the smallest of those; "none" takes them out. earn: an advancement that they get, of `mod.advancement` or of the game. opens: a screen of `mod.menu`. A color gives their name that color, and nobody can hurt their own team. run: a command, once, as who did it or as the server.

    when, add, set: numbers of a player, their team or the server, as in block.on: those of who did it, or with best= of who has the most. first: only the first time that a player does this, ever; it is remembered as a number, `score.first_join`,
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
        if not isinstance(to, str) or not re.search(r"[<>=]", to):
            raise McfaError(where, f"to={to!r} is not known", f'use {", ".join(FOR)}, or a condition such as "score.playing==1"')
        to = _shared(where, to, None, None, True)["when"]
    if best is not None and not re.fullmatch(rf"-?(score|team)\.([a-z][a-z0-9_-]*\.)?{NAME}", best):
        raise McfaError(where, f"best={best!r} is not a number of a player", 'use "score.points", or "-score.time" for who has the least')
    if best is not None and somebody and to in (None, "self"):
        raise McfaError(where, "best: there is only the one who did it", 'use to="all", to="team" or a condition')
    about = somebody or event == "when" and bool(re.search(r"\b(score|team)\.", when))
    if to in ("self", "team") and not about:
        raise McfaError(where, f"to={to!r}: nobody did it on {event!r}", 'use to="all", or leave it out')
    _something(where, f"on {event!r}", effect, sound, damage, heal, burn, inflict, push, lift, summon, run, drop, add, set, say, earn, opens, go, take, team,
               ways="effect, sound, damage, heal, burn, inflict, push, lift, drop, take, summon, go, team, say, earn, opens, run, add or set")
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
    made = _deed(where, "mcforall:rule", {"event": event, "of": [_earn(where, n) for n in of] if kind == "advancement" else _names(where, of, ("players",), own=True), "to": to or ("self" if about else "all"), **places, "area": area, "every": every, "chance": chance,
                                          "cooldown": cooldown, "drop": _drop(where, drop), "best": best, "go": _place(where, go), "take": _take(where, take), "team": _teams(where, team), **_shared(where, when, add, set, True, say, earn, opens)},
                 effect, "spot", None, sound, damage, heal, burn, inflict, push, lift, None, 0, 0, summon, count, most, False, run, radius)
    return Behavior(made.type, made.params, effects=made.effects, sounds=made.sounds, kinds=("summon", "of") if kind == "entity" else ("summon",), items=("of",) if kind == "item" else ())


def board(title, *lines, when: "str | None" = None) -> Behavior:
    """A list at the side of the screen: tasks and how far they are, or the score of a game. Each player sees their own numbers, always as they are now.

    title: above it. lines: up to 15 texts, or `rule.line(text, when=...)` for one that is only there under a condition. when: under which condition the list is there. Without a line there is no list, and of more
    than one board a player sees the first that fits.

    Texts here and in `say=` may be one per language, and may have numbers in them: {score.tasks} of the player, {team.points} of their team, {world.left} of the server, {time world.left} as 1:05, {best score.points}
    for the names of who has the most of all who are there, and {player}. It lies over what `/scoreboard objectives setdisplay sidebar` shows, for as long as it is there. Players of Java and Bedrock both see it."""
    where = "rule.board"
    lines = [line(x) if isinstance(x, (str, dict)) else x for x in lines]
    if not lines or len(lines) > 15 or not all(getattr(x, "type", None) == "mcforall:line" for x in lines):
        raise McfaError(where, f"{len(lines)} lines: {[x for x in lines if getattr(x, 'type', None) != 'mcforall:line'] or 'it needs 1 to 15'}", 'use texts and rule.line(...): rule.board("Tasks", "Zombies {score.zombies}/10")')
    return Behavior("mcforall:board", {"title": _filled(where, "title", title, 60), **_only(where, when), "steps": lines})


def line(text, when: "str | None" = None) -> Behavior:
    """One line of a `rule.board`, that is only there while a condition holds: `rule.line("Bring 3 gems: {score.gems}/3", when="score.quest==1")`. text: as in board."""
    return Behavior("mcforall:line", {"text": _filled("rule.line", "text", text, 120), **_only("rule.line", when)})


def bar(text, value: str, most: "int | str" = 100, color: str = "white", parts: int = 1, when: "str | None" = None) -> Behavior:
    """A bar at the top of the screen that shows a number: the time that is left, the health of a gate, how far a team is. `rule.bar("{time world.left}", "world.left", 120, when="world.left>=1")`.

    text: above it, with numbers when you like, as in board. value: the number that fills it, and most: with how much it is full, or the name of a number. color: pink, blue, red, green, yellow, purple or white. parts: 1, or
    notches at 6, 10, 12 or 20. when: under which condition it is there. Players of Java and Bedrock both see it."""
    where = "rule.bar"
    if color not in BAR_COLORS or parts not in (1, 6, 10, 12, 20):
        raise McfaError(where, f"color={color!r}, parts={parts!r} is not possible", f"colors: {', '.join(BAR_COLORS)}; parts: 1, 6, 10, 12, 20")
    for name, one in (("value", value), ("most", most)):
        if not (name == "most" and type(one) is int and one > 0) and not (isinstance(one, str) and re.fullmatch(rf"{SHARED}{NAME}", one)):
            raise McfaError(where, f"{name}={one!r} is not possible", 'use the name of a number, such as "world.left"' + (", or a whole number above 0" if name == "most" else ""))
    return Behavior("mcforall:bar", {"text": _filled(where, "text", text, 120), "value": value, "most": str(most), "color": color, "parts": parts, **_only(where, when)})


def _only(where: str, when) -> dict:
    return {"when": _shared(where, when, None, None, True)["when"]}


def _place(where: str, go):
    if go is None or go == "back":
        return go
    if not isinstance(go, (tuple, list)) or len(go) not in (3, 4) or not all(type(v) in (int, float) and abs(v) < 3e7 for v in go[:3]) or len(go) == 4 and not isinstance(go[3], str):
        raise McfaError(where, f"go={go!r} is not a place", 'use (0, 80, 0), (0, 80, 0, "the_nether") or "back"')
    return [_names(where, go[3] if len(go) == 4 else "overworld")[0], *go[:3]]


def _take(where: str, take):
    if take is None:
        return None
    name, count = (take, 0) if isinstance(take, str) else take if isinstance(take, (tuple, list)) and len(take) == 2 else (None, 0)
    if not isinstance(name, str) or name[:1] == "#" or type(count) is not int or not 0 <= count <= 9999:
        raise McfaError(where, f"take={take!r} is not possible", 'use one item, "ticket", or with how many: ("ticket", 2)')
    return [_names(where, name, own=True)[0], count]


def _teams(where: str, team) -> list:
    out = [team] if isinstance(team, str) else list(team or ())
    if not all(isinstance(t, str) and re.fullmatch(NAME, t) for t in out) or "none" in out and len(out) > 1:
        raise McfaError(where, f"team={team!r} is not possible", 'use a name such as "red", some of them: ("red", "blue"), or "none"')
    return out


def _corners(where: str, area) -> list[int]:
    try:
        (a, b) = area
        a, b = [int(v) for v in a], [int(v) for v in b]
        assert len(a) == len(b) == 3
    except (TypeError, ValueError, AssertionError):
        raise McfaError(where, f"area={area!r} is not possible", "use two corners in blocks: area=((10, 60, 10), (30, 80, 30))") from None
    return [*map(min, a, b), *map(max, a, b)]
