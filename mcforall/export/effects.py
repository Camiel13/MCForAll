"""Effects and sounds: the files that the Java runtime reads, and particles and sounds for the Bedrock pack."""
import numpy as np

from ..fx.effect import Effect, Emitter, _rgba, at
from ..fx.parts import Flash
from ..fx.sprites import Sheet, cover
from ..project import Mod
from .files import json_bytes, png_bytes
from .geometry import number, numbers

NODES = 8           # straight pieces in a Bedrock curve
FOG_STEPS = 4       # the same number as in FogZones.java
CLEAR = (60.0, 160.0)  # blocks: about where the fog of a clear day begins and ends


def sheet(mod: Mod) -> "Sheet | None":
    used = [(e.sprite, e.light) for effect in mod.effects.values() for e in effect.emitters]
    return Sheet(used) if used else None


def sound_id(mod: Mod, name: str) -> str:
    """One of the mod's own sounds, or a vanilla one."""
    return f"{mod.id}:{name}" if name in mod.sounds else name if ":" in name else f"minecraft:{name}"


def cues(mod: Mod, sounds) -> list:
    """Moment, sound, volume, pitch, and how many blocks it carries, or 0 for a sound of the game."""
    return [[number(t), sound_id(mod, name), number(volume), number(pitch), mod.sounds[name].distance if name in mod.sounds else 0] for t, name, volume, pitch in sounds]


# What each sprite becomes for a player who has only the particles of the game. All others: dust in their own color
PLAIN = {"flame": "flame", "smoke": "smoke", "cloud": "smoke", "flake": "snow", "heart": "heart", "note": "note", "ring": "ring", "circle": "ring"}


def java_effects(mod: Mod) -> dict[str, bytes]:
    files, art = java_fogs(mod), sheet(mod)
    if art:
        files[f"assets/{mod.id}/textures/effect/sheet.png"] = png_bytes(art.java)
    for name, effect in mod.effects.items():
        files[f"mcforall/effects/{name}.json"] = json_bytes(_definition(mod, name, effect, art), compact=True)
    if mod.sounds:
        entries = {}
        for name, s in mod.sounds.items():
            entries[name] = {"subtitle": f"subtitles.{mod.id}.{name}", "sounds": [{"name": f"{mod.id}:{name}_{i}", "attenuation_distance": s.distance, "volume": number(s.volume)}
                                        for i in range(len(s.variants))]}
            for i, v in enumerate(s.variants):
                files[f"assets/{mod.id}/sounds/{name}_{i}.ogg"] = v.encoded(mod.cache("sounds"))
        files[f"assets/{mod.id}/sounds.json"] = json_bytes(entries)
    return files


def _definition(mod: Mod, name: str, effect: Effect, art) -> dict:
    height, width = art.java.shape[:2] if art else (16, 16)
    return {
        "format": 6, "id": f"{mod.id}:{name}", "sheet": f"{mod.id}:textures/effect/sheet.png", "sheet_size": [width, height],
        "length": number(effect.length),
        "emitters": [{
            "sprite": list(art.place[e.sprite, e.light]), "light": e.light, "rate": number(e.rate), "burst": e.burst, "start": number(e.start),
            "length": None if e.length is None else number(e.length), "spread": number(e.spread), "area": number(e.area), "flat": e.flat,
            "ahead": number(e.ahead), "speed": numbers(e.speed), "drag": number(e.drag), "gravity": number(e.gravity), "life": numbers(e.life),
            "size": [number(v) for key in e.size for v in key], "color": [number(v) for t, c in e.color for v in (t, *c)],
            "spin": number(e.spin), "facing": e.facing, "collide": e.collide, "inherit": number(e.inherit),
            "height": None if e.height is None else number(e.height), "attach": e.attach,
            "paths": [[number(v) for p in line for v in p] for line in e.paths], "soft": number(e.soft),
            "angle": None if e.angle is None else number(e.angle), "orbit": _orbit(e.orbit) if e.orbit else None,
            "plain": PLAIN.get(e.sprite, "dust") if isinstance(e.sprite, str) else "dust",
        } for e in effect.emitters],
        "sounds": cues(mod, effect.sounds),
        "parts": [_part(mod, p) for p in effect.parts],
    }


def _part(mod: Mod, part) -> dict:
    def plain(v):
        if isinstance(v, dict):
            return {k: plain(x) for k, x in v.items()}
        return [plain(x) for x in v] if isinstance(v, (list, tuple)) else number(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v
    data = plain(part.data())
    return data | {"fog": f"{mod.id}:{part.fog}"} if part.kind == "haze" else data


def _orbit(o) -> dict:
    return {"radius": [number(v) for key in o.radius for v in key], "rise": [number(v) for key in o.rise for v in key], "turn": number(o.turn),
            "arms": o.arms, "sweep": number(o.sweep), "around": o.around}


def java_fogs(mod: Mod) -> dict[str, bytes]:
    return {f"mcforall/fogs/{name}.json": json_bytes({
        "format": 1, "id": f"{mod.id}:{name}", "color": [number(v) for v in _rgba("fog", f.color)[:3]], "start": number(f.start), "end": number(f.end),
        "blend": number(f.blend), "mist": f"{mod.id}:{f.mist}" if f.mist else None}, compact=True) for name, f in mod.fogs.items()}


def bedrock_fogs(mod: Mod) -> dict[str, bytes]:
    """Bedrock switches from one fog to the next at once, so there are a few on the way: `<name>_1` is thin, the last is whole."""
    files = {}
    for name, f in mod.fogs.items():
        for k in range(1, FOG_STEPS + 1):
            u = k / FOG_STEPS
            air = {"fog_start": number(CLEAR[0] * (1 - u) ** 2 + f.start * u), "fog_end": number(CLEAR[1] * (f.end / CLEAR[1]) ** u),
                   "fog_color": "#" + "".join(f"{round(v * 255):02X}" for v in _rgba("fog", f.color)[:3]), "render_distance_type": "fixed"}
            files[f"fogs/{name}_{k}.json"] = json_bytes({"format_version": "1.16.100", "minecraft:fog_settings": {
                "description": {"identifier": f"{mod.id}:{name}_{k}"}, "distance": {"air": air, "weather": air}}})
    return files


def bedrock_effects(mod: Mod) -> dict[str, bytes]:
    files, art = bedrock_fogs(mod), sheet(mod)
    looping = {a.effect for entity in mod.entities.values() for a in entity.attached if a.effect}
    texture = f"textures/particle/{mod.id}"
    if art:
        files[f"{texture}.png"] = png_bytes(art.bedrock)
    for name, effect in mod.effects.items():
        for i, e in enumerate(effect.emitters):
            files[f"particles/{name}_{i}.particle.json"] = json_bytes(_particle(f"{mod.id}:{name}_{i}", e, effect, art, texture))
            if name in looping:
                files[f"particles/{name}_{i}_loop.particle.json"] = json_bytes(_particle(f"{mod.id}:{name}_{i}_loop", e, effect, art, texture, loop=True))
    if any(effect.of(Flash) for effect in mod.effects.values()):
        files[f"{texture}_white.png"] = png_bytes(np.full((4, 4, 4), 255, np.uint8))
        files["particles/screen_flash.particle.json"] = json_bytes(_screen_flash(mod.id, f"{texture}_white"))
    if mod.sounds:
        entries = {}
        for name, s in mod.sounds.items():
            entries[f"{mod.id}:{name}"] = {"category": "neutral", "max_distance": number(s.distance * 1.5),
                                           "sounds": [{"name": f"sounds/{mod.id}/{name}_{i}", "volume": number(s.volume)} for i in range(len(s.variants))]}
            for i, v in enumerate(s.variants):
                files[f"sounds/{mod.id}/{name}_{i}.ogg"] = v.encoded(mod.cache("sounds"))
        files["sounds/sound_definitions.json"] = json_bytes({"format_version": "1.20.20", "sound_definitions": entries})
    return files


def _screen_flash(mod_id: str, texture: str) -> dict:
    """A sheet of light before the eyes of one player, for fx.Flash: large enough to stay before them when they turn, and it fades as Cover.java does."""
    return {"format_version": "1.10.0", "particle_effect": {
        "description": {"identifier": f"{mod_id}:screen_flash", "basic_render_parameters": {"material": "particles_blend", "texture": texture}},
        "components": {
            "minecraft:emitter_initialization": {"creation_expression": "v.time = v.time ?? 0.25; v.strength = v.strength ?? 0.5; v.r = v.r ?? 1; v.g = v.g ?? 1; v.b = v.b ?? 1;"},
            "minecraft:emitter_local_space": {"position": True, "rotation": False, "velocity": False},
            "minecraft:emitter_lifetime_once": {"active_time": 0.1},
            "minecraft:emitter_rate_instant": {"num_particles": 1},
            "minecraft:emitter_shape_point": {},
            "minecraft:particle_initial_speed": 0,
            "minecraft:particle_lifetime_expression": {"max_lifetime": "v.time"},
            "minecraft:particle_appearance_billboard": {"size": [8, 8], "facing_camera_mode": "rotate_xyz", "uv": {"texture_width": 4, "texture_height": 4, "uv": [1, 1], "uv_size": [2, 2]}},
            "minecraft:particle_appearance_tinting": {"color": ["v.r", "v.g", "v.b", "v.strength * math.pow(1 - v.particle_age / v.particle_lifetime, 2)"]},
        }}}


def _between(low: float, high: float, random: str) -> "str | float":
    return number(low) if low == high else f"{number(low)} + {number(high - low)} * {random}"


def _particle(identifier: str, e: Emitter, effect: Effect, art: Sheet, texture: str, loop: bool = False) -> dict:
    """One kind of particle. Whoever starts it may set v.scale, v.time and the way it goes (v.fx, v.fy, v.fz). loop: for
    what a creature always carries. One of a line (e.paths) is one piece of it; the server starts one for each piece."""
    x, y, side, step, frames = art.place[e.sprite, e.light]
    height, width = art.bedrock.shape[:2]
    spread = number(e.spread)
    if e.flat:
        way = ["math.cos(v.particle_random_2 * 360)", 0.06, "math.sin(v.particle_random_2 * 360)"]
    elif not e.spread:
        way = ["v.fx", "v.fy", "v.fz"]
    else:
        # A cone around (fx, fy, fz): v.s is the side of it and v.u its top
        cos = f"(1 - v.particle_random_1 * (1 - math.cos({spread})))"
        sin = f"math.sqrt(math.max(0, 1 - {cos} * {cos}))"
        a = "v.particle_random_2 * 360"
        way = [f"v.f{k} * {cos} + (v.s{k} * math.cos({a}) + v.u{k} * math.sin({a})) * {sin}" for k in "xyz"]
    offset = [f"v.f{k} * {number(e.ahead)} * v.scale" for k in "xyz"] if e.ahead else [0, 0, 0]
    if e.ahead and e.facing == "ground":
        offset = [0, f"{number(e.ahead)} * v.scale", 0]
    kind, shape = "point", {"offset": offset, "direction": way}
    if e.height is not None:
        kind, half = "box", number(e.height / 2)
        # Bedrock cuts particles off at the ground, so soft ones begin higher: only their thin edge touches it
        lift = number(e.height / 2 + e.soft * max(v for _, v in e.size) / 2)
        shape["offset"] = [offset[0], f"({offset[1]}) + {lift} * v.scale" if e.ahead else f"{lift} * v.scale", offset[2]]
        shape["half_dimensions"] = [f"{number(e.area)} * v.scale", f"{half} * v.scale", f"{number(e.area)} * v.scale"]
    elif e.area:
        kind, shape["radius"] = "sphere", f"{number(e.area)} * v.scale"
    components = {
        "minecraft:emitter_initialization": {"creation_expression": " ".join((
            f"v.scale = v.scale ?? 1; v.time = v.time ?? {number(effect.length)};",
            "v.fx = v.fx ?? 0; v.fy = v.fy ?? 0; v.fz = v.fz ?? -1;",
            "t.l = math.sqrt(v.fx * v.fx + v.fz * v.fz);",
            "v.sx = t.l > 0.001 ? v.fz / t.l : 1; v.sy = 0; v.sz = t.l > 0.001 ? -v.fx / t.l : 0;",
            "v.ux = v.fy * v.sz; v.uy = v.fz * v.sx - v.fx * v.sz; v.uz = -v.fy * v.sx;"))},
        "minecraft:emitter_local_space": {"position": e.attach, "rotation": False, "velocity": e.inherit > 0 and not e.attach},
        **({"minecraft:emitter_lifetime_looping": {"active_time": number(max(0.1, effect.length - e.start)), "sleep_time": number(e.start)}} if loop else
           {"minecraft:emitter_lifetime_once": {"active_time": 0.1 if e.burst else number(e.length) if e.length is not None else "v.time"}}),
        f"minecraft:emitter_shape_{kind}": shape,
        "minecraft:particle_initial_speed": f"({_between(*e.speed, 'v.particle_random_4')}) * v.scale",
        "minecraft:particle_lifetime_expression": {"max_lifetime": _between(*e.life, "v.particle_random_3")},
        "minecraft:particle_motion_dynamic": {"linear_acceleration": [0, f"{number(-e.gravity)} * v.scale", 0], "linear_drag_coefficient": number(e.drag)},
        "minecraft:particle_appearance_billboard": {
            "size": ["v.size * v.scale", "v.size * v.scale"],
            "facing_camera_mode": {"camera": "rotate_xyz", "ground": "emitter_transform_xz", "speed": "lookat_direction", "forward": "direction_z"}[e.facing],
            "uv": {"texture_width": width, "texture_height": height, "uv": [f"{x} + {step} * math.floor(v.particle_random_1 * {frames} * 0.999)", y]
                   if frames > 1 else [x, y], "uv_size": [side, side]}},
        "minecraft:particle_appearance_tinting": {"color": {"interpolant": "v.particle_age / v.particle_lifetime",
                                                            "gradient": {f"{t:g}" if t else "0.0": _argb(c) for t, c in e.color}}},
    }
    if e.burst:
        components["minecraft:emitter_rate_instant"] = {"num_particles": e.burst}
    else:
        components["minecraft:emitter_rate_steady"] = {"spawn_rate": number(e.rate), "max_particles": int(e.rate * e.life[1]) + 8}
    if e.facing == "speed":
        components["minecraft:particle_appearance_billboard"]["direction"] = \
            {"mode": "custom", "custom_direction": ["v.fx", "v.fy", "v.fz"]} if e.paths else {"mode": "derive_from_velocity", "min_speed_threshold": 0.01}
    if e.facing == "forward":
        components["minecraft:particle_appearance_billboard"]["direction"] = {"mode": "custom", "custom_direction": ["v.fx", "v.fy", "v.fz"]}
    if e.angle is not None:
        components["minecraft:particle_initial_spin"] = {"rotation": number(e.angle), "rotation_rate": number(e.spin)}
    elif e.spin:
        components["minecraft:particle_initial_spin"] = {"rotation": "v.particle_random_2 * 360",
                                                         "rotation_rate": f"(v.particle_random_4 * 2 - 1) * {number(e.spin)}"}
    curves = {"variable.size": _curve([(t, v / 2) for t, v in e.size])}
    if e.orbit:
        curves |= {"variable.far": _curve(e.orbit.radius), "variable.rise": _curve(e.orbit.rise)}
        components.pop("minecraft:particle_motion_dynamic")
        components["minecraft:particle_motion_parametric"] = {"relative_position": _around(e)}
        if e.facing == "speed":                        # along the circle; the game does not work out the speed of such a movement
            turn = "v.particle_random_2"
            components["minecraft:particle_appearance_billboard"]["direction"] = {"mode": "custom", "custom_direction": [
                f"-math.sin({turn} * 360 + {number(e.orbit.turn)} * v.particle_age)", 0, f"math.cos({turn} * 360 + {number(e.orbit.turn)} * v.particle_age)"]}
    if e.collide:
        components["minecraft:particle_motion_collision"] = {"collision_radius": 0.05, "collision_drag": 3, "coefficient_of_restitution": 0}
    if not e.light:
        components["minecraft:particle_appearance_lighting"] = {}
    # Bedrock can add a picture or cover with it, not something in between
    material = "particles_add" if e.light and cover(e.sprite) < 0.5 else "particles_blend"
    return {"format_version": "1.10.0", "particle_effect": {
        "description": {"identifier": identifier, "basic_render_parameters": {"material": material, "texture": texture}},
        "curves": curves,
        "components": components}}


def _curve(keys) -> dict:
    return {"type": "linear", "input": "v.particle_age", "horizontal_range": "v.particle_lifetime", "nodes": [number(at(keys, i / NODES)) for i in range(NODES + 1)]}


def _around(e: Emitter) -> list[str]:
    """Where a particle with an orbit is, from the place of the effect: a formula of its age, as fx.Orbit.place."""
    o = e.orbit
    first = f"math.floor(v.particle_random_2 * {o.arms} * 0.999) * {number(360 / o.arms)}" if o.arms else "v.particle_random_2 * 360"
    if o.arms and o.sweep:
        first += f" + {number(o.sweep)} * (v.emitter_age - v.particle_age)"
    angle = f"({first} + {number(o.turn)} * v.particle_age)"
    cos, sin = f"math.cos({angle}) * v.far", f"math.sin({angle}) * v.far"
    if o.around == "up":
        place = [cos, "v.rise", sin]
    elif o.around == "forward":
        place = [f"v.s{k} * {cos} + v.u{k} * {sin} + v.f{k} * v.rise" for k in "xyz"]
    else:                                              # its own axis: (cos a sin b, cos b, sin a sin b), as _any of the preview
        a, b = "(v.particle_random_1 * 360)", "math.acos(1 - 2 * v.particle_random_3)"
        ca, sa, cb, sb = f"math.cos({a})", f"math.sin({a})", "(1 - 2 * v.particle_random_3)", f"math.sin({b})"
        place = [f"-{sa} * {cos} + {cb} * {ca} * {sin} + {ca} * {sb} * v.rise", f"-{sb} * {sin} + {cb} * v.rise", f"{ca} * {cos} + {cb} * {sa} * {sin} + {sa} * {sb} * v.rise"]
    more = ["", "", ""] if not e.ahead else ["", f" + {number(e.ahead)}", ""] if e.facing == "ground" else [f" + v.f{k} * {number(e.ahead)}" for k in "xyz"]
    loose = [f" + (v.particle_random_{k} * 2 - 1) * {number(e.area)}" if e.area else "" for k in (1, 3, 4)]
    return [f"({p}{m}{r}) * v.scale" for p, m, r in zip(place, more, loose)]


def _argb(c) -> str:
    r, g, b, a = (round(v * 255) for v in c)
    return f"#{a:02X}{r:02X}{g:02X}{b:02X}"
