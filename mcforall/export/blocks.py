"""Blocks of a mod: what the game reads by itself (looks, drops, tags, where they lie in the ground), and one file each for the runtime, which registers them."""
from ..block import layer
from ..model import ir
from ..project import Mod
from .files import json_bytes, png_bytes
from .geometry import geometry_file, number
from .held import block as shape
from .held import sheet, shining
from .items import _since, item_id
from .structures import loot

FORMAT = 1
TOOLS = {"wood": None, "stone": "needs_stone_tool", "iron": "needs_iron_tool", "diamond": "needs_diamond_tool"}
SIDES = {"north": 0, "east": 90, "south": 180, "west": 270}
TICK = 68.27                                                             # seconds between two random ticks of a block, on average


def block_files(mod: Mod) -> dict[str, bytes]:
    files, tags = {}, {}
    for b in mod.blocks.values():
        assets, own, data = f"assets/{mod.id}", f"{mod.id}:{b.name}", f"data/{mod.id}"
        variants = {}
        for i, m in enumerate(b.looks):
            texture = f"{mod.id}:block/{b.file(i)}"
            files[f"{assets}/textures/block/{b.file(i)}.png"] = png_bytes(_padded(sheet(m)))
            made = _fitted(shape(m, texture, _since), m)
            files[f"{assets}/models/block/{b.file(i)}.json"] = json_bytes(made, compact=True)
            if "glow" in made["textures"]:
                files[f"{assets}/textures/block/{b.file(i)}_glow.png"] = png_bytes(_padded(shining(m)))
            for side, turn in SIDES.items() if b.turns else [(None, 0)]:
                key = ",".join(([f"facing={side}"] if side else []) + ([f"stage={i}"] if len(b.looks) > 1 else []))
                variants[key] = {"model": texture, **({"y": turn} if turn else {})}
        files[f"{assets}/blockstates/{b.name}.json"] = json_bytes({"variants": variants})
        files[f"mcforall/blocks/{b.name}.json"] = json_bytes(definition(mod, b), compact=True)
        files[f"{data}/loot_table/blocks/{b.name}.json"] = json_bytes(_drops(mod, b))
        if b.tool:
            tags.setdefault(f"mineable/{b.tool}", []).append(own)
        if TOOLS.get(b.level):
            tags.setdefault(TOOLS[b.level], []).append(own)
        if b.wild:
            files |= _wild(mod, b)
    for tag, names in tags.items():
        files[f"data/minecraft/tags/block/{tag}.json"] = json_bytes({"values": names})
    return files


def _side(n: int) -> int:
    return -(-n // 16) * 16


def _padded(art):
    """The game makes small copies of a texture for far away, so its sides are whole sixteens."""
    import numpy as np
    h, w = art.shape[:2]
    return np.pad(art, ((0, _side(h) - h), (0, _side(w) - w), (0, 0)))


def _fitted(made: dict, model: ir.Model) -> dict:
    h, w = model.texture.shape[:2]
    for e in made["elements"]:
        for f in e["faces"].values():
            u0, v0, u1, v1 = f["uv"]
            f["uv"] = [number(u0 * w / _side(w)), number(v0 * h / _side(h)), number(u1 * w / _side(w)), number(v1 * h / _side(h))]
    return made


def definition(mod: Mod, b: ir.Block) -> dict:
    from .java import params

    def deed(x):
        out = params(mod, x)
        if out["become"]:
            out["become"] = block_id(mod, out["become"])
        return out
    steps = len(b.looks) - 1
    return {"format": FORMAT, "id": f"{mod.id}:{b.name}", "hardness": number(b.hardness), "needs_tool": b.level is not None, "like": b.like, "light": b.light, "turns": b.turns, "solid": b.solid,
            "friction": number(0.6 + 0.38 * b.slide), "power": b.power, "stages": len(b.looks), "shapes": [[[number(v) for v in box] for box in s] for s in b.shapes], "full": all(b.full),
            "layer": _layer(b), "ground": _same([n if n[0] == "#" or ":" in n else block_id(mod, n) for n in b.ground]), "holds": b.holds, "makes": [params(mod, m) for m in b.makes],
            "grows": {"chance": number(round(min(1, TICK * steps / (b.grows.minutes * 60)), 5)), "light": b.grows.light, "bone_meal": b.grows.bone_meal} if b.grows else None,
            "files": [b.file(i) for i in range(len(b.looks))], "wild": {"biomes": b.wild.biomes, "patch": b.wild.patch} if b.wild else None, "does": [deed(x) for x in b.does]}


def _layer(b: ir.Block) -> str:
    """Before 26.1 the game has to be told that a block has holes, and the texture of what shines on it has them."""
    how = layer(b.looks)
    return "cutout" if how == "solid" and not _since("26.1") and any("glow" in shape(m, "", _since)["textures"] for m in b.looks) else how


def block_id(mod: Mod, name: str) -> str:
    return name if ":" in name else f"{mod.id}:{name}" if name in mod.blocks else f"minecraft:{name}"


# What 26.1 took out of the tag #dirt, which was earth with anything on it before that
EARTH = ["grass_block", "podzol", "mycelium", "moss_block", "pale_moss_block", "mud", "muddy_mangrove_roots"]


def _same(names) -> list[str]:
    """Names of blocks to stand on or in that mean the same in every version."""
    more = [f"minecraft:{n}" for n in EARTH] if "#minecraft:dirt" in names and _since("26.1") else []
    return [*names, *(n for n in more if n not in names)]


def _drops(mod: Mod, b: ir.Block) -> dict:
    itself = [ir.Drop(b.name)]
    if b.grows is None:
        return loot(mod, itself if b.drops is None else b.drops, "block")
    ripe, own, stage = loot(mod, itself if b.drops is None else b.drops, "block")["pools"], loot(mod, itself, "block")["pools"], str(len(b.looks) - 1)
    new, name = _since("26.3"), f"{mod.id}:{b.name}"

    def only(pool, yes):
        one = {"type": "minecraft:match_block", "blocks": name, "state": {"stage": stage}} if new else {"condition": "minecraft:block_state_property", "block": name, "properties": {"stage": stage}}
        if not yes:
            one = {"type": "minecraft:inverted", "term": one} if new else {"condition": "minecraft:inverted", "term": one}
        if new:
            return pool | {"condition": {"type": "minecraft:all_of", "terms": [one, pool["condition"]]} if "condition" in pool else one}
        return pool | {"conditions": [one, *pool.get("conditions", ())]}
    return {"type": "minecraft:block", "pools": [only(p, True) for p in ripe] + [only(p, False) for p in own]}


def _wild(mod: Mod, b: ir.Block) -> dict[str, bytes]:
    """The parts of the making of land that put it there. The runtime says in which biomes."""
    new, w, own = _since("26.3"), b.wild, f"{mod.id}:{b.name}"
    top = {"stage": str(len(b.looks) - 1)} if b.grows else {}
    if new:
        state = {"id": own, "properties": top} if top else own
    else:
        state = {"Name": own, **({"Properties": top} if top else {})}
    often = [{"type": "minecraft:count", "count": max(1, round(w.count))}] if w.count >= 1 else [{"type": "minecraft:rarity_filter", "chance": round(1 / w.count)}]
    if w.patch:
        of = {"to_place": state if new else {"type": "minecraft:simple_state_provider", "state": state}}
        made = {"type": "minecraft:simple_block", **(of if new else {"config": of})}

        def about(n):
            return {"type": "minecraft:uniform", "min_inclusive": -n, "max_inclusive": n}
        spread = {"type": "minecraft:offset", "x": about(7), "y": about(3), "z": about(7)} if new else {"type": "minecraft:random_offset", "xz_spread": about(7), "y_spread": about(3)}
        below = [{"type": "minecraft:matching_block_tag", "tag": n[1:], "offset": [0, -1, 0]} if n[0] == "#" else {"type": "minecraft:matching_blocks", "blocks": n, "offset": [0, -1, 0]} for n in _same(w.inside)]
        fits = {"type": "minecraft:all_of", "predicates": [{"type": "minecraft:matching_blocks", "blocks": "minecraft:air"}, {"type": "minecraft:any_of", "predicates": below}]}
        placed = [*often, {"type": "minecraft:in_square"}, {"type": "minecraft:heightmap", "heightmap": "WORLD_SURFACE_WG"}, {"type": "minecraft:biome"}, {"type": "minecraft:count", "count": w.size}, spread,
                  {"type": "minecraft:block_predicate_filter", "predicate": fits}]
    else:
        inside = []
        for n in w.inside:
            inside += ["#minecraft:stone_ore_replaceables", "#minecraft:deepslate_ore_replaceables", *(["#minecraft:height_specific_ore_replaceables"] if new else [])] if n == "minecraft:stone" else [n]
        rules = [{"predicate_type": "minecraft:tag_match", "tag": n[1:]} if n[0] == "#" else {"predicate_type": "minecraft:block_match", "block": n} for n in inside]
        of = {"discard_chance_on_air_exposure": 0.0, "size": w.size, "targets": [{"state": state, "target": r} for r in rules]}
        made = {"type": "minecraft:ore", **(of if new else {"config": of})}
        placed = [*often, {"type": "minecraft:in_square"}, {"type": "minecraft:height_range", "height": {"type": "minecraft:uniform", "min_inclusive": {"absolute": w.low}, "max_inclusive": {"absolute": w.high}}},
                  {"type": "minecraft:biome"}]
    data = f"data/{mod.id}/worldgen"
    return {f"{data}/{'feature' if new else 'configured_feature'}/{b.name}.json": json_bytes(made), f"{data}/placed_feature/{b.name}.json": json_bytes({"feature": own, "placement": placed})}


SOUNDS = (("wood", "wood"), ("planks", "wood"), ("log", "wood"), ("iron", "metal"), ("gold", "metal"), ("copper", "copper"), ("glass", "glass"), ("ice", "glass"), ("wool", "cloth"), ("sand", "sand"),
          ("gravel", "gravel"), ("dirt", "gravel"), ("grass", "grass"), ("leaves", "grass"), ("wheat", "grass"), ("snow", "snow"))


def bedrock_blocks(mod: Mod) -> dict[str, bytes]:
    """Shapes, textures and sounds for Bedrock. Every state of a block of Java is a block of its own there, which the runtime tells Geyser."""
    files, textures, sounds = {}, {}, {}
    for b in mod.blocks.values():
        for i, m in enumerate(b.looks):
            name = b.file(i)
            files[f"textures/blocks/{mod.id}/{name}.png"] = png_bytes(sheet(m))
            files[f"models/blocks/{mod.id}/{name}.geo.json"] = json_bytes(geometry_file(m, f"geometry.{mod.id}.block.{name}"), compact=True)
            textures[f"{mod.id}.block.{name}"] = {"textures": f"textures/blocks/{mod.id}/{name}"}
            for side in SIDES if b.turns else ("",):
                sounds[f"{mod.id}:{name}{'_' + side if side else ''}"] = {"sound": next((s for word, s in SOUNDS if word in b.like), "stone")}
    if textures:
        files["textures/terrain_texture.json"] = json_bytes({"resource_pack_name": mod.id, "texture_name": "atlas.terrain", "padding": 8, "num_mip_levels": 4, "texture_data": textures})
        files["blocks.json"] = json_bytes({"format_version": "1.21.40", **sounds})
    return files


__all__ = ["bedrock_blocks", "block_files", "block_id", "item_id"]
