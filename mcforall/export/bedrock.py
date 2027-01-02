"""Bedrock side: a resource pack that Geyser sends to players. State arrives as entity properties."""
import hashlib
import json
import uuid
from dataclasses import replace
from pathlib import Path

import numpy as np

from ..kept import kept
from ..model import ir
from ..model.lively import shapes, strongest as strongest_of, swung
from ..project import Mod
from .blocks import bedrock_blocks
from .effects import bedrock_effects
from .files import json_bytes, png_bytes
from .geometry import animation_file, geometry_file, glowing_bones, number, numbers
from .held import in_hue, sheet
from .icon import mod_icon, picture
from .java import titles
from .menus import pieces, small
from .rubble import bedrock_rubble
from .status import font_page
from . import enlivening, looking, swaying
from .turning import TURN_FIRST, turning

LOCK = "bedrock-pack.lock.json"
TURN = "mcfa_turn"  # the bone around all others of something with free physics
SWAY = "mcfa_sway"  # the same for what leans and gives way as it moves
JOLT = "mcfa_jolt"  # the same for what leans back from a blow
# How far, from 0 to 1, as in Jolt.java: up in 0.06 seconds, and then less and less
JOLTED = "(q.hurt_time > 8.8 ? (10 - math.min(10, q.hurt_time)) / 1.2 : math.exp((q.hurt_time - 8.8) / 2.2) * math.min(1, q.hurt_time / 2))"
# How to get off, which Bedrock says itself, but only of its own creatures; of others it shows the bare key. The second is for a touch screen, where a button does it
GET_OFF = {
    "en_US": ("Press :_input_key.sneak: to dismount", "Tap dismount to get off"),
    "de_DE": ("Zum Absteigen :_input_key.sneak: drücken", "Zum Absteigen auf den Absteigen-Knopf tippen"),
    "es_ES": ("Pulsa :_input_key.sneak: para desmontar", "Toca el botón de desmontar para bajar"),
    "fr_FR": ("Appuyez sur :_input_key.sneak: pour descendre", "Touchez le bouton pour descendre"),
    "it_IT": ("Premi :_input_key.sneak: per scendere", "Tocca il pulsante per scendere"),
    "nl_NL": ("Druk op :_input_key.sneak: om af te stappen", "Tik op de afstapknop om af te stappen"),
    "pt_BR": ("Pressione :_input_key.sneak: para desmontar", "Toque no botão para desmontar"),
}
# The same of whom a creature holds (behavior.at with hold), and who cannot get off
HELD = {"en_US": "It holds you!", "de_DE": "Es hält dich fest!", "es_ES": "¡Te tiene agarrado!", "fr_FR": "Il vous tient !", "it_IT": "Ti tiene stretto!", "nl_NL": "Het houdt je vast!", "pt_BR": "Ele está segurando você!"}
DARK = 0.004        # a light below this is off: less than one step of the 255 of a color
LIGHTS = 14         # how quickly a light goes to its new strength: the part of the way per second
GENTLY = 4          # the same just after another clip took over, as Java goes over from the one to the other
MIXES = 2.2         # Bedrock mixes light and not the numbers of colors: white over black, half see-through, is 0.73 on the screen there and 0.5 in Java
DUSK = 0.4          # how bright a place is for which the glow in the texture is just right; elsewhere it is nearly so
ROOM = 0.5          # how bright the layers for a stronger light take a place to be, for they are as bright at night as by day
COVERS = 0.5        # at least so much does such a layer cover: as 1 of the 255 of a weak one is a large step in the dark


def animation_prefix(mod_id: str, entity: str) -> str:
    return f"animation.{mod_id}.{entity}"


def pack_files(mod: Mod) -> dict[str, bytes]:
    """Every file of the pack except the manifest."""
    files = bedrock_effects(mod) | bedrock_rubble(mod) | font_page(mod)
    icons, pictures = {}, {}
    for e in mod.entities.values():
        files.update(_entity(mod, e, pictures))
    for name, art in [(e.name, picture(e)) for e in mod.entities.values()] + [(it.name, it.picture) for it in mod.items.values()] + [(name, small(art)) for name, art in pieces(mod).items()]:
        files[f"textures/items/{mod.id}/{name}.png"] = png_bytes(art)
        icons[f"{mod.id}.{name}"] = {"textures": f"textures/items/{mod.id}/{name}"}
    for it in mod.items.values():
        if it.wear is not None and (it.wear.art is not None or it.model is not None):
            files.update(_worn(mod, it))
    files.update(bedrock_blocks(mod))
    if icons:
        files["textures/item_texture.json"] = json_bytes({"resource_pack_name": mod.id, "texture_name": "atlas.items", "texture_data": icons})
    if icon := mod_icon(mod):
        files["pack_icon.png"] = icon
    files.update(_texts(mod))
    return files


def _texts(mod: Mod) -> dict[str, bytes]:
    """What Bedrock itself says about our creatures, per language: their names, and how to get off, or that you cannot."""
    names = {f"{n[:-2]}{n[-2:].upper()}" if n[-3] == "_" else n: t for n, t in titles(mod).items()}
    ridden = {e.name: bool(e.seats) for e in mod.entities.values() if e.seats or any(s.params.get("hold") for b in e.behavior for s in getattr(b, "parts", list)())}
    files = {}
    for language in sorted({*names, *(GET_OFF if ridden else ())}):
        lines = [f"entity.{mod.id}:{name}.name={text}" for name, text in {**names["en_US"], **names.get(language, {})}.items()]
        for name, seats in ridden.items():
            press, tap = GET_OFF.get(language, GET_OFF["en_US"]) if seats else [HELD.get(language, HELD["en_US"])] * 2
            # No page says whether the game asks with the name of the mod or without. Its own boat and minecart, where jumping gets you off, keep their text
            for key in (f"{mod.id}:{name}", *(() if name in ("boat", "minecart") else (name,))):
                lines += [f"action.hint.exit.{how}{key}={tap if how == 'scheme.' else press}" for how in ("", "console.", "scheme.")]
        files[f"texts/{language}.lang"] = ("\n".join(lines) + "\n").encode()
    return {"texts/languages.json": json_bytes([n[6:-5] for n in files]), **files}


ARMOR = {"head": ("helmet", "helmet"), "chest": ("chestplate", "chest"), "legs": ("leggings", "leg"), "feet": ("boots", "boot")}     # shapes and layers of the game itself


def _worn(mod: Mod, it: ir.Item) -> dict[str, bytes]:
    """What it looks like on a body. The skin of Java fits on the shapes that Bedrock has for armor; a model hangs on the head."""
    art, files = it.wear.art, {}
    texture = f"textures/models/armor/{mod.id}/{it.name}"
    description = {"identifier": f"{mod.id}:{it.name}_item", "textures": {"default": texture}}
    if art is not None:
        shape, layer = ARMOR[it.wear.slot]
        description |= {"materials": {"default": "armor", "enchanted": "armor_enchanted"}, "geometry": {"default": f"geometry.humanoid.armor.{shape}"},
                        "scripts": {"parent_setup": f"variable.{layer}_layer_visible = 0.0;"}, "render_controllers": ["controller.render.armor"]}
        description["textures"]["enchanted"] = "textures/misc/enchanted_actor_glint"
    else:
        art, geometry = sheet(it.model), f"geometry.{mod.id}.{it.name}_worn"
        shape = geometry_file(it.model, geometry)
        for bone in shape["minecraft:geometry"][0]["bones"]:      # the head of a player begins at 24
            _raise(bone, 24)
            bone.setdefault("parent", "worn")
        shape["minecraft:geometry"][0]["bones"].insert(0, {"name": "worn", "pivot": [0, 24, 0], "binding": "c.item_slot == 'head' ? 'head' : q.item_slot_to_bone_name(c.item_slot)"})
        shape["format_version"] = "1.16.0"
        files[f"models/entity/{it.name}_worn.geo.json"] = json_bytes(shape)
        description |= {"materials": {"default": "entity_alphatest", "enchanted": "entity_alphatest_glint"}, "geometry": {"default": geometry},
                        "render_controllers": ["controller.render.item_default"]}
        description["textures"]["enchanted"] = "textures/misc/enchanted_item_glint"
    files[f"{texture}.png"] = png_bytes(art)
    files[f"attachables/{it.name}.json"] = json_bytes({"format_version": "1.10.0", "minecraft:attachable": {"description": description}})
    return files


def _raise(bone: dict, by: float) -> None:
    bone["pivot"][1] = number(bone["pivot"][1] + by)
    for cube in bone.get("cubes", ()):
        for key in ("origin", "pivot"):
            if key in cube:
                cube[key][1] = number(cube[key][1] + by)
    for at in bone.get("locators", {}).values():
        at[1] = number(at[1] + by)


def _entity(mod: Mod, e: ir.Entity, pictures: "dict[bytes, str]") -> dict[str, bytes]:
    """pictures: what the pack has already, and where. Who looks the same as one before it shares them: a phone keeps every file in its memory."""
    files = {}
    m, ways = e.model, e.ways()
    prefix = animation_prefix(mod.id, e.name)
    description = {"identifier": f"{mod.id}:{e.name}", "materials": {}, "textures": {}, "geometry": {}, "render_controllers": []}
    controllers, lights = {}, {}
    for i, v in enumerate(ways):
        drawn, more, shape, strongest = _drawn(mod, e, v, pictures)
        files |= more
        files[f"models/entity/{v.file(e.name)}.geo.json"] = json_bytes(shape)
        controllers |= drawn["controllers"]
        lights |= {light: top for light, top in strongest.items() if top is not None}
        for key in ("materials", "textures", "geometry"):
            description[key] |= drawn[key]
        only = [f"q.property('{mod.id}:variant') == {i}"] if len(ways) > 1 else []      # of several, only that of its own variant draws
        for name in drawn["controllers"]:
            when = " && ".join([*only, *drawn["when"].get(name, ())])
            description["render_controllers"].append({name: when} if when else name)
    if _fades(m.clips):
        lights[ir.FADE] = 1.0
    description["materials"].setdefault("default", "entity_alphatest")
    files[f"render_controllers/{e.name}.render_controllers.json"] = json_bytes({"format_version": "1.8.0", "render_controllers": controllers})

    used = {name for c in m.clips.values() for *_, name, _ in c.effects}
    carried = sorted({a.effect for a in e.attached if a.effect and not a.ground})
    if any(_played(mod, n) for n in (*used, *carried)):       # with an empty list the game shows nothing of the creature
        description["particle_effects"] = {f"{n}_{i}": f"{mod.id}:{n}_{i}" for n in sorted(used) for i in _played(mod, n)} \
            | {f"{n}_{i}_loop": f"{mod.id}:{n}_{i}_loop" for n in carried for i in _played(mod, n)}
    if m.clips or e.look or carried or e.turns_freely() or e.flinches() or ir.sway(e) or e.lively:
        animations, scripts, machines = _animations(mod, e, prefix, list(lights))
        description["animations"], description["scripts"] = animations, scripts
        extra = {}
        if e.turns_freely():
            extra[f"{prefix}.turn"] = {"loop": True, "bones": {TURN: {"rotation": [f"v.turn_{k}" for k in "xyz"]}}}
        if e.flinches():
            extra[f"{prefix}.jolt"] = {"loop": True, "bones": {JOLT: {"rotation": [f"-{number(e.flinches())} * {JOLTED}", 0, 0]}}}
        if ir.sway(e):
            extra[f"{prefix}.sway"] = swaying.animation(e, SWAY)
        if e.lively:
            extra[f"{prefix}.lively"] = enlivening.animation(e)
        if e.look:
            extra[f"{prefix}.look"] = {"loop": True, "bones": {bone: {"rotation": [f"v.l_x * {share:g} * v.l_o", f"v.l_y * {share:g} * v.l_o", 0]} for bone, share in e.look.bones}}
        clips = {n: replace(c, tracks={**c.tracks, **swung(e, c)}) for n, c in m.clips.items()} if e.lively else m.clips
        file = animation_file(replace(m, clips=clips), prefix, _clip_fields(mod, e, list(lights)))
        loops = [c for c in clips.values() if c.loop == "loop"]
        for c in clips.values():
            for one, takes in _under(prefix, c, loops, file["animations"][f"{prefix}.{c.name}"]).items():
                extra[one] = takes
                animations[one.removeprefix(f"{prefix}.")] = one
                _before(machines, c.name, one.removeprefix(f"{prefix}."))
        file["animations"].update(extra)
        files[f"animations/{e.name}.animation.json"] = json_bytes(file)
        if machines:
            files[f"animation_controllers/{e.name}.animation_controllers.json"] = json_bytes(
                {"format_version": "1.10.0", "animation_controllers": machines})
    files[f"entity/{e.name}.entity.json"] = json_bytes({"format_version": "1.10.0", "minecraft:client_entity": {"description": description}})
    return files


def _drawn(mod: Mod, e: ir.Entity, v: ir.Variant, pictures: "dict[bytes, str]"):
    """What draws one variant: its part of the description, its textures, its shape, and its lights."""
    files, m, name = {}, v.model, v.file(e.name)

    def once(path: str, data: bytes) -> str:
        if pictures.setdefault(data, path) == path:
            files[f"{path}.png"] = data
        return pictures[data]
    short, geometry, textures = v.name or "default", f"geometry.{mod.id}.{name}", f"textures/entity/{mod.id}/{name}"
    render = f"controller.render.{mod.id}.{name}"
    shape = geometry_file(m, geometry)
    sways = ir.sway(e)
    if sways:
        bones = shape["minecraft:geometry"][0]["bones"]
        for bone in bones:
            bone.setdefault("parent", SWAY)
        bones.insert(0, {"name": SWAY, "pivot": numbers((0, sways["middle"] * 16, 0))})
    if e.turns_freely():
        _around_all(shape, e)
    elif e.flinches():
        bones = shape["minecraft:geometry"][0]["bones"]
        for bone in bones:
            bone.setdefault("parent", JOLT)
        bones.insert(0, {"name": JOLT, "pivot": [0, 0, 0]})
    shines = any(glowing_bones(w.model) for w in e.ways())                 # they share one material
    glowing, lights = glowing_bones(m), _lights(m, e.model.clips, {n: strongest_of(s) for s in shapes(e) for n in s["lights"]})
    there, fades = f"v.lit_{ir.FADE}", _fades(e.model.clips)
    own, plain = f"{v.name}_" if v.name else "", lambda: png_bytes(m.texture)
    out = {"materials": {}, "textures": {short: once(textures, kept("png", ("shines", m.texture, m.glow), lambda: png_bytes(_lit(m.texture, m.glow))) if shines else plain())},
           "geometry": {short: geometry}, "controllers": {}, "when": {}}
    if shines:
        out["materials"]["default"] = "entity_emissive_alpha"            # what the game draws an enderman with: alpha says how much of a place the light around it still changes
    main = {"geometry": f"Geometry.{short}", "materials": [{"*": "Material.default"}], "textures": [f"Texture.{short}"]}
    if m.flags:
        main["part_visibility"] = [{"*": True}, *({b.name: _vis_expr(mod.id, b.visible_when)} for b in m.bones if b.visible_when)]
    out["controllers"][render] = main
    if glowing and (fades or any(changes for _, top, changes in lights.values())):
        out["textures"][f"{own}plain"] = once(f"{textures}_plain", plain())
    if fades:                                          # solid as long as it can be: what is see-through hides its own far side badly
        out["materials"]["fade"] = "entity_alphablend"
        main["arrays"] = {"materials": {"Array.looks": ["Material.default", "Material.fade"]}}
        main["materials"] = [{"*": f"Array.looks[{there} < 0.99]"}]
        main["color"] = {"r": 1.0, "g": 1.0, "b": 1.0, "a": f"math.clamp({there}, 0, 1)"}
        out["when"][render] = [f"{there} > {DARK}"]                       # what is gone is not drawn
        if glowing:
            main["arrays"]["textures"] = {"Array.skins": [f"Texture.{short}", f"Texture.{own}plain"]}
            main["textures"] = [f"Array.skins[{there} < 0.99]"]
    bone_map = {b.name: b for b in m.bones}
    alive = enlivening.lit(e)
    which, pictures_of = _brightest(m, {n: one for n, one in lights.items() if fades or (one[1] or 0) > 1})
    for i, most in enumerate(pictures_of):
        out["textures"][f"{own}most{i or ''}"] = once(f"{textures}_most{i or ''}", kept("png", ("over", m.texture, m.glow, most, fades), lambda most=most: png_bytes(_over(m.texture, m.glow, most, fades))))
    for light, (bones, top, changes) in lights.items():
        # The usual glow is in the texture. Passes with only the bones of this light come over that: the bare texture when it is weaker, and the picture of its strongest when it is stronger
        key, mine = f"{render}_glow_{light or 'steady'}", _places(m, bones)
        now = "1" if top is None else f"v.lit_{light} * {alive[light]}" if light in alive else f"v.lit_{light}"
        shows = {"geometry": f"Geometry.{short}", "materials": [{"*": "Material.glow"}], "part_visibility": [{"*": False}, *({b: _vis_expr(mod.id, bone_map[b].visible_when)} for b in bones)]}
        solid = [f"{there} >= 0.99"] if fades else []
        if changes:
            share = _goes_up(now, 0, _ends(m, mine, DUSK, 0, 1))
            out["controllers"][f"{key}_less"] = shows | {"textures": [f"Texture.{own}plain"], "color": {"r": 1.0, "g": 1.0, "b": 1.0, "a": f"1 - {share}"}}
            out["when"][f"{key}_less"] = [f"{now} < {1 - DARK}", *solid]
        if light in which:
            strongest = max(1.0, top or 1.0)
            how, when = "0", "0"
            if strongest > 1:
                how, when = _goes_up(now, 1, _ends(m, mine, ROOM, 1, strongest)), f"{now} > 1"
            if fades:                                  # then what is below it is bare, so all of its glow is in here
                all_ = "1" if top is None else _goes_up(now, 0, _ends(m, mine, ROOM, 0, strongest))
                how, when = f"{there} < 0.99 ? math.clamp({there}, 0, 1) * {all_} : {how}", f"({there} < 0.99 ? {there} > {DARK} && {now} > {DARK} : {when})"
            out["controllers"][f"{key}_most"] = shows | {"textures": [f"Texture.{own}most{which[light] or ''}"], "ignore_lighting": True, "color": {"r": 1.0, "g": 1.0, "b": 1.0, "a": how}}
            out["when"][f"{key}_most"] = [when]
    if len(out["controllers"]) > 1:
        out["materials"]["glow"] = "entity_emissive_layer_alpha_blend"       # what the game draws the spots of its warden with
    return out, files, shape, {n: top for n, (_, top, _) in lights.items()}


def _places(m: ir.Model, bones) -> np.ndarray:
    """Where these bones are in the texture."""
    mine = np.zeros(m.texture.shape[:2], bool)
    for name in bones:
        for u, v, w, h in (face for c in m.bone(name).cubes for face in c.uv.values()):
            mine[v:v + h, min(u, u + w):max(u, u + w)] = True
    return mine


def _brightest(m: ir.Model, lights: dict) -> tuple[dict, list]:
    """The pictures of the lights at their strongest: for each light the number of its picture, and for each picture how many times as strong every place in it is.

    Of a light only its own bones are drawn, so the others can stand in the same picture, unless they share a place of the texture. One for each light would be large for a phone."""
    of, pictures = {}, []
    for light, (bones, top, _) in lights.items():
        mine, top = _places(m, bones), max(1.0, top or 1.0)
        of[light] = next((i for i, p in enumerate(pictures) if np.isin(p[mine], (0, np.float32(top))).all()), len(pictures))
        if of[light] == len(pictures):
            pictures.append(np.zeros((*mine.shape, 1), np.float32))
        pictures[of[light]][mine] = top
    return of, pictures


def _fades(clips: dict) -> bool:
    return any(c.faded() for c in clips.values())


def _light(color: np.ndarray) -> np.ndarray:
    """The light, from 0 to 1, that a color of 0 to 255 stands for."""
    return np.clip(color / 255, 0, 1) ** MIXES


def _shown(texture: np.ndarray, glow: np.ndarray, place: float, strong=1.0) -> np.ndarray:
    """What Java shows of it, as a color, in a place that is so bright and with its glow so strong: it adds the glow to the texture."""
    return in_hue(texture[..., :3].astype(np.float64) * place + glow[..., :3].astype(np.float64) * strong)


def _lit(texture: np.ndarray, glow: np.ndarray) -> np.ndarray:
    """The texture of a model that gives light by itself somewhere. Its colors are those in full light, and its alpha how much of that light it needs: with 0 a place is as bright at night as by day."""
    glow = np.zeros_like(texture) if glow is None else glow
    full, dusk = _shown(texture, glow, 1), _shown(texture, glow, DUSK)
    all_ = _light(full).sum(-1, keepdims=True)
    needs = np.where(all_ > 0, (1 - _light(dusk).sum(-1, keepdims=True) / np.maximum(all_, 1e-9)) / (1 - DUSK ** MIXES), 1)
    out = np.concatenate([np.round(full), np.round(np.clip(np.where(glow.max(-1, keepdims=True) > 0, needs, 1), 0, 1) * 255)], -1)
    out[texture[..., 3] < 128] = 0                     # nothing at all is what the game leaves out with this material
    return out.astype(np.uint8)


def _over(texture: np.ndarray, glow: np.ndarray, most: np.ndarray, whole: bool = False) -> np.ndarray:
    """The layer that makes it as bright as with its glow `most` times as strong. It covers no more than it must, so that the light around it still counts. whole: all of it, for over a texture without glow."""
    usual, strong = (_light(_shown(texture, glow, ROOM, k)) for k in (1, np.maximum(most, 1)))
    cover = np.clip(np.maximum(COVERS, ((strong - usual) / np.maximum(1 - usual, 1e-6)).max(-1, keepdims=True)), 0, 1)
    cover = np.ceil((np.ones_like(cover) if whole else cover) * 255) / 255
    color = np.clip((strong - (1 - cover) * usual) / cover, 0, 1) ** (1 / MIXES) * 255
    out = np.concatenate([np.round(color), np.round(cover * 255)], -1)
    out[(texture[..., 3] < 128) | (most[..., 0] <= 0) | (glow.max(-1) <= 0)] = 0
    return out.astype(np.uint8)


def _ends(m: ir.Model, where: np.ndarray, place: float, low: float, high: float) -> tuple[float, float]:
    """How bright these places are on average with their glow at `low`, as a part of what they are at `high`. And how much stronger it gets to look in between: less than it is, where no color can be brighter."""
    texture, glow = m.texture[where], m.glow[where]
    much = glow.max(-1).astype(np.float64)
    if not much.any():
        return 1.0, high - low
    a, b = (_shown(texture, glow, place, k) for k in (low, high))
    begins = (a.max(-1) / np.maximum(b.max(-1), 1) * much).sum() / much.sum()
    return float(begins), float(np.clip((b - a).sum() / glow.astype(np.float64).sum(), (high - low) * 0.3, high - low))


def _goes_up(now: str, low: float, ends: tuple[float, float]) -> str:
    """How much a layer covers for a glow that is so strong now. Bedrock mixes light, so half of it would look like nearly all. low: from which strength it comes in; ends: see `_ends`."""
    begins, reach = ends
    part = f"math.clamp(({now} - {number(low)}) / {number(reach)}, 0, 1)" if low else f"math.clamp({now} / {number(reach)}, 0, 1)" if reach != 1 else f"math.clamp({now}, 0, 1)"
    if begins > 0.999:
        return part
    return f"((math.pow({number(begins)} + {number(1 - begins)} * {part}, {MIXES}) - {number(begins ** MIXES)}) / {number(1 - begins ** MIXES)})"


def _around_all(shape: dict, e: ir.Entity) -> None:
    """One bone more, in the middle of the hitbox: Bedrock cannot turn an entity over, but it can turn a bone. What hangs turns around its hook, and stays in its place: see `Body.anchor` in Java."""
    geometry = shape["minecraft:geometry"][0]
    hook = next((b.params["hang"] for b in e.behavior if b.type == "mcforall:body" and b.params["hang"]), None)
    at = next(b.locators[hook] for b in e.model.bones if hook in b.locators) if hook else (0, e.height * 8, 0)
    for bone in geometry["bones"]:
        bone.setdefault("parent", TURN)
    geometry["bones"].insert(0, {"name": TURN, "pivot": numbers(at)})
    size = geometry["description"]
    size["visible_bounds_width"] = size["visible_bounds_height"] = max(size["visible_bounds_width"], size["visible_bounds_height"]) * (2 if hook else 1)
    if hook:
        size["visible_bounds_offset"] = [0, number(at[1] / 16), 0]


def _vis_expr(mod_id: str, condition: str | None):
    if condition is None:
        return True
    if condition.startswith("!"):
        return f"!q.property('{mod_id}:{condition[1:]}')"
    return f"q.property('{mod_id}:{condition}')"


def _lights(m: ir.Model, clips: dict, alive: dict) -> dict:
    """Per light, with the clips of the creature: its glowing bones, how strong it gets, or None when nothing changes it, and whether it ever gets weaker than usual. alive: light -> how many times as
    strong it gets by itself."""
    out = {}
    glowing = set(glowing_bones(m))
    for b in m.bones:
        if b.name in glowing:
            keys = [v for c in clips.values() for _, v in c.lights.get(b.light, [])]
            weaker = min(keys, default=1) < 1 - DARK or b.light in alive
            if b.light in alive:
                keys = [max([1.0, *keys]) * alive[b.light]]
            light = b.light if keys else None
            out.setdefault(light, ([], max([1.0, *keys]) if keys else None, bool(keys) and weaker))[0].append(b.name)
    return out


def _clip_fields(mod: Mod, e: ir.Entity, lights):
    """Extra fields per clip: its clock, and the strength of every light that changes somewhere.

    A clip that is on its way out goes on for a moment, and a loop goes on below an action. So each writes only while it is the one that plays, in the variables of its own layer: see `_animations`."""
    pose, size = f"q.property('{mod.id}:pose')", f" / q.property('{mod.id}:size')" if e.sized() else ""
    places = {name: i for i, name in enumerate(e.model.clips)}

    def fields(clip: ir.Clip) -> dict:
        rate = f" * math.clamp(q.ground_speed / {clip.speed:g}{size}, 0, 3)" if clip.speed else ""
        out = {"anim_time_update": f"({pose} < 0) ? (q.anim_time + q.delta_time{rate}) : {pose}"}
        timeline, i = {}, places[clip.name]
        for light in lights:
            keys = _keys(clip, light)
            if keys is None or len({v for _, v in keys}) < 2:       # that it keeps one strength is said as it begins
                continue
            for t, v in _steps(keys):
                says = [f"v.{to}_{light} = v.{layer} == {i} ? {number(v)} : v.{to}_{light};" for to, layer in (("light", "under"), ("over", "act")) if to == "over" or clip.loop == "loop"]
                timeline.setdefault(f"{t:g}" if t else "0.0", []).extend(says)
        streams = {}
        for start, end, name, locator in clip.effects:
            for k, emitter in enumerate(mod.effects[name].emitters):
                if emitter.paths or emitter.spots:     # no animation can hold a line or a row of marks, so those come from the server
                    continue
                at = min(start + emitter.start, clip.length)
                streams.setdefault(f"{at:g}" if at else "0.0", []).append(
                    {"effect": f"{name}_{k}", "locator": locator, "pre_effect_script": " ".join([f"v.time = {number(max(0.05, end - at))};", *_goes(e, locator, False).values()])})
        if streams:
            out["particle_effects"] = dict(sorted(streams.items(), key=lambda kv: float(kv[0])))
        if timeline:
            out["timeline"] = dict(sorted(timeline.items(), key=lambda kv: float(kv[0])))
        return out
    return fields


def _keys(clip: ir.Clip, light: str) -> "list | None":
    """What a clip does with a light, or None when it leaves that to what plays below it."""
    return clip.faded() if light == ir.FADE else clip.lights.get(light)


def _under(prefix: str, clip: ir.Clip, loops: list, fields: dict) -> dict:
    """What takes away what the loop below an action does to the bones that the action moves: name -> animation, to play just before it. Both come in by the same weight, so together they go over from the
    one pose to the other. `override_previous_animation` takes it away at once: every action began with a jump to how the model was built, and nobody sees that in Java."""
    below = {bone: {channel for c in loops for channel in c.tracks.get(bone, ())} for bone in clip.tracks}
    gone = {b for b in below if any(min(min(v) for _, v in c.tracks[b]["scale"]) < 0.05 for c in loops if "scale" in c.tracks.get(b, ()))}      # nothing times something is nothing: that it must leave at once
    takes = {"rotation": ["-this"] * 3, "position": ["-this"] * 3, "scale": ["1 / math.max(this, 0.01)"] * 3}
    bones = {b: {k: takes[k] for k in takes if k in channels} for b, channels in below.items() if channels and b not in gone}
    same = {k: v for k, v in fields.items() if k in ("loop", "animation_length", "anim_time_update")}
    out = {}
    if bones:
        out[f"{prefix}.{clip.name}__under"] = {**same, "bones": bones}
    if gone:
        out[f"{prefix}.{clip.name}__bare"] = {**same, "override_previous_animation": True, "bones": {b: {"scale": 1} for b in sorted(gone)}}
    return out


def _goes(e: ir.Entity, at: str, rises: bool) -> dict:
    """Which way an emitter goes, when that is not ahead."""
    way = (0, 1, 0) if rises else next((b.looks[at] for b in e.model.bones if at in b.looks), None)
    return {"pre_effect_script": " ".join(f"v.f{k} = {number(v)};" for k, v in zip("xyz", way))} if way else {}


def _played(mod: Mod, name: str) -> list:
    """Which particles of an effect an animation plays: all but lines and marks ahead of it."""
    return [i for i, e in enumerate(mod.effects[name].emitters) if not e.paths and not e.spots]


def _steps(keys):
    """A light as small steps: Bedrock can only set it at fixed moments."""
    out = [keys[0]]
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        n = max(1, round(min((t1 - t0) / 0.05, abs(b - a) / 0.08)))
        out += [(round(t0 + (t1 - t0) * i / n, 4), a + (b - a) * i / n) for i in range(1, n + 1)]
    return out


def _before(machines: dict, clip: str, first: str) -> None:
    """Of the layer of actions: this plays just before that clip, in every state that has it."""
    for name, machine in machines.items():
        if name.endswith(".action"):
            for state in machine["states"].values():
                if clip in state.get("animations", ()):
                    state["animations"].insert(state["animations"].index(clip), first)


def _animations(mod: Mod, e: ir.Entity, prefix: str, lights):
    """The two layers: a controller for the looping clip under everything, and one for the action on top of it."""
    clips = list(e.model.clips.values())
    base, action, seq, pose = (f"q.property('{mod.id}:{p}')" for p in ("base", "action", "seq", "pose"))
    animations, machines, animate, sways = {c.name: f"{prefix}.{c.name}" for c in clips}, {}, [], ir.sway(e)

    def begins(i: int, c: "ir.Clip | None", over: bool) -> list:
        """What a layer says as it goes over to a clip, or to none: what Java asks of the clip that plays. The lights that an action leaves alone stay with the loop below it."""
        layer, name = ("act", "over") if over else ("under", "light")
        says = [f"v.{layer} = {i};"] + ["v.fresh = 1;"] * bool(lights)
        for n in lights:
            keys = _keys(c, n) if c else None
            if keys or not over:
                says.append(f"v.{name}_{n} = {number(keys[0][1]) if keys else 1};")
            if over:
                says.append(f"v.mine_{n} = {1 if keys else 0};")
        if e.look:
            says.append(f"v.look_{layer} = {c.look if c else 1:g};")
        if over and sways and sways["bones"]:
            says.append(f"v.sway = {int(not c or c.name not in sways['calm'])};")
        if over and sways and sways["aims"]:
            says.append(f"v.aims = {int(bool(c and c.aims))};")
        return [" ".join(says)]
    name = f"controller.animation.{mod.id}.{e.name}"
    loops = [(i, c) for i, c in enumerate(clips) if c.loop == "loop"]
    if loops:
        states = {"none": {"on_entry": begins(-1, None, False), "transitions": [{f"c{i}": f"{base} == {i} && {pose} < 0"} for i, _ in loops], "blend_transition": ir.BLEND}}
        for i, c in loops:
            states[f"c{i}"] = {"animations": [c.name], "on_entry": begins(i, c, False), "blend_transition": number(ir.leaving(e, c)),
                               "transitions": [{"none": f"{pose} >= 0 || {base} < 0"}]
                               + [{f"c{j}": f"{base} == {j}"} for j, _ in loops if j != i]}
        machines[f"{name}.base"] = {"initial_state": "none", "states": states}
        animations["base"] = f"{name}.base"
        animate.append("base")
    # Two equal states per clip: a restart (seq changes) blends straight into the other one. Frozen loops play here too.
    # How long a change takes belongs to the state that it leaves, so what comes in slowly goes by a second state in which nothing plays
    slow = {i: ir.entering(e, c) for i, c in enumerate(clips) if ir.entering(e, c) != ir.BLEND}
    states = {"none": {"on_entry": begins(-1, None, True), "transitions": [{"slow": " || ".join(f"{action} == {i}" for i in slow)}] * bool(slow) + [{f"c{i}a": f"{action} == {i}"} for i in range(len(clips)) if i not in slow],
                       "blend_transition": ir.BLEND}}
    if slow:
        states["slow"] = {"transitions": [{f"c{i}a": f"{action} == {i}"} for i in slow] + [{"none": "true"}], "blend_transition": number(max(slow.values()))}
    for i, c in enumerate(clips):
        for side, other in (("a", "b"), ("b", "a")):
            states[f"c{i}{side}"] = {
                "animations": [c.name], "on_entry": [f"v.seq = {seq};", *begins(i, c, True)], "blend_transition": number(ir.leaving(e, c)),
                "transitions": [{"none": f"{action} < 0" + (" || q.all_animations_finished" if c.loop == "once" else "")},
                                {f"c{i}{other}": f"{action} == {i} && {seq} != v.seq"}]
                + [{f"c{j}{other}": f"{action} == {j}"} for j in range(len(clips)) if j != i]}
    if clips:
        machines[f"{name}.action"] = {"initial_state": "none", "states": states}
        animations["action"] = f"{name}.action"
        animate.append("action")
    if e.look:
        animations["look"] = f"{prefix}.look"
        animate.append("look")
    if e.turns_freely():
        animations["turn"] = f"{prefix}.turn"
        animate.append("turn")
    if e.flinches():
        animations["jolt"] = f"{prefix}.jolt"
        animate.append({"jolt": "q.hurt_time > 0"})
    if ir.sway(e):
        animations["sway"] = f"{prefix}.sway"
        animate.append("sway")
    if e.lively:
        animations["lively"] = f"{prefix}.lively"
        animate.append("lively")
    for i, a in enumerate(e.attached):                 # goes on for as long as the state lasts
        if a.effect and not a.ground:                  # what looks for the ground comes from the server
            on = _vis_expr(mod.id, a.when) if a.when else "true"
            machines[f"{name}.has{i}"] = {"initial_state": "off", "states": {
                "off": {"transitions": [{"on": on}]},
                "on": {"particle_effects": [{"effect": f"{a.effect}_{k}_loop", "locator": a.at, **_goes(e, a.at, a.rises and mod.effects[a.effect].emitters[k].rises)} for k in _played(mod, a.effect)],
                       "transitions": [{"off": f"!({on})"}] if a.when else []}}}
            if not a.when:
                del machines[f"{name}.has{i}"]["states"]["on"]["transitions"]
            animations[f"has{i}"] = f"{name}.has{i}"
            animate.append(f"has{i}")
    # What fades may come into view while nothing of it should be seen, so that begins with nothing
    first = ["v.under = -1; v.act = -1; v.fresh = 0;"] * bool(lights or e.look)
    first += [f"v.light_{n} = {int(n != ir.FADE or not loops)}; v.over_{n} = 1; v.mine_{n} = 0; v.lit_{n} = v.light_{n};" for n in lights] + ([f"{looking.FIRST} v.look_under = 1; v.look_act = 1;"] if e.look else [])
    # A light goes to its new strength in a moment: a clip can only set it in steps, and the next clip begins somewhere else
    each = [f"v.fresh = math.max(0, v.fresh - q.delta_time * 3); t.soon = q.life_time < 0.2 ? 1 : math.min(1, q.delta_time * ({LIGHTS} - {LIGHTS - GENTLY} * v.fresh));"] * bool(lights)
    each += [f"v.lit_{n} = v.lit_{n} + ((v.mine_{n} ? v.over_{n} : v.light_{n}) - v.lit_{n}) * t.soon;" for n in lights]
    if e.look:
        each.append("v.look = v.act < 0 ? v.look_under : v.look_act;")
        each.append(looking.looking(e))
    if e.turns_freely():
        first.append(TURN_FIRST)
        each += turning(mod.id)
    if ir.sway(e):
        first.append(swaying.FIRST)
        each += swaying.swaying(e)
    if e.lively:
        first += enlivening.first(e)
        each += enlivening.living(e, mod.id)
    scripts = {**({"initialize": first} if first else {}), **({"pre_animation": each} if each else {}), "animate": animate}
    return animations, scripts, machines


def pack_version(root: Path, files: dict[str, bytes]) -> list[int]:
    """Bedrock only downloads a pack again when its version changes, so the last number goes up with every
    change of content. The lock file remembers it; keep that file in git."""
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode() + b"\0" + hashlib.sha256(files[name]).digest())
    content, lock = digest.hexdigest(), root / LOCK
    last = json.loads(lock.read_text()) if lock.exists() else {"content": "", "version": [1, 0, 0]}
    if last["content"] != content:
        major, minor, patch = last["version"]
        last = {"content": content, "version": [major, minor, patch + 1]}
        lock.write_bytes(json_bytes(last, compact=False))
    return last["version"]


def bedrock_files(mod: Mod) -> tuple[dict[str, bytes], list[int]]:
    files = pack_files(mod)
    version = pack_version(mod.root, files)
    ids = [str(uuid.uuid5(uuid.NAMESPACE_URL, f"mcforall:{mod.id}:{part}")) for part in ("pack", "resources")]
    files["manifest.json"] = json_bytes({
        "format_version": 2,
        "header": {"name": mod.name, "description": mod.about.description or f"{mod.name} for Bedrock players", "uuid": ids[0],
                   "version": version, "min_engine_version": [1, 21, 0]},
        "modules": [{"type": "resources", "uuid": ids[1], "version": version}],
    })
    return files, version
