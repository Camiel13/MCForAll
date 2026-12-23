# Blocks

`mod.block` adds a block: ore, a wall, a lamp, a crop, a crate, a machine. It is an item too, so players put it down and mine it as any other, and recipes, drops, shops and structures know it by its name.

```python
from mcforall import Model, behavior as b, block, fx, item, mat, mod, sound

mod.item("sunstone", item.draw("...YY...", "..YWWY..", ".YWWYYO.", ".YWYYYO.", ".YYYYOO.", "..YYOO..", "...OO...", Y="#f6c445", W="#fff2b8", O="#c9822b"), lore="It remembers noon")

# ore: only an iron pickaxe or better gets something out of it
mod.block("sunstone_ore", mat.spots(mat.stone("#7f7f7f"), "#f6c445", amount=0.25), hardness=3, tool=("pickaxe", "iron"), drops=[b.drop("sunstone", (1, 3))],
          wild=block.vein(size=6, count=5, height=(-60, 24)))

# a lamp that somebody turns on and off: two blocks that become each other
def lamp(glass):
    m = Model("lamp")
    frame = m.bone("frame")
    frame.box((8, 2, 8), "#3b3430", center=(0, 1, 0)).box((8, 1, 8), "#3b3430", center=(0, 11.5, 0)).box((4, 1, 4), "#3b3430", center=(0, 12.5, 0))
    frame.box((6, 9, 6), glass, center=(0, 6.5, 0))
    return m

mod.block("lamp", lamp("#8a7a55"), like="lantern", hardness=1, tool="pickaxe", recipe=item.recipe(" I ", "ISI", " I ", I="iron_nugget", S="sunstone"),
          does=[block.on("used", become="lamp_on", sound="minecraft:block.lever.click"), block.on("powered", become="lamp_on")])
mod.block("lamp_on", lamp(mat.glow("#ffd977")), title="Lamp", like="lantern", hardness=1, tool="pickaxe", light=15, drops="lamp",
          does=[block.on("used", become="lamp", sound="minecraft:block.lever.click"), block.on("unpowered", become="lamp")])

# a crop: a look for every stage, and what it gives when it is ripe
def bean(*rows):
    return block.plant(item.draw(*rows, G="#4f9a3a", D="#2f6b2a", R="#d6453c", L="#8fcf5a"))

mod.block("ember_bean", [bean("", "", "", "", "", "", "...G....", "...G.G.."), bean("", "", "", "...G....", ".G.G....", "..GG.G..", "...GG...", "...G...."),
                         bean("...L....", ".G.G.G..", "..GGG...", ".R.G.G..", "..GGG.R.", ".G.GG...", "..RGD...", "...D....")],
          grows=block.grows(minutes=10), drops=[b.drop("ember_bean", (1, 3)), b.drop("sunstone", chance=0.1)], ground=["farmland", "#dirt"], like="wheat", hardness=0,
          wild=block.patch(["#is_savanna", "plains"], count=0.05))

# a machine: it burns coal, and shows that it works
bricks = mat.bricks("#8a5f4c")
def kiln(fire):
    return {"front": mat.picture(bricks, ["DDDDDD", "D####D", "D####D", "D#F##D", "DFFF#D", "DFFFFD"], {"D": "#4a332a", "#": "#17110f", "F": fire}, pixel=2, at=(0.5, 0.68)), "*": bricks}
mod.block("kiln", [kiln("#3a2b25"), kiln(mat.glow("#ff9a35"))], turns=True, hardness=3, tool=("pickaxe", "wood"), holds=9, light=[0, 13], recipe=item.recipe("BBB", "B B", "BBB", B="brick"),
          makes=[block.makes("sunstone_glass", ("sand", 4), "sunstone", "coal", seconds=4)])

# glass that you can look through, and stone that does something to who walks there
mod.block("sunstone_glass", block.glass("#f6c445", frame="#c9822b"), like="glass", hardness=0.3, light=6)
mod.block("hot_stone", mat.spots(mat.stone("#4a3a36"), mat.glow("#ff5a1e"), amount=0.3), hardness=2, tool="pickaxe", slide=0.2,
          does=[block.on("stepped", damage=1, burn=2, sound=sound.whoosh(0.3)), block.on("every", every=4, effect=fx.burst(color="#ff7a2e", count=6))],
          recipe=item.recipe("SS", "SM", S="stone", M="magma_block"))
```

- **Look**: a color or a material for a whole block, `{"front": ..., "*": ...}` per side, `block.glass(...)`, `block.plant(picture)`, or a `Model` of at most one block with its front to the north. What stops you follows
  the boxes of the model. With `turns=True` its front looks at who puts it down.
- **Mining**: `hardness` (stone is 1.5), `tool` and, with `("pickaxe", "iron")`, what that has to be made of. `drops` as of a creature; without it the block drops itself.
- **Light and power**: `light` 0 to 15 on the blocks around it, one for each look if you like; what is painted with `mat.glow` [shines by itself](light.md); `power` is redstone that it always gives.
- **In new land**: `block.vein` lies in the ground as ore, `block.patch` stands on it in groups. Only land that nobody has seen yet gets them.
- **Plants**: a list of looks with `grows=block.grows(minutes=10)`. Bone meal helps. In its last look it gives its `drops`, before that only itself.
- **Chests and machines**: `holds=27` opens as a chest, keeps its things and drops them when it breaks; hoppers work. `makes=[block.makes(...)]` turns what is in it into something else, and with two looks players see it at work.
- **When something happens**: `block.on("used" | "stepped" | "placed" | "broken" | "powered" | "unpowered" | "every" | "grown", ...)` with an effect, a sound, damage, a creature, a drop, a command, and `become=` for another
  block in its place. So a lamp is two blocks, and a door that cracks open in steps is as many as it has steps.

`mcfa look` draws every look and the item. In the game, `/mcfa give my_mod:lamp @s` gives one, `/setblock ~ ~ ~ my_mod:lamp` puts one down, and `/place feature my_mod:sunstone_ore` makes a vein.

A Java player needs the mod to join a server that has blocks of its own, as with every mod that adds blocks: one without it is told so and does not get in. Without blocks, a mod made with MCForAll stays something that players
may leave out. Bedrock players get everything through Geyser. What moves, is larger than a block or has parts that players click on is [scenery](world.md) instead, which everybody can see.
