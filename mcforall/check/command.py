"""Reads a command of `run=` as the game would, with the commands that a version of Minecraft really has.

It is careful: whatever it does not know for certain passes. Data between brackets is only looked at as far as those have to close.
"""
import re
from functools import lru_cache

from .. import names

NUMBER = r"-?(?:\d+\.?\d*|\.\d+)"
ID = r"(?:[a-z0-9_.-]+:)?[a-z0-9_./-]+"
ONE_OF = {"bool": ("true", "false"), "gamemode": ("survival", "creative", "adventure", "spectator"), "entity_anchor": ("eyes", "feet")}
FORMS = {"angle": rf"~(?:{NUMBER})?|{NUMBER}", "time": rf"{NUMBER}[dst]?", "int_range": r"-?\d+(?:\.\.(?:-?\d+)?)?|\.\.-?\d+", "float_range": rf"-?\d+(?:\.\d+)?(?:\.\.(?:{NUMBER})?)?|\.\.{NUMBER}",
         "swizzle": "[xyz]{1,3}", "string word": r"[0-9A-Za-z_.+-]+", "objective": r"[0-9A-Za-z_.+-]+", "team": r"[0-9A-Za-z_.+-]+", "function": f"#?{ID}", "dimension": ID, "id": ID}
PLACES = {"vec3": 3, "block_pos": 3, "vec2": 2, "column_pos": 2, "rotation": 2}
LIKE = {"vec3": "a place such as ~ ~1 ~", "block_pos": "a block such as ~ ~-1 ~", "vec2": "two numbers", "column_pos": "two whole numbers", "rotation": "two numbers", "time": "a time such as 5s or 20t",
        "int_range": "a range such as 1..5", "float_range": "a range such as 0.5..2", "angle": "an angle", "swizzle": "axes such as xz", "nbt_compound_tag": "data such as {Tags:[\"a\"]}",
        "entity": "a name or a selector such as @s", "score_holder": "a name or a selector such as @s"}
OPEN = {"{": "}", "[": "]"}

# What `/mcfa` takes, in the words of names.json. "own ...": a name of this mod
_PLACE = "<place vec3>!"
MCFA = {"list!": {}, "status!": {}, "menu": {"<menu own menu>!": {"<players entity players>!": {}}}, "music": {"stop!": {"<players entity players>!": {}}, "<music own music>!": {"<players entity players>!": {}}}, "inflict": {"<targets entity>!": {"<status own status>!": {"<seconds float 0..3600>!": {"<level float 1..10>!": {}}}}}, "play": {"<targets entity>": {"<clip string word>!": {}}}, "pose": {"<targets entity>": {"<clip string word>": {"<seconds float 0..>!": {}}}},
        "go": {"<targets entity>": {_PLACE: {}}}, "talk": {"<target entity one>!": {"<page string word>!": {}}}, "choose": {"<number float 1..99>!": {}},
        "variant": {"<targets entity>": {"<name string word>!": {}}}, "home": {"<targets entity>!": {_PLACE: {}}}, "number": {"<targets entity>": {"<name string word>!": {"<value float>!": {}}}},
        "score": {"<name string word>!": {"<value float>!": {}}}, "fly": {"<targets entity>": {"up!": {}, "down!": {}}}, "attack": {"<targets entity>": {"<attack string word>!": {"<enemy entity one>!": {}}}},
        "mind": {"<targets entity>": {"<on bool>!": {}}}, "flag": {"<targets entity>": {"<name string word>!": {"<value bool>!": {}}}},
        "fog": {"list!": {}, "remove": {"<name string word>!": {}}, "place": {"<name string word>": {"<fog own fog>": {"<from block_pos>": {"<to block_pos>!": {}}}}}},
        "ambient": {"list!": {}, "remove": {"<name string word>!": {}}, "place": {"<name string word>": {"<effect own effect>": {_PLACE: {"<scale float 0.05..20>!": {"<every float 0.1..3600>!": {}}}}}}},
        "physics": {"<targets entity>!": {"<setting string word>": {"<value float 0..>!": {}}}}, "push": {"<targets entity>": {"<x float -60..60>": {"<y float -60..60>": {"<z float -60..60>!": {}}}}},
        "place": {"<entity own entity>!": {_PLACE: {}}}, "items!": {"<page float 1..99>!": {}}, "give": {"<entity own thing>!": {"<players entity players>!": {"<count float 1..99>!": {"<slot string word>!": {}}}}}, "structure": {"<structure own structure>!": {_PLACE: {"<turn float -360..360>!": {}}}},
        "wild": {"<entity own entity>!": {_PLACE: {}}}, "remove!": {"<targets entity>!": {}}, "release": {"<players entity players>!": {}},
        "sound": {"<id own sound>!": {_PLACE: {"<volume float 0.05..4>!": {}}}}, "effect": {"<id own effect>!": {_PLACE: {"to": {"<there vec3>!": {}}, "<scale float 0.05..20>!": {}}}}}


class Wrong(Exception):
    """at: where in the command. rank: a name that is not there says more than a word that does not fit at the same place."""

    def __init__(self, at: int, cause: str, fix: str, rank: int = 0):
        super().__init__(cause)
        self.at, self.cause, self.fix, self.rank = at, cause, fix, rank


@lru_cache(None)
def _key(key: str) -> tuple:
    """(name, parser or None, whether it can end here, where it goes on or None, versions or None) of a key of names.json."""
    m = re.fullmatch(r"(?:<(\S+) ([^>]+)>|([^!>@]+|>=?))(!?)(?:>(\w*))?(?:@(.+))?", key)
    return m[1] or m[3], m[2], bool(m[4]), m[5], names.spans(m[6]) if m[6] else None


def roots(version: str) -> list[str]:
    return [*(k[0] for k in map(_key, names.data()["commands"]) if k[4] is None or version in k[4]), "mcfa"]


def foreign(command: str, version: str) -> "str | None":
    """The first word when no command of the game or of this tool begins with it: one of another mod, or a mistake."""
    word = command.strip().split(" ")[0]
    return word if word and word not in roots(version) else None


def wrong(command: str, version: str, mod=None) -> "tuple[str, str] | None":
    """(what is wrong, how to fix it), or None. mod: whose names may be in it."""
    if not command.strip():
        return "it is empty", 'write a command, such as "effect give @p speed 10"'
    try:
        _begin(command, 0, version, mod)
    except Wrong as e:
        before = command[:e.at].rstrip()
        return (f"after \"{before[-60:]}\" " if before else "") + e.cause, e.fix
    return None


def _begin(text: str, at: int, version: str, mod) -> None:
    """A command from its first word on, also after `execute ... run`. One of another mod passes, unless it looks like a slip of the pen."""
    if word := foreign(text[at:], version):
        if len(word) > 3 and (close := names.near(word, roots(version))):
            raise Wrong(at, f"the game has no command {word!r}", f"did you mean {close[0]!r}? When another mod brings it, this is right", 1)
        return
    _follow(text, at, {**names.data()["commands"], "mcfa": MCFA}, version, mod)


def _follow(text: str, at: int, level: dict, version: str, mod) -> None:
    """Go on from `at` with one of the words that can come there. The mistake that is told is that of the way that came furthest."""
    ways = [(k, below) for key, below in level.items() if (k := _key(key))[4] is None or version in k[4]]
    end = text.find(" ", at)
    word = text[at:] if end < 0 else text[at:end]
    same = [(k, below) for k, below in ways if k[1] is None and k[0] == word]
    furthest = None
    for (name, parser, stops, goes, _), below in same or [w for w in ways if w[0][1] is not None]:
        try:
            to = at + len(word) if parser is None else _read(parser, text, at, version, mod)
            if to < len(text) and text[to] != " ":
                raise Wrong(to, f"{text[to:].split(' ')[0]!r} is too much", "leave a space between two parts, and none inside one")
            if goes:
                below = next(x for k, x in names.data()["commands"].items() if _key(k)[0] == goes)
            if to >= len(text) or not text[to:].strip():
                if not stops:
                    raise Wrong(len(text), "it is not complete", f"then comes {_expected(below, version) if goes != '' else 'another command'}")
                return
            if goes == "":
                _begin(text, to + 1, version, mod)
                return
            if not below:
                raise Wrong(to, f"{text[to:].strip()[:60]!r} is too much", "the command is complete before that")
            _follow(text, to + 1, below, version, mod)
            return
        except Wrong as e:
            if furthest is None or (e.at, e.rank) > (furthest.at, furthest.rank):
                furthest = e
    literal = [k[0] for k, _ in ways if k[1] is None]
    if furthest is None or furthest.at <= at and furthest.rank == 0 and literal:
        close = names.near(word, literal)
        raise Wrong(at, f"{word!r} is not possible", (f"did you mean {close[0]!r}? " if close else "") + f"There comes {_expected(level, version)}")
    raise furthest


def _expected(level: dict, version: str) -> str:
    out = [k[0] if k[1] is None else f"<{k[0]}>" for k in map(_key, level) if k[4] is None or version in k[4]]
    return ", ".join(out[:12]) + (f" or one of {len(out) - 12} more" if len(out) > 12 else "") if out else "nothing"


def _balanced(text: str, at: int) -> int:
    """The end of one piece of data: spaces count only inside brackets and quotes."""
    stack, i = [], at
    while i < len(text):
        c = text[i]
        if c in "\"'" and (stack or i == at):
            start, i = i, i + 1
            while i < len(text) and text[i] != c:
                i += 2 if text[i] == "\\" else 1
            if i >= len(text):
                raise Wrong(start, f"the quote {c} is not closed", f"add {c} where the text ends")
        elif c in OPEN:
            stack.append((c, i))
        elif stack and c == OPEN[stack[-1][0]]:
            stack.pop()
        elif c == " " and not stack:
            break
        i += 1
    if stack:
        raise Wrong(stack[-1][1], f"the bracket {stack[-1][0]} is not closed", f"add {OPEN[stack[-1][0]]}")
    return i


def _read(parser: str, text: str, at: int, version: str, mod) -> int:
    """Where this argument ends."""
    kind, *more = parser.split(" ")
    word = re.match(r"[^ ]*", text[at:])[0]
    if not word:
        raise Wrong(at, "a part is missing", "there are two spaces, or something was left out")
    if parser == "string greedy" or kind == "message":
        return len(text)
    if kind in ONE_OF:
        if word not in ONE_OF[kind]:
            raise Wrong(at, f"{word!r} is not possible", f"use {', '.join(ONE_OF[kind])}")
        return at + len(word)
    if kind in ("integer", "long", "float", "double"):
        return _number(kind, more[0] if more else "..", word, at)
    if kind in PLACES:
        return _place(kind, text, at)
    if kind in ("entity", "score_holder"):
        return _selector(text, at, "players" in more, "one" in more, version, mod) if word[0] == "@" else at + len(word)
    if kind in ("item_stack", "item_predicate", "block_state", "block_predicate", "particle"):
        return _thing(kind, text, at, version, mod)
    if kind in ("resource", "resource_or_tag"):
        if more[0] != "other":
            _name(more[0], word, at, version, mod, kind == "resource_or_tag")
        return at + len(word)
    if kind == "own":
        _own(more[0], word, at, mod)
        return at + len(word)
    if form := FORMS.get(parser):
        if not re.fullmatch(form, word):
            raise Wrong(at, f"{word!r} is not possible", f"use {LIKE.get(kind, 'a name in small letters' if kind in ('id', 'dimension', 'function') else 'one word')}")
        return at + len(word)
    if kind == "nbt_compound_tag" and word[0] != "{":
        raise Wrong(at, f"{word!r} is not possible", f"use {LIKE[kind]}")
    return _balanced(text, at)


def _number(kind: str, limits: str, word: str, at: int) -> int:
    whole = kind in ("integer", "long")
    if not re.fullmatch(r"-?\d+" if whole else NUMBER, word):
        raise Wrong(at, f"{word!r} is not a {'whole ' if whole else ''}number", "use for example 5")
    low, high = (float(x) if x else None for x in limits.split(".."))
    if low is not None and float(word) < low or high is not None and float(word) > high:
        raise Wrong(at, f"{word} is not possible", "use " + (f"{low:g} to {high:g}" if None not in (low, high) else f"{low:g} or more" if high is None else f"{high:g} or less"), 1)
    return at + len(word)


def _place(kind: str, text: str, at: int) -> int:
    whole, parts, end = kind in ("block_pos", "column_pos"), [], at
    for i in range(PLACES[kind]):
        m = re.match(rf"([~^]?)({NUMBER})?(?= |$)", text[end:])
        if not m or not m[0] or whole and not m[1] and "." in m[2]:
            raise Wrong(end if parts else at, f"{text[end:].split(' ')[0]!r} is not possible" if text[end:] else "the place is not complete", f"use {LIKE[kind]}")
        parts.append(m[1])
        end += m.end() + (i + 1 < PLACES[kind])
    if "^" in parts and set(parts) != {"^"}:
        raise Wrong(at, "^ goes only with ^", "use ^ for all numbers of a place, or for none", 1)
    return end


def _selector(text: str, at: int, players: bool, one: bool, version: str, mod) -> int:
    m = re.match(r"@([a-z])(?=[ \[]|$)", text[at:])
    if not m or m[1] not in "praesn":
        raise Wrong(at, f"{text[at:].split(' ')[0]!r} is not a selector", "use @s, @p, @a, @e, @n or @r", 1)
    end, inside = at + 2, {}
    if text[end:end + 1] == "[":
        start, end = end + 1, _balanced(text, end)
        if text[end - 1] != "]":
            raise Wrong(end - 1, f"{text[end - 1]!r} is too much", "a selector ends with ]")
        for part in re.finditer(r"(?:[^,\"'{\[]|\"(?:\\.|[^\"])*\"|'(?:\\.|[^'])*'|\{[^{}]*\}|\[[^\]]*\]|[{\[])+", text[start:end - 1]):
            key, _, value = part[0].partition("=")
            inside.setdefault(key.strip(), []).append(value.strip())
            if key.strip() == "type" and value.strip():
                _name("entity", value.strip().lstrip("!").strip(), start + part.start(), version, mod, True)
    if players and m[1] in "en" and not {"player", "minecraft:player"} & set(inside.get("type", ())):
        raise Wrong(at, f"@{m[1]} is not only players, and this is for players", "use @a, @p or @s, or add type=player", 1)
    if one and (m[1] in "ae" and "1" not in inside.get("limit", ()) or m[1] in "prn" and set(inside.get("limit", ("1",))) != {"1"}):
        raise Wrong(at, f"{text[at:end]} can be more than one, and there is room for one here", "add limit=1: @e[type=pig,sort=nearest,limit=1]", 1)
    return end


def _thing(kind: str, text: str, at: int, version: str, mod) -> int:
    """An item or a block with what is known of it, or a particle."""
    what = kind.split("_")[0]
    m = re.match(rf"#?{ID}|\*", text[at:])
    if not m:
        raise Wrong(at, f"{text[at:].split(' ')[0]!r} is not possible", f"use the name of {'an item' if what == 'item' else f'a {what}'}")
    name, end = m[0], at + m.end()
    if name != "*":
        _name(what, name, at, version, mod, kind.endswith("predicate"))
    if text[end:end + 1] == "[" and what != "particle":
        start, end = end, _close(text, end)
        plain = name.removeprefix("minecraft:")
        if what == "block" and version in names.table("block").get(plain, ()):
            own = dict(p.split("=", 1) for p in re.sub(r"\s", "", text[start + 1:end - 1]).split(",") if "=" in p)
            if said := state(plain, own, version):
                raise Wrong(start, *said, 1)
    if text[end:end + 1] == "{":
        if what == "item":
            raise Wrong(end, "an item has no { }", 'data of an item goes between [ ], such as stick[custom_name="Wand"]', 1)
        end = _close(text, end)
    return end


def _close(text: str, at: int) -> int:
    """The end of what one bracket holds, also when another one follows at once."""
    end = _balanced(text, at)
    depth, quote, i = 0, None, at
    while i < end:
        c = text[i]
        if quote:
            i += c == "\\"
            quote = None if c == quote else quote
        elif c in "\"'":
            quote = c
        else:
            depth += (c in "[{") - (c in "]}")
            if depth == 0:
                return i + 1
        i += 1
    return end


def state(block: str, own: dict, version: str) -> "tuple[str, str] | None":
    """What is wrong with the states that a block of the game is given."""
    there = names.states(block, version)
    for k, v in own.items():
        if k not in there:
            close = names.near(k, there)
            return f"{block!r} has no state {k!r}", (f"did you mean {close[0]!r}? " if close else "") + (f"It has: {', '.join(there)}" if there else "It has none: leave out the [ ]")
        if v not in there[k]:
            close = names.near(v, there[k])
            return f"{block!r} cannot have {k}={v}", (f"did you mean {close[0]!r}? " if close else "") + f"It can be: {', '.join(there[k])}"
    return None


def _name(kind: str, name: str, at: int, version: str, mod, tags: bool) -> None:
    """A name of the game or of this mod. One of another mod always passes."""
    tag, plain = name[:1] == "#", name.lstrip("#")
    if not re.fullmatch(ID, plain) or tag and not tags:
        raise Wrong(at, f"{name!r} is not possible", f"use the name of {'an' if names.WORDS[kind][0] in 'aeiou' else 'a'} {names.WORDS[kind]}" + ("" if not tag else ", without #"))
    owner, _, short = plain.rpartition(":")
    if mod is not None and owner == mod.id and not tag:
        if kind == "item":
            raise Wrong(at, f"{name!r} is an item of this mod, which the game knows only as a potato with a note in it", f"use `mcfa give {name} <players>`, or in a test of an item: *[custom_data~{{mcforall_item:\"{name}\"}}]", 1)
        own = {"entity": mod.entities, "block": mod.blocks, "sound": mod.heard(), "structure": mod.structures}.get(kind)
        if own is not None and short not in own:
            close = names.near(short, own)
            raise Wrong(at, f"this mod has no {names.WORDS[kind]} {short!r}", f"did you mean {mod.id}:{close[0]}?" if close else f"it has: {', '.join(own) or 'none yet'}", 1)
    if owner in ("", "minecraft") and version not in names.table(("#" if tag else "") + kind).get(short, ()):
        there = names.known(("#" if tag else "") + kind, version)
        own = {"entity": mod.entities, "block": mod.blocks, "structure": mod.structures}.get(kind, ()) if mod is not None else ()
        close = f"{mod.id}:{short}" if short in own else next(iter(names.near(short, there)), None)
        raise Wrong(at, f"there is no {names.WORDS[kind]}{' tag' if tag else ''} {name!r}", f"did you mean {('#' if tag else '') + close!r}?" if close else f"look for it with `mcfa names {short}`", 1)


def _plans(mod) -> dict:
    """The names of the files of its structures: a plan of a list has a number."""
    from ..export.structures import pools
    return {name: plan for s in mod.structures.values() for all_ in pools(s).values() for name, plan, _ in all_}


def _own(kind: str, name: str, at: int, mod) -> None:
    """Something that this tool made: an id with the namespace of its mod."""
    if not re.fullmatch(ID, name):
        raise Wrong(at, f"{name!r} is not a name", "use small letters, as in my_mod:name")
    if mod is None:
        return
    own = {"status": mod.statuses, "menu": mod.menus, "music": mod.pieces, "effect": mod.effects, "entity": mod.entities, "fog": mod.fogs, "sound": mod.heard(), "thing": {**mod.entities, **mod.items},
           "structure": _plans(mod) if kind == "structure" else {}}[kind]
    owner, _, short = name.rpartition(":")
    if owner in ("", mod.id) and (not owner or short not in own):
        close = [short] if short in own else names.near(short, own)
        raise Wrong(at, f"there is no {'entity or item' if kind == 'thing' else 'status effect' if kind == 'status' else kind} {name!r}", f"did you mean {mod.id}:{close[0]}?" if close else f"this mod has: {', '.join(own) or 'none yet'}", 1)
