"""Public helper API for writing in-game lab trials against MCForAll entities.

A trial runs against a live lab started with ``mcfa lab start``. It wraps RCON console commands,
real mouse/keyboard inputs, entity inspection, and ok/FAIL reporting into a small API so any project
can write a trial in a few lines::

    from mcforall.lab import trial

    t = trial.Trial("my_mob")
    e = trial.fresh_entity("my_mod:my_mob", ai=True)
    trial.look(e["x"] - 3.0, e["y"] + 1.62, e["z"], (e["x"], e["y"] + 1.0, e["z"]))
    trial.click(1)
    t.check("entity takes damage", trial.until(lambda: trial.number("@e[tag=t,limit=1]", "Health") < 20, 3) is not None)
    raise SystemExit(t.finish())

Phase 1 lessons baked into these helpers:

- ``@e`` searches **all dimensions/worlds** unless given a location + distance or dimension scope.
  Always use :func:`count_entities` / :func:`count_all_dimensions` when counting entities in a world.
- Integer ``tp`` coordinates land on the **block center (+0.5)** in Minecraft.
  Use float coordinates (or ``block_center=True`` intentionally) when exact placement matters.
- Real keyboard and mouse inputs sent over X11 arrive **at least one game tick later**.
  :func:`click` and :func:`hold` wait ``settle_ticks`` (default 1) after acting so immediate checks
  do not race ahead of the tick that processes the input.
"""
from __future__ import annotations

import math
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from typing import Any, Callable

from ..errors import McfaError
from . import lab

DIMENSIONS = ("overworld", "the_nether", "the_end")
NUMBER = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"          # Minecraft writes small numbers as 1.2E-5
_barriers: set[tuple[int, int, int]] = set()          # blocks that look() put under the viewer


def clear(radius: int = 48) -> None:
    """Remove every entity near the middle of the test world. Also in the corners of the square that lab.clear() looks at, where scenery can stand by itself."""
    x, z = lab.middle()
    cmd(f"execute positioned {x} {lab.GROUND} {z} run mcfa watch clear {math.ceil(radius * 1.5)}")
    lab.clear(radius)


def whole() -> int:
    """Make the field as it was before the first test: whole ground, nobody there, noon, no rain, and no numbers of players or the world. Gives how many blocks were not as they should be."""
    v, low, square = lab.VIEWER, lab.GROUND, "fill -16 {} -16 16 {} 16 minecraft:{}"
    cmd(*(f"execute in minecraft:{w} run mcfa watch clear 100000" for w in DIMENSIONS), "time set noon", "weather clear", f"scoreboard players reset {v}", "scoreboard players reset world")
    said = cmd(*(square.format(low + a, low + b, block) for a, b, block in ((-1, -1, "grass_block"), (-3, -2, "dirt"), (-24, -4, "stone"), (0, 20, "air"), (21, 40, "air"))))
    return sum(int(n) for x in said for n in re.findall(r"filled (\d+)", x))


@contextmanager
def no_craters():
    """While this lasts, explosions leave the ground whole: what comes next would stand in the hole. Also a decorator."""
    cmd("gamerule mob_griefing false")
    try:
        yield
    finally:
        cmd("gamerule mob_griefing true")


class Trial:
    """Collects ok/FAIL checks during an in-game trial and prints a clear report."""

    def __init__(self, name: str = "trial") -> None:
        self.name = name
        self.results: list[dict[str, Any]] = []
        self.failed: list[str] = []
        self.sections: list[tuple[float, str]] = []    # when each began

    def section(self, title: str) -> None:
        """Print a section header for a group of related checks."""
        self.sections.append((time.monotonic(), title))
        print(f"-- {title}", flush=True)

    def check(self, what: str, ok: bool, detail: object = "") -> bool:
        """Record and print a single check result; returns ``bool(ok)``."""
        passed_check = bool(ok)
        detail_str = "" if detail == "" else str(detail)
        self.results.append({"what": what, "ok": passed_check, "detail": detail_str})
        suffix = f": {detail_str}" if detail_str else ""
        print(f"{'ok  ' if passed_check else 'FAIL'} {what}{suffix}", flush=True)
        if not passed_check:
            self.failed.append(what)
        return passed_check

    @property
    def passed_count(self) -> int:
        """Number of checks that passed so far."""
        return len(self.results) - len(self.failed)

    @property
    def ok(self) -> bool:
        """True when no recorded checks failed."""
        return not self.failed

    def summary(self) -> str:
        """Return a one-line summary of the trial outcome."""
        total = len(self.results)
        if self.ok:
            return f"all passed ({total}/{total})"
        return f"FAILED ({self.passed_count}/{total}): {self.failed}"

    def finish(self, *, exit_process: bool = False) -> int:
        """Print the trial summary and return exit code 0 (all ok) or 1 (failures)."""
        self.longest()
        print(self.summary(), flush=True)
        code = 0 if self.ok else 1
        if exit_process:
            sys.exit(code)
        return code

    def longest(self) -> None:
        """Print which sections took the most time, when all of it took more than a minute."""
        ends = [at for at, _ in self.sections[1:]] + [time.monotonic()]
        took = sorted(((end - at, title) for (at, title), end in zip(self.sections, ends)), reverse=True)
        if sum(s for s, _ in took) > 60:
            print("longest: " + ", ".join(f"{title} {s:.0f}s" for s, title in took[:8]), flush=True)


def cmd(*commands: str) -> list[str]:
    """Run one or more server console commands (without leading ``/``) and return their answers."""
    return lab.command(*commands)


def number(selector: str, path: str) -> float:
    """Read a numeric NBT field from an entity via ``data get entity``; returns ``nan`` if missing."""
    answer = cmd(f"data get entity {selector} {path}")[0]
    found = re.search(rf"data: ({NUMBER})", answer)
    return float(found[1]) if found else math.nan


def attribute(selector: str, name: str) -> float:
    """What an attribute of somebody is now, with everything that changes it."""
    out = cmd(f"attribute {selector} minecraft:{name} get")[0]
    found = re.findall(r"-?\d+(?:\.\d+)?(?:[eE]-?\d+)?", out)
    return float(found[-1]) if found else 0.0


def attribute_base(selector: str, name: str) -> float:
    """What an attribute of somebody is of itself; 0 when they do not have it."""
    found = re.search(rf"is ({NUMBER})", cmd(f"attribute {selector} minecraft:{name} base get")[0])
    return float(found[1]) if found else 0.0


def meet(who: "str | None", when: "str | None", yes: bool = True) -> list[str]:
    """The commands that make a condition of a creature true, or untrue. What it remembers of a player is about the one who watches. who: None for the condition of an item or block, with whole names."""
    out = []
    for part in when.split("&") if when else ():
        if m := re.fullmatch(r"([a-z0-9_.-]+)(>=|<=|==|!=|>|<)(-?\d+)", part):
            n = int(m[3])
            fits, other = {">=": (n, n - 1), "<=": (n, n + 1), "==": (n, n + 1), "!=": (n + 1, n), ">": (n + 1, n), "<": (n - 1, n)}[m[2]]
            out.append(f"execute as {lab.VIEWER} run mcfa {f"number {who}" if who else "score"} {m[1]} {fits if yes else other}")
        else:
            out.append(f"mcfa flag {who} {part.lstrip('!')} {str(part.startswith('!') != yes).lower()}")
    return out


def plain(text) -> str:
    """The longest piece of a text for players that has no numbers in it, in English."""
    return max(re.split(r"\{[^{}]*\}", text if isinstance(text, str) else text["en_us"]), key=len).strip()


def place(selector: str) -> list[float]:
    """Read an entity's ``[x, y, z]`` position from its NBT ``Pos`` list (empty list if missing)."""
    answer = cmd(f"data get entity {selector} Pos")[0]
    return [float(x) for x in re.findall(rf"({NUMBER})d\b", answer)]


def passed(command: str) -> bool:
    """Run a conditional command (such as ``execute if ...``) and return whether it passed."""
    return "passed" in cmd(command)[0].lower()


def clip_index(entity_type: str, name: str) -> int:
    """Look up a clip's numeric index for ``entity_type`` from the server's ``mcfa list`` output."""
    line = next(a for a in cmd("mcfa list")[0].split("\n") if a.startswith(entity_type))
    return line.split(": ", 1)[1].split(", ").index(name)


def count_entities(entity_type: str, dimension: str = "overworld") -> int:
    """Count entities of ``entity_type`` strictly inside one Minecraft dimension.

    Phase 1 lesson: bare ``@e[type=...]`` matches entities across **all** dimensions. Providing
    ``execute in minecraft:<dimension>`` together with ``x=0,y=0,z=0,distance=..30000000`` restricts
    the query to that single dimension.
    """
    dim = dimension.removeprefix("minecraft:")
    answer = cmd(f"execute in minecraft:{dim} run execute if entity @e[type={entity_type},x=0,y=0,z=0,distance=..30000000]")[0]
    found = re.search(r"(?i)count: (\d+)", answer)
    return int(found[1]) if found else 1 if "passed" in answer.lower() else 0


def count_all_dimensions(entity_type: str, dimensions: tuple[str, ...] = DIMENSIONS) -> dict[str, int]:
    """Count entities of ``entity_type`` in each dimension, returning ``{dimension: count}``."""
    return {dim: count_entities(entity_type, dim) for dim in dimensions}


def find_entity(entity_type: str, view: dict | None = None, *, alive_only: bool = True) -> dict | None:
    """Return the matching entity in the Java client view that is nearest to the middle of the test world (or ``None`` if absent)."""
    entities = (view if view is not None else lab.client_view())["entities"]
    found = [e for e in entities if e["type"] == entity_type and not (alive_only and e.get("health", 1) <= 0)]
    return min(found, key=lambda e: math.hypot(e.get("x", 0), e.get("z", 0)), default=None)


def until(test: Callable[[], Any], seconds: float, step: float = 0.1) -> Any:
    """Poll ``test()`` every ``step`` seconds until it returns a truthy value or ``seconds`` elapse. With a guest those are seconds of the game, which waits while ``test()`` asks."""
    return lab._until(test, seconds, step, game=True)


def sees(what: str) -> bool:
    """Whether there is a client that draws, for what only somebody with eyes can tell. Without one it says that this was not checked."""
    if not lab.guest():
        return True
    print(f"not checked without a client: {what}", flush=True)
    return False


def wait_for_view(test: Callable[[dict], Any], what: str, seconds: float = 15.0) -> dict:
    """Wait until the Java client's reported view satisfies ``test(view)``."""
    return lab.wait_for_view(test, what, seconds)


def skip(ticks: int) -> None:
    """Let this many ticks go by as fast as the game can. Without a client they are over when this returns; with one they still go on."""
    if lab.guest():
        lab.run_ticks(ticks)
    else:
        cmd(f"tick sprint {ticks}")


def wait_ticks(ticks: int = 1, timeout: float = 10.0) -> dict:
    """Wait until the Java client advances by at least ``ticks`` game ticks.

    Useful after keyboard or mouse inputs, which arrive at least one game tick after X11 dispatches them.
    """
    if ticks <= 0:
        return lab.client_view()
    start_tick = lab.client_view()["tick"]
    return lab.wait_for_view(lambda v: v["tick"] >= start_tick + ticks, f"{ticks} client tick(s)", timeout)


def tp(
    target: str,
    x: float,
    y: float,
    z: float,
    yaw: float | None = None,
    pitch: float | None = None,
    *,
    block_center: bool = False,
) -> list[str]:
    """Teleport ``target`` to ``(x, y, z)`` (with optional ``yaw`` and ``pitch``).

    Phase 1 lesson: in Minecraft, integer ``tp`` coordinates snap to the **block center (+0.5)**.
    This helper formats floating-point coordinates explicitly; pass ``block_center=True`` only when
    you intentionally want ``(floor(x) + 0.5, y, floor(z) + 0.5)``.
    """
    if block_center:
        x = math.floor(x) + 0.5
        z = math.floor(z) + 0.5
    coords = f"{x:.4f} {y:.4f} {z:.4f}"
    if yaw is not None and pitch is not None:
        coords += f" {yaw:.2f} {pitch:.2f}"
    return cmd(f"tp {target} {coords}")


def look(
    x: float,
    y: float,
    z: float,
    at: tuple[float, float, float],
    *,
    floor: bool = True,
    settle_ticks: int = 8,
) -> dict:
    """Place the viewer's eyes at ``(x, y, z)`` looking at ``at`` and wait until settled.

    When ``floor=True`` and the viewer stands above the flat world ground, a barrier block is placed under the
    viewer's feet so survival mode does not fall. The next :func:`look` or :func:`clear_barriers` takes it away:
    creatures land on whatever is the highest block, also when nobody can see it.
    """
    clear_barriers()
    feet = math.floor(y - 1.62 + 0.5) if floor else y - 1.62
    eye = feet + 1.62
    dx, dy, dz = at[0] - x, at[1] - eye, at[2] - z
    yaw = math.degrees(math.atan2(-dx, dz))
    pitch = -math.degrees(math.atan2(dy, math.hypot(dx, dz)))
    if floor and feet > lab.GROUND:
        block = (math.floor(x), feet - 1, math.floor(z))
        cmd("setblock {} {} {} minecraft:barrier".format(*block))
        _barriers.add(block)
    tp(lab.VIEWER, x, feet, z, yaw, pitch)
    tick = lab.client_view()["tick"]
    return lab.wait_for_view(
        lambda v: v["tick"] > tick + settle_ticks and abs(v["player"]["x"] - x) < 0.05,
        "the viewer at its place",
    )


def clear_barriers() -> None:
    """Take away the invisible blocks that :func:`look` put under the viewer."""
    if _barriers:
        cmd(*(f"fill {x} {y} {z} {x} {y} {z} minecraft:air replace minecraft:barrier" for x, y, z in sorted(_barriers)))
        _barriers.clear()


def click(button: int = 1, *, settle_ticks: int = 1) -> None:
    """Send a real mouse click in the hidden client (1=left/attack, 3=right/use).

    Phase 1 lesson: inputs arrive at least one game tick later; ``settle_ticks`` waits for the client
    tick counter to advance before returning.
    """
    start_tick = lab.client_view()["tick"] if settle_ticks > 0 else 0
    lab.click(button)
    if settle_ticks > 0:
        lab.wait_for_view(lambda v: v["tick"] >= start_tick + settle_ticks, f"click tick +{settle_ticks}", 5)


def screen() -> dict:
    """What is open in the client: its kind and title, its buttons as (text, x, y), and its slots as (name of what is in it, x, y), in pixels of the window."""
    there = lab.client_view().get("open") or {"kind": "", "title": "", "buttons": [], "slots": []}
    return there | {"title": re.sub("[\ue000-\uf8ff]", "", there["title"])}          # what is behind a screen of a mod is a letter in its title


def button(text: str) -> "list | None":
    """The first button, or thing in a slot, that has this text on it."""
    s = screen()
    return next((b for b in (*s["buttons"], *s["slots"]) if text in b[0]), None)


def push(text: "str | None" = None, number: int = 0, slot: "int | None" = None, key: "str | None" = None) -> None:
    """Click with the mouse in what is open: on the button or thing with this text, on the button with this number, or on a slot. key: held down meanwhile."""
    s = screen()
    there = button(text) if text is not None else s["slots"][slot] if slot is not None else s["buttons"][number] if number < len(s["buttons"]) else None
    if there is None:
        raise McfaError("trial.push", f"{text if text is not None else number!r} is not on the screen", f"there are: {', '.join(b[0] for b in (*s['buttons'], *s['slots']) if b[0]) or 'none'}")
    point(there[1], there[2], key)


def point(x: float, y: float, key: "str | None" = None) -> None:
    """Click with the mouse on a place of the window, in pixels. For a guest the number of a button or slot, and which of the two it is."""
    if lab.guest():
        lab.command(f"mcfa guest choose {x}" if y == -1 else f"mcfa guest slot {x} {str(key == 'shift').lower()}")
        wait_ticks(2, 5)
        return
    lab.wake()
    held = lambda what: [what, key] if key else []                                  # noqa: E731
    subprocess.run(["xdotool", "mousemove", str(round(x)), str(round(y)), "sleep", "0.2", *held("keydown"), "click", "1", *held("keyup")], env={**os.environ, "DISPLAY": lab.DISPLAY}, check=True, capture_output=True)
    wait_ticks(2, 5)


def close() -> None:
    """Close what is open in the client."""
    if screen()["kind"]:
        lab.hold("Escape", 0.05)
        until(lambda: not screen()["kind"], 3)


def press(seconds: float, button: int = 3, key: "str | None" = None, during: "Callable[[], Any] | None" = None) -> None:
    """Hold a button of the mouse, as for eating or for a bow. key: held down meanwhile, "shift" to sneak. during: what to do again and again meanwhile."""
    if lab.guest():
        lab.command(*([f"mcfa guest sneak {str(key == 'shift').lower()}"] if key else []), f"mcfa guest down {button}")
        for _ in range(round(seconds * lab.RATE * 20)):
            if during:
                during()
            lab.run_ticks(1)
        lab.command(f"mcfa guest up {button}", *(["mcfa guest sneak false"] if key else []))
        wait_ticks(1, 5)
        return
    lab.wake()
    env = {**os.environ, "DISPLAY": lab.DISPLAY}
    steps = [(["mousedown", str(button)], seconds), (["mouseup", str(button)], 0)]
    if key:
        steps = [(["keydown", key], 0.3), *steps, (["keyup", key], 0)]
    for what, wait in steps:
        subprocess.run(["xdotool", *what], env=env, check=True, capture_output=True)
        end = time.monotonic() + wait
        while during and time.monotonic() < end:
            during()
            time.sleep(0.02)
        time.sleep(max(0.0, end - time.monotonic()))
    wait_ticks(1, 5)


def hold(key: str, seconds: float, *, settle_ticks: int = 1) -> None:
    """Hold a key in the hidden client (e.g. ``"w"``, ``"space"``, ``"shift"``, ``"F5"``).

    Phase 1 lesson: key inputs arrive at least one game tick later; ``settle_ticks`` waits after
    releasing the key so subsequent position/state checks observe the final tick.
    """
    lab.hold(key, seconds)
    if settle_ticks > 0:
        wait_ticks(settle_ticks, 5)


def setup_viewer(
    *,
    gamemode: str = "survival",
    difficulty: str = "normal",
    attack_damage: float = 10.0,
    attack_speed: float = 20.0,
) -> None:
    """Configure standard lab gamerules and viewer attributes for combat/riding trials."""
    v = lab.VIEWER
    cmd(
        f"gamemode {gamemode} {v}",
        f"difficulty {difficulty}",
        "gamerule immediate_respawn true",
        "time set noon",
        "weather clear",
        f"attribute {v} minecraft:attack_damage base set {attack_damage:g}",
        f"attribute {v} minecraft:attack_speed base set {attack_speed:g}",
    )


def fresh_entity(
    entity_type: str,
    *,
    ai: bool = False,
    rotation: float = 0.0,
    at: tuple[float, float, float] | None = None,
    tag: str = "t",
    clear_radius: int = 48,
    require_parts: bool = True,
) -> dict:
    """Remove existing entities of ``entity_type``, clear the arena, summon a fresh one, and wait for it."""
    spawn = at if at is not None else (0.5, lab.GROUND, 0.5)
    v = lab.VIEWER
    cmd(f"kill @e[type={entity_type}]", f"tp {v} 0.5 {lab.GROUND} -8.5")
    lab.wait_for_view(lambda view: find_entity(entity_type, view) is None, f"no {entity_type} left", 15)
    clear_barriers()
    clear(clear_radius)
    ai_nbt = "" if ai else "NoAI:1b,"
    cmd(
        "fill -12 -60 -12 12 -50 12 minecraft:air replace minecraft:barrier",
        f"effect clear {v}",
        f"clear {v}",
        f'summon {entity_type} {spawn[0]} {spawn[1]} {spawn[2]} {{{ai_nbt}Rotation:[{rotation}f,0f],Tags:["{tag}"]}}',
    )
    return lab.wait_for_view(
        lambda view: (e := find_entity(entity_type, view)) is not None and (not require_parts or len(e.get("parts", [])) > 0),
        f"{entity_type} visible in client",
    )


__all__ = [
    "DIMENSIONS",
    "Trial",
    "clear_barriers",
    "click",
    "clip_index",
    "cmd",
    "count_all_dimensions",
    "count_entities",
    "find_entity",
    "fresh_entity",
    "hold",
    "look",
    "no_craters",
    "number",
    "passed",
    "place",
    "setup_viewer",
    "tp",
    "until",
    "wait_for_view",
    "wait_ticks",
]
