"""Java side: the models and definitions that the runtime mod reads."""
import re

import numpy as np

from ..behavior import FILLED, _asked
from ..fx.parts import Glow
from ..model import ir
from ..model.hull import body
from ..model.lively import brisk, glows, shapes
from ..model.pose import Surface
from ..model.solid import blocks
from ..paths import TOOL_VERSION, VERSIONS, fabric_api, fits
from ..project import Mod
from .effects import cues, java_effects, sound_id
from .enchantments import enchantment_files
from .files import covering, json_bytes, png_bytes
from .geometry import extent, glowing_bones, number, numbers
from .icon import mod_icon, picture
from .blocks import block_files, block_id
from .items import BASE, _since as since, item_files, item_id, lore_key, picture_files, stack
from .menus import menu_files
from .status import status_files
from .structures import loot, structure_files

CHANNEL = {"rotation": 0, "position": 1, "scale": 2}


def java_files(mod: Mod) -> dict[str, bytes]:
    files = java_effects(mod)
    assets = f"assets/{mod.id}"
    pictures: dict = {}                                # who looks the same as one before it shares its pictures: the game keeps every file in its memory
    for e in mod.entities.values():
        shared = {}
        for v in e.ways():
            own, glow = v.file(e.name), v.model.glow
            art = png_bytes(v.model.texture), None if glow is None else png_bytes(glow)
            if (looks := pictures.setdefault(art, own)) != own:
                shared[v.name] = looks
            else:
                files[f"{assets}/textures/entity/{own}.png"] = art[0]
                if glow is not None:
                    files[f"{assets}/textures/entity/{own}_glow.png"] = art[1]
                    files[f"{assets}/textures/entity/{own}_glow_plain.png"] = png_bytes(covering(glow, opacity=False))
            files[f"mcforall/models/{own}.json"] = json_bytes({"faces": faces(v.model)})
        files[f"mcforall/entities/{e.name}.json"] = json_bytes(definition(mod, e, shared))
        files |= picture_files(mod, e.name, picture(e))
    files |= item_files(mod) | structure_files(mod) | block_files(mod)
    if mod.all_rules:
        files["mcforall/rules.json"] = json_bytes([_rule(mod, b) for b in mod.all_rules])
    if mod.boards:
        files["mcforall/boards.json"] = json_bytes([params(mod, b) for b in mod.boards])
    for a in mod.advancements.values():
        files[f"data/{mod.id}/advancement/{a.name}.json"] = json_bytes(_advancement(mod, a))
    if counted := [_counted(mod, a) for a in mod.advancements.values() if a.when]:
        files["mcforall/advancements.json"] = json_bytes(counted)
    if mod.found:
        files["mcforall/loot.json"] = json_bytes([{"in": [_whole(t) for t in f.tables], "instead": number(min(1, sum(d.chance for d in f.drops))) if f.instead else 0, "table": loot(mod, f.drops, _of(f), f.instead)}
                                                  for f in mod.found])
    if mod.stalls:
        files["mcforall/trades.json"] = json_bytes([{"who": [_whole(w) for w in s.who], "level": s.level, "chance": number(s.chance), "offers": [params(mod, o) for o in s.offers]} for s in mod.stalls])
    files |= status_files(mod) | enchantment_files(mod) | menu_files(mod)
    if used := scores(mod):
        files["mcforall/scores.json"] = json_bytes(used)
    if icon := mod_icon(mod):
        files[f"{assets}/icon.png"] = icon
    words = {language: {f"entity.{mod.id}.{name}": text for name, text in names.items()} for language, names in titles(mod).items()}
    for name, it in mod.items.items():
        for language, text in it.title.items():
            words.setdefault(language, {})[f"{'block' if it.block else 'item'}.{mod.id}.{name}"] = text
    for name, s in mod.sounds.items():
        for language, text in s.subtitle.items():
            words.setdefault(language, {})[f"subtitles.{mod.id}.{name}"] = text
    for s in mod.statuses.values():
        for language, text in s.title.items():
            words.setdefault(language, {})[f"status.{mod.id}.{s.name}"] = text
    for it in mod.items.values():
        for i, line in enumerate(it.lore):
            for language, text in line.items() if isinstance(line, dict) else ():
                words.setdefault(language, {})[lore_key(mod, it, i)] = text
    for e in mod.enchantments.values():
        for language, text in e.title.items():
            words.setdefault(language, {})[f"enchantment.{mod.id}.{e.name}"] = text
    for m in mod.menus.values():
        for language, text in m.title.items():
            words.setdefault(language, {})[f"menu.{mod.id}.{m.name}"] = text
    for m in mod.pieces.values():
        for language, text in m.title.items():
            words.setdefault(language, {})[f"music.{mod.id}.{m.name}"] = text
    for a in mod.advancements.values():
        for what, text in (("title", a.title), ("text", a.text)):
            for language, line in text.items() if isinstance(text, dict) else ():
                words.setdefault(language, {})[f"advancement.{mod.id}.{a.name}.{what}"] = line
    for language, lines in sorted(words.items()):
        files[f"{assets}/lang/{language}.json"] = json_bytes(lines)
    return files


def titles(mod: Mod) -> dict[str, dict[str, str]]:
    """The names of the entities per language. English is always there."""
    out = {"en_us": {}}
    for e in mod.entities.values():
        for language, text in e.title.items():
            out.setdefault(language, {})[e.name] = text
    return dict(sorted(out.items()))


def mod_json(mod: Mod, side: str, nested) -> dict:
    """fabric.mod.json for the client or the server file, which only load on their own side, or with side "*" for a jar of both. When several mods bring the
    runtime, Fabric Loader loads the newest one once."""
    depends = {"mcforall": f">={TOOL_VERSION}", "minecraft": fits(VERSIONS["minecraft"], alone=side != "*"), "fabricloader": f">={VERSIONS['fabric_loader']}",
               "fabric-api": f">={fabric_api(VERSIONS['minecraft'])}"}
    a = mod.about
    contact = {name: link for name, link in (("homepage", a.homepage), ("sources", a.source), ("issues", a.issues)) if link}
    more = {"description": a.description, "authors": list(a.authors), "contact": contact, "license": a.license, "icon": f"assets/{mod.id}/icon.png" if mod_icon(mod) else None}
    return {"schemaVersion": 1, "id": mod.id, "version": mod.version, "name": mod.name, **{k: v for k, v in more.items() if v}, "environment": side,
            "depends": depends, "jars": [{"file": n} for n in sorted(nested)]}


LAST = ("mcforall:talk", "mcforall:trade")               # they take every click, so what asks for an item comes before them


def definition(mod: Mod, e: ir.Entity, shared: "dict[str, str] | None" = None) -> dict:
    """What the runtime needs to know about one entity. shared: of a variant that looks the same as another, the name of the files with the pictures of both."""
    look = e.look or ir.Look([])
    return {
        "format": 17,
        "id": f"{mod.id}:{e.name}",
        "width": number(e.width), "height": number(e.height),
        "alive": e.alive, "breaks": e.health is not None, "health": number(e.health or 20), "speed": number(e.speed),
        "seats": e.seats,
        "default_clip": e.default_clip,
        "moves": e.moves,
        "look": {"bones": look.bones, "yaw": look.yaw, "pitch": look.pitch, "quick": ir.looks(e)},
        "reach": reach(e), "span": span(e), **({"tucked": tucked(e)} if "narrow" in e.moves else {}),
        "glowing": glowing_bones(e.model),
        "flags": ir.flags(e),
        "visible_when": {b.name: b.visible_when for b in e.model.bones if b.visible_when},
        "rig": rig(mod, e),
        "behavior": [{"type": b.type, **params(mod, b), **(body(e, b) if b.type == "mcforall:body" else {})} for b in sorted(e.behavior, key=lambda b: b.type in LAST)],
        "parts": [{"name": p.name, "bone": p.bone, "center": numbers(p.center), "width": number(p.width), "height": number(p.height),
                   "damage": number(p.damage)} for p in e.parts],
        "on_death": f"{mod.id}:{e.on_death}" if e.on_death else None,
        "hurt_clips": _takes(e, e.hurt_clip), "death_clips": _takes(e, e.death_clip),
        "attached": [{"at": a.at, "effect": f"{mod.id}:{a.effect}" if a.effect else None, "when": a.when, "flicker": number(a.flicker), **({"ground": True} if a.ground else {}), **({"rises": True} if a.rises else {}),
                      **({"stirs": {n: number(v) for n, v in a.stirs.items()}} if a.stirs else {}),
                      "level": a.level or max([g.level for g in mod.effects[a.effect].of(Glow)], default=0) if a.effect else a.level} for a in e.attached],
        "light_every": e.model.detail.pick(6, 3, 2),
        "fogs": [{"fog": a.fog if ":" in a.fog else f"{mod.id}:{a.fog}", "radius": number(a.radius), "when": a.when} for a in e.fogs],
        "scenery": e.scenery, "solid": list(e.solid) if e.solid else None,
        "life": _life(mod, e),
        "variants": [{"name": v.name, "weight": number(v.weight), "glowing": glowing_bones(v.model) if v.model.glow is not None else [],
                      **({"looks": shared[v.name]} if v.name in (shared or {}) else {})} for v in e.ways()], "sizes": numbers(e.sizes),
        "flinch": number(e.flinches()), "heavy": number(ir.heavy(e)), "roams": ir.roams(e), "sway": _sway(e), "brisk": number(brisk(e)),
        "lively": [_lively(s) for s in shapes(e)],
        **({"replaces": f"minecraft:{e.replaces}"} if e.replaces else {}),
    }


def _lively(s: dict) -> dict:
    return {"bone": s["bone"], "axis": s["axis"], "turn": number(s["turn"]), "bob": numbers(s["bob"]), "wobble": numbers(s["wobble"]), "pulse": numbers(s["pulse"]), "glows": number(glows(s)), "lag": number(s["lag"]),
            "room": number(s["room"]), "stirs": {n: number(v) for n, v in s["stirs"].items()}, "when": s["when"], "lights": s["lights"]}


def _sway(e: ir.Entity) -> "dict | None":
    s = ir.sway(e)
    return s and {**{k: number(v) for k, v in s.items() if isinstance(v, (int, float))}, "bones": [[name, *numbers(more)] for name, *more in s["bones"]], "calm": s["calm"], **({"aims": s["aims"]} if s["aims"] else {})}


def _sound(mod: Mod, name: "str | None"):
    """A sound with how far it carries, or 0 for one of the game."""
    return None if name is None else [sound_id(mod, name), mod.sounds[name].distance if name in mod.sounds else 0]


def params(mod: Mod, b) -> dict:
    """The settings of a behavior, with every name whole."""
    out = dict(b.params)
    for key in b.sounds:
        out[key] = _sound(mod, out[key])
    for key in b.kinds:
        if out[key]:
            out[key] = kind(mod, out[key]) if isinstance(out[key], str) else [kind(mod, n) for n in out[key]]
    for key in b.items:
        if out[key]:
            out[key] = item_id(mod, out[key]) if isinstance(out[key], str) else [item_id(mod, n) for n in out[key]]
    if out.get("steps"):
        out["steps"] = [params(mod, s) for s in out["steps"]]
    if out.get("when"):
        out["when"] = condition(mod, out["when"])
    for key in ("add", "set"):
        if isinstance(out.get(key), dict):
            out[key] = {whole(mod, n): v for n, v in out[key].items()}
    for key in ("drop", "take"):
        if out.get(key):
            out[key] = [item_id(mod, out[key][0]), *out[key][1:]]
    if out.get("inflict"):
        out["inflict"] = [[status_id(mod, n), *more] for n, *more in out["inflict"]]
    if out.get("earn"):
        out["earn"] = advancement_id(mod, out["earn"])
    if b.type == "mcforall:mind":
        out["whole"] = {n: whole(mod, n) for n in out["numbers"]}
        out["named"], out["blocks"] = out["blocks"], [block_id(mod, n) for n in out["blocks"]]
    if out.get("opens"):
        out["opens"] = out["opens"] if ":" in out["opens"] else f"{mod.id}:{out['opens']}"
    if b.type == "mcforall:music":
        out["name"] = out["name"] if ":" in out["name"] else f"{mod.id}:{out['name']}"
    for key in ("say", "text", "title", "label"):
        if out.get(key):
            out[key] = _filled(mod, out[key])
    if out.get("pages"):
        out["pages"] = [{**p, "text": _filled(mod, p["text"])} for p in out["pages"]]
    for key in ("value", "most", "best"):
        if isinstance(out.get(key), str):
            out[key] = whole(mod, out[key])
    return out


def _filled(mod: Mod, text):
    """A text, or one per language, with the names of its numbers whole."""
    if isinstance(text, dict):
        return {k: _filled(mod, v) for k, v in text.items()}
    return re.sub(FILLED, lambda m: m[0].replace(m[1], whole(mod, m[1])), text)


def _whole(name: str) -> str:
    return name if ":" in name else f"minecraft:{name}"


def _of(f: ir.Found) -> str:
    """For the game a table is for something, which says what it may ask."""
    return {"entities": "entity", "blocks": "block"}.get(f.tables[0].rpartition(":")[2].partition("/")[0], "chest")


def status_id(mod: Mod, name: str) -> str:
    """A status effect of this mod, or one of the game."""
    short = name.removeprefix("minecraft:")
    return f"{mod.id}:{short}" if short in mod.statuses else name


def advancement_id(mod: Mod, name: str) -> str:
    return name if ":" in name else f"{mod.id}:{name}" if name in mod.advancements else f"minecraft:{name}"


def given(mod: Mod) -> set[str]:
    """The advancements that something in the mod gives with earn=, by their whole names."""
    return {advancement_id(mod, b.params["earn"]) for b in mod._deeds() if b.params.get("earn")}


def _advancement(mod: Mod, a: ir.Advancement) -> dict:
    """As the game writes them down. Nothing of the game gives it, only the runtime; but who opens a page has its first one, or there would be no page."""
    def text(what, given):
        return given if isinstance(given, str) else {"translate": f"advancement.{mod.id}.{a.name}.{what}", "fallback": given["en_us"]}
    free = a.parent is None and not a.when and f"{mod.id}:{a.name}" not in given(mod)
    names = ["there"] if free else [f"n{i:03}" for i in range(a.goal()[1])] if a.goal() else ["done"]
    background = f"minecraft:block/{a.background.removeprefix('minecraft:')}"
    shown = {"icon": _icon(mod, a.icon), "title": text("title", a.title), "description": text("text", a.text), "frame": a.frame, "hidden": a.hidden, "show_toast": not (a.quiet or free), "announce_to_chat": not (a.quiet or free)}
    if a.parent is None:
        shown["background"] = background if since("1.21.5") else f"minecraft:textures/{background.partition(':')[2]}.png"
    return {**({"parent": advancement_id(mod, a.parent)} if a.parent else {}), "display": shown,
            "criteria": {n: {"trigger": "minecraft:tick" if free else "minecraft:impossible"} for n in names}, "requirements": [[n] for n in names]}


def _icon(mod: Mod, name: str) -> dict:
    """An item, with the picture of one of ours or of a creature."""
    if name in mod.items:
        made = stack(mod, mod.items[name])["components"]
        return {"id": BASE, "components": {k: made[k] for k in ("minecraft:custom_data", "minecraft:item_model", "minecraft:enchantment_glint_override") if k in made}}
    if name in mod.entities:
        own = f"{mod.id}:{name}"
        return {"id": BASE, "components": {"minecraft:custom_data": {"mcforall_item": own}, **({"minecraft:item_model": own} if since("1.21.3") else {})}}
    return {"id": item_id(mod, name)}


def _counted(mod: Mod, a: ir.Advancement) -> dict:
    goal = a.goal()
    return {"id": f"{mod.id}:{a.name}", "when": "&".join(whole(mod, p) for p in a.when.split("&")), "counts": goal and whole(mod, goal[0])}


def _rule(mod: Mod, b) -> dict:
    out = params(mod, b)
    if out["event"] in ("broken", "placed"):
        out["of"] = [n if n[0] == "#" else block_id(mod, n) for n in out["of"]]
    if out["to"] not in ("self", "team", "all"):
        out["to"] = condition(mod, out["to"])
    out["team"] = [t if t == "none" else f"{mod.id}.{t}" for t in out["team"]]
    if out["event"] == "earned":
        out["of"] = [advancement_id(mod, n) for n in out["of"]]
    out["structure"] = [structure_id(mod, n) for n in out["structure"]]
    return out


def structure_id(mod: Mod, name: str) -> str:
    return name if ":" in name else f"{mod.id}:{name}" if name in mod.structures else f"minecraft:{name}"


def condition(mod: Mod, when: "str | None") -> "str | None":
    """With the names of its numbers whole."""
    return when and "&".join(whole(mod, p) for p in when.split("&"))


def whole(mod: Mod, name: str) -> str:
    """A number of a player, a team or the world with the mod that it belongs to: "score.tasks>=3" becomes "score.my_mod.tasks>=3"."""
    return re.sub(r"^(-?(?:score|team|world))\.(?=[a-z0-9_]+(?:[<>=!]|$))", rf"\1.{mod.id}.", name)


def scores(mod: Mod) -> list[str]:
    """Every such number that something in the mod asks for or changes."""
    return sorted({whole(mod, n) for all_ in (*(x for b in mod._deeds() for x in _asked(b)), *(ir.asked(a.when)[1] for a in mod.advancements.values())) for n in all_})


def kind(mod: Mod, name: str) -> str:
    """A creature of this mod or of the game."""
    return name if ":" in name or name == "players" else f"{mod.id}:{name}" if name in mod.entities else f"minecraft:{name}"


def _life(mod: Mod, e: ir.Entity) -> dict:
    v, w = e.voice, e.wild
    return {
        "title": e.title["en_us"], "xp": e.xp, "states": ir.states(e),
        "attributes": {n: number(x) for n, x in e.attributes.items()}, "takes": {n: number(x) for n, x in e.takes.items()},
        "drops": [[item_id(mod, d.item), d.least, d.most, number(d.chance), d.looting] for d in e.drops],
        "voice": {**{k: _sound(mod, getattr(v, k)) for k in ("ambient", "hurt", "death", "step")}, "silent": list(v.silent), "every": round(v.every * 20),
                  "volume": number(v.volume), "pitch": number(v.pitch)} if v else None,
        "wild": {"biomes": w.biomes, "weight": w.weight, "least": w.least, "most": w.most, "monster": w.monster, "light": w.light, "water": w.water, "lava": w.lava, "low": w.low,
                 "high": w.high, "chunks": number(w.chunks), "cave": w.cave, "old": w.old} if w else None,
    }


def faces(m: ir.Model) -> list[list]:
    """What there is to draw, before posing. Per face: bone, what it is, the corners in model pixels against the clock (texture top left, bottom left, bottom right, top right), the
    normal, and the texture from left, top to right, bottom. What it is: 1 when its box has no thickness and the other side lies in the same place, 2 for a side of a closed box, of
    which only who is inside sees the back, 3 for the first side of the next such box, and else 0. See Faces.java."""
    s, (h, w), closed = Surface(m), m.texture.shape[:2], blocks(m)
    out, last = [], None
    for i in range(len(s.bone)):
        a, right, below = s.corners[i]
        u, v, tw, th = s.uv[i]
        box, last = last, (int(s.bone[i]), int(s.cube[i]))
        out.append([last[0], 1 if s.flat[i] else 0 if last not in closed else 2 if last == box else 3, *numbers([*a, *below, *(below + right - a), *right, *s.normals[i]]),
                    *(round(float(x), 6) for x in (u / w, v / h, (u + tw) / w, (v + th) / h))])
    return out


def reach(e: ir.Entity) -> float:
    """How many blocks the model sticks out of the hitbox in any clip."""
    _, far, low, high = extent(e.model, 9)
    return round(max(0.0, far - e.width / 2, high - e.height, -low), 2)


def span(e: ir.Entity, moves=("fly", "glide", "hover")) -> float:
    """How many blocks its wings stick out of the hitbox to one side while it is in the air."""
    clips = [e.model.clips[c] for c in dict.fromkeys(e.moves[k] for k in moves if k in e.moves) if c in e.model.clips]
    if not clips:
        return 0.0
    surface = Surface(e.model)
    side = max(float(np.abs(surface.path(c, np.linspace(0, c.length, 9))[..., 0]).max()) for c in clips) / 16
    return round(max(0.0, side - e.width / 2), 2)


def tucked(e: ir.Entity) -> float:
    """The same when it holds them in."""
    return span(e, ("narrow",))


def rig(mod: Mod, e: ir.Entity) -> dict:
    """Skeleton and clips as numbers: the runtime poses them on server and client."""
    m = e.model
    index = {b.name: i for i, b in enumerate(m.bones)}

    def flat(keys):
        return [number(v) for t, value in keys for v in (t, *value)]
    return {
        "bones": [[b.name, index[b.parent] if b.parent else -1, numbers(b.pivot), numbers(b.rotation), b.light] for b in m.bones],
        "locators": {n: [b.name, numbers(p), *([numbers(b.looks[n])] if n in b.looks else [])] for b in m.bones for n, p in b.locators.items()},
        "clips": [{
            "name": c.name, "length": number(c.length), "loop": c.loop, "speed": number(c.speed), "look": number(c.look), **({"blend": number(ir.leaving(e, c))} if ir.leaving(e, c) != ir.BLEND else {}),
            **({"enter": number(ir.entering(e, c))} if ir.entering(e, c) != ir.BLEND else {}),
            "tracks": [[index[bone], CHANNEL[channel], flat(keys)] for bone, tracks in c.tracks.items() for channel, keys in tracks.items()],
            "lights": {n: flat([(t, (v,)) for t, v in keys]) for n, keys in c.lights.items()},
            "marks": {n: number(t) for n, t in c.marks.items()}, "sounds": cues(mod, c.sounds),
            "effects": [[number(a), number(b), f"{mod.id}:{name}", locator] for a, b, name, locator in c.effects],
            **({"gate": [number(c.gate[0]), number(c.gate[1]), c.gate[2], c.gate[3]]} if c.gate else {}),
        } for c in m.clips.values()],
    }


def _takes(e, name: "str | None") -> list:
    """The clips that the game chooses from for one event, such as death, death_2 and death_3, and the ground that each was made for, in blocks."""
    names = [n for n in e.model.clips if n == name or re.fullmatch(rf"{name}_\d+", n)] if name else []
    return [{"clip": n, "ground": numbers(v / 16 for v in e.model.clips[n].ground or (0, 0, 0, 0))} for n in names]
