"""Items of a mod. In the world each is an item of the game that has no use of its own, with components that make it ours: every client knows the item, also Geyser."""
import json

from ..model import ir
from ..paths import VERSIONS
from ..project import Mod
from .files import json_bytes, png_bytes
from .geometry import number
from .held import shape, sheet, shining

BASE = "minecraft:poisonous_potato"      # nothing is made of it and no creature wants it; without its food components it does nothing
FORMAT = 3


def _since(version: str) -> bool:
    """Whether the game that we build for is this version or newer."""
    def order(v):
        return tuple(map(int, v.split(".")))
    return order(VERSIONS["minecraft"]) >= order(version)


def item_files(mod: Mod) -> dict[str, bytes]:
    files = {}
    for it in mod.items.values():
        files |= picture_files(mod, it.name, it.picture, it.tool) | shape_files(mod, it) | worn_files(mod, it)
        if it.press and it.press.looks and _since("1.21.4"):
            files |= drawn_files(mod, it, json.loads(files[f"assets/{mod.id}/items/{it.name}.json"])["model"])
        if it.block and mod.blocks[it.name].solid and (made := _whole_block(mod, mod.blocks[it.name])):         # in a hand and in a chest it is the block itself
            files[f"assets/{mod.id}/models/item/{it.name}.json"] = json_bytes(made, compact=True)
            del files[f"assets/{mod.id}/textures/item/{it.name}.png"]
        files[f"mcforall/items/{it.name}.json"] = json_bytes(definition(mod, it), compact=True)
    return files | recipe_files(mod)


def _whole_block(mod: Mod, b: ir.Block) -> "dict | None":
    """The model of a block as an item. None when this version of the game cannot show it: then it stays a picture."""
    from .blocks import fitted
    from .held import block
    if not b.large and not b.joins:
        return {"parent": f"{mod.id}:block/{b.file(0)}"}
    texture = f"{mod.id}:block/{b.file(0)}"
    made = shape(b.looks[0], texture, False, 6, False, _since) if b.large else block(b.looks[0], texture, _since)
    return made and fitted(made, b.looks[0])


def picture_files(mod: Mod, name: str, art, tool: bool = False) -> dict[str, bytes]:
    """The picture of an item for Java, by its name."""
    assets = f"assets/{mod.id}"
    return {f"{assets}/textures/item/{name}.png": png_bytes(art),
            f"{assets}/models/item/{name}.json": json_bytes({"parent": f"minecraft:item/{'handheld' if tool else 'generated'}", "textures": {"layer0": f"{mod.id}:item/{name}"}}),
            f"{assets}/items/{name}.json": json_bytes({"model": {"type": "minecraft:model", "model": f"{mod.id}:item/{name}"}})}


def shape_files(mod: Mod, it: ir.Item) -> dict[str, bytes]:
    """In a hand and on a head an item that was made of a model has its real shape; in a chest and on a wall it stays a picture, as the trident of the game."""
    on_head = it.wear is not None and it.wear.art is None
    if it.model is None or not it.held or not _since("1.21.4") and not on_head:
        return {}
    assets, real = f"assets/{mod.id}", f"{mod.id}:item/{it.name}_shape"
    made = shape(it.model, real, it.tool, it.held, on_head, _since)
    if made is None:
        return {}
    out = {f"{assets}/textures/item/{it.name}_shape.png": png_bytes(sheet(it.model))}
    if "glow" in made["textures"]:
        out[f"{assets}/textures/item/{it.name}_shape_glow.png"] = png_bytes(shining(it.model))
    if not _since("1.21.4"):                           # there an item has one model for everything
        return out | {f"{assets}/models/item/{it.name}.json": json_bytes(made, compact=True)}
    return out | {f"{assets}/models/item/{it.name}_shape.json": json_bytes(made, compact=True),
                  f"{assets}/items/{it.name}.json": json_bytes({"model": {
                      "type": "minecraft:select", "property": "minecraft:display_context",
                      "cases": [{"when": ["gui", "fixed"], "model": {"type": "minecraft:model", "model": f"{mod.id}:item/{it.name}"}}],
                      "fallback": {"type": "minecraft:model", "model": real}}})}


def drawn_files(mod: Mod, it: ir.Item, rest: dict) -> dict[str, bytes]:
    """Other pictures while its button is held, one after the other."""
    out, looks, models = {}, it.press.looks, []
    for i, art in enumerate(looks, 1):
        made = picture_files(mod, f"{it.name}_drawn_{i}", art, it.tool)
        out |= {p: d for p, d in made.items() if "/items/" not in p}
        models.append({"type": "minecraft:model", "model": f"{mod.id}:item/{it.name}_drawn_{i}"})
    steps = [{"threshold": number(it.press.full * i / len(looks)), "model": m} for i, m in enumerate(models) if i]
    drawn = {"type": "minecraft:range_dispatch", "property": "minecraft:use_duration", "scale": 0.05, "entries": steps, "fallback": models[0]} if steps else models[0]
    return out | {f"assets/{mod.id}/items/{it.name}.json": json_bytes({"model": {"type": "minecraft:condition", "property": "minecraft:using_item", "on_true": drawn, "on_false": rest}})}


def worn_files(mod: Mod, it: ir.Item) -> dict[str, bytes]:
    """The skin of what goes around a body."""
    if it.wear is None or it.wear.art is None or not _since("1.21.3"):
        return {}
    layer = "humanoid_leggings" if it.wear.slot == "legs" else "humanoid"
    layers = {layer: [{"texture": f"{mod.id}:{it.name}"}]}
    return {f"assets/{mod.id}/textures/entity/equipment/{layer}/{it.name}.png": png_bytes(it.wear.art),
            f"assets/{mod.id}/{'equipment' if _since('1.21.4') else 'models/equipment'}/{it.name}.json": json_bytes({"layers": layers})}


def item_id(mod: Mod, name: str) -> str:
    """An item of this mod or of the game. Tags and words such as "empty" stay as they are."""
    return name if ":" in name or name == "empty" else f"{mod.id}:{name}" if name in mod.items else f"minecraft:{name}"


def definition(mod: Mod, it: ir.Item) -> dict:
    from .java import params
    return {"format": FORMAT, "id": f"{mod.id}:{it.name}", "title": it.title["en_us"], "tool": it.tool, "stack": stack(mod, it), "lasts": it.lasts, "most": it.stack,
            "food": [it.food[0], number(it.food[1]), it.food[2]] if it.food else None, "does": [params(mod, b) for b in it.does], "drink": it.drink, "leaves": it.leaves and item_id(mod, it.leaves), "arrow": it.arrow, "enchants": it.enchants and item_id(mod, it.enchants),
            "wear": {"slot": it.wear.slot, "armor": number(it.wear.armor)} if it.wear else None,
            **({"press": {"pose": it.press.pose, "full": number(it.press.full), "guard": number(it.press.guard)}} if it.press else {})}


def lore_key(mod: Mod, it: ir.Item, line: int) -> str:
    """What a line below its name is called in the files with languages."""
    return f"{'block' if it.block else 'item'}.{mod.id}.{it.name}.lore.{line}"


def stack(mod: Mod, it: ir.Item) -> dict:
    """One of them, as the game writes it down in this version."""
    def text(**what):
        return what if _since("1.21.5") else json.dumps(what)
    own = f"{mod.id}:{it.name}"
    out = {"minecraft:custom_data": {"mcforall_item": own}, "minecraft:item_name": text(translate=f"{'block' if it.block else 'item'}.{mod.id}.{it.name}", fallback=it.title["en_us"]),
           "minecraft:max_stack_size": it.stack}
    if _since("1.21.3"):
        out["minecraft:item_model"] = own
        if wait := max((b.params["cooldown"] for b in it.does), default=0):      # a group of its own, or every item of ours would wait
            out["minecraft:use_cooldown"] = {"seconds": number(wait), "cooldown_group": own}
    if it.lore:
        out["minecraft:lore"] = [text(**({"text": line} if isinstance(line, str) else {"translate": lore_key(mod, it, i), "fallback": line["en_us"]}), color="gray", italic=False) for i, line in enumerate(it.lore)]
    if it.enchanted:
        from .enchantments import enchanted
        out["minecraft:enchantments"] = enchanted(mod, it)
    if (it.enchants or any(n.removeprefix(f"{mod.id}:") == it.name for e in mod.enchantments.values() for n in e.fits)) and _since("1.21.3"):
        out["minecraft:enchantable"] = {"value": 14}      # as iron
    if it.glint:
        out["minecraft:enchantment_glint_override"] = True
    if it.disc:
        from .music import disc
        out["minecraft:jukebox_playable"] = disc(mod, it.disc)
    if it.lasts:
        out |= {"minecraft:max_damage": it.lasts, "minecraft:damage": 0}
    if it.damage is not None or it.swings is not None:
        before = "" if _since("1.21.3") else "generic."
        blows = [{"type": f"minecraft:{before}{kind}", "id": f"minecraft:base_{kind}", "amount": number(amount), "operation": "add_value", "slot": "mainhand"}
                 for kind, amount in (("attack_damage", None if it.damage is None else it.damage - 1), ("attack_speed", None if it.swings is None else it.swings - 4))
                 if amount is not None]
    else:
        blows = []
    if it.wear:
        before = "" if _since("1.21.3") else "generic."
        blows += [{"type": f"minecraft:{before}{kind}", "id": f"{own}_{kind}", "amount": number(amount), "operation": how, "slot": it.wear.slot}
                  for kind, amount, how in (("armor", it.wear.armor, "add_value"), ("armor_toughness", it.wear.tough, "add_value"), ("knockback_resistance", it.wear.steady, "add_value"),
                                            ("movement_speed", it.wear.speed, "add_multiplied_base"), ("max_health", it.wear.health, "add_value")) if amount]
        if _since("1.21.3"):
            out["minecraft:equippable"] = {"slot": it.wear.slot, "damage_on_hurt": bool(it.lasts)} \
                | ({} if it.wear.art is None else {"asset_id" if _since("1.21.4") else "model": own})
    if blows:
        out["minecraft:attribute_modifiers"] = blows if _since("1.21.5") else {"modifiers": blows}
    if it.food:
        out["minecraft:food"] = {"nutrition": it.food[0], "saturation": number(it.food[1]), "can_always_eat": it.food[2]}
        if _since("1.21.3"):
            out["minecraft:consumable"] = {"animation": "drink", "sound": "minecraft:entity.generic.drink", "has_consume_particles": False} if it.drink else {}
    else:
        out["!minecraft:food"] = {}
        if _since("1.21.3"):
            if it.press:                               # what can be eaten in an hour has a button that can be held
                pose = {"horn": "toot_horn", "spear": "trident" if _since("1.21.11") else "spear"}.get(it.press.pose, it.press.pose)
                out["minecraft:consumable"] = {"consume_seconds": 3600, "animation": pose, "has_consume_particles": False}
            else:
                out["!minecraft:consumable"] = {}
    return {"id": BASE, "components": out}


COOKS = {"furnace": "smelting", "blast_furnace": "blasting", "smoker": "smoking", "campfire": "campfire_cooking"}


def recipe_files(mod: Mod) -> dict[str, bytes]:
    out = {}
    for name, gives, r in mod._made():
        for i, made in enumerate(recipes(mod, gives, r)):
            out[f"data/{mod.id}/recipe/{name}{f'_{r.at[i]}' if i else ''}.json"] = json_bytes(made)
    return out


def recipes(mod: Mod, gives: str, r) -> list[dict]:
    """One recipe as the game wants it. Cooking is one for each station."""
    def thing(name):
        name = item_id(mod, name)
        if name.partition(":")[0] == mod.id:           # to the game all of ours are the same item, so Fabric looks at the note in it
            return {"fabric:type": "fabric:custom_data", "base": thing(BASE), "nbt": {"mcforall_item": name}}
        return name if _since("1.21.3") else {"tag": name[1:]} if name[0] == "#" else {"item": name}
    whole = item_id(mod, gives)
    own = mod.items.get(whole.partition(":")[2]) if whole.startswith(f"{mod.id}:") else None
    out = stack(mod, own) if own else {"id": whole}
    if r.how == "cook":
        first = {"category": "food" if own and own.food else "misc", "ingredient": thing(r.what["0"]), "result": out, "experience": number(r.xp)}
        return [{"type": f"minecraft:{COOKS[at]}", **first, "cookingtime": ticks(r, at)} for at in r.at]
    out = {**out, "count": r.count}
    if r.how == "cut":
        return [{"type": "minecraft:stonecutting", "ingredient": thing(r.what["0"]), "result": out}]
    if r.how == "smith":
        base = mod.items.get(r.what["base"].removeprefix(f"{mod.id}:"))
        if base:                                       # the game keeps what the old one had, also what only the old one should have
            mine = out.get("components", {})
            out = {**out, "components": {**mine, **{f"!{k}": {} for k in stack(mod, base)["components"] if k[0] != "!" and k not in mine}}}
        return [{"type": "minecraft:smithing_transform", **{k: thing(n) for k, n in r.what.items()}, "result": out}]
    if not r.rows:
        return [{"type": "minecraft:crafting_shapeless", "category": "misc", "ingredients": [thing(n) for n in r.what.values()], "result": out}]
    return [{"type": "minecraft:crafting_shaped", "category": "misc", "pattern": r.rows, "key": {k: thing(n) for k, n in r.what.items()}, "result": out}]


def ticks(r, at: str) -> int:
    """How long the game has to be told: since 26.3 a blast furnace and a smoker are twice as fast by themselves."""
    return max(1, round(r.seconds * 20 * (3 if at == "campfire" else 1 if at == "furnace" or _since("26.3") else 0.5)))
