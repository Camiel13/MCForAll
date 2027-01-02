"""Effects and sounds: the files that the Java runtime reads, and particles and sounds for the Bedrock pack."""
from dataclasses import replace

import numpy as np

from ..fx.effect import MARKS, TALLEST, Effect, Emitter, _rgba, at
from ..fx.parts import Flash
from ..fx.sprites import THIN, Sheet, cover
from ..project import Mod
from .files import covering, json_bytes, png_bytes
from .geometry import number, numbers
from .music import bedrock_music, java_music

NODES = 8           # straight pieces in a Bedrock curve
FOG_STEPS = 12      # the same number as in FogZones.java
TRAIL = 60           # the most that one particle leaves on its way on Bedrock: each is a moment in its file
HAZE = 8            # thin pictures for one glow, see _haze
LIES = 0.03         # blocks above the ground, or a picture on it would flicker through the block. The same as in Effects.java
SIDES = {"ground": ("top", "x", "z"), "surface": ("top", "x", "z", "wall_x", "wall_z")}   # what a cut picture lies on, see _cut
SKY = (121, 25.5)   # the picture of the sky of the End on Bedrock: how bright, and how much that differs from dot to dot. The game multiplies it with the color of the air
CLEAR = (60.0, 160.0)  # blocks: about where the fog of a clear day begins and ends


def sheet(mod: Mod) -> "Sheet | None":
    used = [x for effect in mod.effects.values() for e in effect.emitters for _, x in e.family()]
    return Sheet(used) if used else None


def sound_id(mod: Mod, name: str) -> str:
    """One of the mod's own sounds, or a vanilla one."""
    return f"{mod.id}:{name}" if name in mod.sounds else name if ":" in name else f"minecraft:{name}"


def cues(mod: Mod, sounds) -> list:
    """Moment, sound, volume, pitch, and how many blocks it carries, or 0 for a sound of the game."""
    return [[number(t), sound_id(mod, name), number(volume), number(pitch), mod.sounds[name].distance if name in mod.sounds else 0] for t, name, volume, pitch in sounds]


# What each sprite becomes for a player who has only the particles of the game. All others: dust in their own color
PLAIN = {"flame": "flame", "fire": "flame", "smoke": "smoke", "puff": "smoke", "cloud": "smoke", "flake": "snow", "heart": "heart", "note": "note", "ring": "ring", "circle": "ring"}


def java_effects(mod: Mod) -> dict[str, bytes]:
    files, art = java_fogs(mod), sheet(mod)
    if art:
        files[f"assets/{mod.id}/textures/effect/sheet.png"] = png_bytes(art.java)
        files[f"assets/{mod.id}/textures/effect/sheet_plain.png"] = png_bytes(covering(art.java, opacity=True))
    for name, effect in mod.effects.items():
        files[f"mcforall/effects/{name}.json"] = json_bytes(_definition(mod, name, effect, art))
    more, entries = java_music(mod)
    files |= more
    if mod.sounds or entries:
        for name, s in mod.heard().items():
            entries[name] = {"subtitle": f"subtitles.{mod.id}.{name.removesuffix('_far') if name not in mod.sounds else name}", "sounds": [{"name": f"{mod.id}:{name}_{i}", "attenuation_distance": s.distance, "volume": number(s.volume)}
                                        for i in range(len(s.variants))]}
            for i, v in enumerate(s.variants):
                files[f"assets/{mod.id}/sounds/{name}_{i}.ogg"] = v.encoded(mod.cache("sounds"))
        files[f"assets/{mod.id}/sounds.json"] = json_bytes(entries)
        for name, s in mod.sounds.items():
            if s.far or s.vary or name not in mod.inner_sounds:             # what the game does not know of a sound, see Sounds.java
                files[f"mcforall/sounds/{name}.json"] = json_bytes({"id": f"{mod.id}:{name}", "range": s.distance, "far": s.far, "vary": number(s.vary)})
    return files


def _definition(mod: Mod, name: str, effect: Effect, art) -> dict:
    height, width = art.java.shape[:2] if art else (16, 16)
    return {
        "format": 7, "id": f"{mod.id}:{name}", "sheet": f"{mod.id}:textures/effect/sheet.png", "sheet_size": [width, height],
        "length": number(effect.length),
        "emitters": [_emitter(e, art) for e in effect.emitters],
        "sounds": cues(mod, effect.sounds),
        "parts": [_part(mod, p) for p in effect.parts],
    }


def _emitter(e: Emitter, art) -> dict:
    return {
        "sprite": list(art.place[e.sprite, e.light]), "light": e.light, "rate": number(e.rate), "burst": e.burst, "start": number(e.start),
        "length": None if e.length is None else number(e.length), "spread": number(e.spread), "area": number(e.area), "flat": e.flat,
        "ahead": number(e.ahead), "speed": numbers(e.speed), "drag": number(e.drag), "gravity": number(e.gravity), "life": numbers(e.life),
        "size": [number(v) for key in e.size for v in key], "color": [number(v) for t, c in e.color for v in (t, *c)],
        "spin": number(e.spin), "facing": e.facing, "collide": e.collide, "inherit": number(e.inherit),
        "height": None if e.height is None else number(e.height), "attach": e.attach,
        "paths": [[number(v) for p in line for v in p] for line in e.paths], "soft": number(e.soft),
        "angle": None if e.angle is None else number(e.angle), "orbit": _orbit(e.orbit) if e.orbit else None,
        "plain": PLAIN.get(e.sprite, "dust") if isinstance(e.sprite, str) else "dust",
        # What most do not have is only there when they do
        **{k: number(v) for k, v in (("film", e.film), ("vary", e.vary), ("bounce", e.bounce), ("stretch", e.stretch), ("tall", e.tall - 1), ("along", e.along)) if v},
        **({"gone": True} if e.gone else {}), **({"there": True} if e.there else {}), **({"up": True} if e.up else {}), **({"rises": True} if e.rises else {}), **({"runs": True} if e.runs else {}), **({"spots": [number(v) for p in e.spots for v in p]} if e.spots else {}), **({"sway": numbers(e.sway)} if e.sway else {}),
        **{k: _emitter(child, art) for k, child in (("trail", e.trail), ("end", e.end)) if child}}


def _part(mod: Mod, part) -> dict:
    def plain(v):
        if isinstance(v, dict):
            return {k: plain(x) for k, x in v.items()}
        return [plain(x) for x in v] if isinstance(v, (list, tuple)) else number(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v
    data = plain(part.data())
    if part.kind == "land":
        def block(n):
            return n if ":" in n else n.replace("#", "#minecraft:") if n[0] == "#" else f"{mod.id if n.partition('[')[0] in mod.blocks else 'minecraft'}:{n}"
        return data | {"becomes": [{"what": block(b["what"]), "into": [block(n) for n in b["into"]]} for b in data["becomes"]]}
    return data | {"fog": f"{mod.id}:{part.fog}"} if part.kind == "haze" else data


def _orbit(o) -> dict:
    return {"radius": [number(v) for key in o.radius for v in key], "rise": [number(v) for key in o.rise for v in key], "turn": number(o.turn),
            "arms": o.arms, "sweep": number(o.sweep), "around": o.around}


def java_fogs(mod: Mod) -> dict[str, bytes]:
    return {f"mcforall/fogs/{name}.json": json_bytes({
        "format": 1, "id": f"{mod.id}:{name}", "color": [number(v) for v in _rgba("fog", f.color)[:3]], "start": number(f.start), "end": number(f.end),
        "blend": number(f.blend), "mist": f"{mod.id}:{f.mist}" if f.mist else None}) for name, f in mod.fogs.items()}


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
    if mod.sky_grain is not None:
        grey = np.clip(np.random.default_rng(1).normal(SKY[0], SKY[1] * mod.sky_grain, (128, 128, 1)).round(), 0, 255).astype(np.uint8)
        files["textures/environment/end_sky.png"] = png_bytes(np.concatenate([grey, grey, grey, np.full_like(grey, 255)], 2))
    return files


def bedrock_effects(mod: Mod) -> dict[str, bytes]:
    files, art = bedrock_fogs(mod), sheet(mod)
    looping = {a.effect for entity in mod.entities.values() for a in entity.attached if a.effect and not a.ground}
    texture = f"textures/particle/{mod.id}"
    if art:
        files[f"{texture}.png"] = png_bytes(art.bedrock)
    for name, effect in mod.effects.items():
        for i, e in enumerate(effect.emitters):
            for key, one in e.family():
                files[f"particles/{name}_{i}{key}.particle.json"] = json_bytes(_particle(f"{mod.id}:{name}_{i}{key}", one, effect, art, texture, left=key[-1:]))
            if e.lies():
                for side in (s for s in SIDES[e.facing] if not e.runs or s not in ("x", "z")):    # a stain ends at an edge there: a side cannot show a picture that is turned over
                    files[f"particles/{name}_{i}_{side}.particle.json"] = json_bytes(_cut(f"{mod.id}:{name}_{i}_{side}", e, art, texture, side))
            if name in looping:
                files[f"particles/{name}_{i}_loop.particle.json"] = json_bytes(_particle(f"{mod.id}:{name}_{i}_loop", e, effect, art, texture, loop="_loop"))
    if any(effect.of(Flash) for effect in mod.effects.values()):
        files[f"{texture}_white.png"] = png_bytes(np.full((4, 4, 4), 255, np.uint8))
        files["particles/screen_flash.particle.json"] = json_bytes(_screen_flash(mod.id, f"{texture}_white"))
    more, entries = bedrock_music(mod)
    files |= more
    if mod.sounds or entries:
        for name, s in mod.heard().items():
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
            "minecraft:particle_appearance_tinting": {"color": ["v.r", "v.g", "v.b", f"math.pow(v.strength, {THIN}) * math.pow(1 - v.particle_age / v.particle_lifetime, {number(2 * THIN)})"]},
        }}}


def _between(low: float, high: float, random: str) -> "str | float":
    return number(low) if low == high else f"{number(low)} + {number(high - low)} * {random}"


def _particle(identifier: str, e: Emitter, effect: Effect, art: Sheet, texture: str, loop: str = "", left: str = "") -> dict:
    """One kind of particle. Whoever starts it may set v.scale, v.time, v.line (half the length of a piece of a line) and the way it goes (v.fx, v.fy, v.fz). loop: what the name ends with, for
    what a creature always carries. One of a line (e.paths) is one piece of it; the server starts one for each piece. left: "t" or "e" for what another
    particle leaves on its way or at its end. The game tells that nothing about the scale or the way of that other one, so it is one block large and goes up."""
    along = e.facing == "speed"
    x, y, side, step, frames = art.own[e.sprite, e.light, how] if (how := art.how(e)) else art.place[e.sprite, e.light]
    height, width = art.bedrock.shape[:2]
    e = _there(e)
    spread, haze = number(e.spread), _haze(e)
    if haze:
        e = haze[0]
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
    if e.facing in MARKS:
        offset = [0, LIES, 0]
    elif e.ahead and e.facing == "level":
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
    if haze:
        kind, shape["radius"], shape["surface_only"] = "sphere", f"{number(haze[1])} * v.scale", True
    size = [f"math.clamp(v.size * v.scale, v.line / {number(TALLEST)}, v.line)", "v.line"] if e.paths else [_wide(e), _height(e)]
    components = {
        "minecraft:emitter_initialization": {"creation_expression": " ".join((
            f"v.scale = v.scale ?? 1; v.time = v.time ?? {number(effect.length)}; v.line = v.line ?? 0.5;",
            "v.fx = 0; v.fy = 1; v.fz = 0;" if left or e.up else "v.fx = v.fx ?? 0; v.fy = v.fy ?? 0; v.fz = v.fz ?? -1;",
            "t.l = math.sqrt(v.fx * v.fx + v.fz * v.fz);",
            "v.sx = t.l > 0.001 ? v.fz / t.l : 1; v.sy = 0; v.sz = t.l > 0.001 ? -v.fx / t.l : 0;",
            "v.ux = v.fy * v.sz; v.uy = v.fz * v.sx - v.fx * v.sz; v.uz = -v.fy * v.sx;"))},
        "minecraft:emitter_local_space": {"position": e.attach, "rotation": False, "velocity": e.inherit > 0 and not e.attach},
        **({"minecraft:emitter_lifetime_expression": {"activation_expression": 1, "expiration_expression": 0}} if left == "t" else {"minecraft:emitter_lifetime_looping": {"active_time": number(max(0.1, effect.length - e.start)), "sleep_time": number(e.start)}} if loop else
           {"minecraft:emitter_lifetime_once": {"active_time": 0.1 if e.burst else number(e.length) if e.length is not None else "v.time"}}),
        f"minecraft:emitter_shape_{kind}": shape,
        "minecraft:particle_initial_speed": f"({_between(*e.speed, 'v.particle_random_4')}) * v.scale",
        "minecraft:particle_lifetime_expression": {"max_lifetime": _between(*e.life, "v.particle_random_3")},
        "minecraft:particle_motion_dynamic": {"linear_acceleration": _pushed(e), "linear_drag_coefficient": number(e.drag)},
        "minecraft:particle_appearance_billboard": {
            "size": size[::-1] if along else size,     # this game puts the width along the way it goes
            "facing_camera_mode": {"camera": "rotate_xyz", "ground": "emitter_transform_xz", "surface": "emitter_transform_xz", "level": "emitter_transform_xz", "speed": "lookat_direction", "forward": "direction_z", "upright": "lookat_y"}[e.facing],
            "uv": {"texture_width": width, "texture_height": height, "uv": [f"{x} + {step} * {_frame(e, frames)}" if frames > 1 else x, y], "uv_size": [side, side]}},
        "minecraft:particle_appearance_tinting": {"color": {"interpolant": "v.particle_age / v.particle_lifetime",
                                                            "gradient": {f"{t:g}" if t else "0.0": _argb(c) for t, c in e.color}}},
    }
    if left == "t":
        components["minecraft:emitter_rate_manual"] = {"max_particles": 400}
    elif e.burst:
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
        components["minecraft:particle_motion_collision"] = {"collision_radius": 0.05, "collision_drag": 0 if e.gone else 3, "coefficient_of_restitution": number(e.bounce)} | ({"expire_on_contact": True} if e.gone else {})
    events = {}
    if e.trail:
        rate = e.trail.rate * e.trail.bedrock
        times = [i / rate for i in range(min(TRAIL, int(e.life[1] * rate) + 1))]
        events["minecraft:particle_lifetime_events"] = {"timeline": {f"{t:.3f}": "trail" for t in times}}
    if e.end:
        events.setdefault("minecraft:particle_lifetime_events", {})["expiration_event"] = "end"
    components |= events
    if not e.light:
        components["minecraft:particle_appearance_lighting"] = {}
    return {"format_version": "1.10.0", "particle_effect": {
        "description": {"identifier": identifier, "basic_render_parameters": {"material": _material(e), "texture": texture}},
        "curves": curves,
        "components": components,
        **({"events": {what: {"particle_effect": {"effect": identifier.removesuffix(loop) + key, "type": kind}} for what, key, kind, child in
                       (("trail", "t", "particle_with_velocity" if e.trail and e.trail.inherit else "particle", e.trail), ("end", "e", "emitter", e.end)) if child}} if events else {})}}


def _cut(identifier: str, e: Emitter, art: Sheet, texture: str, side: str) -> dict:
    """The part of a picture on the ground that lies on one rectangle: a top, or a side that looks along x or z. The server finds those, see Surface.java, and starts one for each. It says how far the middle
    of the picture is from that of the rectangle (v.x, v.z), how large that is to each side (v.a along x or z, v.b along the other), and how much is left there (v.part). Bedrock can only show a straight
    part of a picture, so here it does not turn."""
    e = _there(e)
    x, y, wide, step, frames = art.place[e.sprite, e.light]
    height, width = art.bedrock.shape[:2]
    half = "math.max(v.size * v.scale, 0.001)"

    def along(axis, room):
        """What is left of the picture between the ends of the rectangle: its middle, half of it, and where that begins and how far it goes in the picture, from 0 to 1."""
        low, high = f"math.max(-{room}, v.{axis} - {half})", f"math.min({room}, v.{axis} + {half})"
        return f"({low} + {high}) / 2", f"math.max(0, ({high} - {low}) / 2)", f"(({low} - v.{axis}) / {half} + 1) / 2", f"({high} - {low}) / {half} / 2"

    def edge(axis):
        """A side has what is on its edge, all the way down."""
        return f"math.clamp((1 - v.{axis} / {half}) / 2, 0, 0.99)", f"v.b * (math.abs(v.{axis}) < {half})"
    left = f"{x} + {step} * {_frame(e, frames)}" if frames > 1 else f"{x}"
    if side == "top":
        (px, sx, u, w), (pz, sz, v, h) = along("x", "v.a"), along("z", "v.b")
        place, size, camera, turn = [px, 0, pz], [sx, sz], "emitter_transform_xz", 0
    elif side in ("wall_x", "wall_z"):                 # as a top, but the height of the picture goes up; its first line is at the top, and up is the other way
        (px, sx, u, w), (py, sz, v, h) = along("x", "v.a"), along("z", "v.b")
        v = f"(1 - ({v}) - {h})"
        u = f"(1 - ({u}) - {w})" if side == "wall_x" else u           # a picture that faces x has its right side in the north
        place, size, camera, turn = ([0, py, px], [sx, sz], "emitter_transform_yz", 0) if side == "wall_x" else ([px, py, 0], [sx, sz], "emitter_transform_xy", 0)
    elif side == "z":
        (px, sx, u, w), (v, sz), h = along("x", "v.a"), edge("z"), 0.01
        place, size, camera, turn = [px, 0, 0], [sx, sz], "emitter_transform_xy", 0
    else:                                              # turned, so that the height of the picture goes along the side
        (pz, sx, v, h), (u, sz), w = along("z", "v.a"), edge("x"), 0.01
        place, size, camera, turn = [0, 0, pz], [sz, sx], "emitter_transform_yz", -90
    color = {f"variable.{k}": _curve([(t, c[i]) for t, c in e.color]) for i, k in enumerate(("red", "green", "blue", "alpha"))}
    return {"format_version": "1.10.0", "particle_effect": {
        "description": {"identifier": identifier, "basic_render_parameters": {"material": _material(e), "texture": texture}},
        "curves": {"variable.size": _curve([(t, v / 2) for t, v in e.size]), **color},
        "components": {
            "minecraft:emitter_initialization": {"creation_expression": "v.scale = v.scale ?? 1; v.x = v.x ?? 0; v.z = v.z ?? 0; v.a = v.a ?? 0.5; v.b = v.b ?? 0.5; v.part = v.part ?? 1;"},
            "minecraft:emitter_lifetime_once": {"active_time": 0.1},
            "minecraft:emitter_rate_instant": {"num_particles": e.burst},
            "minecraft:emitter_shape_point": {},
            "minecraft:particle_initial_speed": 0,
            "minecraft:particle_lifetime_expression": {"max_lifetime": _between(*e.life, "v.particle_random_3")},
            "minecraft:particle_motion_parametric": {"relative_position": place},
            **({"minecraft:particle_initial_spin": {"rotation": turn}} if turn else {}),
            "minecraft:particle_appearance_billboard": {"size": size, "facing_camera_mode": camera, "uv": {
                "texture_width": width, "texture_height": height, "uv": [f"{left} + {wide} * {u}", f"{y} + {wide} * {v}"], "uv_size": [f"{wide} * {w}", f"{wide} * {h}"]}},
            "minecraft:particle_appearance_tinting": {"color": ["v.red", "v.green", "v.blue", f"v.alpha * math.pow(v.part, {THIN})" if e.light else "v.alpha * v.part"]},
            **({} if e.light else {"minecraft:particle_appearance_lighting": {}}),
        }}}


def _there(e: Emitter) -> Emitter:
    """As Bedrock needs it: what gives light is thinner there (see THIN), and there may be fewer of them."""
    e = replace(e, color=_thinner(e.color)) if e.light else e
    return e if e.bedrock == 1 else replace(e, rate=e.rate * e.bedrock, burst=max(1, round(e.burst * e.bedrock)) if e.burst else 0)


def _thinner(keys: list) -> list:
    """The colors, each opacity to that power. Between two moments it goes in a straight line there too, so there is one more halfway where that makes a difference."""
    out = []
    for i, (t, c) in enumerate(keys):
        if i and abs(c[3] - keys[i - 1][1][3]) > 0.2 and t - keys[i - 1][0] > 0.02:
            before, old = keys[i - 1]
            half = [(a + b) / 2 for a, b in zip(old, c)]
            out.append(((before + t) / 2, (*half[:3], half[3] ** THIN)))
        out.append((t, (*c[:3], c[3] ** THIN)))
    return out


def _haze(e: Emitter) -> "tuple[Emitter, float] | None":
    """A glow that something carries is one flat picture through the middle of it, and Bedrock cuts it off sharply where it goes into the model. So there it is many thin ones on a small ball
    around that place: each is cut somewhere else, and together they are as strong. In front of what gives light itself there is a hole in it, see `Emitter.hollow`. Returns one of those, and how large the ball is."""
    if not (e.attach and e.light and e.sprite == "glow" and e.facing == "camera" and e.rate and not e.area and e.height is None and e.orbit is None):
        return None
    steady = e.life[0] == e.life[1]
    longer, thin = (2, HAZE) if steady else (1, HAZE // 2)
    return replace(e, rate=e.rate * thin / longer, life=tuple(v * longer for v in e.life), color=[(t, (*c[:3], c[3] / thin)) for t, c in e.color]), max(v for _, v in e.size) * 0.16


def _material(e: Emitter) -> str:
    """Bedrock can add a picture or cover with it, not something in between."""
    return "particles_add" if e.light and cover(e.sprite) < 0.5 else "particles_blend"


def _pushed(e: Emitter) -> list:
    """Its weight, and what swings it from side to side."""
    down = f"{number(-e.gravity)} * v.scale"
    if not e.sway:
        return [0, down, 0]
    turn = 360 / e.sway[1]                             # degrees per second; the strength is as in preview/effects.py
    push = f"{number(e.sway[0] * (2 * np.pi / e.sway[1]) ** 2)} * v.scale"
    return [f"math.sin({number(turn)} * v.particle_age + 360 * v.particle_random_2) * {push}", down, f"math.cos({number(turn * 0.83)} * v.particle_age + 360 * v.particle_random_2) * {push}"]


def _height(e: Emitter) -> str:
    """Bedrock does not tell how fast a particle goes, so it is worked out: how it began, slowed down, and what its weight adds."""
    high = _wide(e) + (f" * {number(e.tall)}" if e.tall != 1 else "")
    if not e.stretch:
        return high
    began, fall = _between(*e.speed, "v.particle_random_4"), number(abs(e.gravity))
    speed = f"(({began}) * math.exp({number(-e.drag)} * v.particle_age)" + (f" + {fall} * v.particle_age * 0.5)" if e.gravity else ")")
    return f"math.min({high} + {number(e.stretch / 2)} * v.scale * {speed}, {number(TALLEST)} * {_wide(e)})"


def _wide(e: Emitter) -> str:
    """Half how wide it is now. Bedrock has four random numbers for each particle, which all say something already; the last digits of one of them are as good as a fifth."""
    return "v.size * v.scale" + (f" * (1 - {number(e.vary)} * math.mod(v.particle_random_3 * 37, 1))" if e.vary else "")


def _frame(e: Emitter, frames: int) -> str:
    """Which of its pictures it shows."""
    if e.film < 0:
        return f"math.min({frames - 1}, math.floor(v.particle_age / v.particle_lifetime * {frames}))"
    if e.film:
        return f"math.mod(math.floor(v.particle_age * {number(e.film)} + v.particle_random_1 * {frames}), {frames})"
    return f"math.floor(v.particle_random_1 * {frames} * 0.999)"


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
    more = ["", "", ""] if not e.ahead else ["", f" + {number(e.ahead)}", ""] if e.facing == "level" else [f" + v.f{k} * {number(e.ahead)}" for k in "xyz"]
    loose = [f" + (v.particle_random_{k} * 2 - 1) * {number(e.area)}" if e.area else "" for k in (1, 3, 4)]
    return [f"({p}{m}{r}) * v.scale" for p, m, r in zip(place, more, loose)]


def _argb(c) -> str:
    r, g, b, a = (round(v * 255) for v in c)
    return f"#{a:02X}{r:02X}{g:02X}{b:02X}"
