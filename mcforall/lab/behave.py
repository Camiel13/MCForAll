"""How a creature behaves: `mcfa lab behave wolf` lets it live or fight for a while and says in numbers what a player would notice.

The server writes down every tick where it is and what it does (`runtime/src/main/java/mcforall/runtime/lab/Watch.java`), while a player who is not real walks, stands still, circles and runs off, the same way every
time. This page turns that into numbers, says which are bad, and draws the way that it went. `measure` needs no game.
"""
from __future__ import annotations

import contextlib
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

from ..errors import McfaError
from . import lab

LANDS = ("flat", "rough", "narrow", "water", "lava")
RADIUS = 30                                            # blocks from the middle to the edge of the land
FIELDS = ("tick", "one", "x", "y", "z", "yaw", "ground", "air", "swims", "stuck_in", "limbs", "attack", "fits", "enemy", "px", "py", "pz", "sees", "goes", "high", "clip", "hits", "note", "whom", "each", "health", "base", "roll", "nose", "pose")
TICKS = 20
STILL = 0.03                                           # blocks per tick: slower than this it stands still
ASKEW = 75                                             # degrees between where its nose points and where it goes, in the air or the water
FAST = 0.1                                             # blocks per tick: slower than this anything may drift any way
SHARP = 30                                             # degrees in one tick that anybody sees as a jump
LONG = 20                                              # ticks that something has to last before it counts


@dataclass
class Limit:
    """What is still good. what: how it is told; most: above this somebody has to look at it."""
    what: str
    most: float
    unit: str
    why: str


# What players complained about, and from where on
LIMITS = {
    "idle": Limit("stands still while the player is out of reach", 15, "%", "it has nothing to do there: a longer attack, more speed, or something in its way"),
    "idle_longest": Limit("longest of that", 4, " s", "it does not find a way, or waits for an attack"),
    "stuck": Limit("wants to go somewhere and gets nowhere", 5, "%", "it is too wide for this land, or something is in its way"),
    "body": Limit("body in a block", 1, "%", "something puts it there: `run=` with tp, or a hitbox that is too small"),
    "limbs": Limit("a wing, tail or neck in a block", 12, "%", "it is much wider than its hitbox"),
    "aimless": Limit("without an enemy while it is in a fight", 10, "%", "it lost the player: look at within= of hunt, and at chase= of home"),
    "away": Limit("more than 24 blocks from the player", 10, "%", "it keeps too far away, or gets lost"),
    "sharp": Limit("turns more than 30 degrees in one tick, per minute", 3, "", "something turns it at once: tp, or a clip"),
    "shaky": Limit("turns back and forth, per minute", 12, "", "two behaviors want something else"),
    "stops": Limit("stops or starts, per minute", 80, "", "its attacks are short and follow each other at once"),
    "jolts": Limit("starts or halts dead between its attacks, per minute", 3, "", "something pushes it, or weight=0 on something large"),
    "spin": Limit("most turning in 5 seconds", 540, " degrees", "it runs in circles"),
    "askew": Limit("flies or swims backwards or sideways", 3, "%", "something moves it that does not turn it: a push, or `drift=True` when it is meant to"),
    "same": Limit("the same attack twice in a row", 50, "%", "it has only one that fits at that distance"),
    "jumps": Limit("moves more than 1.5 blocks in one tick, per minute", 1, "", "something teleports it"),
}
MISSING = "attacks that never came"
MISTAKE = "mistake in "                                # how a note begins that the runtime makes


def read(file: Path) -> list[dict]:
    """The ticks of a file that the server wrote; one that was not finished is left out."""
    out = []
    for line in file.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, list):
            out.append(dict(zip(FIELDS, row)))
    return out


def happened(file: Path) -> list[dict]:
    """What the server wrote between the ticks: who was hurt, what came and went, and what it remembers from then on."""
    out = []
    for line in file.read_text().splitlines():
        if line.startswith("{"):
            with contextlib.suppress(ValueError):
                out.append(json.loads(line))
    return out


def _turn(a: float, b: float) -> float:
    return (b - a + 180) % 360 - 180


def _runs(flags: list[bool]) -> list[tuple[int, int]]:
    """Where it is true for a while: (first, how many)."""
    out, begin = [], None
    for i, f in enumerate([*flags, False]):
        if f and begin is None:
            begin = i
        elif not f and begin is not None:
            out.append((begin, i - begin))
            begin = None
    return out


def measure(ticks: list[dict], attacks: list[str] = (), fight: bool = True, drifts: bool = False) -> dict:
    """The numbers of one creature. attacks: the clips of those that it has. drifts: it is meant to go backwards and sideways. Every moment that is worth a look comes along in "moments", worst first."""
    n = len(ticks)
    if n < 2 * TICKS:
        raise McfaError("lab behave", f"it was only there for {n / TICKS:.1f} seconds", "it died, went away or turned into something else: look at it with `mcfa lab film`")
    minutes = n / TICKS / 60
    at = [(t["x"], t["y"], t["z"]) for t in ticks]
    step = [0.0] + [math.dist(a, b) for a, b in zip(at, at[1:])]
    turn = [0.0] + [_turn(a["yaw"], b["yaw"]) for a, b in zip(ticks, ticks[1:])]
    slow = [s < STILL for s in step]
    apart = [math.dist((t["x"], t["y"], t["z"]), (t["px"], t["py"], t["pz"])) for t in ticks]
    share = lambda flags: round(100 * sum(flags) / n, 1)          # noqa: E731
    idle = _runs([bool(fight and s and not t["attack"] and not t["fits"]) for s, t in zip(slow, ticks)])
    idle = [r for r in idle if r[1] >= LONG]
    # Two seconds in which it wanted to go and hardly did
    back = 2 * TICKS
    stuck = [i >= back and all(ticks[k]["goes"] for k in range(i - back, i, 5)) and not any(ticks[k]["attack"] for k in range(i - back, i, 5)) and math.dist(at[i], at[i - back]) < 0.7
             for i in range(n)]
    # Standing and going, each for a moment at least: legs that change their mind
    going, state, since = [], slow[0], 0
    for i, s in enumerate(slow):
        if s == state:
            since = i
        elif i - since >= 3:
            state, since = s, i
            going.append(i)
    did = [t for a, t in zip([{"attack": None}, *ticks], ticks) if t["attack"] and t["attack"] != a["attack"]]
    names = [t["attack"] for t in did]
    spins = [abs(sum(turn[i:i + 5 * TICKS])) for i in range(0, max(1, n - 5 * TICKS), 5)]
    quick = [i for i in range(n) if abs(turn[i]) > SHARP]
    shaky = [i for i in range(1, n) if turn[i] * turn[i - 1] < 0 and min(abs(turn[i]), abs(turn[i - 1])) > 3]
    far = [d > 24 for d in apart]
    # Its nose and the way that it goes. A yaw of 0 is towards +z
    askew = [False] + [not drifts and bool(b["air"] or b["swims"]) and math.hypot(b["x"] - a["x"], b["z"] - a["z"]) > FAST
                       and abs(_turn(b["yaw"], math.degrees(math.atan2(a["x"] - b["x"], b["z"] - a["z"])))) > ASKEW for a, b in zip(ticks, ticks[1:])]
    # A change of more than half its usual top speed in one tick, on its feet, in the air or in the water; an attack may be sudden, and so is a moment after it
    ways, top = [(b["x"] - a["x"], b["z"] - a["z"]) for a, b in zip(ticks, ticks[1:])], sorted(step)[int(n * 0.9)]
    jolts = [i for i in range(12, n) if math.dist(ways[i - 1], ways[i - 2]) > max(0.05, top * 0.5) and not any(t["attack"] for t in ticks[i - 12:i + 1])
             and all(t["ground"] or t["air"] or t["swims"] for t in ticks[i - 2:i + 1])]
    gaps = [(b["tick"] - a["tick"]) / TICKS for a, b in zip(did, did[1:])]
    out = {
        "seconds": round(n / TICKS, 1),
        "idle": round(100 * sum(k for _, k in idle) / n, 1), "idle_longest": round(max((k for _, k in idle), default=0) / TICKS, 1), "stuck": share(stuck), "askew": share(askew),
        "body": share([t["stuck_in"] for t in ticks]), "limbs": share([t["limbs"] > 0 for t in ticks]), "sharp": round(len(quick) / minutes, 1), "shaky": round(len(shaky) / minutes, 1),
        "stops": round(len(going) / minutes, 1), "jolts": round(len(jolts) / minutes, 1), "spin": round(max(spins, default=0)), "jumps": round(sum(s > 1.5 for s in step) / minutes, 1),
        "in_air": share([t["air"] for t in ticks]), "high": share([t["air"] and t["high"] > 3 for t in ticks]), "takeoffs": sum(b["air"] and not a["air"] for a, b in zip(ticks, ticks[1:])),
        "wander": round(max(math.hypot(x, z) for x, _, z in at), 1), "speed": round(sum(step) / n * TICKS, 2),
    }
    if fight:
        # The first seconds it may still have to notice them
        first = next((i for i, t in enumerate(ticks) if t["enemy"]), n)
        out |= {"aimless": round(100 * sum(not t["enemy"] for t in ticks[first:]) / n, 1) if first < n else 100.0, "away": share(far), "apart": round(sorted(apart)[n // 2], 1),
                "attacks": {c: names.count(c) for c in dict.fromkeys([*attacks, *names])}, "per_minute": round(len(did) / minutes, 1),
                "same": round(100 * sum(a == b for a, b in zip(names, names[1:])) / max(1, len(names) - 1)) if len(set(attacks)) > 1 else 0,
                "gap": round(sorted(gaps)[len(gaps) // 2], 1) if gaps else None, "gap_longest": round(max(gaps), 1) if gaps else None, "hits": ticks[-1]["hits"],
                "each": [(round(hits / minutes, 1), round(damage / minutes)) for hits, damage, *_ in ticks[-1].get("each") or ()]}
        out["never"] = [c for c in attacks if c not in names]
    notes = [t.get("note") for t in ticks]
    if any(notes):
        out["notes"] = {t: round(100 * notes.count(t) / n, 1) for t in dict.fromkeys(notes) if t and not t.startswith(MISTAKE)}
        out["mistakes"] = list(dict.fromkeys(t for t in notes if t and t.startswith(MISTAKE)))
    moments = [(k * 2, i, k, "idle") for i, k in idle if k > 2 * TICKS] + [(k * 3, i, k, "stuck") for i, k in _runs(stuck) if k > TICKS]
    moments += [(k * 2, i, k, "askew") for i, k in _runs(askew) if k >= TICKS / 4]
    moments += [(k, i, k, "away") for i, k in _runs(far) if fight and k > 3 * TICKS] + [(k * 2, i, k, "body") for i, k in _runs([bool(t["stuck_in"]) for t in ticks]) if k > TICKS]
    moments += [(abs(turn[i]), i, 1, "sharp") for i in quick]
    out["moments"], taken = [], []
    for _, i, k, why in sorted(moments, reverse=True):
        if all(abs(i - j) > 5 * TICKS for j in taken) and len(taken) < 5:
            taken.append(i)
            out["moments"].append({"at": round(i / TICKS, 1), "seconds": round(k / TICKS, 1), "why": why, "place": [round(v, 1) for v in at[i]]})
    return out


def wrong(m: dict) -> list[str]:
    """The names of what is worse than it should be."""
    return [k for k, limit in LIMITS.items() if (m.get(k) or 0) > limit.most and not (k == "same" and m.get("notes"))]      # what its own mind chooses is meant so


def tell(name: str, m: dict) -> list[str]:
    """The numbers as lines to read; those with a > need a look."""
    bad, lines = wrong(m), [f"{name}: {m['seconds']:g} s, {m['speed']:g} blocks per second, at most {m['wander']:g} from the middle"]
    if m["in_air"] or m["takeoffs"]:
        lines.append(f"    in the air {m['in_air']:g}%, more than 3 above the ground {m['high']:g}%, {m['takeoffs']} take-offs")
    if "attacks" in m:
        lines.append(f"    {m['per_minute']:g} attacks per minute ({', '.join(f'{c} {k}' for c, k in m['attacks'].items()) or 'it has none'}), {m['hits']} hits, usually {m['apart']:g} blocks from the player"
                     + (f", {m['gap']:g} s from one to the next, at most {m['gap_longest']:g}" if m["gap"] is not None else ""))
    if len(m.get("each", ())) > 1:
        lines.append(f"    each player per minute: {', '.join(f'{hits:g} hits for {damage}' for hits, damage in m['each'])}")
    if m.get("notes"):
        lines.append(f"    its mind says: {', '.join(f'{t} {k:g}%' for t, k in sorted(m['notes'].items(), key=lambda x: -x[1])[:8])}")
    lines += [f"  > {t}" for t in m.get("mistakes", ())]
    for k, limit in LIMITS.items():
        if k in m and (k in bad or m[k]):
            lines.append(f"  {'>' if k in bad else ' '} {limit.what}: {m[k]:g}{limit.unit}" + (f" (at most {limit.most:g})\n        {limit.why}" if k in bad else ""))
    if m.get("never"):
        lines.append(f"  > {MISSING}: {', '.join(m['never'])}\n        no moment fits them: look at range=, cooldown= and when=")
    for x in m["moments"][:3]:
        lines.append(f"    at {x['at']:g} s, for {x['seconds']:g} s: {LIMITS[x['why']].what}, at {' '.join(f'{v:g}' for v in x['place'])}")
    return lines


def chart(ticks: list[dict], m: dict, out: Path, title: str = "") -> Path:
    """The way that it went, from above: blue on the ground, orange in the air, red where it stood still or was stuck; the player in grey."""
    from PIL import Image, ImageDraw
    size, scale, half = 720, 720 / (2 * RADIUS + 8), RADIUS + 4
    image = Image.new("RGB", (size, size + 24), "#f4f2ec")
    d = ImageDraw.Draw(image)
    spot = lambda x, z: ((x + half) * scale, (z + half) * scale + 24)       # noqa: E731
    for k in range(-half // 10 * 10, half + 1, 10):
        d.line([spot(k, -half), spot(k, half)], fill="#dcd8cc")
        d.line([spot(-half, k), spot(half, k)], fill="#dcd8cc")
    for a, b in zip(ticks[::4], ticks[4::4]):
        d.line([spot(a["px"], a["pz"]), spot(b["px"], b["pz"])], fill="#b9b6ad", width=1)
    for a, b in zip(ticks[::2], ticks[2::2]):
        slow = math.dist((a["x"], a["z"]), (b["x"], b["z"])) < 2 * STILL
        color = "#d8882c" if a["air"] else "#2f6db5"
        if slow and not a["attack"] and not a["fits"] and "attacks" in m:
            x, y = spot(a["x"], a["z"])
            d.ellipse([x - 3, y - 3, x + 3, y + 3], fill="#cf3a2f")
        d.line([spot(a["x"], a["z"]), spot(b["x"], b["z"])], fill=color, width=2)
    for i, x in enumerate(m["moments"]):
        px, py = spot(x["place"][0], x["place"][2])
        d.ellipse([px - 9, py - 9, px + 9, py + 9], outline="#111111", width=2)
        d.text((px + 11, py - 6), f"{i + 1}: {x['why']} {x['at']:g}s", fill="#111111")
    d.text((8, 6), f"{title}   blue: ground, orange: air, red: stands still out of reach, grey: the player", fill="#333333")
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    return out


def lands(e) -> list[str]:
    """Where a creature is watched when nobody says where: what only swims in what it swims in."""
    swim = next((b.params for b in e.behavior if getattr(b, "type", None) == "mcforall:swim" and b.params["land"] != "walk"), None)
    return ["flat", "rough"] if swim is None else ["lava" if swim["liquid"] == "lava" else "water"]


def drifts(e) -> bool:
    return any(getattr(b, "type", None) in ("mcforall:fly", "mcforall:swim") and b.params["drift"] for b in e.behavior)


def watch(kind: str, land: str, seconds: float, seed: int = 1, fight: bool = True, speed: float = 3, count: int = 1, high: float = 0, armed: bool = False, nbt: str = "", film: "Path | None" = None, players: int = 1) -> list[dict]:
    """Let one live on this land, and return what the server wrote. speed: how many times as fast as usual the game runs meanwhile. armed: the player hits back. players: how many of them it fights. nbt: more of what it is summoned with, beginning with a comma. film: also film all of it, at the usual speed."""
    lab.needs_flat("lab behave")
    if land not in LANDS:
        raise McfaError("lab behave", f"there is no land {land!r}", f"use {', '.join(LANDS)}")
    floor, file = lab.GROUND, _file()
    file.unlink(missing_ok=True)
    if lab.guest():                                    # or it fights the one who watches
        lab.command(f"gamemode spectator {lab.VIEWER}", f"tp {lab.VIEWER} 0 {floor + 30} 0")
    keep = [f"forceload add {-RADIUS - 8} {-RADIUS - 8} {RADIUS + 8} {RADIUS + 8}"]
    up = high or (5 if land in ("water", "lava") else 0)
    lab.command(*keep, "mcfa watch end", f"execute positioned 0 {floor} 0 run mcfa watch clear 200", f"execute positioned 0 {floor} 0 run mcfa watch land {land} {RADIUS} {seed}")
    if film:
        lab.command(f"gamemode spectator {lab.VIEWER}", f"summon minecraft:item_display 14 {floor + 8} -14 {{Tags:[\"mcfa_eye\"],teleport_duration:6}}", f"tp {lab.VIEWER} 14 {floor + 8} -14 45 25")
        time.sleep(2)
        lab.command(f"spectate @e[tag=mcfa_eye,limit=1] {lab.VIEWER}")
    summons = [f"summon {kind} {(i - (count - 1) / 2) * 3 + 0.5:g} {floor + up} 0.5 {{Tags:[\"mcfa_watched\"]{nbt}}}" for i in range(count)]
    answers = lab.command(*summons)
    if not all("ummoned" in a for a in answers):
        raise McfaError("lab behave", f"{kind} cannot be summoned: {answers[0]}", "start the lab with this project")
    began = lab.command(f"mcfa watch begin @e[tag=mcfa_watched] radius={RADIUS} seed={seed} kind={'calm' if not fight else 'armed' if armed else 'fight'} players={players}")[0]
    if "Watching" not in began:
        raise McfaError("lab behave", f"the server does not watch: {began}", "only the lab can do this; start it again after an update")
    need = seconds * TICKS
    try:
        if film:
            from .film import film as record
            record(film, seconds, [], pictures=20, columns=5, audio=False)
        elif lab.guest():
            lab.run_ticks(round(need))
        else:
            lab.command(f"tick rate {TICKS * speed:g}")
            end = time.monotonic() + seconds * 3 + 20
            while time.monotonic() < end and not _written(file, need):
                time.sleep(0.5)
    finally:
        lab.command(*([] if lab.guest() else ["tick rate 20"]), "mcfa watch end", f"execute positioned 0 {floor} 0 run mcfa watch clear 200")
    ticks = read(file)
    return [t for t in ticks if t["tick"] <= need and t["one"] == ticks[0]["one"]]


def _file() -> Path:
    from . import live
    return live.folder() / "watch.jsonl"


def _written(file: Path, ticks: float) -> bool:
    """Whether the server is this far."""
    if not file.is_file():
        return False
    with file.open("rb") as f:
        f.seek(max(0, file.stat().st_size - 40000))
        lines = [x for x in f.read().decode(errors="replace").splitlines() if x.startswith("[")]
    return len(lines) > 2 and int(lines[-2][1:].split(",")[0]) >= ticks


def tidy() -> None:
    """The ground of the lab as it was."""
    lab.command(f"execute positioned 0 {lab.GROUND} 0 run mcfa watch land flat {RADIUS} 1")
