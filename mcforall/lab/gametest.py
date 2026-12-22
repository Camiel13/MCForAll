"""Tries everything in a mod in the running lab, and reports what is wrong: `mcfa lab test`.

It knows nothing about the mod but its definition, so it holds for any mod: everything appears with the right size, plays its
clips, falls, flies, lands, dies and leaves nothing behind. How it looks is for somebody's eyes: see `mcfa lab film`.
"""
import math
import re
import time

from ..export.items import item_id
from ..export.java import kind as kind_of
from ..fx import Rubble
from ..fx.parts import VIEWS, Force
from ..model import hull, ir
from ..project import Mod
from . import lab, trial

G, ME = lab.GROUND, "@e[tag=mcfa_test,limit=1]"
NEAR = f"x=0,y={G},z=0,distance=..40"                         # not what stands further away in the world by itself
# What Geyser says about `mcfa lab start --raknet`, which leaves out the login
HARMLESS = ("XBOX AUTHENTICATION IS DISABLED", "using Bedrock edition proxies", "disable-xbox-auth")
STATUS = {"lights": r"lights (\d+)", "bodies": r"bodies (\d+)", "rubble": r"rubble (\d+)", "fog": r"fog zones (\d+)", "ambient": r"ambient effects (\d+)"}


def _status() -> dict[str, int]:
    text = trial.cmd("mcfa status")[0]
    return {k: int(re.search(p, text)[1]) for k, p in STATUS.items()}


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
    t.check("with its own size", abs(seen["width"] - e.width) < 0.01 and abs(seen["height"] - e.height) < 0.01, f"{seen['width']:.2f} x {seen['height']:.2f}")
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
    if e.scenery:
        _summon(kind, at=middle)
        _scenery(t, e, middle)
        if e.wild:
            _scattered(t, kind, e)
    elif body:
        _body(t, mod, kind, e)
        _thing(t, kind, e)
        _dies(t, mod, kind, e)
    else:
        _creature(t, kind, e, types) if e.alive else _thing(t, kind, e)
        _attacks(t, mod, kind, e)
        _dies(t, mod, kind, e)
        swim = next((b.params for b in e.behavior if b.type == "mcforall:swim"), None)
        if swim:
            _swims(t, kind, e, swim)
        depth = _pool(e) if swim and swim["land"] != "walk" else 0         # what cannot walk does the rest in the water as well
        _with_players(t, mod, kind, e)
        if depth:
            _pool(e, away=True)


def _item(t, kind, e):
    """Put one in the world as a player does: with its item, on the ground."""
    trial.cmd(f"mcfa remove {ME}", f"gamemode creative {lab.VIEWER}", f"clear {lab.VIEWER}", f"item replace entity {lab.VIEWER} weapon.mainhand with minecraft:air")
    trial.look(0.5, G + 1.62, -2.0, (0.5, G, 1.5), floor=False)
    trial.cmd(f"mcfa give {kind} {lab.VIEWER}")
    time.sleep(0.3)
    trial.click(3)
    there = trial.until(lambda: trial.find_entity(kind), 3)
    t.check("its item puts one in the world", bool(there), f"{there['x']:.1f} {there['y']:.1f} {there['z']:.1f}" if there else "")
    trial.cmd(f"mcfa remove @e[type={kind}]", f"clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}")


OTHER = "@e[tag=mcfa_other,limit=1]"
lab.OLD_RULES.update(mob_drops="doMobLoot", natural_health_regeneration="naturalRegeneration")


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
    for i, b in enumerate(it.does):
        p = b.params
        if p["chance"] < 1:
            continue
        trial.clear()
        aim, far = p["to"] == "aim" or p["event"] == "hit", 2.5 if p["event"] == "hit" else 4.5
        trial.cmd("kill @e[type=item]", f"effect clear {lab.VIEWER}", f"summon minecraft:cow 0.5 {G} {far - 1.5:.1f} {{Tags:[\"mcfa_other\"],Rotation:[180f,0f]}}",
                  f"attribute {OTHER} minecraft:movement_speed base set 0", f"attribute {OTHER} minecraft:max_health base set 200", f"data merge entity {OTHER} {{Health:100f}}",
                  f"effect give {lab.VIEWER} minecraft:instant_health 1 6 true")
        target = OTHER if aim or p["radius"] else lab.VIEWER
        trial.look(0.5, G + 1.62, -1.0, (0.5, G + (0.7 if aim else 12), far - 1.5), floor=False)
        _hold(mod, me, it.stack)
        time.sleep(max(0.4, p["cooldown"] if any(x.params["event"] == p["event"] for x in it.does[:i]) else 0))
        if p["heal"]:
            trial.cmd(f"damage {target} 8 minecraft:generic")
            time.sleep(0.6)
        said = _outcomes(mod, p, target)
        if p["event"] == "used":
            trial.click(3)
        elif p["event"] == "hit":
            trial.click(1)
        elif p["event"] == "eaten":
            trial.cmd(f"effect give {lab.VIEWER} minecraft:hunger 2 200 true")
            time.sleep(1.5)
            trial.press(2.2)
        for what, test in said.items():
            t.check(f"on {p['event']}: {what}", trial.until(test, 4 + (p["every"] if p["event"] == "held" else 0), 0.05) is not None)
        cost = p["cost"] if p["cost"] is not None else int(it.lasts > 0)
        if cost and p["event"] == "used":
            t.check(f"  costs {cost}", trial.until(lambda: _hand(f"damage~{{damage:{{min:{cost}}}}}") if it.lasts > cost else not _hand(f"count={it.stack}"), 2) is not None)
    if it.food:
        trial.cmd(f"effect give {lab.VIEWER} minecraft:hunger 3 200 true")
        time.sleep(2.5)
        _hold(mod, me, it.stack)
        time.sleep(0.4)
        trial.press(2.2)
        t.check("can be eaten", trial.until(lambda: not _hand(f"count={it.stack}"), 2) is not None)
    if it.recipe and not any(n[0] == "#" for n in it.recipe.what.values()):
        _made(t, it, name)
    trial.clear()
    trial.cmd("kill @e[type=item]", f"clear {lab.VIEWER}", f"effect clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}", "gamerule mob_drops true", "gamerule natural_health_regeneration true")


def _attacks(t, mod: Mod, kind: str, e):
    """The attacks that the mod put together itself, on a cow that stands still: does each begin, and does everything happen that its steps say?"""
    mine = [b.params for b in e.behavior if b.type == "mcforall:attack"]
    if mine and not any(b.type == "mcforall:hunt" for b in e.behavior):
        print("not checked: its attacks, because nothing starts them without behavior.hunt()", flush=True)
        return
    for p in mine:
        trial.clear()
        clip, (near, far) = p["clip"], p["range"]
        away = e.width / 2 + near + min(4.0, (far - near) * 0.6)
        trial.cmd(f"summon minecraft:cow 0.5 {G} {0.5 + away:.1f} {{Tags:[\"mcfa_other\"],Rotation:[180f,0f]}}", f"attribute {OTHER} minecraft:movement_speed base set 0",
                  f"attribute {OTHER} minecraft:max_health base set 400", f"data merge entity {OTHER} {{Health:300f}}")
        _summon(kind)
        trial.until(_there, 3)
        if p["when"]:
            trial.cmd(f"mcfa flag {ME} {p['when'].lstrip('!')} {str(not p['when'].startswith('!')).lower()}")
        time.sleep(0.5)                                                     # the game forgets a blow in the first tick of its life
        trial.cmd(f"damage {ME} 1 minecraft:mob_attack by {OTHER}")
        index = list(e.model.clips).index(clip)
        if trial.until(lambda: (v := trial.find_entity(kind)) and v["action"] == index, 15, 0.05) is None:
            t.check(f"attack {clip} begins", False, f"{away:.1f} blocks away")
            continue
        said, start, late = {}, trial.place(ME), {}
        for s in (s.params for s in p["steps"]):
            for to, test in _outcomes(mod, s | {"heal": s["heal"] and not s["radius"]}, ME if s["to"] == "self" and not s["radius"] else OTHER, ME).items():
                said.setdefault(f"{s['marks'][0]}: {to}", test)
            if s["leap"]:
                said[f"{s['marks'][0]}: leaps"] = lambda: trial.place(ME)[1] > G + 0.25
                said[f"{s['until']}: lands there"] = lambda up=f"{s['marks'][0]}: leaps": up not in late and (q := trial.place(ME))[1] < G + 0.1 and math.dist(q[::2], trial.place(OTHER)[::2]) < e.width + 1.5
            if s["dash"]:
                said[f"{s['marks'][0]}: dashes"] = lambda: math.dist(trial.place(ME), start) > 1
            if s["flag"]:
                said[f"{s['marks'][0]}: flag {s['flag']}"] = lambda s=s: ("true" in trial.cmd(f"mcfa flag {ME} {s['flag'].lstrip('!')}")[0].lower()) != s["flag"].startswith("!")
        end, late = time.time() + e.model.clips[clip].length + 3, dict(said)
        while late and time.time() < end:
            late = {what: test for what, test in late.items() if not test()}
        t.check(f"attack {clip}: {', '.join(said) or 'begins'}", not late, f"not: {', '.join(late)}" if late else "")
    trial.clear()


def _outcomes(mod: Mod, p: dict, who: str, doer: str = lab.VIEWER) -> dict:
    """What has to be true a moment later, for everything that an item or an attack does and that the server can tell."""
    health, at = trial.number(who, "Health"), trial.place(who)
    start = trial.place(doer)
    return {k: test for k, test in {
        "damage": p["damage"] and (lambda: trial.number(who, "Health") < health),
        "heal": p["heal"] and (lambda: trial.number(who, "Health") > health),
        "burn": p["burn"] and (lambda: trial.number(who, "Fire") > 0),
        **{f"inflict {x[0]}": (lambda x=x: trial.passed(f'execute if entity {who[:-1] if who[0] == "@" else f"@a[name={who}"},nbt={{active_effects:[{{id:"{x[0]}"}}]}}]'))
           for x in p["inflict"]},
        "push": (abs(p["push"]) >= 4 or abs(p["lift"]) >= 6) and (lambda: math.dist(trial.place(who), at) > 0.3),
        f"throw {p['throw']}": p["throw"] and (lambda: trial.passed(f"execute if entity @e[type={kind_of(mod, p['throw'])}]")),
        f"summon {p['summon']}": p["summon"] and (lambda: trial.passed(f"execute if entity @e[type={kind_of(mod, p['summon'])},tag=!mcfa_other,tag=!mcfa_test]")),
        "teleport": p["teleport"] and (lambda: math.dist(trial.place(doer), start) > 0.7)}.items() if test}


def _made(t, it, name: str):
    """In a real crafter: the game itself reads the recipe."""
    width = max(map(len, it.recipe.rows), default=3)
    slots = [(y * 3 + x, it.recipe.what[c]) for y, row in enumerate(it.recipe.rows) for x, c in enumerate(row) if c != " "] or list(enumerate(it.recipe.what.values()))
    trial.cmd("kill @e[type=item]", f"setblock 6 {G} 6 minecraft:crafter[orientation=up_north]{{Items:[{','.join(f'{{Slot:{s}b,id:\"{n}\",count:1}}' for s, n in slots)}]}}")
    time.sleep(0.3)
    trial.cmd(f"setblock 7 {G} 6 minecraft:redstone_block")
    want = f'{{Item:{{count:{it.recipe.count},components:{{"minecraft:custom_data":{{mcforall_item:"{name.split(chr(34))[1]}"}}}}}}}}'
    t.check("can be made", trial.until(lambda: trial.passed(f"execute if entity @e[type=item,nbt={want}]"), 5) is not None, f"{len(slots)} things in {width} columns")
    trial.cmd(f"setblock 7 {G} 6 minecraft:air", f"setblock 6 {G} 6 minecraft:air", "kill @e[type=item]")


def _reacts(t, mod, kind, e, at):
    """Everything in behavior.on that always happens: let it happen, and see whether it does what it says."""
    for b in (b for b in e.behavior if b.type == "mcforall:on" and b.params["chance"] >= 1):
        p, event = b.params, b.params["event"]
        if event in ("kill", "calm") or event == "target" and e.scenery or event == "every" and p["every"] > 20 or event == "hit" and _physics(e)["hang"]:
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
            trial.cmd(f"mcfa flag {ME} {when.lstrip('!')} {str(not when.startswith('!')).lower()}")
        for f in (p["flag"],) if p["flag"] and p["flag"].lstrip("!") != (when or "").lstrip("!") and event != "spawn" else ():
            trial.cmd(f"mcfa flag {ME} {f.lstrip('!')} {str(f.startswith('!')).lower()}")
        flags = {f: _flag(f) for f in b.sets}
        time.sleep(0.3)
        _happens(mod, event, p, e, at)
        said = {
            "flag": p["flag"] and (lambda: _flag(p["flag"].lstrip("!")) != p["flag"].startswith("!")),
            "toggle": p["toggle"] and (lambda: _flag(p["toggle"]) != flags[p["toggle"]]),
            "drop": p["drop"] and p["drop"][1] and (lambda: trial.passed("execute if entity @e[type=item]")),
            "summon": p["summon"] and (lambda: trial.passed(f"execute if entity @e[type={kind_of(mod, p['summon'])},tag=!mcfa_test,{NEAR}]")),
            "become": p["become"] and (lambda: trial.passed(f"execute if entity @e[type={kind_of(mod, p['become'])},{NEAR}]")),
            "gone": p["gone"] and not p["become"] and (lambda: not trial.passed(f"execute if entity {ME}")),
            "use": p["use"] == "consume" and event == "used" and p["item"] and (lambda: trial.passed(f"execute if items entity {lab.VIEWER} weapon.mainhand *[count=1]")),
            "clip": p["clip"] and not p["become"] and (lambda: (v := trial.find_entity(kind)) and list(e.model.clips).index(p["clip"]) in (v["action"], v["base"])),
        }
        for what, test in said.items():
            if test:
                t.check(f"on {event}: {what} {'' if p[what] is True else p[what] if isinstance(p[what], str) else p[what][0]}", bool(trial.until(test, 6 + (p["every"] if event == "every" else 0), 0.05)))
    trial.cmd("kill @e[type=item]", f"clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}", "time set noon")


def _scattered(t, kind: str, e):
    """Scenery that stands in the world by itself: is it there in land that is new?"""
    said, w = trial.cmd(f"mcfa wild {kind}")[0], e.wild
    if not t.check("stands in biomes of this world", bool(re.search(r"in [1-9]\d* biomes", said)), said[:120]) or w.cave or w.water or not re.search(r"\bplains\b", said) or not w.low <= G <= w.high:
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


def _flag(name: str) -> bool:
    return "true" in trial.cmd(f"mcfa flag {ME} {name}")[0].lower()


def _happens(mod, event, p, e, at):
    if event == "used":
        item = next((i for i in p["item"] if not i.startswith("#")), "empty")
        if item != "empty":
            _hold(mod, item, p["cost"] + 1 if p["use"] == "consume" else 1)
            time.sleep(0.3)
        trial.click(3)
    elif event in ("hurt", "target"):
        trial.cmd(f"damage {ME} 1 minecraft:mob_attack by {lab.VIEWER}")
    elif event == "low":
        trial.cmd(f"data merge entity {ME} {{Health:{max(0.5, e.health * p['below'] - 0.5)}f}}")
    elif event == "near":
        trial.tp(lab.VIEWER, at[0], G, at[2] - max(1.0, min(e.width / 2 + 1, p["within"] - 0.5)))
    elif event == "away":
        trial.tp(lab.VIEWER, at[0], G, at[2] - p["within"] - 12)
    elif event == "hit":                               # high enough to come down faster than that
        trial.cmd(f"execute as {ME} at @s run tp @s ~ ~{(1.4 * p['over'] + 1) ** 2 / 2 / max(1, _physics(e)['gravity']) + 0.3:.1f} ~")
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
        if when:
            trial.cmd(f"mcfa flag {ME} {when.lstrip('!')} {str(not when.startswith('!')).lower()}")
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
            time.sleep(0.3)
            trial.click(3)
            t.check("sits when its owner says so", trial.until(lambda: _flag("sitting"), 2) is not None)
        else:
            trial.cmd(f"mcfa flag {ME} sitting true")
        trial.cmd(f"data merge entity {ME} {{NoAI:0b}}")
        clip = list(e.model.clips).index(p["sit"])
        t.check(f"  with {p['sit']}", trial.until(lambda: (v := trial.find_entity(kind)) and v["base"] == clip, 3) is not None)
        trial.tp(lab.VIEWER, 0.5, G, 14.5)
        before = trial.place(ME)
        time.sleep(2)
        t.check("  and stays there", math.dist(before, trial.place(ME)) < 0.3)
        trial.cmd(f"mcfa flag {ME} sitting false")
    trial.cmd(f"data merge entity {ME} {{NoAI:0b}}")
    if p["follow"] > 0 and not any(b.type == "mcforall:swim" and b.params["land"] != "walk" for b in e.behavior):
        trial.tp(lab.VIEWER, 0.5, G, 14.5)
        t.check("follows its owner", trial.until(lambda: _apart() < 6 + e.width / 2, 15) is not None, f"{_apart():.1f} blocks")
        trial.tp(lab.VIEWER, 0.5, G, 60.5)
        t.check("  also far away", trial.until(lambda: _apart() < 9 + e.width / 2, 20) is not None, f"{_apart():.1f} blocks")


def _pool(e, away: bool = False) -> int:
    """Water in the middle of the world, with a shore around it, or take that away. Returns how deep it is."""
    depth, half = max(3, math.ceil(e.height * 1.6) + 1), min(24, max(9, math.ceil(e.width * 3)))
    trial.clear()
    trial.cmd(f"fill {-half - 5} {G} {-half - 5} {half + 5} {G + depth - 1} {half + 5} minecraft:{'air' if away else 'stone'}")
    if not away:
        trial.cmd(f"fill {-half} {G} {-half} {half} {G + depth - 1} {half} minecraft:water")
    time.sleep(0.5)
    return depth


def _swims(t, kind, e, p):
    """In a pool: it goes where it is sent, does not drown, stays on or in the water, and climbs out when it can walk."""
    depth = _pool(e)
    top, goes, wet = G + depth - 0.11, min(6.0, max(9.0, e.width * 3) - e.width), f"execute at {ME} if block ~ ~0.1 ~ minecraft:water"
    trial.look(0.5, top + 6, -9 - e.width * 2, (0.5, top, 0.5), floor=False)
    _summon(kind, at=(0.5, round(top - e.height, 2), 0.5))
    trial.until(_there, 3)
    trial.cmd(f"data merge entity {ME} {{Air:0s}}", f"mcfa go {ME} {goes} {top - e.height - 0.3:.1f} 0.5")
    before, moves, clips = trial.number(ME, "Health"), {e.moves.get("swim"), e.moves.get("float")} - {None}, list(e.model.clips)
    seen = set()
    there = trial.until(lambda: seen.add((trial.find_entity(kind) or {}).get("base")) or (q := trial.place(ME)) and math.dist((q[0], q[2]), (goes, 0.5)) < 1.5 + e.width / 2, 15, 0.1)
    t.check("swims where it is sent", there is not None, [round(v, 1) for v in trial.place(ME)])
    if moves:
        t.check(f"  with {' or '.join(sorted(moves))}", bool({clips.index(m) for m in moves} & seen))
    time.sleep(3)
    t.check("does not drown", trial.number(ME, "Health") >= before, f"{before:g} to {trial.number(ME, 'Health'):g}")
    if p["land"] != "walk":
        t.check("stays in the water", trial.passed(wet), [round(v, 1) for v in trial.place(ME)])
    if p["surface"] and trial.passed(wet):
        t.check("lies on the surface", abs(trial.place(ME)[1] - (top - p["sink"] * e.height)) < 0.3, f"{trial.place(ME)[1] - top:+.2f} from the surface")
    if e.wild and e.wild.water and (biome := re.search(r"biomes: (\w+)", trial.cmd(f"mcfa wild {kind}")[0])):
        y = min(max(G, e.wild.low), G + depth - 2)
        area = f"fillbiome -8 {G - 4} -8 8 {G + depth + 4} 8"                 # wider than the place: the game frays the edges of a biome
        trial.cmd(f"mcfa remove {ME}", f"{area} {biome[1]}")
        said = trial.cmd(f"mcfa wild {kind} 0 {y} 0")[0]
        t.check("can appear in water", said.endswith("yes") or not e.wild.low <= y <= e.wild.high, said[-60:])
        trial.cmd(f"{area} minecraft:plains")
    trial.cmd(f"mcfa remove {ME}", f"gamemode creative {lab.VIEWER}", f"mcfa give {kind} {lab.VIEWER}")
    trial.look(0.5, top + 1.9, -1.0, (0.5, top, 0.9))
    trial.click(3)
    t.check("its item puts one on the water", trial.until(lambda: (v := trial.find_entity(kind)) and v["y"] > G + 1, 3) is not None)
    trial.cmd(f"mcfa remove @e[type={kind}]", f"clear {lab.VIEWER}", f"gamemode spectator {lab.VIEWER}")
    trial.clear_barriers()
    _summon(kind, at=(0.5, round(top - e.height, 2), 0.5))
    trial.until(_there, 3)
    if any(b.type == "mcforall:ride" for b in e.behavior):
        trial.cmd(f"tp {ME} 0.5 {top - e.height * 0.8:.2f} 0.5 0 0", f"gamemode survival {lab.VIEWER}", f"ride {lab.VIEWER} mount {ME}", f"rotate {lab.VIEWER} 0 0")
        time.sleep(0.5)
        before = trial.place(ME)
        trial.hold("w", 1.5)
        after = trial.place(ME)
        t.check("a rider steers it through the water", after[2] - before[2] > 1.5, f"{after[2] - before[2]:.1f} blocks")
        trial.cmd(f"ride {lab.VIEWER} dismount", f"gamemode spectator {lab.VIEWER}")
        trial.look(0.5, top + 6, -9 - e.width * 2, (0.5, top, 0.5), floor=False)
    bite = next((b.params for b in e.behavior if b.type == "mcforall:melee"), None)
    if bite and not any(b.type == "mcforall:tame" for b in e.behavior):
        trial.cmd(f"gamemode survival {lab.VIEWER}", f"effect clear {lab.VIEWER}", f"tp {lab.VIEWER} 0.5 {top - 1.8:.2f} 6.5 180 0")
        _summon(kind, at=(0.5, round(top - e.height, 2), -3.5))
        trial.until(_there, 3)
        if bite["when"]:
            trial.cmd(f"mcfa flag {ME} {bite['when'].lstrip('!')} {str(not bite['when'].startswith('!')).lower()}")
        time.sleep(0.5)                                                     # the game forgets a blow in the first tick of its life
        trial.cmd(f"damage {ME} 1 minecraft:player_attack by {lab.VIEWER}")
        whole = trial.number(lab.VIEWER, "Health")
        t.check("fights in the water", trial.until(lambda: trial.number(lab.VIEWER, "Health") < whole, 12) is not None, f"{whole:g} to {trial.number(lab.VIEWER, 'Health'):g}")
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
        time.sleep(0.2)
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
    time.sleep(0.2)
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
    time.sleep(0.5)
    t.check("nobody can hurt or push it", _there() and trial.place(ME) == before)
    wanted = e.solid[0] * e.solid[1] * e.solid[2] if e.solid else 0
    t.check("fills the blocks that it should", (n := barriers()) == wanted, f"{n} of {wanted}")
    trial.cmd(f"mcfa remove {ME}")
    time.sleep(0.5)
    t.check("and takes them with it", barriers() == 0)
    trial.cmd(f"fill -4 {G} -4 4 {G + 8} 4 minecraft:air replace minecraft:barrier")


def _body(t, mod, kind, e):
    _summon(kind, ",Motion:[0.15,0.0,0.05]", (0.5, G + 6, 0.5))
    hook = next((hull.body(e, b)["hook"] for b in e.behavior if b.type == "mcforall:body"), None)
    if hook:
        first, far = trial.place(ME), 0.0
        trial.cmd(f"mcfa push {ME} 4 0 3")
        for _ in range(12):
            time.sleep(0.2)
            far = max(far, math.dist(first, trial.place(ME) or (99, 99, 99)))
        arm = math.hypot(*hook)
        t.check("hangs from its hook" + (", and swings when it is hit" if arm > 0.1 else ""), min(arm, 0.02) <= far < 2 * arm + 0.2, f"it moves {far:.2f} blocks")
        return
    lowest, last, end = 9.0, None, time.monotonic() + 15
    while time.monotonic() < end:
        at = trial.place(ME)
        if not at:
            break
        lowest = min(lowest, at[1] - G)
        if last and max(abs(a - b) for a, b in zip(at, last)) < 0.001 and at[1] < G + 3:
            break
        last = at
        time.sleep(0.3)
    bursts = any(b.params.get("on_hit") or b.params.get("event") == "hit" and (b.params["gone"] or b.params["become"]) for b in e.behavior)
    t.check("falls and comes to rest" + (", or bursts" if bursts else ""), last and (_there() or bursts) and time.monotonic() < end, f"at {[round(v, 2) for v in last or []]}")
    boxes = next(hull.body(e, b)["boxes"] for b in e.behavior if b.type == "mcforall:body")
    lies = max(0, e.height / 2 - min(v for b in boxes for v in b[3:])) if boxes else 0          # its place is under its middle by half its height, also when it lies on its side
    t.check("does not sink into the ground", lowest > -0.1 - lies, f"lowest {lowest:.2f}")
    deep = 2 * max(abs(b[2]) + b[5] for b in boxes) if boxes else 9
    if bursts or deep > e.width - 0.1:
        return
    # Thinner than its hitbox: neighbours within that box, but beside its shape, leave each other alone
    beside, z, far = "@e[tag=mcfa_beside,limit=1]", 0.5 + deep + 0.05, []
    for both in (False, True):
        _summon(kind)
        if both:
            trial.cmd(f"summon {kind} 0.5 {G} {z:.2f} {{Tags:[\"mcfa_beside\"]}}")
        time.sleep(1.5)
        far.append(max(math.dist((0.5, middle), trial.place(who)[::2]) for who, middle in ((ME, 0.5), (beside, z))[:1 + both]))
    trial.cmd(f"mcfa remove {beside}")
    t.check("is not pushed by the hitbox of a neighbour", far[1] < far[0] + 0.03, f"it moves {far[1]:.2f} blocks, and {far[0]:.2f} alone")


def _reddest(kind: str, seconds: float = 0.5) -> int:
    """How red a player sees it, at most, during this time."""
    most, end = 0, time.monotonic() + seconds
    while time.monotonic() < end:
        most = max(most, (trial.find_entity(kind) or {}).get("hurt", 0))
        time.sleep(0.03)
    return most


def _thing(t, kind, e):
    """Not alive: a blow does not turn it red, it pushes nobody, nobody pushes it, and it breaks only when it has health."""
    if any(b.type == "mcforall:on" and b.params["event"] in ("hurt", "near") for b in e.behavior):          # that would move or change it, and has its own check
        return
    trial.clear()
    trial.cmd(f"effect give {lab.VIEWER} minecraft:resistance 60 4 true", f"gamemode survival {lab.VIEWER}")
    _summon(kind)
    trial.until(lambda: trial.find_entity(kind), 5)
    time.sleep(1.5)
    start = trial.place(ME)
    if not start:
        return trial.cmd(f"gamemode spectator {lab.VIEWER}")              # it burst when it landed
    trial.cmd(f"tp {lab.VIEWER} {start[0] + 0.2} {G} {start[2] + 0.1}")
    time.sleep(0.4)
    stood = trial.place(lab.VIEWER)
    time.sleep(1.2)
    pushed, moved = math.dist(stood, trial.place(lab.VIEWER)), math.dist(start, trial.place(ME) or start)
    trial.cmd(f"gamemode spectator {lab.VIEWER}", f"tp {lab.VIEWER} {start[0]} {G + 1} {start[2] - max(4, e.width * 2)} 0 10")
    if not e.seats:
        t.check("pushes nobody, and nobody pushes it", pushed < 0.05 and (moved < 0.05 or any(b.params.get("pushed") or b.params.get("hang") for b in e.behavior)), f"player {pushed:.2f}, it {moved:.2f} blocks")
    before = trial.number(ME, "Health")
    trial.cmd(f"damage {ME} 1 minecraft:player_attack by {lab.VIEWER}")
    red = _reddest(kind)
    t.check("does not turn red", red == 0, f"{red} ticks" if red else "")
    if e.health is None and any(b.type == "mcforall:on" and b.params["event"] == "hit" and (b.params["gone"] or b.params["become"]) for b in e.behavior):
        pass                                                              # it breaks because it says so
    elif e.health is None:
        trial.cmd(f"damage {ME} 1000 minecraft:generic")
        time.sleep(0.3)
        t.check("nothing breaks it", _there())
    elif e.health > 1:
        t.check("a blow counts", trial.until(lambda: trial.number(ME, "Health") < before, 2) is not None, f"{before:g} to {trial.number(ME, 'Health'):g}")
        time.sleep(0.6)
        trial.cmd(f"damage {ME} 100000 minecraft:generic")
        t.check("and it breaks", trial.until(lambda: not _there(), 4) is not None)
    trial.cmd(f"effect clear {lab.VIEWER}")


def _creature(t, kind, e, types):
    _summon(kind, ",NoAI:1b")
    trial.until(lambda: trial.find_entity(kind), 3)
    before = trial.number(ME, "Health")
    trial.cmd(f"damage {ME} 1 minecraft:generic")
    red = _reddest(kind)
    t.check("feels a blow", trial.until(lambda: trial.number(ME, "Health") < before, 2) is not None and red > 0, f"{before:g} to {trial.number(ME, 'Health'):g}, red for {red} ticks")
    _summon(kind)
    time.sleep(3)
    at = trial.place(ME)
    t.check("lives by itself for a while", len(at) == 3 and all(abs(v) < 1e3 for v in at) and at[1] > G - 0.1, [round(v, 1) for v in at])
    if "mcforall:fly" in types:
        trial.cmd(f"mcfa fly {ME} up")
        up = trial.until(lambda: (p := trial.place(ME)) and p[1] > G + 2, 10)
        trial.cmd(f"execute as {ME} at @s run mcfa go @s ~ ~-1 ~", f"mcfa fly {ME} down")      # an old order may not stop a landing
        down = trial.until(lambda: (p := trial.place(ME)) and abs(p[1] - G) < 0.05, 25)
        t.check("takes off and lands", bool(up and down), [round(v, 1) for v in trial.place(ME)])
    trial.cmd(f"kill {ME}")
    clip = e.model.clips.get(e.death_clip) if e.death_clip else None
    t.check("dies and is gone", trial.until(lambda: not _there(), 4 + (clip.length if clip else 0)))


def _effects(t, mod: Mod):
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
    _screens(t, mod, [n for n in names if any(p.SCREEN for p in mod.effects[n].parts)])
    longest = max(max([e.lasts(), *(r.start + r.life for r in e.of(Rubble))]) for e in (mod.effects[n] for n in names))
    for name in names:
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
    if want < 0.3 or f.seconds and lasts < 0.5:             # too little to see
        return
    trial.cmd(f"gamemode survival {lab.VIEWER}", f"effect give {lab.VIEWER} minecraft:resistance 30 4 true", f"tp {lab.VIEWER} 0.5 {G} {0.5 - far:.2f} 0 0")
    lab.wake(f.start + lasts + 3)
    time.sleep(0.6)
    trial.cmd(f"mcfa effect {name} 0.5 {G + 0.5} 0.5")
    most, until = 0.0, time.monotonic() + f.start + lasts + 0.7
    while time.monotonic() < until:
        x, _, z = trial.place(lab.VIEWER)
        most = max(most, (far - math.hypot(x - 0.5, z - 0.5)) * (1 if into else -1))
    t.check(f"{name} moves a player {f.way}", most >= want, f"{most:.1f} blocks, at least {want:.1f} expected")
    trial.cmd(f"gamemode spectator {lab.VIEWER}", f"effect clear {lab.VIEWER}")
    time.sleep(max(p.start + p.seconds for p in effect.of(Force)) - f.start - min(lasts, f.seconds))       # or the next one feels it too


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


def _fogs(t, mod: Mod):
    if not mod.fogs:
        return
    t.section(f"fog of {mod.id}")
    trial.look(0.5, G + 2, 0.5, (0.5, G + 1.5, 9), floor=False)
    for name, fog in mod.fogs.items():
        trial.cmd(f"mcfa fog place mcfa_test {mod.id}:{name} -9 {G - 1} -9 9 {G + 9} 9")
        came = trial.until(lambda: lab.client_view()["fog"] > 0.9, fog.blend + 4)
        trial.cmd("mcfa fog remove mcfa_test")
        went = trial.until(lambda: lab.client_view()["fog"] < 0.1, fog.blend + 4)
        t.check(f"{name} comes and goes", bool(came and went))


@trial.no_craters()
def run(mods: list[Mod], only: "list[str] | None" = None) -> trial.Trial:
    """Try all that is in these mods, or only the entities with these names."""
    t = trial.Trial("the mods in the game")
    trial.setup_viewer()
    trial.cmd("gamerule advance_time false", "tick rate 20",
              f"fill -16 {G - 1} -16 16 {G - 1} 16 minecraft:grass_block", f"fill -16 {G - 3} -16 16 {G - 2} 16 minecraft:dirt", f"fill -16 {G} -16 16 {G + 20} 16 minecraft:air")
    for mod in mods:
        for e in mod.entities.values():
            if not only or e.name in only:
                _entity(t, mod, e)
        for it in mod.items.values():
            if not only or it.name in only:
                _use_item(t, mod, it)
        if not only:
            _effects(t, mod)
            _fogs(t, mod)
    t.section("afterwards")
    trial.clear()
    t.check("nothing stays behind", trial.until(lambda: not any(_status().values()), 15, 0.3), _status())
    ms = float(re.search(r"per tick: ([\d.]+)ms", trial.cmd("tick query")[0])[1])
    t.check("the server keeps up", ms < 25, f"{ms} ms per tick")
    errors = [x for w in ("server", "client") for x in lab.log(w, errors=True) if not any(h in x for h in HARMLESS)]
    t.check("no errors in the logs", not errors, errors[:3])
    return t
