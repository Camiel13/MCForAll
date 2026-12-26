# Screens

`mod.menu(name, ...)` makes a screen with places for items, buttons, pictures and bars: of a machine, a shop, a bag, a choice. `mod.block(..., holds="mill")` opens it at a click on the block, and `opens="shop"` does it in `item.on`, `block.on`, `rule.on`,
`behavior.on` and `behavior.choice`. In the game, `/mcfa menu my_mod:shop` opens it for you.

```python
from mcforall import block, item, mat, menu, mod, rule, sound

# the screen of a machine: what goes in, its fuel, how far it is, and what comes out
mod.menu("mill", menu.slot(2, 0), menu.bar(2, 1, "fuel", look="flame", way="up", color="#ff9a35"), menu.slot(2, 2, only=["coal", "#logs"]),
         menu.bar(4, 1, "work", look="arrow", wide=2, color="#f4f0e0", title="Grinding"), menu.slot(6, 0, wide=2, high=3, out=True), title="Mill")
bricks = mat.bricks("#8a8f96")
mod.block("mill", [bricks, mat.bricks("#a88f76")], holds="mill", fuel={"coal": 20, "#logs": 5}, hardness=2, tool="pickaxe",
          makes=[block.makes(("bone_meal", 6), "bone", seconds=3), block.makes(("string", 4), "white_wool", seconds=3)])

# a shop with buttons, that shows how many points somebody has
coin = item.draw(".OOOO.", "OYYYYO", "OYOOYO", "OYOOYO", "OYYYYO", ".OOOO.", O="#c98a1e", Y="#ffd75a")
mod.item("coin", coin, stack=64)
mod.menu("shop", menu.picture(0, 0, "coin", "{score.points} points", lore="Sell coins for points"),
         menu.button(2, 1, "coin", "Sell 5 coins", rule.on("clicked", add=("score.points", 5), sound="entity.experience_orb.pickup"), costs=("coin", 5)),
         menu.button(4, 1, "diamond", "A diamond: 10 points", rule.on("clicked", drop="diamond", add=("score.points", -10)), when="score.points>=10"),
         menu.picture(4, 1, "barrier", "A diamond: 10 points", lore="You have {score.points}"),
         menu.bar(1, 2, "score.points", most=50, wide=7, color="#4fc3f7", title="{score.points} of 50"),
         menu.button(8, 0, item.draw("R..R", ".RR.", ".RR.", "R..R", R="#c0392b"), "Close", closes=True), title="Shop", color="#3d3148")
mod.item("shop_bell", item.draw("..YY..", ".YYYY.", ".YYYY.", "YYYYYY", "..OO..", Y="#e8c14a", O="#8a6a1e"), does=item.on("used", opens="shop"), recipe=item.recipe("GGG", G="gold_nugget"))

# a bag: what is in it stays, for each player their own
mod.menu("bag", menu.slot(0, 0, wide=9, high=2), keeps=True)
mod.item("bag", item.draw(".BB.", "B..B", "BBBB", "BBBB", B="#8a5a34"), does=item.on("used", opens="bag"), recipe=item.recipe("SLS", "L L", "LLL", S="string", L="leather"))
```

A screen has 9 columns and 1 to 6 rows. Columns count from 0 at the left, rows from 0 at the top. What a player carries is always below it. `mcfa look` draws it, for Java and for Bedrock.

- **Places**: `menu.slot(2, 0)`, or a field with `wide=` and `high=`. `only=` says what can lie there, `out=True` is for what comes out. In a block they are the places of the block, also for hoppers. Without a block things are given back when the screen
  closes, or stay there for each player with `keeps=True`.
- **Buttons**: `menu.button(x, y, picture, title, rule.on("clicked", ...))` does all that a [rule](rules.md) can: give, take, count, bring somewhere, run a command, open another screen. `costs=` is taken first, and who has too little gets nothing.
- **Pictures**: `menu.picture` is to look at, with words for who points at it. A picture is an `item.draw(...)`, a model, a .png or the name of an item.
- **Bars**: `menu.bar` shows `"work"` or `"fuel"` of a machine, or a number such as `"score.mana"`. As a bar, an arrow or a flame, to any side, over as many places as you like, or with two pictures of your own.
- **What changes**: titles and lines may have numbers in them, and those are always as they are now. With `when=` a part is only there sometimes. Of parts at the same place, the first one that holds is there: so a button can be gray until it can be used.
- **Fuel**: `mod.block(..., fuel={"coal": 20, "#logs": 5})` says what a machine burns, and for how many seconds. Without fuel it cools down and loses what it had done.

All of it is drawn as the screens of the game are: a bar is a tube with a dark line around it, an arrow and a flame are those of a furnace in your color, and on Java a button stands out of the screen. For what you draw yourself: hard edges, light from
the upper left, at most ten colors, and things of 12 to 16 pixels in a place of 16. A `color=` that is dark and not too full, such as `#3d3148`, keeps items and words readable.

On Java the screen has a `color=`, or a picture of your own behind it with `art=`. **Bedrock players** get an ordinary chest, with the same things at the same places: buttons, bars and words work, and what is no place has the color of the screen.
What is behind it cannot be changed there, and a bar over several places has gaps. The same goes for Java players without the mod, who do not see pictures of the mod either.
