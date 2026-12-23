# Structures

`mod.structure` lets something made of blocks stand in new land: a ruin, a camp, a shrine, a dungeon with loot. You fill in a plan, and the game does the rest, as with its own villages: it
chooses a place, turns the plan to one of four sides and brings the ground to its feet. Everybody sees it, on Java and on Bedrock, with or without the mod.

```python
from mcforall import Model, behavior as b, item, mat, mod, structure

mod.item("rune", item.draw(".GGGGG..", "GSSSSSG.", "GSBSBSG.", "GSSBSSG.", "GSBSBSG.", "GSSBSSG.", "GSSSSSG.", ".GGGGG..", G="#4a4d55", S="#7d818c", B="#6fd8e8"), lore="Still warm")

watcher = Model("watcher")
stone = watcher.bone("stone")
stone.box((8, 14, 6), mat.stone("#7d818c"), center=(0, 7, 0))
stone.box((5, 2, 1), mat.glow("#6fd8e8"), center=(0, 11, -3.3))
mod.scenery("watcher", watcher, width=0.6, height=0.9, behavior=[b.on("used", item="rune", drop="diamond", use="consume")])

hut = structure.Plan()
hut.box((0, -2, 0), (8, -1, 8), "cobblestone")                                     # a foundation, for land that is not flat
hut.box((0, 0, 0), (8, 5, 8), "stone_bricks", inside="air")
hut.box((1, 0, 1), (7, 0, 7), "polished_andesite")
hut.set([(x, y, z) for x in (0, 8) for z in (0, 8) for y in range(1, 6)], "chiseled_stone_bricks")
hut.box((4, 1, 0), (4, 2, 0), "air").set((4, 3, 0), "stone_brick_slab[type=top]")   # the door looks north
hut.set([(2, 3, 0), (6, 3, 0), (0, 3, 4), (8, 3, 4)], "iron_bars")
hut.rows((0, 6, 0), ["#########", *["#       #"] * 7, "#########"], **{"#": "stone_brick_slab"}).pillar((4, 6, 4), 4, "stone_bricks", radius=3, top=0)
hut.set((4, 4, 4), "lantern[hanging=true]")
hut.chest((4, 1, 7), [b.drop("rune", (1, 2)), b.drop("emerald", (2, 6), chance=0.7), b.drop("golden_apple", chance=0.2)])
hut.entity("watcher", (2.5, 1, 6.5)).entity("skeleton", (6.5, 1, 4.5))

ruin = structure.Plan().paste(hut).worn(seed=4, stone_bricks={"mossy_stone_bricks": 0.3, "cracked_stone_bricks": 0.2, "air": 0.15}, stone_brick_slab={"air": 0.5})

mod.structure("shrine", [hut, (ruin, 3)], wild=b.scatter(["plains", "#is_forest", "#is_taiga"], chunks=300))
```

- **Where**: x goes to the east, y up, z to the south, and the front looks north. The layer `y=0` takes the place of the ground, `y=1` stands on it. What you do not fill in stays as it is; `"air"` makes room.
- **Shapes**: `set`, `box` (with `inside=` for a room), `walls`, `ball`, `pillar` (also a cone), and `rows` to draw it with letters. Every call goes over the ones before.
- **Parts**: `paste(other, at, turn, mirror)` puts one plan in another: a wing twice, four towers. Stairs, doors and chests turn along.
- **Age**: `worn(...)` replaces a share of a block by others, always the same ones for the same `seed`.
- **Loot**: `chest(at, [...])` with items of the game and your own. Each has its own chance, and every chest throws its own dice.
- **Who lives there**: `entity(name, at)`, of your mod or of the game. They stay.
- **How often**: `b.scatter(biomes, chunks=300)` is about one in so many chunks. With `place="cave"` it lies between the heights that you give, with `place="water"` on the bottom.
- Give a list of plans, `[hut, (ruin, 3)]`, and each place gets one of them; here a ruin comes three times as often.

`mcfa look` draws a plan from two sides, with a color for each block. In the game, `/place structure my_mod:shrine` puts one down, and `/locate structure my_mod:shrine` finds the nearest. As with structures of the
game, only new land gets them.
