"""Poses: a stance of the whole body with a name, and clips that go from one to the next. Made with model.pose and clip.poses."""
import re
from dataclasses import dataclass, field

from ..errors import McfaError
from ..model.builder import flip, swap_side, vec
from ..model.pose import sample

REST = "rest"


@dataclass
class Pose:
    """How far bones are turned (degrees) and shifted (pixels) from rest, from model.pose. Bones that are not in it are at rest."""
    name: str
    turns: dict = field(default_factory=dict)
    moves: dict = field(default_factory=dict)

    def mirrored(self) -> "Pose":
        """The same stance with left and right the other way around: a step with the other foot, a blow with the other hand."""
        return Pose(swap_side(self.name), {swap_side(b): flip(v, True) for b, v in self.turns.items()}, {swap_side(b): flip(v) for b, v in self.moves.items()})

    def part(self, share: float) -> "Pose":
        """Only a part of the way there: crouch.part(0.4). Above 1 goes further."""
        return Pose(self.name, *({b: tuple(x * share for x in v) for b, v in d.items()} for d in (self.turns, self.moves)))


def make(model, name: str, turns: dict, move: "dict | None", base) -> Pose:
    where = f"pose {name!r}" if name else "pose"
    if name and (name == REST or name in model._poses):
        raise McfaError(where, "this name is taken", 'use another one; "rest" is how the model was built')
    if not isinstance(turns, dict) or not isinstance(move or {}, dict):
        raise McfaError(where, f"expected {{bone: turn}}, got {turns if move is None else move!r}", 'write it as {"head": (10, 0, 0)}')
    start = find(model, base, where) if base is not None else Pose(name)
    out = Pose(name, dict(start.turns), dict(start.moves))
    for kind, given in ((out.turns, turns), (out.moves, move or {})):
        for key, value in dict(given).items():
            nod = kind is out.turns and isinstance(value, (int, float))
            value = vec((value, 0, 0) if nod else value, f"{where}, {getattr(key, 'name', key)!r}")
            for bone, share in _bones(model, key, where):
                kind[bone] = tuple(v * share for v in value) if kind is out.turns else value
    if name:
        model._poses[name] = out
    return out


def _bones(model, key, where):
    """A bone, or a chain by its name: the turn is then shared by all its bones."""
    name = getattr(key, "name", key)
    names = [b.name for b in model._bones]
    if name in names:
        return [(name, 1.0)]
    row = [n for n in names if re.fullmatch(re.escape(str(name)) + r"\d+", n)]
    if not row:
        raise McfaError(where, f"the model has no bone or chain {name!r}", f"use one of: {', '.join(names)}")
    return [(n, 1 / len(row)) for n in row]


def find(model, pose, where: str) -> Pose:
    if isinstance(pose, Pose):
        return pose
    if isinstance(pose, dict):
        return make(model, "", pose, None, None)
    if pose == REST:
        return Pose(REST)
    if pose not in model._poses:
        raise McfaError(where, f"there is no pose {pose!r}", f"make it with model.pose({pose!r}, {{...}}), or use one of: {', '.join([REST, *model._poses])}")
    return model._poses[pose]


def play(clip, keys: dict, ease, lag: float) -> None:
    """Adds the movement through these poses to a clip. See ClipBuilder.poses."""
    from .clip import EASE, _sampled
    where, model = f"poses of clip {clip.name!r}", clip.model
    try:
        stops = sorted((float(t), find(model, p, where)) for t, p in dict(keys).items())
    except (TypeError, ValueError):
        raise McfaError(where, f"expected {{seconds: pose}}, got {keys!r}", 'write it as {0: "rest", 0.4: "crouch"}') from None
    if not stops or stops[0][0] < 0 or stops[-1][0] > clip.length + 1e-9:
        raise McfaError(where, "it has no poses, or one outside the clip", f"use moments from 0 to {clip.length:g}")
    if stops[0][0] > 0:
        stops.insert(0, (0.0, stops[-1][1] if clip.loop == "loop" and stops[-1][0] >= clip.length else Pose(REST)))
    if clip.loop == "loop" and stops[-1][0] < clip.length:
        stops.append((clip.length, stops[0][1]))
    if clip.loop == "once" and stops[-1][0] < clip.length:
        stops.append((clip.length, Pose(REST)))
    eases = {t: "smooth" for t, _ in stops} | {float(t): e for t, e in ease.items()} if isinstance(ease, dict) else {t: ease for t, _ in stops}
    if set(eases) != {t for t, _ in stops} or any(e not in EASE for e in eases.values()):
        raise McfaError(where, f"ease={ease!r} is not possible", f"use one of {', '.join(EASE)}, or {{moment of a pose: one of these}} for the way to that pose")
    if not lag >= 0:
        raise McfaError(where, f"lag={lag!r} is not possible", "use seconds, from 0; 0.02 to 0.06 is lively")
    if "flow" in eases.values() and len(set(eases.values())) > 1:
        raise McfaError(where, '"flow" goes through all poses in one movement', 'use it for the whole clip: ease="flow"')
    ahead = _ahead(model, {b for _, p in stops for b in (*p.turns, *p.moves)}) if lag else {}
    for kind in ("turns", "moves"):
        for name in [b.name for b in model._bones if any(b.name in getattr(p, kind) for _, p in stops)]:
            path = [(t, getattr(p, kind).get(name, (0.0, 0.0, 0.0))) for t, p in stops]
            if "flow" in eases.values():
                line = _sampled(path, "flow")
            else:
                line = []
                for a, b in zip(path, path[1:]):
                    line += _sampled([a, b], EASE[eases[b[0]]])[:-1]
                line.append(path[-1])
            early = min(lag * ahead.get(name, 0), clip.length / 4)
            if early:
                line = {t: sample(line, _early(t, early, clip.length, clip.loop == "loop")) for t in clip.times()}
            clip.add(name, **{"rotate" if kind == "turns" else "move": dict(line)}, ease="linear")


def _ahead(model, used: set) -> dict:
    """How many steps every bone runs ahead of the last one that hangs on it. A chain counts for three at most, however many bones it has."""
    parent = {b.name: b.parent.name if b.parent else None for b in model._bones}
    stem = {n: n.rstrip("0123456789") for n in used}
    many = {s: sum(v == s and v != n for n, v in stem.items()) for s in stem.values()}
    out = dict.fromkeys(used, 0.0)
    for name in sorted(used):
        steps, up = 0.0, name
        while up:
            if up in used:
                out[up] = max(out[up], steps)
                steps += min(1.0, 3 / many[stem[up]]) if many[stem[up]] else 1.0
            up = parent[up]
    return out


def _early(t: float, early: float, length: float, loop: bool) -> float:
    """The moment that a bone is at when it runs ahead. A clip that does not repeat still starts and ends on time."""
    if loop:
        return (t + early) % length
    return t + early * min(1.0, t / (2 * early), (length - t) / (2 * early))
