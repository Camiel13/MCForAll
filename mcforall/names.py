"""What each version of Minecraft knows: items, blocks and their states, creatures, effects, sounds, biomes, tags and commands. names.json holds the names only, as the game itself reports them."""
import difflib
import json
import re
from functools import lru_cache

from . import paths

# How a kind is called in a message. With "#" in front of the kind: its tags
WORDS = {"item": "item", "block": "block", "entity": "creature", "effect": "status effect", "sound": "sound", "biome": "biome", "damage": "kind of damage", "attribute": "attribute",
         "enchantment": "enchantment", "particle": "particle", "structure": "structure", "advancement": "advancement", "menu": "screen", "music": "music", "loot": "loot table", "profession": "profession of a villager"}


@lru_cache(1)
def data() -> dict:
    return json.loads((paths.PACKAGE / "names.json").read_text(encoding="utf-8"))


@lru_cache(None)
def spans(text: str) -> frozenset:
    """The versions of "1.21.1..1.21.10,26.2"."""
    all_, out = data()["versions"], set()
    for part in text.split(","):
        first, _, last = part.partition("..")
        out |= set(all_[all_.index(first):all_.index(last or first) + 1])
    return frozenset(out)


@lru_cache(None)
def table(kind: str) -> dict[str, frozenset]:
    """Every name of one kind, without "minecraft:", with the versions that have it."""
    return {name: spans(when) for when, names in data()[kind].items() for name in names.split()}


@lru_cache(None)
def _states() -> dict[str, list]:
    out = {}
    for own, found in data()["states"].items():
        values = {k: v.split("|") for k, v in (p.split("=") for p in own.split())}
        for when, names in found.items():
            for name in names.split():
                out.setdefault(name, []).append((spans(when), values))
    return out


def states(block: str, version: str) -> dict[str, list[str]]:
    """The states of a block of the game, such as {"half": ["upper", "lower"]}."""
    return next((values for when, values in _states().get(block, ()) if version in when), {})


def known(kind: str, version: str) -> list[str]:
    return [n for n, when in table(kind).items() if version in when]


def near(name: str, there, n: int = 1) -> list[str]:
    """The names that somebody probably meant: one with a slip of the pen, or else one of which this is a part."""
    there, short = list(there), name.replace(" ", "_").lower()
    found = difflib.get_close_matches(short, there, n, 0.75)
    return found or sorted((x for x in there if len(short) > 3 and short in re.split(r"[._/]", x)), key=len)[:n] or difflib.get_close_matches(short, there, n, 0.6)


def find(word: str, version: str) -> dict[str, list[str]]:
    """Per kind the names with this word in them; without any, those that look like it."""
    word = word.lower().removeprefix("minecraft:").replace(" ", "_")
    kinds = [k for k in data() if k not in ("versions", "states", "commands")]
    found = {k: some for k in kinds if (some := [n for n in known(k, version) if word.lstrip("#") in n and (word[0] != "#" or k[0] == "#")])}
    found = dict(sorted(found.items(), key=lambda f: word.lstrip("#") not in f[1]))              # first the kinds that have exactly this name
    return found or {k: some for k in kinds if (some := difflib.get_close_matches(word, known(k, version), 3, 0.7))}


def since(when: frozenset) -> str:
    """"since 26.3", "until 1.21.8", "from 1.21.4 to 1.21.8"."""
    all_ = data()["versions"]
    there = [v for v in all_ if v in when]
    if there[-1] == all_[-1]:
        return f"since {there[0]}"
    return f"until {there[-1]}" if there[0] == all_[0] else f"only in {there[0]}" if len(there) == 1 else f"from {there[0]} to {there[-1]}"
