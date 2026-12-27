"""Model and clips in the Bedrock file format, and the small helpers that both exporters use."""
import math

import numpy as np

from ..model import ir
from ..model.pose import Surface


def number(v):
    """Whole numbers without .0, others rounded, so files are small and stable."""
    v = round(float(v), 4) + 0.0
    return int(v) if v == int(v) else v


def numbers(values):
    return [number(v) for v in values]


def glowing_bones(model: ir.Model) -> list[str]:
    """Bones with at least one face that gives light."""
    return [b.name for b in model.bones if any(model.glows(c) for c in b.cubes)]


def extent(model: ir.Model, many: int) -> tuple[float, float, float, float]:
    """In blocks, over so many moments of every clip: how far it comes from the middle along an axis and in any direction, its lowest and its highest point."""
    surface, out = Surface(model), []
    for clip, times in [(None, [0.0]), *((c, np.linspace(0, c.length, many)) for c in model.clips.values())]:
        x, y, z = np.moveaxis(surface.path(clip, times), -1, 0) / 16
        out.append((max(np.abs(x).max(), np.abs(z).max()), np.hypot(x, z).max(), -y.min(), y.max()))
    side, far, low, high = np.max(out, 0)
    return float(side), float(far), -float(low), float(high)


def bounds(model: ir.Model) -> tuple[float, float, list[float]]:
    """visible_bounds width, height and offset in blocks, wide enough for every clip."""
    reach, _, low, high = extent(model, 13)
    return math.ceil(reach * 2 + 1), math.ceil(high - low + 1), [0, number((high + low) / 2), 0]


def geometry_file(model: ir.Model, identifier: str) -> dict:
    h, w = model.texture.shape[:2]
    width, height, offset = bounds(model)
    bones = []
    for b in model.bones:
        d = {"name": b.name, "pivot": numbers(b.pivot)}
        if b.parent:
            d["parent"] = b.parent
        if any(b.rotation):
            d["rotation"] = numbers(b.rotation)
        if b.cubes:
            d["cubes"] = []
        for c in b.cubes:
            cube = {"origin": numbers(c.origin), "size": numbers(c.size)}
            if c.inflate:
                cube["inflate"] = number(c.inflate)
            if c.rotation:
                cube["rotation"], cube["pivot"] = numbers(c.rotation), numbers(c.pivot)
            cube["uv"] = {f: {"uv": [u, v], "uv_size": [tw, th]} for f, (u, v, tw, th) in c.uv.items()}
            d["cubes"].append(cube)
        if b.locators:
            d["locators"] = {n: numbers(p) for n, p in b.locators.items()}
        bones.append(d)
    return {"format_version": "1.12.0", "minecraft:geometry": [{
        "description": {"identifier": identifier, "texture_width": w, "texture_height": h,
                        "visible_bounds_width": width, "visible_bounds_height": height, "visible_bounds_offset": offset},
        "bones": bones,
    }]}


def animation_file(model: ir.Model, prefix: str, fields=None) -> dict:
    """fields: a function clip -> extra fields for that clip."""
    out = {}
    for clip in model.clips.values():
        d: dict = {}
        if clip.loop != "once":
            d["loop"] = True if clip.loop == "loop" else "hold_on_last_frame"
        d["animation_length"] = number(clip.length)
        d.update(fields(clip) if fields else {})
        d["bones"] = {bone: {channel: {f"{t:.4f}".rstrip("0").rstrip(".") if t else "0.0": numbers(v) for t, v in keys}
                             for channel, keys in tracks.items()} for bone, tracks in clip.tracks.items()}
        out[f"{prefix}.{clip.name}"] = d
    return {"format_version": "1.8.0", "animations": out}
