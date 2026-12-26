"""Parts of a model that move by themselves, whatever clip plays: they turn, float, swing after what carries them, and answer to what happens. See `fx.lively`.

The formulas are here for the preview and for what Bedrock gets of a clip beforehand, in `rig/Lively.java` for Java, and in `export/enlivening.py` as Molang. Tests keep them equal.
"""
import dataclasses
import math
import re

import numpy as np

from . import ir
from .pose import bone_matrices, clip_time

AXES = {"side": 0, "up": 1, "forward": 2}
STEPS = 2                                              # parts of a picture in which it swings
RISES, FALLS = 6.0, 1.5                                # per second: how quickly it livens up, and calms down again
BRIGHTER, MOST = 0.35, 2.5                             # how much of being livelier shows in its light, and the strongest that gets
FURTHEST = 50.0                                        # degrees that it can be behind
SLOW = 0.77                                            # one way of a wobble against the other, so that it does not repeat
FPS = 20


def enliven(model: ir.Model, name: str, turns: bool, bright: bool) -> None:
    """One bone around `name`, that floats, and when it turns one inside it that holds its boxes and all that hangs on it. So its clips go on as they were, and it turns around its own axis however those lay it."""
    bone = model.bone(name)
    i = model.bones.index(bone)
    model.bones.insert(i, ir.Bone(f"{name}_floats", bone.pivot, bone.parent))
    bone.parent = f"{name}_floats"
    if turns:
        inner = ir.Bone(f"{name}_turns", bone.pivot, name, cubes=bone.cubes, locators=bone.locators, light=bone.light, visible_when=bone.visible_when, touches=list(bone.touches), looks=bone.looks)
        for b in model.bones:
            if b.parent == name:
                b.parent = inner.name
            if name in b.touches:
                b.touches.append(inner.name)
        bone.cubes, bone.locators, bone.looks = [], {}, {}
        model.bones.insert(i + 2, inner)
    if bright:                                         # what glows and has no light of its own gets one, or its glow could not change
        for b in below(model, name):
            if b.light is None and any(model.glows(c) for c in b.cubes):
                b.light = f"{name}_glow"


def named(e: ir.Entity, said):
    """A text, or lists and dicts of them, with the names that the author gave: the bones of `enliven` mean nothing to anybody."""
    if isinstance(said, dict):
        return {k: named(e, v) for k, v in said.items()}
    if isinstance(said, (list, tuple)):
        return type(said)(named(e, v) for v in said)
    for o in e.lively if isinstance(said, str) else ():
        said = re.sub(rf"\b{re.escape(o.at)}_(turns|floats)\b", o.at, said)
    return said


def below(model: ir.Model, name: str) -> list:
    """A bone and all that hangs on it."""
    names, out = {name}, []
    for b in model.bones:
        if b.name in names or b.parent in names:
            names.add(b.name)
            out.append(b)
    return out


def brisk(e: ir.Entity) -> float:
    """Blocks per second at which it goes about as fast as it can."""
    return round(min(12.0, max(2.0, 56 * e.speed * e.speed)), 2) if e.alive else 6.0


def shapes(e: ir.Entity) -> list[dict]:
    """All numbers of what lives on this entity, for both platforms."""
    from .solid import Solids
    out, taken = [], set()
    for o in e.lively:
        hangs = below(e.model, o.at)
        boxes = Solids(hangs)
        wide = float(np.ptp(boxes.corners().reshape(-1, 3), axis=0).max()) if len(boxes) else 4.0
        inside = {b.name for b in hangs}
        lights = [n for n in dict.fromkeys(b.light for b in hangs if b.light) if n not in taken and all(b.name in inside for b in e.model.bones if b.light == n)] if o.pulse[0] or o.stirs else []
        taken |= set(lights)
        outer = e.model.bone(f"{o.at}_floats")
        out.append({"bone": o.at, "parent": outer.parent, "pivot": outer.pivot, "axis": AXES[o.around], "turn": o.turn, "bob": o.bob, "wobble": o.wobble, "pulse": o.pulse, "lag": o.lag,
                    "room": round(min(16.0, max(1.0, wide * min(0.5, 0.1 + 0.8 * o.lag))), 2), "stirs": o.stirs, "when": o.when, "lights": lights, "brisk": brisk(e)})
    return out


def strongest(shape: dict) -> float:
    """The most that its light becomes, times what a clip makes of it."""
    livelier = sum(max(0.0, f - 1) for f in shape["stirs"].values())
    return min(MOST, (1 + glows(shape)) * (1 + BRIGHTER * livelier))


def glows(shape: dict) -> float:
    """How much its light goes up and down when it pulses."""
    return min(0.6, 4 * shape["pulse"][0])


def soft(v, room):
    """Never further than `room`, without a halt that anybody sees."""
    return v / (1 + np.abs(v) / room)


class Living:
    """One part at one moment. `clock`: seconds that it lived, `angle`: how far it turned; both go faster when it is livelier."""

    def __init__(self, shape: dict):
        self.shape, self.livelier, self.clock, self.angle = shape, 1.0, 0.0, 0.0
        self.behind, self.speed = np.zeros((2, 3)), np.zeros((2, 3))              # pixels, and radians; and how fast it follows

    def step(self, dt: float, moved, turned, wants: float = 1.0) -> None:
        """moved, turned: how fast what carries it goes, in pixels and radians per second. wants: how lively it should be."""
        s = self.shape
        self.livelier += (wants - self.livelier) * min(1, dt * (RISES if wants > self.livelier else FALLS))
        self.clock += dt * self.livelier
        self.angle += dt * self.livelier * s["turn"]
        if s["lag"]:
            pull, h, goes = 1 / s["lag"], dt / STEPS, np.array([moved, turned], float)
            for _ in range(STEPS):
                self.speed += (-pull * pull * self.behind - pull * self.speed) * h
                self.behind += (self.speed - goes) * h

    def pose(self, frame=np.eye(3)) -> tuple:
        """(turn, place, size) of the bone around it, as in a clip. frame: how what carries it lies now."""
        s = self.shape
        away, off = frame.T @ self.behind[0], frame.T @ self.behind[1]
        place = soft(away, s["room"]) + (0, s["bob"][0] * math.sin(math.tau * self.clock / s["bob"][1]), 0)
        turn = soft(np.degrees(off), FURTHEST) * (-1, 1, -1)
        a, b = [k for k in range(3) if k != s["axis"]]
        round_ = math.tau * self.clock / s["wobble"][1]
        turn[a] += s["wobble"][0] * math.sin(round_)
        turn[b] += s["wobble"][0] * math.sin(round_ * SLOW + 1)
        return turn, place, 1 + s["pulse"][0] * math.sin(math.tau * self.clock / s["pulse"][1])


def _vector(turn: np.ndarray) -> np.ndarray:
    """A small turn as a line to turn around, as long as its angle."""
    cos = min(1.0, max(-1.0, (np.trace(turn) - 1) / 2))
    line = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / 2
    size = np.linalg.norm(line)
    return line * (math.atan2(size, cos) / size) if size > 1e-9 else line


def _through(model: ir.Model, clip: "ir.Clip | None", s: dict, begin: float, end: float):
    """Every moment from begin to end: (second, how what carries it lies, pixels and radians per second that it went since the last)."""
    n = max(1, math.ceil((end - begin) * FPS - 1e-6))
    dt, last = (end - begin) / n, None
    loops = clip is not None and clip.loop == "loop"
    for i in range(n + 1):
        t = begin + dt * i
        inside = (t % clip.length if loops else clip_time(clip, max(0.0, t))) if clip else 0.0
        m = bone_matrices(model, clip, inside)[s["parent"]] if s["parent"] else np.eye(4)
        frame = m[:3, :3] / np.maximum(np.linalg.norm(m[:3, :3], axis=0), 1e-9)
        at = (m @ np.append(np.array(s["pivot"], float), 1))[:3]
        yield t, dt, frame, *((np.zeros(3), np.zeros(3)) if last is None else ((at - last[0]) / dt, _vector(frame @ last[1].T) / dt))
        last = at, frame


def _carried(model: ir.Model, s: dict, clip: ir.Clip) -> bool:
    """Whether this clip moves something that this part hangs on."""
    parents, name = {b.name: b.parent for b in model.bones}, s["parent"]
    while name:
        if name in clip.tracks:
            return True
        name = parents[name]
    return False


def swung(e: ir.Entity, clip: ir.Clip) -> dict:
    """Tracks for the bones around what lives, that swing after what this clip does. For Bedrock, which cannot ask where a bone is; the rest it works out in the game."""
    out = {}
    for s in shapes(e):
        if not s["lag"] or not _carried(e.model, s, clip):
            continue
        still = {**s, "turn": 0, "bob": (0, 1), "wobble": (0, 1), "pulse": (0, 1)}
        one, keys = Living(still), []
        begin = -clip.length * max(2, math.ceil(3 / clip.length)) if clip.loop == "loop" else 0.0             # a loop has gone on for a while
        for t, dt, frame, moved, turned in _through(e.model, clip, s, begin, clip.length):
            one.step(dt, moved, turned)
            if t >= -1e-6:
                turn, place, _ = one.pose(frame)
                keys.append((round(max(0.0, t), 4), tuple(np.round(turn, 3) + 0.0), tuple(np.round(place, 3) + 0.0)))
        if clip.loop == "loop":
            keys[-1] = (keys[-1][0], *keys[0][1:])
        out[f"{s['bone']}_floats"] = {"rotation": [(t, turn) for t, turn, _ in keys], "position": [(t, place) for t, _, place in keys]}
    return out


def shown(e: ir.Entity, clip: "ir.Clip | None") -> "ir.Clip | None":
    """A clip with everything that lives on it, for a picture. It is as lively as when nothing happens."""
    if clip is None or not e.lively:
        return clip
    tracks = dict(clip.tracks)
    for s in shapes(e):
        one, keys = Living(s), []
        for t, dt, frame, moved, turned in _through(e.model, clip, s, 0.0, clip.length):
            one.step(0 if t == 0 else dt, moved, turned)
            keys.append((t, one.angle, *one.pose(frame)))
        tracks[f"{s['bone']}_floats"] = {"rotation": [(t, tuple(turn)) for t, _, turn, _, _ in keys], "position": [(t, tuple(place)) for t, _, _, place, _ in keys],
                                         "scale": [(t, (size,) * 3) for t, *_, size in keys]}
        if s["turn"]:
            tracks[f"{s['bone']}_turns"] = {"rotation": [(t, tuple(angle * (k == s["axis"]) for k in range(3))) for t, angle, *_ in keys]}
    return dataclasses.replace(clip, tracks=tracks)


def at_rest(e: ir.Entity, s: dict) -> tuple:
    """How what carries it lies when no clip plays, and where the middle of the part is then."""
    m = bone_matrices(e.model, None, 0)[s["parent"]] if s["parent"] else np.eye(4)
    return m[:3, :3] / np.maximum(np.linalg.norm(m[:3, :3], axis=0), 1e-9), (m @ np.append(np.array(s["pivot"], float), 1))[:3]
