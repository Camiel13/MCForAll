"""Finds mistakes in a loaded mod before they show up in the game."""
import fnmatch
import functools
import re
from dataclasses import asdict, dataclass, replace

import numpy as np

from ..anim.gait import QUICKEST, _natural
from ..behavior import ATTACKS, OWN, SHARED, Behavior, _asked
from ..errors import McfaError, meant
from ..kept import kept, kept_all, mark
from ..fx.effect import MARKS
from ..fx.parts import Glow, Haze
from ..model import ir
from ..model.builder import swap_side
from ..model.clash import Clash
from ..model.lively import named as named_by
from ..model.pose import Surface, bone_matrices, bone_poses, sample
from ..model.solid import Solids
from ..preview.sources import EMPTY, block, sources
from ..project import Mod
from ..sound import loudness
from . import crafts, logic, named, overlap
from .motion import FOOT_SLIP, SLIP_SHARE, sinks, slips
from ..model.planes import describe_box, flicker, shape

PARTICLES = 400   # at once, for one effect; on epic half more
RAY = 0.8         # blocks between the effects of a ray, as in OwnItems
MAX_TURN = 1200  # degrees per second; faster reads as a glitch
BLOW = 0.2       # seconds before a mark, such as the hit of an attack, in which twice as fast is fine
SHAKE, TIMES = 12.0, 3   # degrees from one sample to the next, and turns back in a row, that make a bone tremble
FAR = 1.5        # pixels that a foot or hand may stay away from its place
MAX_FLAGS = 25   # Bedrock allows 32 properties per entity; the clips take four and free physics three
FASTEST = 3.0    # the runtime plays a walking clip at most this many times faster (Animator.java, export/bedrock.py)


@dataclass
class Issue:
    level: str                                         # "error" stops a build, "warn" does not
    where: str
    cause: str
    fix: str
    never: bool = False                                # a warning about something that can never work, whatever a player does
    size: float = 0.0                                  # how bad it is, beside others that say the same
    about: tuple = ()                                  # what can be so on purpose: one of ir.MEANT, the clip, and the bone if it is about one

    def __post_init__(self):
        self.fix = meant(self.cause, self.fix)

    def to_dict(self) -> dict:
        return asdict(self)


def check(mod: Mod) -> list[Issue]:
    """All issues of a mod, errors first."""
    if not (mod.entities or mod.items or mod.structures or mod.effects or mod.fogs or mod.sounds or mod.pieces or mod.all_rules or mod.boards or mod.advancements or mod.found or mod.stalls or mod.recipes or mod.statuses or mod.enchantments or mod.menus):
        return [Issue("error", "content", "the project defines nothing", "call mod.entity(...), mod.scenery(...), mod.item(...), mod.block(...), mod.effect(...) or mod.fog(...) in a content file")]
    out = [replace(i, cause=named_by(e, i.cause), fix=named_by(e, i.fix)) for e in mod.entities.values() for i in (*_ways(e), *_cues(mod, e), *_behavior(mod, e), *_life(mod, e), *_logic(mod, e), *_attached(mod, e))]
    out += [Issue("warn", f"entity {e.name!r}", cause, fix) for e, cause, fix in logic.trades(mod)]
    out += [Issue(*found) for found in named.find(mod)] + [Issue(*found) for found in crafts.find(mod)]
    for where, what, names in mod._late():
        kind = where.partition(" ")[0]
        out.append(Issue("error", where, f"{what}{'s' * (len(names) > 1)} {', '.join(map(repr, names[:4]))}{' and more' if len(names) > 4 else ''} came or changed after mod.{kind}(...), so the game does not have that",
                         f"put mod.{kind}(...) below everything that is done to its model"))
    out += list(_rules(mod)) + list(_advancements(mod)) + list(_added(mod)) + list(_sounds(mod)) + list(_music(mod)) + list(_items(mod)) + list(_blocks(mod)) + list(_structures(mod)) + list(_airs(mod)) + list(_menus(mod))
    for name, effect in mod.effects.items():
        out += [Issue("error", f"effect {name!r}", f"fx.haze: there is no fog {p.fog!r}", f"add it with mod.fog; there are: {', '.join(mod.fogs) or 'none'}")
                for p in effect.of(Haze) if p.fog not in mod.fogs]
        live, most = effect.most(), PARTICLES * mod.detail.pick(1, 1, 1.5)
        if live > most:
            out.append(Issue("warn", f"effect {name!r}", f"it has about {live:.0f} particles at once", f"stay under {most:.0f}: fewer, larger ones look the same"))
    return sorted(out, key=lambda i: (i.level != "error", not i.never))


def verdict(issues: list[Issue], command: str, more: str = "") -> list[str]:
    """The last lines of a command: how much is wrong, and by name what can never work, so that nobody overlooks it between matters of less weight."""
    errors, never = sum(i.level == "error" for i in issues), [i for i in issues if i.never and i.level != "error"]
    out = [f"{command}: {errors} error{'s' * (errors != 1)}, {len(issues) - errors} warning{'s' * (len(issues) - errors != 1)}{more}"]
    return out + ([f"{len(never)} of these say that something in this mod NEVER WORKS as it is now:"] + [f"  {i.where}: {i.cause}" for i in never] if never else [])


def _sounds(mod: Mod):
    """Check every packaged sound variant for validity, mono layout, clipping and loudness."""
    cache, records = mod.cache("sounds"), {i.disc for i in mod.items.values() if i.disc}
    for kind, name, all_ in [*(("sound", n, s.variants) for n, s in mod.heard().items()), *(("music", n, m.tracks) for n, m in mod.pieces.items())]:
        for i, variant in enumerate(all_):
            where = f"{kind} {name!r}" + (f" {'variant' if kind == 'sound' else 'track'} {i}" if len(all_) > 1 else "")
            try:
                stats = loudness.measure(variant, cache=cache)
            except McfaError as e:
                level = "warn" if "not installed" in e.cause else "error"
                yield Issue(level, where, e.cause, e.fix)
                continue
            if not stats.finite:
                yield Issue("error", where, "it contains invalid (NaN or infinite) samples", "check the synthesis math or re-export the .ogg file")
                continue
            if stats.duration == 0.0:
                yield Issue("error", where, "it has no audio samples", "provide a non-empty mono Ogg Vorbis file or synthesis function")
                continue
            if stats.channels != 1 and (kind == "sound" or name in records and i == 0):
                yield Issue("warn", where, f"it has {stats.channels} channels (expected mono)",
                            "mix down to one channel so the game places the sound in 3D, for example: ffmpeg -i in.ogg -ac 1 -c:a libvorbis out.ogg")
            if stats.peak < loudness.SILENT_PEAK:
                yield Issue("warn", where, f"it is silent (peak {stats.peak_dbfs:.1f} dBFS, RMS {stats.rms_dbfs:.1f} dBFS)",
                            "check the recording or synthesis parameters and export an audible mono Ogg Vorbis file")
                continue
            if stats.clipped > 0 or stats.peak >= 1.0:
                after = " after Ogg Vorbis encoding" if stats.overshoot else ""
                unit = "sample" if stats.clipped == 1 else "samples"
                yield Issue("warn", where,
                            f"it clips ({stats.clipped} {unit} >= 0 dBFS, peak {stats.peak_dbfs:+.1f} dBFS, RMS {stats.rms_dbfs:.1f} dBFS){after}",
                            "lower the gain to keep peak below -1.0 dBFS (about 0.89 amplitude) so Ogg Vorbis encoding does not clip")
            elif stats.rms_dbfs > loudness.MAX_RMS_DBFS:
                yield Issue("warn", where,
                            f"it is very loud (RMS {stats.rms_dbfs:.1f} dBFS, peak {stats.peak_dbfs:+.1f} dBFS)",
                            "lower the level towards -18 to -12 dBFS RMS and adjust in-game reach with volume=...")
            elif stats.rms_dbfs < loudness.MIN_RMS_DBFS or stats.peak_dbfs < loudness.MIN_PEAK_DBFS:
                yield Issue("warn", where,
                            f"it is too quiet (peak {stats.peak_dbfs:.1f} dBFS, RMS {stats.rms_dbfs:.1f} dBFS)",
                            "normalize the sound towards -3 to -1 dBFS peak (about -18 to -12 dBFS RMS) and lower it in-game with volume=...")


def _music(mod: Mod):
    asked = {b.params["name"].removeprefix(f"{mod.id}:") for e in mod.entities.values() for b in e.behavior if getattr(b, "type", None) == "mcforall:music"} | {i.disc.removeprefix(f"{mod.id}:") for i in mod.items.values() if i.disc}
    ran = " ".join(b.params["run"] for b in mod._deeds() if isinstance(b.params.get("run"), str))
    above = None
    for m in mod.pieces.values():
        where = f"music {m.name!r}"
        if not m.by_itself and m.name not in asked and f"{mod.id}:{m.name}" not in ran:
            yield Issue("warn", where, "nothing plays it, only /mcfa music", f'give it a place, time= or when=, or always=True; or name it in behavior.music({m.name!r}) or mod.item(..., disc={m.name!r})', never=True)
        if m.by_itself and above:
            yield Issue("warn", where, f"it never plays by itself: {above!r} plays everywhere and comes first", f"put mod.music({above!r}, always=True) below it in the content files", never=True)
        if m.always and not (m.when or m.time or any(m.places.values())):
            above = above or m.name
        if not m.tracks and m.name in {i.disc for i in mod.items.values()}:
            yield Issue("error", where, "it is on a disc, and it has no track", "give it one: sound.song(...)")
        yield from _waits(mod, where, [Behavior("mcforall:playing", {"when": m.when})])
        for t in m.tracks:
            if t.length > 900:
                yield Issue("warn", where, f"a track takes {t.length / 60:.0f} minutes, and every player downloads it", "make it shorter, or let it begin again")


def _cues(mod: Mod, e: ir.Entity):
    locators = {n for b in e.model.bones for n in b.locators}
    for c in e.model.clips.values():
        where = f"entity {e.name!r}, clip {c.name!r}"
        for _, _, name, locator in c.effects:
            if name not in mod.effects:
                yield Issue("error", where, f"there is no effect {name!r}", f"add it with mod.effect; there are: {', '.join(mod.effects) or 'none'}")
            if locator not in locators:
                yield Issue("error", where, f"effect {name!r} comes out of {locator!r}, which is not a locator", "add it with bone.locator(name, (x, y, z))")
        if c.gate and c.gate[2] not in locators:
            yield Issue("error", where, f"its gate is at {c.gate[2]!r}, which is not a locator", "add it with bone.locator(name, (x, y, z)), as far ahead of its nose as the gate opens")


def _structures(mod: Mod):
    """Whoever is in a structure needs room."""
    for s in mod.structures.values():
        where = f"structure {s.name!r}"
        yield from _rooms(s, where)
        for _, plan in s.every():
            for name, at, _ in plan.entities:
                cell = tuple(int(v // 1) for v in at)
                if plan.blocks.get(cell, "minecraft:air").partition("[")[0].removeprefix("minecraft:") in SOLID:
                    yield Issue("warn", where, f"{name!r} stands inside {plan.blocks[cell]} at {cell}", "let it stand one block higher, or make room with \"air\"")
            for x in sources(mod, plan):
                here, spot = block(plan, x.at), "({:g}, {:g}, {:g})".format(*(round(v, 1) for v in x.at))
                if x.ground:
                    continue
                if here.removeprefix("minecraft:") in SOLID:
                    yield Issue("warn", where, f"the effect {x.effect!r} at {spot} comes out inside {here}, so nobody sees where it comes from", 'move it out of that block, or let it look for the ground: on="ground"')
                elif x.bare and x.at[1] > 1.5 and all(block(plan, (x.at[0] + a, x.at[1] + b, x.at[2] + c)) in EMPTY for a in (-1, 0, 1) for b in (-1.5, -0.5, 0.5, 1) for c in (-1, 0, 1)):
                    yield Issue("warn", where, f"the effect {x.effect!r} at {spot} hangs in the air, with no block beside it", 'let it come out of something, or let it look for the ground: on="ground"')


def _rooms(s: ir.Structure, where: str):
    """Doors that lead nowhere, and rooms that never come."""
    from ..preview.rooms import fits
    from ..structure import STEPS
    led = {d.leads for what, p in s.every() if not what.startswith("end") for d in p.doors.values() if d.leads}
    for what, plan in s.every():
        low, high = plan._bounds()
        for at, d in sorted(plan.doors.items()):
            here, i = f"{where}, {what}, door at {at}", next(i for i, v in enumerate(STEPS[d.facing]) if v)
            if at[i] != (high if STEPS[d.facing][i] > 0 else low)[i]:
                yield Issue("error", here, f"it looks {d.facing}, and the plan goes on there, so no room fits", f"put it at the edge: {'xyz'[i]}={(high if STEPS[d.facing][i] > 0 else low)[i]}")
            if d.leads and d.leads not in s.rooms:
                yield Issue("error", here, f"there are no rooms {d.leads!r}", f"use one of: {', '.join(s.rooms)}" if s.rooms else f"give them: mod.structure(..., rooms={{{d.leads!r}: [plan]}})")
            elif d.leads and not any(fits(d, o) for p, _ in s.rooms[d.leads] for o in p.doors.values()):
                yield Issue("error", here, f"no plan of {d.leads!r} has a door that fits: kind {d.kind!r}, looking {'the other way' if d.facing in ('up', 'down') else 'to a side'}", "give one of them such a door: plan.door((x, y, z), ...)", never=True)
        if not what.startswith("plan") and not plan.doors:
            yield Issue("error", f"{where}, {what}", "it has no door, so it never comes", 'say where it goes against the others: plan.door((4, 1, 0), "north")', never=True)
        if plan.land and plan.size()[1] > 3:
            yield Issue("warn", f"{where}, {what}", f"on_land bends every column of it over the hills, and it is {plan.size()[1]} blocks high", "use it for a street, and leave it out for what stands beside it")
    for n in s.rooms:
        if n not in led:
            yield Issue("warn", where, f"no door leads to the rooms {n!r}", f'write leads={n!r} in a door of the plan or of another room', never=True)
    if s.ends and not s.rooms:
        yield Issue("warn", where, "ends are for where no room fits, and there are no rooms", "leave ends out, or give rooms={...}")


def _blocks(mod: Mod):
    """What blocks give, take, make and do."""
    from ..export.held import straightened
    from ..export.items import VERSIONS, _since
    for b in mod.blocks.values():
        where = f"block {b.name!r}"
        for d in b.does:
            p, what = d.params, f"{where}, on({d.params['event']!r})"
            yield from _deed(mod, what, d, 0)
            if p["event"] == "grown" and b.grows is None:
                yield Issue("error", what, "this never happens: it does not grow", "give grows=block.grows() and a look for every stage")
        yield from _waits(mod, where, b.does)
        if b.hardness < 0 and b.drops:
            yield Issue("warn", where, "nobody can break it, so its drops never fall", "give it a hardness, or leave drops out", never=True)
        if n := sum(straightened(m, _since) for m in b.models()):
            yield Issue("warn", where, f"Minecraft {VERSIONS['minecraft']} cannot turn {n} of its boxes that way, so they stand straight there",
                        "turn a box around one axis by 22.5 or 45 degrees" + ("" if _since("1.21.11") else ", or build for 1.21.11 or newer"))


SOLID = {"stone", "cobblestone", "stone_bricks", "bricks", "dirt", "grass_block", "oak_planks", "spruce_planks", "deepslate_bricks", "sandstone", "obsidian"}


def _rules(mod: Mod):
    """What happens without a creature, item or block."""
    for i, b in enumerate(mod.all_rules):
        p, what = b.params, f"rule {i + 1}, on({b.params['event']!r})"
        yield from _deed(mod, what, b, 0)
        if p["go"] and p["go"] != "back" and p["go"][0] == "minecraft:overworld" and not -64 <= p["go"][2] <= 320:
            yield Issue("error", what, f"go: {p['go'][2]} is outside the world", "use a height of -64 to 320")
        if p["dimension"] and p["area"] is None and p["event"] in ("day", "night") and "minecraft:overworld" not in p["dimension"] and not any(":" in d and not d.startswith("minecraft:") for d in p["dimension"]):
            yield Issue("warn", what, "it is always the same time in that dimension; day and night are those of the overworld", "leave out dimension, or know that it happens there when it becomes night above")
    if any(b.params["go"] == "back" for b in mod.all_rules) and not any(b.params["go"] and b.params["go"] != "back" for b in mod.all_rules):
        yield Issue("warn", "the rules", 'go="back" goes to where somebody was before go=(x, y, z), and nothing brings them anywhere', "add rule.on(..., go=(x, y, z))", never=True)
    yield from _waits(mod, "the rules", [*mod.all_rules, *(p for b in mod.boards for p in b.parts())])


def _menus(mod: Mod):
    opened = {b.params["opens"].removeprefix(f"{mod.id}:") for b in mod._deeds() if b.params.get("opens")}
    for m in mod.menus.values():
        where, blocks = f"menu {m.name!r}", [b for b in mod.blocks.values() if b.menu == m.name]
        if not blocks and m.name not in opened:
            yield Issue("warn", where, "nothing opens it", f'use mod.block(..., holds={m.name!r}), or opens={m.name!r} in item.on, block.on, rule.on or behavior.on', never=True)
        for p in m.parts:
            if p.value == "work" and not any(b.makes for b in blocks) or p.value == "fuel" and not any(b.fuel for b in blocks):
                yield Issue("warn", where, f"its bar shows {p.value!r}, and it belongs to no machine{' with fuel' * (p.value == 'fuel')}", f'use mod.block(..., holds={m.name!r}, makes=[...]{", fuel={...}" * (p.value == "fuel")})', never=True)
        slots = [p for _, p in m.slots()]
        for b in blocks:
            free = [p for p in slots if not p.out]
            for n in dict.fromkeys(n for x in b.makes for n in x.params["of"]):
                if not any(not p.only or n in p.only or any(o[0] == "#" for o in p.only) for p in free):
                    yield Issue("error", f"block {b.name!r}", f"{n!r} goes in no place of the screen {m.name!r}", f"add it to only= of a menu.slot, or leave that out", never=True)
            if b.makes and len(free) < max(len(x.params["of"]) for x in b.makes):
                yield Issue("error", f"block {b.name!r}", f"the screen {m.name!r} has {len(free)} places for what goes in, and it asks for more things", "give menu.slot a wide= or high=, or add another", never=True)


def _advancements(mod: Mod):
    """Whether somebody can get them, and find them."""
    from ..export.java import given
    gives, counted = given(mod), _shared(mod)
    for a in mod.advancements.values():
        where = f"advancement {a.name!r}"
        if not a.when and a.parent is not None and f"{mod.id}:{a.name}" not in gives:
            yield Issue("warn", where, "nobody can get it: nothing says when", f'give it when="score.trolls>=10", or let something give it: rule.on("kill", of="troll", earn={a.name!r})', never=True)
        for n in (n for n in ir.asked(a.when)[1] if n not in counted and n.count(".") < 2):
            yield Issue("warn", where, f"it waits for the number {n!r}, and nothing in this mod changes it", _change(n), never=not _possible(a.when, set(), counted))
        seen, at = [a.name], a
        while (at := mod.advancements.get((at.parent or "").removeprefix(f"{mod.id}:"))) and at.name not in seen:
            seen.append(at.name)
        if at is not None:
            yield Issue("error", where, f"its parents go round in a circle: {' -> '.join([*seen, at.name])}", "let one of them have no parent, or one of the game")


def _added(mod: Mod):
    """What is added to loot and trades of the game."""
    for i, s in enumerate(mod.stalls):
        if idle := [w for w in s.who if w.removeprefix("minecraft:") in ("none", "nitwit")]:
            yield Issue("warn", f"trades {i + 1}", f"a villager with the profession {idle[0]!r} sells nothing", 'use one that works, such as "farmer"', never=len(idle) == len(s.who))
    for i, f in enumerate(mod.found):
        if any(d.looting for d in f.drops) and not any(t.removeprefix("minecraft:").startswith("entities/") for t in f.tables):
            yield Issue("warn", f"loot {i + 1}", "looting counts only for creatures", 'use it for "entities/...", and leave it out here')


AFTER = 1.5                                                # seconds that a clip may go on after a dive before that looks wrong


def _lands(where: str, e: ir.Entity, b, clip: "ir.Clip | None"):
    """After it came down in an attack something of it has to be on the ground, or it hangs above it."""
    marks = {m for s in b.params["steps"] for m in ([s.params["until"]] if s.params["leap"] else []) + (s.params["marks"] if s.params["fly"] == "down" else [])} if clip else set()
    flies = any(getattr(o, "type", None) == "mcforall:fly" for o in e.behavior)
    stays = any(s.params["fly"] == "down" for s in b.params["steps"])
    for m in sorted(marks & set(clip.marks) if clip else ()):
        if flies and not stays or (t := clip.marks[m] + 0.4) > clip.length:
            continue
        away = {n for wing in e.model.wings for n in wing} | {n for names, _ in e.model.chains for n in names}
        low = []
        for at in (bone_matrices(e.model, clip, t), bone_matrices(e.model)):
            low.append(min((float((at[one.name] @ np.array([*(o + s * k for o, s, k in zip(c.origin, c.size, corner)), 1.0]))[1])
                            for one in e.model.bones if one.name not in away for c in one.cubes for corner in np.ndindex(2, 2, 2)), default=0.0))
        if low[0] - max(0.0, low[1]) > max(2.0, e.height * 0.6):           # what floats as it stands may
            yield Issue("warn", f"{where}, clip {clip.name!r} at {t:.2f}s", f"it came down at {m!r}, but nothing of it touches the ground: it hangs {low[0]:.0f} pixels above it",
                        "let it lie down with gait.lie(clip, body, amount), after its other movement, or stand with gait.stand(clip, legs)")


def _items(mod: Mod):
    """What items do, and whether there is something to see of them."""
    from ..export.held import straightened
    from ..export.items import VERSIONS, _since
    for it in mod.items.values():
        where = f"item {it.name!r}"
        if (it.picture[..., 3] > 127).mean() < 0.05:
            yield Issue("warn", where, "its picture is nearly empty", "draw it larger: from edge to edge, as the items of the game")
        if it.model is not None and it.held and (n := straightened(it.model, _since)):
            yield Issue("warn", where, f"Minecraft {VERSIONS['minecraft']} cannot turn {n} of its boxes that way, so it is a flat picture in a hand there",
                        "turn a box around one axis by 45 degrees at most" + ("" if _since("1.21.11") else ", or build for 1.21.11 or newer"))
        for b in it.does:
            yield from _deed(mod, f"{where}, on({b.params['event']!r})", b, b.params["reach"])
        yield from _waits(mod, where, it.does)


def _deed(mod: Mod, where: str, b, reach: float):
    """What an item does when something happens, or a creature at a moment of its attack. reach: blocks that a ray may go."""
    p = b.params
    for key in b.effects:
        owner, _, short = (p[key] or "").partition(":")
        if owner == mod.id and short not in mod.effects:
            yield Issue("error", where, f"{key}: there is no effect {short!r}", "add it with mod.effect, or give fx.explosion(...)")
        elif key == "ray" and owner == mod.id and not mod.effects[short].reach() and (live := mod.effects[short].most() * reach / RAY) > PARTICLES:
            yield Issue("warn", where, f"a ray of {reach:g} blocks has about {live:.0f} particles at once", f"use an effect with {int(PARTICLES * RAY / reach)} or fewer, or a shorter reach")


def _steps(mod: Mod, where: str, b, clip: "ir.Clip | None", flies: bool = False, swims: bool = False, e: "ir.Entity | None" = None):
    """An attack that somebody put together: the marks that its steps wait for, and what they do."""
    for s in b.params["steps"]:
        what, marks, until = f"{where}, attack {b.params['clip']!r}, at({s.params['marks'][0]!r})", s.params["marks"], s.params["until"]
        yield from _deed(mod, what, s, b.params["range"][1])
        if clip is None:
            continue
        hand = s.params["from"] or b.params["at"]
        if e is not None and hand and s.params["at"] == "hand" and s.params["effect"] and s.params["marks"][0] in clip.marks and (high := _high(mod, e, s.params["effect"], hand, clip, clip.marks[s.params["marks"][0]])):
            yield Issue("warn", what, f"a part of its effect lies on the ground, and {hand!r} is {high[0]:.1f} blocks above that: " + ("nobody sees it" if high[1] <= 0 else f"only {high[1]:.0%} of it is left"),
                        'write at="feet" in this step for around itself, or to="spot" for where its enemy stands', never=high[1] <= 0)
        if missing := [m for m in (*marks, *([until] if until else ())) if m not in clip.marks]:
            yield Issue("error", what, f"clip {clip.name!r} has no mark {missing[0]!r}, so this never {'ends' if missing[0] == until else 'happens'}",
                        f"add clip.mark({missing[0]!r}, at=...)" + (f", or use one of: {', '.join(sorted(clip.marks))}" if clip.marks else ""))
        elif until and (late := [m for m in marks if clip.marks[m] >= clip.marks[until]]):
            yield Issue("error", what, f"it goes on until {until!r} at {clip.marks[until]:g}s, but {late[0]!r} is at {clip.marks[late[0]]:g}s", "let the mark where it ends come later")
        elif s.params["leap"] and not 0.25 <= (air := min(clip.marks[until] - clip.marks[m] for m in marks)) <= 3:
            yield Issue("warn", what, f"a leap of {air:.2g} seconds {'is hardly off the ground' if air < 1 else 'goes higher than a house'}", f"leave 0.4 to 1.2 seconds between the marks {marks[0]!r} and {until!r}")
        elif flies and s.params["leap"] and s.params["to"] == "spot" and not s.params.get("above") and (after := clip.length - clip.marks[until]) > AFTER and not any(o.params["fly"] == "down" for o in b.params["steps"]) and not clip.means("swoop"):
            yield Issue("warn", what, f"it dives on the ground, and flies up again at {until!r} while clip {clip.name!r} goes on for {after:.2g} seconds",
                        f"let it stay down with at({until!r}, fly=\"down\"), or let the clip end sooner; when it is meant to be so: clip.on_purpose('swoop')")
        if s.params.get("climb") and not (flies or swims):
            yield Issue("warn", what, "it climbs through the air, but nothing makes it fly or swim, so nothing happens", "add behavior.fly(...), or use leap=True: that is a jump")
        if s.params["run"] and 0 < s.params["every"] <= 0.1 and re.search(r"\b(tp|teleport) @s ", s.params["run"]):
            yield Issue("warn", what, "a command puts it somewhere else every tick: it does not get going or halt, its body does not lean, and what flies is pulled back to its own height",
                        "let it move by itself: leap=True to come down at somebody or on a place, dash= to run there, climb= to go up")


def _all(e: ir.Entity) -> list:
    """What it does, with the choices of a conversation and the offers of a shop. The steps of an attack are looked at with their clip."""
    return [p for b in e.behavior for p in (b.parts() if getattr(b, "type", None) in ("mcforall:talk", "mcforall:trade", "mcforall:mind", "mcforall:on") else [b])]


def _behavior(mod: Mod, e: ir.Entity):
    from ..behavior import Behavior
    where = f"entity {e.name!r}"
    locators = {n for b in e.model.bones for n in b.locators}
    types = [getattr(b, "type", None) for b in e.behavior]
    for b in _all(e):
        if not isinstance(b, Behavior):
            yield Issue("error", where, f"{b!r} is not a behavior", "use mcforall.behavior: wander(), melee(...), fly(...)")
            continue
        for clip in b.clips:
            if clip not in e.model.clips:
                yield Issue("error", where, f"{b.type} plays clip {clip!r}, which the model does not have", f"use one of: {', '.join(e.model.clips)}")
        for loc in b.locators:
            if loc not in locators:
                yield Issue("error", where, f"{b.type} works from {loc!r}, which is not a locator", "add it with bone.locator(name, (x, y, z))")
        p, clips = b.params, e.model.clips
        if b.type == "mcforall:melee" and p["clip"] in clips and "hit" not in clips[p["clip"]].marks:
            yield Issue("error", where, f"clip {p['clip']!r} has no mark 'hit', so it never hurts", 'add clip.mark("hit", at=...) or use attack.Strike')
        if b.type == "mcforall:breath" and p["clip"] in clips and p["from"] not in clips[p["clip"]].marks:
            yield Issue("warn", where, f"clip {p['clip']!r} has no mark {p['from']!r}", "it hurts for the whole clip; add the marks to limit it")
        if b.type == "mcforall:fly":
            if not {"fly", "hover"} & set(e.moves):
                yield Issue("error", where, "it flies but has no looping clip fly or hover",
                            "add one" + (", or for something that floats as it stands: moves={'hover': 'idle'}" if "idle" in e.moves else ", or give moves={'fly': ...}"))
            for clip, mark in ((p["takeoff"], "lift"), (p["land"], "touch")):
                if clip in clips and mark not in clips[clip].marks:
                    yield Issue("warn", where, f"clip {clip!r} has no mark {mark!r}", f"add clip.mark({mark!r}, at=...) where the feet leave or touch the ground")
        if b.type == "mcforall:swim" and p["land"] != "walk" and not {"swim", "float"} & set(e.moves):
            yield Issue("warn", where, "it swims but has no looping clip swim or float, so it walks through the water", "add one, or give moves={'swim': ...}")
        for key in b.entities:
            owner, _, short = p[key].partition(":")
            if owner == mod.id and (short not in mod.entities or "mcforall:body" not in [getattr(x, "type", None) for x in mod.entities[short].behavior]):
                yield Issue("error", where, f"{b.type} uses {short!r}, which is not an entity with the behavior body()",
                            f"add mod.entity({short!r}, ..., behavior=[behavior.body(...)])")
        for key in b.effects:
            owner, _, short = (p[key] or "").partition(":")
            if owner == mod.id and short not in mod.effects:
                yield Issue("error", where, f"{key}: there is no effect {short!r}", "add it with mod.effect, or give fx.explosion(...)")
        if b.type == "mcforall:attack":
            yield from _steps(mod, where, b, clips.get(p["clip"]), "mcforall:fly" in types, "mcforall:swim" in types, e)
            yield from _lands(where, e, b, clips.get(p["clip"]))
        if b.type == "mcforall:throw" and p["clip"] in clips and "throw" not in clips[p["clip"]].marks:
            yield Issue("error", where, f"clip {p['clip']!r} has no mark 'throw', so it never lets go", 'add clip.mark("throw", at=...)')
        if b.type == "mcforall:body" and {*types} - {"mcforall:body", "mcforall:on", "mcforall:collide"}:
            yield Issue("error", where, "body() leaves no room for other behaviors but on() and collide()", "use only body(), and let another creature throw it")
        if b.type == "mcforall:on" and p["event"] == "hit" and not {"mcforall:body", "mcforall:collide"} & {*types}:
            yield Issue("error", where, 'on("hit", ...) never happens: only something with body() or collide() hits things', 'add behavior.body(...) or behavior.collide(...), or use on("hurt", ...)')
        if b.type == "mcforall:on" and p["event"] in ("low", "dying") and e.health is None:
            yield Issue("error", where, f'on("{p["event"]}", ...) never happens: nothing can break this thing', "give it health=..., or use on(\"hurt\", ...)")
        if b.type == "mcforall:on" and p["event"] == "dying" and p["become"] and not p["when"] and p["chance"] >= 1 and (e.xp or e.drops):
            what = " and ".join((["its experience"] if e.xp else []) + (["what it leaves behind"] if e.drops else []))
            yield Issue("warn", where, f"nobody ever gets {what}: when it would die it becomes {p['become']!r}, and what becomes something else did not die",
                        f"give {p['become']!r} the xp= and drops= when players kill that, or put drop= in this on(\"dying\", ...)")
        if b.type == "mcforall:body" and p["shape"] and p["shape"] != "model" and not p["hang"] and e.model.bones:
            p = Surface(e.model).points(None, 0.0).reshape(-1, 3) / 16
            middle, off = (p.min(0) + p.max(0)) / 2, max(0.1, 0.15 * max(e.width, e.height))
            if abs(middle - (0, e.height / 2, 0)).max() > off:
                yield Issue("warn", where, f"physics turn it around the middle of its hitbox (0, {e.height * 8:g}, 0), but the middle of the model is "
                            f"({', '.join(f'{v * 16:.1f}' for v in middle)})", "move the boxes, or change width and height, so that they are the same")
        if b.type == "mcforall:collide":
            for n in (n for n in p["hitboxes"] if n not in (known := list(dict.fromkeys(x.name for x in e.parts)))):
                yield Issue("error", where, f"collide: there is no hitbox {n!r}", f"use one of: {', '.join(known)}" if known else f"add hitboxes=[behavior.hitbox({n!r}, bone)]")
            if e.scenery:
                yield Issue("error", where, "scenery stands still, so collide() never happens", "make it with mod.entity")
            if any(x.type == "mcforall:body" and x.params["hurt"] for x in e.behavior if isinstance(x, Behavior)):
                yield Issue("warn", where, "body(hurt=...) and collide() both hurt whoever is in its way", "leave out hurt=")
        if b.type == "mcforall:attack" and p["range"][0] >= (sees := next((x.params["within"] for x in e.behavior if getattr(x, "type", None) == "mcforall:hunt" and x.params["within"]), 32)):
            yield Issue("warn", where, f"{p['clip']!r} begins at {p['range'][0]:g} blocks or more, and it forgets who is further than {sees:g}",
                        "make its range smaller, or behavior.hunt(within=...) larger", never=True)
        if b.type == "mcforall:mind":
            yield from _mind(where, b, e, types)
        if b.type == "mcforall:fight":
            yield from _fights(where, b, e, types)
        if b.type == "mcforall:attack" and "mcforall:fly" not in types and any(s.params["fly"] for s in p["steps"]):
            yield Issue("error", where, f"{p['clip']!r} has a step with fly=, and it cannot fly", "add behavior.fly(...)")
        if b.type in ATTACKS and "mcforall:fly" not in types and _place(b) == "air":
            yield Issue("error", where, f"{p['clip']!r} is only for in the air, and it cannot fly", "add behavior.fly(...), or leave out where=")
        if b.type == "mcforall:ride" and not e.seats:
            yield Issue("error", where, "it can be ridden but has no seat", 'give seats="saddle", the name of a locator')
        if b.type == "mcforall:wander" and p["fly"] and "mcforall:fly" not in types:
            yield Issue("error", where, "wander(fly=...) needs fly() as well", "add behavior.fly(...)")
    if e.wild and (e.wild.water or e.wild.lava) and not e.scenery:
        place = "lava" if e.wild.lava else "water"
        if not any(getattr(b, "type", None) == "mcforall:swim" and b.params["liquid"] in (place, "any") for b in e.behavior):
            yield Issue("error", where, f"it appears in {place} but cannot swim there", "add behavior.swim(...)" if place == "water" else 'add behavior.swim(liquid="lava")')
    if e.on_death and e.on_death not in mod.effects:
        yield Issue("error", where, f"on_death: there is no effect {e.on_death!r}", "add it with mod.effect, or give fx.explosion(...)")


def _mind(where: str, b: Behavior, e: ir.Entity, types):
    """What a mind asks of its creature and that does not have."""
    p, all_ = b.params, [x for x in e.behavior if isinstance(x, Behavior)]
    minds, attacks = [x for x in all_ if x.type == b.type], list(dict.fromkeys(x.params["clip"] for x in all_ if x.type in ATTACKS))
    if any(not x.params["when"] for x in minds[:next(i for i, x in enumerate(minds) if x is b)]):
        yield Issue("warn", where, "a mind() before this one always holds, so this one never thinks", "put the one without when= last", never=True)
    for name in (n for n in p["attacks"] if n not in attacks):
        yield Issue("error", where, f"its mind uses the attack {name!r}, which it does not have", f"use one of: {', '.join(attacks)}" if attacks else f"add behavior.melee({name!r}) or behavior.attack({name!r}, ...); for only a clip use me.do(clip={name!r})")
    if minds[0] is b and any(not x.params["when"] for x in minds) and not any("usual" in x.params["does"] for x in minds):
        lost = [n for n in attacks if not any(n in x.params["attacks"] or n in x.params["perhaps"] for x in minds)]
        if lost and "mcforall:ride" not in types:
            yield Issue("warn", where, f"its mind never uses its attack{'s' * (len(lost) > 1)} {', '.join(lost)}", f"use me.attack({lost[0]!r}), or me.usual() to let it fight by itself", never=True)
    if "mcforall:fly" not in types and {"rise", "land"} & {*p["does"]}:
        yield Issue("error", where, "its mind makes it fly, and it cannot", "add behavior.fly(...)")
    if "mcforall:body" in types:
        yield Issue("error", where, "body() leaves no room for a mind", "use only body(), and let another creature think")


def _place(b: Behavior) -> "str | None":
    """Where an attack is for, or None for everywhere."""
    asked = (b.params.get("when") or "").split("&")
    return "air" if "is.flying" in asked else "ground" if "!is.flying" in asked else None


def _fights(where: str, b: Behavior, e: ir.Entity, types):
    """What a way to fight asks for and this creature cannot do."""
    p, all_ = b.params, [x for x in e.behavior if isinstance(x, Behavior)]
    ways, attacks = [x for x in all_ if x.type == "mcforall:fight"], [x for x in all_ if x.type in ATTACKS]
    if not attacks:
        yield Issue("warn", where, "fight() says how it fights, and it has no attack", "give it an attack, such as behavior.melee(...)", never=True)
    if "mcforall:fly" not in types and (p["air"] or p["height"]):
        yield Issue("error", where, "fight() keeps it in the air, and it cannot fly", "add behavior.fly(...), or leave out air= and height=")
    if any(not x.params["when"] for x in ways[:next(i for i, x in enumerate(ways) if x is b)]):
        yield Issue("warn", where, "a fight() before this one always holds, so this one never does", "put the one without when= last", never=True)
    places = [_place(x) for x in attacks]
    if "mcforall:fly" in types and attacks and p["air"] is not None:
        if p["air"] < 1 and all(v == "air" for v in places) or p["air"] > 0 and all(v == "ground" for v in places):
            only, other = ("in the air", "on the ground") if places[0] == "air" else ("on the ground", "in the air")
            yield Issue("warn", where, f"fight(air={p['air']:g}) brings it {other} too, and all its attacks are only {only}, so it stays {only}",
                        f"give it an attack for there, or air={int(places[0] == 'air')}")
        elif len(ways) == 1 and p["air"] in (0, 1) and (gone := [x.params["clip"] for x, v in zip(attacks, places) if v == ("ground" if p["air"] else "air")]):
            yield Issue("warn", where, f"fight(air={p['air']:g}) hardly ever comes to {', '.join(map(repr, dict.fromkeys(gone)))}, which is only for {'on the ground' if p['air'] else 'in the air'}", "use air=0.5, for some of both")
    sees = next((x.params["within"] for x in all_ if x.type == "mcforall:hunt" and x.params["within"]), 32)
    if p["keep"] and p["keep"][0] >= sees:
        yield Issue("warn", where, f"fight() keeps {p['keep'][0]:g} blocks away, and it forgets who is further than {sees:g}", "make keep= smaller, or behavior.hunt(within=...) larger")


def _life(mod: Mod, e: ir.Entity):
    """Its voice, moods and place in the world."""
    where, behaviors = f"entity {e.name!r}", [b for b in _all(e) if hasattr(b, "params")]
    types = {b.type for b in behaviors}
    if e.wild and not e.scenery and "mcforall:body" in types:
        yield Issue("error", where, "it has wild=... but body() instead of a will of its own", "let only creatures appear by themselves")
    changed = {n for b in behaviors for n in b.sets} | logic.outside(mod)
    counted = mod.from_outside | {n for b in behaviors for k in ("add", "set") for n in b.params.get(k) or ()} | {b.params["number"] for b in behaviors if b.type == "mcforall:count"} | _shared(mod) | logic.brought(mod, e)
    yield from _at_once(mod, where, e, behaviors)
    for b in behaviors:
        when, p = b.params.get("when"), b.params
        flags, numbers = ir.asked(when)
        if p.get("variant") and p["variant"] not in (names := [v.name for v in e.variants]):
            yield Issue("error", where, f"{b.type}: there is no variant {p['variant']!r}", f"use one of: {', '.join(names)}" if names else "give mod.entity variants={...}")
        lost = not _possible(when, changed, counted)
        if b.type == "mcforall:mind":
            flags, numbers = {*flags, *p["flags"]}, {*numbers, *p["numbers"]}
        for n in (n for n in flags if n not in changed):
            yield Issue("warn", where, f"{named.said(b)} waits for the flag {n!r}, and nothing here turns that on or off", f"add behavior.on(..., flag={n!r}). When somebody does it with `/mcfa flag`, say so: mod.outside({n!r})", never=lost)
        for n in (n for n in numbers if n not in counted and n.count(".") < 2):
            yield Issue("warn", where, f"{named.said(b)} waits for the number {n!r}, and nothing {'in this mod' if re.match(SHARED, n) else 'here'} changes it", _change(n), never=lost)
        if b.type == "mcforall:bar":
            shown = {p["value"], *([p["most"]] if not p["most"].isdigit() else []), *(n for one in (p["text"].values() if isinstance(p["text"], dict) else [p["text"]]) for n in re.findall(OWN, one) if n != "player")}
            for n in sorted(n for n in shown if n not in counted and n.count(".") < 2):
                yield Issue("warn", where, f"bar: it shows the number {n!r}, and nothing {'in this mod' if re.match(SHARED, n) else 'here'} changes it", _change(n) if re.match(SHARED, n) else f"add behavior.on(..., add={n!r}) or behavior.count(..., {n!r})")
        if b.type == "mcforall:guard" and not any(o.type in ATTACKS for o in behaviors):
            yield Issue("warn", where, "it guards others but cannot fight", "give it an attack, such as behavior.melee(...)", never=True)
        if b.type == "mcforall:herd" and p["leader"]:
            leader = mod.entities.get(p["leader"].removeprefix(f"{mod.id}:"))
            if leader is None:
                yield Issue("error", where, f"herd: there is no entity {p['leader']!r}", f"use one of this mod: {', '.join(mod.entities)}")
            elif not any(o.type == "mcforall:herd" and o.params["leader"] == p["leader"] for o in leader.behavior if hasattr(o, "type")):
                yield Issue("warn", where, f"its leader {leader.name!r} is not in the herd, so nobody helps or follows it", f"give {leader.name!r} the same behavior.herd(leader={leader.name!r})")
        if b.type == "mcforall:tame" and p["sit"] in e.model.clips and e.model.clips[p["sit"]].loop != "loop":
            yield Issue("error", where, f"clip {p['sit']!r} does not loop, so it cannot sit with it", "make it with loop=True")
        if b.type == "mcforall:choice" and p["shop"] and "mcforall:trade" not in types:
            yield Issue("error", where, "a choice opens its shop, and it has none", "add behavior.trade(behavior.offer(...))")
        if b.type in ("mcforall:on", "mcforall:choice", "mcforall:act") and p["become"]:
            other = p["become"].removeprefix(f"{mod.id}:")
            if other not in mod.entities:
                yield Issue("error", where, f"it becomes {other!r}, which is not in this mod", f"use one of: {', '.join(n for n in mod.entities if n != e.name) or 'none yet'}")
    attacks = [b for b in behaviors if b.type in ATTACKS]
    if not _enemies(mod, e, behaviors):
        if attacks:
            yield Issue("warn", where, f"it never uses its attack{'s' * (len(attacks) > 1)} ({', '.join(b.params['clip'] for b in attacks)}): nothing makes it choose an enemy",
                        'add behavior.hunt(), which fights back, or behavior.hunt(players="always")', never=True)
        for event in dict.fromkeys(b.params["event"] for b in behaviors if b.type == "mcforall:on" and b.params["event"] in ("target", "calm")):
            yield Issue("warn", where, f"on({event!r}) never happens: nothing makes it choose an enemy", "add behavior.hunt()", never=True)
    if any(b.type == "mcforall:flee" and b.params["hurt"] and not b.params["when"] for b in behaviors) and any(not a.params.get("when") for a in attacks):
        yield Issue("warn", where, "it runs from whoever hurts it, so it hardly ever uses its attacks", 'use flee(hurt=False), or let a flag choose: flee(when="scared"), melee(..., when="!scared")')


def _at_once(mod: Mod, where: str, e: ir.Entity, behaviors: list):
    """What it becomes gets its numbers, and may do at once what should take a while."""
    for b in behaviors:
        other = mod.entities.get((b.params.get("become") or "").removeprefix(f"{mod.id}:"))
        if other is None or other is e:
            continue
        then = {n: (how, x) for n, how, x in logic._parts(b.params.get("when")) if how in logic.COMPARE} | {n: ("==", x) for n, x in (b.params.get("set") or {}).items()}
        then = {n: v for n, v in then.items() if logic.goes_along(b, n)}
        for o in other.behavior:
            asked = logic._parts(o.params.get("when")) if getattr(o, "type", "") == "mcforall:on" and o.params["event"] == "when" else []
            if asked and all(how in logic.COMPARE and n in then and _follows(then[n], (how, x)) for n, how, x in asked):
                name = asked[0][0]
                yield Issue("warn", where, f"it becomes {other.name!r} and brings {name!r} along, so there {o.params['when']!r} is true at once and what waits for that happens in the same moment",
                            f"let it begin clean: become={other.name!r}, keep=False; or give the number of each its own name, such as {name + '_' + other.name!r}", never=False)
                break


def _follows(known: tuple, asked: tuple) -> bool:
    """Whether a number for which the first holds always does what the second asks."""
    (have, a), (how, b) = known, asked
    if have == "==":
        return logic.COMPARE[how](a, b)
    low = a + (have == ">") if have in (">", ">=") else None
    high = a - (have == "<") if have in ("<", "<=") else None
    return low is not None and (how in (">", ">=", "!=") and low >= b + (how != ">=")) or high is not None and (how in ("<", "<=", "!=") and high <= b - (how != "<="))


def _airs(mod: Mod):
    """Light of the mod is a block that nobody sees, and a command that asks for air says no to it."""
    lit = next((f"the light of entity {e.name!r}" for e in mod.entities.values() if any(a.level for a in e.attached)), None) or next((f"the light of effect {n!r}" for n, x in mod.effects.items() if any(p.kind == "glow" for p in x.parts)), None)
    if not lit:
        return
    for where, kind, run in dict.fromkeys(named.used(mod)):
        if kind == "command" and (m := re.search(r"\b(if|unless) block (\S+ \S+ \S+) (?:minecraft:)?air\b", run)):
            yield Issue("warn", where, f"'{m[1]} block ... air' says no where {lit} shines: that is a block, which nobody sees", f"ask for what is as good as air: {m[1]} block {m[2]} #minecraft:replaceable")


def _logic(mod: Mod, e: ir.Entity):
    """What its flags, numbers, clicks and conversations can never come to. Names that nothing changes are told in _life."""
    for level, cause, fix, never in logic.play(mod, e).issues:
        yield Issue(level, f"entity {e.name!r}", cause, fix, never=never)


def _shared(mod: Mod) -> set[str]:
    """Numbers of players, teams and the world that something in the mod changes."""
    return {n for b in mod._deeds() for n in _asked(b)[1]}


def _change(name: str) -> str:
    return f"add={name!r} in behavior.on, item.on, block.on or rule.on, or do it with `/scoreboard`" if re.match(SHARED, name) else f"add behavior.on(..., add={name!r}), or do it with `/mcfa number`"


def _waits(mod: Mod, where: str, does: list):
    """Items, blocks, rules and boards that wait for a number that nothing changes, or show it."""
    counted = _shared(mod)
    for b in (b for b in does if hasattr(b, "params")):
        when = b.params.get("when")
        asked = ir.asked(when)[1]
        for n in (n for n in asked if n not in counted and n.count(".") < 2):
            yield Issue("warn", where, f"{named.said(b)} waits for the number {n!r}, and nothing in this mod changes it", _change(n), never=not _possible(when, set(), counted))
        for n in sorted(n for n in _asked(b)[0] if n not in counted and n not in asked and n.count(".") < 2):
            yield Issue("warn", where, f"{named.said(b)} is about the number {n!r}, and nothing in this mod changes it", _change(n))


def _possible(when: "str | None", changed: set, counted: set) -> bool:
    """Whether a condition can ever hold: a flag that nothing turns on stays off, and a number that nothing changes stays 0."""
    for part in when.split("&") if when else ():
        flags, numbers = ir.asked(part)
        if flags and part[0] != "!" and flags[0] not in changed:
            return False
        if numbers and numbers[0] not in counted:
            how, n = re.search(r"(>=|<=|==|!=|>|<)(-?\d+)$", part).groups()
            if not {">=": 0 >= int(n), "<=": 0 <= int(n), "==": int(n) == 0, "!=": int(n) != 0, ">": 0 > int(n), "<": 0 < int(n)}[how]:
                return False
    return True


def _enemies(mod: Mod, e: ir.Entity, behaviors: list) -> bool:
    """Whether anything can give it an enemy, or lets a rider use its attacks."""
    for b in behaviors:
        name, p = b.type.split(":")[1], b.params
        if not b.type.startswith("mcforall:") or name == "guard" or name == "hunt" and (p["players"] != "never" or p["also"]) or name == "tame" and p["defend"] or name == "ride" and p["attack"] or name == "mind" and "enemy" in p["does"]:
            return True
        if name == "herd" and p["help"]:
            return True
    own = (e.name, f"{mod.id}:{e.name}")                   # who is called by somebody that fights gets the same enemy, and who changes keeps it
    return any(b.params.get("summon") in own and b.type != "mcforall:on" or b.params.get("become") in own for o in mod.entities.values() if o is not e for x in o.behavior if hasattr(x, "parts") for b in x.parts())


LOOSE = 2.0                                            # blocks that a source may be beside what it belongs to


def wide(effect) -> float:
    """How far around its place an effect begins, in blocks."""
    out = [0.0]
    for x in effect.emitters:
        out += [x.area if isinstance(x.area, (int, float)) else max(x.area, default=0)] if x.area else []
        out += [at_most(x.orbit.radius)] if x.orbit else []
        out += [100.0] if x.attach and not x.orbit or x.paths or x.spots else []
    return max(out)


def at_most(keys) -> float:
    return max(v for _, v in keys) if isinstance(keys, (list, tuple)) else max(keys.values()) if isinstance(keys, dict) else float(keys)


def _loose(e: ir.Entity, at: str) -> float:
    """Blocks between a locator and what is nearest of the model, or its hitbox."""
    boxes = [b for b in e.model.bones if b.cubes]
    if not boxes:
        return 0.0
    bone = next(b for b in e.model.bones if at in b.locators)
    spot = (bone_matrices(e.model, None, 0)[bone.name] @ np.append(np.array(bone.locators[at], float), 1.0))[:3]
    corners = Solids(boxes).corners().reshape(-1, 8, 3)
    low, high = corners.min(1), corners.max(1)
    half = e.width * 8
    low, high = np.vstack([low, (-half, 0, -half)]), np.vstack([high, (half, e.height * 16, half)])
    return float(np.linalg.norm(np.maximum(np.maximum(low - spot, spot - high), 0), axis=1).min()) / 16


def _high(mod: Mod, e: ir.Entity, name: str, at: str, clip, t: float) -> "tuple | None":
    """(height, share that is left) of what lies on the ground in an effect that begins at a locator too high above it, or None when all is well."""
    from ..preview.effects import CLIMBS
    effect = mod.effects.get((name or "").removeprefix(f"{mod.id}:"))
    marks = [x for x in effect.emitters if x.facing in MARKS] if effect else []
    bone = next((b for b in e.model.bones if at in b.locators), None)
    if not marks or bone is None:
        return None
    height = float((bone_matrices(e.model, clip, t)[bone.name] @ np.append(np.array(bone.locators[at], float), 1.0))[1]) / 16
    left = max(1 - (height - CLIMBS) / max(at_most(x.size) / 2, 1e-3) for x in marks)
    return (height, max(0.0, left)) if left < 0.5 else None


def _attached(mod: Mod, e: ir.Entity):
    """What it always carries: lights, effects and fog."""
    from ..model.builder import RESERVED_FLAGS
    where, locators = f"entity {e.name!r}", {n for b in e.model.bones for n in b.locators}
    for a in e.attached:
        if a.at not in locators:
            yield Issue("error", where, f"effects: {a.at!r} is not a locator", "add it with bone.locator(name, (x, y, z))")
        if a.effect in mod.effects and a.at in locators and not a.ground and (far := _loose(e, a.at)) > max(LOOSE, wide(mod.effects[a.effect])):
            yield Issue("warn", where, f"effects: what comes out of {a.at!r} comes out of nothing, {far:.1f} blocks beside the model", 'move the locator to the model; or, when it has to come out of the land there, fx.loop(..., on="ground")')
        if a.effect and a.effect not in mod.effects:
            yield Issue("error", where, f"effects: there is no effect {a.effect!r}", f"add it with mod.effect; there are: {', '.join(mod.effects) or 'none'}")
    for f in e.fogs:
        if ":" not in f.fog and f.fog not in mod.fogs:
            yield Issue("error", where, f"effects: there is no fog {f.fog!r}", f"add it with mod.fog; there are: {', '.join(mod.fogs) or 'none'}")
    lamps, most, level = sum(1 for a in e.attached if a.level or a.effect in mod.effects and mod.effects[a.effect].of(Glow)), e.model.detail.pick(1, 3, 6), e.model.detail.name.lower()
    if lamps > most:
        yield Issue("warn", where, f"it carries {lamps} lights; {level} does well with up to {most}", "leave some out on this level, or use level=0 for only the glow")
    shown = {a.effect for a in e.attached if not a.level} | {effect for w in e.ways() for c in w.model.clips.values() for _, _, effect, _ in c.effects}
    burns = any(x.light for name in shown if name in mod.effects for x in mod.effects[name].emitters)                                    # a fire is bright by itself
    if any(a.level for a in e.attached) and not burns and not any(w.model.glows(c) for w in e.ways() for b in w.model.bones for c in b.cubes):
        yield Issue("warn", where, "it lights up what is around it, but nothing of the model itself gives light: at night the lamp is dark",
                    "paint the part that shines with mat.glow(...), such as mat.glow(\"#ffcf7a\")")
    for flag in ir.flags(e):
        if flag in RESERVED_FLAGS:
            yield Issue("error", where, f"the flag name {flag!r} is taken: Bedrock gets the clips under it", f'use another name, such as "is_{flag}"')


def walking_speed(attribute: float) -> float:
    """Blocks per second over flat ground of a creature that strolls with this `speed`: vanilla squares it."""
    return 43.0 * attribute * attribute


def _walk(where: str, e: ir.Entity):
    """The feet can only stand still when the clip keeps up with the creature."""
    clip = e.model.clips.get(e.moves.get("walk", ""))
    if clip is None or not clip.speed or not any(b.type in ("mcforall:wander", "mcforall:hunt") for b in e.behavior if hasattr(b, "type")):
        return
    real = walking_speed(e.speed)
    if real > clip.speed * FASTEST:
        yield Issue("warn", f"{where}, clip {clip.name!r}",
                    f"its feet slide: speed={e.speed:g} walks {real:.1f} blocks per second, and the clip is made for {clip.speed:g} and plays at most {FASTEST:g} times faster",
                    f"make the clip for about {real:.1f} blocks per second, or lower the speed of the entity to {(clip.speed * 1.5 / 43) ** 0.5:.2f}", about=("slide", clip.name))
    else:
        yield from _patter(where, e, real)


PATTER = 1.8                     # so many times the steps of a real animal of that size and speed, and the legs flicker
CHASE = 1.7                      # times its walking speed when it hunts (Fight.java, WALK)


def going(e: ir.Entity) -> dict:
    """How fast it goes over the ground, in blocks per second, for everything that it does on foot."""
    real, out = walking_speed(e.speed), {}
    for b in e.behavior:
        kind = getattr(b, "type", None)
        if kind == "mcforall:wander" and b.params["fly"] < 1:
            out["strolling"] = real * b.params["speed"]
        elif kind == "mcforall:hunt" and any(getattr(x, "type", None) in ATTACKS for x in e.behavior):
            out["hunting"] = real * CHASE
        elif kind == "mcforall:flee":
            out["fleeing"] = max(out.get("fleeing", 0), real * b.params["speed"])
    return out


def _patter(where: str, e: ir.Entity, real: float):
    """Legs that take many more steps than those of an animal of that size at that speed."""
    m, (walk, fast) = e.model, (e.model.clips.get(e.moves.get(k, "")) for k in ("walk", "run"))
    parent, feet = {b.name: b.parent for b in m.bones}, [b for b in m.bones if b.foot]
    if not 2 <= len(feet) <= 4 or {"mcforall:fly", "mcforall:body"} & {getattr(b, "type", None) for b in e.behavior}:
        return                                           # insects do patter
    lines = [_above(parent, b.name) for b in feet]
    hips = [[n for n in line if sum(n in other for other in lines) == 1][-1] for line in lines]
    tall = max(m.bone(h).pivot[1] for h in hips) / 16
    if tall <= 0.05:
        return
    for what, speed in going(e).items():
        runs = fast and fast.speed and speed > (walk.speed * fast.speed) ** 0.5
        clip = fast if runs else walk
        many, usual = min(FASTEST, speed / clip.speed) / clip.length, 1 / max(QUICKEST, _natural(tall, speed))
        if many > PATTER * usual:
            pace = f'm.clip("{"run" if runs else "walk"}", **gait.pace(legs, {"" if not runs else chr(34) + "run" + chr(34) + ", "}speed={speed:.1f}))'
            yield Issue("warn", f"{where}, clip {clip.name!r}", f"its legs patter when it is {what}: at {speed:.1f} blocks per second they go around {many:.1f} times per second, and those of an animal of its size {usual:.1f} times",
                        pace if what == "strolling" or runs else f"give it a clip for running, which it then plays by itself: {pace.replace('walk', 'run').replace('legs, ', 'legs, ' + chr(34) + 'run' + chr(34) + ', ')} with gait.run",
                        about=("patter", clip.name))
            return


OPEN = 0.35                                                # of its span: a folded wing keeps a tenth, or a sixth with skin, and one that is half closed a half


def _span(m: ir.Model, wing: list, clip: "ir.Clip | None", t: float) -> float:
    """How far a wing sticks out sideways from its shoulder, in pixels."""
    at, bones = bone_matrices(m, clip, t), [b for b in m.bones if b.name in wing and b.cubes]
    side = (at[wing[0]] @ np.array([*next(b for b in m.bones if b.name == wing[0]).pivot, 1.0]))[0]
    points = [at[b.name] @ np.array([*(o + s * k for o, s, k in zip(c.origin, c.size, corner)), 1.0]) for b in bones for c in b.cubes for corner in np.ndindex(2, 2, 2)]
    return max((abs(p[0] - side) for p in points), default=0.0)


def _spread(where: str, e: ir.Entity):
    """What walks on the ground keeps its wings against its body."""
    for how in ("walk", "idle"):
        clip = e.model.clips.get(e.moves.get(how, ""))
        if clip is None or clip.name in (e.moves.get("fly"), e.moves.get("glide"), e.moves.get("hover")) or "walk" not in e.moves:
            continue
        for wing in e.model.wings[:1]:                     # the other one does the same
            wide, open_ = _span(e.model, wing, None, 0), [_span(e.model, wing, clip, clip.length * k / 4) for k in range(4)]
            if wide > 0 and (much := sum(open_) / 4 / wide) > OPEN:
                yield Issue("warn", f"{where}, clip {clip.name!r}", f"it {'walks' if how == 'walk' else 'stands'} with its wings spread: they stick out for {much:.0%} of their span",
                            "fold them against its body with wings.fold(clip, wings), and only open them for what they say: a threat, a stretch, taking off", about=("wings", clip.name))


def _ways(e: ir.Entity):
    """A creature, and what is only wrong with one of its variants."""
    seen = [{k: v for k, v in vars(m).items() if k not in ("_overlap", "chains")} for m in (w.model for w in e.ways())]
    yield from kept("entity", ({k: v for k, v in vars(e).items() if k not in ("model", "variants")}, [v.name for v in e.variants], seen), lambda: list(_each_way(e)))


def _each_way(e: ir.Entity):
    own = list(_entity(e))
    yield from own
    told = {(i.where, i.cause) for i in own}
    for v in e.variants:
        for i in _entity(replace(e, model=replace(v.model, clips=e.model.clips), variants=[])):
            if (i.where, i.cause) not in told:
                yield replace(i, where=i.where.replace(f"entity {e.name!r}", f"entity {e.name!r}, variant {v.name!r}", 1))


def _entity(e: ir.Entity):
    """What is wrong with one creature, without what a clip says to be so on purpose."""
    clips, names = e.model.clips, {b.name for b in e.model.bones}
    for i in _found(e):
        if i.about:
            what, clip, *bone = i.about
            if clips[clip].means(what, bone):
                continue
            i = replace(i, fix=f"{i.fix}; when it is meant to be so: clip.on_purpose({', '.join(map(repr, (what, *bone)))})")
        yield i
    lights = {b.light for v in e.ways() for b in v.model.bones if b.light}
    for c in clips.values():
        for light in c.lights:
            if light != ir.FADE and light not in lights:
                yield Issue("warn", f"entity {e.name!r}, clip {c.name!r}, light({light!r})", "no bone has this light, so nothing changes",
                            f"use one of: {', '.join(sorted(lights))}" if lights else f"give it to a bone with something that glows: model.bone(..., light={light!r})", never=True)
        for what, bones in c.meant.items():
            if lost := [b for b in bones if b != "*" and not fnmatch.filter(names, b)]:
                yield Issue("error", f"entity {e.name!r}, clip {c.name!r}, on_purpose({what!r})", f"there is no bone {lost[0]!r}", f"use one of: {', '.join(sorted(names))}")


def _found(e: ir.Entity):
    where, m = f"entity {e.name!r}", e.model
    room = MAX_FLAGS - bool(e.variants) - e.sized()
    if len(ir.flags(e)) > room:
        yield Issue("error", where, f"it has {len(ir.flags(e))} flags; Bedrock has room for {room}", "let bones share a flag")
    yield from _walk(where, e)
    yield from _spread(where, e)
    if not (0 < e.width <= 32 and 0 < e.height <= 32):
        yield Issue("error", where, f"hitbox {e.width} x {e.height} blocks is not possible", "use sizes between 0 and 32 blocks")
    if e.health is not None and not 0 < e.health <= 1024:
        yield Issue("error", where, f"health {e.health} is not possible", "use 1 to 1024 (20 is a player)")
    if e.health is None and not e.scenery and (e.drops or e.xp or e.on_death and not any(getattr(b, "type", None) == "mcforall:body" for b in e.behavior)):
        yield Issue("warn", where, "nothing can break this thing, so its drops, xp and on_death never come", "give it health=..., such as 6, or say alive=True when it is a creature", never=True)
    if e.default_clip is not None and e.default_clip not in m.clips:
        yield Issue("error", where, f"default clip {e.default_clip!r} does not exist", f"use one of: {', '.join(m.clips) or 'no clips yet'}")
    locators = {n for b in m.bones for n in b.locators}
    for seat in e.seats:
        if seat not in locators:
            yield Issue("error", where, f"seat {seat!r} is not a locator", "add it with bone.locator(name, (x, y, z))")
    if wrong := [(b.name, x) for b in m.bones if (x := _aside(b)) * (("left" in b.name) - ("right" in b.name)) < -1]:
        name, x = wrong[0]
        side = "right" if "left" in name else "left"
        yield Issue("warn", where, f"bone {name!r} is on its {side} side, at x={x:g}" + (f" (and {len(wrong) - 1} more)" if wrong[1:] else ""),
                    "the model looks to -Z, so its own left is +X: call it right, or put it on the other side")
    surface = Surface(m)
    yield from _budget(where, m, surface)
    for a, b, face, clip in flicker(m, surface):
        da, db = describe_box(m, a), describe_box(m, b)
        place = f"box {da} of bone {a[0]!r} and box {db} of bone {b[0]!r}" if a[0] != b[0] else \
            f"boxes {da} and {db} of bone {a[0]!r}"
        yield Issue("warn", where + (f", clip {clip!r}" if clip else ""), f"{place} share a plane ({face} side) and will flicker",
                    "move one a little, or give it inflate=0.02")
    yield from _overlaps(where, e)
    yield from kept("hangs", (where, shape(m), [(b.foot, b.touches) for b in m.bones], e.look and e.look.bones), lambda: list(_hangs(where, e)))
    for what, fix in m.told:
        yield Issue("warn", f"{where}, its file", what, fix)
    here, base = mark(shape(m), [b.foot for b in m.bones]), m.clips.get(e.default_clip)
    wet = {e.moves.get("swim"), e.moves.get("float")} - {v for k, v in e.moves.items() if k not in ("swim", "float")}      # there is no ground below these
    blows = [b for b in e.behavior if isinstance(b, Behavior) and b.type in ATTACKS]
    wet |= {b.params["clip"] for b in blows if _place(b) == "air"} - {b.params["clip"] for b in blows if _place(b) != "air"}
    air = {e.moves.get(k) for k in ("fly", "hover", "glide", "narrow", "plunge")} - {v for k, v in e.moves.items() if k not in ("fly", "hover", "glide", "narrow", "plunge")} | wet - {e.moves.get("swim"), e.moves.get("float")}
    does = {b.params[k]: k for b in e.behavior if isinstance(b, Behavior) and b.type == "mcforall:fly" for k in ("takeoff", "land") if b.params.get(k)}
    jobs = [((here, where, _numbers(c), base and _numbers(base), c.name in wet, c.name in air, does.get(c.name)),
             lambda c=c: list(_one_clip(where, m, c, base, c.name in wet, c.name in air, does.get(c.name), surface))) for c in m.clips.values()]
    for found in kept_all("clip_check", jobs):
        yield from found


def _numbers(c: ir.Clip) -> dict:
    """All of a clip but what is heard, and what comes out of it."""
    return {k: v for k, v in vars(c).items() if k not in ("sounds", "effects")}


def _one_clip(where: str, m: ir.Model, c: ir.Clip, base: "ir.Clip | None", wet: bool, air: bool, does: "str | None", surface: Surface):
    yield from _clip(where, m, c)
    if air:
        yield from _legs_in_air(where, m, c)
    if not wet and not air and not any(b not in {x.name for x in m.bones} for b in c.tracks):
        yield from _feet(where, m, c, surface)
        for bone, t, deepest in sinks(c, base, surface, does):
            yield Issue("warn", f"{where}, clip {c.name!r}, bone {bone!r} at {t:.2f}s", f"it goes {-deepest:.1f} pixels into the ground",
                        "raise the body or bend the part up", size=-deepest, about=("ground", c.name, bone))


LIMP, TALL = 20.0, 10.0         # degrees from how it stands, and pixels: shorter legs hardly show in the air


def _legs_in_air(where: str, m: ir.Model, c: ir.Clip):
    """Legs that stand in the air as they do on the ground, or that hang there as of wood."""
    parent, feet = {b.name: b.parent for b in m.bones}, [b.name for b in m.bones if b.foot]
    pivots, index = {b.name: b.pivot for b in m.bones}, {b.name: i for i, b in enumerate(m.bones)}
    legs = []
    for foot in feet:
        leg = [foot]
        while (up := parent[leg[-1]]) and not any(up in _above(parent, o) for o in feet if o != foot) and len(leg) < 4 and pivots[up][1] > pivots[leg[-1]][1]:
            leg.append(up)
        if c.loop != "loop" and not any(b in c.tracks for b in leg):
            continue                                   # the clip of flying goes on under it, and has these legs
        if len(leg) > 1 and pivots[leg[-1]][1] - pivots[foot][1] >= TALL and parent[leg[-1]]:
            legs.append(leg)
    if not legs or c.length < 0.4:
        return
    poses = np.array(bone_poses(m, c, [float(t) for t in np.arange(0.0, c.length, max(0.1, c.length / 24))]))[:, :, :3, :3]
    rest = np.array(bone_poses(m, ir.Clip("", 1.0, "hold", {}), [0.0]))[0, :, :3, :3]
    turned = poses @ np.transpose(rest, (0, 2, 1))         # of every bone, against how it stands, in the world
    apart = lambda a: np.degrees(np.arccos(np.clip((np.trace(a, axis1=-2, axis2=-1) - 1) / 2, -1, 1)))
    stands, still = [], []
    for leg in legs:
        own, body = turned[:, [index[b] for b in leg]], turned[:, [index[parent[leg[-1]]]]]
        inside = np.transpose(body, (0, 1, 3, 2)) @ own
        if np.mean(np.minimum(apart(own).max(axis=1), apart(inside).max(axis=1)) < LIMP) > 0.6:
            stands.append(leg)
        elif apart(np.transpose(inside[:1], (0, 1, 3, 2)) @ inside).max() < 3:
            still.append(leg)
    for these, what in ((stands, "it stands in the air as on the ground"), (still, "its legs hang in the air as if they are made of wood")):
        if these:
            yield Issue("warn", f"{where}, clip {c.name!r}, bone {these[0][-1]!r}", what + (f" ({len(these)} legs)" if these[1:] else ""),
                        "let them hang from the body and swing after its wing beats: gait.fly(clip, legs), after the movement of the body",
                        about=("air", c.name, these[0][-1]))


def _hangs(where: str, e: ir.Entity):
    """A head or a leg that touches nothing of the body: a few pixels of air are easily overlooked in a picture. What floats on purpose says touches(...)."""
    m = e.model
    solids, names = Solids(m.bones), {b.name: b for b in m.bones}
    heads = {n for n, _ in e.look.bones} if e.look else {n for n in ("head",) if n in names}
    parts = {n: "head" for n in heads} | {b.name: "leg" for b in m.bones if b.foot}
    if not parts or not len(solids):
        return
    groups = solids.groups(1.0)
    told = set()
    for group in groups[1:]:
        own = {m.bones[solids.bone[k]].name for k in group}
        mine = sorted(n for n in own & set(parts))
        up, joined = names[mine[0]] if mine else None, False
        while up is not None:
            joined, up = joined or bool(up.touches), names.get(up.parent)
        if not mine or joined or parts[mine[0]] in told or not any(m.bones[solids.bone[k]].name not in own for k in groups[0]):
            continue
        told.add(parts[mine[0]])
        gap = next((g for g in (1.5, 2, 3, 4, 6, 8) if any(group[0] in o and groups[0][0] in o for o in solids.groups(g))), None)
        yield Issue("warn", f"{where}, bone {mine[0]!r}", f"the {parts[mine[0]]} hangs loose: " + (f"about {gap:g} pixels of air" if gap else "more than 8 pixels of air") + " between it and the rest",
                    f"let it begin inside the body, or put a neck or a joint between them; when it floats on purpose: {mine[0]}.touches(...) with the bone that it belongs to")


def _aside(b: ir.Bone) -> float:
    """How far a bone is from the middle, with what is on it."""
    xs = [b.pivot[0], *(c.origin[0] + c.size[0] / 2 for c in b.cubes)]
    return min(xs, key=abs) if min(xs) * max(xs) > 0 else 0.0


def _overlaps(where: str, e: ir.Entity):
    """Parts that go through each other in a clip, the worst first."""
    hits, parts = overlap.find(e), functools.cache(lambda: Clash(e.model))
    for h in hits[:overlap.SHOWN]:
        head = f" with the head turned ({h.look[0]:g}, {h.look[1]:g})" if h.look else ""
        more = [f"also {_some(h.also)}"] if h.also else []
        more += ["the other side too"] if h.both else []
        more += [f"also in {_some(h.clips)}"] if h.clips else []
        yield Issue("warn", f"{where}, clip {h.clip!r} at {h.time:.2f}s{head}",
                    (f"a plate of bone {h.bone!r} crosses one of {h.into!r}, over {h.area:g} pixels" if h.plates else
                     f"bone {h.bone!r} goes {h.depth:g} pixels into {h.into!r}, over {h.area:g} square pixels") + (f" ({'; '.join(more)})" if more else ""),
                    _way_out(e, h, parts) + f", or in this clip alone clip.on_purpose('overlap', {h.bone!r})", size=h.area * max(h.depth, 1))
    if len(hits) > overlap.SHOWN:
        yield Issue("warn", where, f"{len(hits) - overlap.SHOWN} more pairs of parts go through each other", "`mcfa preview --overlap` draws them all")


def _way_out(e: ir.Entity, h: "overlap.Hit", parts) -> str:
    """What to do about it, with a number when there is one. parts: a function that gives the Clash of the model."""
    if h.plates:
        return f"move or turn one of them so that they pass beside each other; when it is meant to be so: bone.touches({h.into!r})"
    share, on_purpose = overlap.free_share(e, h, parts()), f"; when it is meant to be so: bone.touches({h.into!r})"
    if h.look:
        clip = e.model.clips.get(h.clip)
        free = int(share * (clip.look if clip else 1) * 100) / 100
        return f"turn the head less: {free:.0%} of it stays free, so give this clip look={free:g}" + on_purpose
    m = e.model
    if any(m.bone(a).foot and m.bone(a).parent == b for a, b in ((h.bone, h.into), (h.into, h.bone))):
        return "let the foot point down less with gait.walk(clip, legs, toes=15), or make it lower behind its pivot" + on_purpose
    loose = next((n for n in (h.bone, h.into) if n[-1].isdigit() and not any(b.foot and _under({x.name: x.parent for x in m.bones}, b.name, n) for b in m.bones)), None)
    if _stands(m, m.clips.get(h.clip), (h.bone, h.into), h.time):
        if loose:
            return f"let {loose.rstrip('0123456789').rstrip('_')!r} give way: chains.keep_clear(clip, chain, [bones of the leg]), after its other movement" + on_purpose
        return ("a leg that stands cannot give way: put its hip further out, make the body or the top of the leg thinner there, "
                "lift the feet less (gait.walk(..., lift=2)), take shorter steps (fewer seconds in m.clip) or move the body less") + on_purpose
    first = f"turn it less far, about {share:.0%} of this turn stays free, or" if share >= 0.2 else "move it further out, or"
    return f"{first} let it give way with chains.keep_clear(clip, part, other)" + on_purpose


def _some(names: list[str], most: int = 3) -> str:
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def budget(m: ir.Model, surface: Surface | None = None) -> tuple[int, int, str]:
    """Guideline for this model: boxes, longest side of the texture, and what kind of creature it is."""
    points = (surface or Surface(m)).points().reshape(-1, 3)
    # A creature over four blocks fills more of the screen and may use twice as much. Of one over sixteen there is mostly one at a time, and boxes that fit a small one look coarse on it
    size = np.ptp(points, axis=0).max() / 16 if len(points) else 0
    factor, kind = (4 if size > 24 else 3, "a giant") if size > 16 else (2, "a large creature") if size > 4 else (1, "a creature")
    return m.detail.cube_budget * factor, min(m.detail.texture_budget * factor, 2048), kind


def _budget(where: str, m: ir.Model, surface: Surface):
    boxes, limit, kind = budget(m, surface)
    level = m.detail.name.lower()
    if m.weight > boxes:
        yield Issue("warn", where, f"{m.weight} boxes is over the {level} budget of {boxes} for {kind}", "use fewer boxes on this level")
    h, w = m.texture.shape[:2]
    if w * h > limit * limit:
        yield Issue("warn", where, f"its texture is {w}x{h}; phones do well up to {limit}x{limit} for {kind} on {level}",
                    "lower the density of large parts, mirror left and right, or use share=...")


def _trembles(c: ir.Clip, keys) -> tuple[int, float]:
    """How often in a row a turn goes back on the next sample, and by how much at most."""
    times = np.arange(0.0, c.length + 1e-6, 0.05)
    steps = np.diff(np.array([sample(keys, float(t)) for t in times]), axis=0)
    most = 0, 0.0
    for d in steps.T:
        back = (d[1:] * d[:-1] < 0) & (np.minimum(np.abs(d[1:]), np.abs(d[:-1])) > SHAKE)
        run = 0
        for i, b in enumerate(back):
            run = run + 1 if b else 0
            most = max(most, (run, float(np.abs(d[max(0, i + 1 - run):i + 2]).max())))
    return most


def _reach(where: str, c: ir.Clip):
    """Feet and hands that could not come where they should, left and right in one line."""
    done = set()
    for bone, (miss, t) in c.short.items():
        twin = swap_side(bone)
        if miss < (FAR if bone not in c.fits else 0.3) or bone in done:
            continue
        done |= {bone, twin}
        yield Issue("warn", f"{where}, clip {c.name!r}, bone {bone!r} at {t:.2f}s",
                    f"it stays {miss:.1f} pixels away from its place{' (the other side too)' if twin != bone and c.short.get(twin, (0,))[0] >= FAR else ''}: "
                    "the bones above it are too short for that, or cannot bend so far", _nearer(c, bone), size=miss, about=("reach", c.name, bone))


def _stands(m: ir.Model, clip, names, time: float) -> bool:
    """Whether one of these bones carries a foot that walks, or that is on the ground at this moment."""
    parent = {b.name: b.parent for b in m.bones}
    for foot in (b for b in m.bones if b.foot) if clip else ():
        above, name = set(), foot.name
        while name:
            above.add(name)
            name = parent[name]
        carries = [n for n in names if n in above and sum(_under(parent, b.name, n) for b in m.bones if b.foot) == 1]
        if carries and (clip.speed or abs((bone_matrices(m, clip, time)[foot.name] @ (*foot.pivot, 1.0))[1] - foot.pivot[1]) < 1.5):
            return True
    return False


def _under(parent: dict, name, top) -> bool:
    while name and name != top:
        name = parent[name]
    return name == top


def _above(parent: dict, name) -> list:
    """A bone and what carries it."""
    out = []
    while name:
        out.append(name)
        name = parent.get(name)
    return out


def _nearer(c: ir.Clip, bone: str = "") -> str:
    if (fits := c.fits.get(bone, 0)) > 0.1:
        slower = f"walk at speed={np.floor(10 * c.speed * fits / c.length) / 10:.1f}"      # legs that take steps faster than twice a second only flicker
        return "its steps are too long for its legs: " + (slower if fits < 0.45 else f"make the clip {np.floor(fits * 20) / 20:.2f} seconds long, or {slower}")
    return ("take smaller steps, with a lower speed or a shorter clip, or let the body stand lower with gait.body(..., lower=2)" if c.speed else
            "bring it less far: a smaller back and up in gait.tuck, a nearer point in arms.reach, or a body that moves less over planted feet. "
            "Legs that may leave the ground stay out of gait.stand")


def _clip(where: str, m: ir.Model, c: ir.Clip):
    names, parent = {b.name for b in m.bones}, {b.name: b.parent for b in m.bones}
    yield from _reach(where, c)
    steps = {n for b in m.bones if b.foot and c.speed for n in _above(parent, b.name)}       # legs that run turn faster than anything else
    stretched, told = set(), bool(c.fits)                     # the bones above a foot that does not reach its place
    for bone in c.short:
        while bone is not None:
            stretched.add(bone)
            bone = parent.get(bone)
    for bone, tracks in c.tracks.items():
        place = f"{where}, clip {c.name!r}, bone {bone!r}"
        if bone not in names:
            yield Issue("error", place, "this bone does not exist", f"use one of: {', '.join(sorted(names))}")
            continue
        for channel, keys in tracks.items():
            if channel == "rotation" and (shaken := _trembles(c, keys))[0] >= TIMES:
                yield Issue("warn", place, f"it trembles: it turns back on every sample, {shaken[0]} times in a row, by up to {shaken[1]:.0f} degrees",
                            "a movement that jumps between two answers does this: keep what it follows within reach, or give the bone keys of its own", size=shaken[1], about=("shake", c.name, bone))
                continue
            first, last = keys[0][1], keys[-1][1]
            if c.loop == "loop" and max(abs(a - b) for a, b in zip(first, last)) > (0.01 if channel == "scale" else 0.1):
                turns = channel == "rotation" and all(abs((a - b) % 360) < 0.1 or abs((a - b) % 360 - 360) < 0.1 for a, b in zip(first, last))
                if not turns:
                    yield Issue("warn", place, f"the {channel} jumps when the loop starts over ({_fmt(last)} to {_fmt(first)})",
                                "end with the same value as the start", size=max(abs(a - b) for a, b in zip(first, last)), about=("jump", c.name, bone))
            if channel == "scale" and any(v <= 0 for _, value in keys for v in value):
                yield Issue("warn", place, "the scale reaches 0 or less", "stay above 0.001")
            if channel == "rotation":
                for (t0, a), (t1, b) in zip(keys, keys[1:]):
                    blow = any(-0.01 <= at - t0 <= BLOW for at in c.marks.values())
                    if max(abs(p - q) for p, q in zip(a, b)) > MAX_TURN * (2 if blow or bone in steps else 1) * max(t1 - t0, 1e-6):
                        if bone in stretched:          # one cause for all bones of these legs
                            if not told:
                                yield Issue("warn", f"{place} at {t0:g}s", "it snaps straight, because its foot or hand is out of reach", _nearer(c), about=("snap", c.name, bone))
                            told = True
                        else:
                            yield Issue("warn", f"{place} at {t0:g}s", f"it snaps from {_fmt(a)} to {_fmt(b)}", "spread the turn over more time", size=max(abs(p - q) for p, q in zip(a, b)), about=("snap", c.name, bone))
                        break


def _feet(where: str, m: ir.Model, c: ir.Clip, surface: Surface):
    for bone, t, error, deepest in slips(c, surface):
        place = f"{where}, clip {c.name!r}, bone {bone!r}"
        if error > max(FOOT_SLIP, SLIP_SHARE * c.speed * 16) and bone not in c.fits:
            yield Issue("warn", f"{place} at {t:.2f}s", f"it slides {error:.0f} pixels per second over the ground",
                        f"move the planted foot back at the clip's own speed ({c.speed:g} blocks per second)", size=error, about=("slide", c.name, bone))
        if deepest < -1.0:
            yield Issue("warn", place, f"it goes {-deepest:.1f} pixels into the ground", "lift the foot or the body", size=-deepest, about=("ground", c.name, bone))


def _fmt(v) -> str:
    return "(" + ", ".join(f"{x:g}" for x in v) + ")"
