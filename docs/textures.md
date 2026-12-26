# Textures of blocks

A block stands between blocks of the game, hundreds of times in a row. It looks right when it has the same kind of picture: 16 by 16 pixels, few colors, and small shapes drawn with light and shadow.

```python
from mcforall import block, item, mat, mod

# a block of the game in other colors, dot for dot
mod.block("frost_magma", mat.recolor("magma_block", "#3ab8ff", glow=0.5), like="magma_block", hardness=0.5, tool="pickaxe", light=3, recipe=item.recipe("MI", M="magma_block", I="blue_ice"))
mod.block("ruby_ore", mat.recolor("diamond_ore", "#e02a50"), like="diamond_ore", hardness=3, tool=("pickaxe", "iron"), wild=block.vein(size=5, count=4, height=(-60, 20)))
mod.block("toxic_magma", mat.recolor("magma_block", ["#26301f", "#8aff4a"]), like="magma_block", hardness=0.5, tool="pickaxe", recipe=item.recipe("MS", M="magma_block", S="slime_ball"))
mod.block("ash_grass", mat.recolor("grass_block", {"#546e34": "#8a8f98"}), like="grass_block", tool="shovel", recipe=item.recipe("GC", G="grass_block", C="charcoal"))

# stairs, slabs and fences of it as well
BLUE = mat.recolor("stone_bricks", "#5a7da8")
mod.block("blue_bricks", BLUE, like="stone_bricks", hardness=1.5, tool="pickaxe", recipe=item.recipe("BL", B="stone_bricks", L="lapis_lazuli"))

# one of your own, out of a material that is drawn the way the game does it
mod.block("rune_stone", mat.veins(mat.stone("#4a4d58"), "#7dffcf", size=8, width=1, glow=0.7), like="stone", hardness=2, tool="pickaxe", light=5, recipe=item.recipe("SA", S="stone", A="amethyst_shard"))
```

## Recolor first

`mat.recolor(block, color)` is the quickest way to a texture that looks right, for somebody at Mojang drew it. Every light and dark dot stays in its place, on every side of the block; shadows get cooler and lights warmer, as in the game.

- **One color** changes what is colored: the gems of an ore and not its stone, the glow of magma together with its rock. Of a grey block it is all of it.
- **A list** has one color for each part, `None` for what stays. `mcfa texture diamond_ore` shows a block, its parts and how large they are; `mcfa texture diamond_ore "#e02a50"` shows what becomes of it, also as a wall. `-` is a part that stays.
- **A dict** changes the part that looks most like the first color.
- `contrast=0.7` makes it calmer. `glow=0.5` lets the part with the most color give light in the dark.
- It is a material like the others, so it can go on one side (`{"up": mat.recolor(...), "*": ...}`), into `mat.ore(rock=...)`, below `mat.over`, on stairs or on a golem.
- What moves in the game, such as magma, stands still in yours. A block that is not whole, such as a flower, gives the picture that it is made of.
- **Publishing**: the drawing stays the work of Mojang, in new colors. For your own server that is no problem. Before you publish a mod with it, read the [usage guidelines of Minecraft](https://www.minecraft.net/en-us/usage-guidelines), or use a material below: those are your own.

## Materials that look like the game

| You want | Take |
|---|---|
| magma, runes, cracks with light in them, marble | `mat.veins(rock, hot)` |
| rock | `mat.stone(color)`; darker ones get more contrast by themselves |
| cobblestone, a wall, a road | `mat.cobble(color)`, with `moss=` |
| ore | `mat.ore(gem)`, or `mat.recolor("iron_ore", gem)` |
| bricks; large stone bricks | `mat.bricks(color, seam=...)`; `mat.bricks(color, 16, 8)` |
| a block of metal, gems or polished stone | `mat.panel(color)` |
| crystal, amethyst, ice | `mat.crystal(color)` |
| earth, sand, snow, gravel | `mat.soil(color)` |
| boards; a trunk; leaves | `mat.planks`; `mat.bark`; `mat.leaves(color, holes=0.3)` |
| lumps that shine, such as glowstone, or dots | `mat.spots(material, mat.glow(color), amount=0.45)` |

Another `seed=` gives another drawing of the same material.

## What makes a texture good

Measured over the 516 whole blocks of the game:

- **Few colors**: half of them have 8 or fewer, and nine out of ten at most 17. Hundreds of colors look blurred beside them.
- **No blobs**: the largest patch of one tone is less than a tenth of the picture in most blocks. One shape in one flat color on a plain ground is the mistake that shows most. A thing that glows has at least three tones: dark at its edge, its color, and a
  light middle, or light where lines meet.
- **Small shapes**: a lump of ore is 2 to 6 dots, a crack one or two wide, a stone 4 to 6. A shape as large as half a block repeats in a wall as wallpaper.
- **Light from the upper left**: light dots above and to the left of a shape, dark ones below and to the right.
- **Shadows change color**: a darker orange is redder, a darker green bluer. The same color with black in it looks dirty.
- **It goes on in the next block**: always look at a wall. A lump on the edge, or one dot that stands out, shows as a grid of dots over the whole wall.
- **The same amount of contrast** as its neighbors. Stone is calm, for there is much of it; an ore stands out, for you look for it.

A material of your own is a function, see [models](models.md). With `p.tile` it is painting a block, and `mat.recolor` or a drawing of 16 rows with `mat.picture(mat.stone(), [...], colors)` is often less work.

`mcfa look` draws a wall of nine beside blocks of the game that are like it, and says it when one flat patch takes up half of a side. Look at that picture and ask: would I notice that this one is not from the game?
