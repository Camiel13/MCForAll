"""Names of the game in a mod, and the commands in it: whether every version that the mod is for has them.

A name that the game does not know anywhere is an error. One that only some of those versions lack is a warning, because the rest works. Names of other mods are left alone.
"""
from collections.abc import Iterator
from dataclasses import dataclass

from .. import names, paths
from ..behavior import Behavior
from ..errors import McfaError
from ..project import FITS
from . import command

HERE = "\0"
OTHER = {"item": "block", "block": "item"}                 # what looks like the same thing to a player


def used(mod) -> Iterator[tuple[str, str, str]]:
    """(place, kind, name) of everything that is named. kind: as in names.WORDS, "command", or "state" for a block with its states."""
    for e in mod.entities.values():
        where = f"entity {e.name!r}"
        yield from ((f"{where}, drops", "item", d.item) for d in e.drops)
        yield from ((f"{where}, wild", "biome", n) for n in (e.wild.biomes if e.wild else ()))
        yield from ((f"{where}, takes", "damage", n) for n in e.takes)
        yield from ((f"{where}, voice", "sound", n) for n in (e.voice.ambient, e.voice.hurt, e.voice.death, e.voice.step) if n) if e.voice else ()
        yield from ((f"{where}, clip {c.name!r}", "sound", s[1]) for c in e.model.clips.values() for s in c.sounds)
        yield from _behaviors(where, e.behavior)
    for it in mod.items.values():
        where = f"{'block' if it.block else 'item'} {it.name!r}"
        yield from ((f"{where}, recipe", "item", n) for r in it.recipe for n in r.what.values())
        yield from ((f"{where}, leaves", "item", n) for n in [it.leaves] if n)
        yield from _behaviors(where, it.does)
        yield from ((f"{where}, enchants", "item", n) for n in [it.enchants] if n)
        yield from ((f"{where}, enchanted", "enchantment", n) for n in it.enchanted)
        if it.disc and it.disc not in mod.pieces:          # the game has no list of its songs, but an item for each
            song = it.disc.removeprefix("minecraft:")
            yield (f"{where}, disc", "item", f"music_disc_{song}") if ":" not in song and f"music_disc_{song}" in names.table("item") else (f"{where}, disc", "music", it.disc)
    for m in mod.pieces.values():
        yield from ((f"music {m.name!r}, {kind}", kind, n) for kind in ("biome", "structure") for n in m.places[kind])
    for e in mod.enchantments.values():
        where = f"enchantment {e.name!r}"
        yield from ((f"{where}, fits", "item", n) for n in e.fits if n not in FITS)
        yield from ((f"{where}, without", "enchantment", n) for n in e.without)
        yield from _behaviors(where, e.does)
    for s in mod.statuses.values():
        yield from _behaviors(f"status {s.name!r}", s.does)
    for b in mod.blocks.values():
        where = f"block {b.name!r}"
        yield f"{where}, like", "block", b.like
        yield from ((f"{where}, ground", "block", n) for n in b.ground)
        yield from ((f"{where}, drops", "item", d.item) for d in b.drops or ())
        if b.wild:
            yield from ((f"{where}, wild", kind, n) for kind, all_ in (("biome", b.wild.biomes), ("block", b.wild.inside)) for n in all_)
        yield from _behaviors(where, [*b.makes, *b.does])
        yield from ((f"{where}, fuel", "item", n) for n in b.fuel)
    for m in mod.menus.values():
        for i, p in enumerate(m.parts):
            where = f"menu {m.name!r}, {p.kind} {i + 1}"
            yield from ((where, "item", n) for n in (*([p.picture] if isinstance(p.picture, str) else ()), *p.only, *(p.costs or ())[:1]))
            yield from _rules(where, p.does)
    for i, b in enumerate(mod.all_rules):
        yield from _rules(f"rule {i + 1}", [b])
    for i, (gives, r) in enumerate(mod.recipes):
        yield from ((f"recipe {i + 1}, {gives}", "item", n) for n in (gives, *r.what.values()))
    for i, f in enumerate(mod.found):
        yield from ((f"loot {i + 1}, where", "loot", t) for t in f.tables)
        yield from ((f"loot {i + 1}, drops", "item", d.item) for d in f.drops)
    for i, s in enumerate(mod.stalls):
        yield from ((f"trades {i + 1}, who", "profession", w) for w in s.who if w.removeprefix("minecraft:") != "wandering_trader")
        yield from ((f"trades {i + 1}, {key}", "item", o.params[key]) for o in s.offers for key in ("cost", "also", "gives") if o.params[key])
    for a in mod.advancements.values():
        where = f"advancement {a.name!r}"
        if a.parent:
            yield f"{where}, parent", "advancement", a.parent
        if a.icon not in mod.entities:
            yield f"{where}, icon", "item", a.icon
        if a.parent is None:
            yield f"{where}, background", "block", a.background
    for s in mod.structures.values():
        where = f"structure {s.name!r}"
        yield from ((f"{where}, wild", "biome", n) for n in (s.wild.biomes if s.wild else ()))
        for _, plan in s.every():
            there = {}
            for at in sorted(plan.blocks):
                there.setdefault(plan.blocks[at], at)
            yield from ((f"{where}, block at {at}", "state", b) for b, at in there.items())
            yield from ((where, "state", b) for b in sorted(plan.named - {*there}))
            yield from ((f"{where}, chest at {at}", "item", d.item) for at, c in sorted(plan.chests.items()) for d in c.loot)
            yield from ((f"{where}, entity", "entity", who) for who, _, _ in plan.entities)
    for name, x in mod.effects.items():
        yield from ((f"effect {name!r}", "sound", s[1]) for s in x.sounds)
        yield from ((f"effect {name!r}, rubble", "block", p.block) for p in x.parts if getattr(p, "block", None))
        yield from ((f"effect {name!r}, land", kind, n) for p in x.parts if p.kind == "land" for what, into in p.becomes.items() for kind, n in (("block", what), *(("state" if "[" in b else "block", b) for b in into)))


def _rules(where: str, rules) -> Iterator[tuple[str, str, str]]:
    for b in rules:
        p = b.params
        yield from _behaviors(where, [b])
        yield from ((f"{where}, {said(b)}, take", "item", n) for n in (p["take"] or ())[:1])
        yield from ((f"{where}, {said(b)}, {kind}", kind, n) for kind in ("biome", "structure") for n in p[kind])
        yield from ((f"{where}, {said(b)}, of", "block", n) for n in (p["of"] if p["event"] in ("broken", "placed") else ()))
        yield from ((f"{where}, {said(b)}, of", "advancement", n) for n in (p["of"] if p["event"] == "earned" else ()))


def _behaviors(where: str, behaviors) -> Iterator[tuple[str, str, str]]:
    for b in (p for one in behaviors if isinstance(one, Behavior) for p in one.parts()):
        what = said(b)
        for kind, keys in (("item", b.items), ("entity", b.kinds), ("sound", b.sounds)):
            for key in keys:
                given = None if key in ("leader", "become") and kind == "entity" else b.params.get(key)      # those are always of this mod, see checks.py
                yield from ((f"{where}, {what}, {key}", kind, n) for n in ([given] if isinstance(given, str) else given or ()))
        if b.type == "mcforall:block" and b.params["become"]:
            yield f"{where}, {what}, become", "block", b.params["become"]
        if b.params.get("drop"):
            yield f"{where}, {what}, drop", "item", b.params["drop"][0]
        if b.type == "mcforall:item" and b.params.get("take"):
            yield f"{where}, {what}, take", "item", b.params["take"][0]
        if b.params.get("opens"):
            yield f"{where}, {what}, opens", "menu", b.params["opens"]
        if b.type == "mcforall:mind":
            yield from ((f"{where}, {what}, me.find", "block", n) for n in b.params["blocks"])
        if b.type == "mcforall:music":
            yield f"{where}, {what}", "music", b.params["name"]
        if b.params.get("earn"):
            yield f"{where}, {what}, earn", "advancement", b.params["earn"]
        yield from ((f"{where}, {what}, inflict", "effect", one[0]) for one in b.params.get("inflict") or ())
        if isinstance(b.params.get("run"), str):
            yield f"{where}, {what}, run", "command", b.params["run"]


def said(b: Behavior) -> str:
    """A behavior as somebody wrote it down: on('used'), at('hit'), hunt."""
    p, name = b.params, b.type.split(":")[1]
    if name in ("on", "item", "block", "rule", "status"):
        return f"on({p['event']!r})"
    if name == "act":
        return "me.do"
    return f"at({p['marks'][0]!r})" if name == "step" else f"choice({(p['label'] if isinstance(p['label'], str) else p['label']['en_us'])!r})" if name == "choice" else name


@dataclass(frozen=True)
class Problem:
    """What is wrong with one name. HERE in the cause stands for the versions, when it is not about all of them. sure: nobody can have meant it, so it stops a build. never: something in the mod does nothing because of it."""
    cause: str
    fix: str
    sure: bool = True
    never: bool = True
    some: bool = False                                 # another version of the game does have it


def problem(mod, kind: str, name: str, version: str) -> "Problem | None":
    if kind == "command":
        found = command.wrong(name, version, mod)
        if not found:
            return None
        other = "another mod" in found[1]                  # it may well be right
        return Problem(f"the command {name!r}{'' if other else ' cannot work'}{HERE}: {found[0]}", found[1], False, not other)
    name, _, state = name.partition("[") if kind == "state" else (name, "", "")
    kind = "block" if kind == "state" else kind
    tag, (owner, _, short) = name[:1] == "#", name.lstrip("#").rpartition(":")
    word, own = names.WORDS[kind] + (" tag" if tag else ""), {} if tag else {"item": mod.items, "block": mod.blocks, "entity": mod.entities, "sound": mod.sounds, "advancement": mod.advancements, "effect": mod.statuses, "enchantment": mod.enchantments, "menu": mod.menus, "music": mod.pieces}.get(kind, {})
    if name in ("empty", "players") or (owner in ("", mod.id) or kind in ("block", "effect") and owner == "minecraft") and short in own or owner not in ("", "minecraft", mod.id):
        return None
    if owner == mod.id and not tag or kind == "sound" and not owner and "." not in short:
        more = ', or use one of the game such as "entity.wolf.growl"' if kind == "sound" else ""
        return Problem(f"there is no {word} {short!r} in this mod{HERE}", f"use one of: {', '.join(own)}{more}" if own else f"add it with mod.{kind}{more}")
    if kind in ("menu", "music"):                                     # the game has none by a name
        return Problem(f"there is no {word} {short!r} in this mod{HERE}", f"use one of: {', '.join(own)}" if own else f"add it with mod.{kind}")
    if kind == "block" and not owner and short in mod.items:
        return Problem(f"{short!r} is an item, not a block", "make it with mod.block")
    there = names.table(("#" if tag else "") + kind)
    if version in there.get(short, ()):
        found = command.state(short, dict(p.split("=") for p in state.rstrip("]").split(",")), version) if state else None
        return found and Problem(found[0] + HERE, found[1], False, False)
    close = names.near(short, [*own, *names.known(("#" if tag else "") + kind, version)])
    fix = f"did you mean {('#' if tag else '') + close[0]!r}?" if close else f"look for it with `mcfa names {short}`. A name of another mod has the id of that mod in front: other_mod:{short}"
    if short in there:
        return Problem(f"there is no {word} {short!r}{HERE}, only {names.since(there[short])}", "use another one" + (f", such as {('#' if tag else '') + close[0]!r}" if close else ""), some=True)
    other = OTHER.get(kind)
    if other and not tag and version in names.table(other).get(short, ()):
        return Problem(f"{short!r} is {'an item' if other == 'item' else 'a block'}, and there is no {word} with that name{HERE}", fix)
    return Problem(f"there is no {word} {('#' if tag else '') + short!r}{HERE}", fix)


def versions(mod) -> "tuple[dict, list]":
    """({version: the mod as it is for that version}, mistakes that only are there in one of them). Only of a mod whose content is not the same for every version are there more than one."""
    if (made := mod.__dict__.get("_each")) is not None:
        return made
    mods, wrong = {mod.minecraft: mod}, []
    if mod.chooses and mod.root:
        from ..project import load
        try:
            for v in mod.versions:
                if v not in mods and v in paths.PINNED["minecraft"]:
                    try:
                        mods[v] = load(mod.root, mod.detail.name.lower(), v)
                    except McfaError as e:
                        wrong.append(("error", f"for Minecraft {v}, {e.where}", e.cause, e.fix, False))
        finally:
            paths.use(mod.minecraft)
    mod.__dict__["_each"] = mods, wrong
    return mods, wrong


def find(mod) -> Iterator[tuple[str, str, str, str, bool]]:
    """(level, place, what is wrong, how to fix it, whether something never works) of all wrong names and commands, for every version that the mod is for."""
    wanted = [v for v in mod.versions if v in paths.PINNED["minecraft"]]
    for v in mod.versions:
        if v not in wanted:
            yield "error", "mcfa.toml", f"Minecraft {v} is not supported", f"use one of: {', '.join(paths.PINNED['minecraft'])}", False
    (mods, wrong), told = versions(mod), {}
    yield from wrong
    for v in wanted:
        m = mods.get(v, mod)
        for where, kind, name in dict.fromkeys(used(m)):
            if found := problem(m, kind, name, v):
                told.setdefault((where, found.cause), {})[v] = found
    for (where, cause), found in told.items():
        x, all_ = next(iter(found.values())), len(found) == len(wanted)
        fix = x.fix if all_ or x.sure and not x.some else f"{x.fix}{'' if x.fix[-1] in '.?' else '.'} Or leave it out there: `if mod.minecraft not in {list(found)}:`"
        yield "error" if x.sure and (all_ or not x.some) else "warn", where, cause.replace(HERE, "" if all_ and not x.some else f" in Minecraft {', '.join(found)}"), fix, x.never


def foreign(mod) -> Iterator[tuple[str, str]]:
    """(place, first word) of commands that no game has, and that do not look like a mistake: they come from another mod."""
    for where, kind, name in dict.fromkeys(used(mod)):
        if kind == "command" and (word := command.foreign(name, mod.minecraft)) and not command.wrong(name, mod.minecraft, mod):
            yield where, word
