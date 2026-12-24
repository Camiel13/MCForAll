"""Structures as the game wants them: a file of blocks for each plan, and what says in which land it stands. The game does the rest, so this needs no Java."""
import gzip
import struct
import zlib

from ..project import Mod
from ..structure import state
from .files import json_bytes
from .items import _since, item_id, stack

WRITTEN = 3955                                                           # the version of 1.21.1: a newer game brings the file up to date by itself
STEP = {"land": "surface_structures", "water": "surface_structures", "cave": "underground_structures"}


def structure_files(mod: Mod) -> dict[str, bytes]:
    files = {}
    for s in mod.structures.values():
        own, data = f"{mod.id}:{s.name}", f"data/{mod.id}"
        names = [s.name if len(s.plans) == 1 else f"{s.name}_{i + 1}" for i in range(len(s.plans))]
        for name, (plan, _) in zip(names, s.plans):
            files[f"{data}/structure/{name}.nbt"] = nbt(mod, plan, name)
            for i, c in enumerate(plan.chests[p] for p in sorted(plan.chests)):
                files[f"{data}/loot_table/chests/{name}_{i + 1}.json"] = json_bytes(loot(mod, c.loot))
        pool = [{"weight": max(1, round(w * 10)), "element": {"element_type": "minecraft:single_pool_element", "location": f"{mod.id}:{n}", "processors": "minecraft:empty", "projection": "rigid"}}
                for n, (_, w) in zip(names, s.plans)]
        files[f"{data}/worldgen/template_pool/{s.name}.json"] = json_bytes({"fallback": "minecraft:empty", "elements": pool})
        w, low = s.wild, min(min((p[1] for p in plan.blocks), default=0) for plan, _ in s.plans)
        biomes = f"{mod.id}:has_structure/{s.name}"
        files[f"{data}/tags/worldgen/biome/has_structure/{s.name}.json"] = json_bytes({"values": w.biomes if w else []})
        place = "cave" if w and w.cave else "water" if w and w.water else "land"
        height = {"start_height": {"type": "minecraft:uniform", "min_inclusive": {"absolute": w.low}, "max_inclusive": {"absolute": w.high}}} if place == "cave" else \
            {"start_height": {"absolute": low}, "project_start_to_heightmap": "OCEAN_FLOOR_WG" if place == "water" else "WORLD_SURFACE_WG"}
        files[f"{data}/worldgen/structure/{s.name}.json"] = json_bytes({
            "type": "minecraft:jigsaw", "biomes": f"#{biomes}", "step": STEP[place], "spawn_overrides": {}, "terrain_adaptation": s.ground, "start_pool": own, "size": 1,
            "max_distance_from_center": 80, "use_expansion_hack": False, **height})
        if w:
            spacing = min(4096, max(2, round(w.chunks ** 0.5)))
            files[f"{data}/worldgen/structure_set/{s.name}.json"] = json_bytes({
                "structures": [{"structure": own, "weight": 1}],
                "placement": {"type": "minecraft:random_spread", "spacing": spacing, "separation": spacing // 2, "salt": zlib.crc32(own.encode()) & 0x7fffffff}})
    return files


def loot(mod: Mod, drops: list, of: str = "chest", one: bool = False) -> dict:
    """A loot table: each thing by itself, with its own chance and number. one: a single one of them, by their chances."""
    new, pools = _since("26.3"), []
    for d in drops:
        name, own = item_id(mod, d.item), mod.items.get(d.item.removeprefix(f"{mod.id}:"))
        what = stack(mod, own) if own and name.startswith(f"{mod.id}:") else {"id": name}
        count = {"count": {"type": "minecraft:uniform", "min": d.least, "max": d.most}}
        changes = [("minecraft:set_components", {"components": what["components"]})] if "components" in what else []
        changes += [("minecraft:set_count", count)] if (d.least, d.most) != (1, 1) else []
        if d.looting and of == "entity":
            changes.append(("minecraft:enchanted_count_increase", {"enchantment": "minecraft:looting", "count": {"type": "minecraft:uniform", "min": 0, "max": d.looting}}))
        entry = {"type": "minecraft:item", "name": what["id"]}
        if changes:
            entry |= {"modifier": [{"type": t, **c} for t, c in changes]} if new else {"functions": [{"function": t, **c} for t, c in changes]}
        pool = {"rolls": 1, "entries": [entry]}
        if one:
            pools = pools or [{"rolls": 1, "entries": []}]
            pools[0]["entries"].append({**entry, "weight": max(1, round(d.chance * 10000))})
            continue
        if d.chance < 1:
            chance = {"chance": round(d.chance, 4)}
            pool |= {"condition": {"type": "minecraft:random_chance", **chance}} if new else {"conditions": [{"condition": "minecraft:random_chance", **chance}]}
        pools.append(pool)
    return {"type": f"minecraft:{of}", "pools": pools}


def kind(mod: Mod, name: str) -> str:
    return name if ":" in name else f"{mod.id}:{name}" if name in mod.entities else f"minecraft:{name}"


def own_block(mod: Mod, block: str) -> str:
    """A block of this mod may go without its namespace."""
    name, rest = block.partition("[")[0], block.partition("[")[1:]
    short = name.removeprefix("minecraft:")
    return f"{mod.id}:{short}{''.join(rest)}" if name.startswith("minecraft:") and short in mod.blocks else block


def nbt(mod: Mod, plan, name: str) -> bytes:
    """The file of blocks, with its lowest corner at 0."""
    low, _ = plan._bounds()
    palette, blocks = {}, []
    chests = {p: i + 1 for i, p in enumerate(sorted(plan.chests))}
    for p in sorted(plan.blocks, key=lambda p: (p[1], p[2], p[0])):
        entry = {"state": palette.setdefault(own_block(mod, plan.blocks[p]), len(palette)), "pos": [a - b for a, b in zip(p, low)]}
        if p in chests:
            title = state(plan.blocks[p])[0]
            entry["nbt"] = {"id": "minecraft:shulker_box" if title.endswith("shulker_box") else title, "LootTable": f"{mod.id}:chests/{name}_{chests[p]}"}
        blocks.append(entry)
    entities = []
    for who, at, yaw in plan.entities:
        inside = [a - b for a, b in zip(at, low)]
        entities.append({"pos": [float(v) for v in inside], "blockPos": [int(v // 1) for v in inside],
                         "nbt": {"id": kind(mod, who), "Rotation": [Single((yaw + 180) % 360), Single(0)], "PersistenceRequired": Byte(1)}})
    states = [{"Name": n, **({"Properties": own} if own else {})} for n, own in map(state, palette)]
    return gzip.compress(b"\x0a\x00\x00" + _compound({"DataVersion": WRITTEN, "size": list(plan.size()), "palette": states, "blocks": blocks, "entities": entities}), 9, mtime=0)


class Byte(int):
    """A small number in a file of the game."""


class Single(float):
    """A number with half the digits, as the game wants for turns."""


def _tag(v) -> tuple[int, bytes]:
    if isinstance(v, Byte):
        return 1, struct.pack(">b", v)
    if isinstance(v, int):
        return 3, struct.pack(">i", v)
    if isinstance(v, Single):
        return 5, struct.pack(">f", v)
    if isinstance(v, float):
        return 6, struct.pack(">d", v)
    if isinstance(v, str):
        raw = v.encode()
        return 8, struct.pack(">H", len(raw)) + raw
    if isinstance(v, dict):
        return 10, _compound(v)
    parts = [_tag(x) for x in v]
    return 9, struct.pack(">bi", parts[0][0] if parts else 0, len(parts)) + b"".join(p for _, p in parts)


def _compound(d: dict) -> bytes:
    out = b""
    for k, v in d.items():
        t, data = _tag(v)
        out += struct.pack(">bH", t, len(k)) + k.encode() + data
    return out + b"\x00"
