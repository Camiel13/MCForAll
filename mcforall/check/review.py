"""What deserves a look: not mistakes, but numbers for what a picture hides. `mcfa review` prints them next to its sheet."""
import numpy as np

from ..model import ir
from ..model.lively import named
from ..model.parts import branches, one_side
from ..model.pose import Surface, bone_matrices, sample
from ..model.solid import Solids
from . import overlap
from .checks import budget
from ..model.planes import describe_box

BARE = 36.0        # square pixels from which an empty face is worth a word
WORST = 5


def bare_faces(model: ir.Model, surface: Surface, solids: Solids) -> list[dict]:
    """The largest faces with hardly another box on them, one of every left and right pair. Those that look down are left out."""
    out = []
    owner = {(int(b), int(c)): k for k, (b, c) in enumerate(zip(solids.bone, solids.cube))}
    for k, (corners, normal) in enumerate(zip(surface.corners, surface.normals)):
        u, v = corners[1] - corners[0], corners[2] - corners[0]
        size = float(np.linalg.norm(u)), float(np.linalg.norm(v))
        if surface.thin[k] or size[0] * size[1] < BARE or normal[1] < -0.9:
            continue
        a, b = (g.ravel() for g in np.meshgrid(*((np.arange(max(1, round(n))) + 0.5) / max(1, round(n)) for n in size)))
        points = corners[0] + a[:, None] * u + b[:, None] * v
        others = np.arange(len(solids)) != owner[int(surface.bone[k]), int(surface.cube[k])]
        covered = float((solids.depth(points, np.nonzero(others)[0]).max(1) > -0.6).mean()) if others.any() else 0.0
        if covered < 0.3:
            bone = model.bones[surface.bone[k]].name
            out.append({"bone": bone, "box": int(surface.cube[k]) + 1, "face": surface.face[k], "size": [round(s, 1) for s in size],
                        "free": round(size[0] * size[1] * (1 - covered))})
    out.sort(key=lambda f: (-f["free"] * min(1.0, 2.5 * min(f["size"]) / max(f["size"])), f["bone"], f["box"], f["face"]))   # a strip looks less empty
    seen, kept = set(), []
    for f in out:                                      # left and right, and the two sides of one box, count once
        key = (f["bone"].replace("right", "left"), tuple(sorted(f["size"])), f["box"], f["face"] if f["face"] in ("up", "north", "south") else "side")
        if key not in seen:
            seen.add(key)
            kept.append(f)
    return kept


def movement(e: ir.Entity) -> list[str]:
    """Clips that look stiff: a base in which the body or the head keeps still, and an action that moves like one block."""
    m, out = e.model, []
    head = next((b for b in m.bones if "head" in b.name.split("_")), None)
    if head is None:
        return []                                      # a machine or furniture may stand still
    trunk = branches(m)[0].bones
    body = next((b for b in m.bones if b.name in trunk and b.cubes), m.bones[0])

    def moves(clip, bone):
        ends = np.array([[*bone.pivot, 1.0], [bone.pivot[0], bone.pivot[1], bone.pivot[2] - 8, 1.0]]).T
        at = np.array([(bone_matrices(m, clip, float(t))[bone.name] @ ends)[:3] for t in np.linspace(0, clip.length, 13)])
        return np.ptp(at, axis=0).max() > 0.2
    for c in m.clips.values():
        if c.loop == "loop":
            still = [what for what, bone in (("the body", body), ("the head", head)) if not moves(c, bone)]
            if still:
                out.append(f"clip {c.name!r}: {' and '.join(still)} never move{'s' if len(still) == 1 else ''}; "
                           + ("gait.body(clip, body) moves it with the steps" if c.speed else "life.idle or life.breathe makes it look alive"))
            continue
        peaks = {}
        for b, channels in c.tracks.items():
            keys = channels.get("rotation", [])
            t = np.linspace(0, c.length, 61)
            v = np.array([sample(keys, x) for x in t]) if len(keys) > 1 else np.zeros((61, 3))
            far = np.linalg.norm(v - v[0], axis=1)
            if far.max() > 5:
                peaks[b] = float(t[far >= far.max() * 0.99].mean())
        if len(peaks) >= 3 and max(peaks.values()) - min(peaks.values()) < 0.03:
            out.append(f"clip {c.name!r}: all {len(peaks)} bones that turn are furthest at the same moment, {np.mean(list(peaks.values())):.2f}s; "
                       "clip.poses(..., lag=0.04) or late= of attack.Strike lets the outer ones follow")
    return out


def review(e: ir.Entity) -> dict:
    """Numbers about one entity: boxes and budget, boxes per part, bare faces, boxes that float and clips that look stiff."""
    m = e.model
    surface, solids = Surface(m), Solids(m.bones)
    parts = [{"name": p.name, "twin": p.twin, "boxes": p.boxes, "bones": len(p.bones)} for p in one_side(branches(m))]
    loose = [[describe_box(m, (m.bones[solids.bone[k]].name, int(solids.cube[k]))) + f" of bone {m.bones[solids.bone[k]].name!r}" for k in g]
             for g in solids.groups()[1:]]
    return named(e, {"entity": e.name, "detail": m.detail.name.lower(), "boxes": m.cube_count, "budget": budget(m, surface)[0], "parts": parts,
            "bare": bare_faces(m, surface, solids)[:WORST], "loose": loose, "movement": movement(e),
            "overlap": [{"bone": h.bone, "into": h.into, "clip": h.clip, "time": h.time, "depth": h.depth, "area": h.area} for h in overlap.find(e)],
            "rest": [{"bone": h.bone, "into": h.into, "depth": h.depth, "area": h.area} for h in overlap.at_rest(e)[:WORST]]})


def lines(r: dict) -> list[str]:
    """The same as text."""
    out = [f"{r['entity']} ({r['detail']}): {r['boxes']} of {r['budget']} boxes used"]
    out.append("  boxes per part: " + ", ".join(f"{p['name']} {p['boxes']}" + (" (and its twin)" if p["twin"] else "") for p in r["parts"]))
    if r["bare"]:
        out.append("  largest faces with next to nothing on them:")
        out += [f"    {f['size'][0]:g} x {f['size'][1]:g} pixels, {f['face']} side of box {f['box']} of bone {f['bone']!r}" for f in r["bare"]]
    for group in r["loose"][:WORST]:
        out.append(f"  touches nothing: box {group[0]}" + (f" and {len(group) - 1} more that hang together" if len(group) > 1 else ""))
    if len(r["loose"]) > WORST:
        out.append(f"  and {len(r['loose']) - WORST} more loose groups")
    out += [f"  {line}" for line in r["movement"]]
    if r["overlap"]:
        out.append(f"  parts that go through each other: {len(r['overlap'])}, the worst in red at the end of the sheet; `mcfa check` says what to do")
    if r["rest"]:
        out.append("  lies in another part before anything moves, which is fine when it is meant so: " + ", ".join(f"{h['bone']} in {h['into']} ({h['depth']:g} pixels deep)" for h in r["rest"]))
    return out
