"""Recordings: the game lets a creature live or fight for a while, as fast as this computer can, and writes down everything in every tick. A test then asks what it wants to know, without the game.

`Play.record` makes them (`play.py`), and `Watch.java` of the runtime writes them. A recording is kept in `.mcfa/recordings/` under a mark of all that it depends on, so the same question costs nothing the next time.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import paths
from ..errors import McfaError
from . import behave, lab

TICKS = behave.TICKS
KEEPS = True                                           # False: play it again, whatever is kept
KEPT = 300                                             # recordings of one project; the oldest go
WAYS = ("mix", "stand", "circle", "run", "me")
WORLDS = ("overworld", "the_nether", "the_end")
WEARS = {"none": (0, 0), "leather": (7, 0), "gold": (11, 0), "chainmail": (12, 0), "iron": (15, 0), "diamond": (20, 8), "netherite": (20, 12)}       # a whole set: armor and toughness
HIGH = 100                                             # where the floor is that is made in the Nether and the End
WAITS = 15                                             # seconds in which it has to begin an attack that is asked for
EARLY = 0.15                                           # seconds that an attack may end before its clip does
BEFORE = 3                                             # seconds that a failure tells of


def wears(armor) -> tuple[float, float]:
    """Armor and toughness of what somebody wears."""
    if isinstance(armor, str):
        if armor not in WEARS:
            raise McfaError(f"armor {armor!r}", "there is no such armor", f"use {', '.join(WEARS)}, or the number of armor points")
        return WEARS[armor]
    return float(armor), 0.0


@dataclass
class Scene:
    """What a recording is of. Two with the same one are the same recording."""
    kind: str
    seconds: float
    at: tuple = (0, 0, 6)                              # where it begins, from the middle: x, height, z
    attack: "str | None" = None
    players: int = 1
    way: str = "mix"
    stand: "tuple | None" = None                       # where the first player begins
    armor: tuple = (0, 0)
    armed: bool = False
    health: "float | None" = None
    fight: bool = True
    land: str = "flat"
    where: str = "overworld"
    flags: tuple = ()
    numbers: dict = field(default_factory=dict)
    then: dict = field(default_factory=dict)           # second -> commands
    seed: int = 1
    nbt: str = ""
    count: int = 1


# ---- what somebody asks ----

class Now:
    """One moment of a recording: `now.y`, `now.attack`."""
    whole = True
    HAS = {"at": "seconds since the beginning", "x": "", "y": "", "z": "", "yaw": "degrees that its body is turned", "roll": "degrees that it leans to its right", "nose": "degrees that its nose points up", "high": "blocks above the ground",
           "ground": "whether it stands", "air": "whether it flies by itself", "swims": "", "in_block": "whether its body is in a block", "limbs": "share of its bones that stick in a block, 0 to 1", "attack": "its attack that goes on, or None",
           "clip": "the clip on top, or None", "base": "the looping clip under it", "enemy": "whether it has one", "sees": "whether it sees the player", "goes": "whether it is on its way", "note": "what its mind says", "health": "points that it has left",
           "apart": "blocks between it and the first player"}

    def __init__(self, recording: "Recording", row: dict):
        self._of, self._row = recording, row

    def __getattr__(self, name: str):
        if name.startswith("_") or name not in Now.HAS:
            raise AttributeError(f"a moment has no {name!r}; it has: {', '.join(Now.HAS)}, players, flag(name), number(name) and turned(bone)")
        row = self._row
        if name == "at":
            return row["tick"] / TICKS
        if name == "apart":
            return math.dist((row["x"], row["y"], row["z"]), (row["px"], row["py"], row["pz"]))
        v = row.get({"in_block": "stuck_in"}.get(name, name))
        return bool(v) if name in ("ground", "air", "swims", "in_block", "enemy", "sees", "goes") else v

    @property
    def players(self) -> list[dict]:
        """Of each player what it lost so far, its health and its place: `now.players[0]["health"]`."""
        return [dict(zip(("hits", "lost", "health", "x", "y", "z"), e)) for e in self._row["each"]]

    def flag(self, name: str) -> bool:
        """Whether this flag was on."""
        return bool(self._of._value("flag", name, self._row["tick"]))

    def number(self, name: str) -> int:
        """What this number that it remembers was."""
        return self._of._value("number", name, self._row["tick"])

    def turned(self, bone: str) -> tuple:
        """Degrees that a bone was turned, (x, y, z), by all that moves it together."""
        return tuple(self._bone(bone)[:3])

    def moved(self, bone: str) -> tuple:
        """Pixels that a bone was away from its place."""
        return tuple(self._bone(bone)[3:])

    def _bone(self, bone: str) -> list:
        bones = self._of.bones
        if bone not in bones:
            raise McfaError(f"bone {bone!r}", "it has no such bone", f"use one of: {', '.join(bones)}")
        i = 6 * bones.index(bone)
        return self._row["pose"][i:i + 6]


Now.__doc__ += "\n\nIt has: " + "; ".join(f"{k}{f' ({v})' if v else ''}" for k, v in Now.HAS.items()) + ". And what is below."


class Attack:
    """One attack of a recording."""

    def __init__(self, name: str, at: float, seconds: float, whole: "float | None", hits: int, lost: float, ended: str):
        self.name, self.at, self.seconds, self.whole, self.hits, self.lost, self.ended = name, at, seconds, whole, hits, lost, ended

    @property
    def broken(self) -> bool:
        """Whether it ended before its clip did."""
        return self.ended != "over" and self.whole is not None and self.seconds < self.whole - EARLY

    def __repr__(self) -> str:
        return f"{self.name} at {self.at:.1f} s" + (f", broken off after {self.seconds:.1f} of {self.whole:.1f} s" if self.broken else "")


class Attacks(list):
    """The attacks of a recording, in order."""

    def __init__(self, all_, minutes: float, has: list[str]):
        super().__init__(all_)
        self._minutes, self._has = minutes, has

    @property
    def per_minute(self) -> float:
        """How many of them in a minute."""
        return round(len(self) / self._minutes, 1)

    @property
    def broken(self) -> list[Attack]:
        """Those that ended before their clip did."""
        return [a for a in self if a.broken]

    @property
    def never(self) -> list[str]:
        """The attacks that it has and did not use once."""
        did = {a.name for a in self}
        return [n for n in self._has if n not in did]

    @property
    def longest_rest(self) -> float:
        """The most seconds from the end of one to the next."""
        return round(max((b.at - a.at - a.seconds for a, b in zip(self, self[1:])), default=0.0), 1)

    def count(self, name: str) -> int:
        """How often it did this one."""
        return sum(a.name == name for a in self)


class Opponent:
    """What one player went through."""

    def __init__(self, number: int, blows: list[dict], lowest: float, minutes: float, seconds: float, hunted: float):
        self.number, self.blows, self.lowest, self._minutes, self._seconds, self.hunted = number, blows, lowest, minutes, seconds, hunted

    @property
    def lost(self) -> float:
        """Points of health that it lost in all; 2 is a heart."""
        return round(sum(b["lost"] for b in self.blows), 1)

    @property
    def hits(self) -> int:
        """How often it was hurt."""
        return len(self.blows)

    @property
    def per_minute(self) -> float:
        """Points of health lost in a minute."""
        return round(self.lost / self._minutes, 1)

    @property
    def longest_rest(self) -> float:
        """The most seconds in which nothing hurt it."""
        when = [0.0, *(b["at"] for b in self.blows), self._seconds]
        return round(max(b - a for a, b in zip(when, when[1:])), 1)

    def worst(self, seconds: float = 3) -> float:
        """The most health that it lost in so many seconds. 20 is all that a player has."""
        return round(max((sum(b["lost"] for b in self.blows if a["at"] <= b["at"] < a["at"] + seconds) for a in self.blows), default=0.0), 1)

    def by(self, what: str) -> float:
        """Points of health that it lost by one thing. what: the name of an attack, a kind of damage such as "minecraft:fall", or the creature or thing that did it."""
        return round(sum(b["lost"] for b in self.blows if what in (b["attack"], b["kind"], b["by"])), 1)


class Players(list):
    """All players of a recording."""

    @property
    def longest_rest(self) -> float:
        """The most seconds in which one of them was left alone."""
        return max(p.longest_rest for p in self)

    @property
    def lost(self) -> float:
        """Points of health that all of them lost together."""
        return round(sum(p.lost for p in self), 1)


class Recording:
    """Everything that happened while a creature was watched."""

    def __init__(self, scene: Scene, rows: list[dict], events: list[dict], bones: list[str], clips: dict[str, float], attacks: list[str]):
        self.scene, self.rows, self.events, self.bones, self._clips, self._has = scene, rows, events, bones, clips, attacks
        if not rows:
            raise McfaError(f"record {scene.kind}", "it was not there for one tick", "see whether it goes away by itself, or cannot be at that place")
        self._end = rows[-1]["tick"]

    def __repr__(self) -> str:
        return f"{self.scene.kind.split(':')[-1]} for {self.seconds:g} s"

    def _on(self, row: dict) -> Now:
        return Now(self, row)

    # ---- in time ----

    @property
    def seconds(self) -> float:
        """How long it is."""
        return self._end / TICKS

    @property
    def moments(self) -> list[Now]:
        """Every tick of it."""
        return [self._on(r) for r in self.rows]

    def now(self, at: float) -> Now:
        """The moment so many seconds after the beginning."""
        return self._on(min(self.rows, key=lambda r: abs(r["tick"] - at * TICKS)))

    def first(self, test) -> "Now | None":
        """The first moment for which this is true, or None: `r.first(lambda now: now.high < 1)`. test: a function that gets a moment."""
        return next((m for m in self.moments if test(m)), None)

    def share(self, test) -> float:
        """For how much of the time this is true, 0 to 1. test: a function that gets a moment."""
        return round(sum(bool(test(m)) for m in self.moments) / len(self.rows), 3)

    def happened(self, what: "str | None" = None, name: "str | None" = None) -> list[dict]:
        """What happened in between, in order, each with "at" in seconds. what: only "hurt", "died", "came", "gone", "effect", "flag" or "number". name: only of this creature, item, effect, flag or number."""
        out = []
        for e in self.events:
            said = (e.get("type"), e.get("item"), e.get("id"), e.get("name"))
            if (what is None or e["what"] == what) and (name is None or any(name in (n, str(n).partition(":")[2]) for n in said)):
                out.append({**e, "at": e["tick"] / TICKS, **({"place": e["at"]} if isinstance(e.get("at"), list) else {})})
        return out

    def _value(self, what: str, name: str, tick: int) -> int:
        """A flag or number at that tick: what it was made last, or as the scene begins."""
        last = next((e["value"] for e in reversed(self.events) if e["tick"] <= tick and e["what"] == what and e["name"] == name), None)
        if last is not None:
            return last
        if what == "flag":
            later = next((e["value"] for e in self.events if e["what"] == what and e["name"] == name), None)
            return int(name in self.scene.flags) if later is None else 1 - later
        return self.scene.numbers.get(name, 0)

    # ---- who was there ----

    @property
    def died(self) -> "float | None":
        """After how many seconds it died, or None."""
        return next((e["at"] for e in self.happened("died") if e["who"] == "creature 0"), None)

    @property
    def attacks(self) -> Attacks:
        """What it did, in order, with what each of them cost the players."""
        out, k, rows = [], 0, self.rows
        while k < len(rows):
            name = rows[k]["attack"]
            end = next((j for j in range(k, len(rows)) if rows[j]["attack"] != name), len(rows))
            if name:
                a, b = rows[k - 1] if k else {"each": [[0, 0]] * len(rows[0]["each"])}, rows[end - 1]
                ended = "over" if end == len(rows) else rows[end]["clip"] or ""
                blows = [e for e in self.events if e["what"] == "hurt" and e["who"].startswith("player") and rows[k]["tick"] <= e["tick"] <= b["tick"]]
                out.append(Attack(name, rows[k]["tick"] / TICKS, (end - k) / TICKS, self._clips.get(name), sum(y[0] - x[0] for x, y in zip(a["each"], b["each"])), round(sum(e["lost"] for e in blows), 1), ended))
            k = end
        return Attacks(out, self.seconds / 60, self._has)

    @property
    def players(self) -> Players:
        """Whom it fought, one for each."""
        out, minutes, doing = Players(), self.seconds / 60, {r["tick"]: r["attack"] or r["clip"] for r in self.rows}
        for k in range(len(self.rows[0]["each"])):
            blows = [{**e, "at": e["tick"] / TICKS, "attack": doing.get(e["tick"]) or doing.get(e["tick"] - 1)} for e in self.events if e["what"] == "hurt" and e["who"] == f"player {k}"]
            lowest = min([*(e["left"] for e in blows), *(r["each"][k][2] for r in self.rows)])
            out.append(Opponent(k, blows, lowest, minutes, self.seconds, sum(r["whom"] == k for r in self.rows) / len(self.rows)))
        return out

    @property
    def player(self) -> Opponent:
        """The first of them."""
        there = self.players
        if not there:
            raise McfaError(f"record {self.scene.kind}", "nobody fought it", "leave out calm=True")
        return there[0]

    @property
    def behavior(self) -> dict:
        """The numbers of `mcfa lab behave`: how long it stood still, got stuck, turned too fast and more."""
        return behave.measure(self.rows, self._has if self.scene.fight else (), self.scene.fight)

    def jerks(self, turn: float = 40, move: float = 1.0) -> list[str]:
        """Where something anybody would see jumps in one tick, the worst first and one for each clip. turn: degrees that the speed of a bone, of its lean or of its yaw may change. move: blocks that the speed of the whole may."""
        import numpy as np
        if len(self.rows) < 4:
            return []
        rows = self.rows
        wrap = lambda a: (np.diff(a, axis=0) + 180) % 360 - 180                       # noqa: E731
        pose = np.array([r["pose"] for r in rows], float).reshape(len(rows), -1, 6)
        bones = np.abs(np.diff(wrap(pose[:, :, :3]), axis=0)).max(-1)
        lean = np.abs(np.diff(wrap(np.array([[r["roll"], r["nose"], r["yaw"]] for r in rows], float)), axis=0))
        place = np.linalg.norm(np.diff(np.array([[r[k] for k in "xyz"] for r in rows], float), n=2, axis=0), axis=1)
        found = [(v / turn, f"{self.bones[int(bones[i].argmax())]} by {v:.0f} degrees", i) for i, v in enumerate(bones.max(1)) if v > turn]
        found += [(lean[i].max() / turn, f"its {('lean', 'nose', 'yaw')[int(lean[i].argmax())]} by {lean[i].max():.0f} degrees", i) for i in range(len(lean)) if lean[i].max() > turn]
        found += [(v / move, f"its place by {v:.1f} blocks", i) for i, v in enumerate(place) if v > move]
        out, seen = [], set()
        for _, what, i in sorted(found, key=lambda f: (-f[0], f[2])):
            clip = rows[i + 1]["clip"] or rows[i + 1]["base"] or "no clip"
            if clip not in seen:
                seen.add(clip)
                out.append(f"{what} at {rows[i + 1]['tick'] / TICKS:.2f} s, in {clip}")
        return out

    # ---- for who reads that it failed ----

    def story(self, at: "float | None" = None) -> str:
        """What happened in the seconds before a moment. at: that moment; without it the end."""
        at = self.seconds if at is None else at
        row, out = self.now(at)._row, []
        for e in self.happened():
            if not at - BEFORE <= e["at"] <= at + 1e-6:
                continue
            what = e["what"]
            said = {"hurt": lambda: f"{e['who']} loses {e['lost']:g} by {e['kind'].partition(':')[2]}", "died": lambda: f"{e['who']} dies", "came": lambda: f"{e.get('item') or e['type']} comes", "gone": lambda: f"{e.get('item') or e['type']} goes",
                    "effect": lambda: f"effect {e['id'].partition(':')[2]}", "flag": lambda: f"{e['name']} {'on' if e['value'] else 'off'}", "number": lambda: f"{e['name']}={e['value']}"}[what]()
            out.append(f"{e['at']:.1f} s {said}")
        before = [a for a in self.attacks if a.at <= at][-2:]
        here = f"at {at:.2f} s it is at {row['x']:.1f} {row['y']:.1f} {row['z']:.1f}, {row['high']:.1f} above the ground, clip {row['clip'] or row['base']}, health {row['health']:g}"
        return "; ".join([here, *(repr(a) for a in before), *out[-6:]])


class Recordings(list):
    """The same scene more than once, each time with other dice. Ask one of them, or all: `r.worst(lambda x: x.player.lost)`."""

    def worst(self, what) -> float:
        """The highest of them. what: a function that gets a recording."""
        return max(what(r) for r in self)

    def least(self, what) -> float:
        """The lowest of them. what: a function that gets a recording."""
        return min(what(r) for r in self)

    def mean(self, what) -> float:
        """The middle of them. what: a function that gets a recording."""
        return sum(what(r) for r in self) / len(self)


# ---- keeping them ----

def _used(files: dict[str, bytes], kind: str) -> dict[str, bytes]:
    """What the server needs to know of this creature: its own file, and every file that one of those names."""
    about = {p: d for p, d in files.items() if p.startswith(("mcforall/", "data/")) and p.endswith(".json") and not p.startswith("mcforall/models/")}
    named: dict[str, list[str]] = {}
    for p in about:
        named.setdefault(p.rsplit("/", 1)[-1].removesuffix(".json"), []).append(p)
    out, todo = {}, [kind.partition(":")[2]]
    done = set(todo)
    always = [p for p in about if p.count("/") == 1]                                  # rules and the like are about everybody
    while todo or always:
        for p in [*named.get(todo.pop(), ()), *always] if todo else always:
            if p in out:
                continue
            out[p] = about[p]
            for word in {w.decode().split(":")[-1] for w in re.findall(rb'"((?:[a-z0-9_.-]+:)?[a-z0-9_./-]+)"', about[p])} - done:
                done.add(word)
                todo.append(word)
        always = []
    return out


_marks: dict[int, dict] = {}


def mark(mod, scene: Scene) -> str:
    """A name for a recording, which changes with the scene, with the creature and all that it refers to, with the runtime and with the game."""
    from ..export.java import java_files
    from ..export.build import _same_hitboxes
    if id(mod) not in _marks:
        _same_hitboxes(mod)
        jar = paths.runtime_jar()
        _marks[id(mod)] = {"files": java_files(mod), "runtime": hashlib.sha256(jar.read_bytes()).hexdigest() if jar.is_file() else ""}
    made = _marks[id(mod)]
    h = hashlib.sha256(json.dumps([asdict(scene), made["runtime"], mod.minecraft, mod.id], sort_keys=True, default=str).encode())
    for p, d in sorted(_used(made["files"], scene.kind).items()):
        h.update(p.encode() + d)
    return h.hexdigest()[:20]


def _file(mod, scene: Scene) -> Path:
    return mod.root / ".mcfa" / "recordings" / f"{scene.kind.partition(':')[2]}-{mark(mod, scene)}.json.gz"


def _about(mod, kind: str) -> tuple[list[str], dict[str, float], list[str]]:
    from ..behavior import ATTACKS
    e = mod.entities.get(kind.removeprefix(f"{mod.id}:"))
    return ([b.name for b in e.model.bones], {n: c.length for n, c in e.model.clips.items()}, list(dict.fromkeys(b.params["clip"] for b in e.behavior if b.type in ATTACKS))) if e else ([], {}, [])


def _keep(file: Path, rows: list, events: list) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps({"rows": [[r.get(f) for f in behave.FIELDS] for r in rows], "events": events}, separators=(",", ":")).encode(), 3, mtime=0))
    tmp.replace(file)
    old = sorted(file.parent.glob("*.json.gz"), key=lambda p: p.stat().st_mtime)
    for p in old[:-KEPT]:
        p.unlink(missing_ok=True)


def kept(mod, scene: Scene) -> "Recording | None":
    """The recording of this scene that was made before, when nothing that it depends on has changed."""
    file = _file(mod, scene)
    if not KEEPS or not file.is_file():
        return None
    try:
        d = json.loads(gzip.decompress(file.read_bytes()))
    except (OSError, EOFError, ValueError):
        return None
    file.touch()                                       # the one that is asked for stays longest
    return Recording(scene, [dict(zip(behave.FIELDS, r)) for r in d["rows"]], d["events"], *_about(mod, scene.kind))


def make(mod, scene: Scene, keep: bool = True) -> Recording:
    """Let the game do it. The lab has to run this mod."""
    rows, events = _take(scene, mod)
    if keep:
        _keep(_file(mod, scene), rows, events)
    return Recording(scene, rows, events, *_about(mod, scene.kind))


# ---- making them ----

_ground: list = []                                     # the land that is there now, so the same one is not made again


def forget() -> None:
    """Somebody else may have changed the land."""
    _ground.clear()


def level() -> None:
    """The flat ground of every other test again."""
    if _ground and _ground[0] == "overworld" and _ground[1] != "flat":
        behave.tidy()
    forget()


def _prepare(s: Scene) -> tuple[str, float]:
    """The land of a scene. Returns what goes in front of its commands, and the height of the floor."""
    inside, r = f"execute in minecraft:{s.where} ", behave.RADIUS
    floor = lab.GROUND if s.where == "overworld" else HIGH
    want = [s.where, s.land, s.seed if s.land not in ("flat", "island") else 0]
    if _ground != want:
        lab.command(f"{inside}run forceload add {-r - 8} {-r - 8} {r + 8} {r + 8}")
        _land_is_there(inside, r + 7)
        if s.land != "island":
            if s.where != "overworld":
                lab.command(f"{inside}run fill {-r - 2} {floor - 1} {-r - 2} {r + 2} {floor - 1} {r + 2} minecraft:{'netherrack' if s.where == 'the_nether' else 'end_stone'}")
            lab.command(f"{inside}positioned 0 {floor} 0 run mcfa watch land {s.land} {r} {s.seed}")
        _ground[:] = want
    lab.command(f"{inside}positioned 0 {floor} 0 run mcfa watch clear 200")
    return inside, floor


def _land_is_there(inside: str, r: int) -> None:
    """New land takes this computer some seconds, however fast the game goes meanwhile."""
    end = time.monotonic() + 90
    while not all(x.startswith("Test passed") for x in lab.command(*(f"{inside}if loaded {x} {HIGH} {z}" for x in (-r, 0, r) for z in (-r, 0, r)))):
        if time.monotonic() > end:
            raise McfaError("a recording", "the land does not come", "see `mcfa lab log server`")
        lab.sleep(0.05)
        time.sleep(0.02)
    lab.sleep(1)                                       # and a moment later what lives there can move


def _take(s: Scene, mod) -> tuple[list[dict], list[dict]]:
    lab.needs_flat("a recording")
    file, me = behave._file(), "@e[tag=mcfa_watched,limit=1]"
    file.unlink(missing_ok=True)
    lab.command("mcfa watch end")
    inside, floor = _prepare(s)
    if s.way != "me":                                  # or it would fight the one who watches
        lab.command(f"gamemode spectator {lab.VIEWER}", f"{inside}run tp {lab.VIEWER} 0 {floor + 30} 0")
    x, up, z = s.at
    over = "positioned over motion_blocking_no_leaves " if s.land == "island" else ""
    place = f"{inside}positioned {x + 0.5:g} {floor:g} {z + 0.5:g} {over}run "
    summons = [f'{place}summon {s.kind} ~{(i - (s.count - 1) / 2) * 3:g} ~{up:g} ~ {{Tags:["mcfa_watched"{f",{json.dumps("mcfa_first")}" if i == 0 else ""}],PersistenceRequired:1b,Rotation:[180f,0f]{s.nbt}}}' for i in range(s.count)]
    answers = lab.command(*summons)
    if not all("ummoned" in a for a in answers):
        raise McfaError(f"record {s.kind}", f"it cannot be summoned: {answers[0]}", "see whether its name is right, and `mcfa lab log server --errors`")
    first = "@e[tag=mcfa_first,limit=1]"
    begin = []
    if s.health is not None:
        full = re.search(r"([\d.]+)\D*$", lab.command(f"attribute {first} minecraft:max_health get")[0])
        begin.append(f"data modify entity {first} Health set value {float(full[1]) * s.health:.2f}f")
    begin += [f"mcfa flag {first} {n} true" for n in s.flags] + [f"mcfa number {first} {n} {v}" for n, v in s.numbers.items()]
    if begin:
        lab.command(*begin)
    words = {"radius": behave.RADIUS, "seed": s.seed, "kind": "calm" if not s.fight else "armed" if s.armed else "fight", "players": s.players, "armor": f"{s.armor[0]:g}", "tough": f"{s.armor[1]:g}"}
    words |= {"guest": "true"} if s.way == "me" else {"way": s.way}
    stand = s.stand if s.stand is not None else (30, 0) if s.land == "island" else None
    if stand is not None:
        words["at"] = f"{stand[0] + 0.5:g},{floor:g},{stand[1] + 0.5:g}"
    began = lab.command(f"{inside}run mcfa watch begin @e[tag=mcfa_watched] {' '.join(f'{k}={v}' for k, v in words.items())}")[0]
    if "Watching" not in began:
        raise McfaError(f"record {s.kind}", f"the server does not watch: {began}", "start the lab again, after an update of MCForAll")
    begins, gone = 0, 0
    try:
        if s.attack:                                   # it may have something else to do first, such as to appear; the recording begins with the attack
            if lab._until(lambda: "No MCForAll" not in lab.command(f"mcfa attack {first} {s.attack}")[0], WAITS, 0.05, game=True) is None:
                lab.command("mcfa watch tick")
                row = (behave.read(file) or [{"clip": None, "high": 0}])[-1]
                raise McfaError(f"record {s.kind}", f"it does not begin {s.attack} in {WAITS} seconds; its clip is {row['clip'] or row.get('base')}, {row['high']:.0f} blocks above the ground",
                                "give it what the attack asks for: flags= and numbers= for its when=, and at=(x, height, z) for one in the air")
            begins = int(lab.command("mcfa watch tick")[0].split(" ")[1])
        need = round(s.seconds * TICKS)
        for at, commands in sorted((float(at), c) for at, c in s.then.items()):
            lab.sleep((round(at * TICKS) - gone) / TICKS / lab.RATE)
            gone = max(gone, round(at * TICKS))
            lab.command(*(f"execute as {first} at @s run {c}" for c in ([commands] if isinstance(commands, str) else commands)))
        lab.sleep((need - gone) / TICKS / lab.RATE)
        if not lab.guest():
            lab._until(lambda: behave._written(file, begins + need) or not lab.command(f"execute if entity {me}")[0].startswith("Test passed"), 20 + s.seconds, 0.3)
    finally:
        lab.command("mcfa watch end", f"{inside}positioned 0 {floor} 0 run mcfa watch clear 200", *([f"execute in minecraft:overworld run tp {lab.VIEWER} 0 {lab.GROUND} 0"] if s.where != "overworld" else []))
    rows, events = behave.read(file), behave.happened(file)
    return ([{**r, "tick": r["tick"] - begins} for r in rows if begins < r["tick"] <= begins + need and r["one"] == 0],
            [{**e, "tick": max(0, e["tick"] - begins)} for e in events if (begins < e["tick"] or e["what"] in ("flag", "number")) and e["tick"] <= begins + need])


def along(mod, kind: str, selector: str, seconds: float) -> Recording:
    """Watch one that is in the world already, and the player of the test with it."""
    file, need = behave._file(), round(seconds * TICKS)
    file.unlink(missing_ok=True)
    began = lab.command(f"execute at {lab.VIEWER} run mcfa watch begin {selector} kind=calm guest=true")[0]
    if "Watching" not in began:
        raise McfaError(f"record {kind}", f"the server does not watch: {began}", "see whether it is still there")
    try:
        lab.sleep(need / TICKS / lab.RATE)
    finally:
        lab.command("mcfa watch end")
    rows, events = behave.read(file), behave.happened(file)
    return Recording(Scene(kind, seconds, fight=False, way="me"), [r for r in rows if r["tick"] <= need and r["one"] == 0], [e for e in events if e["tick"] <= need], *_about(mod, kind))
