# Enchantments

`mod.enchantment(name, fits)` makes an enchantment of your own. Players find it as those of the game: at the enchanting table, on books in chests and with librarians. It works for everybody on the server, also for who has no mod.

```python
from mcforall import fx, item, mod

mod.enchantment("frostbrand", "weapon", title={"en_us": "Frostbrand", "nl_nl": "Vorstbrand"}, levels=3, rarity="uncommon", without="fire_aspect",
                does=item.on("hit", inflict=("slowness", 4), damage=1, effect=fx.burst("flake", "#a8e8ff", 12)))

mod.enchantment("windstep", "boots", levels=2, changes={"speed": 0.08, "jump": 0.1})

mod.enchantment("thorned_hide", "chestplate", levels=2, rarity="rare", does=item.on("struck", damage=2, sound="enchant.thorns.hit"))

mod.enchantment("seeking", "bow", levels=2, does=item.on("landed", radius=3, inflict=("glowing", 5)))

mod.enchantment("heavy", ["chestplate", "leggings"], found="loot", curse=True, changes={"speed": -0.1})

SWORD = item.draw(".....ii", "....iwi", "...iwi.", "g.iwi..", ".giw...", ".hgg...", "h...g..", i="#6fb8d8", w="#e8fbff", g="#c89030", h="#6a4a30")
mod.item("ice_sword", SWORD, lasts=400, enchants="iron_sword", does=item.on("hit", damage=5))
mod.item("old_ice_sword", SWORD, lasts=400, enchants="iron_sword", enchanted={"frostbrand": 2, "unbreaking": 3}, does=item.on("hit", damage=5))
```

`/enchant @s my_mod:frostbrand 3` puts it on what you hold.

- **What it can be on**: `fits=` is a word such as `"weapon"`, `"bow"`, `"tool"`, `"boots"`, `"armor"` or `"anything"`, an item of the game or of your mod, a tag, or a list of those. `without=` names enchantments that cannot be on the same thing.
- **What it changes** goes with the level: the names of [status effects](status.md), such as `{"speed": 0.05}`, for who holds or wears the thing, also for creatures.
- **What it does** is a list of `item.on(...)` with `"hit"`, `"struck"`, `"held"`, `"worn"` or `"landed"`, for players. `damage`, `heal`, the levels of `inflict` and `chance` go with the level: `chance=0.1` is 30% at level 3.
- **Where players find it**: `found=` with `"table"`, `"loot"`, `"trades"` and `"mobs"`. `rarity=` says how often it comes and how much experience it asks. For a chest or a creature of your choice, put an item with `enchanted=` in `mod.loot`.

## On items of your own

- `enchants="iron_sword"` lets an item of yours take what an iron sword takes, at the table and in an anvil. The table only works on an item that is alone in its place: give it `lasts=`.
- `enchanted={"sharpness": 3}` puts enchantments on it from the start, of the game or your own.
- `glint=True` only makes it shine.
- The enchantments of the game do on your item what they do on theirs, as far as the item does the same: `unbreaking` on one that wears down, `sharpness` on every blow by hand. `power` is about the arrows of the bow of the game.

Bedrock players read the name and level of an enchantment of yours in the lines below the name of the item, and see it shine. It works for them as for everybody. Their enchanting table shows only enchantments that Bedrock knows.

After a change to an enchantment the server has to start again: the game reads them only then.
