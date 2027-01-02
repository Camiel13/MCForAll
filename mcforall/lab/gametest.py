"""Tries everything in a mod in the running lab, and reports what is wrong: `mcfa lab test`.

It knows nothing about the mod but its definition, so it holds for any mod: everything appears with the right size, plays its
clips, falls, flies, lands, dies and leaves nothing behind. How it looks is for somebody's eyes: see `mcfa lab film`.
"""
import math
import re
from concurrent.futures import ThreadPoolExecutor

from ..export.items import BASE, item_id
from ..export.java import condition, kind as kind_of
from ..fx import Rubble
from ..fx.parts import VIEWS, Force
from ..model import hull, ir
from ..project import Mod
from . import lab, trial

G, ME = lab.GROUND, "@e[tag=mcfa_test,limit=1]"
NEAR = f"x=0,y={G},z=0,distance=..40"                         # not what stands further away in the world by itself
STATUS = {"lights": r"lights (\d+)", "bodies": r"bodies (\d+)", "rubble": r"rubble (\d+)", "fog": r"fog zones (\d+)", "ambient": r"ambient effects (\d+)"}


def _status() -> dict[str, int]:
    text = trial.cmd("mcfa status")[0]
    return {k: int(re.search(p, text)[1]) for k, p in STATUS.items()}


SPEED = 2.0            # how many times as fast as usual the game runs meanwhile
PAUSE = 0.025          # between two looks at the same thing: a tick at that speed


def _rest(seconds: float) -> None:
    """Let the game go on for so long, in seconds of the game."""
    lab.sleep(seconds / SPEED)


def _there() -> bool:
    return trial.passed(f"execute if entity {ME}")


def _summon(kind: str, extra: str = "", at=(0.5, G, 0.5)):
    trial.cmd(f"mcfa remove {ME}", f"summon {kind} {at[0]:.1f} {at[1]} {at[2]:.1f} {{Tags:[\"mcfa_test\"]{extra}}}")


def _entity(t: trial.Trial, mod: Mod, e: ir.Entity):
    kind, types = f"{mod.id}:{e.name}", {b.type for b in e.behavior}
    body = "mcforall:body" in types
    t.section(f"{kind} ({'scenery' if e.scenery else 'body' if body else 'creature' if e.alive else 'thing'})")
    trial.clear()
    far = max(5.0, e.width * 2.5, e.height * 2.5)
    trial.cmd(f"gamemode spectator {lab.VIEWER}")
    trial.look(0.5 + far * 0.6, G + e.height + 1.5, 0.5 - far, (0.5, G + e.height / 2, 0.5), floor=False)
    wide, high, deep = e.solid or (1, 1, 1)
    middle = (0.5 if wide % 2 else 0.0, G, 0.5 if deep % 2 else 0.0)
    _summon(kind, "" if e.scenery or body else ",NoAI:1b", middle)
    seen = trial.until(lambda: trial.find_entity(kind), 8)
    if not t.check("players see it", bool(seen)):
        return
    lab.sleep(0.15)                                    # the game gives it its size in the tick after that
    seen = trial.find_entity(kind) or seen
    (least, largest), scale = e.sizes, seen["height"] / e.height
    t.check("with its own size", least - 0.01 <= scale <= largest + 0.01 and abs(seen["width"] - e.width * scale) < 0.01, f"{seen['width']:.2f} x {seen['height']:.2f}")
    if e.alive:
        has = [float(re.search(r"(-?[\d.]+)\D*$", x)[1]) for x in trial.cmd(*(f"attribute {ME} minecraft:{n} base get" for n in ("max_health", "movement_speed")))]
        t.check("with its own health and speed", max(abs(a - b) for a, b in zip(has, (e.health or 20, e.speed))) < 0.01, f"{has[0]:g} and {has[1]:g}, not {e.health or 20:g} and {e.speed:g}")
    names, wrong = list(e.model.clips), []
    for clip in names:
        before = (trial.find_entity(kind) or {}).get("sequence")
        trial.cmd(f"mcfa play {ME} {clip}")
        if not trial.until(lambda: (v := trial.find_entity(kind)) and (v["sequence"] != before or names.index(clip) in (v["base"], v["action"])), 3, 0.05):
            wrong.append(clip)
    if names:
        t.check(f"plays its {len(names)} clips", not wrong, f"not: {', '.join(wrong)}" if wrong else "")
    for flag in ir.flags(e):
        old = "true" in trial.cmd(f"mcfa flag {ME} {flag}")[0].lower()
        trial.cmd(f"mcfa flag {ME} {flag} {str(not old).lower()}")
        t.check(f"flag {flag} changes", ("true" in trial.cmd(f"mcfa flag {ME} {flag}")[0].lower()) != old)
    _item(t, kind, e)
    _reacts(t, mod, kind, e, middle)
    _collides(t, mod, kind, e)
    if e.scenery:
        _summon(kind, at=middle)
        _scenery(t, e, middle)
        if e.wild:
            _scattered(t, kind, e)
    elif body:
        _body(t, mod, kind, e)
        _thing(t, kind, e)
        if any(b.params.get("carries") for b in e.behavior):
            _carries(t, kind, e)
        _dies(t, mod, kind, e)
    else:
        _creature(t, kind, e, types) if e.alive else _thing(t, kind, e)
        if e.alive and {"walk", "run"} <= set(e.moves) and e.moves["walk"] != e.moves["run"]:
            if {"mcforall:mind", "mcforall:fly"} <= set(types):
                print("not checked: that it walks when it goes slowly and runs when it goes fast, for its mind decides, and that may fly", flush=True)
            else:
                _runs(t, kind, e)
        _attacks(t, mod, kind, e)
        _keeps_peace(t, kind, e)
        _toughens(t, kind, e)
        _might(t, kind, e)
        _counts(t, mod, kind, e)
        _plunges(t, kind, e)
        _wears(t, mod, kind, e)
        _dies(t, mod, kind, e)
        swim = next((b.params for b in e.behavior if b.type == "mcforall:swim"), None)
        if swim:
            _swims(t, kind, e, swim)
        depth = _pool(e) if swim and swim["land"] != "walk" else 0         # what cannot walk does the rest in the water as well
        _with_players(t, mod, kind, e)
        _together(t, mod, kind, e)
        _ways(t, mod, kind, e)
        _talks(t, mod, kind, e)
        if depth:
            _pool(e, away=True)


def _shines(t, mod: Mod):
    """Who was away and comes back sees the light of a creature again: the land comes with a light of its own, and that may not wipe out this one."""
    e = next((e for e in mod.entities.values() if any(a.level >= 8 and not a.when for a in e.attached)), None)
    if e is None:
        return
    kind, eye = f"{mod.id}:{e.name}", (0.5 + e.width / 2 + 1.5, G + max(e.height / 2, 0.5), 0.5)
    t.section(f"the light of {kind}")
    if not trial.sees("how bright it is around it"):
        return
    trial.clear()
    trial.cmd(f"gamemode spectator {lab.VIEWER}")
    _summon(kind, "" if e.scenery or any(b.type == "mcforall:body" for b in e.behavior) else ",NoAI:1b")
    lit = lambda: lab.client_view()["light"]
    trial.look(*eye, (0.5, eye[1], 0.5), floor=False)
    before = trial.until(lambda: lit() >= 4 and lit(), 6)
    if not t.check("lights up what is around it", before, lit()):
        return
    seen = []
    for i in range(3):
        trial.look(600 + 40 * i, G + 60, 0, (0, G, 0), floor=False)
        lab.sleep(1.5)
        trial.look(*eye, (0.5, eye[1], 0.5), floor=False)
        back = trial.until(lambda: lit() >= before - 1 or i and not _there(), 20) is not None          # noqa: B023
        if i and not _there():
            break                                  # it does not live so long
        seen.append(back)
    t.check("also for who was away and comes back", all(seen), seen)
    trial.clear()


def _flows(t, mod: Mod):
    """A picture between two ticks shows a moment between them, or everything moves at 20 pictures per second on any computer."""
    def stirs(c):                                                           # degrees or pixels that something goes back and forth: a snake may lie quite still
        return max((max(v[k] for _, v in keys) - min(v[k] for _, v in keys) for channels in c.tracks.values() for keys in channels.values() for k in range(3)), default=0)
    e = next((e for e in mod.entities.values() if e.alive and (c := e.model.clips.get(e.moves.get("idle"))) and c.loop == "loop" and stirs(c) > 1), None)
    if e is None or not trial.sees(f"that {e.name} moves in every picture"):
        return
    trial.clear()
    _summon(f"{mod.id}:{e.name}")
    if trial.until(_there, 3) is None:
        return
    x, y, z = trial.place(ME)
    trial.look(x, y + e.height, z - 4 - 2 * max(e.width, e.height), (x, y + e.height / 2, z), floor=False)
    rows = lab.frames(f"{mod.id}:{e.name}", 2.5)
    pairs = [(a, b) for a, b in zip(rows, rows[1:]) if a[0] == b[0] and b[1] + b[2] - a[1] - a[2] > 0.02]
    same = sum(a[7:] == b[7:] for a, b in pairs) / max(1, len(pairs))
    t.check(f"{e.name} moves in every picture, not only every tick", len(pairs) > 15 and same < 0.4, f"{len(pairs)} pictures, {same:.0%} the same as the one before")
    trial.clear()


def _item(t, kind, e):
    """Put one in the world as a player does: with its item, on the ground."""
    trial.cmd(f"mcfa remove {ME}", f"gamemode creative {lab.VIEWER}", f"clear {lab.VIEWER}", f"item replace entity {lab.VIEWER} weapon.mainhand with minecraft:air")
    trial.look(0.5, G + 1.62, -2.0, (0.5, G, 1.5), floor=False)
    trial.cmd(f"mcfa give {kind} {lab.VIEWER}")
    lab.sleep(0.3)
    trial.click(3)
    there = trial.until(lambda: trial.find_entity(kind), 3)
    t.check("its item puts one in the world", bool(there), f"{there['x']:.1f} {there['y']:.1f} {there['z']:.1f}" if there else "")
    trial.cmd(f"mcfa remove @e[type={kind}]", f"clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}")


OTHER = "@e[tag=mcfa_other,limit=1]"
lab.OLD_RULES.update(mob_drops="doMobLoot", natural_health_regeneration="naturalRegeneration", random_tick_speed="randomTickSpeed")


def _own(mod: Mod, name: str) -> bool:
    return name.partition(":")[2] in mod.items and name.startswith(f"{mod.id}:") or name in mod.items


def _hold(mod: Mod, name: "str | None", count: int = 1):
    """Put an item of the game or of this mod in the hand of the viewer, and nothing else."""
    if name and _own(mod, name):
        trial.cmd(f"clear {lab.VIEWER}", f"mcfa give {mod.id}:{name.partition(':')[2] or name} {lab.VIEWER} {count}")
    else:
        trial.cmd(f"clear {lab.VIEWER}", f"item replace entity {lab.VIEWER} weapon.mainhand with {name or 'minecraft:air'} {count if name else 1}")


def _hand(test: str) -> bool:
    return trial.passed(f"execute if items entity {lab.VIEWER} weapon.mainhand *[{test}]")


def _use_item(t, mod: Mod, it):
    """An item of the mod with a real player: does it do what it says, does it cost what it should, and can it be made?"""
    me, name = f"{mod.id}:{it.name}", f'custom_data~{{mcforall_item:"{mod.id}:{it.name}"}}'
    t.section(f"{me} (item)")
    trial.clear()
    trial.cmd(f"gamemode survival {lab.VIEWER}", f"effect clear {lab.VIEWER}", "time set noon", "gamerule mob_drops false",
              "gamerule natural_health_regeneration false")       # only the item may heal
    _hold(mod, me, it.stack)
    if not t.check("a player gets it", trial.until(lambda: _hand(name), 3) is not None):
        return
    if it.enchanted:
        from ..export.enchantments import enchantment_id
        for n, level in it.enchanted.items():
            t.check(f"  with {n} {level}", _enchanted(lab.VIEWER, "weapon.mainhand", f'enchantments:"{enchantment_id(mod, n)}",levels:{level}'))
    elif it.enchants:
        trial.cmd(*(f'item modify entity {lab.VIEWER} weapon.mainhand {{"{key}":"minecraft:enchant_with_levels","levels":30,"options":"#minecraft:in_enchanting_table"}}' for key in ("function", "type")))          # its name differs per version
        t.check("an enchanting table works on it", trial.until(lambda: _enchanted(lab.VIEWER, "weapon.mainhand"), 2) is not None)
        _hold(mod, me, it.stack)
    for i, b in enumerate(it.does):
        p = b.params
        if p["chance"] < 1 or p["event"] in ("worn", "struck"):
            continue
        trial.clear()
        aim, far = p["to"] == "aim" and p["event"] != "blocked" or p["event"] == "hit" or p["against"] == "creature", 2.5 if p["event"] == "hit" else 4.5
        trial.cmd("kill @e[type=item]", f"effect clear {lab.VIEWER}", f"summon minecraft:cow 0.5 {G} {far - 1.5:.1f} {{Tags:[\"mcfa_other\"],Rotation:[180f,0f]}}",
                  f"attribute {OTHER} minecraft:movement_speed base set 0", f"attribute {OTHER} minecraft:max_health base set 200", f"data merge entity {OTHER} {{Health:100f}}",
                  f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true")
        target = OTHER if aim or p["radius"] else lab.VIEWER
        trial.look(0.5, G + 1.62, -1.0, (0.5, G, 1.0) if p["against"] == "block" else (0.5, G + (0.7 if aim else 1.6 if p["event"] == "blocked" else 12), far - 1.5), floor=False)
        _hold(mod, me, it.stack)
        if p["take"]:
            trial.cmd(f"item replace entity {lab.VIEWER} hotbar.7 with {_thing_of(mod, p['take'][0])} {p['take'][1]}")
        _rest(max(0.4, p["cooldown"] if any(x.params["event"] == p["event"] for x in it.does[:i]) else 0))
        if p["heal"]:
            trial.cmd(f"damage {target} 8 minecraft:generic")
            lab.sleep(0.6)
        _allow(mod, p)
        for name, seconds, _ in p["inflict"]:
            if not seconds:
                trial.cmd(f"mcfa inflict {target} {mod.id}:{name.split(':')[-1]} 60" if name.split(":")[-1] in mod.statuses else f"effect give {target} {name} 60")
        said = _outcomes(mod, p, target)
        key, seen = "shift" if p["sneak"] else None, set()
        if p["event"] == "used":
            trial.press(0.05, key=key) if key else trial.click(3)
        elif p["event"] in ("pressed", "charged", "released"):
            trial.press(it.press.full + 0.4 if p["event"] != "pressed" else p["after"] + 0.3, key=key, during=lambda: _look(said, seen))
        elif p["event"] == "landed":
            throws = next((x.params for x in it.does if x.params["throw"]), None)
            if throws is None:                             # an arrow, for a bow of the game
                _hold(mod, "minecraft:bow", 1)
                trial.cmd(f"item replace entity {lab.VIEWER} hotbar.7 with {_thing_of(mod, it.name)} 4")
                _rest(0.5)
            if throws and throws["take"]:
                trial.cmd(f"item replace entity {lab.VIEWER} hotbar.7 with {_thing_of(mod, throws['take'][0])} {throws['take'][1]}")
            trial.press(1.3, key=None) if throws is None or throws["event"] == "released" else trial.click(3)
        elif p["event"] == "blocked":
            lab.wake()
            _strike(it.press.full, key)
        elif p["event"] == "hit":
            trial.click(1)
        elif p["event"] == "eaten":
            trial.cmd(f"effect give {lab.VIEWER} minecraft:hunger 2 200 true")
            _rest(1.5)
            trial.press(2.2)
        _watch(t, said, 4 + (p["every"] if p["event"] == "held" else 0), f"on {p['event']}: ", seen)
        if p["take"]:
            t.check(f"  uses up {p['take'][0]}", not _has(mod, p["take"][0]))
        cost = p["cost"] if p["cost"] is not None else int(it.lasts > 0)
        if cost and p["event"] == "used":
            t.check(f"  costs {cost}", trial.until(lambda: _hand(f"damage~{{damage:{{min:{cost}}}}}") if it.lasts > cost else not _hand(f"count={it.stack}"), 2) is not None)
    if it.food:
        trial.cmd(f"effect give {lab.VIEWER} minecraft:hunger 3 200 true")
        _rest(2.5)
        _hold(mod, me, it.stack)
        lab.sleep(0.4)
        trial.press(2.2)
        t.check("can be drunk" if it.drink else "can be eaten", trial.until(lambda: not _hand(f"count={it.stack}"), 2) is not None)
        if it.leaves:
            t.check(f"  leaves {it.leaves}", trial.until(lambda: _has(mod, it.leaves), 2) is not None)
    if it.press and it.press.guard:
        _pressed(t, mod, it, me)
    if it.wear:
        _wear(t, mod, it, name)
    for r in it.recipe:
        _made(t, mod, it.name, r)
    trial.clear()
    trial.cmd("kill @e[type=item]", f"clear {lab.VIEWER}", f"effect clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}", "gamerule mob_drops true", "gamerule natural_health_regeneration true")


def _strike(seconds: float, key: "str | None" = None, amount: float = 4) -> None:
    """The cow in front of the player hurts them while they hold the button."""
    with ThreadPoolExecutor(1) as other:
        holds = other.submit(trial.press, max(seconds, 1.2), 3, key)
        lab.sleep(0.7)
        trial.cmd(f"damage {lab.VIEWER} {amount} minecraft:mob_attack by {OTHER}")
        holds.result()


def _pressed(t, mod: Mod, it, me: str):
    """What its guard says about blows is so, from the front and from behind."""
    trial.clear()
    trial.cmd(f"summon minecraft:cow 0.5 {G} 3 {{Tags:[\"mcfa_other\"],NoAI:1b,Rotation:[180f,0f]}}", f"effect clear {lab.VIEWER}")
    for front in (True, False):
        trial.look(0.5, G + 1.62, -1.0, (0.5, G + 1.6, 3 if front else -5), floor=False)
        trial.cmd(f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true")
        _hold(mod, me, it.stack)
        _rest(1.3)
        before = trial.number(lab.VIEWER, "Health")
        _strike(0.6)
        lost, wants = before - trial.number(lab.VIEWER, "Health"), 4 * (1 - it.press.guard) if front else 4
        t.check(f"holds back {it.press.guard:.0%} of a blow" if front else "  and nothing from behind", abs(lost - wants) < 0.2, f"4 became {lost:g}")


def _wear(t, mod: Mod, it, name: str):
    """A player puts it on with a click, it protects, and it does what it says while it is worn and when somebody strikes."""
    w, slot = it.wear, f"armor.{it.wear.slot}"
    trial.clear()
    trial.look(0.5, G + 1.62, -1.0, (0.5, G + 12, 3), floor=False)
    before = [trial.attribute(lab.VIEWER, a) for a in ("armor", "movement_speed")]
    trial.cmd(f"summon minecraft:cow 0.5 {G} 3 {{Tags:[\"mcfa_other\"],Rotation:[180f,0f]}}", f"attribute {OTHER} minecraft:movement_speed base set 0", f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true")
    _hold(mod, it.name)
    lab.sleep(0.4)
    if any(b.params["event"] == "used" for b in it.does):          # a click does something else
        trial.cmd(f"item replace entity {lab.VIEWER} {slot} from entity {lab.VIEWER} weapon.mainhand")
    else:
        trial.click(3)
    if not t.check(f"worn on the {w.slot}", trial.until(lambda: trial.passed(f"execute if items entity {lab.VIEWER} {slot} *[{name}]"), 3) is not None):
        return
    for i, (kind, more) in enumerate((("armor", w.armor), ("movement_speed", w.speed))):
        if more:
            t.check(f"  {kind} changes", trial.until(lambda: (trial.attribute(lab.VIEWER, kind) - before[i]) * more > 0, 2) is not None)
    for b in it.does:
        p = b.params
        if p["event"] not in ("worn", "struck") or p["chance"] < 1:
            continue
        if p["heal"]:
            trial.cmd(f"damage {lab.VIEWER} 6 minecraft:generic")
            lab.sleep(0.6)
        _allow(mod, p)
        said = _outcomes(mod, p, OTHER if p["to"] == "aim" or p["radius"] else lab.VIEWER)
        if p["event"] == "struck":
            trial.cmd(f"damage {lab.VIEWER} 1 minecraft:mob_attack by {OTHER}")
        _watch(t, said, 4 + (p["every"] if p["event"] == "worn" else 0), f"on {p['event']}: ")


def _wears(t, mod: Mod, kind: str, e):
    """A creature that wears things: a player puts it on and takes it off again."""
    for p in (b.params for b in e.behavior if b.type == "mcforall:wears"):
        trial.clear()
        _summon(kind)
        trial.until(_there, 3)
        trial.cmd(f"gamemode survival {lab.VIEWER}", f"attribute {ME} minecraft:movement_speed base set 0")
        before = trial.attribute(ME, "armor")
        _hold(mod, p["item"][0])
        at = trial.place(ME)
        trial.look(at[0], G + 1.62, at[2] - e.width / 2 - 1.6, (at[0], G + e.height * 0.6, at[2]), floor=False)
        lab.sleep(0.5)
        trial.click(3)
        on = trial.until(lambda: "true" in trial.cmd(f"mcfa flag {ME} {p['flag']}")[0].lower(), 3) is not None
        t.check(f"wears {p['item'][0]}", on and (not p["armor"] or trial.attribute(ME, "armor") > before), "" if on else "the click did nothing")
    trial.cmd(f"clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}")
    trial.clear()


def _ready(p: dict) -> None:
    """Bring a creature whose mind rests into the air or on the ground, as this attack asks."""
    asked = (p["when"] or "").split("&")
    if "is.flying" in asked:
        trial.cmd(f"mcfa fly {ME} up")
        trial.until(lambda: (at := trial.place(ME)) and at[1] > G + 3, 6)
    elif "!is.flying" in asked:
        trial.cmd(f"mcfa fly {ME} down")
    _meet("&".join(x for x in asked if not x.endswith("is.flying")) or None)


def _told(clip: str) -> list[float]:
    """Let it do this attack on the cow. Returns where it was then."""
    at = []

    def goes():
        at[:] = trial.place(ME)
        return "changed" in trial.cmd(f"mcfa attack {ME} {clip} {OTHER}")[0]
    trial.until(goes, 12, 0.25)
    return at


def _attacks(t, mod: Mod, kind: str, e):
    """The attacks that the mod put together itself, on a cow that stands still: does each begin, and does everything happen that its steps say?"""
    mine = [b.params for b in e.behavior if b.type == "mcforall:attack"]
    if mine and not any(b.type == "mcforall:hunt" for b in e.behavior):
        print("not checked: its attacks, because nothing starts them without behavior.hunt()", flush=True)
        return
    minds = any(b.type == "mcforall:mind" for b in e.behavior)
    for p in mine:
        trial.clear()
        clip, (near, far) = p["clip"], p["range"]
        runs = minds and any(s.params["dash"] for s in p["steps"])          # it does not come closer by itself first
        away = e.width / 2 + near + min(4.0, (far - near) * (0.2 if runs else 0.6))
        there = next((s.params["ahead"] for s in p["steps"] if s.params.get("ahead", 0) > 0 and not s.params["aside"] and s.params["to"] == "self"), None)
        if there and near <= there <= far:                                  # the blow comes down at a place, so somebody has to stand there
            away = there
        trial.cmd(f"summon minecraft:cow 0.5 {G} {0.5 + away:.1f} {{Tags:[\"mcfa_other\"],Rotation:[180f,0f]}}", f"attribute {OTHER} minecraft:movement_speed base set 0",
                  f"attribute {OTHER} minecraft:max_health base set 400", f"data merge entity {OTHER} {{Health:300f}}")
        _summon(kind)
        if minds:                                                           # it fights when it wants to: here it gets no say in it, from the start, as who was just hit feels nothing for half a second
            trial.cmd(f"mcfa mind {ME} false")
        trial.until(_there, 3)
        index = list(e.model.clips).index(clip)
        if minds:
            _ready(p)
            if any(s.params["heal"] for s in p["steps"]):                   # who is whole cannot get better
                trial.cmd(f"damage {ME} 1")
        else:
            _meet(p["when"])
            lab.sleep(0.5)                                                 # the game forgets a blow in the first tick of its life
            trial.cmd(f"damage {ME} 1 minecraft:mob_attack by {OTHER}")
        climbs = any(s.params.get("climb") for s in p["steps"])
        high = []                                                           # how high it was, from before the attack on: a climb is over in less than a second
        said, start, late = {}, [], {}
        for s in (s.params for s in p["steps"]):                            # before it begins: a blow can land sooner than this can ask how the cow was
            if s.get("aside") or s["to"] == "self" and s.get("ahead", 0) < -1:     # nobody stands there, beside it or behind it
                s = s | {"damage": 0, "burn": 0, "inflict": [], "push": 0, "lift": 0}
            for to, test in _outcomes(mod, s | {"heal": s["heal"] and not s["radius"]}, ME if s["to"] == "self" and not s["radius"] else OTHER, ME).items():
                said.setdefault(f"{s['marks'][0]}: {to}", test)
            if s["leap"]:
                said[f"{s['marks'][0]}: leaps"] = lambda: trial.place(ME)[1] > G + 0.25
                said[f"{s['until']}: lands there"] = lambda up=f"{s['marks'][0]}: leaps": up not in late and (q := trial.place(ME))[1] < floor and math.dist(q[::2], trial.place(OTHER)[::2]) < e.width + 1.5
            if s.get("climb"):
                said[f"{s['marks'][0]}: {'climbs' if s['climb'] > 0 else 'sinks'}"] = lambda up=s["climb"], high=high: max((y - high[0]) / up for y in high) > 0.4 or up < 0 and min(high) < min(high[0] - 0.4, G + 1)          # down as far as the ground lets it
            if s["dash"]:
                said[f"{s['marks'][0]}: dashes"] = lambda: math.dist(trial.place(ME), start) > 1
            if s["flag"]:
                said[f"{s['marks'][0]}: flag {s['flag']}"] = lambda s=s: ("true" in trial.cmd(f"mcfa flag {ME} {s['flag'].lstrip('!')}")[0].lower()) != s["flag"].startswith("!")
            if s.get("hold"):
                said[f"{s['marks'][0]}: holds it"] = _held
            if s["teleport"]:
                said[f"{s['marks'][0]}: teleport"] = lambda: math.dist(trial.place(ME), start) > 0.7
        if minds:
            start = _told(clip)

        def begins():
            if climbs:
                high.append(trial.place(ME)[1])
                del high[:-3]
            return (v := trial.find_entity(kind)) and v["action"] == index

        if trial.until(begins, 40, 0.05) is None:                           # it chooses for itself, and may well do all its others first
            t.check(f"attack {clip} begins", False, f"{away:.1f} blocks away")
            continue
        start = start or trial.place(ME)
        floor = G + (2.0 if start[1] > G + 1 else 0.1)                      # who dives out of the air comes to its enemy, and stays in the air
        throws = [s.params for s in p["steps"] if s.params["throw"]]
        thrown = 0
        end, late = lab.now() + e.model.clips[clip].length + 3, dict(said)
        while late and lab.now() < end:
            left = {}
            for what, test in late.items():
                if climbs:
                    high.append(trial.place(ME)[1])
                if not test():
                    left[what] = test
            late = left
            thrown = max([thrown, *(trial.count_entities(kind_of(mod, s["throw"])) for s in throws)])
            lab.sleep(PAUSE * bool(late))
        t.check(f"attack {clip}: {', '.join(said) or 'begins'}", not late, f"not: {', '.join(late)}" if late else "")
        if throws:
            t.check(f"attack {clip}: throws no more than it should", thrown <= (most := sum(s["count"] for s in throws)), f"{thrown} of {most}")
    trial.clear()


def _held() -> bool:
    return "following entity data" in trial.cmd(f"execute as {ME} on passengers if entity @s[tag=mcfa_other] run data get entity @s Pos")[0]


def _keeps_peace(t, kind: str, e):
    """Who it has peace with does not get angry when it hits them, and does not hurt it."""
    who = next((n for b in e.behavior if b.type == "mcforall:peace" for n in b.params["with"] if "#" not in n and n not in ("monsters", "animals", "any") and n.split(":")[0] in (n, "minecraft")), None)
    if not who:
        return
    trial.clear()
    trial.cmd(f"summon {who if ':' in who else 'minecraft:' + who} 2.5 {G} {1 + e.width:.1f} {{Tags:[\"mcfa_other\"],PersistenceRequired:1b}}")
    _summon(kind)
    if not trial.until(lambda: _there() and trial.passed(f"execute if entity {OTHER}"), 3):
        t.check(f"{who} is there to have peace with", False)
        return
    if not trial.passed(f"execute if entity {OTHER} if data entity {OTHER} Health"):                     # a thing fights nobody
        return
    if any(b.type == "mcforall:mind" for b in e.behavior):
        trial.cmd(f"mcfa mind {ME} false")
    _rest(0.6)
    trial.cmd(f"damage {OTHER} 1 minecraft:mob_attack by {ME}")
    health = trial.number(ME, "Health")
    angry = trial.until(lambda: trial.passed(f"execute as {OTHER} on target if entity @s[tag=mcfa_test]"), 1.5 / SPEED)
    trial.cmd(f"damage {ME} 2 minecraft:mob_attack by {OTHER}")
    t.check(f"has peace with {who}", not angry and trial.number(ME, "Health") >= health, "it fights back" if angry else "")
    trial.clear()


def _toughens(t, kind: str, e):
    """The first blows of somebody count in full, those after them for as much as it says, and after a moment of rest it begins anew."""
    p = next((b.params for b in e.behavior if b.type == "mcforall:toughen"), None)
    if not p or p["when"] or p["within"] < 0.8:                              # faster than the game counts blows of one creature
        return
    trial.clear()
    trial.cmd(f"summon minecraft:cow 0.5 {G} {4 + e.width:.1f} {{Tags:[\"mcfa_other\"],NoAI:1b}}")
    _summon(kind)
    trial.until(_there, 3)
    trial.cmd(f"attribute {ME} minecraft:max_health base set 1000", f"data merge entity {ME} {{Health:900f}}", *([f"mcfa mind {ME} false"] if any(b.type == "mcforall:mind" for b in e.behavior) else []))
    _rest(0.6)

    def blow() -> float:
        before = trial.number(ME, "Health")
        trial.cmd(f"damage {ME} 5 minecraft:mob_attack by {OTHER}")
        lost = before - trial.number(ME, "Health")
        _rest(0.55)
        return lost
    lost = [blow() for _ in range(p["after"] + 1)]
    _rest(p["within"] + 0.3)
    again = blow()
    full = lost[0]
    t.check(f"after {p['after']} blows in a row they count for {p['to']}", full > 0 and all(abs(v - full) < 0.05 * full for v in lost[:-1]) and abs(lost[-1] / full - p["to"]) < 0.05 and abs(again - full) < 0.05 * full,
            f"{[round(v, 2) for v in lost]}, after a rest {again:.2f}")
    trial.clear()


def _might(t, kind: str, e):
    """Its blows go through armor as far as it says, and none of them kills a player who is unhurt."""
    p = next((b.params for b in e.behavior if b.type == "mcforall:might"), None)
    if not p:
        return
    v = lab.VIEWER
    trial.clear()
    trial.cmd("difficulty normal", f"gamemode survival {v}", f"clear {v}", f"effect clear {v}", f"tp {v} 0.5 {G} -5", "gamerule natural_health_regeneration false")
    _summon(kind, ",NoAI:1b")
    trial.until(_there, 3)
    trial.cmd(*([f"mcfa mind {ME} false"] if any(b.type == "mcforall:mind" for b in e.behavior) else []))

    def blow(points: float, soon: bool = False) -> float:
        for _ in range(5):
            trial.cmd(f"effect give {v} minecraft:instant_health 1 6 true")
            _rest(0.7 if soon else 0.7 + p.get("within", 0))
            before = trial.number(v, "Health")
            if soon or before > 19.9:
                break                              # else it did something of its own meanwhile, such as a thing that bursts, and right after that nothing hurts them
        trial.cmd(f"damage {v} {points} minecraft:mob_attack by {ME}")
        return before - trial.number(v, "Health")
    bare = blow(10)
    trial.cmd(*(f"item replace entity {v} armor.{slot} with minecraft:diamond_{thing}" for slot, thing in (("head", "helmet"), ("chest", "chestplate"), ("legs", "leggings"), ("feet", "boots"))))
    worn, stopped = blow(10), 10 * (20 - 10 / 4) / 25                              # what 20 points of armor and 8 of toughness stop of 10
    t.check(f"armor stops {1 - p['pierce']:.0%} of what it would", abs(bare - min(10, 20 * (p["most"] or 1))) < 0.1 and abs(worn - min(10 - stopped * (1 - p["pierce"]), 20 * (p["most"] or 1))) < 0.3, f"{bare:.1f} without and {worn:.1f} with it")
    trial.cmd(f"clear {v}")
    if p["most"]:
        t.check(f"no blow takes more than {p['most']:.0%} of somebody", abs(blow(500) - 20 * p["most"]) < 0.1 or p["most"] == 1, trial.number(v, "Health"))
        if p.get("within", 0) > 1.5:
            t.check(f"nor all of them in {p['within']:g} seconds", blow(500, soon=True) < 0.1, trial.number(v, "Health"))
        if p["most"] < 1:
            _rest(5)                                                               # so long a fall belongs to a blow
            blow(500)
            _rest(0.7)
            trial.cmd(f"damage {v} 500 minecraft:fall")
            t.check("nor the fall after it", trial.number(v, "Health") > 0, trial.number(v, "Health"))
    trial.cmd(f"effect give {v} minecraft:instant_health 1 6 true", f"gamemode spectator {v}")
    trial.clear()


def _counts(t, mod: Mod, kind: str, e):
    """Its numbers follow what stands around it, and its bars say them."""
    from ..export.java import params
    v = lab.VIEWER
    counts = [p for b in e.behavior if b.type == "mcforall:count" and (p := params(mod, b))["on"][0][0] != "#" and p["on"][0] != "players"]
    bars = [params(mod, b) for b in e.behavior if b.type == "mcforall:bar"]
    if not counts and not bars:
        return
    trial.clear()
    trial.cmd(f"gamemode spectator {v}", f"tp {v} 0.5 {G + 2} -8 0 10")
    _summon(kind, ",NoAI:1b")
    trial.until(_there, 3)
    for p in counts:
        trial.cmd(*trial.meet(ME, p["when"]))
        now = lambda: _count(p["number"])          # noqa: E731, B023
        before = trial.until(lambda: (n := now()) >= 0 and (n + 1), 2) - 1
        trial.cmd(*(f"summon {p['on'][0]} {x} {G + 1} {2.5 + e.width:.1f} {{Tags:[\"mcfa_other\"],NoAI:1b,NoGravity:1b}}" for x in (-1.5, 1.5)))
        more = trial.until(lambda: now() == before + 2, 3)
        trial.cmd("kill @e[tag=mcfa_other,limit=1]")
        t.check(f"counts {p['on'][0]} as {p['number']}", bool(more) and trial.until(lambda: now() == before + 1, 3) is not None, now())
        trial.cmd("kill @e[tag=mcfa_other]")
    for p in bars:
        text = trial.plain(p["text"])
        trial.cmd(*trial.meet(ME, p["when"]))
        seen = lambda: [name for name, _ in lab.client_view()["words"]["bars"] if text in name]          # noqa: E731, B023
        there = trial.until(seen, 4) is not None
        t.check(f"its bar: {text or p['value']}", there and "{" not in "".join(seen()), seen())
        trial.cmd(f"kill {ME}")
        t.check("and it goes away with it", trial.until(lambda: not seen(), 4) is not None, seen())
        _summon(kind, ",NoAI:1b")
        trial.until(_there, 3)
    trial.clear()


def _plunges(t, kind: str, e):
    """It dies high up: first it comes down, and only there its last clip begins."""
    if "plunge" not in e.moves or not e.death_clip or not any(b.type == "mcforall:fly" for b in e.behavior):
        return
    trial.clear()
    trial.cmd(f"gamemode spectator {lab.VIEWER}", f"tp {lab.VIEWER} 0.5 {G + 6} -18 0 0")
    trial.cmd(f"summon {kind} 0.5 {G + 16} 0.5 {{Tags:[\"mcfa_test\"]}}")
    trial.until(_there, 3)
    trial.cmd(f"mcfa mind {ME} false", f"mcfa fly {ME} up")
    _rest(1.5)                                                                     # until it flies: before that it falls
    trial.cmd(f"tp {ME} 0.5 {G + 16} 0.5")
    clips, seen = list(e.model.clips), []
    arrives = lambda: (v := trial.find_entity(kind)) and abs(v["y"] - trial.place(ME)[1]) < 1          # noqa: E731: a client that is behind would see the end only
    _rest(0.4)
    trial.until(arrives, 5)
    high = trial.place(ME)[1]
    trial.cmd(f"kill {ME}")

    def look():
        v = trial.find_entity(kind, alive_only=False)                              # as a player sees it: no selector finds what is dying
        if v:
            seen.append((clips[v["action"]] if v["action"] >= 0 else clips[v["base"]], v["y"] - G))
        return seen and seen[-1][0].startswith(e.death_clip)
    began = trial.until(look, 14, 0.05)
    t.check("comes down when it dies in the air", high > G + 5 and any(c == e.moves["plunge"] for c, _ in seen), f"from {high - G:.1f} blocks, {seen[:3]}")
    high = seen[-1][1] if began else 0
    lies = trial.until(lambda: look() and seen[-1][1] < 1.2, 2)                  # what a player sees comes some ticks after where it is, and it falls more than a block in a tick
    t.check("and its last clip begins on the ground", began and high < 4 and lies, [round(high, 1), seen[-1:]])
    trial.clear()
    half = max(1, round(e.width / 2))                                             # over a pillar that is too small to lie on
    pillar = f"fill {-half} {G} {-half} {half} {G + 9} {half} minecraft:"
    trial.cmd(pillar + "obsidian", f"summon {kind} 0.5 {G + 20} 0.5 {{Tags:[\"mcfa_test\"]}}")
    trial.until(_there, 3)
    trial.cmd(f"mcfa mind {ME} false", f"mcfa fly {ME} up")
    _rest(1.5)
    trial.cmd(f"tp {ME} 0.5 {G + 16} 0.5")
    _rest(0.4)
    trial.until(arrives, 5)
    seen.clear()
    trial.cmd(f"kill {ME}")
    began = trial.until(look, 14, 0.05)
    lies = trial.until(lambda: look() and seen[-1][1] < 1.2, 2)
    t.check("and does not stay lying on a pillar", began and lies, [seen[-1:]])
    trial.cmd(pillar + "air")
    trial.clear()
    _rest(1)
    trial.cmd(f"summon {kind} 0.5 {G + 12} 0.5 {{Tags:[\"mcfa_test\"],NoAI:1b}}")
    trial.until(_there, 3)
    _rest(0.5)
    trial.cmd(f"kill {ME}")
    t.check("and dies where it is when it cannot move", trial.until(lambda: (v := trial.find_entity(kind, alive_only=False)) and v["action"] >= 0 and clips[v["action"]].startswith(e.death_clip), 5), trial.find_entity(kind, alive_only=False))
    trial.clear()


def _earned(mod: Mod, name: str) -> bool:
    from ..export.java import advancement_id
    return trial.passed(f"execute if entity @a[name={lab.VIEWER},advancements={{{advancement_id(mod, name)}=true}}]")


ITSELF = "mcforall:itself"


def _suffers(mod: Mod, who: str, name: str) -> bool:
    """Whether somebody has a status effect, of the mod or of the game."""
    from ..export.java import status_id
    name = status_id(mod, name)
    if name.split(":")[-1] in mod.statuses:
        return f"{name} " in trial.cmd(f"mcfa inflict {who}")[0]
    return trial.passed(f'execute if entity {who[:-1] if who[0] == "@" else f"@a[name={who}"},nbt={{active_effects:[{{id:"{name}"}}]}}]')


def _own_status(t, mod: Mod, s):
    """A status effect: a player gets it and sees it, it changes them and does what it says, and it goes away in every way that it should."""
    from ..export.java import status_id
    from ..status import CHANGES
    me = status_id(mod, s.name)
    give, stop = f"mcfa inflict {lab.VIEWER} {me} 60", f"mcfa inflict {lab.VIEWER} {me} 0"
    t.section(f"{me} (status effect)")
    trial.clear()
    trial.cmd(f"gamemode survival {lab.VIEWER}", f"clear {lab.VIEWER}", f"effect clear {lab.VIEWER}", "time set noon", "gamerule natural_health_regeneration false",
              *(f"mcfa inflict {lab.VIEWER} {status_id(mod, n)} 0" for n in mod.statuses))
    trial.look(0.5, G + 1.62, -1.0, (0.5, G + 0.7, 3), floor=False)
    names = {k: CHANGES[k][0][0] for k, v in s.changes.items() if v}
    before = {k: trial.attribute(lab.VIEWER, a) for k, a in names.items()}
    trial.cmd(give)
    t.check("a player gets it", _suffers(mod, lab.VIEWER, me))
    t.check("  and sees it", trial.until(lambda: f"{me} 1" in lab.client_view()["statuses"], 4) is not None, str(lab.client_view()["statuses"]))
    for k, a in names.items():
        now = trial.attribute(lab.VIEWER, a)
        t.check(f"  {k} changes", (now - before[k]) * s.changes[k] > 0, f"{before[k]:g} became {now:g}")
    trial.cmd(stop, *(f"mcfa inflict {lab.VIEWER} {status_id(mod, n)} 0" for n in mod.statuses), f"effect clear {lab.VIEWER}")           # its end may give another
    for k, a in names.items():
        t.check(f"  and {k} is as it was", abs(trial.attribute(lab.VIEWER, a) - before[k]) < 1e-4)
    for b in s.does:
        p = b.params
        if p["chance"] < 1:
            continue
        trial.clear()
        trial.cmd(stop, "kill @e[type=item]", f"effect clear {lab.VIEWER}", f"summon minecraft:cow 0.5 {G} 2 {{Tags:[\"mcfa_other\"],Rotation:[180f,0f]}}", f"attribute {OTHER} minecraft:movement_speed base set 0",
                  f"attribute {OTHER} minecraft:max_health base set 200", f"data merge entity {OTHER} {{Health:100f}}", f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true")
        trial.look(0.5, G + 1.62, -1.0, (0.5, G + 0.7, 2), floor=False)
        _rest(0.6)
        target = OTHER if p["to"] == "aim" or p["radius"] else lab.VIEWER
        if p["heal"]:
            trial.cmd(f"damage {target} 8 minecraft:generic")
            lab.sleep(0.6)
        for name, seconds, _ in p["inflict"]:
            if not seconds:
                trial.cmd(f"mcfa inflict {target} {status_id(mod, name)} 60" if name.split(":")[-1] in mod.statuses else f"effect give {target} {name} 60")
        _allow(mod, p)
        if p["event"] not in ("start", "every"):
            trial.cmd(give)
        said = _outcomes(mod, p, target)
        if p["event"] in ("start", "every"):
            trial.cmd(give)
        elif p["event"] == "end":
            trial.cmd(stop)
        elif p["event"] == "hit":
            trial.cmd(f"damage {OTHER} 1 minecraft:player_attack by {lab.VIEWER}")
        else:
            trial.cmd(f"damage {lab.VIEWER} 1 minecraft:mob_attack by {OTHER}")
        _watch(t, said, 4 + (p["every"] if p["event"] == "every" else 0), f"on {p['event']}: ")
    trial.cmd(stop, f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true", f"mcfa inflict {lab.VIEWER} {me} 1")
    t.check("goes away in time", trial.until(lambda: not _suffers(mod, lab.VIEWER, me), 3) is not None)
    trial.cmd(give, f"effect clear {lab.VIEWER}")
    t.check("milk takes it away" if s.milk else "milk does not take it away", _suffers(mod, lab.VIEWER, me) != s.milk)
    trial.cmd(stop)
    trial.clear()
    trial.cmd(f"effect clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}", "gamerule natural_health_regeneration true")


PLACED = {"mainhand": "weapon.mainhand", "head": "armor.head", "chest": "armor.chest", "legs": "armor.legs", "feet": "armor.feet", "armor": "armor.chest", "any": "weapon.mainhand"}


def _enchanted(who: str, slot: str, test: str = "") -> bool:
    return trial.passed(f"execute if items entity {who} {slot} *[enchantments~[{{{test}}}]]")


def _enchantment(t, mod: Mod, e):
    """An enchantment: it goes on what it says at its highest level, changes who holds or wears that, and does what it says."""
    from ..project import FITS
    from ..status import CHANGES
    me, on = f"{mod.id}:{e.name}", next((n for n in e.fits if n in FITS), None) or next((n for n in e.fits if n[0] != "#"), None)
    t.section(f"{me} (enchantment)")
    if on is None:                                         # only tags
        return t.check("the game knows it", "nknown" not in trial.cmd(f"enchant {lab.VIEWER} {me}")[0])
    thing, slot = (FITS[on][2], PLACED[FITS[on][1]]) if on in FITS else (on, next((f"armor.{it.wear.slot}" for it in mod.items.values() if it.name == on.split(":")[-1] and it.wear), "weapon.mainhand"))
    trial.clear()
    trial.cmd(f"gamemode survival {lab.VIEWER}", f"effect clear {lab.VIEWER}", "time set noon", "gamerule natural_health_regeneration false")
    trial.look(0.5, G + 1.62, -1.0, (0.5, G + 0.7, 1.5), floor=False)
    names = {k: CHANGES[k][0][0] for k, v in e.changes.items() if v}
    _hold(mod, thing)
    if slot != "weapon.mainhand":
        trial.cmd(f"item replace entity {lab.VIEWER} {slot} from entity {lab.VIEWER} weapon.mainhand")
    _rest(0.5)
    before = {k: trial.attribute(lab.VIEWER, a) for k, a in names.items()}
    _hold(mod, thing)
    trial.cmd(f"enchant {lab.VIEWER} {me} {e.levels}")
    if not t.check(f"goes on {thing} at level {e.levels}", trial.until(lambda: _enchanted(lab.VIEWER, "weapon.mainhand", f'enchantments:"{me}",levels:{e.levels}'), 2) is not None):
        return
    if slot != "weapon.mainhand":
        trial.cmd(f"item replace entity {lab.VIEWER} {slot} from entity {lab.VIEWER} weapon.mainhand", f"item replace entity {lab.VIEWER} weapon.mainhand with minecraft:air")
    _rest(0.5)
    for k, a in names.items():
        now = trial.attribute(lab.VIEWER, a)
        t.check(f"  {k} changes", (now - before[k]) * e.changes[k] > 0, f"{before[k]:g} became {now:g}")
    for b in e.does:
        p = b.params
        if p["chance"] * e.levels < 1 or p["event"] == "landed" and thing not in ("bow", "trident"):
            continue
        trial.cmd("kill @e[tag=mcfa_other]", f"effect clear {lab.VIEWER}", f"summon minecraft:cow 0.5 {G} 1.5 {{Tags:[\"mcfa_other\"],Rotation:[180f,0f]}}", f"attribute {OTHER} minecraft:movement_speed base set 0",
                  f"attribute {OTHER} minecraft:max_health base set 200", f"data merge entity {OTHER} {{Health:100f}}", f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true")
        target = OTHER if p["to"] == "aim" or p["radius"] else lab.VIEWER
        _rest(1)
        if p["heal"]:
            trial.cmd(f"damage {target} 8 minecraft:generic")
            lab.sleep(0.6)
        _allow(mod, p)
        for name, seconds, _ in p["inflict"]:
            if not seconds:
                trial.cmd(f"mcfa inflict {target} {mod.id}:{name.split(':')[-1]} 60" if name.split(":")[-1] in mod.statuses else f"effect give {target} {name} 60")
        said = _outcomes(mod, p, target)
        if p["event"] == "hit":
            trial.click(1)
        elif p["event"] == "struck":
            trial.cmd(f"damage {lab.VIEWER} 1 minecraft:mob_attack by {OTHER}")
        elif p["event"] == "landed":
            trial.cmd(f"item replace entity {lab.VIEWER} hotbar.7 with minecraft:arrow 4")
            trial.press(1.3)
        _watch(t, said, 4 + (p["every"] if p["event"] in ("held", "worn") else 0), f"on {p['event']}: ")
    trial.clear()
    trial.cmd("kill @e[type=item]", f"clear {lab.VIEWER}", f"effect clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}", "gamerule natural_health_regeneration true")


def _look(said: dict, seen: set) -> bool:
    """Look once at everything that was not seen yet. Whether all of it has been seen."""
    seen |= {what for what, test in said.items() if what not in seen and test()}
    return len(seen) == len(said)


def _watch(t, said: dict, seconds: float, before: str = "", seen: "set | None" = None) -> None:
    """Check that all of this happens. They are watched together: a fire of one second is over before a slow blow has been seen. seen: what was there already."""
    seen = set() if seen is None else seen
    trial.until(lambda: _look(said, seen), seconds, 0.05)
    for what in said:
        t.check(f"{before}{what}", what in seen)


def _outcomes(mod: Mod, p: dict, who: str, doer: str = lab.VIEWER) -> dict:
    """What has to be true a moment later, for everything that an item or an attack does and that the server can tell."""
    if p.get("earn"):
        from ..export.java import advancement_id
        trial.cmd(f"advancement revoke {lab.VIEWER} only {advancement_id(mod, p['earn'])}")
    health, at = trial.number(who, "Health"), trial.place(who)
    start = trial.place(doer)
    from ..export.java import whole
    more, now = {whole(mod, n): v for n, v in (p.get("add") or {}).items()}, {whole(mod, n): v for n, v in (p.get("set") or {}).items()}
    was = {n: _score(n) for n in more}
    text = trial.plain(p.get("say") or "")

    said = lab.client_view()["words"]["said"]

    def heard() -> bool:
        words = lab.client_view()["words"]
        new = words["said"] - said
        return new > 0 and any(text in x for x in words["chat"][-new:])
    return {k: test for k, test in {
        f"say {text!r}": text and heard,
        **{f"{n} {v:+d}": (lambda n=n, v=v: (_score(n) - was[n]) * v > 0) for n, v in more.items()},
        **{f"{n} = {v}": (lambda n=n, v=v: _score(n) == v) for n, v in now.items()},
        f"earn {p.get('earn')}": p.get("earn") and (lambda: _earned(mod, p["earn"])),
        "damage": p["damage"] and (lambda: trial.number(who, "Health") < health),
        "heal": p["heal"] and (lambda: trial.number(who, "Health") > health),
        "burn": p["burn"] and (lambda: trial.number(who, "Fire") > 0),
        **{f"{'inflict' if x[1] else 'take away'} {x[0].removeprefix('minecraft:')}": (lambda x=x: _suffers(mod, who, x[0]) == bool(x[1])) for x in p["inflict"]},
        "push": (abs(p["push"]) >= 4 or abs(p["lift"]) >= 6) and (lambda: math.dist(trial.place(who), at) > 0.3),
        f"throw {p['throw']}": p["throw"] and (lambda: trial.passed(f"execute if entity @e[type={'snowball' if p['throw'] == ITSELF else kind_of(mod, p['throw'])}]")),
        f"summon {p['summon']}": p["summon"] and (lambda: trial.passed(f"execute if entity @e[type={kind_of(mod, p['summon'])},tag=!mcfa_other,tag=!mcfa_test]")),
        f"open {p.get('opens')}": p.get("opens") and _opens(mod, p["opens"]),
        "teleport": p["teleport"] and (lambda: math.dist(trial.place(doer), start) > 0.7)}.items() if test}


def _made(t, mod: Mod, gives: str, r):
    """Where players make it: the game itself reads the recipe. One that asks for an item of the mod may not be fooled by another item of the mod."""
    from ..export.items import ticks
    if any(n[0] == "#" for n in r.what.values()):
        print(f"not checked: a recipe for {gives}, which asks for a tag", flush=True)
        return
    want, at = _as_item(mod, item_id(mod, gives)), f"6 {G} 6"

    def one(n, note=None):
        return f'id:"{BASE}",count:1,components:{{"minecraft:custom_data":{{mcforall_item:"{note or item_id(mod, n)}"}}}}' if _own(mod, n) else f'id:"{item_id(mod, n)}",count:1'

    def named(n, note=None):
        return f'{BASE}[custom_data={{mcforall_item:"{note}"}}]' if note and _own(mod, n) else _thing_of(mod, n)

    def craft(note=None):
        trial.cmd("kill @e[type=item]", f"setblock {at} minecraft:crafter[orientation=up_north]{{Items:[{','.join(f'{{Slot:{s}b,{one(n, note)}}}' for s, n in slots)}]}}")
        lab.sleep(0.3)
        trial.cmd(f"setblock 7 {G} 6 minecraft:redstone_block")
        came = trial.until(lambda: _fell(mod, gives, r.count), 2 if note else 5) is not None
        trial.cmd(f"setblock 7 {G} 6 minecraft:air", f"setblock {at} minecraft:air", "kill @e[type=item]")
        return came

    def cook(station, note=None):
        need, fire = ticks(r, station), station == "campfire"
        lies = f"{{Items:[{{Slot:0b,{one(r.what['0'], note)}}}],CookingTimes:[I;0,0,0,0],CookingTotalTimes:[I;{need},{need},{need},{need}]}}" if fire else ""
        trial.cmd("kill @e[type=item]", f"setblock {at} air", f"setblock {at} minecraft:{station}{lies}",
                  *([] if fire else [f"item replace block {at} container.1 with minecraft:coal 64", f"item replace block {at} container.0 with {named(r.what['0'], note)}"]))
        trial.skip(need + 20)
        came = trial.until(lambda: _fell(mod, gives) if fire else trial.passed(f"execute if items block {at} container.2 {want}"), 1.5 if note else 8) is not None
        trial.cmd(f"setblock {at} air", "kill @e[type=item]")
        return came

    def bench(station, note=None):
        """With the mouse of a real player: from their hands into the places, and what is made back to them."""
        v = lab.VIEWER
        trial.cmd(f"clear {v}", f"gamemode survival {v}", f"setblock 0 {G + 1} 2 minecraft:{station}",
                  *(f"item replace entity {v} hotbar.{i} with " + named(n, note) for i, n in enumerate(r.what.values(), 1)))
        trial.look(0.5, G + 1.62, 0.5, (0.5, G + 1.5, 2.0), floor=False)
        lab.sleep(0.5)
        trial.click(3)
        came = False
        if trial.until(lambda: len(trial.screen()["slots"]) > 30, 3):
            for i in range(len(r.what)):
                trial.push(slot=len(trial.screen()["slots"]) - 8 + i)
                trial.push(slot=i)
            slots = trial.screen()["slots"]
            scale = (slots[-1][1] - slots[-2][1]) / 18
            choices = [(i, -1) for i in range(12)] if station == "stonecutter" and lab.guest() else [(slots[0][1] + (32 + 16 * x) * scale, slots[0][2] + (18 * y - 18) * scale) for y in range(3) for x in range(4)] if station == "stonecutter" else [None]
            for choice in choices:
                if choice:                                         # one of the pictures in the middle, which the game does not tell the places of
                    trial.point(*choice)
                if not trial.until(lambda: trial.screen()["slots"][len(r.what)][0], 0.6):
                    break
                trial.push(slot=len(r.what), key="shift")
                if came := trial.until(lambda: re.search(rf"(?i)count: {r.count}\b", trial.cmd(f"execute if items entity {v} container.* {want}")[0]), 0.8) is not None:
                    break
                trial.cmd(f"clear {v}", f"item replace entity {v} hotbar.1 with {_thing_of(mod, next(iter(r.what.values())))}")
                trial.push(slot=len(slots) - 8, key="shift")
        trial.close()
        trial.cmd(f"setblock 0 {G + 1} 2 air", "kill @e[type=item]", f"clear {v}")
        return came

    asks = any(_own(mod, n) for n in r.what.values())
    if r.how == "craft":
        width = max(map(len, r.rows), default=3)
        slots = [(y * 3 + x, r.what[c]) for y, row in enumerate(r.rows) for x, c in enumerate(row) if c != " "] or list(enumerate(r.what.values()))
        ways = [("can be made", craft, f"{len(slots)} things in {width} columns")]
    elif r.how == "cook":
        ways = [(f"comes out of a {s}", lambda note=None, s=s: cook(s, note), "") for s in r.at]
    else:
        ways = [("comes out of a stonecutter", lambda note=None: bench("stonecutter", note), "")] if r.how == "cut" else [("comes out of a smithing table", lambda note=None: bench("smithing_table", note), "")]
    for said, way, more in ways:
        t.check(f"{said}: {gives}" if r.how != "craft" else said, way(), more)
        if asks:
            t.check("  not from another item of a mod", not way("other:thing"))


def _reacts(t, mod, kind, e, at):
    """Everything in behavior.on that always happens: let it happen, and see whether it does what it says."""
    for b in (b for b in e.behavior if b.type == "mcforall:on" and b.params["chance"] >= 1):
        p, event = b.params, b.params["event"]
        if event in ("kill", "calm") or event == "target" and e.scenery or event == "every" and p["every"] > 20 or event == "hit" and ("mcforall:body" not in {x.type for x in e.behavior} or _physics(e)["hang"]):
            continue
        trial.clear()
        mode = "survival" if event == "used" and p["use"] or event == "target" else "creative" if event in ("used", "near", "away") else "spectator"        # nobody comes near as a spectator, or gets attacked
        trial.cmd("kill @e[type=item]", f"gamemode {mode} {lab.VIEWER}", "time set " + ("noon" if event == "night" else "midnight" if event == "day" else "noon"))
        if event == "target":
            trial.cmd(f"effect give {lab.VIEWER} minecraft:resistance 30 4 true")
        far = max(2.0, e.width / 2 + 1.5)
        trial.look(at[0], G + 1.62, at[2] - (far if event in ("used", "away") else max(12, p["within"] + 6)), (at[0], G + e.height / 2, at[2]), floor=False)
        still = "" if e.scenery or event in ("every", "target", "hit") else ",NoAI:1b"
        _summon(kind, still, at)
        if not trial.until(lambda: trial.find_entity(kind), 5):
            t.check(f"on {event}", False, "it did not come")
            continue
        when = p["when"]
        if when:
            _meet(when, event != "when")
            for n, more in _before(e, b).items():
                trial.cmd(f"execute as {lab.VIEWER} run mcfa number {ME} {n} {_count(n) - more}")
        for f in (p["flag"],) if p["flag"] and p["flag"].lstrip("!") not in ir.asked(when)[0] and event != "spawn" else ():
            trial.cmd(f"mcfa flag {ME} {f.lstrip('!')} {str(f.startswith('!')).lower()}")
        flags, counts = {f: _flag(f) for f in b.sets}, {n: _count(n) for n in (*(p["add"] or ()), *(p["set"] or ()))}
        if event != "spawn":                               # that has happened, and what is there for a second would be gone
            lab.sleep(0.3)
        _happens(mod, event, p, e, at)
        said = _seen(mod, e, kind, b, p, flags)
        counted = event in ("when", "every") and any(c.type == "mcforall:count" and c.params["number"] in ir.asked(when)[1] for c in e.behavior)
        once_more = lambda test: test() or counted and (_meet(when), False)[1]          # noqa: E731, B023 - it counts for itself, and puts right what was set here: again until it saw it
        said = {what: test and (lambda test=test: once_more(test)) for what, test in said.items()}          # noqa: B023
        if event == "dying" and not p["gone"] and not p["become"]:
            done = lab.now() + 1.5                  # who dies lies there for a second. No sleep in the check itself: a short clip would be over
            said["lives"] = lambda: lab.now() > done and trial.number(ME, "Health") >= 1
        if p.get("steps"):                                 # one of them: which one is up to it
            each = [x for s in p["steps"] for x in _seen(mod, e, kind, s, {**p, **s.params}, {**flags, **{f: _flag(f) for f in s.sets}}).values() if x]
            said[f"one of {len(p['steps'])}"] = each and (lambda: any(x() for x in each))
        for n, more in (p["add"] or {}).items():
            was = counts[n]
            t.check(f"on {event}: {n} {more:+d}", bool(trial.until(lambda: once_more(lambda: _count(n) == was + more), 6 + (p["every"] if event == "every" else 0), 0.05)), f"{was} to {_count(n)}")
        for n, value in (p["set"] or {}).items():
            seen = bool(trial.until(lambda: once_more(lambda: _count(n) == value), 6, 0.05))
            if counted and not seen:                       # it counted again before the event looked: only the real thing brings this about
                print(f"not checked: on {event}: {n} = {value}, when {when}: the creature counts that itself. A test of the mod can", flush=True)
                continue
            t.check(f"on {event}: {n} = {value}", seen, _count(n))
        _watch(t, {f"{what} {'' if p.get(what) in (True, None) else p[what] if isinstance(p[what], str) else p[what][0]}": test for what, test in said.items() if test},
               6 + (p["every"] if event == "every" else 0), f"on {event}: ")
    trial.cmd("kill @e[type=item]", f"clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}", "time set noon")


def _seen(mod, e, kind: str, b, p: dict, flags: dict) -> dict:
    """How to see that a reaction did what it says: {what: a function that tells whether it happened}. What it does not do is something false. flags: how they were before."""
    event = p["event"]
    return {
        "flag": p["flag"] and (lambda: _flag(p["flag"].lstrip("!")) != p["flag"].startswith("!")),
        "toggle": p["toggle"] and (lambda: _flag(p["toggle"]) != flags[p["toggle"]]),
        "drop": p["drop"] and p["drop"][1] and p["drop"][3] >= 1 and (lambda: _fell(mod, p["drop"][0]) or p["drop"][0] not in p["item"] and _has(mod, p["drop"][0])),       # who stands near picks it up
        "summon": p["summon"] and (lambda: trial.passed(f"execute if entity @e[type={kind_of(mod, p['summon'])},tag=!mcfa_test,{NEAR}]")),
        "become": p["become"] and (lambda: trial.passed(f"execute if entity @e[type={kind_of(mod, p['become'])},{NEAR}]")),
        "gone": p["gone"] and not p["become"] and (lambda: not trial.passed(f"execute if entity {ME}")),
        "bar": (p["gone"] or p["become"]) and _named_apart(mod, e, p) and (lambda: e.title["en_us"] not in (bar[0] for bar in lab.client_view()["words"]["bars"])),      # it has to leave the screen with it
        "use": p["use"] == "consume" and event == "used" and p["item"] and (lambda: trial.passed(f"execute if items entity {lab.VIEWER} weapon.mainhand *[count=1]")),
        "clip": p["clip"] and not p["become"] and (lambda: (v := trial.find_entity(kind)) and list(e.model.clips).index(p["clip"]) in (v["action"], v["base"])),
    }


def _named_apart(mod, e, p: dict) -> bool:
    """Whether it has a bar with its health, that cannot be taken for the bar of what it becomes."""
    then = mod.entities.get((p["become"] or "").removeprefix(f"{mod.id}:"))
    return any(b.type == "mcforall:boss" for b in e.behavior) and (then is None or then.title["en_us"] != e.title["en_us"])


def _before(e, b) -> dict[str, int]:
    """What the same event adds, a moment earlier, to the numbers that this reaction asks for: with `add="hits"` before `when="hits==3"` it has to be 2. A click only gets the first that fits."""
    out, asked = {}, ir.asked(b.params["when"])[1]
    for other in e.behavior[:next(i for i, x in enumerate(e.behavior) if x is b)]:
        q = other.params
        if other.type == b.type and q["event"] == b.params["event"] != "used" and not q["when"] and q["chance"] >= 1 and (not q["item"] or set(q["item"]) & set(b.params["item"])):
            for n, more in (q["add"] or {}).items():
                if n in asked:
                    out[n] = out.get(n, 0) + more
    return out


def _scattered(t, kind: str, e):
    """Scenery that stands in the world by itself: is it there in land that is new?"""
    said, w = trial.cmd(f"mcfa wild {kind}")[0], e.wild
    if not t.check("stands in biomes of this world", bool(re.search(r"in [1-9]\d* biomes", said)), said[:120]) or w.cave or w.water or w.lava or not re.search(r"\bplains\b", said) or not w.low <= G <= w.high:
        return
    side = min(16, math.ceil(math.sqrt(8 * w.chunks)))           # so many chunks that it is there but for one time in 3000
    x, z = 20000 + 16 * sum(kind.encode()), 20000
    area = f"@e[type={kind},x={x},y={G - 2},z={z},dx={16 * side},dy=60,dz={16 * side}]"
    trial.cmd(f"forceload add {x} {z} {x + 16 * side - 1} {z + 16 * side - 1}")
    count = lambda: int((re.search(r"\d+$", trial.cmd(f"execute if entity {area}")[0]) or [0])[0])          # noqa: E731
    found = trial.until(count, 20, 0.5)
    t.check("stands in new land", found is not None or w.chunks > 32, f"{found} in {side * side} chunks, one in {w.chunks:g} asked")
    trial.cmd(f"forceload remove {x} {z} {x + 16 * side - 1} {z + 16 * side - 1}")


def _physics(e) -> dict:
    return next(b.params for b in e.behavior if b.type == "mcforall:body")


def _count(name: str) -> int:
    """A number that it remembers; one of a player is that of the one who watches."""
    return int(re.search(r"=(-?\d+)", trial.cmd(f"execute as {lab.VIEWER} run mcfa number {ME} {name}")[0])[1])


def _score(name: str) -> int:
    """A number of the one who watches, of their team or of the world, by its whole name."""
    return int(re.search(r"=(-?\d+)", trial.cmd(f"execute as {lab.VIEWER} run mcfa score {name}")[0])[1])


def whole_name(mod, name: str) -> str:
    from ..export.java import whole
    return whole(mod, name)


def _allow(mod, p: dict):
    """Make the condition of an item, a block or a rule true."""
    trial.cmd(*trial.meet(None, condition(mod, p["when"])))


def _meet(when: "str | None", yes: bool = True):
    trial.cmd(*trial.meet(ME, when, yes))


def _flag(name: str) -> bool:
    return "true" in trial.cmd(f"mcfa flag {ME} {name}")[0].lower()


def _happens(mod, event, p, e, at):
    if event == "used":
        item = next((i for i in p["item"] if not i.startswith("#")), "empty")
        _hold(mod, None if item == "empty" else item, p["cost"] + 1 if p["use"] == "consume" else 1)
        lab.sleep(0.3)
        trial.click(3)
    elif event in ("hurt", "target"):
        trial.cmd(f"damage {ME} 1 minecraft:mob_attack by {lab.VIEWER}")
    elif event == "dying":
        trial.cmd(f"damage {ME} 100000 minecraft:mob_attack by {lab.VIEWER}")
    elif event == "low":
        trial.cmd(f"data merge entity {ME} {{Health:{max(0.5, e.health * p['below'] - 0.5)}f}}")
    elif event == "battered":
        trial.cmd(f"data merge entity {ME} {{Health:{max(0.5, e.health * (1 - 1.1 * p['lost']) - 0.5)}f}}")
    elif event == "near":
        trial.tp(lab.VIEWER, at[0], G, at[2] - max(1.0, min(e.width / 2 + 1, p["within"] - 0.5)))
    elif event == "away":
        trial.tp(lab.VIEWER, at[0], G, at[2] - p["within"] - 12)
    elif event == "hit":                               # high enough to come down faster than that
        trial.cmd(f"execute as {ME} at @s run tp @s ~ ~{(1.4 * p['over'] + 1) ** 2 / 2 / max(1, _physics(e)['gravity']) + 0.3:.1f} ~")
    elif event == "when":
        _meet(p["when"])
    elif event in ("day", "night"):
        trial.cmd("time set " + ("noon" if event == "day" else "midnight"))


def _apart() -> float:
    a, b = trial.place(ME), trial.place(lab.VIEWER)
    return math.dist(a, b) if len(a) == len(b) == 3 else math.inf


def _with_players(t, mod, kind, e):
    """Comes to food, runs away, and belongs to somebody: with a real player who holds something and walks around."""
    for b in (b for b in e.behavior if b.type in ("mcforall:lure", "mcforall:flee", "mcforall:tame")):
        p, what = b.params, b.type.split(":")[1]
        item, when = next((i for i in p.get("item", ()) if not i.startswith("#")), None), p.get("when")
        others = [k for k in p.get("of", ()) if not k.startswith("#")]
        if what == "flee" and not (p["hurt"] or others) or what != "flee" and not item:
            continue
        trial.clear()
        near = 1.6 + e.width / 2 if what == "tame" else min(p["within"] - 1, 4 + e.width / 2) if what == "flee" and others else 7 + e.width / 2
        trial.cmd("time set noon", f"clear {lab.VIEWER}", f"gamemode survival {lab.VIEWER}", f"effect give {lab.VIEWER} minecraft:resistance 60 4 true")
        _hold(mod, item, 64)
        trial.look(0.5, G + 1.62, 0.5 - near, (0.5, G + min(1.4, e.height / 2), 0.5), floor=False)
        _summon(kind, ",NoAI:1b" if what == "tame" else "")
        _meet(when)
        if what == "lure":
            t.check(f"comes to who holds {item}", trial.until(lambda: _apart() < near - 2.5, 12) is not None, f"{near:.1f} to {_apart():.1f} blocks")
        elif what == "flee":
            if "players" not in others and others:
                other = kind_of(mod, others[0])
                trial.cmd(f"tp {lab.VIEWER} 0.5 {G + 20} 0.5", f"gamemode spectator {lab.VIEWER}", f"summon {other} 0.5 {G} {0.5 - near:.1f} {{Tags:[\"mcfa_other\"],NoAI:1b}}")
            elif not others:
                trial.cmd(f"damage {ME} 1 minecraft:player_attack by {lab.VIEWER}")
            start = trial.place(ME) or [0.5, G, 0.5]
            # It may be gone before the first look: then it is further from the danger than it cares about
            away = trial.until(lambda: (q := trial.place(ME)) and (math.dist((q[0], q[2]), (start[0], start[2])) > 4
                                                                   or others and math.dist((q[0], q[2]), (0.5, 0.5 - near)) > p["within"]), 8)
            t.check(f"runs from {others[0] if others else 'who hurts it'}", away is not None, [round(v, 1) for v in trial.place(ME)])
            trial.cmd("kill @e[tag=mcfa_other]")
        else:
            _tamed(t, kind, e, p)
    trial.cmd(f"clear {lab.VIEWER}", f"effect clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}")


def _together(t, mod, kind, e):
    """It has a home, lives in a herd, or guards somebody."""
    other = f"@e[tag=mcfa_other,limit=1,{NEAR}]"
    swims = any(b.type == "mcforall:swim" and b.params["land"] != "walk" for b in e.behavior)
    for b in (b for b in e.behavior if b.type in ("mcforall:home", "mcforall:guard", "mcforall:herd") and not swims):
        p, what = b.params, b.type.split(":")[1]
        trial.clear()
        trial.cmd("time set noon", f"gamemode spectator {lab.VIEWER}", f"tp {lab.VIEWER} 0.5 {G + 12} -14")
        if what == "home":
            _summon(kind)
            _meet(p["when"])
            trial.until(_there, 3)
            trial.cmd(f"mcfa home {ME} 0.5 {G} 0.5")
            home = lambda: math.dist((trial.place(ME) or [99, 0, 99])[::2], (0.5, 0.5))                     # noqa: E731
            if p["patrol"]:
                for i, (x, _, z) in enumerate(p["patrol"][:3]):
                    near = trial.until(lambda: (at := trial.place(ME)) and math.dist(at[::2], (0.5 + x, 0.5 + z)) < 1.6 + e.width / 2, 25 + p["pause"])
                    t.check(f"its round comes to place {i + 1}", near is not None, [round(v, 1) for v in trial.place(ME)])
            far = max(p["within"], *(math.hypot(x, z) for x, _, z in p["patrol"] or [(0, 0, 0)])) + 6
            if far <= 40:
                trial.tp(ME, 0.5, G, 0.5 + far)
                t.check("comes home", trial.until(lambda: home() < p["within"], 30) is not None, f"{home():.1f} blocks from there")
        elif what == "herd":
            leader = p["leader"] and p["leader"].removeprefix(f"{mod.id}:")
            if leader == e.name:
                continue
            _summon(f"{mod.id}:{leader}" if leader else kind)
            trial.cmd(f"summon {kind} 0.5 {G} {p['near'] + 6.5} {{Tags:[\"mcfa_other\"]}}")
            trial.until(lambda: trial.passed(f"execute if entity {other}"), 3)
            trial.cmd(f"data merge entity {ME} {{NoAI:1b}}") if leader else None
            gap = lambda: math.dist(trial.place(ME) or [99] * 3, trial.place(other) or [0] * 3)              # noqa: E731
            if p["speed"]:
                t.check("goes along with its leader", trial.until(lambda: gap() < p["near"] + 0.5, 15) is not None, f"{gap():.1f} blocks")
            if p["help"]:
                trial.cmd(f"data merge entity {ME} {{NoAI:1b}}", f"data merge entity {other} {{NoAI:1b}}")
                trial.cmd(f"damage {ME} 1 minecraft:mob_attack by {lab.VIEWER}")
                knows = trial.until(lambda: trial.passed(f"execute if data entity {other} last_hurt_by_mob") or
                                    trial.passed(f"execute if data entity {other} HurtByTimestamp") and trial.number(other, "HurtByTimestamp") > 0, 3)
                t.check("a blow on one is a blow on all", knows is not None)
        else:
            who = next((n for n in p["of"] if n[0] != "#" and n != "players"), None)
            if not who or not e.model.clips:
                continue
            clips = [b.params["clip"] for b in e.behavior if b.type in ("mcforall:melee", "mcforall:breath", "mcforall:throw", "mcforall:attack")]
            _summon(kind)
            _meet(p["when"])
            trial.cmd(f"summon {kind_of(mod, who)} 0.5 {G} 4.5 {{Tags:[\"mcfa_other\"],NoAI:1b,Invulnerable:0b}}", f"gamemode survival {lab.VIEWER}",
                      f"effect give {lab.VIEWER} minecraft:resistance 30 4 true", f"tp {lab.VIEWER} 3.5 {G} 4.5")
            _rest(1)
            trial.cmd(f"damage {other} 1 minecraft:player_attack by {lab.VIEWER}")
            names = list(e.model.clips)
            fights = trial.until(lambda: (v := trial.find_entity(kind)) and v["action"] >= 0 and names[v["action"]] in clips, 12, 0.05)
            t.check(f"fights who hurts {who}", fights is not None)
        trial.cmd("kill @e[tag=mcfa_other]")
    trial.cmd(f"effect clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}")


def _talks(t, mod, kind, e):
    """Its conversations: every choice of every page is there and does what it says. Its shop: it opens, and a player can buy each thing in it with the mouse."""
    talks = [b.params for b in e.behavior if b.type == "mcforall:talk"]
    shop = next((b.params for b in e.behavior if b.type == "mcforall:trade"), None)
    if not talks and not shop:
        return
    text = lambda x: x if isinstance(x, str) else x["en_us"]                       # noqa: E731

    def fresh(when):
        trial.close()
        trial.clear()
        trial.cmd("kill @e[type=item]", f"gamemode survival {lab.VIEWER}", f"clear {lab.VIEWER}")
        trial.look(0.5, G + 1.62, 0.5 - e.width / 2 - 1.5, (0.5, G + min(1.6, e.height / 2), 0.5), floor=False)
        _summon(kind, "" if e.scenery else ",NoAI:1b")
        trial.until(lambda: trial.find_entity(kind), 5)
        _meet(when)

    for talk in talks:
        pages = {p["name"]: p for p in talk["pages"]}
        fresh(talk["when"])
        trial.click(3)
        title = text(talk["title"] or e.title)
        t.check("a click starts a conversation", bool(trial.until(lambda: title in trial.screen()["title"], 5)), trial.screen()["title"])
        for name, page in pages.items():
            for i in page["choices"]:
                c = talk["steps"][i].params
                label = text(c["label"])
                fresh(talk["when"])
                _meet(c["when"])
                if c["item"]:
                    _hold(mod, c["item"][0], c["cost"] + 1)
                trial.cmd(f"execute as {lab.VIEWER} run mcfa talk {ME} {name}")
                counts = {n: _count(n) for n in (*(c["add"] or ()), *(c["set"] or ()))}
                if not t.check(f"page {name}: {label!r} is there", bool(trial.until(lambda: trial.button(label), 5)), trial.screen()):
                    continue
                trial.push(label)
                said = {"add": lambda: all(_count(n) == counts[n] + more for n, more in c["add"].items()), "set": lambda: all(_count(n) == value for n, value in c["set"].items()),
                        "flag": lambda: _flag(c["flag"].lstrip("!")) != c["flag"].startswith("!"), "gone": lambda: not trial.passed(f"execute if entity {ME}"),
                        "become": lambda: trial.passed(f"execute if entity @e[type={kind_of(mod, c['become'])},{NEAR}]"),
                        "drop": lambda: c["drop"][3] < 1 or trial.passed("execute if entity @e[type=item]") or trial.passed(f"execute if items entity {lab.VIEWER} container.* *"),
                        "item": lambda: trial.passed(f"execute if items entity {lab.VIEWER} weapon.mainhand *[count=1]"),
                        "shop": lambda: "Merchant" in trial.screen()["kind"], "to": lambda: all(trial.button(text(talk["steps"][k].params["label"])) for k in pages[c["to"]]["choices"] if not talk["steps"][k].params["when"])}
                for what, test in said.items():
                    if c[what]:
                        t.check(f"  {what}", bool(trial.until(test, 5)), c[what] if what != "drop" else c["drop"][0])
    if shop:
        door = next((c.params for talk in talks for c in talk["steps"] if c.params["shop"]), None)
        for i, o in enumerate(o.params for o in shop["steps"]):
            fresh(shop["when"])
            for key in ("cost", "also"):
                if o[key]:
                    name = o[key].removeprefix(f"{mod.id}:")
                    trial.cmd(f"mcfa give {mod.id}:{name} {lab.VIEWER} {o[f'{key}_count']}" if _own(mod, o[key]) else f"give {lab.VIEWER} {name} {o[f'{key}_count']}")
            trial.cmd(f"execute as {lab.VIEWER} run mcfa talk {ME} shop")
            if i == 0:
                t.check("its shop opens" + (" from the conversation" if door else ""), bool(trial.until(lambda: "Merchant" in trial.screen()["kind"], 5)), trial.screen()["kind"])
            trial.until(lambda: len(trial.screen()["slots"]) > 2 and len(trial.screen()["buttons"]) > i, 5)      # what it sells comes a moment after the screen
            trial.push(number=i)                                                    # that puts what it costs in the slots
            got = trial.until(lambda: trial.screen()["slots"][2][0], 5)
            trial.push(slot=2, key="shift")
            paid = trial.until(lambda: not trial.screen()["slots"][0][0] and trial.screen()["slots"][2][0] != got, 5) is not None
            t.check(f"  {o['gives']} for {o['cost_count']} {o['cost']}{' and ' + o['also'] if o['also'] else ''}", bool(got) and paid, got)
    trial.close()
    trial.cmd("kill @e[type=item]", f"clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}")
    trial.clear()


def _ways(t, mod, kind, e):
    """Its variants, its sizes, and the young that it has."""
    if e.variants:
        _summon(kind, ",NoAI:1b")
        trial.until(_there, 3)
        for i, v in enumerate(e.ways()):
            trial.cmd(f"mcfa variant {ME} {v.name or 'own'}")
            t.check(f"looks {v.name or 'as its own model'}", trial.until(lambda: (trial.find_entity(kind) or {}).get("variant") == i, 3) is not None)
    if e.sizes[0] != e.sizes[1]:
        trial.clear()
        for i in range(12):
            trial.cmd(f"summon {kind} {i * 2 - 11.5} {G} 6.5 {{Tags:[\"mcfa_size\"],NoAI:1b}}")
        sizes = {round(trial.attribute(f"@e[tag=mcfa_size,x={i * 2 - 11.5},y={G},z=6.5,distance=..0.5,limit=1]", "scale"), 3) for i in range(12)}
        t.check("they are not all equally large", len(sizes) > 6 and min(sizes) >= e.sizes[0] - 0.01 and max(sizes) <= e.sizes[1] + 0.01, f"{min(sizes)} to {max(sizes)}")
        trial.clear()
    p = next((b.params for b in e.behavior if b.type == "mcforall:breed"), None)
    food = p and next((n for n in p["item"] if n[0] != "#"), None)
    if not food or any(b.type == "mcforall:swim" and b.params["land"] != "walk" for b in e.behavior):
        return
    trial.clear()
    trial.cmd("time set noon", f"gamemode creative {lab.VIEWER}", f"summon {kind} 0.5 {G} 0.5 {{Tags:[\"mcfa_a\"],NoAI:1b}}", f"summon {kind} {2.5 + e.width} {G} 0.5 {{Tags:[\"mcfa_b\"],NoAI:1b}}")
    _hold(mod, food, 8)
    for tag, x in (("mcfa_a", 0.5), ("mcfa_b", 2.5 + e.width)):
        trial.look(x, G + 1.62, 0.5 - e.width / 2 - 1.5, (x, G + e.height / 2, 0.5), floor=False)
        lab.sleep(0.4)
        trial.click(3)
    trial.look(0.5, G + 6, -9, (0.5, G, 0.5), floor=False)
    trial.cmd(f"gamemode spectator {lab.VIEWER}", *(f"data merge entity @e[tag={tag},limit=1] {{NoAI:0b}}" for tag in ("mcfa_a", "mcfa_b")))
    child = f"@e[type={kind},tag=!mcfa_a,tag=!mcfa_b,limit=1,{NEAR}]"
    born = trial.until(lambda: trial.passed(f"execute if entity {child}"), 20)
    if t.check(f"two that get {food} have a young one", born is not None):
        size = trial.attribute(child, "scale")
        t.check("  which is small", size <= p["young"] * e.sizes[1] + 0.05 and "true" in trial.cmd(f"mcfa flag {child} young")[0].lower(), f"{size:.2f} times its model")
        trial.cmd(f"data merge entity {child} {{mcforall_breed:\"0 0 1\"}}")
        t.check("  and grows up", trial.until(lambda: "false" in trial.cmd(f"mcfa flag {child} young")[0].lower(), 4) is not None and trial.attribute(child, "scale") > size)
    trial.cmd(f"clear {lab.VIEWER}")
    trial.clear()


def _tamed(t, kind, e, p):
    if p["chance"] <= 0:
        return
    for _ in range(min(60, math.ceil(5 / p["chance"]))):
        trial.click(3)
        if trial.until(lambda: _flag("tame"), 0.25, 0.05):
            break
    if not t.check("a player makes it theirs", _flag("tame")):
        return
    trial.cmd(f"clear {lab.VIEWER}", f"effect give {lab.VIEWER} minecraft:resistance 60 4 true")
    if p["sit"]:
        sneak = any(b.type == "mcforall:ride" for b in e.behavior)
        if not sneak:
            lab.sleep(0.3)
            trial.click(3)
            t.check("sits when its owner says so", trial.until(lambda: _flag("sitting"), 2) is not None)
        else:
            trial.cmd(f"mcfa flag {ME} sitting true")
        trial.cmd(f"data merge entity {ME} {{NoAI:0b}}")
        clip = list(e.model.clips).index(p["sit"])
        t.check(f"  with {p['sit']}", trial.until(lambda: (v := trial.find_entity(kind)) and v["base"] == clip, 3) is not None)
        trial.tp(lab.VIEWER, 0.5, G, 14.5)
        before = trial.place(ME)
        _rest(2)
        t.check("  and stays there", math.dist(before, trial.place(ME)) < 0.3)
        trial.cmd(f"mcfa flag {ME} sitting false")
    trial.cmd(f"data merge entity {ME} {{NoAI:0b}}")
    if p["follow"] > 0 and not any(b.type == "mcforall:swim" and b.params["land"] != "walk" for b in e.behavior):
        trial.tp(lab.VIEWER, 0.5, G, 14.5)
        t.check("follows its owner", trial.until(lambda: _apart() < 6 + e.width / 2, 15) is not None, f"{_apart():.1f} blocks")
        trial.tp(lab.VIEWER, 0.5, G, 60.5)
        t.check("  also far away", trial.until(lambda: _apart() < 9 + e.width / 2, 20) is not None, f"{_apart():.1f} blocks")


def _liquid(e) -> str:
    """What it swims in."""
    return "lava" if any(b.type == "mcforall:swim" and b.params["liquid"] == "lava" for b in e.behavior) else "water"


def _pool(e, away: bool = False) -> int:
    """What it swims in, in the middle of the world, with a shore around it, or take that away. Returns how deep it is."""
    depth, half = max(3, math.ceil(e.height * 1.6) + 1), min(24, max(9, math.ceil(e.width * 3)))
    trial.clear()
    trial.cmd(f"fill {-half - 5} {G} {-half - 5} {half + 5} {G + depth - 1} {half + 5} minecraft:{'air' if away else 'stone'}")
    if not away:
        trial.cmd(f"fill {-half} {G} {-half} {half} {G + depth - 1} {half} minecraft:{_liquid(e)}")
    lab.sleep(0.5)
    return depth


def _swims(t, kind, e, p):
    """In a pool: it goes where it is sent, does not drown, stays on or in the water, and climbs out when it can walk."""
    depth, liquid = _pool(e), _liquid(e)
    top, goes, wet = G + depth - 0.11, min(6.0, max(9.0, e.width * 3) - e.width), f"execute at {ME} if block ~ ~0.1 ~ minecraft:{liquid}"
    trial.look(0.5, top + 6, -9 - e.width * 2, (0.5, top, 0.5), floor=False)
    _summon(kind, at=(0.5, round(top - e.height, 2), 0.5))
    trial.until(_there, 3)
    trial.cmd(f"data merge entity {ME} {{Air:0s}}", f"mcfa go {ME} {goes} {top - e.height - 0.3:.1f} 0.5")
    before, moves, clips = trial.number(ME, "Health"), {e.moves.get("swim"), e.moves.get("float")} - {None}, list(e.model.clips)
    seen = set()
    for _ in range(8):                                    # said again: it may have gone somewhere by itself in the meantime
        there = trial.until(lambda: seen.add((trial.find_entity(kind) or {}).get("base")) or (q := trial.place(ME)) and math.dist((q[0], q[2]), (goes, 0.5)) < 1.5 + e.width / 2, 2, 0.1)
        if there is not None:
            break
        trial.cmd(f"mcfa go {ME} {goes} {top - e.height - 0.3:.1f} 0.5")
    t.check("swims where it is sent", there is not None, [round(v, 1) for v in trial.place(ME)])
    if moves:
        t.check(f"  with {' or '.join(sorted(moves))}", bool({clips.index(m) for m in moves} & seen))
    half = min(24, max(9, math.ceil(e.width * 3)))
    gap = math.ceil(e.width) + 1
    if goes - 3 - e.width / 2 >= 1.5:                                      # a reef between it and where it goes, with a way around it at one end
        _summon(kind, at=(-goes, round(top - e.height, 2), 0.5))
        trial.cmd(f"fill 0 {G} {-half} 0 {G + depth - 1} {half - gap} minecraft:stone")
        trial.until(_there, 3)
        trial.cmd(f"mcfa go {ME} {goes} {top - e.height - 0.3:.1f} 0.5")
        around = trial.until(lambda: (q := trial.place(ME)) and math.dist((q[0], q[2]), (goes, 0.5)) < 1.5 + e.width / 2, 15 + 4 * half / p["speed"])
        t.check("swims around a reef", around is not None, [round(v, 1) for v in trial.place(ME)])
        trial.cmd(f"fill 0 {G} {-half} 0 {G + depth - 1} {half - gap} minecraft:{liquid}")
    _rest(3)
    t.check("does not drown" if liquid == "water" else "does not burn", trial.number(ME, "Health") >= before, f"{before:g} to {trial.number(ME, 'Health'):g}")
    if p["land"] != "walk":
        t.check(f"stays in the {liquid}", trial.passed(wet), [round(v, 1) for v in trial.place(ME)])
    if p["surface"] and trial.passed(wet):
        t.check("lies on the surface", abs(trial.place(ME)[1] - (top - p["sink"] * e.height)) < 0.3, f"{trial.place(ME)[1] - top:+.2f} from the surface")
    if e.wild and (e.wild.water or e.wild.lava) and (biome := re.search(r"biomes: (\w+)", trial.cmd(f"mcfa wild {kind}")[0])):
        y = min(max(G, e.wild.low), G + depth - 2)
        area = f"fillbiome -8 {G - 4} -8 8 {G + depth + 4} 8"                 # wider than the place: the game frays the edges of a biome
        trial.cmd(f"mcfa remove {ME}", f"{area} {biome[1]}")
        said = trial.cmd(f"mcfa wild {kind} 0 {y} 0")[0]
        t.check(f"can appear in {liquid}", said.endswith("yes") or not e.wild.low <= y <= e.wild.high, said[-60:])
        trial.cmd(f"{area} minecraft:plains")
    trial.cmd(f"mcfa remove {ME}", f"gamemode creative {lab.VIEWER}", f"mcfa give {kind} {lab.VIEWER}")
    trial.look(0.5, top + 1.9, -1.0, (0.5, top, 0.9))
    trial.click(3)
    t.check(f"its item puts one on the {liquid}", trial.until(lambda: (v := trial.find_entity(kind)) and v["y"] > G + 1, 3) is not None)
    trial.cmd(f"mcfa remove @e[type={kind}]", f"clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}")
    trial.clear_barriers()
    _summon(kind, at=(0.5, round(top - e.height, 2), 0.5))
    trial.until(_there, 3)
    safe = [f"effect give {lab.VIEWER} minecraft:fire_resistance 60 0 true"] if liquid == "lava" else []
    if any(b.type == "mcforall:ride" for b in e.behavior) and trial.sees(f"that a rider steers it through the {liquid}"):
        trial.cmd(*safe, f"tp {ME} 0.5 {top - e.height * 0.8:.2f} 0.5 0 0", f"gamemode survival {lab.VIEWER}", f"ride {lab.VIEWER} mount {ME}", f"rotate {lab.VIEWER} 0 0")
        lab.sleep(0.5)
        before = trial.place(ME)
        trial.hold("w", 1.5)
        after = trial.place(ME)
        t.check(f"a rider steers it through the {liquid}", after[2] - before[2] > 1.5, f"{after[2] - before[2]:.1f} blocks")
        trial.cmd(f"ride {lab.VIEWER} dismount", f"gamemode spectator {lab.VIEWER}")
        trial.look(0.5, top + 6, -9 - e.width * 2, (0.5, top, 0.5), floor=False)
    bite = next((b.params for b in e.behavior if b.type == "mcforall:melee"), None)
    if bite and not any(b.type == "mcforall:tame" for b in e.behavior):
        trial.cmd(f"gamemode survival {lab.VIEWER}", f"effect clear {lab.VIEWER}", *safe, f"tp {lab.VIEWER} 0.5 {top - 1.8:.2f} 6.5 180 0")
        _summon(kind, at=(0.5, round(top - e.height, 2), -3.5))
        trial.until(_there, 3)
        _meet(bite["when"])
        lab.sleep(0.5)                                                     # the game forgets a blow in the first tick of its life
        trial.cmd(f"damage {ME} 1 minecraft:player_attack by {lab.VIEWER}")
        whole = trial.number(lab.VIEWER, "Health")
        t.check(f"fights in the {liquid}", trial.until(lambda: trial.number(lab.VIEWER, "Health") < whole, 12) is not None, f"{whole:g} to {trial.number(lab.VIEWER, 'Health'):g}")
        trial.cmd(f"mcfa remove {ME}", f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true", f"gamemode spectator {lab.VIEWER}")
        _summon(kind, at=(0.5, round(top - e.height, 2), 0.5))
        trial.until(_there, 3)
    if p["land"] == "walk":
        shore = max(9, math.ceil(e.width * 3)) + 3
        trial.cmd(f"mcfa go {ME} 0.5 {G + depth} {shore if shore < 27 else 27}")
        dry = trial.until(lambda: (q := trial.place(ME)) and q[1] > G + depth - 0.05 and not trial.passed(wet), 20)
        t.check("climbs ashore", dry is not None, [round(v, 1) for v in trial.place(ME)])
    _pool(e, away=True)
    if p["land"] == "gasp":
        _summon(kind)
        t.check("jumps about on land", trial.until(lambda: (q := trial.place(ME)) and q[1] > G + 0.2, 4, 0.05) is not None)
        trial.cmd(f"mcfa remove {ME}")


def _dies(t, mod, kind, e):
    """What it leaves behind for the player who kills it, and what does not hurt it."""
    for damage, share in e.takes.items() if e.health is not None else ():
        name = {"#minecraft:is_fire": "minecraft:in_fire", "#minecraft:is_projectile": "minecraft:arrow", "#minecraft:is_explosion": "minecraft:explosion",
                "#minecraft:is_fall": "minecraft:fall", "#minecraft:is_drowning": "minecraft:drown", "#minecraft:is_freezing": "minecraft:freeze",
                "#minecraft:is_lightning": "minecraft:lightning_bolt"}.get(damage, damage)
        if share > 0 or name.startswith("#"):
            continue
        _summon(kind, ",NoAI:1b")
        lab.sleep(0.2)
        before = trial.number(ME, "Health")
        trial.cmd(f"damage {ME} 2 {name}")
        t.check(f"takes nothing from {name}", trial.number(ME, "Health") == before)
    sure = [d for d in e.drops if d.chance >= 1 and d.least > 0]
    if e.wild and not e.scenery:
        said = trial.cmd(f"mcfa wild {kind}")[0]
        t.check("lives in biomes of this world", bool(re.search(r"lives in [1-9]", said)), said[:120])
    if not sure and not e.xp or e.health is None:
        return
    trial.cmd("kill @e[type=item]", "kill @e[type=experience_orb]")
    _summon(kind, ",NoAI:1b")
    lab.sleep(0.2)
    trial.cmd(f"damage {ME} 100000 minecraft:player_attack by {lab.VIEWER}")
    trial.until(lambda: not _there(), 8)
    for d in sure:
        own = f'components:{{"minecraft:custom_data":{{mcforall_item:"{mod.id}:{d.item}"}}}}' if _own(mod, d.item) else f'id:"{item_id(mod, d.item)}"'
        t.check(f"leaves {d.item}", trial.until(lambda: trial.passed(f"execute if entity @e[type=item,nbt={{Item:{{{own}}}}}]"), 3, 0.05) is not None)
    if e.xp:
        t.check("gives experience", trial.until(lambda: trial.passed("execute if entity @e[type=experience_orb]"), 2, 0.05) is not None)
    trial.cmd("kill @e[type=item]", "kill @e[type=experience_orb]")


def _scenery(t, e, middle):

    def barriers():
        """How many it made, counted by turning them into air and back into barriers."""
        n = re.search(r"(\d+)", trial.cmd(f"fill -4 {G} -4 4 {G + 8} 4 minecraft:structure_void replace minecraft:barrier")[0])
        trial.cmd(f"fill -4 {G} -4 4 {G + 8} 4 minecraft:barrier replace minecraft:structure_void")
        return int(n[1]) if n else 0
    before = trial.place(ME)
    trial.cmd(f"damage {ME} 1000 minecraft:generic", f"mcfa push {ME} 9 9 9")
    lab.sleep(0.5)
    t.check("nobody can hurt or push it", _there() and trial.place(ME) == before)
    wanted = e.solid[0] * e.solid[1] * e.solid[2] if e.solid else 0
    t.check("fills the blocks that it should", (n := barriers()) == wanted, f"{n} of {wanted}")
    trial.cmd(f"mcfa remove {ME}")
    lab.sleep(0.5)
    t.check("and takes them with it", barriers() == 0)
    trial.cmd(f"fill -4 {G} -4 4 {G + 8} 4 minecraft:air replace minecraft:barrier")


def _collides(t, mod, kind, e):
    """behavior.collide: it hurts whoever it runs into when it is fast, more when it is faster, and nobody when it is slow."""
    for p in (b.params for b in e.behavior if b.type == "mcforall:collide"):
        body = "mcforall:body" in {b.type for b in e.behavior}
        mine = [x for x in e.parts if x.name in p["hitboxes"]]
        if body and (p["when"] or _physics(e)["hang"]) or mine and all(x.center[1] / 16 - x.height / 2 > 1.3 for x in mine):
            print("not checked: collide() of a body with a condition or a hook, or of a hitbox that is higher than a cow", flush=True)
            continue
        players, took = p["who"] == "players", {}
        who = lab.VIEWER if players else OTHER
        slow, fast, faster = max(0.4, p["above"] * 0.5), p["above"] + 6, p["above"] + 12
        for speed in (slow, fast, faster):
            trial.clear()
            away = (1.25 if body else 0.8) + max([e.width / 2, *(x.width / 2 - x.center[2] / 16 for x in mine)])          # it looks south, and its model north. Feet brake at once, so that one has to be there in its first tick
            if players:
                trial.cmd(f"gamemode survival {who}", f"effect give {who} minecraft:instant_health 1 5 true", f"tp {who} 0.5 {G} {0.5 + away:.2f}")
            else:
                trial.cmd(f"summon minecraft:cow 0.5 {G} {0.5 + away:.2f} {{Tags:[\"mcfa_other\"]}}", f"attribute {OTHER} minecraft:movement_speed base set 0", f"attribute {OTHER} minecraft:max_health base set 400",
                          f"data merge entity {OTHER} {{Health:300f}}")
            lab.sleep(0.6)
            before, at = trial.number(who, "Health"), trial.place(who)
            _summon(kind, f",Motion:[0.0,0.0,{min(9.5, speed / 20):.3f}]" if body else "", (0.5, G + 0.02, 0.5))
            if not body:
                trial.until(_there, 3)
                _meet(p["when"])
                # It has to look that way first, and not walk by itself: a hitbox on its nose would come from the side
                trial.cmd(f"attribute {ME} minecraft:movement_speed base set 0", f"tp {ME} 0.5 {G} 0.5 0 0")
                lab.sleep(0.4)
                trial.cmd(f"tp {ME} 0.5 {G} 0.5 0 0", f"mcfa push {ME} 0 0 {speed}")
            trial.until(lambda: trial.number(who, "Health") < before, 1.5, 0.05)
            _rest(0.5)
            took[speed] = before - trial.number(who, "Health"), trial.place(who)[2] - at[2]
        said = ", ".join(f"{v:g} blocks/s takes {hurt:.1f} and moves them {far:.1f}" for v, (hurt, far) in took.items())
        t.check("leaves alone whom it touches slowly", took[slow][0] == 0, said)
        if p["per"]:
            t.check("hurts whom it runs into, more when it is faster", 0 < took[fast][0] and (took[fast][0] < took[faster][0] or took[fast][0] >= p["limit"] * 0.7) and took[faster][0] <= p["limit"] + 0.01, said)
        if p["throws"] >= 0.3:
            t.check("and pushes them the way that it went", took[faster][1] > 0.2, said)
    trial.cmd(f"gamemode spectator {lab.VIEWER}")


def _body(t, mod, kind, e):
    _summon(kind, ",Motion:[0.15,0.0,0.05]", (0.5, G + 6, 0.5))
    hook = next((hull.body(e, b)["hook"] for b in e.behavior if b.type == "mcforall:body"), None)
    if hook:
        first, far = trial.place(ME), 0.0
        trial.cmd(f"mcfa push {ME} 4 0 3")
        for _ in range(12):
            lab.sleep(0.2)
            far = max(far, math.dist(first, trial.place(ME) or (99, 99, 99)))
        arm = math.hypot(*hook)
        t.check("hangs from its hook" + (", and swings when it is hit" if arm > 0.1 else ""), min(arm, 0.02) <= far < 2 * arm + 0.2, f"it moves {far:.2f} blocks")
        return
    lowest, last, end = 9.0, None, lab.now() + 15
    while lab.now() < end:
        at = trial.place(ME)
        if not at:
            break
        lowest = min(lowest, at[1] - G)
        if last and max(abs(a - b) for a, b in zip(at, last)) < 0.001 and at[1] < G + 3:
            break
        last = at
        lab.sleep(0.3)
    bursts = any(b.params.get("on_hit") or b.params.get("event") == "hit" and (b.params["gone"] or b.params["become"]) for b in e.behavior)
    t.check("falls and comes to rest" + (", or bursts" if bursts else ""), last and (_there() or bursts) and lab.now() < end, f"at {[round(v, 2) for v in last or []]}")
    boxes = next(hull.body(e, b)["boxes"] for b in e.behavior if b.type == "mcforall:body")
    lies = max(0, e.height / 2 - min(v for b in boxes for v in b[3:])) if boxes else 0          # its place is under its middle by half its height, also when it lies on its side
    t.check("does not sink into the ground", lowest > -0.1 - lies, f"lowest {lowest:.2f}")
    deep = 2 * max(abs(b[2]) + b[5] for b in boxes) if boxes else 9
    if _physics(e)["returns"]:
        _summon(kind, ",Motion:[0.0,0.1,-0.5]", (0.5, G + 4, 0.5))
        trial.cmd(f"tp {lab.VIEWER} 0.5 {G} -9.5 0 0")
        lab.sleep(0.25)
        there = trial.cmd(f"damage {ME} 1 minecraft:player_attack by {lab.VIEWER}") and trial.place(ME)
        far = trial.until(lambda: (at := trial.place(ME)) and there and at[2] > there[2] + 0.4 and at, 1.5, 0.05)
        t.check("flies back when somebody hits it", bool(far), f"hit at {there}")
    if bursts or deep > e.width - 0.1:
        return
    # Thinner than its hitbox: neighbours within that box, but beside its shape, leave each other alone
    beside, z, far = "@e[tag=mcfa_beside,limit=1]", 0.5 + deep + 0.05, []
    for both in (False, True):
        _summon(kind)
        if both:
            trial.cmd(f"summon {kind} 0.5 {G} {z:.2f} {{Tags:[\"mcfa_beside\"]}}")
        _rest(1.5)
        far.append(max(math.dist((0.5, middle), trial.place(who)[::2]) for who, middle in ((ME, 0.5), (beside, z))[:1 + both]))
    trial.cmd(f"mcfa remove {beside}")
    t.check("is not pushed by the hitbox of a neighbour", far[1] < far[0] + 0.03, f"it moves {far[1]:.2f} blocks, and {far[0]:.2f} alone")


def _carries(t, kind, e):
    """behavior.body(carries=True): who stands on it goes along, a creature and a player."""
    pig = "@e[tag=mcfa_rider,limit=1]"
    for who, name, hitch in ((pig, "a creature", 0), *([(lab.VIEWER, "a player", 0), (lab.VIEWER, "a player whose computer halts for a moment", 0.6)] if trial.sees("that a player goes along with it") else [])):
        trial.clear()
        _summon(kind, at=(0.5, G, 0.5))
        _rest(1.5)
        start = trial.place(ME)
        if not start:
            return
        if who == pig:
            trial.cmd(f"summon minecraft:pig {start[0]:.2f} {start[1] + e.height + 0.05:.2f} {start[2]:.2f} {{Tags:[\"mcfa_rider\"]}}", f"attribute {pig} minecraft:movement_speed base set 0")
        else:
            trial.cmd(f"gamemode survival {who}", f"tp {who} {start[0]:.2f} {start[1] + e.height + 0.05:.2f} {start[2]:.2f}")
        lab.sleep(0.8)
        stands, before = trial.place(who), trial.place(ME)
        t.check(f"{name} stands on it", stands and abs(stands[1] - before[1] - e.height) < 0.1, f"{stands[1] - before[1]:.2f} blocks above its feet, and it is {e.height:g} high" if stands else "gone")
        trial.cmd(f"mcfa push {ME} 3 0 0")
        lab.hitch(hitch) if hitch else None
        _rest(1.5)
        trial.until(lambda: abs((trial.place(who)[0] - stands[0]) - (trial.place(ME)[0] - before[0])) < 0.25, 2)       # a busy computer runs behind
        after, there = trial.place(ME), trial.place(who)
        went, along = after[0] - before[0], there[0] - stands[0]
        t.check(f"and {name} goes along", went > 0.3 and abs(along - went) < 0.25, f"it goes {went:.2f} blocks, {name} {along:.2f}")
    trial.cmd(f"mcfa remove {pig}", f"gamemode spectator {lab.VIEWER}")


def _reddest(kind: str, seconds: float = 0.5) -> int:
    """How red a player sees it, at most, during this time."""
    most, end = 0, lab.now() + seconds
    while lab.now() < end:
        most = max(most, (trial.find_entity(kind) or {}).get("hurt", 0))
        lab.sleep(0.03)
    return most


def _thing(t, kind, e):
    """Not alive: a blow does not turn it red, it pushes nobody, nobody pushes it, and it breaks only when it has health."""
    if any(b.type == "mcforall:on" and (b.params["event"] in ("hurt", "near") or b.params["event"] == "every" and b.params["gone"]) for b in e.behavior):          # that would move or change it, and has its own check, or it is gone
        return
    trial.clear()
    trial.cmd(f"effect give {lab.VIEWER} minecraft:resistance 60 4 true", f"gamemode survival {lab.VIEWER}")
    _summon(kind)
    trial.until(lambda: trial.find_entity(kind), 5)
    _rest(1.5)
    start = trial.place(ME)
    if not start:
        return trial.cmd(f"gamemode spectator {lab.VIEWER}")              # it burst when it landed
    trial.cmd(f"tp {lab.VIEWER} {start[0] + 0.2} {G} {start[2] + 0.1}")
    lab.sleep(0.4)
    stood = trial.place(lab.VIEWER)
    _rest(1.2)
    pushed, moved = math.dist(stood, trial.place(lab.VIEWER)), math.dist(start, trial.place(ME) or start)
    trial.cmd(f"gamemode spectator {lab.VIEWER}", f"tp {lab.VIEWER} {start[0]} {G + 1} {start[2] - max(4, e.width * 2)} 0 10")
    if not e.seats:
        t.check("pushes nobody, and nobody pushes it", pushed < 0.05 and (moved < 0.05 or any(b.params.get("pushed") or b.params.get("hang") for b in e.behavior)), f"player {pushed:.2f}, it {moved:.2f} blocks")
    before = trial.number(ME, "Health")
    trial.cmd(f"damage {ME} 1 minecraft:player_attack by {lab.VIEWER}")
    if trial.sees("that it does not turn red"):
        red = _reddest(kind)
        t.check("does not turn red", red == 0, f"{red} ticks" if red else "")
    if e.health is None and any(b.type == "mcforall:on" and b.params["event"] == "hit" and (b.params["gone"] or b.params["become"]) for b in e.behavior):
        pass                                                              # it breaks because it says so
    elif e.health is None:
        if any(b.params.get("life") for b in e.behavior):                 # its own time may be up by now
            _summon(kind)
            trial.until(_there, 5)
        trial.cmd(f"damage {ME} 1000 minecraft:generic")
        lab.sleep(0.3)
        t.check("nothing breaks it", _there())
    elif e.health > 1:
        t.check("a blow counts", trial.until(lambda: trial.number(ME, "Health") < before, 2) is not None, f"{before:g} to {trial.number(ME, 'Health'):g}")
        lab.sleep(0.6)
        trial.cmd(f"kill {ME}" if any(b.type == "mcforall:on" and b.params["event"] == "dying" for b in e.behavior) else f"damage {ME} 100000 minecraft:generic")
        t.check("and it breaks", trial.until(lambda: not _there(), 4) is not None)
    trial.cmd(f"effect clear {lab.VIEWER}")


def _runs(t, kind, e):
    """With a clip for each: it walks when it goes slowly, and runs when it goes fast."""
    clips, walk, run = list(e.model.clips), *(e.model.clips[e.moves[k]] for k in ("walk", "run"))
    turn = (walk.speed * run.speed) ** 0.5 if walk.speed else run.speed / 2
    for clip, other, speed in ((walk, run, turn * 0.7), (run, walk, turn * 1.35)):
        trial.clear()
        _summon(kind, at=(0.5, G, -11.5))
        trial.until(_there, 3)
        trial.until(lambda: abs((trial.place(ME) or [0, 0, 0])[1] - G) < 0.05, 3)
        trial.cmd(f"attribute {ME} minecraft:movement_speed base set {(speed / 43) ** 0.5:.3f}")
        seen = []
        for _ in range(40):                              # said again and again, or it goes for a stroll of its own, which is slower
            trial.cmd(f"mcfa go {ME} 0.5 {G} 12")
            at, v = trial.place(ME), trial.find_entity(kind)
            if at and v and at[2] > -8.5:                 # it takes some blocks to get going
                seen.append(v["base"])
            if at and at[2] > 8:
                break
            lab.sleep(0.1)
        most = max(set(seen), key=seen.count) if (seen := [b for b in seen if b in (clips.index(walk.name), clips.index(run.name))]) else -1
        t.check(f"{clip.name}s at {speed:.1f} blocks per second", most == clips.index(clip.name) and seen.count(clips.index(other.name)) < 0.4 * len(seen), [clips[b] for b in seen][:12])


def _creature(t, kind, e, types):
    _summon(kind, ",NoAI:1b")
    trial.until(lambda: trial.find_entity(kind), 3)
    before = trial.number(ME, "Health")
    trial.cmd(f"damage {ME} 1 minecraft:generic")
    red = _reddest(kind) if trial.sees("that a blow turns it red") else None
    t.check("feels a blow", trial.until(lambda: trial.number(ME, "Health") < before, 2) is not None and red != 0, f"{before:g} to {trial.number(ME, 'Health'):g}" + (f", red for {red} ticks" if red is not None else ""))
    _summon(kind)
    _rest(3)
    at = trial.place(ME)
    if any(b.type == "mcforall:on" and b.params["event"] in ("every", "when", "spawn") and (b.params["gone"] or b.params["become"]) for b in e.behavior) and not at:
        return                                             # it went away as it should
    t.check("lives by itself for a while", len(at) == 3 and all(abs(v) < 1e3 for v in at) and at[1] > G - 0.1, [round(v, 1) for v in at])
    led = "mcforall:mind" in types
    if "mcforall:fly" in types and led:
        print("not checked: that it takes off and lands when that is asked, for its mind decides", flush=True)
    elif "mcforall:fly" in types:
        trial.cmd(f"mcfa fly {ME} up")
        up = trial.until(lambda: (p := trial.place(ME)) and p[1] > G + 2, 10)
        trial.cmd(f"execute as {ME} at @s run mcfa go @s ~ ~-1 ~", f"mcfa fly {ME} down")      # an old order may not stop a landing
        down = trial.until(lambda: (p := trial.place(ME)) and abs(p[1] - G) < 0.05, 25)
        t.check("takes off and lands", bool(up and down), [round(v, 1) for v in trial.place(ME)])
    if "mcforall:fly" in types:
        _summon(kind)
        trial.cmd(f"execute as {ME} at @s run tp @s ~ {G + 40} ~")
        caught = trial.until(lambda: trial.number(ME, "mcforall_flying") == 1 and trial.place(ME)[1], 4)
        t.check("catches itself with its wings when it falls", bool(caught) and caught > G + 15, f"at {trial.place(ME)[1] - G:.0f} blocks above the ground")
    if not led and any(b.type == "mcforall:fly" and b.params["takeoff"] for b in e.behavior):
        _summon(kind)
        _rest(1)
        trial.cmd(f"mcfa fly {ME} up", f"mcfa fly {ME} down")                                 # it is still taking off then
        t.check("comes down when that is asked as it takes off", trial.until(lambda: (p := trial.place(ME)) and p[1] > G + 1, 6) is not None
                and trial.until(lambda: abs(trial.place(ME)[1] - G) < 0.05, 3) is not None)          # later it may land by its own will
    trial.cmd(f"kill {ME}")
    longest = max((c.length for n, c in e.model.clips.items() if e.death_clip and n.startswith(e.death_clip)), default=0)
    t.check("dies and is gone", trial.until(lambda: not _there(), 4 + longest))


def _few(names: list, kinds, lasts) -> list:
    """Of these the quickest that together have one of every kind. kinds: what a name has. lasts: how long it takes."""
    out, had = [], set()
    for n in sorted(names, key=lasts):
        if kinds(n) - had:
            out.append(n)
            had |= kinds(n)
    return out


def _effects(t, mod: Mod, few: bool = False):
    """few: of what is done to a screen or a player only one of every kind, for that takes seconds each."""
    names = [n for n in mod.effects if n not in mod.inner]
    if not names:
        return
    t.section(f"effects of {mod.id}")
    trial.clear()
    trial.look(0.5, G + 4, -14, (0.5, G + 2, 0.5), floor=False)
    trial.until(lambda: lab.client_view()["effects"] == 0, 15)
    for name in names:
        effect, before = mod.effects[name], lab.client_view()["effects_started"]
        trial.cmd(f"mcfa effect {mod.id}:{name} 0.5 {G + 0.5} 0.5")
        shown = trial.until(lambda: lab.client_view()["effects_started"] > before, 2, 0.05) if effect.emitters else True
        flies = trial.until(lambda: _status()["rubble"] > 0, 2, 0.05) if effect.of(Rubble) else True
        t.check(name, bool(shown and flies), "" if shown and flies else "no particles" if not shown else "no rubble")
    loose = next((n for n in names if mod.effects[n].of(Rubble) and all(r.block is None for r in mod.effects[n].of(Rubble))), None)
    if loose:
        trial.until(lambda: _status()["rubble"] == 0, 20, 0.3)
        trial.cmd(f"mcfa effect {mod.id}:{loose} 0.5 {G + 60} 0.5")
        t.check(f"{loose} high in the air breaks no blocks that are not there", trial.until(lambda: _status()["rubble"] > 0, 1.5, 0.05) is None, _status()["rubble"])
    screens = [n for n in names if any(p.SCREEN for p in mod.effects[n].parts)]
    pulls, lasts = names, lambda n: mod.effects[n].over()
    if few:
        screens = _few(screens, lambda n: {k for p in mod.effects[n].parts if p.SCREEN for k in (p.kind, *(["film"] if {"camera", "safe"} <= {q.kind for q in mod.effects[n].parts} else []))}, lasts)
        pulls = _few(names, lambda n: {p.way for p in mod.effects[n].of(Force) if "players" in p.what}, lasts)
    _screens(t, mod, screens)
    longest = max(max([e.lasts(), *(r.start + r.life for r in e.of(Rubble))]) for e in (mod.effects[n] for n in names))
    for name in pulls:
        _pulls(t, f"{mod.id}:{name}", mod.effects[name])
    t.check("and they end", trial.until(lambda: lab.client_view()["effects"] == 0 and _status()["rubble"] == 0, longest + 8, 0.3), _status())


def _pulls(t, name: str, effect):
    """A real player on the ground comes along with a force, about as fast as was asked. Their own game moves them, so it takes other code than a creature."""
    forces = sorted((p for p in effect.of(Force) if p.way in ("away", "towards") and "players" in p.what), key=lambda p: p.start)
    if not forces:
        return
    f, into = forces[0], forces[0].way == "towards"
    lasts = min([f.seconds, 1.2, *(p.start - f.start for p in forces[1:])])
    far = min(f.radius * 0.6, 6) if into else min(1.5, f.radius / 3)
    speed = f.speed * (1 - (far / f.radius) ** 2)
    want = min(0.45 * speed * lasts if f.seconds else 0.05 * speed, far - 1 if into else f.radius * 0.8 - far)
    if any(p.way == "around" for p in effect.of(Force)):     # then it ends in a circle around the middle
        want = min(want, 0.6)
    if want < 0.3 or f.seconds and lasts < 0.5 or not trial.sees(f"that {name} moves a player"):             # too little to see
        return
    trial.cmd(f"gamemode survival {lab.VIEWER}", f"effect give {lab.VIEWER} minecraft:resistance 30 4 true", f"tp {lab.VIEWER} 0.5 {G} {0.5 - far:.2f} 0 0")
    lab.wake(f.start + lasts + 3)
    lab.sleep(0.6)
    trial.cmd(f"mcfa effect {name} 0.5 {G + 0.5} 0.5")
    most, until = 0.0, lab.now() + f.start + lasts + (0.7 if f.seconds else 3)     # one blow either reaches them or not, also a client that is slow just then
    while lab.now() < until and (f.seconds or most < want):
        x, _, z = trial.place(lab.VIEWER)
        most = max(most, (far - math.hypot(x - 0.5, z - 0.5)) * (1 if into else -1))
    t.check(f"{name} moves a player {f.way}", most >= want, f"{most:.1f} blocks, at least {want:.1f} expected")
    trial.cmd(f"gamemode spectator {lab.VIEWER}", f"effect clear {lab.VIEWER}")
    _rest(max(p.start + p.seconds for p in effect.of(Force)) - f.start - min(lasts, f.seconds))       # or the next one feels it too


# How to see on the client that a part is there. Java has no tips, touch controls or paper doll
SEEN = {
    "shake": lambda p, s, v: s["shakes"],
    "fade": lambda p, s, v: s["covered"] > 0,
    "camera": lambda p, s, v: s["film"],
    "view": lambda p, s, v: s["film"] or s["view"].startswith(VIEWS[p.of]),
    "lock": lambda p, s, v: s["no_look"] >= p.look and s["no_walk"] >= p.walk,
    "hide": lambda p, s, v: set(p.what) - {"tips", "touch", "paper_doll"} <= set(s["hidden"]),
    "haze": lambda p, s, v: v["fog"] > 0.5,
}


def _screens(t, mod: Mod, names: list[str]):
    """Every part that belongs to the screen is there at its moment for whom it is about, and the player has everything back at the end."""
    if not names or not trial.sees(f"what {', '.join(names)} does on the screen"):
        return
    def calm():
        v = lab.client_view()
        return v["fog"] < 0.1 and not any(v["screen"][k] for k in v["screen"] if k != "view")
    trial.until(calm, max([mod.effects[n].over() for n in names], default=0) + 6, 0.2)          # they were played for everybody just now
    before = lab.client_view()["screen"]["view"]
    for name in names:
        effect = mod.effects[name]
        left = {p.kind: p for p in effect.parts if p.kind in SEEN}
        trial.cmd(f"execute as {lab.VIEWER} at @s run mcfa effect {mod.id}:{name} ~ ~ ~")

        def all_came():
            v = lab.client_view()
            for kind in [k for k, p in left.items() if SEEN[k](p, v["screen"], v)]:
                del left[kind]
            return not left
        t.check(f"{name} on the screen", trial.until(all_came, effect.over() + 2, 0.05), f"never seen: {', '.join(left)}" if left else "")
        back = trial.until(lambda: calm() and lab.client_view()["screen"]["view"] == before, effect.over() + 6, 0.2)
        t.check("  and all is given back", back, "" if back else str(lab.client_view()["screen"]))
    for name in [n for n in names if {"camera", "safe"} <= {p.kind for p in mod.effects[n].parts}][:1]:
        hurt = lambda: trial.cmd(f"damage {lab.VIEWER} 4 minecraft:generic")
        trial.cmd(f"gamemode survival {lab.VIEWER}", f"execute as {lab.VIEWER} at @s run mcfa effect {mod.id}:{name} ~ ~ ~")
        begun = trial.until(lambda: lab.client_view()["screen"]["film"], mod.effects[name].over(), 0.05)
        health = trial.number(lab.VIEWER, "Health")
        hurt()
        t.check(f"nothing hurts who is in {name}", begun and trial.number(lab.VIEWER, "Health") >= health)
        trial.cmd(f"mcfa release {lab.VIEWER}")
        t.check("  /mcfa release gives everything back at once", trial.until(calm, 1.5, 0.1), str(lab.client_view()["screen"]))
        hurt()
        t.check("  and then a blow counts again", trial.until(lambda: trial.number(lab.VIEWER, "Health") < health, 1, 0.1))
        trial.cmd(f"effect give {lab.VIEWER} minecraft:instant_health 1 5", f"gamemode spectator {lab.VIEWER}")


def _fogs(t, mod: Mod, few: bool = False):
    """few: only the one that comes soonest."""
    if not mod.fogs:
        return
    t.section(f"fog of {mod.id}")
    trial.look(0.5, G + 2, 0.5, (0.5, G + 1.5, 9), floor=False)
    for name, fog in sorted(mod.fogs.items(), key=lambda f: f[1].blend)[:1] if few else mod.fogs.items():
        trial.cmd(f"mcfa fog place mcfa_test {mod.id}:{name} -9 {G - 1} -9 9 {G + 9} 9")
        came = trial.until(lambda: lab.client_view()["fog"] > 0.9, fog.blend + 4)
        trial.cmd("mcfa fog remove mcfa_test")
        went = trial.until(lambda: lab.client_view()["fog"] < 0.1, fog.blend + 4)
        t.check(f"{name} comes and goes", bool(came and went))


GROUNDS = ("dirt", "grass_block", "stone", "sand", "farmland", "netherrack", "soul_sand", "end_stone", "deepslate", "gravel", "oak_log", "terracotta")
AT = f"0 {G} 1"                                              # where the block stands that is tried, and what is under and beside it
UNDER, BESIDE = f"0 {G - 1} 1", f"1 {G} 1"


def _middle(b, stage: int) -> tuple:
    """A place to aim at: the middle of the largest box that stops a player."""
    x0, y0, z0, x1, y1, z1 = max(b.shapes[stage], key=lambda s: (s[3] - s[0]) * (s[4] - s[1]) * (s[5] - s[2]))
    return (x0 + x1) / 2, G + (y0 + y1) / 2, 1 + (z0 + z1) / 2


def _is(what: str) -> bool:
    return trial.passed(f"execute if block {AT} {what}")


def _thing_of(mod: Mod, name: str) -> str:
    """An item as commands write it, also one of this mod."""
    return f'{BASE}[custom_data={{mcforall_item:"{item_id(mod, name)}"}}]' if _own(mod, name) else item_id(mod, name)


def _fell(mod: Mod, name: str, count: int = 0) -> bool:
    """Whether it lies somewhere, and if asked: so many of it."""
    n = f"count:{count}," if count else ""
    if _own(mod, name):
        return trial.passed(f'execute if entity @e[type=item,nbt={{Item:{{{n}components:{{"minecraft:custom_data":{{mcforall_item:"{item_id(mod, name)}"}}}}}}}}]')
    return trial.passed(f'execute if entity @e[type=item,nbt={{Item:{{{n}id:"{item_id(mod, name)}"}}}}]')


def _block(t, mod: Mod, b):
    """A block with a real player: put down, seen, mined, grown, filled, and everything that happens to it."""
    from ..export.blocks import block_id
    me, steps = f"{mod.id}:{b.name}", len(b.looks)
    t.section(f"{me} (block)")

    def fresh(stage: "int | None" = None, more: str = ""):
        trial.cmd(f"setblock {AT} air", "kill @e[type=item]", f"setblock {AT} {me}" + (f"[stage={stage}]" if stage is not None and steps > 1 else "") + more)
    trial.clear()
    trial.cmd(f"gamemode survival {lab.VIEWER}", f"effect clear {lab.VIEWER}", "time set noon", f"fill -3 {G} -1 3 {G + 3} 4 air", "gamerule natural_health_regeneration false")
    for ground in b.ground and GROUNDS:
        trial.cmd(f"setblock {UNDER} minecraft:{ground}")
        if any(trial.passed(f"execute if block {UNDER} {n if n[0] == '#' else block_id(mod, n)}") for n in b.ground):
            break
    trial.look(0.5, G + 1.62, -1.5, (0.5, G, 1.5), floor=False)
    _hold(mod, b.name)
    lab.sleep(0.4)
    changes = any(d.params["event"] == "placed" and d.params["become"] for d in b.does)
    trial.click(3)
    if not changes:
        down = trial.until(lambda: _is(me + ("[facing=north]" if b.turns else "")), 3) is not None
        t.check("a player puts it down", down, "" if down else f"{b.name} is not there" + (", or looks the wrong way" if b.turns else ""))
        t.check("  and has one less", trial.until(lambda: not trial.passed(f"execute if items entity {lab.VIEWER} weapon.mainhand *"), 2) is not None)
    _beside(t, mod, b, me, fresh)
    if b.ground:
        fresh()
        trial.cmd(f"setblock {UNDER} minecraft:glass")
        t.check("falls without its ground", trial.until(lambda: _is("air"), 3) is not None)
        trial.cmd(f"setblock {UNDER} minecraft:{ground}")
    wrong = []
    for i in range(1 if b.makes else steps):                       # a machine that has nothing to do goes back to its first look; it is seen at work further on
        fresh(i)
        trial.look(0.5, G + 1.62, -1.0, _middle(b, i), floor=False)
        if trial.until(lambda: me in (seen := lab.client_view().get("block") or "") and (steps == 1 or f"stage={i}" in seen), 3) is None:
            wrong.append(b.file(i))
    t.check(f"players see {'it' if steps == 1 or b.makes else f'its {steps} looks'}", not wrong, wrong or "")
    if (light := b.light[0 if b.makes else -1]) > 6:
        t.check(f"it gives light {light}", trial.until(lambda: abs(lab.client_view()["light"] - (light - 3)) <= 2, 3) is not None, lab.client_view()["light"])
    if b.power:
        fresh()
        trial.cmd(f"setblock {BESIDE} minecraft:redstone_lamp")
        t.check("it gives power", trial.passed(f"execute if block {BESIDE} minecraft:redstone_lamp[lit=true]"))
        trial.cmd(f"setblock {BESIDE} air")
    if b.grows:
        fresh(0)
        if b.grows.bone_meal:
            _hold(mod, "minecraft:bone_meal")
            lab.sleep(0.4)
            trial.click(3)
            t.check("bone meal helps it", trial.until(lambda: not _is(f"{me}[stage=0]"), 3) is not None)
        fresh(0)
        trial.cmd("gamerule random_tick_speed 3000")
        trial.until(lambda: not _is(f"{me}[stage=0]"), 8)
        t.check("it grows by itself", not _is(f"{me}[stage=0]"))
        trial.cmd("gamerule random_tick_speed 3")
    _mined(t, mod, b, me, fresh)
    if b.holds:
        _holds(t, mod, b, me, fresh)
    for i, d in enumerate(b.does):
        _block_does(t, mod, b, me, fresh, d.params)
    if b.wild:
        trial.cmd(f"fill -8 {G + 3} -8 8 {G + 15} 8 {'minecraft:air' if b.wild.patch else 'minecraft:stone' if 'minecraft:stone' in b.wild.inside else b.wild.inside[0].lstrip('#')}")
        spot = f"0 {G} 1" if b.wild.patch else f"0 {G + 9} 0"
        if b.wild.patch:
            trial.cmd(f"setblock {AT} air")
        if not b.wild.patch and b.wild.inside[0][0] == "#":
            print("not checked: how it lies in the ground, because that is a tag", flush=True)
        else:
            for _ in range(5):                                              # a small vein may come to nothing by chance
                said = trial.cmd(f"place feature {me} {spot}")[0]
                if "Failed" not in said:
                    break
            n = re.search(r"\d+", trial.cmd(f"fill -8 {G} -8 8 {G + 15} 8 air replace {me}")[0])
            t.check("the land can have it", bool(n) and int(n[0]) > 0, said)
        trial.cmd(f"fill -8 {G + 3} -8 8 {G + 15} 8 air")
    trial.cmd(f"fill -3 {G} -1 3 {G + 3} 4 air", f"fill -3 {G - 1} -1 3 {G - 1} 5 minecraft:grass_block", "kill @e[type=item]", f"clear {lab.VIEWER}", f"effect clear {lab.VIEWER}",
              f"gamemode spectator {lab.VIEWER}", "gamerule natural_health_regeneration true")
    trial.clear()


def _beside(t, mod: Mod, b, me: str, fresh):
    """What it takes besides its own place, and how it goes with others there."""
    from ..export.blocks import forms
    from ..model import pieces
    if b.large:
        cells, there = pieces.cells(b.span), {}
        for when, _, turn in forms(b)[1]:
            if turn == 0:
                there.setdefault(int(when.get("stage", 0)), []).append(int(when["part"]))
        for stage, parts in there.items():
            if b.makes and stage:                          # it rests again at once
                continue
            fresh(stage)
            at = {n: "{} {} {}".format(cells[n][0], G + cells[n][1], cells[n][2] + 1) for n in parts}
            missing = [n for n in parts if not trial.passed(f"execute if block {at[n]} {me}[part={n}]")]
            t.check(f"it is there with all {len(parts)} parts" + (f", in look {stage}" if len(there) > 1 else ""), not missing, missing or "")
            trial.cmd(f"setblock {at[parts[-1]]} air destroy")
            left = [n for n in parts if trial.passed(f"execute if block {at[n]} {me}")]
            t.check("  and they go together", not left, left or "")
            if b.drops is None:
                t.check("  and give one of it", trial.until(lambda: _fell(mod, b.name, 1), 2) is not None)
    if b.joins:
        fresh()
        way = next((n for n, _ in b.joins.pieces if n in ("side", "edge", "corner")), None)
        at, says = (f"{BESIDE}", "east") if way else (f"0 {G + 1} 1", "up")
        trial.cmd(f"setblock {at} {me}")
        joined = trial.until(lambda: _is(f"{me}[{says}=true]"), 2) is not None
        t.check("it joins its neighbor", joined and trial.passed(f"execute if block {at} {me}[{'west' if way else 'down'}=true]"))
        trial.cmd(f"setblock {at} air")
        t.check("  and is alone again without it", trial.until(lambda: _is(f"{me}[{says}=false]"), 2) is not None)
    if b.corners:
        for z, what in ((2, "outer"), (0, "inner")):       # it goes up to the south
            fresh()
            trial.cmd(f"setblock 0 {G} {z} {me}[facing=east]")
            t.check(f"it has an {what} corner", trial.until(lambda: _is(f"{me}[shape={what}_left]") or _is(f"{me}[shape={what}_right]"), 2) is not None)
            trial.cmd(f"setblock 0 {G} {z} air")
    if b.flips:
        trial.cmd(f"setblock {AT} air", f"setblock 0 {G + 2} 1 minecraft:stone")
        trial.look(0.5, G + 1.62, -1.0, (0.5, G + 2, 1.3), floor=False)
        _hold(mod, b.name)
        lab.sleep(0.4)
        trial.click(3)
        t.check("it hangs upside down", trial.until(lambda: trial.passed(f"execute if block 0 {G + 1} 1 {me}[half=top]"), 3) is not None)
        trial.cmd(f"setblock 0 {G + 1} 1 air", f"setblock 0 {G + 2} 1 air")


def _mined(t, mod: Mod, b, me: str, fresh):
    """With the tool that it asks for, and without one that is good enough."""
    fresh(len(b.looks) - 1 if b.grows else None)
    trial.look(0.5, G + 1.62, -1.0, _middle(b, -1), floor=False)
    kinds = ("wood", "stone", "iron", "diamond")
    named = lambda kind, tool: f"minecraft:{'wooden' if kind == 'wood' else kind}_{tool}"                              # noqa: E731
    tool = named(b.level or "diamond", b.tool) if b.tool else None                                                     # just good enough
    worse = named(kinds[kinds.index(b.level) - 1], b.tool) if b.level and b.level != "wood" else None                  # and just not
    sure = [b.name] if b.drops is None else [d.item for d in b.drops if d.chance >= 1 and d.least >= 1]
    if b.hardness > 100:
        print("not checked: mining it, which takes too long", flush=True)
        return
    trial.cmd(f"effect give {lab.VIEWER} minecraft:haste 60 20 true")
    for hand, gives in ((tool, True), (worse, False)) if b.level else ((tool, True),):
        fresh(len(b.looks) - 1 if b.grows else None)
        _hold(mod, hand)
        lab.sleep(0.7)
        if b.hardness < 0:
            trial.press(1.5, 1)
            t.check("nobody breaks it", not _is("air"))
            break
        for _ in range(8):
            trial.press(min(8.0, 0.3 + b.hardness * (0.5 if gives else 1.5)), 1)          # 5 seconds for each hardness with the wrong thing, and a fifth of that in this haste
            if not _is(me):
                break
        broken = not _is(me)
        if gives:
            t.check(f"a player mines it{' with a ' + tool.partition(':')[2] if tool else ''}", broken)
            missing = [n for n in sure if trial.until(lambda: _fell(mod, n), 1) is None and not trial.until(lambda: _has(mod, n), 1)]
            t.check(f"  and gets {', '.join(sure) or 'nothing for sure'}", not missing, missing or "")
        else:
            lab.sleep(0.5)
            t.check("  but nothing with a worse tool", broken and not any(_fell(mod, n) or _has(mod, n) for n in sure))
    trial.cmd(f"effect clear {lab.VIEWER} minecraft:haste", f"fill -3 {G - 1} 2 3 {G - 1} 5 minecraft:grass_block")          # what it went on to dig behind a thin one


def _has(mod: Mod, name: str) -> bool:
    what = f'*[custom_data~{{mcforall_item:"{item_id(mod, name)}"}}]' if _own(mod, name) else item_id(mod, name)
    return trial.passed(f"execute if items entity {lab.VIEWER} container.* {what}")


def _holds(t, mod: Mod, b, me: str, fresh):
    """It opens, keeps things, drops them when it breaks, and makes out of them what it should."""
    if not any(d.params["event"] == "used" for d in b.does):
        fresh()
        _hold(mod, None)
        lab.sleep(0.4)
        trial.click(3)
        t.check("it opens", trial.until(lambda: len(trial.screen()["slots"]) >= b.holds, 3) is not None, trial.screen()["kind"])
        trial.close()
    fresh()
    trial.cmd(f"item replace block {AT} container.{b.holds - 1} with minecraft:amethyst_shard 3")
    t.check(f"it has {b.holds} places", trial.passed(f"execute if items block {AT} container.{b.holds - 1} minecraft:amethyst_shard"))
    trial.cmd(f"setblock {AT} air destroy")
    t.check("  and what is in it falls out", trial.until(lambda: _fell(mod, "minecraft:amethyst_shard"), 2) is not None)
    screen = mod.menus.get(b.menu)
    places = [i for i, (_, s) in enumerate(screen.slots()) if not s.out] if screen else list(range(b.holds))
    fits = [screen.slots()[i][1].only if screen else [] for i in places]
    burns = next((n for n in b.fuel if n[0] != "#"), None)
    for p in (m.params for m in b.makes):
        fresh()
        free = dict(zip(places, fits))

        def into(name, n):
            for i in sorted(free, key=lambda i: (name not in free[i], i)):          # first the place that is meant for it
                if not free[i] or name in free[i]:
                    del free[i]
                    trial.cmd(f"item replace block {AT} container.{i} with {_thing_of(mod, name)} {n}")
                    return
        if b.fuel and burns is None:
            print(f"not checked: what {b.name} makes, because its fuel is only named by tags", flush=True)
            break
        if burns:
            into(burns, 1 + math.ceil(p["seconds"] / b.fuel[burns]))
        for name, n in zip(p["of"], p["counts"]):
            into(name, n)
        if len(b.looks) == 2 and p["seconds"] >= 1:
            t.check("  it is seen at work", trial.until(lambda: _is(f"{me}[stage=1]"), 2, 0.05) is not None)
        if p["seconds"] > 5:
            trial.skip(math.ceil(p["seconds"] * 20))
        made = f'*[custom_data~{{mcforall_item:"{item_id(mod, p["gives"])}"}}]' if _own(mod, p["gives"]) else item_id(mod, p["gives"])
        t.check(f"makes {p['gives']}", trial.until(lambda: trial.passed(f"execute if items block {AT} container.* {made}"), 10) is not None)
        if len(b.looks) == 2:
            t.check("  and rests after that", trial.until(lambda: _is(f"{me}[stage=0]"), 3) is not None)


def _screen_of(mod: Mod, name: str) -> bool:
    """Whether a screen is open."""
    m = mod.menus.get(name.removeprefix(f"{mod.id}:"))
    s = trial.screen()
    return s["kind"] == "Container" and (m is None or s["title"] == m.title["en_us"])


def _opens(mod: Mod, name: str):
    """A test that a screen opens, which closes it again: with one open nobody can do anything else."""
    done = []

    def test() -> bool:
        if not done and _screen_of(mod, name):
            trial.close()
            done.append(True)
        return bool(done)
    return test


def _menu(t, mod: Mod, m):
    """A screen with a real player: what is in it, what its buttons do, and where things can go."""
    me = f"{mod.id}:{m.name}"
    t.section(f"{me} (screen)")
    trial.clear()
    trial.cmd(f"gamemode survival {lab.VIEWER}", f"clear {lab.VIEWER}", f"effect clear {lab.VIEWER}")
    trial.tp(lab.VIEWER, 0.5, G, 0.5)

    def opened() -> bool:
        trial.cmd(f"mcfa menu {me} {lab.VIEWER}")
        return trial.until(lambda: _screen_of(mod, m.name), 4) is not None

    def name(x: int, y: int) -> str:
        return trial.screen()["slots"][y * 9 + x][0]
    if not t.check("it opens", opened(), trial.screen()["title"]):
        return
    seen = {}
    for i, p in enumerate(p for p in m.parts if p.kind != "slot"):
        when = condition(mod, p.when)
        for other in seen.get(p.cells[0], ()):                                          # one that comes first at the same place
            trial.cmd(*trial.meet(None, other, False))
        trial.cmd(*trial.meet(None, when))
        lab.sleep(0.4)                                                                 # two parts at one place may have the same words: what stands there has to be the new one
        seen.setdefault(p.cells[0], []).append(when)
        text = trial.plain(p.title) if p.title else ""
        if text:
            t.check(f"{p.kind} {text!r} is there", trial.until(lambda: text in name(*p.cells[0]), 3) is not None, name(*p.cells[0]))
        if p.value and "." in p.value and p.most.isdigit():
            for n in (0, int(p.most)):
                trial.cmd(f"execute as {lab.VIEWER} run mcfa score {whole_name(mod, p.value)} {n}")
                lab.sleep(0.3)
                trial.cmd(*trial.meet(None, when))
        if p.kind != "button":
            continue
        for d in p.does:
            if not p.when and d.params["when"]:
                _allow(mod, d.params)
        said = {}
        rare = [d for d in p.does if d.params["chance"] < 0.2 or any(d.params[k] for k in ("biome", "structure", "area", "dimension"))]
        if rare:
            print(f"not checked: a click on {text!r}, which is rare or asks for another place", flush=True)
            continue
        if p.costs:
            trial.cmd(f"clear {lab.VIEWER}")
            trial.push(slot=p.cells[0][1] * 9 + p.cells[0][0])
            lab.sleep(0.3)
            _give(mod, *p.costs)
            lab.sleep(0.3)
        for d in p.does:
            said |= _outcomes(mod, d.params, lab.VIEWER)
            if d.params["drop"]:
                said[f"drop {d.params['drop'][0]}"] = lambda n=d.params["drop"][0]: _has(mod, n)
        if p.closes:
            said["close"] = lambda: trial.screen()["kind"] == ""
        trial.push(slot=p.cells[0][1] * 9 + p.cells[0][0])
        late, end = dict(said), lab.now() + 5
        while late and lab.now() < end:
            late = {what: test for what, test in late.items() if not test()}
            lab.sleep(PAUSE * bool(late))
        if said:
            t.check(f"  a click: {', '.join(said)}", not late, f"not: {', '.join(late)}" if late else "")
        if p.costs:
            t.check(f"  and it costs {p.costs[0]}", trial.until(lambda: not _has(mod, p.costs[0]), 2) is not None)
        if not _screen_of(mod, m.name):
            opened()
    t.check("nobody can take a picture out of it", not trial.passed(f"execute if items entity {lab.VIEWER} container.* *[custom_data~{{mcforall_screen:1b}}]"))
    for k, ((x, y), p) in enumerate(m.slots()):
        if p.out or any(q is p for _, q in m.slots()[:k]):
            continue
        thing = next((n for n in p.only if n[0] != "#"), None if p.only else "minecraft:amethyst_shard")
        if thing is None:
            continue
        trial.cmd(f"clear {lab.VIEWER}")
        _give(mod, thing, 1)
        slots = trial.until(lambda: [i for i, s in enumerate(trial.screen()["slots"]) if s[0] and i >= m.rows * 9], 3)
        if not t.check(f"{thing} goes in", slots is not None and (trial.push(slot=slots[0], key="shift") or trial.until(lambda: not _has(mod, thing), 3) is not None)):
            continue
        trial.close()
        if m.keeps:
            opened()
            t.check("  and is still there later", trial.until(lambda: any(s[0] for (a, b), _ in m.slots() for s in [trial.screen()["slots"][b * 9 + a]]), 3) is not None)
        else:
            t.check("  and comes back when it closes", trial.until(lambda: _has(mod, thing), 3) is not None)
            opened()
    if m.keeps:                                                                      # leave nothing in there
        for (x, y), _ in m.slots():
            if trial.screen()["slots"][y * 9 + x][0]:
                trial.push(slot=y * 9 + x, key="shift")
    trial.close()
    trial.cmd(f"clear {lab.VIEWER}")


def _music(t, mod: Mod, m):
    """Music as the client of a real player plays it: when it is asked for, when its moment comes, by a creature and out of a jukebox."""
    from ..export.items import item_id
    me, track = f"{mod.id}:{m.name}", f"{mod.id}:music.{m.name}.0" if m.tracks else None

    def now() -> dict:
        return lab.client_view()["music"]

    def plays() -> bool:
        return now()["still"] and now()["now"] == track
    t.section(f"{me} (music)")
    if not trial.sees("when it plays"):
        return
    trial.clear()
    trial.cmd(f"gamemode creative {lab.VIEWER}", f"clear {lab.VIEWER}", f"mcfa music stop {lab.VIEWER}", "time set noon")
    trial.tp(lab.VIEWER, 0.5, G, 0.5)
    trial.cmd(f"mcfa music {me} {lab.VIEWER}")
    t.check("it plays when somebody asks for it" if track else "it makes everything still", trial.until(plays, 6) is not None, now())
    if track:
        t.check("  and comes up", trial.until(lambda: now().get(track, 0) > 0.98, m.fade / SPEED + 4) is not None, now())
    trial.cmd(f"mcfa music stop {lab.VIEWER}")
    first = next((x for x in mod.pieces.values() if x.by_itself), None)
    far = m.places["structure"] or m.places["biome"] or m.places["area"] or m.places["dimension"] and "minecraft:overworld" not in m.places["dimension"]
    if m.by_itself and far:
        print(f"not checked: whether {me} plays by itself, because it asks for another place", flush=True)
    elif m.by_itself and first is m:
        trial.cmd(f"time set {'midnight' if m.time == 'night' else 'noon'}", *trial.meet(None, condition(mod, m.when)))
        t.check("it plays by itself when its moment is there", trial.until(plays, 8) is not None, now())
        if m.time or m.when:
            trial.cmd(f"time set {'noon' if m.time == 'night' else 'midnight'}" if m.time else "time set noon", *(trial.meet(None, condition(mod, m.when), False) if m.when else []))
            t.check("  and stops when that is over", trial.until(lambda: not plays(), 10) is not None, now())
    for e in mod.entities.values():
        b = next((b for b in e.behavior if b.type == "mcforall:music" and b.params["name"].removeprefix(f"{mod.id}:") == m.name), None)
        if b is None or b.params["when"]:
            continue
        trial.cmd("time set noon", f"gamemode survival {lab.VIEWER}", f"effect give {lab.VIEWER} minecraft:resistance 60 4 true")
        lab.sleep((100 if first else 90) / 20 / SPEED)
        _summon(f"{mod.id}:{e.name}", at=(0.5, G, min(8.0, b.params["within"] - 2)))
        if b.params["fight"]:
            trial.cmd(f"damage {ME} 1 minecraft:player_attack by {lab.VIEWER}")
        if t.check(f"{e.name} brings it", trial.until(plays, 8) is not None, now()):
            trial.cmd(f"mcfa remove {ME}")
            t.check("  and it stops a moment after it is gone", trial.until(lambda: not plays(), 10) is not None, now())
        trial.cmd(f"mcfa remove {ME}", f"gamemode creative {lab.VIEWER}", f"effect clear {lab.VIEWER}")
    for it in (i for i in mod.items.values() if i.disc and i.disc.removeprefix(f"{mod.id}:") == m.name):
        trial.cmd("time set noon", f"setblock {AT} minecraft:jukebox")
        trial.look(0.5, G + 1.62, -1.0, (0.5, G + 0.5, 1.5), floor=False)
        _hold(mod, it.name)
        lab.sleep(0.4)
        trial.click(3)
        t.check(f"a jukebox takes {it.name}", trial.until(lambda: trial.passed(f"execute if block {AT} minecraft:jukebox[has_record=true]"), 3) is not None)
        trial.cmd(f"setblock {AT} minecraft:air", "kill @e[type=item]", f"clear {lab.VIEWER}")
    trial.cmd("time set noon", f"mcfa music stop {lab.VIEWER}")


def _give(mod: Mod, name: str, count: int):
    from ..export.items import item_id
    trial.cmd(f"mcfa give {item_id(mod, name)} {lab.VIEWER} {count}" if _own(mod, name) else f"give {lab.VIEWER} {item_id(mod, name)} {count}")


def _block_does(t, mod: Mod, b, me: str, fresh, p: dict):
    """One block.on: let it happen, and see whether it does what it says."""
    from ..export.blocks import block_id
    event, last = p["event"], len(b.looks) - 1
    if p["chance"] < 0.2 or event == "every" and p["every"] > 20 or p["item"] and all(n[0] == "#" for n in p["item"]):
        print(f"not checked: on {event}, which " + ("is rare" if p["chance"] < 0.2 else "takes long" if event == "every" else "asks for a tag"), flush=True)
        return
    who = OTHER if p["radius"] else lab.VIEWER
    trial.cmd(f"gamemode survival {lab.VIEWER}", f"effect clear {lab.VIEWER}", f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true", f"setblock {BESIDE} air", f"kill {OTHER}",
              f"summon minecraft:cow 2.5 {G} 1.5 {{Tags:[\"mcfa_other\"]}}", f"attribute {OTHER} minecraft:movement_speed base set 0", f"attribute {OTHER} minecraft:max_health base set 200", f"data merge entity {OTHER} {{Health:100f}}")
    trial.look(0.5, G + 1.62, -1.0, _middle(b, 0), floor=False)
    _hold(mod, b.name if event == "placed" else next((n for n in p["item"] if n[0] != "#"), None) if event == "used" else None)
    if event == "used" and not p["item"]:                                            # an empty hand fits, as long as nothing before it asks for that
        lab.sleep(0.2)
    fresh(last - 1 if event == "grown" else last if b.grows else None) if event != "placed" else trial.cmd(f"setblock {AT} air", "kill @e[type=item]")
    if p["heal"]:
        trial.cmd(f"damage {who} 8 minecraft:generic")
    lab.sleep(0.7)
    _allow(mod, p)
    said, played = _outcomes(mod, p, who), lab.client_view()["effects_started"]
    if p["effect"]:
        said["effect"] = lambda: lab.client_view()["effects_started"] > played
    if p["become"]:
        said[f"become {p['become']}"] = lambda: _is(block_id(mod, p["become"]))
    if p["drop"]:
        said[f"drop {p['drop'][0]}"] = lambda: _fell(mod, p["drop"][0]) or _has(mod, p["drop"][0])
    if p["use"]:
        said["use"] = lambda: not _hand("damage=0") if p["use"] == "wear" else not trial.passed(f"execute if items entity {lab.VIEWER} weapon.mainhand *")
    late, tries = dict(said), 1 if p["chance"] >= 1 else math.ceil(math.log(0.001) / math.log(1 - p["chance"]))
    for _ in range(tries):
        if event in ("used", "placed"):
            trial.click(3)
        elif event == "stepped":
            trial.tp(lab.VIEWER, 0.5, G + b.shapes[-1][0][4] + 0.05 if b.solid else G, 1.5)
        elif event == "broken":
            trial.cmd(f"gamemode creative {lab.VIEWER}")
            trial.click(1)
        elif event in ("powered", "unpowered"):
            trial.cmd(f"setblock {BESIDE} minecraft:redstone_block")
            if event == "unpowered":
                lab.sleep(0.2)
                trial.cmd(f"setblock {BESIDE} air")
        elif event == "grown":
            trial.cmd("gamerule random_tick_speed 3000")
        end = lab.now() + (3 if tries == 1 else 0.6) + (p["every"] if event == "every" else 0)
        while late and lab.now() < end:
            late = {what: test for what, test in late.items() if not test()}
            lab.sleep(PAUSE * bool(late))
        if not late or p["become"] and not _is(me):
            break
        _rest(p["cooldown"])
    if event == "grown":
        trial.cmd("gamerule random_tick_speed 3")
    t.check(f"on {event}: {', '.join(said) or 'nothing to measure'}", not late, f"not: {', '.join(late)}" if late else "")
    trial.cmd(f"setblock {BESIDE} air", f"kill {OTHER}")


def _structure(t, mod, s):
    """Put every plan down as it is and look whether the game knows its blocks, its loot and who lives there; then let the game place it by itself."""
    from ..export.structures import connectors, own_block, pools
    own = f"{mod.id}:{s.name}"
    t.section(own)
    for file, plan in ((n, p) for all_ in pools(s).values() for n, p, _ in all_):
        name, low, doors = f"{mod.id}:{file}", plan._bounds()[0], {(i, j - down, k) for (i, j, k), (_, up) in connectors(s, plan).items() for down in {0, up}}      # a path under it is no path
        wide, high, deep = plan.size()
        x, y, z = 200, G + 20, 200                                                  # in the air, where nothing is in the way
        trial.cmd(f"forceload add {x} {z} {x + wide} {z + deep}")
        trial.until(lambda: trial.passed(f"execute if loaded {x + wide} {y} {z + deep}"), 10)
        said = trial.cmd(f"place template {name} {x} {y} {z}")[0]
        if t.check(f"{file} can be put down", "enerated" in said or "laced" in said or "oaded" in said, said):
            first = {}
            for p in sorted(p for p in plan.blocks if p not in doors):
                first.setdefault(plan.blocks[p], p)
            wrong = [b for b, p in first.items() if not trial.passed(f"execute if block {x + p[0] - low[0]} {y + p[1] - low[1]} {z + p[2] - low[2]} {own_block(mod, b)}")]
            t.check(f"  with its {len(first)} kinds of blocks", not wrong, wrong[:5])
            for k, p in enumerate(sorted(plan.chests)):
                got = trial.cmd(f"execute if data block {x + p[0] - low[0]} {y + p[1] - low[1]} {z + p[2] - low[2]} LootTable")[0]
                t.check(f"  chest {k + 1} has loot", "passed" in got.lower(), got)
                trial.cmd("kill @e[type=item]")
                table = f"{mod.id}:chests/{name.partition(':')[2]}_{k + 1}"
                said = " ".join(trial.cmd(*[f"loot spawn {x} {y + high + 2} {z} loot {table}"] * 8))
                t.check("  which the game can throw dice for", "ropped" in said and "0 items" not in said[-20:], said[:150])
            box = f"x={x - 1},y={y - 1},z={z - 1},dx={wide + 2},dy={high + 2},dz={deep + 2}"
            for who in dict.fromkeys(kind_of(mod, n) for n, _, _ in plan.entities):
                want = sum(kind_of(mod, n) == who for n, _, _ in plan.entities)
                t.check(f"  {want} {who} live there", bool(trial.until(lambda: re.search(rf"\b{want}$", trial.cmd(f"execute if entity @e[type={who},{box}]")[0]), 5)), trial.cmd(f"execute if entity @e[type={who},{box}]")[0])
            trial.cmd("kill @e[type=item]", f"kill @e[type=!player,{box}]", f"fill {x} {y} {z} {x + wide} {y + high} {z + deep} air")
        trial.cmd(f"forceload remove {x} {z} {x + wide} {z + deep}")
    x, z, far = 400, 400, 128 if s.rooms or max(max(p.size()) for p, _ in s.plans) > 48 else 64
    quarters = [f"{i} {k} {i + far - 1} {k + far - 1}" for i in (x - far, x) for k in (z - far, z)]     # the game takes 256 chunks at a time
    trial.cmd(*(f"forceload add {q}" for q in quarters))
    trial.until(lambda: all(trial.passed(f"execute if loaded {i} 0 {k}") for i in range(x - far, x + far, 16) for k in (z - far, z - 16, z, z + far - 16)), 60)
    said = trial.cmd(f"place structure {own} {x} {G} {z}")[0]
    t.check("the game places it by itself", "enerated" in said, said)
    only = sorted({own_block(mod, b) for all_ in s.rooms.values() for p, _ in all_ for b in p.blocks.values()} - {own_block(mod, b) for p, _ in s.plans for b in p.blocks.values()} - {"minecraft:air"})
    level = {own_block(mod, b): {p[1] for all_ in s.rooms.values() for plan, _ in all_ for p, c in plan.blocks.items() if c == b} for all_ in s.rooms.values() for plan, _ in all_ for b in plan.blocks.values()}
    if any(p.land for all_ in s.rooms.values() for p, _ in all_) and (one := next((b for b in only if len(level[b]) == 1), None)):
        fill = lambda y: sum(int(n) for i in range(x - far, x + far, 64) for k in range(z - far, z + far, 64)                                     # noqa: E731
                             for n in re.findall(r"filled (\d+)", trial.cmd(f"fill {i} {y} {k} {i + 63} {y} {k + 63} minecraft:bedrock replace {one}")[0]))
        there = {h: fill(G - 1 + h) for h in range(min(level[one]) - 2, min(level[one]) + 3)}
        t.check("  which stand in the ground as deep as in their plan", {h for h, n in there.items() if n} == level[one], f"{one}: layer {level[one]} of the plan, and in the world {there}")
        only.remove(one)
    if only:
        low, high = (s.wild.low, s.wild.high) if s.wild and s.wild.cave else (G, G)
        cubes = [(i, j, k) for i in range(x - far, x + far, 32) for j in range(max(-64, low - 32), high + 32, 32) for k in range(z - far, z + far, 32)]
        there = {b: sum(int(n) for line in trial.cmd(*[f"fill {i} {j} {k} {i + 31} {j + 31} {k + 31} minecraft:air replace {b}" for i, j, k in cubes]) for n in re.findall(r"filled (\d+)", line)) for b in only[:4]}
        t.check("  with rooms at its doors", any(there.values()), there)
    trial.cmd("kill @e[type=item]", f"kill @e[type=!player,x={x},y={G},z={z},distance=..190]", *(f"forceload remove {q}" for q in quarters))


def _others_wait(mod: Mod, b) -> list[str]:
    """The commands that keep the other rules from going on at the same moment, such as the one that ends the game which this one begins."""
    from ..export.java import params
    mine, out = params(mod, b), []
    asked = {re.match(r"[a-z0-9_.-]+", x)[0] for w in (mine["when"], mine["to"]) if w for x in w.split("&")}
    for o in mod.all_rules:
        for part in (params(mod, o)["when"] or "").split("&") if o is not b else ():
            m = re.fullmatch(r"([a-z0-9_.-]+)(>=|<=|==|!=|>|<)(-?\d+)", part)
            if m and m[1] not in asked:
                out.append(f"execute as {lab.VIEWER} run mcfa score {m[1]} {int(m[3]) + {'<': 100, '=': 100, '>': -100, '!': 0}[m[2][0]]}")
                break
    return out


def _rules(t, mod: Mod):
    """Let each rule happen, as far as one player in this world can, and see whether it does what it says."""
    from ..export.blocks import block_id
    from ..export.items import item_id
    t.section(f"{mod.id}: rules")
    for i, b in enumerate(mod.all_rules):
        p = b.params
        event, of = p["event"], next((n for n in p["of"] if n[0] != "#"), None)
        away = p["biome"] or p["structure"] or event == "leave" and not p["area"] or any(d != "minecraft:overworld" for d in p["dimension"])
        why = "asks for another place" if away else "is rare" if p["chance"] < 0.2 else "takes long" if event == "every" and p["every"] > 20 else "asks for a tag" if p["of"] and not of else \
            "needs a player who logs in" if event == "join" else "needs somebody at a crafting table" if event == "made" else "is about something of the game" if event == "used" and not (of and _own(mod, of)) else ""
        if why:
            print(f"not checked: rule {i + 1}, on {event}, which {why}", flush=True)
            continue
        x, y, z = ((a + b + 1) // 2 for a, b in zip(p["area"][:3], p["area"][3:])) if p["area"] else (0, G, 0)
        trial.clear()
        trial.cmd(f"gamemode survival {lab.VIEWER}", f"clear {lab.VIEWER}", f"effect clear {lab.VIEWER}", f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true", "kill @e[type=item]",
                  "time set noon", f"kill {OTHER}", *_others_wait(mod, b))
        trial.tp(lab.VIEWER, x + 0.5, y, z + 0.5)
        if event in ("enter", "night", "when"):                                      # first it is not so
            trial.cmd(f"tp {lab.VIEWER} {p['area'][3] + 40 if p['area'] else x} {y + 1} {z}")
        if event == "day":
            trial.cmd("time set midnight")
        if event == "when":
            trial.cmd(*trial.meet(None, condition(mod, p["when"]), False))
        victim = kind_of(mod, of) if event == "kill" and of and of != "players" else "minecraft:cow"
        if event == "kill":
            trial.cmd(f'summon {victim} {x + 0.5} {y} {z + 2.5} {{Tags:["mcfa_other"],NoAI:1b}}')
        _rest(1.2)                                                                   # healing goes on for a second
        if p["heal"]:
            trial.cmd(f"damage {lab.VIEWER} 8 minecraft:generic")
            lab.sleep(0.6)
        if event == "every":
            trial.cmd("tick freeze")                                                 # it could go on, and be over, before this has seen how it was
        if event != "when":
            _allow(mod, p)
        if p["best"]:
            trial.cmd(f"execute as {lab.VIEWER} run mcfa score {whole_name(mod, p['best']).lstrip('-')} 1")
        if p["to"] not in ("self", "team", "all"):
            trial.cmd(*trial.meet(None, condition(mod, p["to"])))
        said = _outcomes(mod, p, lab.VIEWER)
        if event == "every":
            trial.cmd("tick unfreeze")
        if p["go"] and p["go"] != "back":
            said[f"go to {p['go'][1:]}"] = lambda p=p: math.dist(trial.place(lab.VIEWER)[::2], p["go"][1::2]) < 3
        if p["team"] and p["team"] != ["none"]:
            said[f"team {' or '.join(p['team'])}"] = lambda p=p: any(trial.passed(f"execute if entity @a[name={lab.VIEWER},team={mod.id}.{n}]") for n in p["team"])
        if p["drop"]:
            said[f"drop {p['drop'][0]}"] = lambda: _fell(mod, p["drop"][0]) or _has(mod, p["drop"][0])
        if event == "kill":
            trial.cmd(f"damage {OTHER} 100000 minecraft:player_attack by {lab.VIEWER}")
        elif event == "die" and of and of != "players":
            trial.cmd(f'summon {kind_of(mod, of)} {x + 0.5} {y} {z + 5.5} {{Tags:["mcfa_other"],NoAI:1b}}', f"damage {lab.VIEWER} 100000 minecraft:mob_attack by {OTHER}")
        elif event == "used":
            _hold(mod, of, 1)
            lab.sleep(0.4)
            trial.click(3)
        elif event in ("die", "back"):
            trial.cmd(f"kill {lab.VIEWER}")                                          # it comes back by itself
        elif event == "got":
            trial.cmd(f"mcfa give {mod.id}:{of} {lab.VIEWER}" if of and _own(mod, of) else f"give {lab.VIEWER} {item_id(mod, of) if of else 'minecraft:stick'}")
        elif event in ("broken", "placed"):
            block = block_id(mod, of) if of else "minecraft:stone"
            trial.look(x + 0.5, y + 1.62, z - 1.0, (x + 0.5, y + 0.3, z + 1.5), floor=False)
            if event == "broken":
                trial.cmd(f"setblock {x} {y} {z + 1} {block}", f"gamemode creative {lab.VIEWER}")
                lab.sleep(0.4)
                trial.click(1)
            else:
                _hold(mod, of or "stone", 1)
                lab.sleep(0.4)
                trial.click(3)
        elif event in ("enter", "leave"):
            trial.tp(lab.VIEWER, *((x + 0.5, y, z + 0.5) if event == "enter" else (p["area"][3] + 40, y + 1, z)))
        elif event in ("day", "night"):
            trial.cmd("time set noon" if event == "day" else "time set midnight")
        elif event == "earned":
            from ..export.java import advancement_id
            it = advancement_id(mod, of or "story/mine_stone")
            trial.cmd(f"advancement revoke {lab.VIEWER} only {it}", f"advancement grant {lab.VIEWER} only {it}")
        elif event == "when":
            trial.cmd(*trial.meet(None, condition(mod, p["when"])))
        late, end = dict(said), lab.now() + 5 * bool(said) + (p["every"] if event == "every" else 0)
        while late and lab.now() < end:
            late = {what: test for what, test in late.items() if not test()}
            lab.sleep(PAUSE * bool(late))
        if said:
            t.check(f"rule {i + 1}, on {event}: {', '.join(said)}", not late, f"not: {', '.join(late)}" if late else "")
        else:
            print(f"not checked: rule {i + 1}, on {event}: what it does cannot be measured here", flush=True)
        trial.cmd(f"kill {OTHER}", f"setblock {x} {y} {z + 1} minecraft:air", "time set noon")
    _boards(t, mod)
    _advancements(t, mod)
    _found(t, mod)
    _recipes(t, mod)
    _stalls(t, mod)


def _as_item(mod: Mod, whole: str) -> str:
    return f'*[custom_data~{{mcforall_item:"{whole}"}}]' if whole.partition(":")[0] == mod.id else whole


def _found(t, mod: Mod):
    """Ask the game for each kind of loot until everything of ours was in it."""
    from ..export.items import item_id
    v = lab.VIEWER
    for f in mod.found:
        for table in f.tables:
            whole, short = table if ":" in table else f"minecraft:{table}", table.rpartition(":")[2]
            tries, left = min(400, math.ceil(6 / min(d.chance for d in f.drops))), {item_id(mod, d.item) for d in f.drops}
            kind, _, what = short.partition("/")               # a creature that dies and a block that breaks, because their tables ask for one
            owner, way = whole.partition(":")[0], f"loot {whole}"
            if kind == "entities" and "/" not in what:
                trial.cmd(f"summon {owner}:{what} 3 {G} 6 {{Tags:[mcfa_dies],NoAI:1b,Silent:1b}}")
                way = "kill @e[tag=mcfa_dies,limit=1]"
            elif kind == "blocks":
                trial.cmd(f"setblock 3 {G} 6 {owner}:{what}")
                way = f"mine 3 {G} 6 minecraft:diamond_pickaxe"
            trial.cmd(f"clear {v}")
            for at in range(0, tries, 30):                     # no more than there are places for
                if not left:
                    break
                trial.cmd(*[f"loot give {v} {way}"] * 30)
                had = {n: trial.cmd(f"execute if items entity {v} container.* {_as_item(mod, n)}")[0] for n in left}
                left -= {n for n, said in had.items() if "passed" in said.lower()}
                trial.cmd(f"clear {v}", "kill @e[type=minecraft:item]")
            trial.cmd(f"setblock 3 {G} 6 air", "tp @e[tag=mcfa_dies] 0 -200 0", "kill @e[tag=mcfa_dies]")
            t.check(f"loot of {short}: {', '.join(d.item for d in f.drops)}", not left, f"{', '.join(sorted(left))} was not in {tries} of them" if left else "")


def _recipes(t, mod: Mod):
    for gives, r in mod.recipes:
        _made(t, mod, gives, r)
    trial.cmd(f"gamemode spectator {lab.VIEWER}")


def _stalls(t, mod: Mod):
    """A villager of that profession and level, and whether it sells what we gave it."""
    from ..export.items import item_id
    for s in mod.stalls:
        for w in s.who:
            who, data = w.removeprefix("minecraft:"), ""
            if who != "wandering_trader":
                data = f',VillagerData:{{profession:"{w if ":" in w else "minecraft:" + w}",level:{s.level},type:"minecraft:plains"}}'
            left = {item_id(mod, o.params["gives"]) for o in s.offers}
            for _ in range(math.ceil(5 / s.chance)):
                kind = "minecraft:wandering_trader" if who == "wandering_trader" else "minecraft:villager"
                trial.cmd(f"gamemode survival {lab.VIEWER}", f"clear {lab.VIEWER}", f"summon {kind} 0.5 {G} 2.5 {{Tags:[mcfa_stall],NoAI:1b,Silent:1b{data}}}")
                trial.look(0.5, G + 1.62, 0.5, (0.5, G + 1.2, 2.5), floor=False)
                lab.sleep(0.4)
                trial.click(3)                                     # the game chooses what they sell when somebody asks for it
                trial.until(lambda: trial.screen()["kind"], 3)
                said = trial.cmd("data get entity @e[tag=mcfa_stall,limit=1] Offers")[0]
                trial.close()
                trial.cmd("tp @e[tag=mcfa_stall] 0 -200 0", "kill @e[tag=mcfa_stall]")
                left = {n for n in left if f'"{n}"' not in said}
                if not left:
                    break
            t.check(f"{who}{'' if who == 'wandering_trader' else f' of level {s.level}'}: sells {', '.join(o.params['gives'] for o in s.offers)}", not left, f"it does not sell {', '.join(sorted(left))}" if left else "")


def _advancements(t, mod: Mod):
    """Those that somebody has from the start, and those for a number. What gives the others is tried where it stands."""
    from ..export.java import advancement_id, given
    gives = given(mod)
    for a in mod.advancements.values():
        me = advancement_id(mod, a.name)
        if a.when:
            whole = condition(mod, a.when)
            trial.cmd(*trial.meet(None, whole, False), f"advancement revoke {lab.VIEWER} only {me}")
            before = bool(trial.until(lambda: _earned(mod, a.name), 0.8))
            trial.cmd(*trial.meet(None, whole))
            t.check(f"advancement {a.name}: for {a.when}", not before and trial.until(lambda: _earned(mod, a.name), 4) is not None, "it was there before that" if before else "")
        elif a.parent is None and me not in gives:
            t.check(f"advancement {a.name}: everybody has it", trial.until(lambda: _earned(mod, a.name), 4) is not None)
        else:
            t.check(f"advancement {a.name}: the game knows it", "granted" in (said := trial.cmd(f"advancement revoke {lab.VIEWER} only {me}", f"advancement grant {lab.VIEWER} only {me}")[1].lower()), said)


def _boards(t, mod: Mod):
    """Every line and every bar, one after the other, on the screen of the one who watches."""
    from ..export.java import params, scores
    trial.tp(lab.VIEWER, 0.5, G, 0.5)

    def words() -> dict:
        return lab.client_view()["words"]

    def show(*whens):
        trial.cmd("tick freeze", *(f"execute as {lab.VIEWER} run mcfa score {n} 0" for n in scores(mod)))   # or the rules go on with it at once
        trial.cmd(*trial.meet(None, "&".join(w for w in whens if w)))
    for i, b in enumerate(mod.boards):
        p = params(mod, b)
        if b.type == "mcforall:bar":
            text = trial.plain(p["text"])
            show(p["when"], None if (p["when"] or "").find(p["value"]) >= 0 else f"{p['value']}==1")
            t.check(f"bar {i + 1}: {text or p['value']}", trial.until(lambda: any(text in name for name, _ in words()["bars"]), 4) is not None, words()["bars"])
            continue
        for line in p["steps"]:
            show(p["when"], line["when"])
            title, text = trial.plain(p["title"]), trial.plain(line["text"])
            seen = trial.until(lambda: any(text in x for x in words()["side"][1:]), 4) is not None
            first = seen or not any(o.type == b.type and o is not b for o in mod.boards[:i])
            if first:
                t.check(f"board {title}: {text}", seen and title in (words()["side"] or [""])[0], words()["side"])
            else:
                print(f"not checked: board {title}: {text}, because another board comes first", flush=True)
    show()
    trial.cmd("tick unfreeze")


def run(mods: list[Mod], only: "list[str] | None" = None, speed: float = SPEED, eyes: bool = False) -> trial.Trial:
    """Try all that is in these mods, or only the entities with these names. speed: how many times as fast as usual the game runs meanwhile. eyes: only what a player without a client cannot tell."""
    global SPEED
    SPEED = lab.RATE = speed
    try:
        return _run(mods, only, eyes)
    finally:
        lab.RATE = 1.0
        trial.cmd("tick unfreeze", *([] if lab.guest() else ["tick rate 20"]))


def _eyes(t, mod: Mod, only: "list[str] | None"):
    """What needs a client that draws and plays sounds, and the real mouse and keys: one of every kind, for the rest is the same as without."""
    mine = lambda all_: [x for x in all_.values() if not only or x.name in only]                      # noqa: E731
    first = lambda all_, test=lambda x: True: next((x for x in mine(all_) if test(x)), None)          # noqa: E731
    kinds = lambda e: {b.type for b in e.behavior}                                                     # noqa: E731
    for e in filter(None, (first(mod.entities, lambda e: e.alive and not e.scenery), first(mod.entities, lambda e: not e.alive and not e.scenery))):
        kind = f"{mod.id}:{e.name}"
        t.section(f"{kind} to look at")
        trial.clear()
        trial.cmd(f"gamemode spectator {lab.VIEWER}")
        trial.look(0.5, G + 2, -6 - 2 * max(e.width, e.height), (0.5, G + e.height / 2, 0.5), floor=False)
        _creature_is_red(t, kind, e)
    for e in mine(mod.entities):
        if any(b.type == "mcforall:body" and b.params.get("carries") for b in e.behavior):
            t.section(f"{mod.id}:{e.name} carries")
            _carries(t, f"{mod.id}:{e.name}", e)
        swim = next((b.params for b in e.behavior if b.type == "mcforall:swim"), None)
        if swim and "mcforall:ride" in kinds(e):
            t.section(f"{mod.id}:{e.name} with a rider")
            _swims(t, f"{mod.id}:{e.name}", e, swim)
    talker = first(mod.entities, lambda e: "mcforall:talk" in kinds(e))
    if talker:
        t.section(f"{mod.id}:{talker.name} talks")
        _talks(t, mod, f"{mod.id}:{talker.name}", talker)
    for all_, test in ((mod.items, _use_item), (mod.menus, _menu)):
        if (x := first(all_)) is not None:
            test(t, mod, x)
    for x in mine(mod.pieces):
        _music(t, mod, x)
    if not only:
        _flows(t, mod)
        _shines(t, mod)
        _effects(t, mod, few=True)
        _fogs(t, mod, few=True)


def _creature_is_red(t, kind, e):
    _summon(kind, ",NoAI:1b" if e.alive else "")
    trial.until(lambda: trial.find_entity(kind), 3)
    trial.cmd(f"damage {ME} 1 minecraft:player_attack by {lab.VIEWER}")
    red = _reddest(kind)
    t.check("a blow turns it red" if e.alive else "a blow does not turn it red", (red > 0) == e.alive, f"{red} ticks")


@trial.no_craters()
def _run(mods: list[Mod], only: "list[str] | None", eyes: bool) -> trial.Trial:
    t = trial.Trial("the mods in the game")
    trial.setup_viewer()
    trial.cmd("gamerule advance_time false", *([] if lab.guest() else [f"tick rate {20 * SPEED:g}"]))
    trial.whole()
    for mod in mods if eyes else ():
        _eyes(t, mod, only)
    for mod in () if eyes else mods:
        for all_, test in ((mod.entities, _entity), (mod.items, _use_item), (mod.statuses, _own_status), (mod.enchantments, _enchantment), (mod.blocks, _block), (mod.menus, _menu), (mod.pieces, _music),
                           (mod.structures, _structure)):
            for x in all_.values():
                if not only or x.name in only:
                    test(t, mod, x)
                    if changed := trial.whole():
                        print(f"     {x.name} left {changed} other blocks on the field, which are gone again", flush=True)
        if (mod.all_rules or mod.boards or mod.advancements or mod.found or mod.stalls or mod.recipes) and (not only or "rules" in only):
            _rules(t, mod)
        if not only:
            _flows(t, mod)
            _shines(t, mod)
            _effects(t, mod)
            _fogs(t, mod)
    t.section("afterwards")
    trial.cmd("kill @e[type=!minecraft:player]")               # also what grew by itself far away, which may give light
    trial.clear()
    t.check("nothing stays behind", trial.until(lambda: not any(_status().values()), 15, 0.3), _status())
    ms = lambda: float(re.search(r"per tick: ([\d.]+)ms", trial.cmd("tick query")[0])[1])                    # noqa: E731
    t.check("the server keeps up", trial.until(lambda: ms() < 25, 10 if lab.guest() else 0.1), f"{ms()} ms per tick")       # right after it started it is still slow, and without a client the test is over by then
    errors = [x for w in ("server", *([] if lab.guest() else ["client"])) for x in lab.log(w, errors=True)]
    t.check("no errors in the logs", not errors, errors[:3])
    t.longest()
    return t
