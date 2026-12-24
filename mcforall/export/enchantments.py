"""Enchantments. The game reads them as data, so clients need nothing for them; what `does=` says is for the runtime."""
from ..model import ir
from ..project import FITS, Mod
from ..status import CHANGES
from .files import json_bytes
from .geometry import number
from .items import _since, item_id

# How often it comes beside the others, the least experience for level 1, and what it costs in an anvil, as the game has it for its own
RARITY = {"common": (10, 1, 1), "uncommon": (5, 5, 2), "rare": (2, 15, 4), "very_rare": (1, 25, 8)}
TAGS = {"table": ("in_enchanting_table", "non_treasure"), "loot": ("on_random_loot",), "trades": ("tradeable",), "mobs": ("on_mob_spawn_equipment",)}


def enchantment_id(mod: Mod, name: str) -> str:
    return name if ":" in name else f"{mod.id}:{name}" if name in mod.enchantments else f"minecraft:{name}"


def _own(mod: Mod, name: str) -> bool:
    return name.removeprefix(f"{mod.id}:") in mod.items


def _growing(value: float) -> dict:
    return {"type": "minecraft:linear", "base": number(value), "per_level_above_first": number(value)}


def enchantment_files(mod: Mod) -> dict[str, bytes]:
    from .java import params
    out, tags = {}, {}
    for e in mod.enchantments.values():
        weight, least, anvil = RARITY[e.rarity]
        me = f"{mod.id}:{e.name}"
        out[f"data/{mod.id}/tags/item/enchantable/{e.name}.json"] = json_bytes({"values": [FITS[n][0] if n in FITS else f"#{item_id(mod, n[1:])}" if n[0] == "#" else item_id(mod, n) for n in e.fits if not _own(mod, n)]})
        if e.without:
            tags[f"data/{mod.id}/tags/enchantment/exclusive_set/{e.name}.json"] = [enchantment_id(mod, n) for n in e.without]
        effects = [{"id": f"{mod.id}:enchantment.{e.name}.{a}", "attribute": f"minecraft:{'' if _since('1.21.3') else CHANGES[k][1] + '.'}{a}", "amount": _growing(v), "operation": CHANGES[k][2]}
                   for k, v in e.changes.items() for a in CHANGES[k][0]]
        out[f"data/{mod.id}/enchantment/{e.name}.json"] = json_bytes({
            "description": {"translate": f"enchantment.{mod.id}.{e.name}", "fallback": e.title["en_us"]}, "supported_items": f"#{mod.id}:enchantable/{e.name}", "weight": weight, "max_level": e.levels,
            "min_cost": {"base": least, "per_level_above_first": 10}, "max_cost": {"base": least + 50, "per_level_above_first": 10}, "anvil_cost": anvil, "slots": list(dict.fromkeys(FITS[n][1] if n in FITS else "any" for n in e.fits)),
            **({"exclusive_set": f"#{mod.id}:exclusive_set/{e.name}"} if e.without else {}), **({"effects": {"minecraft:attributes": effects}} if effects else {})})
        for place in e.found:
            for tag in TAGS[place]:
                tags.setdefault(f"data/minecraft/tags/enchantment/{tag}.json", []).append(me)
        if "table" not in e.found:
            tags.setdefault("data/minecraft/tags/enchantment/treasure.json", []).append(me)
        if e.curse:
            tags.setdefault("data/minecraft/tags/enchantment/curse.json", []).append(me)
    out |= {path: json_bytes({"values": sorted(values)}) for path, values in tags.items()}
    if any(e.does or any(_own(mod, n) for n in e.fits) for e in mod.enchantments.values()):
        out["mcforall/enchantments.json"] = json_bytes([{"id": f"{mod.id}:{e.name}", "items": [item_id(mod, n) for n in e.fits if _own(mod, n)], "does": [{**params(mod, b), "cost": b.params["cost"] or 0} for b in e.does]}
                                                        for e in mod.enchantments.values()], compact=True)
    return out


def enchanted(mod: Mod, it: ir.Item) -> dict:
    """What an item has from the start, as a component of it."""
    levels = {enchantment_id(mod, n): level for n, level in it.enchanted.items()}
    return levels if _since("1.21.5") else {"levels": levels}
