"""Tries everything in a mod in the running lab, and reports what is wrong: `mcfa lab test`.

It knows nothing about the mod but its definition, so it holds for any mod: everything appears with the right size, plays its
clips, falls, flies, lands, dies and leaves nothing behind. How it looks is for somebody's eyes: see `mcfa lab film`.
"""
import re
import time

from ..model import ir
from ..project import Mod
from . import lab, trial

G, ME = lab.GROUND, "@e[tag=mcfa_test,limit=1]"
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
    t.section(f"{kind} ({'scenery' if e.scenery else 'body' if body else 'creature'})")
    lab.clear()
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
    if e.scenery:
        _scenery(t, e, middle)
    elif body:
        _body(t, mod, kind, e)
    else:
        _creature(t, kind, e, types)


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
    bursts = any(b.params.get("on_hit") for b in e.behavior)
    t.check("falls and comes to rest" + (", or bursts" if bursts else ""), last and (_there() or bursts) and time.monotonic() < end, f"at {[round(v, 2) for v in last or []]}")
    t.check("does not sink into the ground", lowest > -0.1, f"lowest {lowest:.2f}")


def _creature(t, kind, e, types):
    before = trial.number(ME, "Health")
    trial.cmd(f"damage {ME} 1 minecraft:generic")
    t.check("feels a blow", trial.until(lambda: trial.number(ME, "Health") < before, 2) is not None, f"{before:g} to {trial.number(ME, 'Health'):g}")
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
    lab.clear()
    trial.look(0.5, G + 4, -14, (0.5, G + 2, 0.5), floor=False)
    trial.until(lambda: lab.client_view()["effects"] == 0, 15)
    for name in names:
        effect, before = mod.effects[name], lab.client_view()["effects_started"]
        trial.cmd(f"mcfa effect {mod.id}:{name} 0.5 {G + 0.5} 0.5")
        shown = trial.until(lambda: lab.client_view()["effects_started"] > before, 2, 0.05) if effect.emitters else True
        flies = trial.until(lambda: _status()["rubble"] > 0, 2, 0.05) if effect.rubble else True
        t.check(name, bool(shown and flies), "" if shown and flies else "no particles" if not shown else "no rubble")
    longest = max(max(e.lasts(), (e.rubble.life if e.rubble else 0)) for e in (mod.effects[n] for n in names))
    t.check("and they end", trial.until(lambda: lab.client_view()["effects"] == 0 and _status()["rubble"] == 0, longest + 8, 0.3), _status())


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


def run(mods: list[Mod], only: "list[str] | None" = None) -> trial.Trial:
    """Try all that is in these mods, or only the entities with these names."""
    t = trial.Trial("the mods in the game")
    trial.setup_viewer()
    trial.cmd("gamerule advance_time false", "tick rate 20", "gamerule mob_griefing false",       # no craters: the next one would fall in
              f"fill -16 {G - 1} -16 16 {G - 1} 16 minecraft:grass_block", f"fill -16 {G - 3} -16 16 {G - 2} 16 minecraft:dirt", f"fill -16 {G} -16 16 {G + 20} 16 minecraft:air")
    for mod in mods:
        for e in mod.entities.values():
            if not only or e.name in only:
                _entity(t, mod, e)
        if not only:
            _effects(t, mod)
            _fogs(t, mod)
    t.section("afterwards")
    lab.clear()
    t.check("nothing stays behind", trial.until(lambda: not any(_status().values()), 15, 0.3), _status())
    ms = float(re.search(r"per tick: ([\d.]+)ms", trial.cmd("tick query")[0])[1])
    t.check("the server keeps up", ms < 25, f"{ms} ms per tick")
    trial.cmd("gamerule mob_griefing true")
    errors = [x for w in ("server", "client") for x in lab.log(w, errors=True) if not any(h in x for h in HARMLESS)]
    t.check("no errors in the logs", not errors, errors[:3])
    return t
