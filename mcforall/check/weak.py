"""What `mcfa review` says about everything that has no shape: items, effects, sounds, how something behaves and how hard a fight with it is.

None of it is wrong. A word here is something that is easy to forget, with a number where one can be worked out.
"""
import math

import numpy as np

from ..behavior import ATTACKS
from ..fx.effect import at
from ..fx.parts import Glow
from ..model import ir
from ..model.pose import on_base, Surface
from ..model.tones import space
from ..preview.blocks import _side
from ..project import Mod
from ..sound import loudness
from . import named
from .checks import going

HEARTS, IRON = 20.0, 15.0                              # points of a player, and the armor of a whole set of iron
# What players wear -> armor, toughness, the damage that its enchantments leave (Protection IV on all four), and how the game counts the damage of a creature on Easy, Normal and Hard
OUTFITS = {"without armor": (0.0, 0.0, 1.0), "in iron": (IRON, 0.0, 1.0), "in diamond": (20.0, 8.0, 1.0), "in netherite with Protection IV": (20.0, 12.0, 0.36)}
HARDER = 1.5                                           # Hard, of a creature
SWORD, SWINGS = 6.0, 1.6                               # damage and blows per second of an iron sword
HAND = SWORD * SWINGS
SPRINT = 5.6                                           # blocks per second of a player who runs
SOON, HARD = 0.25, 6.0                                 # seconds in which nobody reacts, and a blow for which that matters
SECOND = 2.0                                           # blows per second that count on one creature
BLOW = 0.5                                             # seconds after a blow in which another one does not count
WIDE = 1.0                                             # blocks beside the hitbox that are worth telling
LONG = 60.0                                            # seconds of a fight that is played here


def after_armor(damage: float, armor: float, tough: float = 0.0) -> float:
    """What is left of a blow, as the game works it out."""
    return damage * (1 - min(20.0, max(armor / 5, armor - 4 * damage / (tough + 8))) / 25)


def _used(mod: Mod) -> dict[str, set[str]]:
    """The names of effects, sounds and items that something in the mod uses."""
    out = {"effect": set(), "sound": set(), "item": set(), "often": set(), "status": set()}

    def deeds(behaviors):
        for b in (p for one in behaviors if hasattr(one, "params") for p in one.parts()):
            out["effect"] |= {str(b.params[k]).split(":")[-1] for k in b.effects if b.params.get(k)}
            out["sound"] |= {b.params[k] for k in b.sounds if b.params.get(k)}
            out["status"] |= {x[0].split(":")[-1] for x in b.params.get("inflict") or () if x[1]}
            if b.params.get("drop"):
                out["item"].add(b.params["drop"][0])
            if b.params.get("take"):
                out["item"].add(b.params["take"][0])
            if b.type == "mcforall:offer":
                out["item"].add(b.params["gives"])
    for e in mod.entities.values():
        deeds(e.behavior)
        out["effect"] |= {a.effect for a in e.attached if a.effect} | {e.on_death}
        out["item"] |= {d.item for d in e.drops}
        if e.voice:
            out["sound"] |= {e.voice.ambient, e.voice.hurt, e.voice.death, e.voice.step}
            out["often"] |= {e.voice.ambient, e.voice.hurt, e.voice.step}
        for c in e.model.clips.values():
            out["effect"] |= {x[2] for x in c.effects}
            out["sound"] |= {s[1] for s in c.sounds}
            out["often"] |= {s[1] for s in c.sounds if c.loop == "loop" or any(b.type in ATTACKS and c.name in b.clips for b in e.behavior if hasattr(b, "type"))}
    for it in mod.items.values():
        deeds(it.does)
    for b in mod.blocks.values():
        deeds(b.does)
        out["item"] |= {d.item for d in b.drops or ()} | {m.params["gives"] for m in b.makes} | ({b.name} if b.wild else set())
        out["item"] |= {d.params["become"].split(":")[-1] for d in b.does if d.params["become"]}
    deeds(mod.all_rules)
    for s in [*mod.statuses.values(), *mod.enchantments.values()]:
        deeds(s.does)
    for s in mod.structures.values():
        out["item"] |= {x.partition("[")[0].split(":")[-1] for _, p in s.every() for x in p.blocks.values()} & {*mod.blocks}
        out["item"] |= {d.item for _, p in s.every() for c in p.chests.values() for d in c.loot}
    out["item"] |= {it.leaves for it in mod.items.values() if it.leaves}
    out["item"] |= {d.item for f in mod.found for d in f.drops} | {o.params["gives"] for x in mod.stalls for o in x.offers}
    out["given"] = {n.removeprefix(f"{mod.id}:") for n in out["item"]}        # without a recipe
    out["item"] = out["given"] | out["item"] | {gives.removeprefix(f"{mod.id}:") for gives, _ in mod.recipes}
    for f in mod.fogs.values():
        out["effect"].add(f.mist)
    for x in mod.effects.values():
        out["sound"] |= {s[1] for s in x.sounds}
    return out


def _only_java(mod: Mod, name: str) -> list[str]:
    """What Bedrock players have no way to make, while others do."""
    ways = [r for _, gives, r in mod._made() if gives.removeprefix(f"{mod.id}:") == name]
    own = lambda n: n.removeprefix(f"{mod.id}:") in mod.items                                             # noqa: E731
    if not ways or name in _used(mod)["given"] or any(r.how not in ("cut", "smith") or r.how == "cut" and not own(r.what["0"]) for r in ways):
        return []
    return [f"Bedrock players cannot make it: their {'stonecutter' if ways[0].how == 'cut' else 'smithing table'} does not know the recipe. An item.recipe beside it is for them"]


def structure(mod: Mod, s: ir.Structure) -> list[str]:
    out, plans = [], [p for _, p in s.every()]
    if not s.wild:
        out.append("it never stands in the world by itself: wild=behavior.scatter([...], chunks=400) says where")
    if not any(p.chests or p.entities for p in plans):
        out.append("there is nothing to find in it: plan.chest(...) and plan.entity(...)")
    if max(len(set(p.blocks.values())) for p in plans) < 4:
        out.append("it is made of hardly any different blocks: worn(...) mixes in others, and stairs and slabs give a wall relief")
    return out


FLAT = 0.45                                            # of 516 blocks of the game, one in thirty has a patch that large


def one_tone(side: np.ndarray) -> float:
    """The share of a picture that its largest patch takes in which no texel differs visibly from the one beside it. It goes on over the edge, as blocks do."""
    at, left, best = space(side[..., :3]), {(y, x) for y, x in np.ndindex(side.shape[:2])}, 0
    (high, wide), total = side.shape[:2], len(left)
    while left:
        todo, many = [left.pop()], 0
        while todo:
            y, x = todo.pop()
            many += 1
            for near in ((y, (x + 1) % wide), ((y + 1) % high, x), (y, (x - 1) % wide), ((y - 1) % high, x)):
                if near in left and np.linalg.norm(at[near] - at[y, x]) < 0.012:
                    left.remove(near)
                    todo.append(near)
        best = max(best, many)
    return best / total


def block(mod: Mod, b: ir.Block) -> list[str]:
    out, m = [], b.looks[-1]
    if not mod.items[b.name].recipe and b.name not in _used(mod)["item"]:
        out.append("nobody can get it in a normal game: it has no recipe, no place in new land, and nothing gives it")
    out += _only_java(mod, b.name)
    side = _side(m) if all(b.full) else None
    if all(b.full) and m.texture[m.texture[..., 3] > 0][:, :3].astype(float).std(0).max() < 3:
        out.append("it is one flat color, which looks unfinished between blocks of the game: a material such as mat.stone() or mat.spots(...) gives it grain")
    elif side is not None and side.shape[:2] == (16, 16) and (flat := one_tone(side)) > FLAT:
        out.append(f"{flat:.0%} of its side is one patch of the same tone, and in most blocks of the game that is less than a tenth: it looks like a blob beside them. A material that varies its tones, or `mat.recolor`; see `mcfa docs textures`")
    if b.hardness == 0 and all(b.full):
        out.append("a whole block that breaks at one touch is easy to lose: stone has a hardness of 1.5")
    if b.level and b.drops == []:
        out.append("it asks for a good tool and then gives nothing")
    for p in (d.params for d in b.does):
        if not (p["effect"] or p["sound"] or p["become"] or p["drop"] or p["summon"] or p["run"]):
            out.append(f"on({p['event']!r}): nobody sees or hears that it does something; an effect and a sound tell")
        if p["event"] == "used" and p["drop"] and not (p["cooldown"] or p["use"] or p["become"]):
            out.append("on('used'): it gives things without end; cooldown=, use=\"consume\" or become= limits it")
    if b.makes and len(b.looks) == 1:
        out.append("nobody sees that it works: look=[at rest, at work], and light=[0, 12] for a fire")
    return out


def status(mod: Mod, s: ir.Status) -> list[str]:
    out = []
    if s.name not in _used(mod)["status"]:
        out.append(f"nothing gives it: inflict=({s.name!r}, 10) in item.on, block.on, rule.on, behavior.melee and others does")
    if not any(s.changes.values()) and not s.does:
        out.append("it does nothing: give it changes= or does=")
    if (s.picture[..., 3] > 127).mean() < 0.2:
        out.append("its picture is mostly empty; it is seen at 18 pixels")
    for p in (b.params for b in s.does):
        if p["event"] == "every" and p["damage"] and p["damage"] / p["every"] > 4:
            out.append(f"on('every'): {p['damage'] / p['every']:g} damage a second at level 1: a player is dead in {20 / (p['damage'] / p['every']):.0f} seconds; poison of the game does 0.8")
    return out


def enchantment(mod: Mod, e: ir.Enchantment) -> list[str]:
    out = [f"level {e.levels}: " + ", ".join(f"{k} {v * e.levels:+g}" for k, v in e.changes.items())] if any(e.changes.values()) else []
    if not e.found and not any(n.removeprefix(f"{mod.id}:") == e.name for it in mod.items.values() for n in it.enchanted):
        out.append("nobody can get it in a normal game: found=() and no item has it from the start")
    if not out and not e.does:
        out.append("it does nothing: give it changes= or does=")
    for p in (b.params for b in e.does):
        if p["event"] in ("hit", "struck") and p["chance"] * e.levels > 1:
            out.append(f"on({p['event']!r}): the chance goes with the level, and at level {e.levels} it is certain")
    return out


SLOT = 139                                             # how light a slot of the inventory is


def _picture(art: np.ndarray, there: np.ndarray, colors: np.ndarray, bright: np.ndarray) -> list[str]:
    """Where a picture of an item is out of tune with those of the game. Of its own 788 fewer than one in thirty gets any of these."""
    out, side, around = [], len(art), np.pad(there, 1)
    if np.abs(bright - SLOT).mean() < 27 and np.ptp(colors.mean(0)) < 40:
        out.append("it is about as light as a slot of the inventory, so it hardly stands out there: a darker outline, more light and shadow, or a stronger color")
    rim = there & ~(around[:-2, 1:-1] & around[2:, 1:-1] & around[1:-1, :-2] & around[1:-1, 2:])
    if rim.any() and (there & ~rim).any():
        light = art[..., :3] @ (0.299, 0.587, 0.114)
        if light[rim].mean() > light[there & ~rim].mean() * 1.02 and np.ptp(np.quantile(bright, (0.1, 0.9))) < 80:
            out.append("it has no darker edge, which items of the game have: shapes of `art` get one, and item.draw with edge=0.4")
    whole = np.pad(art.astype(int), ((1, 1), (1, 1), (0, 0)))
    same = [(whole[1:-1, 1:-1] == whole[1 + y:side + 1 + y, 1 + x:side + 1 + x]).all(-1) for y, x in ((-1, 0), (1, 0), (0, -1), (0, 1))]
    lone, many = 1 - np.any(same, axis=0)[there].mean(), len(np.unique(colors, axis=0))
    if lone > 0.7 and many > max(20, side):
        out.append(f"{many} colors, and {lone:.0%} of its pixels are unlike all four around them, so it looks like noise beside items of the game, which have about 10 in patches")
    rows, columns = np.nonzero(there)
    if (large := max(np.ptp(rows), np.ptp(columns)) + 1) < 0.62 * side:
        out.append(f"it is {large} of {side} pixels large, so it looks small in a slot: items of the game fill 13 to 16 of 16, in one direction at least")
    return out


def item(mod: Mod, it: ir.Item) -> list[str]:
    out, there = [], it.picture[..., 3] > 127
    deeds = [b.params for b in it.does]
    if not it.recipe and it.name not in _used(mod)["item"]:
        out.append("nobody can get it in a normal game: it has no recipe, and no creature drops it")
    out += _only_java(mod, it.name)
    if it.press and not it.press.guard and not {"pressed", "charged", "released"} & {p["event"] for p in deeds}:
        out.append('its button can be held, but nothing comes of it: item.on("released", ...), "charged" or "pressed", or guard= in item.press')
    if there.any():
        colors = it.picture[there][:, :3].astype(float)
        bright = colors @ (0.299, 0.587, 0.114)
        if len(np.unique(it.picture[there][:, :3] // 24, axis=0)) < 4:
            out.append("its picture has hardly any light and shadow: shapes of `art` have it by themselves, and so has item.draw without light=0")
        if not it.block:
            out += _picture(it.picture, there, colors, bright)
    if it.damage is not None:
        rate = it.damage * (it.swings or 4)
        out.append(f"as a weapon: {rate:.1f} damage per second, {rate / HAND:.1f} times an iron sword" + (", which nothing in the game comes near" if rate > 3 * HAND else ""))
    for p in deeds:
        what = f"on({p['event']!r})"
        if p["event"] != "held" and not (p["effect"] or p["ray"] or p["sound"] or p["throw"] or p["summon"]):
            out.append(f"{what}: nobody sees or hears that it does something; an effect and a sound tell")
        elif p["event"] == "used" and not p["sound"] and not _sounds(mod, p):
            out.append(f"{what}: it makes no sound")
        if p["event"] == "used" and (p["damage"] or p["throw"] or p["heal"] or p["summon"]) and not p["cooldown"] and not p["cost"] and not it.lasts:
            out.append(f"{what}: it costs nothing and has no wait, so whoever holds the button does it several times per second; cooldown=1, cost=1 or lasts= limits it")
        if p["damage"] and p["cooldown"]:
            rate = p["damage"] / p["cooldown"]
            out.append(f"{what}: {p['damage']:g} damage every {p['cooldown']:g} s, {rate / HAND:.1f} times an iron sword")
    return out


def _sounds(mod: Mod, p: dict) -> bool:
    return any(str(p[k]).split(":")[-1] in mod.effects and mod.effects[str(p[k]).split(":")[-1]].sounds for k in ("effect", "ray") if p[k])


def effect(mod: Mod, name: str) -> list[str]:
    x, out = mod.effects[name], []
    if x.emitters:
        out.append(f"{len(x.emitters)} kinds of particles, at most {x.most():.0f} at once, over after {x.over():.1f} s")
    if name not in mod.inner and name not in _used(mod)["effect"]:
        out.append("nothing in this mod plays it: only a command or Java can")
    loud = x.parts and any(p.kind in ("blast", "bolt", "rubble") for p in x.parts)
    if loud and not x.sounds and name not in mod.inner:            # what belongs to something else gets its sound there
        out.append("something this heavy makes no sound; sounds= or .sound(...) gives it one")
    if not x.emitters:
        return out
    if len(x.emitters) == 1 and not (x.emitters[0].trail or x.emitters[0].end) and not x.parts and x.emitters[0].burst > 1:
        out.append("it is made of one kind of particle; a second one that is slower, larger or fainter gives it depth")
    for e in x.emitters:
        fades = at(e.color, 1.0)[3] < 0.35 or at(e.size, 1.0) <= 0.6 * max(s for _, s in e.size)
        if not fades and e.film != -1 and not e.gone and not e.paths and e.life[1] >= 0.4 and max(s for _, s in e.size) >= 0.15:
            out.append(f"its {e.sprite if isinstance(e.sprite, str) else 'own sprite'} disappears at once at the end of its life; let the color fade, {{1: (color, 0)}}, or the size shrink")
        if len(e.color) == 1 and len(e.size) == 1 and e.life[1] > 0.5 and fades:
            out.append(f"its {e.sprite} keeps one color and size all its life")
    if any(e.light for e in x.emitters) and x.most() > 20 and not x.of(Glow):
        out.append("it shines but lights nothing around it: glow= does, which shows most at night")
    return out


def sound(mod: Mod, name: str) -> list[str]:
    s, used, out = mod.sounds[name], _used(mod), []
    seconds = [loudness.measure(v, cache=mod.cache("sounds")).duration for v in s.variants]
    out.append(f"{len(s.variants)} variant{'s' if len(s.variants) > 1 else ''} of {min(seconds):.2f}" + (f" to {max(seconds):.2f}" if len(seconds) > 1 else "") + f" s, heard up to {s.far or s.distance} blocks away")
    if name not in used["sound"] and name not in mod.inner_sounds:
        out.append("nothing in this mod plays it: only a command or Java can")
    if len(s.variants) == 1 and not s.vary and name in used["often"]:
        out.append("it is heard again and again, and is the same every time: give two or three variants, or vary=0.1")
    for e in mod.entities.values():
        if e.voice and e.voice.ambient == name and max(seconds) > e.voice.every / 2:
            out.append(f"entity {e.name!r} says it about every {e.voice.every:g} s, and it lasts {max(seconds):.1f} s")
        if e.voice and e.voice.step == name and max(seconds) > 0.6:
            out.append(f"as a step of entity {e.name!r} it is long, so one goes through the next")
    return out


def blows(e: ir.Entity, b) -> list[tuple[float, float]]:
    """(seconds after the start of its clip, damage) of every blow that one attack can give somebody who stands there and does nothing."""
    p, clip = b.params, e.model.clips.get(b.params["clip"])
    if clip is None:
        return []

    def through(start, end, every, damage):
        step = max(every, 1 / SECOND)
        return [(start + i * step, damage) for i in range(int((end - start) / step + 1e-6) + 1)]
    if b.type == "mcforall:melee":
        return [(clip.marks["hit"], p["damage"])] if "hit" in clip.marks else []
    if b.type == "mcforall:breath":
        return through(clip.marks.get(p["from"], 0.0), clip.marks.get(p["to"], clip.length), 0, p["damage"])
    out = []
    for s in (s.params for s in p.get("steps", ())):
        for m in s["marks"] if s["damage"] else ():
            if m in clip.marks:
                out += through(clip.marks[m], clip.marks.get(s["until"], clip.marks[m]), s["every"], s["damage"]) if s["every"] and s["until"] else [(clip.marks[m], s["damage"])]
    return sorted(out)


def _rest(e: ir.Entity) -> float:
    """Seconds between two attacks, about: what its fight() says, or what fits its size, as in Style.java."""
    given = next((b.params["rest"] for b in e.behavior if getattr(b, "type", None) == "mcforall:fight" and b.params["rest"]), None)
    return sum(given) / 2 if given else 0.5 + 0.7 * min(1.0, max(0.0, (e.width - 0.6) / 2))


def fight(mod: Mod, e: ir.Entity) -> "dict | None":
    """How a fight goes with a player who stands still: what it does with every attack, how long the player lasts, and how long it lasts itself."""
    attacks = [b for b in e.behavior if getattr(b, "type", None) in ATTACKS]
    if not attacks or not e.alive:
        return None
    rows = []
    for b in attacks:
        hits, clip = blows(e, b), e.model.clips.get(b.params["clip"])
        thrown = b.type == "mcforall:throw" or any(s.params["throw"] for s in b.params.get("steps", ()))
        rows.append({"clip": b.params["clip"], "damage": sum(d for _, d in hits), "hardest": max((d for _, d in hits), default=0.0), "warning": hits[0][0] if hits else None, "again": (clip.length if clip else 0) + b.params["cooldown"],
                     "throws": thrown, "when": b.params["when"]})

    rest = _rest(e)

    def lasts(armor, tough=0.0, left_over=1.0, harder=1.0):
        """What it did longest ago goes first, as it does about in the game, and it breathes in between; the player heals nothing."""
        left, now, ready, last, felt = HEARTS, 0.0, [0.0] * len(attacks), [-1.0] * len(attacks), -1.0
        while now < LONG:
            able = [i for i in range(len(attacks)) if ready[i] <= now + 1e-9]
            if not able:
                now = min(ready)
                continue
            i = min(able, key=lambda i: last[i])
            for t, damage in blows(e, attacks[i]):
                if now + t >= felt + BLOW - 1e-6:
                    left, felt = left - after_armor(damage * harder, armor, tough) * left_over, now + t
                    if left <= 0:
                        return felt
            clip, last[i] = e.model.clips.get(attacks[i].params["clip"]), now
            now += max(clip.length if clip else 0.0, 0.05)
            ready[i] = now + attacks[i].params["cooldown"]
            now += rest
        return None
    count = None if e.health is None else math.ceil(e.health / max(after_armor(SWORD, e.attributes.get("armor", 0), e.attributes.get("armor_toughness", 0)), 1e-6))
    outfits = {name: (lasts(*o), lasts(*o, harder=HARDER)) for name, o in OUTFITS.items()}
    return {"attacks": rows, "bare": outfits["without armor"][0], "iron": outfits["in iron"][0], "outfits": outfits, "blows": count, "seconds": None if count is None else round((count - 1) / SWINGS, 1)}


def room(e: ir.Entity) -> "str | None":
    """How much space every clip takes beside the hitbox, the most first. Walls and trees only know the hitbox."""
    surface, half, out, base = Surface(e.model), e.width / 2, [], e.model.clips.get(e.default_clip)
    for c in (on_base(c, base) for c in e.model.clips.values()):
        p = surface.path(c, np.linspace(0, c.length, 9)).reshape(-1, 3) / 16
        side, front, back = float(np.abs(p[:, 0]).max()) - half, -float(p[:, 2].min()) - half, float(p[:, 2].max()) - half
        if max(side, front, back) >= WIDE:
            out.append((max(side, front, back), f"{c.name} " + ", ".join(f"{max(0, v):.1f} {what}" for v, what in ((side, "to each side"), (front, "in front"), (back, "behind")) if v >= 0.5)))
    if not out:
        return None
    all_ = [text for _, text in sorted(out, reverse=True)]
    return f"blocks that it sticks out of its hitbox, which walls and trees do not know: {'; '.join(all_[:5])}" + (f"; and {len(all_) - 5} clips that take less" if len(all_) > 5 else "")


def commands(mod: Mod, kind: str, name: str) -> list[str]:
    """What it runs that the game itself does not have. Rules have no name: those are told together."""
    return [f"{where if kind == 'rule' else where.partition(', ')[2]}: the game has no command {word!r}, so this needs the mod that brings it" for where, word in named.foreign(mod) if where.startswith(f"{kind} {name!r}," if name else f"{kind} ")]


def behavior(mod: Mod, e: ir.Entity) -> list[str]:
    """How it lives and fights."""
    out, types = [], {getattr(b, "type", None) for b in e.behavior}
    events = [b.params["event"] for b in e.behavior if getattr(b, "type", None) == "mcforall:on"]
    if e.scenery:
        if not e.model.clips and not e.attached and not e.lively and not events:
            out.append("it never does anything: a slow clip, a light, or on(\"used\", ...) makes it part of the world")
        return out
    if not e.alive:
        return out
    if not e.voice:
        out.append("it has no voice, so it sounds like nothing when it is hurt or dies: voice=behavior.voice(...)")
    elif missing := [k for k in ("ambient", "hurt", "death") if not getattr(e.voice, k)]:
        out.append(f"its voice has no sound for {', '.join(missing)}")
    if (away := going(e).get("fleeing", 0)) > SPRINT and not {"mcforall:fly"} & types:
        out.append(f"it flees at {away:.1f} blocks per second and a player who sprints does {SPRINT}: nobody on foot catches or hits it; a lower speed in flee(), or of the entity")
    if wide := room(e):
        out.append(wide)
        if "mcforall:fly" in types and "narrow" not in e.moves:
            out.append("in the air it keeps its wings out of walls where it can; a looping clip narrow, with its wings against its body, is for where it cannot")
    if missing := [k for k in ("hurt", "death") if k not in e.model.clips]:
        out.append(f"it has no clip for {' and '.join(missing)}: a clip with that name plays by itself")
    if f := fight(mod, e):
        said = [f"{r['clip']} " + ("throws" if r["throws"] and not r["damage"] else f"{r['damage']:g} damage" + (f", {r['warning']:.2f} s after it begins" if r["warning"] is not None else ""))
                + f", again after {r['again']:.1f} s" for r in f["attacks"]]
        out.append("its attacks: " + "; ".join(said))
        if f["bare"] or f["iron"]:
            out.append("a player who stands still is dead after " + ", ".join(f"{s:.0f} s {what}" + (f" ({h:.0f} on Hard)" if h else "") for what, (s, h) in f["outfits"].items() if s))
        if strongest := [what for what, (s, _) in f["outfits"].items() if s is None]:
            out.append(f"who stands still {' or '.join(strongest)} is still there after a minute")
        if f["blows"]:
            out.append(f"it takes {f['blows']} blows of an iron sword, {f['seconds']:.0f} s without a miss")
        for r in f["attacks"]:
            if r["warning"] is not None and r["warning"] < SOON and r["hardest"] >= HARD:
                out.append(f"{r['clip']}: {r['hardest']:g} damage after {r['warning']:.2f} s cannot be seen coming; half a second of winding up gives a player a chance")
        if f["iron"] and f["iron"] < 4:
            out.append("in iron armor a player has less than four seconds; lower the damage, or give the attacks longer cooldowns")
        if f["seconds"] and f["seconds"] > 90 and "mcforall:boss" not in types:
            out.append("that is a long fight without behavior.boss(), which shows how it goes")
        if f["seconds"] is not None and f["seconds"] < 1.5 and f["iron"]:
            out.append("it is gone before most players have seen it fight")
        if e.health and e.health >= 100 and len(attacks := f["attacks"]) == 1:
            out.append(f"with {e.health:g} health it does the same all the time: a second attack, or on(\"low\", ...), changes the fight")
        if not e.drops and not e.xp:
            out.append("it leaves nothing: drops= and xp= are what a fight is for")
        elif not e.xp:
            out.append("it gives no experience: xp=5 is an ordinary monster")
        if "mcforall:hunt" not in types and "mcforall:tame" in types:
            out.append("without behavior.hunt() it only fights who its owner fights")
    elif not types & {"mcforall:flee", "mcforall:tame", "mcforall:ride"} and "hurt" not in events:
        out.append("it does not mind being hurt: flee(), hunt() with an attack, or on(\"hurt\", ...)")
    if not e.wild and not e.replaces and not any(who.removeprefix(f"{mod.id}:") == e.name for s in mod.structures.values() for _, p in s.every() for who, _, _ in p.entities) and not any(b.params.get("summon") in (e.name, f"{mod.id}:{e.name}") or b.params.get("become") in (e.name, f"{mod.id}:{e.name}")
                              for b in mod._deeds()):
        out.append("it never appears by itself: wild=behavior.wild([...]) says where it lives")
    return out
