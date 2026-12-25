"""Blocks of a mod: what the game reads by itself (looks, drops, tags, where they lie in the ground), and one file each for the runtime, which registers them."""
from dataclasses import dataclass
from itertools import product

from ..block import layer, shapes
from ..model import ir, pieces
from ..project import Mod
from .files import json_bytes, png_bytes
from .geometry import geometry_file, number
from .held import block as shape
from .held import sheet, shining
from .items import _since, item_id
from .structures import loot

FORMAT = 2
TOOLS = {"wood": None, "stone": "needs_stone_tool", "iron": "needs_iron_tool", "diamond": "needs_diamond_tool"}
SIDES = pieces.SIDES
TICK = 68.27                                                             # seconds between two random ticks of a block, on average


@dataclass
class Form:
    """One shape that a block can have. file: the name of its model; texture: that of its picture."""
    file: str
    texture: str
    model: ir.Model


def forms(b: ir.Block) -> tuple[list[Form], list[tuple[dict, int, int]]]:
    """Every shape of a block, and (the state that it is for, which shape, how many quarters to the right). In a state without a value for something it is for all of those. Several can be for one state of a block that joins others."""
    out, states = [], []
    if b.joins:
        for i, (when, m) in enumerate(b.joins.pieces):
            out.append(Form(f"{b.name}.{when}", b.name, m))
            for turn, side in enumerate(SIDES) if when in ("side", "edge", "corner") else [(0, when)]:
                states.append(({} if when == "always" else {when: "true"} if when in ("up", "down") else {side: "true" if when == "side" else "false"}
                               | ({pieces.SIDES[(turn + 1) % 4]: "false"} if when == "corner" else {}), i, turn))
        return out, states
    cells, sides = pieces.cells(b.span), list(enumerate(SIDES)) if b.turns else [(0, None)]
    for i, m in enumerate(b.looks):
        looks = [(b.file(i), m, {"stage": str(i)} if len(b.looks) > 1 else {}, 0)]
        if b.corners:
            looks = [(b.name, m, {"shape": "straight"}, 0), *((f"{b.name}.{n}", c, {"shape": f"{n}_{hand}"}, turn) for n, c in zip(("outer", "inner"), b.corners) for hand, turn in (("right", 0), ("left", 3)))]
        for file, model, state, more in looks:
            for half in ("bottom", "top") if b.flips else (None,):
                for part, at in enumerate(cells):
                    one = pieces.cell(model, at, b.span) if b.large else pieces.upside_down(model) if half == "top" else model
                    if not one.cube_count:
                        continue
                    name = file + (".top" if half == "top" else "") + (f".{part}" if part else "")
                    n = next((k for k, f in enumerate(out) if f.file == name), len(out))
                    if n == len(out):
                        out.append(Form(name, file, one))
                    states += [({**({"facing": side} if side else {}), **state, **({"half": half} if half else {}), **({"part": str(part)} if b.large else {})}, n, (turn + more) % 4) for turn, side in sides]
    return out, states


def block_files(mod: Mod) -> dict[str, bytes]:
    files, tags = {}, {}
    for b in mod.blocks.values():
        assets, own, data = f"assets/{mod.id}", f"{mod.id}:{b.name}", f"data/{mod.id}"
        all_, states = forms(b)
        for f in all_:
            made = fitted(shape(f.model, f"{mod.id}:block/{f.texture}", _since), f.model)
            files[f"{assets}/models/block/{f.file}.json"] = json_bytes(made, compact=True)
            files[f"{assets}/textures/block/{f.texture}.png"] = png_bytes(_padded(sheet(f.model)))
            if "glow" in made["textures"]:
                files[f"{assets}/textures/block/{f.texture}_glow.png"] = png_bytes(_padded(shining(f.model)))
        looks = [({k: when[k] for k in sorted(when)}, {"model": f"{mod.id}:block/{all_[i].file}", **({"y": turn * 90} if turn else {})}) for when, i, turn in states]
        if b.joins:
            made = {"multipart": [{**({"when": when} if when else {}), "apply": look} for when, look in looks]}
        else:                                              # a part that is not there in this look is never in the world, and draws nothing
            there = {",".join(f"{k}={v}" for k, v in when.items()): [look, *({**look, "y": 90 * k} for k in (1, 2, 3))] if b.mixed else look for when, look in looks}
            made = {"variants": there | {k: {"model": "minecraft:block/air"} for k in _gone(b) if k not in there}}
        files[f"{assets}/blockstates/{b.name}.json"] = json_bytes(made)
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


def _gone(b: ir.Block) -> list[str]:
    """The states of the parts that a large block does not have in one of its looks."""
    if not b.large:
        return []
    own = {"facing": SIDES if b.turns else (), "part": range(len(pieces.cells(b.span))), "stage": range(len(b.looks)) if len(b.looks) > 1 else ()}
    own = {k: v for k, v in own.items() if v}
    return [",".join(f"{k}={v}" for k, v in zip(own, values)) for values in product(*own.values())]


def _side(n: int) -> int:
    return -(-n // 16) * 16


def _padded(art):
    """The game makes small copies of a texture for far away, so its sides are whole sixteens."""
    import numpy as np
    h, w = art.shape[:2]
    return np.pad(art, ((0, _side(h) - h), (0, _side(w) - w), (0, 0)))


def fitted(made: dict, model: ir.Model) -> dict:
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
    steps, (all_, states) = len(b.looks) - 1, forms(b)
    solid = [shapes(f.model) for f in all_]
    return {"format": FORMAT, "id": f"{mod.id}:{b.name}", "hardness": number(b.hardness), "needs_tool": b.level is not None, "like": b.like, "light": b.light, "turns": b.turns, "solid": b.solid,
            "friction": number(0.6 + 0.38 * b.slide), "power": b.power, "stages": len(b.looks), "forms": [{"file": f.file, "texture": f.texture, "boxes": [[number(v) for v in box] for box in made]} for f, (made, _) in zip(all_, solid)],
            "states": [[when, i, turn] for when, i, turn in states], "full": not b.joins and all(whole for _, whole in solid), "flips": b.flips, "high": b.high, "corners": bool(b.corners),
            "cells": [list(c) for c in pieces.cells(b.span)], "joins": {"to": [n if n[0] == "#" or ":" in n else block_id(mod, n) for n in b.joins.to], "solid": b.joins.solid,
                                                                        "ends": any(n in ("up", "down") for n, _ in b.joins.pieces)} if b.joins else None,
            "layer": _layer(b), "ground": _same([n if n[0] == "#" or ":" in n else block_id(mod, n) for n in b.ground]), "holds": b.holds, "menu": b.menu and f"{mod.id}:{b.menu}", "fuel": [[item_id(mod, n), number(s)] for n, s in b.fuel.items()], "makes": [params(mod, m) for m in b.makes],
            "grows": {"chance": number(round(min(1, TICK * steps / (b.grows.minutes * 60)), 5)), "light": b.grows.light, "bone_meal": b.grows.bone_meal} if b.grows else None,
            "wild": {"biomes": b.wild.biomes, "patch": b.wild.patch} if b.wild else None, "does": [deed(x) for x in b.does]}


def _layer(b: ir.Block) -> str:
    """Before 26.1 the game has to be told that a block has holes, and the texture of what shines on it has them."""
    how = layer(b.models())
    return "cutout" if how == "solid" and not _since("26.1") and any("glow" in shape(m, "", _since)["textures"] for m in b.models()) else how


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
    of = loot(mod, itself if b.drops is None else b.drops, "block")
    if b.grows is None and not b.large:
        return of
    ripe, own, stage = of["pools"], loot(mod, itself, "block")["pools"], str(len(b.looks) - 1)
    new, name = _since("26.3"), f"{mod.id}:{b.name}"

    def only(pool, yes, state=None):
        state = state or {"stage": stage}
        one = {"type": "minecraft:match_block", "blocks": name, "state": state} if new else {"condition": "minecraft:block_state_property", "block": name, "properties": state}
        if not yes:
            one = {"type": "minecraft:inverted", "term": one} if new else {"condition": "minecraft:inverted", "term": one}
        if new:
            return pool | {"condition": {"type": "minecraft:all_of", "terms": [one, pool["condition"]]} if "condition" in pool else one}
        return pool | {"conditions": [one, *pool.get("conditions", ())]}
    pools = [only(p, True) for p in ripe] + [only(p, False) for p in own] if b.grows else ripe
    return {"type": "minecraft:block", "pools": [only(p, True, {"part": "0"}) for p in pools] if b.large else pools}      # whatever part goes, it falls out of one


def _wild(mod: Mod, b: ir.Block) -> dict[str, bytes]:
    """The parts of the making of land that put it there. The runtime says in which biomes."""
    new, w, own = _since("26.3"), b.wild, f"{mod.id}:{b.name}"
    top = {"stage": str(len(b.looks) - 1)} if b.grows else {}

    def written(**more):
        all_ = {**top, **more}
        return ({"id": own, "properties": all_} if all_ else own) if new else {"Name": own, **({"Properties": all_} if all_ else {})}
    state = written()
    often = [{"type": "minecraft:count", "count": max(1, round(w.count))}] if w.count >= 1 else [{"type": "minecraft:rarity_filter", "chance": round(1 / w.count)}]
    if w.patch:
        of = {"to_place": state if new else {"type": "minecraft:simple_state_provider", "state": state}}
        made = {"type": "minecraft:simple_block", **(of if new else {"config": of})}
        if b.large:                                        # a tall plant
            parts = [written(part=str(i)) for i, at in enumerate(pieces.cells(b.span)) if pieces.cell(b.looks[-1], at, b.span).cube_count]
            of = {"allowed_placement": {"type": "minecraft:matching_blocks", "blocks": "minecraft:air"}, "direction": "up", "prioritize_tip": False,
                  "layers": [{"height": 1, "provider": p if new else {"type": "minecraft:simple_state_provider", "state": p}} for p in parts]}
            made = {"type": "minecraft:block_column", **(of if new else {"config": of})}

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


def together(b: ir.Block) -> list[Form]:
    """How a block that joins others looks with every choice of neighbors: "fence.ns" with one to the north and one to the south. Bedrock takes one model for a block."""
    ends = [n for n in ("up", "down") if any(w in ("up", "down") for w, _ in b.joins.pieces)]
    out = []
    for there in product((False, True), repeat=4 + len(ends)):
        sides = [n for n, yes in zip((*SIDES, *ends), there) if yes]
        out.append(Form(f"{b.name}.{''.join(n[0] for n in sides) or '0'}", b.name, pieces.beside(b.joins, sides, "up" in sides, "down" in sides)))
    return out


def bedrock_blocks(mod: Mod) -> dict[str, bytes]:
    """Shapes, textures and sounds for Bedrock. Every state of a block of Java is a block of its own there, which the runtime tells Geyser."""
    files, textures, sounds = {}, {}, {}
    for b in mod.blocks.values():
        for f in together(b) if b.joins else forms(b)[0]:
            files[f"textures/blocks/{mod.id}/{f.texture}.png"] = png_bytes(sheet(f.model))
            files[f"models/blocks/{mod.id}/{f.file}.geo.json"] = json_bytes(geometry_file(f.model, f"geometry.{mod.id}.block.{f.file}"), compact=True)
            textures[f"{mod.id}.block.{f.texture}"] = {"textures": f"textures/blocks/{mod.id}/{f.texture}"}
            for side in SIDES if b.turns else ("",):
                sounds[f"{mod.id}:{f.file}{'_' + side if side else ''}"] = {"sound": next((s for word, s in SOUNDS if word in b.like), "stone")}
    if textures:
        files["textures/terrain_texture.json"] = json_bytes({"resource_pack_name": mod.id, "texture_name": "atlas.terrain", "padding": 8, "num_mip_levels": 4, "texture_data": textures})
        files["blocks.json"] = json_bytes({"format_version": "1.21.40", **sounds})
    return files


__all__ = ["bedrock_blocks", "block_files", "block_id", "item_id"]
