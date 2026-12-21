"""What deserves a look: not mistakes, but numbers for what a picture hides. `mcfa review` prints them next to its sheet."""
import numpy as np

from ..model import ir
from ..model.parts import branches, one_side
from ..model.pose import Surface
from ..model.solid import Solids
from . import overlap
from .checks import budget
from .planes import describe_box

BARE = 36.0        # square pixels from which an empty face is worth a word
WORST = 5


def bare_faces(model: ir.Model, surface: Surface, solids: Solids) -> list[dict]:
    """The largest faces with hardly another box on them, one of every left and right pair. Those that look down are left out."""
    out = []
    owner = {(int(b), int(c)): k for k, (b, c) in enumerate(zip(solids.bone, solids.cube))}
    for k, (corners, normal) in enumerate(zip(surface.corners, surface.normals)):
        u, v = corners[1] - corners[0], corners[2] - corners[0]
        size = float(np.linalg.norm(u)), float(np.linalg.norm(v))
        if surface.flat[k] or size[0] * size[1] < BARE or normal[1] < -0.9:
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


def review(e: ir.Entity) -> dict:
    """Numbers about one entity: boxes and budget, boxes per part, bare faces and boxes that float."""
    m = e.model
    surface, solids = Surface(m), Solids(m.bones)
    parts = [{"name": p.name, "twin": p.twin, "boxes": p.boxes, "bones": len(p.bones)} for p in one_side(branches(m))]
    loose = [[describe_box(m, (m.bones[solids.bone[k]].name, int(solids.cube[k]))) + f" of bone {m.bones[solids.bone[k]].name!r}" for k in g]
             for g in solids.groups()[1:]]
    return {"entity": e.name, "detail": m.detail.name.lower(), "boxes": m.cube_count, "budget": budget(m, surface)[0], "parts": parts,
            "bare": bare_faces(m, surface, solids)[:WORST], "loose": loose,
            "overlap": [{"bone": h.bone, "into": h.into, "clip": h.clip, "time": h.time, "depth": h.depth, "area": h.area} for h in overlap.find(e)]}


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
    if r["overlap"]:
        out.append(f"  parts that go through each other: {len(r['overlap'])}, the worst in red at the end of the sheet; `mcfa check` says what to do")
    return out
