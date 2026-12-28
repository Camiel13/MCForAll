"""Recipes that ask for the same: of the game and of this mod, or two of this mod. The game takes the first that it comes across, so one of the two never gives anything.

What the game has comes out of the game itself, so this only looks at versions that are on this computer: after `mcfa lab start`, or when something has a texture of a block of the game.
"""
import json
import zipfile
from collections.abc import Iterator
from functools import lru_cache

from .. import download, paths
from ..export.items import COOKS, recipes


def _short(name: str) -> str:
    return name.removeprefix("minecraft:")


@lru_cache(None)                      # a mod can be for every version at once
def _game(version: str) -> "tuple[list, dict]":
    """(its recipes as (what comes out, what it asks), what is in each tag of items). Nothing for a version that is not here."""
    jar = download.cache_dir() / f"game/libraries/net/minecraft/client/{version}/client-{version}.jar"
    if not jar.is_file():
        return [], {}
    tags, made = {}, []
    with zipfile.ZipFile(jar) as z:
        for n in z.namelist():
            if n.startswith("data/minecraft/tags/item/") and n.endswith(".json"):
                tags[n[25:-5]] = [v if isinstance(v, str) else v["id"] for v in json.loads(z.read(n))["values"]]
            elif n.startswith("data/minecraft/recipe/") and n.endswith(".json"):
                made.append(json.loads(z.read(n)))
    whole = {name: _all(name, tags) for name in tags}
    return [(_out(r), asked) for r in made if (asked := _asks(r, whole))], whole


def _out(r: dict) -> str:
    out = r["result"]
    return _short(out if isinstance(out, str) else out["id"])


def _all(tag: str, tags: dict, seen: tuple = ()) -> frozenset:
    out = set()
    for v in tags.get(tag, ()):
        if v[0] != "#":
            out.add(_short(v))
        elif (inner := _short(v[1:])) not in seen:
            out |= _all(inner, tags, (*seen, tag))
    return frozenset(out)


def _things(given, tags: dict) -> frozenset:
    """Every item that fits in one place of a recipe, however this version writes that down."""
    if isinstance(given, list):
        return frozenset().union(*(_things(g, tags) for g in given))
    if isinstance(given, dict):
        if "nbt" in given:                                 # one of ours: only that one, and nothing of the game
            return frozenset([given["nbt"]["mcforall_item"]])
        given = given["item"] if "item" in given else "#" + given["tag"]
    return tags.get(_short(given[1:]), frozenset([given])) if given[0] == "#" else frozenset([_short(given)])


def _asks(r: dict, tags: dict) -> "tuple | None":
    """(where, how it lies there or None when that does not matter, what goes in each place)"""
    kind = _short(r["type"])
    if kind in COOKS.values():
        return kind, None, (_things(r["ingredient"], tags),)
    if kind == "crafting_shapeless":
        return "crafting", None, tuple(_things(g, tags) for g in r["ingredients"])
    if kind == "crafting_shaped":
        rows = [r["pattern"][y] for y in range(len(r["pattern"]))]
        used = [(x, y) for y, row in enumerate(rows) for x, k in enumerate(row) if k != " "]
        left, top = min(x for x, _ in used), min(y for _, y in used)
        cells = sorted((x - left, y - top, _things(r["key"][rows[y][x]], tags)) for x, y in used)
        return "crafting", tuple((x, y) for x, y, _ in cells), tuple(t for *_, t in cells)
    return None                                            # a stonecutter shows all that it can make, and the others are special


def _same(a: tuple, b: tuple) -> bool:
    """Whether something fits in both."""
    if a[0] != b[0] or len(a[2]) != len(b[2]):
        return False
    if a[1] and b[1]:                                      # the game also takes a shape from left to right
        wide = max(x for x, _ in a[1])
        turned = {(wide - x, y): t for (x, y), t in zip(a[1], a[2], strict=True)}
        there = dict(zip(b[1], b[2], strict=True))
        return any(one.keys() == there.keys() and all(one[c] & there[c] for c in there) for one in (dict(zip(a[1], a[2], strict=True)), turned))
    return _pairs(a[2], b[2])


def _pairs(a: tuple, b: tuple) -> bool:
    """Whether everything in a can go with something else in b."""
    with_ = {}

    def find(i, seen):
        for j, there in enumerate(b):
            if j not in seen and a[i] & there:
                seen.add(j)
                if j not in with_ or find(with_[j], seen):
                    with_[j] = i
                    return True
        return False
    return all(find(i, set()) for i in range(len(a)))


AT = {"crafting": "at a crafting table", "smelting": "in a furnace", "blasting": "in a blast furnace", "smoking": "in a smoker", "campfire_cooking": "on a campfire"}


def find(mod) -> Iterator[tuple[str, str, str, str]]:
    """(level, where, cause, fix)"""
    from .named import versions as each
    if not mod._made():
        return
    told, versions = {}, [v for v in mod.versions if v in paths.PINNED["minecraft"]]
    mods = each(mod)[0]
    try:
        for v in versions:
            paths.use(v)
            theirs, tags = _game(v)
            m = mods.get(v, mod)
            asked = [(name, _short(gives), a) for name, gives, r in m._made() for made in recipes(m, gives, r) if (a := _asks(made, tags))]
            for i, (name, gives, a) in enumerate(asked):
                for what, b in theirs:
                    if what != gives and _same(a, b):
                        told.setdefault((name, gives, a[0], what, True), {})[v] = True
                for other, gives2, b in asked[:i]:
                    if other != name and gives2 != gives and _same(a, b):
                        told.setdefault((name, gives, a[0], gives2, False), {})[v] = True
    finally:
        paths.use(mod.minecraft)
    for (_, gives, at, what, game), where in told.items():
        some = f" in Minecraft {', '.join(where)}" if len(where) < len(versions) else ""
        yield ("warn", f"recipe of {gives.removeprefix(mod.id + ':')!r}", f"{'the game' if game else 'this mod'} makes {what.rpartition(':')[2]!r} out of the same {AT[at]}{some}, so only one of the two ever comes out",
               "ask for something else, for more of it, or in another shape, or use item.cut(...): a stonecutter shows all that it can make")
