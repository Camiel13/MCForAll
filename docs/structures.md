# Structures

`mod.structure` lets something made of blocks stand in new land: a ruin, a camp, a shrine, a dungeon with loot. You fill in a plan, and the game does the rest, as with its own villages: it
chooses a place, turns the plan to one of four sides and brings the ground to its feet. Everybody sees it, on Java and on Bedrock, with or without the mod.

```python
from mcforall import Model, behavior as b, fx, item, mat, mod, structure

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
hut.effect(fx.steam(), (4.5, 10, 4.5)).effect(fx.mist("#a8d8e8"), (4.5, 1, 4.5))    # out of the top of the roof, and over the floor

ruin = structure.Plan().paste(hut).worn(seed=4, stone_bricks={"mossy_stone_bricks": 0.3, "cracked_stone_bricks": 0.2, "air": 0.15}, stone_brick_slab={"air": 0.5})

mod.structure("shrine", [hut, (ruin, 3)], wild=b.scatter(["plains", "#is_forest", "#is_taiga"], chunks=300))
```

- **How large**: at most 112 blocks in each direction. Larger things are made of rooms, see below.
- **Where**: x goes to the east, y up, z to the south, and the front looks north. The layer `y=0` takes the place of the ground, `y=1` stands on it. What you do not fill in stays as it is; `"air"` makes room.
- **Shapes**: `set`, `box` (with `inside=` for a room), `walls`, `ball`, `pillar` (also a cone), and `rows` to draw it with letters. Every call goes over the ones before.
- **Parts**: `paste(other, at, turn, mirror)` puts one plan in another: a wing twice, four towers. Stairs, doors and chests turn along.
- **Age**: `worn(...)` replaces a share of a block by others, always the same ones for the same `seed`.
- **Loot**: `chest(at, [...])` with items of the game and your own. Each has its own chance, and every chest throws its own dice.
- **Who lives there**: `entity(name, at)`, of your mod or of the game. They stay.
- **What goes on there**: `effect(effect, at)` for smoke out of a chimney, mist over a pool or sparks above an anvil, for as long as the place exists. `on="ground"` lets it come out of the land there. `mcfa check` says it when one is
  inside a block or hangs in the air. Players without the mod see particles of the game.
- **How often**: `b.scatter(biomes, chunks=300)` is about one in so many chunks. With `place="cave"` it lies between the heights that you give, with `place="water"` on the bottom.
- Give a list of plans, `[hut, (ruin, 3)]`, and each place gets one of them; here a ruin comes three times as often.

`mcfa look` draws a plan from two sides, with a color for each block, and with its effects. Of one that goes into the ground it also draws what you see when you cut it through: a cellar, a pit, a pond. In the game, `/place structure my_mod:shrine` puts one down, and `/locate structure my_mod:shrine` finds the nearest. As with structures of the
game, only new land gets them.

**A plan at a moment of your own**: `/mcfa structure my_mod:shrine ~ ~-1 ~ 90` puts it down with its own `(0, 0, 0)` at that place, turned to the right, so what you drew there comes there: a house out of an item, a bridge that
folds out, a crater. For an item: `item.on("used", to="aim", run="mcfa structure my_mod:shrine ~ ~-1 ~")`. The game's own `/place template` counts from the lowest corner of what is in the plan, which changes when you add a block. It says so when layers of the plan are below or above the world, where nothing can stand.
One plan of a list has a number: `my_mod:shrine_2`. Rooms do not come along: that is what `/place structure` does.

## Rooms: dungeons and villages

With `rooms=` the game builds on at the doors of a plan, each time in another way: a dungeon of halls and chambers, or a village of streets and houses.

```python
from mcforall import behavior as b, mod, structure

def room(wide, high, deep, *doors):
    """A box of old bricks with air in it, and an opening of 3 by 3 for each door."""
    p = structure.Plan().box((0, 0, 0), (wide - 1, high - 1, deep - 1), "stone_bricks", inside="air").box((1, 0, 1), (wide - 2, 0, deep - 2), "polished_andesite")
    for (x, z), side, leads in doors:
        across = side in ("north", "south")
        p.box((x - across, 1, z - (not across)), (x + across, 3, z + (not across)), "air").door((x, 1, z), side, leads)
    return p.worn(seed=wide * deep, stone_bricks={"mossy_stone_bricks": 0.25, "cracked_stone_bricks": 0.2})

entrance = room(11, 7, 11, ((5, 0), "north", "hall"), ((0, 5), "west", "hall"), ((10, 5), "east", "hall")).set([(2, 1, 2), (8, 1, 2), (2, 1, 8), (8, 1, 8)], "lantern")
corridor = room(5, 5, 9, ((2, 0), "north", "chamber"), ((2, 8), "south", "chamber")).set((2, 1, 4), "gravel")
bend = room(7, 5, 7, ((3, 6), "south", "chamber"), ((6, 3), "east", "chamber")).set((1, 1, 1), "cobweb")
crypt = room(9, 6, 9, ((4, 8), "south", "hall"), ((4, 0), "north", "hall")).chest((1, 1, 4), [b.drop("emerald", (1, 4)), b.drop("golden_apple", chance=0.2)], facing="east").entity("skeleton", (4.5, 1, 4.5))
library = room(9, 6, 9, ((4, 8), "south", "hall")).box((1, 1, 1), (7, 3, 1), "bookshelf")
rubble = structure.Plan().ball((1, 2, 0), (2, 2, 1), "cobblestone").door((1, 1, 1), "south", block="cobblestone")

mod.structure("crypts", entrance, rooms={"hall": [(corridor, 3), bend], "chamber": [(crypt, 2), library]}, ends=rubble, deep=7, wild=b.scatter("#is_overworld", chunks=600, place="cave", height=(-30, 30)), ground="bury")

well = structure.Plan().box((0, 0, 0), (6, 0, 6), "dirt_path").box((2, 0, 2), (4, 1, 4), "cobblestone").set((3, 1, 3), "water").box((3, 0, 3), (3, 0, 3), "water")
for at, side in (((3, 0, 0), "north"), ((6, 0, 3), "east"), ((3, 0, 6), "south"), ((0, 0, 3), "west")):
    well.door(at, side, "street", block="dirt_path")
street = structure.Plan().box((0, 0, 0), (2, 0, 15), "dirt_path").on_land()
street.door((1, 0, 15), "south", "street", block="dirt_path").door((1, 0, 0), "north", "street", block="dirt_path")
for z in (3, 11):
    street.door((0, 0, z), "west", "house", "yard", "dirt_path").door((2, 0, z), "east", "house", "yard", "dirt_path")
house = structure.Plan().box((0, -1, 0), (6, 0, 6), "cobblestone").box((0, 0, 0), (6, 5, 6), "oak_planks", inside="air").box((3, 1, 0), (3, 2, 0), "air").set([(1, 2, 0), (5, 2, 0)], "glass")
for k in range(4):
    house.box((k, 5 + k, 0), (6 - k, 5 + k, 6), "spruce_planks")
house.door((3, 0, 0), "north", kind="yard", block="cobblestone").entity("villager", (3.5, 1, 3.5))
field = structure.Plan().box((0, 0, 0), (8, 0, 8), "farmland[moisture=7]").box((4, 0, 1), (4, 0, 8), "water").box((0, 1, 1), (3, 1, 8), "wheat[age=7]").box((5, 1, 1), (8, 1, 8), "carrots[age=7]").door((4, 0, 0), "north", kind="yard", block="dirt_path")

mod.structure("hamlet", well, rooms={"street": street, "house": [(house, 2), field]}, deep=5, wild=b.scatter(["plains", "#is_savanna"], chunks=500))
```

- **A door** is a place at the edge of a plan where another one can stand against it: `plan.door((4, 1, 0), "north", leads="hall")`. It looks north, and one of the plans of `rooms={"hall": [...]}` comes there, turned so that one of its own doors stands against
  this one. Make the opening yourself. A door without `leads=` is only a way in.
- **What fits**: two doors that look at each other, at the same height, with the same `kind=`. Doors can look `"up"` and `"down"` too, for a shaft with a ladder. Rooms never overlap; where nothing fits, one of `ends=` comes, or nothing.
- **How far**: `deep=` rooms after each other, 1 to 20, and all of it within 116 blocks of the first plan. `[(crypt, 2), library]` makes the crypt come twice as often.
- **A street** is a flat plan with `on_land()`: every column of it lies on the ground, and the houses at its doors stand on the ground there.
- **What happens inside**: `rule.on("enter", structure="crypts", say="It is cold here")` knows when somebody comes in, and `mod.music("dread", ..., structure="crypts")` gives it music. Loot and creatures are in the rooms.

The picture of `mcfa look` shows two that the game could make of it, from above and cut open at the height of the doors, and then the rooms. It also says which room can never come, and why. The game only decides how often each comes on average: no plan is certain
to be there once, so put what must be there in the first plan.
