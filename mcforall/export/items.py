"""Items of a mod. In the world each is an item of the game that has no use of its own, with components that make it ours: every client knows the item, also Geyser."""
import json

from ..model import ir
from ..paths import VERSIONS
from ..project import Mod
from .files import json_bytes, png_bytes
from .geometry import number

BASE = "minecraft:poisonous_potato"      # nothing is made of it and no creature wants it; without its food components it does nothing
FORMAT = 1


def _since(version: str) -> bool:
    """Whether the game that we build for is this version or newer."""
    def order(v):
        return tuple(map(int, v.split(".")))
    return order(VERSIONS["minecraft"]) >= order(version)


def item_files(mod: Mod) -> dict[str, bytes]:
    files = {}
    for it in mod.items.values():
        files |= picture_files(mod, it.name, it.picture, it.tool)
        files[f"mcforall/items/{it.name}.json"] = json_bytes(definition(mod, it), compact=True)
        if it.recipe:
            files[f"data/{mod.id}/recipe/{it.name}.json"] = json_bytes(recipe(mod, it))
    return files


def picture_files(mod: Mod, name: str, art, tool: bool = False) -> dict[str, bytes]:
    """The picture of an item for Java, by its name."""
    assets = f"assets/{mod.id}"
    return {f"{assets}/textures/item/{name}.png": png_bytes(art),
            f"{assets}/models/item/{name}.json": json_bytes({"parent": f"minecraft:item/{'handheld' if tool else 'generated'}", "textures": {"layer0": f"{mod.id}:item/{name}"}}),
            f"{assets}/items/{name}.json": json_bytes({"model": {"type": "minecraft:model", "model": f"{mod.id}:item/{name}"}})}


def item_id(mod: Mod, name: str) -> str:
    """An item of this mod or of the game. Tags and words such as "empty" stay as they are."""
    return name if ":" in name or name == "empty" else f"{mod.id}:{name}" if name in mod.items else f"minecraft:{name}"


def definition(mod: Mod, it: ir.Item) -> dict:
    from .java import params
    return {"format": FORMAT, "id": f"{mod.id}:{it.name}", "title": it.title["en_us"], "tool": it.tool, "stack": stack(mod, it), "lasts": it.lasts, "most": it.stack,
            "food": [it.food[0], number(it.food[1]), it.food[2]] if it.food else None, "does": [params(mod, b) for b in it.does]}


def stack(mod: Mod, it: ir.Item) -> dict:
    """One of them, as the game writes it down in this version."""
    def text(**what):
        return what if _since("1.21.5") else json.dumps(what)
    own = f"{mod.id}:{it.name}"
    out = {"minecraft:custom_data": {"mcforall_item": own}, "minecraft:item_name": text(translate=f"item.{mod.id}.{it.name}", fallback=it.title["en_us"]),
           "minecraft:max_stack_size": it.stack}
    if _since("1.21.3"):
        out["minecraft:item_model"] = own
        if wait := max((b.params["cooldown"] for b in it.does), default=0):      # a group of its own, or every item of ours would wait
            out["minecraft:use_cooldown"] = {"seconds": number(wait), "cooldown_group": own}
    if it.lore:
        out["minecraft:lore"] = [text(text=line, color="gray", italic=False) for line in it.lore]
    if it.glint:
        out["minecraft:enchantment_glint_override"] = True
    if it.lasts:
        out |= {"minecraft:max_damage": it.lasts, "minecraft:damage": 0}
    if it.damage is not None or it.swings is not None:
        before = "" if _since("1.21.3") else "generic."
        blows = [{"type": f"minecraft:{before}{kind}", "id": f"minecraft:base_{kind}", "amount": number(amount), "operation": "add_value", "slot": "mainhand"}
                 for kind, amount in (("attack_damage", None if it.damage is None else it.damage - 1), ("attack_speed", None if it.swings is None else it.swings - 4))
                 if amount is not None]
        out["minecraft:attribute_modifiers"] = blows if _since("1.21.5") else {"modifiers": blows}
    if it.food:
        out["minecraft:food"] = {"nutrition": it.food[0], "saturation": number(it.food[1]), "can_always_eat": it.food[2]}
        if _since("1.21.3"):
            out["minecraft:consumable"] = {}
    else:
        out["!minecraft:food"] = {}
        if _since("1.21.3"):
            out["!minecraft:consumable"] = {}
    return {"id": BASE, "components": out}


def recipe(mod: Mod, it: ir.Item) -> dict:
    def thing(name):
        return name if _since("1.21.3") else {"tag": name[1:]} if name[0] == "#" else {"item": name}
    r, out = it.recipe, {**stack(mod, it), "count": it.recipe.count}
    if not r.rows:
        return {"type": "minecraft:crafting_shapeless", "category": "misc", "ingredients": [thing(n) for n in r.what.values()], "result": out}
    return {"type": "minecraft:crafting_shaped", "category": "misc", "pattern": r.rows, "key": {k: thing(n) for k, n in r.what.items()}, "result": out}
