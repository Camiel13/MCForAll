"""Java side: the models and definitions that the runtime mod reads."""
import numpy as np

from ..model import ir
from ..model.pose import Surface
from ..paths import TOOL_VERSION, VERSIONS, fits
from ..project import Mod
from .effects import cues, java_effects
from .files import json_bytes, png_bytes
from .geometry import glowing_bones, number, numbers

CHANNEL = {"rotation": 0, "position": 1, "scale": 2}


def java_files(mod: Mod) -> dict[str, bytes]:
    files = java_effects(mod)
    assets = f"assets/{mod.id}"
    for e in mod.entities.values():
        files[f"{assets}/textures/entity/{e.name}.png"] = png_bytes(e.model.texture)
        if e.model.glow is not None:
            files[f"{assets}/textures/entity/{e.name}_glow.png"] = png_bytes(e.model.glow)
        files[f"mcforall/models/{e.name}.json"] = json_bytes({"faces": faces(e.model)}, compact=True)
        files[f"mcforall/entities/{e.name}.json"] = json_bytes(definition(mod, e), compact=True)
    files[f"{assets}/lang/en_us.json"] = json_bytes({f"entity.{mod.id}.{e.name}": title(e.name) for e in mod.entities.values()})
    return files


def mod_json(mod: Mod, side: str, nested) -> dict:
    """fabric.mod.json for the client or the server file. Each only loads on its own side. When several mods bring the
    runtime, Fabric Loader loads the newest one once."""
    depends = {"mcforall": f">={TOOL_VERSION}", "minecraft": fits(VERSIONS["minecraft"]), "fabricloader": f">={VERSIONS['fabric_loader']}",
               "fabric-api": "*"}
    return {"schemaVersion": 1, "id": mod.id, "version": mod.version, "name": mod.name, "environment": side,
            "depends": depends, "jars": [{"file": n} for n in sorted(nested)]}


def title(name: str) -> str:
    return name.replace("_", " ").capitalize()


def definition(mod: Mod, e: ir.Entity) -> dict:
    """What the runtime needs to know about one entity."""
    look = e.look or ir.Look([])
    return {
        "format": 7,
        "id": f"{mod.id}:{e.name}",
        "width": number(e.width), "height": number(e.height),
        "health": number(e.health), "speed": number(e.speed),
        "seats": e.seats,
        "default_clip": e.default_clip,
        "moves": e.moves,
        "look": {"bones": look.bones, "yaw": look.yaw, "pitch": look.pitch},
        "reach": reach(e),
        "glowing": glowing_bones(e.model),
        "flags": ir.flags(e),
        "visible_when": {b.name: b.visible_when for b in e.model.bones if b.visible_when},
        "rig": rig(mod, e.model),
        "behavior": [{"type": b.type, **b.params} for b in e.behavior],
        "parts": [{"name": p.name, "bone": p.bone, "center": numbers(p.center), "width": number(p.width), "height": number(p.height),
                   "damage": number(p.damage)} for p in e.parts],
        "on_death": f"{mod.id}:{e.on_death}" if e.on_death else None,
        "hurt_clip": e.hurt_clip, "death_clip": e.death_clip,
        "attached": [{"at": a.at, "effect": f"{mod.id}:{a.effect}" if a.effect else None, "when": a.when, "flicker": number(a.flicker),
                      "level": a.level or (mod.effects[a.effect].glow or (0,))[0] if a.effect else a.level} for a in e.attached],
        "light_every": e.model.detail.pick(6, 3, 2),
        "fogs": [{"fog": a.fog if ":" in a.fog else f"{mod.id}:{a.fog}", "radius": number(a.radius), "when": a.when} for a in e.fogs],
        "scenery": e.scenery, "solid": list(e.solid) if e.solid else None,
    }


def faces(m: ir.Model) -> list[list]:
    """What there is to draw, before posing. Per face: bone, whether its box has no thickness, the corners in model pixels against
    the clock (texture top left, bottom left, bottom right, top right), the normal, and the texture from left, top to right, bottom."""
    s, (h, w) = Surface(m), m.texture.shape[:2]
    out = []
    for i in range(len(s.bone)):
        a, right, below = s.corners[i]
        u, v, tw, th = s.uv[i]
        out.append([int(s.bone[i]), int(s.flat[i]), *numbers([*a, *below, *(below + right - a), *right, *s.normals[i]]),
                    *(round(float(x), 6) for x in (u / w, v / h, (u + tw) / w, (v + th) / h))])
    return out


def reach(e: ir.Entity) -> float:
    """How many blocks the model sticks out of the hitbox in any clip."""
    surface = Surface(e.model)
    moments = [(None, 0.0)] + [(c, float(t)) for c in e.model.clips.values() for t in np.linspace(0, c.length, 9)]
    p = np.concatenate([surface.points(c, t).reshape(-1, 3) for c, t in moments]) / 16
    side = float(np.hypot(p[:, 0], p[:, 2]).max()) - e.width / 2
    return round(max(0.0, side, float(p[:, 1].max()) - e.height, -float(p[:, 1].min())), 2)


def rig(mod: Mod, m: ir.Model) -> dict:
    """Skeleton and clips as numbers: the runtime poses them on server and client."""
    index = {b.name: i for i, b in enumerate(m.bones)}

    def flat(keys):
        return [number(v) for t, value in keys for v in (t, *value)]
    return {
        "bones": [[b.name, index[b.parent] if b.parent else -1, numbers(b.pivot), numbers(b.rotation), b.light] for b in m.bones],
        "locators": {n: [b.name, numbers(p)] for b in m.bones for n, p in b.locators.items()},
        "clips": [{
            "name": c.name, "length": number(c.length), "loop": c.loop, "speed": number(c.speed), "look": number(c.look),
            "tracks": [[index[bone], CHANNEL[channel], flat(keys)] for bone, tracks in c.tracks.items() for channel, keys in tracks.items()],
            "lights": {n: flat([(t, (v,)) for t, v in keys]) for n, keys in c.lights.items()},
            "marks": {n: number(t) for n, t in c.marks.items()}, "sounds": cues(mod, c.sounds),
            "effects": [[number(a), number(b), f"{mod.id}:{name}", locator] for a, b, name, locator in c.effects],
        } for c in m.clips.values()],
    }
