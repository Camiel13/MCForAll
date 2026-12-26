# Blocks

`mod.block` adds a block: ore, a wall, a lamp, a crop, a crate, a machine. It is an item too, so players put it down and mine it as any other, and recipes, drops, shops and structures know it by its name.

```python
from mcforall import Model, behavior as b, block, fx, item, mat, mod, sound

mod.item("sunstone", item.draw("...YY...", "..YWWY..", ".YWWYYO.", ".YWYYYO.", ".YYYYOO.", "..YYOO..", "...OO...", Y="#f6c445", W="#fff2b8", O="#c9822b"), lore="It remembers noon")

# ore: only an iron pickaxe or better gets something out of it
mod.block("sunstone_ore", mat.ore("#f6c445"), hardness=3, tool=("pickaxe", "iron"), drops=[b.drop("sunstone", (1, 3))],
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
mod.block("hot_stone", mat.veins("#3a2320", "#ff7a1e", glow=0.6), hardness=2, tool="pickaxe", slide=0.2,
          does=[block.on("stepped", damage=1, burn=2, sound=sound.whoosh(0.3)), block.on("every", every=4, effect=fx.burst(color="#ff7a2e", count=6))],
          recipe=item.recipe("SS", "SM", S="stone", M="magma_block"))
```

- **Materials for blocks**: `mat.stone`, `cobble`, `soil` (earth, sand, gravel, snow), `ore`, `planks`, `bark` for a trunk, `bricks` and `panel` (metal, gems, polished stone). Grass is `mat.over(mat.soil("#8a6040"), mat.soil("#6fa84a"))`.
  They have the 16 by 16 pixels and few colors of the game, and go on in the next block. What has no rows or edges lies turned here and there, so that a field shows no pattern; `mixed=False` stops that. Bedrock players see them all the same way around.
- **A block of the game in another color**: `mat.recolor("magma_block", "#3ab8ff")`. How to make textures that belong in the game: [textures of blocks](textures.md).
- **Look**: a color or a material for a whole block, `{"front": ..., "*": ...}` per side, `block.glass(...)`, `block.plant(picture)`, or a `Model` with its front to the north. What stops you follows
  the boxes of the model. With `turns=True` its front looks at who puts it down.
- **Mining**: `hardness` (stone is 1.5), `tool` and, with `("pickaxe", "iron")`, what that has to be made of. `drops` as of a creature; without it the block drops itself.
- **Light and power**: `light` 0 to 15 on the blocks around it, one for each look if you like; what is painted with `mat.glow` [shines by itself](light.md); `power` is redstone that it always gives.
- **In new land**: `block.vein` lies in the ground as ore, `block.patch` stands on it in groups. Only land that nobody has seen yet gets them.
- **Plants**: a list of looks with `grows=block.grows(minutes=10)`. Bone meal helps. In its last look it gives its `drops`, before that only itself.
- **Chests and machines**: `holds=27` opens as a chest, keeps its things and drops them when it breaks; hoppers work. `makes=[block.makes(...)]` turns what is in it into something else, and with two looks players see it at work. `holds="mill"` gives it a [screen of its own](menus.md), with bars, and `fuel=` makes it burn something.
- **When something happens**: `block.on("used" | "stepped" | "placed" | "broken" | "powered" | "unpowered" | "every" | "grown", ...)` with an effect, a sound, damage, a creature, a drop, a command, and `become=` for another
  block in its place. So a lamp is two blocks, and a door that cracks open in steps is as many as it has steps.

`mcfa look` draws every look, a wall of nine beside blocks of the game that are like it, and the item. In the game, `/mcfa give my_mod:lamp @s` gives one, `/setblock ~ ~ ~ my_mod:lamp` puts one down, and `/place feature my_mod:sunstone_ore` makes a vein.

A Java player needs the mod to join a server that has blocks of its own, as with every mod that adds blocks: one without it is told so and does not get in. Without blocks, a mod made with MCForAll stays something that players
may leave out. Bedrock players get everything through Geyser. What moves, is larger than 3 blocks or has parts that players click on is [scenery](world.md) instead, which everybody can see.

## Larger than one block, and blocks that go with their neighbors

A `Model` may be up to 3 blocks in each direction. The block that is put down goes from -8 to 8 in x and z and from 0 to 16 in y; what lies beyond takes the blocks around it too. All parts come and go together, and are one thing for
`does`, `drops`, `holds` and `light`: a door, a bed, an altar, a tall plant.

`block.joined(...)` has parts that are there or not, after what is beside it: a fence, a pipe, a table that becomes longer. `block.cornered(...)` goes around corners: stairs, a roof, a bench, a counter.

```python
from mcforall import Model, block, fx, item, mat, mod

OAK, DARK, MARBLE = mat.wood("#a9824c"), mat.wood("#5a3c22"), mat.stone("#e4e0d8")

# a door of one by two: two blocks that become each other, by hand and by redstone
def door(open_):
    m = Model("door")
    hinge = m.bone("hinge")
    if open_:
        hinge.box((3, 32, 16), OAK, center=(6.5, 16, 0)).box((1, 1, 3), "#d8b458", center=(4.5, 15, 5))
    else:
        hinge.box((16, 32, 3), OAK, center=(0, 16, -6.5)).box((3, 1, 1), "#d8b458", center=(-5, 15, -8.5))
    return m

look = dict(turns=True, like="oak_door", hardness=2, tool="axe")
mod.block("inn_door", door(False), recipe=item.recipe("PP", "PI", "PP", P="oak_planks", I="iron_ingot"), **look,
          does=[block.on("used", become="inn_door_open", sound="block.wooden_door.open"), block.on("powered", become="inn_door_open")])
mod.block("inn_door_open", door(True), title="Inn door", drops="inn_door", **look,
          does=[block.on("used", become="inn_door", sound="block.wooden_door.close"), block.on("unpowered", become="inn_door")])

# an altar of two by two: one thing, wherever somebody clicks
altar = Model("altar")
stone = altar.bone("stone")
stone.box((32, 4, 32), MARBLE, center=(8, 2, 8)).box((24, 8, 24), MARBLE, center=(8, 8, 8)).box((32, 3, 32), MARBLE, center=(8, 13.5, 8)).box((6, 1, 6), mat.glow("#7fe0ff"), center=(8, 15.5, 8))
mod.block("altar", altar, turns=True, hardness=3, tool="pickaxe", light=7, recipe=item.recipe("QGQ", "QQQ", Q="quartz_block", G="glowstone_dust"),
          does=block.on("used", heal=4, cooldown=20, effect=fx.burst(color="#7fe0ff", count=20), sound="block.beacon.activate"))

# a plant that ends two blocks high: it only grows on when there is room above it
def corn(*rows):
    return item.draw(*rows, G="#5d9a3a", D="#3f7228", Y="#f2cf4a")

low, tall = corn("", "", "", "...G....", ".G.G.G..", "..GGG...", "...GD...", "...G...."), corn("...G....", "..GGG...", ".G.G.G..", "...GYY..", ".GGGYY..", "...GD...", ".YYG....", ".YYGGG..")
mod.block("corn", [block.plant(low), block.plant([corn("...G....", "..GG.G..", "G..GG..G", ".GGG.GG.", "...GG...", "..GGD...", "...GD...", "...G...."), tall])],
          grows=block.grows(minutes=8), ground=["farmland", "#dirt"], like="wheat", hardness=0, wild=block.patch("plains", count=0.05))

# ready ones: stairs, a slab, a fence, a pipe
mod.block("marble", MARBLE, hardness=1.5, tool="pickaxe", recipe=item.recipe("QS", "SQ", Q="quartz", S="stone", count=4))
mod.block("marble_stairs", block.stairs(MARBLE), hardness=1.5, tool="pickaxe", recipe=item.recipe("M  ", "MM ", "MMM", M="marble", count=4))
mod.block("marble_slab", block.slab(MARBLE), hardness=1.5, tool="pickaxe", recipe=item.recipe("MMM", M="marble", count=6),
          does=block.on("used", item="marble_slab", use="consume", become="marble", sound="block.stone.place"))
mod.block("marble_fence", block.fence(MARBLE, rail=DARK), hardness=1.5, tool="pickaxe", recipe=item.recipe("MSM", "MSM", M="marble", S="stick", count=3))
mod.block("copper_pipe", block.pipe(mat.metal("#c8744c"), to=["hopper", "chest"]), hardness=1, tool="pickaxe", recipe=item.recipe("CCC", C="copper_ingot", count=6))

# one of your own: a table of any length, with a leg at each corner of the whole
def part(name, size, center, color):
    m = Model(name)
    m.bone(name).box(size, color, center=center)
    return m

mod.block("long_table", block.joined(part("top", (16, 3, 16), (0, 14.5, 0), OAK), corner=part("leg", (3, 13, 3), (-5.5, 6.5, -5.5), DARK)),
          hardness=2, tool="axe", like="oak_planks", recipe=item.recipe("PPP", "S S", P="oak_planks", S="stick"))
```

- **Joined**: `middle` is always there, `side` towards each neighbor that it joins, `edge` on each side without one, `corner` between two sides without one, `up` and `down` above and below. All are drawn to the north. `to=["chest", "#fences"]`
  says what else it joins, and `solid=True` every whole side.
- **Corners**: `block.cornered(straight, outer, inner)`, three models of one block with their front to the north.
- **Upside down**: `flips=True` hangs a block against a ceiling or the upper half of a wall, as stairs and slabs do by themselves.
- **High**: with `high=True` nobody jumps over it, as over a fence.
- A block that opens or changes becomes another of the same size, or of another size when there is room.
- A wide block always turns with who puts it down. A chest or machine that is larger than one block gets hoppers at the block that was put down.
- In a [structure](structures.md) you name only the first block; its other parts come along.
