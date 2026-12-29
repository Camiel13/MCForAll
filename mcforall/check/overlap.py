"""Finds parts that go through each other in a clip, and do not at rest.

It looks at points on every visible face, about one per pixel. A point counts when it is inside a solid box of another bone, was
not inside one of that bone at rest, and does not lie around the joint of the two. What is fixed to each other never counts:
only movement can be wrong here. An author can state that two parts belong in each other with `bone.touches(...)`. What is in each other at rest as well is told
by `mcfa review`, and thin plates that cross are found by plates.py.
"""
import functools
from dataclasses import dataclass, field

import numpy as np

from ..kept import kept_all, mark
from ..model import ir
from ..model.clash import DEEP, Clash
from ..model.parts import branches
from ..model.planes import shape
from ..model.pose import bone_poses, looking, on_base, sample
from .plates import Plates

AREA, SHOWS = 4.0, 1.0     # square pixels, and depth of the deepest point, that make a finding
RATE, FINE = 10, 20    # moments per second: to find something, and then to find its worst moment
FAR = 3.0              # pixels that a part may move between two of those moments; else the one in between is looked at too: clips and chains.keep_clear work in steps of 1/20 s as well
COARSE = 4         # the first look takes one of so many points
SHOWN = 5          # findings per entity that `mcfa check` prints


@dataclass
class Hit:
    """Two parts that go through each other at their worst moment. also: other bones of the same two parts; clips: where else."""
    bone: str
    into: str
    clip: str
    time: float
    depth: float                                       # pixels
    area: float                                        # square pixels
    look: "tuple[float, float] | None" = None          # yaw and pitch of the head, when that is what does it
    also: list = field(default_factory=list)
    clips: list = field(default_factory=list)
    both: bool = False                                 # the other side of the body does the same
    plates: bool = False                               # two thin plates that cross: depth is 0 and area the length of the line, in pixels

    @property
    def size(self) -> float:
        return self.area * (2 if self.plates else self.depth)


def moments(e: ir.Entity):
    """(clip as the game shows it, its name, head or None): every clip, and each one that leaves the head free with that turned as far as it goes."""
    m, base = e.model, e.model.clips.get(e.default_clip)
    known = {b.name for b in m.bones}
    shown = [(on_base(c, base), c.name) for c in m.clips.values() if set(c.tracks) <= known]
    for c, name in shown:
        yield c, name, None
    if e.look and e.look.bones:
        for c, name in shown or [(None, "rest")]:
            if c is None or c.look > 0:
                for yaw in (e.look.yaw, -e.look.yaw):
                    for pitch in (e.look.pitch, -e.look.pitch):
                        yield looking(c, e.look, yaw, pitch), name, (yaw, pitch)


def _poses(model: ir.Model, clip, times) -> np.ndarray:
    """bone_poses, where what a clip makes as small as nothing is a speck: it cannot be turned back into its own space otherwise."""
    out = bone_poses(model, clip, times)
    out[np.abs(np.linalg.det(out[..., :3, :3])) < 1e-9, :3, :3] = np.eye(3) * 1e-3
    return out


def _between(o: Clash, clip: ir.Clip, times: np.ndarray) -> np.ndarray:
    """More moments where a part moves far from one to the next: a blow takes a tenth of a second."""
    poses = _poses(o.model, clip, times)
    ends = o.ball[:, :3] + np.eye(3)[:, None] * o.ball[:, 3, None]           # three places on the outside of every part
    at = np.einsum("tbij,abj->tabi", poses[:, :, :3, :3], ends) + poses[:, None, :, :3, 3]
    far = np.linalg.norm(np.diff(at, axis=0), axis=-1).max((1, 2), initial=0)
    return np.sort(np.concatenate([times, ((times[:-1] + times[1:]) / 2)[far > FAR]]))


def _times(clip: ir.Clip, rate: float, own: "ir.Clip | None" = None) -> np.ndarray:
    """So many per second, and every moment at which a part of `own` turns back: there it is as far as it goes."""
    even = np.linspace(0, clip.length, max(2, int(np.ceil(clip.length * rate)) + 1))
    turns = set()
    for keys in (k for channels in own.tracks.values() for k in channels.values()) if own else ():
        if len(keys) > 2:
            way = np.diff(np.array([v for _, v in keys], float), axis=0)
            back = (way[:-1] * way[1:] < 0).any(1) | ((way[:-1] == 0).all(1) != (way[1:] == 0).all(1))
            turns |= {round(keys[i + 1][0], 2) for i in np.nonzero(back)[0]}
    more = [t for t in sorted(turns) if 0 < t < clip.length and np.abs(even - t).min() > 0.02]
    return np.sort(np.concatenate([even, more]))


def find(e: ir.Entity) -> list[Hit]:
    """Every pair of parts that goes through each other, the worst first. The result is kept on the model, and that of every clip in the project: see kept.py."""
    cached = getattr(e.model, "_overlap", None)
    if cached is not None:
        return cached
    m, clips = e.model, {}
    for clip, name, head in moments(e):
        clips.setdefault(name, []).append((clip, head))
    parts = functools.cache(lambda: (o := Clash(m), Plates(o)))
    solid = mark(shape(m), [[b.touches, [_cut(m.texture[..., 3], c) for c in b.cubes]] for b in m.bones])
    jobs = [((solid, name, [(c and (c.length, c.loop, c.tracks, c.loose), head) for c, head in shown], m.clips[name].tracks if name in m.clips else None),
             lambda name=name, shown=shown: _in_clip(*parts(), name, shown, m.clips.get(name))) for name, shown in clips.items()]
    hits = [h for name, found in zip(clips, kept_all("overlap", jobs, parts)) for h in found
            if name not in m.clips or not m.clips[name].means("overlap", (h.bone, h.into))]
    m._overlap = _joined(m, hits)
    return m._overlap


def _cut(alpha: np.ndarray, cube: ir.Cube) -> list:
    """Per side what is cut out of a box, and nothing about its colors: those may change without looking for all of this again."""
    out = []
    for u, v, w, h in cube.uv.values():
        side = alpha[v:v + h, u:u + w] if w > 0 else alpha[v:v + h, u + w:u][:, ::-1]
        out.append((w, h) if (side == 255).all() else side)
    return out


def _in_clip(o: Clash, plates: Plates, name: str, shown: list, own: "ir.Clip | None") -> list[Hit]:
    """What goes wrong in one clip. shown: (that clip, head) for every way in which the game shows it. One clip at a time: a table of all moments of all clips and all pairs of bones takes gigabytes."""
    times = [_between(o, c, _times(c, RATE, own)) for c, _ in shown]
    owner = np.concatenate([np.full(len(t), k) for k, t in enumerate(times)])
    when = np.concatenate(times)
    poses = np.concatenate([_poses(o.model, c, t) for (c, _), t in zip(shown, times)])
    names, hits = [b.name for b in o.model.bones], []
    for (a, b), (kinds, like, at) in (o.near(poses) if len(o.pairs) else {}).items():
        meets = np.nonzero((o.depth(a, b, poses[kinds], COARSE) > 0).any(1))[0]
        if not len(meets):
            continue
        area, most = np.zeros(len(kinds)), np.zeros(len(kinds))
        deep = o.depth(a, b, poses[kinds[meets]])
        area[meets], most[meets] = o.area(a, poses[kinds[meets]], deep > 0), deep.max(1)
        area, most = area[like], most[like]
        for k in np.unique(owner[at]):
            clip, head = shown[k]
            mine = np.nonzero(owner[at] == k)[0]
            worst = mine[int((area[mine] * most[mine]).argmax())]
            if area[worst] < AREA / 2 or {names[a], names[b]} & set(clip.loose):
                continue
            t = float(when[at[worst]])
            finer = np.clip(t + np.arange(-2, 3) / FINE, 0, clip.length)
            around = _poses(o.model, clip, finer)
            d = o.depth(a, b, around)
            size = o.area(a, around, d > 0)
            best = int((size * d.max(1)).argmax())
            if size[best] >= AREA and d[best].max() >= SHOWS:
                hits.append(Hit(names[a], names[b], name, round(float(finer[best]), 2), round(float(d[best].max()), 1), round(float(size[best])), head))
    best = {}                                          # the thin plates that cross: one finding for two bones
    for p, q, t, long in plates.meet(plates.pairs, poses):
        a, b, k = int(plates.bone[p]), int(plates.bone[q]), int(owner[t])
        if long > best.get((a, b, k), (0, 0))[0] and not {names[a], names[b]} & set(shown[k][0].loose):
            best[a, b, k] = long, float(when[t])
    return hits + [Hit(names[a], names[b], name, round(t, 2), 0.0, round(size), shown[k][1], plates=True) for (a, b, k), (size, t) in best.items()]


def at_rest(e: ir.Entity) -> list[Hit]:
    """What lies in each other without any movement and is not a joint: often meant so, and sometimes a box that sits in the wrong place."""
    o, names, out = Clash(e.model), [b.name for b in e.model.bones], []
    for a, b in o.pairs:
        if o.joints(a, b):
            continue
        deep = o.rest(a, b)
        size = float(o.points[a][1][deep > DEEP].sum())
        if size >= 4 * AREA and deep.max() >= 2 * SHOWS:
            out.append(Hit(names[a], names[b], "rest", 0.0, round(float(deep.max()), 1), round(size)))
    return _joined(e.model, out)


def buried(e: ir.Entity, clip: "ir.Clip | None", times, only=None) -> list[np.ndarray]:
    """Per moment the places, in model pixels, that are inside another part. only: names of bones that have to take part."""
    o, poses = Clash(e.model), _poses(e.model, clip, times)
    out = [[np.zeros((0, 3))] for _ in times]
    names = [b.name for b in e.model.bones]
    for a, b in o.near(poses):
        if clip and {names[a], names[b]} & set(clip.loose) or only and not {names[a], names[b]} <= set(only):
            continue
        for t, d in enumerate(o.depth(a, b, poses)):
            if (d > 0).any():
                out[t].append(o.points[a][0][d > 0] @ poses[t, a, :3, :3].T + poses[t, a, :3, 3])
    return [np.concatenate(p) for p in out]


def _joined(m: ir.Model, hits: list[Hit]) -> list[Hit]:
    """One finding per pair of parts: left and right, neighbours in one limb, and the same in other clips go together."""
    part = {b: p.name for p in branches(m) for b in p.bones}

    def side(name):
        return "left" if "left" in name else "right" if "right" in name else ""
    groups: dict = {}
    for h in hits:
        a, b = part.get(h.bone, h.bone), part.get(h.into, h.into)
        crossed = {side(h.bone), side(h.into)} == {"left", "right"}
        plain = tuple(sorted(x.replace("right", "left") for x in (a, b)))
        groups.setdefault((plain, crossed), []).append(h)
    out = []
    for group in groups.values():
        worst = max(group, key=lambda h: (h.look is None, h.size) if h.size * 1.5 > max(x.size for x in group) else (False, h.size))
        same = side(worst.bone) or side(worst.into)
        worst.also = [n for n in dict.fromkeys(x for h in sorted(group, key=lambda h: -h.size) for x in (h.bone, h.into))
                      if n not in (worst.bone, worst.into) and side(n) in ("", same)]
        worst.clips = [c for c in dict.fromkeys(h.clip for h in group) if c != worst.clip]
        worst.both = any(side(h.bone) != side(worst.bone) or side(h.into) != side(worst.into) for h in group)
        out.append(worst)
    return sorted(out, key=lambda h: (-h.size, h.bone, h.into))


def free_share(e: ir.Entity, hit: Hit, o: Clash) -> float:
    """How much of the turn between the two bones, 0 to 1, leaves them free of each other at that moment."""
    m = e.model
    clip = next(c for c, name, head in moments(e) if (name, head) == (hit.clip, hit.look))
    a, b = o.index[hit.bone], o.index[hit.into]

    def line(k):
        out = [k]
        while o.parent[k] >= 0:
            k = o.parent[k]
            out.append(k)
        return out
    up, down = line(a), line(b)
    turning = [m.bones[k].name for k in (set(up) ^ set(down))]
    still = {n: clip.tracks[n] for n in clip.tracks if n not in turning}
    steps = np.linspace(0, 1, 11)
    poses = []
    for f in steps:
        tracks = {n: {c: [(0.0, tuple((1 if c == "scale" else 0) + (v - (1 if c == "scale" else 0)) * f for v in sample(keys, hit.time)))]
                      for c, keys in clip.tracks[n].items()} for n in turning if n in clip.tracks}
        held = {n: {c: [(0.0, sample(keys, hit.time))] for c, keys in tr.items()} for n, tr in still.items()}
        poses.append(_poses(m, ir.Clip("part", 1.0, "hold", {**held, **tracks}), [0.0])[0])
    poses = np.array(poses)
    area = o.area(a, poses, o.depth(a, b, poses) > 0) + o.area(b, poses, o.depth(b, a, poses) > 0)
    wrong = np.nonzero(area >= AREA)[0]
    return float(steps[max(0, wrong[0] - 1)]) if len(wrong) else 1.0
