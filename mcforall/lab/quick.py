"""`mcfa test`: the tests of a mod, as fast as they can go.

What a test can work out in Python needs no game at all, and a recording that did not change is not played again. For the rest this starts a server without a client, with a player whom it plays itself. That server stays, so
the next time only what changed goes to it; it stops when nobody asked it anything for a while, or when this computer needs the memory.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from .. import kept, paths
from ..errors import McfaError, Mistakes
from . import behave, lab, live, play, trial
from . import record as recording

IDLE = 600                                             # seconds without a question after which the server goes


class Short(trial.Trial):
    """One line for each test, and every line of what failed."""

    def __init__(self, name: str, tell=print):
        super().__init__(name)
        self._tell, self._open = tell, None

    def section(self, title: str) -> None:
        self._close()
        self._open = (title, len(self.results), time.monotonic())
        self.sections.append((time.monotonic(), title))

    def check(self, what: str, ok: bool, detail: object = "") -> bool:
        self.results.append({"what": what, "ok": bool(ok), "detail": str(detail), **({"test": self._open[0]} if self._open else {})})
        if not ok:
            self.failed.append(what)
        return bool(ok)

    def _close(self) -> None:
        if self._open is None:
            return
        title, first, began = self._open
        mine, self._open = self.results[first:], None
        bad = [r for r in mine if not r["ok"]]
        self._tell(f"{'FAIL' if bad else 'ok  '} {title} ({len(mine)} check{'s' if len(mine) != 1 else ''}, {time.monotonic() - began:.1f}s)")
        for r in bad:
            self._tell(f"       {r['what']}" + (f": {r['detail']}" if r["detail"] else ""))

    def summary(self) -> str:
        self._close()
        return super().summary()


def _runtime() -> str:
    return hashlib.sha256(paths.runtime_jar().read_bytes()).hexdigest()


def _sound(mod) -> None:
    """Refuses a project with mistakes. The same project is not checked twice."""
    from ..check.checks import check
    about, file = [live.newest([mod.root]), mod.minecraft, str(mod.detail), kept._tool(kept.NEVER).hex()], mod.root / ".mcfa" / "sound.json"
    if file.is_file() and file.read_text() == json.dumps(about):
        return
    if errors := [McfaError(i.where, i.cause, i.fix) for i in check(mod) if i.level == "error"]:
        raise Mistakes(errors)
    file.parent.mkdir(exist_ok=True)
    file.write_text(json.dumps(about))


def _jar(mod) -> Path:
    """What a server needs of this mod, without what Bedrock players get: that takes longest, and nobody of them comes."""
    from ..export.build import LAB, _for_server, _nested, _replace, _runtime, _same_hitboxes
    from ..export.files import json_bytes, zip_bytes
    from ..export.java import java_files, mod_json
    _same_hitboxes(mod)
    inside, out = _nested(_runtime()), mod.root / LAB / f"{mod.id}-{mod.version}+{mod.minecraft}-quick-server.jar"
    out.parent.mkdir(parents=True, exist_ok=True)
    _replace(out, zip_bytes({**{n: d for n, d in java_files(mod).items() if _for_server(n)}, **inside, "fabric.mod.json": json_bytes(mod_json(mod, "server", inside), compact=False)}))
    return out


def warm() -> bool:
    """Whether the lab is a server that was only left running for the next test."""
    return lab.guest() and bool(lab._state().get("warm"))


def make_room() -> bool:
    """Stop a server that was only left running. Returns whether the lab is free."""
    if warm():
        lab.stop(save=False)
    return not (lab.alive(lab.SERVER) or lab.alive(lab.CLIENT))


def enter(mod, tell=print) -> None:
    """Bring this mod into the game: the server that is there gets what changed, or else one starts."""
    paths.use(mod.minecraft)
    about, new = {"root": str(mod.root), "minecraft": mod.minecraft, "detail": str(mod.detail), "runtime": _runtime()}, live.newest([mod.root])
    state = lab._state()
    if lab.alive(lab.SERVER) and not state.get("warm"):
        last = lab.remembered() or {}
        if last.get("project") != str(mod.root) or paths.VERSIONS["game"] != state.get("minecraft"):
            raise McfaError("test", "the lab runs something else", "stop it with `mcfa lab stop`, when nobody needs it any more")
        if last.get("built", 0) < new:
            _sound(mod)
            _brought(live.reload([mod]), tell)
            lab.remember({**last, "built": new})
        if not lab.alive(lab.CLIENT) and not lab.guest():
            lab.invite()
        return
    if lab.alive(lab.SERVER) and {k: state["warm"].get(k) for k in about} == about:
        if state["warm"]["built"] == new:
            return
        _sound(mod)
        began = time.monotonic()
        r = live.reload([mod])
        recording.forget()
        if not r["restart"]:
            lab._save({**lab._state(), "warm": {**about, "built": new}})
            if r["changed"]:
                tell(f"     the game has the changes: {'; '.join(r['changed'][:6])} ({time.monotonic() - began:.1f}s)")
            return
    _sound(mod)
    if lab.alive(lab.SERVER):
        lab.stop(save=False)
    began = time.monotonic()
    lab.start_server([_jar(mod)], idle=IDLE)
    recording.forget()
    lab.invite()
    lab._save({**lab._state(), "warm": {**about, "built": new}})
    lab.remember({"project": str(mod.root), "detail": None, "minecraft": mod.minecraft, "also": [], "built": new, "bedrock": False, "raknet": False, "audio": False, "shipped": False, "world": lab.FLAT_WORLD, "phone_host": None, "others": []})
    tell(f"     a server without a client started ({time.monotonic() - began:.0f}s); it stays for the next time, and stops by itself")


def _brought(r: dict, tell) -> None:
    for x in r["restart"]:
        tell(f"     only after `mcfa lab restart`: {x}")


def run(mod, words: list[str], tell=print, times: int = 1) -> trial.Trial:
    """Play the tests of this mod that these words name, or all."""
    checks, there = Short("the tests of the mod", tell), []

    def once():
        if not there:
            there.append(True)
            enter(mod, tell)
    play.enter = once
    try:
        for _ in range(times):
            play.run([mod], words, 1.0, checks)
    finally:
        play.enter = None
    return checks


def show(mod, word: str, out: Path) -> dict:
    """Play one test before a client, at the usual speed, and film it."""
    from ..export.build import LAB, build
    from .film import film
    if len(chosen := play.chosen(mod, play.meant(mod, [word]))) != 1:
        raise McfaError(f"test --show {word}", "that is not one test", f"use one of: {', '.join(play.tests(mod))}" if play.tests(mod) else "write one in tests/*.py")
    word, before = next(iter(chosen)), lab._gone
    run(mod, [word], lambda *_: None)                     # how long it takes
    seconds = min(90.0, max(3.0, (lab._gone - before) / lab.TICKS + 1.5))
    if not lab.alive(lab.CLIENT):
        built = build(mod, LAB)
        if warm():                                     # it has no pictures, and would stop by itself
            lab.stop(save=False)
        if not lab.alive(lab.SERVER):
            lab.start_server([built["server"]])
            lab.remember({"project": str(mod.root), "detail": None, "minecraft": mod.minecraft, "also": [], "built": live.newest([mod.root]), "bedrock": False, "raknet": False, "audio": False, "shipped": False, "world": lab.FLAT_WORLD, "phone_host": None, "others": []})
        lab.start_client([built["client"]])
    checks = Short(next(iter(chosen)))
    recording.KEEPS = False                            # it has to happen now
    try:
        made = film(out, seconds, [(0.5, lambda: play.run([mod], [word], 1.0, checks))], pictures=20, columns=5, audio=False)
    finally:
        recording.KEEPS = True
    return {"ok": checks.ok, "film": made["film"], "sheet": made["sheet"], "checks": checks.results, "text": checks.summary()}


# ---- numbers about a fight ----

def measure(mod, name: str, minutes: float = 3, players: "int | None" = None, armor: str = "none", health: "float | None" = None, tell=print, **more) -> dict:
    """What a player meets: how often it attacks, whether it finishes what it begins, what that costs, and where it jerks. Without players and health: alone against it at three moments of its life, and then four of them."""
    checks = trial.Trial("measure")
    there = []

    def once():
        if not there:
            there.append(True)
            enter(mod, tell)
    t = play.Play(mod, checks, once)
    scenes = [(players or 1, health)] if players or health is not None else [(1, 1.0), (1, 0.6), (1, 0.3), (4, 0.6)]
    out = []
    for many, share in scenes:
        r = t.record(name, minutes=minutes, players=many, armor=armor, health=share, **more)
        out.append(numbers(r))
        tell("\n".join(told(r, out[-1], armor)))
    return {"scenes": out}


def numbers(r: recording.Recording) -> dict:
    """The numbers of one recording."""
    a, names = r.attacks, list(dict.fromkeys(x.name for x in r.attacks))
    return {"seconds": r.seconds, "players": len(r.players), "health": r.scene.health, "per_minute": a.per_minute, "longest_rest": a.longest_rest, "never": a.never, "broken": [repr(x) for x in a.broken],
            "attacks": {n: {"times": a.count(n), "broken": sum(x.name == n for x in a.broken), "lost": round(sum(p.by(n) for p in r.players), 1)} for n in names},
            "each": [{"lost_per_minute": p.per_minute, "hits": p.hits, "worst": p.worst(3), "alone": p.longest_rest, "hunted": round(p.hunted, 2), "died": sum(e["who"] == f"player {p.number}" for e in r.happened("died"))} for p in r.players],
            "jerks": r.jerks(), "died": r.died, "behavior": {k: v for k, v in r.behavior.items() if k != "moments"}}


def told(r: recording.Recording, n: dict, armor: str = "none") -> list[str]:
    """Those numbers as lines to read; what has a > deserves a look."""
    who = f"{n['players']} player{'s' if n['players'] > 1 else ''}"
    lines = [f"{r.scene.kind.split(':')[-1]}{f' at {n['health']:.0%} health' if n['health'] is not None else ''}, {who} {'without armor' if armor == 'none' else f'in {armor}'}, {n['seconds'] / 60:g} min" + (f"; it died after {n['died']:.0f} s" if n["died"] else "")]
    lines.append(f"    {n['per_minute']:g} attacks a minute, at most {n['longest_rest']:g} s from one to the next")
    for name, x in sorted(n["attacks"].items(), key=lambda i: -i[1]["lost"]):
        lines.append(f"      {name:<12} {x['times']:3} times, costs {x['lost']:g}" + (f", broken off {x['broken']}" if x["broken"] else ""))
    if n["never"]:
        lines.append(f"  > never: {', '.join(n['never'])}")
    lines += [f"  > {x}" for x in n["broken"][:5]] + ([f"  > and {len(n['broken']) - 5} more broken off"] if len(n["broken"]) > 5 else [])
    for i, p in enumerate(n["each"]):
        lines.append(f"  {'>' if p['worst'] >= 20 else ' '} {'the player' if len(n['each']) == 1 else f'player {i + 1}'}: loses {p['lost_per_minute']:g} a minute, at worst {p['worst']:g} in 3 s, is left alone for {p['alone']:g} s at most" + (f", dies {p['died']} times" if p["died"] else "")
                     + (f", is its enemy {p['hunted']:.0%} of the time" if len(n["each"]) > 1 else ""))
    lines += [f"  > jerks: {x}" for x in n["jerks"][:5]]
    bad = behave.wrong(n["behavior"])
    lines += [f"  > {behave.LIMITS[k].what}: {n['behavior'][k]:g}{behave.LIMITS[k].unit}" for k in bad]
    return lines
