"""`mcfa list` and `mcfa describe`: the public API straight from its docstrings. `mcfa docs`: the pages about a subject."""
import difflib
import functools
import inspect
import re
import traceback
from pathlib import Path

import mcforall

from . import paths
from .errors import McfaError
from .words import MISSING, WORDS


def _add_entry(out: dict[str, object], name: str, thing: object) -> None:
    out[name] = thing
    if inspect.ismodule(thing) or inspect.isclass(thing):
        for part, value in vars(thing).items():
            package = hasattr(thing, "__path__")       # a package says in __all__ what is public
            value = value.__func__ if isinstance(value, staticmethod) else value
            is_local_class = inspect.isclass(value) and (value.__module__ == thing.__name__ or part in getattr(thing, "__all__", ()))
            if part.startswith("_") or not (inspect.isfunction(value) or isinstance(value, property) or (package and inspect.isclass(value)) or is_local_class):
                continue
            listed = part in getattr(thing, "__all__", ())
            if package and not listed:
                continue
            if inspect.isfunction(value) and (not value.__module__.startswith("mcforall")
                                              or inspect.ismodule(thing) and not package and not listed and value.__module__ != thing.__name__):
                continue
            if (value.fget if isinstance(value, property) else value).__doc__:
                out[f"{name}.{part}"] = value
                if is_local_class:                     # what rig.chain and others return has methods of its own
                    out |= {f"{name}.{part}.{k}": v for k, v in vars(value).items() if inspect.isfunction(v) and v.__doc__ and not k.startswith("_")}


ANSWERS = ("Recording", "Recordings", "Now", "Attacks", "Opponent", "StandIn")


@functools.cache
def catalog() -> dict[str, object]:
    """Every public name, with the methods and functions below it."""
    from .lab import alone, bench, play, record, trial

    out: dict[str, object] = {}
    for name in mcforall.__all__:
        if name == "mod":
            continue  # the same methods as Mod
        _add_entry(out, name, getattr(mcforall, name))
    for name, module in (("trial", trial), ("bench", bench), ("Play", play.Play), ("Creature", play.Creature), ("Recording", record.Recording), ("Recordings", record.Recordings), ("Now", record.Now), ("Attacks", record.Attacks),
                         ("Opponent", record.Opponent), ("StandIn", alone.StandIn)):                 # the last six: ANSWERS
        _add_entry(out, name, module)
    return out


def summary(thing) -> str:
    """The first line of its docstring, in whole sentences."""
    text = (inspect.getdoc(thing) or "").split("\n\n")[0].split("\n")
    if len(text) == 1 or text[0][-1:] in ".:)":
        return text[0]
    ends = [m.end() for m in re.finditer(r"[.](?= |$)", " ".join(text))]
    return " ".join(text)[:max([e for e in ends if e <= len(text[0])], default=min(ends, default=len(text[0])))]


def about(name: str, thing) -> str:
    """What a name does, in a line. Of name(parameter=) what its docstring says of that parameter."""
    parameter = name.partition("(")[2].rstrip("=)")
    text = " ".join((inspect.getdoc(thing) or "").split())
    found = parameter and (re.search(rf"(?:^|(?<=[.;] ))(?:\w+, )*{parameter}(?:, \w+)*(?: [^:.]{{0,40}})?: .*?(?=\. |\.$|$)", text))
    return found[0].strip()[:300] if found else summary(thing)


def overview(items: dict) -> list[str]:
    """Every subject in one line, with the names of what is in it."""
    inside, answers = {}, [n for n in ANSWERS if n in items]
    for name in items:
        top, _, rest = name.partition(".")
        if top in answers:
            continue
        inner = "." in rest and getattr(items.get(name.rpartition(".")[0]), "whole", False)
        inside.setdefault(top, []).extend([rest] if rest and not inner else [])
    return [f"{top}: {', '.join(names) or summary(items[top])}" for top, names in inside.items()] + ([f"{', '.join(answers)}: what Play.record and Play.mind give"] if answers else [])


def _stems(word: str) -> set[str]:
    """A word as it may be written: spawning is spawn, enemies is enemy."""
    word = word.lower().replace(" ", "_").replace("-", "_")
    cut = {word} | {word.removesuffix(end) + more for end, more in (("s", ""), ("es", ""), ("ies", "y"), ("ing", ""), ("ing", "e"), ("ed", ""), ("ed", "e"), ("er", ""), ("er", "e")) if word.endswith(end) and len(word) - len(end) > 2}
    return cut | {w[:-1] for w in cut if len(w) > 4 and w[-1] == w[-2]}           # running, hitting


def meant(word: str, within: str = "") -> list[str]:
    """The names that somebody may mean with a word of their own, such as "projectile": behavior.throw. within: those of this module first."""
    asked = _stems(word)
    found = sorted((k for k, words in WORDS.items() if word.lower().replace(" ", "_") in words.split()), key=lambda k: "(" in k)      # a whole function before a parameter
    found += [k for k, words in WORDS.items() if k not in found and any(asked & _stems(w) for w in (*words.split(), re.split(r"[.(]", k.rstrip("=)"))[-1]))]
    return sorted(found, key=lambda k: not within or k.split(".")[0] != within)


def missing(word: str) -> "str | None":
    """What to say of something that the tool cannot make, or None."""
    asked = _stems(word)
    return next((f"MCForAll cannot make {text}" for words, text in MISSING.items() if any(asked & _stems(w) for w in words.split())), None)


def subject(word: str, items: dict) -> dict:
    """What belongs to a part of the API, such as "mat", "rig.Chain" or "mod.entity"; of another word first what it means here (words.py), then everything that has it in its name or its docstring.
    A parameter is written as name(parameter=)."""
    word = "Mod" + word[3:] if word == "mod" or word.startswith("mod.") else word
    found = {k: v for k, v in items.items() if k == word or k.startswith(word + ".")} or {k: v for k, v in items.items() if k.lower() == word.lower() or k.lower().startswith(word.lower() + ".")}
    if not found:
        about = set(mentions(word, items, len(items)))
        found = {k: items[k.partition("(")[0]] for k in meant(word)} | {k: v for k, v in items.items() if word.lower() in k.lower() or k in about}
    if not found or missing(word) and not meant(word):
        if missing(word):
            raise McfaError(f"list {word!r}", missing(word), "use what comes closest, or make this part in Java: `mcfa docs integrate`" + (f". The word is also in {', '.join(list(found)[:6])}" if found else ""))
        raise McfaError(f"list {word!r}", "nothing in the API is about that", f"try another word, or use a subject: {', '.join(k for k in items if '.' not in k)}")
    return found


def named(name: str) -> dict[str, object]:
    """What somebody means with a name such as "b.hunt", "mod.entity" or "fur": every entry that has it. Refuses one that is not there, with what comes close."""
    items = catalog()
    if name.startswith("mod."):
        name = "Mod." + name[4:]
    if name.startswith("b."):                                        # as the docs import it
        name = "behavior." + name[2:]
    owner, _, part = name.rpartition(".")
    if name not in items and inspect.isclass(items.get(owner)):      # rig.Leg.dress is that of rig.Limb
        above = (f"{owner.rpartition('.')[0]}.{c.__name__}.{part}".lstrip(".") for c in items[owner].__mro__)
        name = next((k for k in above if k in items), name)
    low = name.lower()
    found = {k: v for k, v in items.items() if k == name} or {k: v for k, v in items.items() if k.lower().endswith(f".{low}") or k.lower() == low}
    if not found:
        word = name.split(".")[-1]
        lacks = None if meant(word) else missing(word)
        close, told = [] if lacks else _close(name, items), [] if meant(word) else mentions(word, items)
        fix = f"did you mean {' or '.join(close)}? " if close else ""
        raise McfaError(f"describe {name!r}", "there is no such name" + (f", and {lacks}" if lacks else ""), fix + (f"it is mentioned in {', '.join(told)}. " if told else "") + "`mcfa list <word>` searches")
    return found


def _inside(key: str, thing) -> dict[str, str]:
    """What is below a module or a class, each with its summary."""
    if "." in key and not inspect.isclass(thing):
        return {}
    above = [key] + [key.rpartition(".")[0] + "." + c.__name__ for c in thing.__mro__[1:-1]] if inspect.isclass(thing) else [key]
    return {k: summary(v) for a in above for k, v in catalog().items() if k.startswith(a + ".")}


def _signature(thing) -> str:
    try:
        return str(inspect.signature(thing)) if callable(thing) else ""
    except ValueError:
        return ""


def describe(name: str) -> str:
    out = []
    for key, thing in named(name).items():
        out.append(f"{key}{'' if getattr(thing, 'whole', False) else _signature(thing)}\n\n{inspect.getdoc(thing)}")
        if getattr(thing, "whole", False):             # everything in it with its explanation: who reads this needs all of it
            out.append("\n".join(f"  {n}{_signature(v)}: {' '.join(inspect.getdoc(v).split())}" for n, v in vars(thing).items() if not n.startswith("_") and (isinstance(v, property) or inspect.isfunction(v))))
            continue
        out += ["\n".join(f"  {k} - {v}" for k, v in parts.items())] if (parts := _inside(key, thing)) else []
    return "\n\n".join(out)


def described(name: str) -> dict[str, dict]:
    """The same as data, per name: what kind of thing it is, what it does, everything that it takes, what it gives, and what is in it."""
    from .signature import takes
    out = {}
    for key, thing in named(name).items():
        kind = "class" if inspect.isclass(thing) else "module" if inspect.ismodule(thing) else "value" if isinstance(thing, property) else "function"
        out[key] = {"kind": kind, "summary": summary(thing), "text": inspect.getdoc(thing), "words": sorted({w for k, words in WORDS.items() if k.partition("(")[0] == key for w in words.split()})}
        if signature := _signature(thing):
            gives = inspect.signature(thing).return_annotation
            out[key] |= {"signature": key + signature, "takes": takes(thing)}
            if gives is not inspect.Signature.empty and kind == "function":
                out[key]["gives"] = gives if isinstance(gives, str) else getattr(gives, "__name__", str(gives))
        if inside := _inside(key, thing):
            out[key]["parts"] = inside
    return out


def pages() -> dict[str, str]:
    """The pages in docs/ and their titles."""
    return {p.stem: p.read_text(encoding="utf-8").split("\n", 1)[0].lstrip("# ") for p in sorted((paths.TOOL_ROOT / "docs").glob("*.md"))}


LONG = 8000                                            # characters: of a longer page `mcfa docs` first shows the parts


def parts(name: str) -> dict[str, str]:
    """The parts of a page by their heading, in order; what comes before the first one has the title of the page."""
    out, title, fenced = {}, "", False
    for line in page(name).splitlines(keepends=True):
        fenced ^= line.startswith("```")
        if not fenced and re.match(r"#+ ", line):
            title = line.strip("# \n")
            out[title] = ""
        out[title] += line
    return {k: v.strip("\n") for k, v in out.items() if v.strip("\n#").strip() != k}


def contents(name: str) -> list[str]:
    """A line for each part of a page: how long it is, and its heading."""
    return [f"  {len(text) / 1000:4.1f} kB  {title}" for title, text in parts(name).items()]


def about_word(word: str, within: "str | None" = None) -> list[tuple[str, str]]:
    """(page, heading) of the parts that tell about a word, the best first: in the heading, in the text, or, which counts less, in what a function is used for that the word means (words.py)."""
    asked, calls = _stems(word), {k.partition("(")[0].split(".")[-1] for k in meant(word)[:3]}
    found = []
    for name in [within] if within else pages():
        for title, text in parts(name).items():
            heading = {s for w in re.findall(r"\w+", title) for s in _stems(w)}
            score = 50 * bool(asked & heading or word.lower() in title.lower()) + min(30, 2 * len(re.findall(rf"\b{re.escape(min(asked, key=len))}\w{{0,3}}\b", text, re.I)))
            score += sum(min(8, 3 * len(re.findall(rf"\b(?:\w+\.){c}\(", text))) for c in calls)
            if score:
                found.append((-score, name, title))
    return [(name, title) for _, name, title in sorted(found, key=lambda f: f[0])]


def page(name: str) -> str:
    """The text of one page."""
    name = name.removesuffix(".md").lower()
    if name not in pages():
        close = near(name, pages())
        raise McfaError(f"docs {name!r}", "there is no such page", (f"did you mean {' or '.join(close)}? " if close else "") + "`mcfa docs` shows them all, and `mcfa describe` explains a function")
    return (paths.TOOL_ROOT / "docs" / f"{name}.md").read_text(encoding="utf-8")


def near(name: str, names, most: int = 3) -> list[str]:
    """Names that look like this one, the best first. Of a name with dots, the last part counts too."""
    names, low = sorted(map(str, names)), name.lower()
    word, ends = low.split(".")[-1], {n: n.lower().split(".")[-1] for n in names}

    def like(asked, given, least):
        return [n for w in difflib.get_close_matches(asked, given.values(), most, least) for n in names if given[n] == w]
    whole = {n: n.lower() for n in names}
    holds = [n for n in names if len(word) > 2 and word in ends[n].split("_")]           # "fire" is a word of fire_breath, and "circle" only looks like it
    found = like(low, whole, 0.8) + like(word, ends, 0.8) + holds + like(low, whole, 0.6) + like(word, ends, 0.7)
    return list(dict.fromkeys(found))[:most]


def _close(name: str, names, most: int = 3) -> list[str]:
    """What somebody may have meant with a name that is not there: one that is written nearly the same, what the word means here, and then what looks a bit like it."""
    top, _, word = name.rpartition(".")
    top = {"b": "behavior", "mod": "Mod"}.get(top, top)
    typed = [n for n in near(name, names, most) if difflib.SequenceMatcher(None, word.lower(), n.split(".")[-1].lower()).ratio() >= 0.8]
    known = [k for k in meant(word, top) if k.partition("(")[0] in names]
    found = list(dict.fromkeys(typed + known + ([] if known else near(name, names, most))))
    return sorted(found, key=lambda k: k.split(".")[0] != top)[:most] if known else found[:most]


def mentions(word: str, items: dict, most: int = 4) -> list[str]:
    """What tells about a word, such as "tornado", the shortest names first."""
    found = [k for k, v in items.items() if re.search(rf"\b{re.escape(word)}(s|es)?\b", inspect.getdoc(v) or "", re.I)]
    return sorted(found, key=lambda k: (k.count("."), len(k), k))[:most]


def _takes(name: str, line: str = "", file: "str | None" = None) -> "tuple[str, list[str]] | None":
    """The public name of a function that an error calls `name`, and what it takes. line, file: the code that called it or where it stands, for a name that exists more than once."""
    found = {}
    for key, thing in catalog().items():
        made = thing.__init__ if inspect.isclass(thing) else thing
        if callable(thing) and name in (getattr(thing, "__qualname__", None), getattr(made, "__qualname__", None)):
            found[key] = thing
    stands = {k: getattr(getattr(inspect.unwrap(thing), "__code__", None), "co_filename", "") for k, thing in found.items()}
    key = next((k for k in found if f"{k}(" in line or stands[k] == file), next(iter(found), None))
    return key and (key, [p for p in inspect.signature(found[key]).parameters if p != "self"])


def advice(e: Exception) -> tuple[str, str]:
    """The cause and the fix for a mistake in Python code that uses the tool, such as a name that does not exist."""
    cause, fix = f"{type(e).__name__}: {e}", "correct this line"
    if found := _went_into(e):
        key, names, unfit = found
        fix = (f"{' and '.join(unfit)}" if unfit else f"something that {key} gets does not fit") + f". It takes: {', '.join(names)}. See `mcfa describe {key}`"
    elif isinstance(e, AttributeError) and e.name and e.obj is not None:
        items, of = catalog(), getattr(e.obj, "__name__", type(e.obj).__name__).split(".")[-1]
        inside = {k: v for k, v in items.items() if k.rpartition(".")[0].split(".")[-1] == of}
        typed = difflib.get_close_matches(e.name, [k.split(".")[-1] for k in inside], 1, 0.8) or [k for k in inside if e.name in k.split(".")[-1].split("_")]
        if str(getattr(e.obj, "__name__", type(e.obj).__module__)).startswith("mcforall") and not typed and (other := meant(e.name, of) or missing(e.name)):
            if isinstance(other, str):
                return cause, other
            name = "mod" + other[0][3:] if other[0].startswith("Mod.") else other[0]
            return cause, f"use {name}" + (f", or {other[1]}" if len(other) > 1 else "") + f". See `mcfa describe {name.partition('(')[0]}`"
        there = [k.split(".")[-1] for k in inside] or [n for n in dir(e.obj) if not n.startswith("_")]
        close = near(e.name, there) or [k.split(".")[-1] for k in mentions(e.name, inside, 2)]
        known = [k for k in items if k.split(".")[-1] == e.name]                  # it exists, but somewhere else
        fix = f"did you mean {' or '.join(close)}?" if close else f"use {' or '.join(known)}." if known else f"{of} has: {', '.join(there[:60])}." if there else fix
        if str(getattr(e.obj, "__name__", type(e.obj).__module__)).startswith("mcforall"):
            fix += f" See `mcfa describe {of}`"
    elif isinstance(e, NameError) and e.name:
        public = [n for n in mcforall.__all__ if n == e.name] or near(e.name, mcforall.__all__, 1)
        fix = f"add {public[0]} to the import at the top: from mcforall import {public[0]}" if public else "give it a value above this line, or correct the name"
    elif isinstance(e, ImportError) and getattr(e, "name_from", None):
        cause, close = f"there is no {e.name_from!r} in {e.name}", near(e.name_from, mcforall.__all__, 1)
        fix = f"did you mean {close[0]}?" if close else f"use one of: {', '.join(mcforall.__all__)}"
    elif isinstance(e, TypeError) and (m := re.match(r"([\w.]+)\(\) (.*)", str(e))) and (found := _takes(m[1], _line(e))):
        key, names = found
        wrong = re.search(r"unexpected keyword argument '(\w+)'", m[2])
        close = near(wrong[1], names, 1) if wrong else []
        if wrong and wrong[1] == "at" and key.startswith("fx."):
            return cause, f"an effect has no place of its own. For an entity that always has it: effects=[fx.loop({key}(...), at)], and in a clip: clip.effect({key}(...), at, seconds)"
        if "values for argument 'name'" in m[2] and "title" in names:
            return cause, "name is the first word, which commands use; what players read is title=..."
        fix = (f"did you mean {close[0]}? " if close and "Did you mean" not in cause else "") + f"{key} takes: {', '.join(names)}. See `mcfa describe {key}`"
    return cause, fix


def _line(e: Exception) -> str:
    """The code in which a mistake came out."""
    last = traceback.extract_tb(e.__traceback__)
    return last[-1].line or "" if last else ""


def _unfit(frame, name: str) -> list[str]:
    """What was given where a number belongs, as "wide='#8f7f68' is not a number"."""
    thing = catalog()[name]
    asked = inspect.signature(thing).parameters.values() if callable(thing) else ()
    given = {p.name: frame.f_locals[p.name] for p in asked if str(getattr(p.annotation, "__name__", p.annotation)) in ("float", "int") and p.name in frame.f_locals}
    return [f"{name}: {k}={str(v)[:40]!r} is not a number" for k, v in given.items() if isinstance(v, (str, list, tuple, dict)) or type(v).__module__.startswith("mcforall")]


def _went_into(e: Exception) -> "tuple[str, list[str], list[str]] | None":
    """The function of this tool in which a mistake came out, when it was called from a content file, what it takes, and what does not fit."""
    tb, home, outside = e.__traceback__, str(Path(__file__).parent), False
    while tb:
        code = tb.tb_frame.f_code
        inside = code.co_filename.startswith(home)
        if inside and outside and "<locals>" not in code.co_qualname:             # not what is wrapped around it, but the function itself
            found = _takes(code.co_qualname, file=code.co_filename)
            return found and (*found, _unfit(tb.tb_frame, found[0]))
        outside = outside or not inside and code.co_name != "load"
        tb = tb.tb_next
    return None
