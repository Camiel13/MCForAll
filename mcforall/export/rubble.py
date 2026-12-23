"""Pieces of blocks for Bedrock, which has no block displays and draws every falling block whole and straight. The pack brings a cube that gets the texture, the size and
the turn of each piece through properties. The runtime reads the names of the blocks from `mcforall_rubble.json` in the pack; one that is not there looks like a block with the
same color on a map."""
from __future__ import annotations

from ..fx.parts import Rubble
from ..project import Mod
from .files import json_bytes
from .turning import TURN_FIRST, turning

ID, FILE = "mcforall:rubble", "mcforall_rubble.json"
LIFT = 8        # pixels that the entity is above the middle of the piece: the game takes the light from there, and a flat piece lies in that of the ground
COLORS = ("white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray", "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black")
SAME = ("stone", "dirt", "coarse_dirt", "cobblestone", "gravel", "sand", "red_sand", "clay", "obsidian", "crying_obsidian", "netherrack", "soul_sand", "soul_soil", "glowstone", "end_stone", "bookshelf",
        "ice", "blue_ice", "glass", "iron_block", "gold_block", "diamond_block", "emerald_block", "lapis_block", "redstone_block", "coal_block", "copper_block", "netherite_block",
        "coal_ore", "iron_ore", "gold_ore", "diamond_ore", "emerald_ore", "lapis_ore", "redstone_ore", "copper_ore", "raw_iron_block", "raw_gold_block", "raw_copper_block",
        "amethyst_block", "calcite", "tuff", "tuff_bricks", "polished_tuff", "blackstone", "polished_blackstone", "polished_blackstone_bricks", "gilded_blackstone", "smooth_basalt", "dripstone_block",
        "moss_block", "pale_moss_block", "mud", "packed_mud", "mud_bricks", "nether_wart_block", "warped_wart_block", "exposed_copper", "weathered_copper", "oxidized_copper", "cut_copper",
        "resin_block", "resin_bricks", "sponge", "purpur_block", "cherry_planks", "mangrove_planks", "pale_oak_planks")
OTHER = {
    "grass_block": "dirt", "podzol": "dirt_podzol_top", "mycelium": "mycelium_top", "rooted_dirt": "dirt", "mossy_cobblestone": "cobblestone_mossy", "snow_block": "snow", "packed_ice": "ice_packed",
    "granite": "stone_granite", "polished_granite": "stone_granite_smooth", "diorite": "stone_diorite", "polished_diorite": "stone_diorite_smooth", "andesite": "stone_andesite",
    "polished_andesite": "stone_andesite_smooth", "stone_bricks": "stonebrick", "mossy_stone_bricks": "stonebrick_mossy", "cracked_stone_bricks": "stonebrick_cracked", "bricks": "brick",
    "sandstone": "sandstone_normal", "smooth_sandstone": "sandstone_top", "red_sandstone": "red_sandstone_normal", "smooth_red_sandstone": "red_sandstone_top", "terracotta": "hardened_clay",
    "nether_bricks": "nether_brick", "red_nether_bricks": "red_nether_brick", "magma_block": "magma", "basalt": "basalt_side", "end_stone_bricks": "end_bricks", "prismarine": "prismarine_rough",
    "prismarine_bricks": "prismarine_bricks", "dark_prismarine": "prismarine_dark", "quartz_block": "quartz_block_top", "smooth_quartz": "quartz_block_bottom", "bone_block": "bone_block_side",
    "hay_block": "hay_block_side", "nether_quartz_ore": "quartz_ore",
    "oak_log": "log_oak", "spruce_log": "log_spruce", "birch_log": "log_birch", "jungle_log": "log_jungle", "acacia_log": "log_acacia", "dark_oak_log": "log_big_oak", "cherry_log": "cherry_log_side",
    "mangrove_log": "mangrove_log_side", "pale_oak_log": "pale_oak_log_side", "oak_planks": "planks_oak", "spruce_planks": "planks_spruce", "birch_planks": "planks_birch",
    "jungle_planks": "planks_jungle", "acacia_planks": "planks_acacia", "dark_oak_planks": "planks_big_oak",
    "deepslate": "deepslate/deepslate", "cobbled_deepslate": "deepslate/cobbled_deepslate", "polished_deepslate": "deepslate/polished_deepslate", "deepslate_bricks": "deepslate/deepslate_bricks",
    "deepslate_tiles": "deepslate/deepslate_tiles", "crimson_nylium": "netherrack", "warped_nylium": "netherrack",
}


def blocks() -> dict[str, str]:
    """Names of blocks on Java, with their texture on Bedrock."""
    out = {n: n for n in SAME} | OTHER
    for c in COLORS:
        here = "silver" if c == "light_gray" else c
        out |= {f"{c}_wool": f"wool_colored_{here}", f"{c}_concrete": f"concrete_{here}", f"{c}_terracotta": f"hardened_clay_stained_{here}", f"{c}_concrete_powder": f"concrete_powder_{here}",
                f"{c}_stained_glass": f"glass_{here}"}
    return out


def bedrock_rubble(mod: Mod) -> dict[str, bytes]:
    if not any(isinstance(p, Rubble) for e in mod.effects.values() for p in e.parts):
        return {}
    names = blocks()
    art = {t: f"t{i}" for i, t in enumerate(dict.fromkeys(names.values()))}
    q = "q.property('mcforall:{}')".format
    face = {"uv": [0, 0], "uv_size": [16, 16]}
    faces = {f: face for f in ("north", "south", "east", "west", "up", "down")}
    return {
        FILE: json_bytes({"blocks": [f"minecraft:{n}" for n in names]}),
        "entity/mcforall_rubble.entity.json": json_bytes({"format_version": "1.10.0", "minecraft:client_entity": {"description": {
            "identifier": ID, "materials": {"default": "entity_alphatest"}, "textures": {short: f"textures/blocks/{t}" for t, short in art.items()},
            "geometry": {"default": "geometry.mcforall.rubble"}, "render_controllers": ["controller.render.mcforall.rubble"],
            "animations": {"lie": "animation.mcforall.rubble.lie"}, "scripts": {"initialize": [TURN_FIRST], "pre_animation": turning("mcforall"), "animate": ["lie"]}}}}),
        "models/entity/mcforall_rubble.geo.json": json_bytes({"format_version": "1.12.0", "minecraft:geometry": [{
            "description": {"identifier": "geometry.mcforall.rubble", "texture_width": 16, "texture_height": 16, "visible_bounds_width": 4, "visible_bounds_height": 4, "visible_bounds_offset": [0, 0, 0]},
            "bones": [{"name": "piece", "pivot": [0, -LIFT, 0], "cubes": [{"origin": [-8, -8 - LIFT, -8], "size": [16, 16, 16], "uv": faces}]}]}]}),
        "animations/mcforall_rubble.animation.json": json_bytes({"format_version": "1.8.0", "animations": {"animation.mcforall.rubble.lie": {"loop": True, "bones": {"piece": {
            "rotation": [f"v.turn_{k}" for k in "xyz"], "scale": [q(f"size_{k}") for k in "xyz"]}}}}}),
        "render_controllers/mcforall_rubble.render_controllers.json": json_bytes({"format_version": "1.8.0", "render_controllers": {"controller.render.mcforall.rubble": {
            "arrays": {"textures": {"Array.blocks": [f"Texture.{art[t]}" for t in names.values()]}},
            "geometry": "Geometry.default", "materials": [{"*": "Material.default"}], "textures": [f"Array.blocks[{q('block')}]"]}}}),
    }
