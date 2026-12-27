"""Structures as the game wants them: a file of blocks for each plan, and what says in which land it stands. The game does the rest, so this needs no Java."""
import gzip
import struct
import zlib

from ..errors import McfaError
from ..model import pieces
from ..project import Mod
from ..structure import _whole, state
from .files import json_bytes
from .items import _since, item_id, stack

FAR = 116                                                                # blocks from the middle of the first plan: the most that the game allows for what smooths its ground
WRITTEN = 3955                                                           # the version of 1.21.1: a newer game brings the file up to date by itself
STEP = {"land": "surface_structures", "water": "surface_structures", "cave": "underground_structures"}


def pools(s) -> dict[str, list]:
    """Name of each list that the game chooses from -> [(the name of its file, the plan, how often)]."""
    out = {s.name: [(s.name if len(s.plans) == 1 else f"{s.name}_{i + 1}", p, w) for i, (p, w) in enumerate(s.plans)]}
    out |= {f"{s.name}/{n}": [(f"{s.name}/{n}_{i + 1}", p, w) for i, (p, w) in enumerate(all_)] for n, all_ in s.rooms.items()}
    return out | ({f"{s.name}/_ends": [(f"{s.name}/_end_{i + 1}", p, w) for i, (p, w) in enumerate(s.ends)]} if s.ends else {})


def connectors(s, plan) -> dict:
    """Where the game puts two plans together: place -> (the door there, how far below it the door itself is). The game lets a room beside a street begin above the ground, by the height of its door.
    A street replaces the ground, so there the place is one higher than the door, and in every plan with that kind of door, for those have to fit each other too."""
    if not s.rooms:
        return {}
    all_ = [p for one in pools(s).values() for _, p, _ in one]
    up = {} if plan.land else {d.kind: max(0, 1 - at[1]) for p in all_ if p.land for at, d in p.doors.items()}
    return {(x, y + up.get(d.kind, 0), z): (d, up.get(d.kind, 0)) for (x, y, z), d in plan.doors.items()}


def structure_files(mod: Mod) -> dict[str, bytes]:
    files = {}
    for s in mod.structures.values():
        own, data = f"{mod.id}:{s.name}", f"data/{mod.id}"
        for pool, all_ in pools(s).items():
            for name, plan, _ in all_:
                files[f"{data}/structure/{name}.nbt"] = nbt(mod, plan, name, s)
                for i, c in enumerate(plan.chests[p] for p in sorted(plan.chests)):
                    files[f"{data}/loot_table/chests/{name}_{i + 1}.json"] = json_bytes(loot(mod, c.loot))
            often = min(10, 150 / max(w for _, _, w in all_))                # the game takes numbers up to 150
            files[f"{data}/worldgen/template_pool/{pool}.json"] = json_bytes({"fallback": f"{own}/_ends" if s.ends and pool != s.name and not pool.endswith("/_ends") else "minecraft:empty", "elements": [
                {"weight": max(1, round(w * often)), "element": {"element_type": "minecraft:single_pool_element", "location": f"{mod.id}:{n}", "processors": "minecraft:empty", "projection": "terrain_matching" if p.land else "rigid"}}
                for n, p, w in all_]})
        w, low = s.wild, min(min((p[1] for p in plan.blocks), default=0) for plan, _ in s.plans)
        biomes = f"{mod.id}:has_structure/{s.name}"
        files[f"{data}/tags/worldgen/biome/has_structure/{s.name}.json"] = json_bytes({"values": w.biomes if w else []})
        place = "cave" if w and w.cave else "water" if w and w.water else "land"
        height = {"start_height": {"type": "minecraft:uniform", "min_inclusive": {"absolute": w.low}, "max_inclusive": {"absolute": w.high}}} if place == "cave" else \
            {"start_height": {"absolute": low}, "project_start_to_heightmap": "OCEAN_FLOOR_WG" if place == "water" else "WORLD_SURFACE_WG"}
        files[f"{data}/worldgen/structure/{s.name}.json"] = json_bytes({
            "type": "minecraft:jigsaw", "biomes": f"#{biomes}", "step": STEP[place], "spawn_overrides": {}, "terrain_adaptation": s.ground, "start_pool": own, "size": s.deep if s.rooms else 1,
            "max_distance_from_center": FAR if s.rooms else 80, "use_expansion_hack": False, **height})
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


def whole(mod: Mod, plan) -> dict:
    """The blocks of a plan, with the other parts of those of this mod that are larger than one."""
    out = dict(plan.blocks)
    for p, block in plan.blocks.items():
        name, own = state(own_block(mod, block))
        b = mod.blocks.get(name.removeprefix(f"{mod.id}:"))
        if b is None or not b.large or own.get("part", "0") != "0":
            continue
        turn = pieces.SIDES.index(own.get("facing", "north")) if b.turns else 0
        look = b.looks[int(own.get("stage", 0))]
        for i, at in enumerate(pieces.cells(b.span)):
            if not pieces.cell(look, at, b.span).cube_count:
                continue
            x, y, z = at
            for _ in range(turn):
                x, z = -z, x
            q = (p[0] + x, p[1] + y, p[2] + z)
            if i and out.get(q, "minecraft:air") != "minecraft:air":
                raise McfaError(f"block {b.name!r} at {p} in a plan", f"{out[q]} stands at {q}, where a part of it has to be", "leave that place empty, or let it look another way with [facing=east]")
            out[q] = _whole(name, {**own, "part": str(i)})
    return out


def nbt(mod: Mod, plan, name: str, s=None) -> bytes:
    """The file of blocks, with its lowest corner at 0."""
    all_, doors = whole(mod, plan), connectors(s, plan) if s is not None else {}
    for (x, y, z), (door, up) in doors.items():
        if up and ((x, y, z) in plan.chests or (x, y, z) in plan.doors):
            raise McfaError(f"structure {s.name!r}, the door at {(x, y - up, z)}", "right above a door to a street there cannot be a chest or another door", "move one of them")
        all_.setdefault((x, y, z), "minecraft:structure_void")                                     # which leaves what is there
    low = [min(p[i] for p in all_) for i in range(3)]
    palette, blocks = {}, []
    chests = {p: i + 1 for i, p in enumerate(sorted(plan.chests))}
    for p in sorted(all_, key=lambda p: (p[1], p[2], p[0])):
        door = doors[p][0] if p in doors else None
        is_ = own_block(mod, all_[p]) if door is None else f"minecraft:jigsaw[orientation={door.facing}_{'north' if door.facing in ('up', 'down') else 'up'}]"
        entry = {"state": palette.setdefault(is_, len(palette)), "pos": [a - b for a, b in zip(p, low)]}
        if door:                                       # two of them come together when the target of the one is the name of the other
            entry["nbt"] = {"id": "minecraft:jigsaw", "name": f"{mod.id}:{door.kind}", "target": f"{mod.id}:{door.kind}", "pool": f"{mod.id}:{s.name}/{door.leads}" if door.leads else "minecraft:empty",
                            "final_state": own_block(mod, all_[p]), "joint": "aligned"}
        if p in chests:
            title = state(all_[p])[0]
            entry["nbt"] = {"id": "minecraft:shulker_box" if title.endswith("shulker_box") else title, "LootTable": f"{mod.id}:chests/{name}_{chests[p]}"}
        blocks.append(entry)
    entities = []
    for who, at, yaw in plan.entities:
        inside = [a - b for a, b in zip(at, low)]
        entities.append({"pos": [float(v) for v in inside], "blockPos": [int(v // 1) for v in inside],
                         "nbt": {"id": kind(mod, who), "Rotation": [Single((yaw + 180) % 360), Single(0)], "PersistenceRequired": Byte(1)}})
    states = [{"Name": n, **({"Properties": own} if own else {})} for n, own in map(state, palette)]
    return gzip.compress(b"\x0a\x00\x00" + _compound({"DataVersion": WRITTEN, "mcforall_corner": low, "size": [max(p[i] for p in all_) - low[i] + 1 for i in range(3)], "palette": states, "blocks": blocks, "entities": entities}), 9, mtime=0)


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
        out += struct.pack(">bH", t, len(name := k.encode())) + name + data
    return out + b"\x00"
