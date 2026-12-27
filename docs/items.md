# Items

`mod.item` makes something to carry or to wear: a wand, a weapon, a horn, a bomb, a snack, a key, a hat, armor. You give it a picture and a list of what it does. Bedrock players get the same, with the same
picture. `/mcfa give my_mod:ember_staff` gives one, and Java has them in the creative menu under Tools & Utilities. `/mcfa items` opens a chest with one of everything that your mods have, also for Bedrock players, who have none of it in their creative menu.
Commands of the game, such as `/give`, `/clear` and `/item replace`, do not know them and say "Unknown item": they are items of the game with a look of their own. Use `/mcfa give my_mod:ember_staff @p 1 weapon.mainhand`, with the slot if you like. To count or take
them, ask for what they carry: `/clear @p *[custom_data~{mcforall_item:"my_mod:ember_staff"}]`.

```python
from mcforall import Model, behavior as b, fx, item, mat, mod, shape, sound

bomb = Model("bomb")
ball = bomb.bone("ball", pivot=(0, 4, 0))
shape.round(ball, (8, 8, 8), mat.metal("#3a3d46"), center=(0, 4, 0))
ball.box((3, 1.2, 3), mat.metal("#8a6a3a"), center=(0, 8.4, 0))
mod.entity("lit_bomb", bomb, width=0.5, height=0.56, behavior=[b.body(life=6, shape="ball", hit_speed=2, on_hit=fx.explosion(size=1.6, strength=2))])
mod.item("bomb", item.draw(
    "....W...",
    "...W....",
    "..BBB...",
    ".KKKKK..",
    "KKLKKKK.",
    "KLKKKKK.",
    "KKKKKKK.",
    ".KKKKK..", K="#3f424d", L="#8b90a0", B="#9a7440", W="#d8c8a0"),
    stack=16, recipe=item.recipe("PS", "II", P="gunpowder", S="string", I="iron_ingot", count=4),
    does=[item.on("used", throw="lit_bomb", speed=18, sound="entity.snowball.throw", cooldown=0.5, cost=1)])

GOLD, staff = mat.metal("#d0a040"), Model("staff")
pole = staff.bone("pole", pivot=(0, 0, 0))
pole.beam((0, 0, 0), (0, 22, 0), (2, 2), mat.wood("#6b4526")).box((4, 1.4, 4), GOLD, center=(0, 20, 0))
for x, z in ((-2.6, 0), (2.6, 0), (0, -2.6), (0, 2.6)):
    pole.beam((x * 0.6, 21, z * 0.6), (x, 28, z), (1.2, 1.2), GOLD)
shape.round(pole, (4.4, 5.5, 4.4), mat.crystal("#ff6a20"), center=(0, 25.5, 0))
mod.item("ember_staff", staff, title={"en_us": "Ember staff", "nl_nl": "Gloeistaf"}, tool=True, glint=True, lasts=60, lore="Burns what you look at",
         recipe=item.recipe(" B", "S ", B="blaze_rod", S="stick"), does=[
             item.on("used", to="aim", ray=fx.burst("ember", "#ff9a40", 4, size=0.18, speed=0.6), effect=fx.burst("flame", "#ff7a20", 30, speed=5),
                     sound="entity.blaze.shoot", damage=6, burn=4, push=8, lift=5, cooldown=1.5)])
```

A **picture** is one of four things:

- shapes of `art`, put together: the [part below](#a-picture-that-fits-the-game). The best start for most items.
- `item.draw(...)`: rows of characters, each with a color. The light from the upper left, the dark outline and a little grain come by themselves; `light`, `edge` and `grain` change them. The picture has 16 by 16 pixels, as in the game: 8 rows get twice as many, with round corners.
- a `Model`: photographed from its front. With `tool=True` it leans to the right, so build a staff or a sword upright with its handle below. The same model can be a creature, a bomb or a statue too. A bone of a model works as well: `mod.item("wand", wand)`
  is what the wizard has in its hand, for `drops=["wand"]`.
- the path of a square .png of 16, 32 or 64 pixels in the project.

In a slot every item is a picture. In the hand, on the ground and on a head, one made of a `Model` has its real shape: 22 pixels long for a tool and 9 for the rest, or `held=30` for more and `held=0`
for flat. A hand holds a tool a little above its lower end, with the front of the model (-Z) forward, so build an axe with its blade towards -Z. Before Minecraft 1.21.11 the game cannot turn the
boxes of an item freely: one with a box that turns around two axes, or by more than 45 degrees, stays flat there.

`mcfa preview ember_staff` shows it large and in a slot, beside the items of the game that are most like it when Minecraft was once started or built with on this computer. What is less than three texels wide disappears at the size of a slot.

## A picture that fits the game

An item of the game is 16 by 16 pixels, with about ten colors in calm patches, light from the upper left and a dark edge in its own color. `art` makes that from shapes: say where they are and what they are made of. x goes to the
right and y goes up, both from 0 to 16, and `+` puts a shape on top of what is there.

```python
from mcforall import art, item, mat, mod

WOOD, STEEL, GOLD = mat.wood("#8a6038"), mat.metal("#c9ced6"), mat.metal("#e8b83a")

# a tool goes from the lower left to the upper right: blade, handle, and the guard on top of both
mod.item("dawn_sword", art.blade((5, 5), (15, 15), 3.2) + art.rod([(1.5, 1.5), (4.5, 4.5)], 2.6, WOOD) + art.rod([(2.5, 7.5), (7.5, 2.5)], 2.2, GOLD),
         tool=True, damage=7, swings=1.6, lasts=800, recipe=item.recipe("G", "G", "B", G="gold_ingot", B="blaze_rod"))
mod.item("war_hammer", art.rod([(1.5, 1.5), (13, 13)], 2.6, WOOD) + art.plate([(6.5, 12.5), (10, 15.8), (15.8, 10), (12.5, 6.5)], mat.stone("#8a8f98")),
         tool=True, damage=9, swings=0.9, recipe=item.recipe("SS", " T", S="stone", T="stick"))

# glass that you look through, with something in it, and a cork
flask = art.pot([(1, 7), (2.5, 11), (6, 11), (9.5, 4), (13, 4)], art.glass("#cfe4ea"), fill="#3f7ee0") + art.pot([(12.5, 4.4), (15, 4)], "#b5623c")
mod.item("calm_water", flask, drink=True, recipe=item.recipe("G", "K", G="glass_bottle", K="kelp"))

mod.item("tin_bar", art.box(size=(6, 10.5, 4), look=STEEL), recipe=item.cooked("gravel"))
mod.item("garnet", art.gem((8, 8), (12, 13), mat.crystal("#c02048")), recipe=item.cut("redstone_block"))
mod.item("pear", art.pot([(1, 5), (3, 10), (6, 11), (9, 7), (12, 4)], "#b8c43a") + art.rod([(8, 12), (9.5, 15)], 1.4, "#5a3a20") + art.leaf((9, 13), (14, 14), 3.4), food=(4, 3), recipe=item.recipe("A", "S", A="apple", S="sugar"))
mod.item("seal_ring", art.ring((8, 7), 11, 2.6, GOLD) + art.gem((8, 13), 5, "#4060c0", sides=6), recipe=item.recipe("GG", "GG", G="gold_nugget"))
mod.item("lucky_coin", art.ball((8, 8), 13, GOLD, relief=0.4) + art.ring((8, 8), 13, 1.8, GOLD) + art.mark(["Y.Y", "YYY", ".Y."], Y="#8a5a12"), recipe=item.recipe("GN", G="gold_ingot", N="gold_nugget"))
```

| Shape | For |
|---|---|
| `rod` | a handle, a bone, a horn, a bow, a rope: goes through points, and its width may change |
| `blade`, `plate` | a sword; everything with an outline of its own: an axe, a shield, a loaf, a heart |
| `ball`, `ring`, `pot` | a fruit, a coin; a hoop; what is turned on a wheel: a bottle, a cup, a bell |
| `gem`, `box` | a cut stone; an ingot, a crate or a book seen from a corner |
| `leaf`, `bits`, `mark` | a leaf or a feather; seeds, or a heap of dust; a few pixels of your own on top |

- `.move`, `.turn`, `.mirror`, `.grow` and `.cut` change what you have: `half + half.mirror()`, `disc.cut(hole)`.
- A look is a color or a [material](models.md): metal and crystal shine, wood and stone keep some grain.
- **Large**: let it go from edge to edge in one direction at least. **Clear**: two or three materials that differ in lightness. One odd thing about it, such as a bent blade, tells more than ten details.
- Another color of the same thing is a function: `def sword(blade): return art.blade(...) + ...`.
- `mcfa look` says when a picture is hard to see in a slot, noisy, small or without an edge.

## What it does

`does` is a list of `item.on(event, ...)`. The **event** is `"used"` (right click), `"hit"` (a blow with it), `"eaten"` or `"held"` (every so many seconds in a hand), and for what is worn `"worn"` (every so many
seconds) and `"struck"` (somebody hurts the player). **to** says who it is for; without it, `"aim"` for a
blow and for what needs a target (`ray`, `teleport`, `at="spot"`, `damage` or `burn` without `radius`), and `"self"` for the rest:

- `"self"`: the player. An effect comes out of the hand and goes where the player looks; when it is held or eaten, or has a radius, it comes from the ground at the player's feet.
- `"aim"`: the creature or block that the player looks at within `reach` blocks, or whom the blow hit. Without anything there nothing happens, and it costs nothing. `ray` is an effect
  that goes from the hand to that place, as a beam. `at="hand"`, `"spot"` or `"feet"` puts the effect somewhere else.
- with `radius`: everyone else around that place.

Everything that you give happens together: `effect`, `sound`, `damage`, `heal`, `burn`, `inflict`, `push`, `lift`, `throw`, `summon`, `teleport`, `run`. So there is no wand or horn to choose from, but
you make your own out of these. Some that work:

| Idea | How |
|---|---|
| lightning strike | `on("used", to="aim", effect=fx.lightning(), damage=8, radius=2, cooldown=3)` |
| dash | `on("used", push=22, lift=5, cooldown=1)` |
| blink | `on("used", to="aim", teleport=True, reach=16, effect=..., cost=1)` |
| grenade, rock, boomerang | `throw=` an entity with `b.body(...)`: its `on_hit` and bounce do the rest; with `to="aim"` in an arc that ends where you look |
| shotgun | `on("used", throw="arrow", count=6, spread=8, speed=50)` |
| healing totem | `on("held", every=2, heal=1, effect=...)` |
| shockwave hammer | `on("hit", radius=4, push=12, lift=8, effect=fx.wave(...))` |
| whistle | `on("used", summon="my_wolf", most=1, sound=...)`: it looks at the player, and one with `b.tame` or `b.ride` belongs to the player |

### When it did not work

A `run=` that is all that happens costs nothing when its command did nothing. With `fails=` that goes for the whole reaction: the command comes first, and when it does nothing the player reads that line, keeps the
item, and hears and sees nothing of the rest. That is for what may only be there once, needs room, or needs the right ground:

```python
from mcforall import fx, item, mod

seed = item.draw("..gg..", ".gGGg.", "..gg..", "..bb..", ".bBBb.", "..bb..", g="#3f8f3a", G="#7ed06a", b="#5a3a1e", B="#8a5f34")
mod.item("pig_seed", seed, lore={"en_us": "One pig for every meadow", "nl_nl": "Eén varken per weide"},
         does=[item.on("used", run="execute unless entity @e[type=pig,distance=..20] run summon pig ~ ~ ~2", cost=1, effect=fx.burst("spark", "#9ff06a", 12),
                       sound="block.composter.ready", fails={"en_us": "There is a pig here already", "nl_nl": "Er is hier al een varken"})])
```

A function of the game counts as done, unless it says `return fail`. All reactions to one click happen, also when the first of them used up the last item; only one that costs something itself then stays away.

`lore` is a line below the name, or a list of them. Each may be a text or one per language, just as `title`; Bedrock players read the English one. The same goes for `title` of whatever has one, `say=`, `fails=`, the texts of `b.talk`, `rule.board`, menus, advancements and `subtitle` of a sound. What an effect writes on the
screen, `fx.title` and `fx.toast`, is the same for everybody.

### Wear and cost

`lasts` makes it wear down: by one for every use and every blow, or by `cost`. For things that stack, `cost=1` takes one. `damage` and `swings` are those of its blow: an iron sword has 6 and 1.6.
Nobody hurts their own tamed creatures.

`when`, `add` and `set` let it depend on [numbers of the player, their team or the server](world.md#numbers-of-a-player-a-team-and-the-server), and change them.

## Held, charged and aimed

`press=item.press(pose, full)` gives an item a button that can be held down. What comes of that is said by `item.on` with four more moments.

```python
from mcforall import fx, item, mod

def bow(string):                                            # the string goes further back while it is drawn
    rows = ["..WWWWS.", ".W....S.", "W.....S.", "W.....S.", "W.....S.", "W.....S.", ".W....S.", "..WWWWS."]
    return item.draw(*[r.replace("S", ".")[:6 - string] + "S" + r[7 - string:].replace("S", ".") if 1 < y < 6 and string else r for y, r in enumerate(rows)], W="#7a5230", S="#e8e8f0")

mod.item("longbow", bow(0), tool=True, lasts=300, press=item.press("bow", full=1.2, looks=[bow(1), bow(2), bow(3)]),
         does=[item.on("released", after=0.2, throw="arrow", speed=60, take="arrow", sound="entity.arrow.shoot")])

STAFF = item.draw(".....BB.", "....BBBB", "....BBB.", "...SBB..", "..SS....", ".SS.....", "SS......", "S.......", S="#5a4a6a", B="#58d0ff")
mod.item("storm_staff", STAFF, tool=True, lasts=200, press=item.press("spear", full=2), does=[
    item.on("charged", effect=fx.burst("spark", "#58d0ff", 20), at="feet", sound="block.beacon.activate"),                  # ready
    item.on("released", after=2, ray=fx.burst("spark", "#a0e8ff", 4), damage=12, reach=30, push=12, sound="entity.lightning_bolt.impact", cooldown=3)])      # all or nothing

mod.item("ray_wand", item.draw("....RR", "...RRR", "..SRR.", ".SS...", "SS....", "S.....", R="#ff5040", S="#5a3a28"), tool=True, press=item.press("horn"),
         does=[item.on("pressed", every=0.25, ray=fx.burst("flame", "#ff7050", 3), damage=1.5, burn=1, reach=16)])          # as long as somebody holds it

mod.item("buckler", item.draw(".IIII.", "IWWWWI", "IWIIWI", "IWIIWI", "IWWWWI", ".IWWI.", "..II..", I="#9aa4b0", W="#7a5230"), lasts=200, press=item.press("block", guard=0.75),
         does=[item.on("blocked", push=8, damage=2)])                                                                    # and hits back

mod.item("wrench", item.draw(".I..I.", ".IIII.", "..II..", "..II..", "..II..", ".IIII.", ".I..I.", I="#b8c0cc"), tool=True, does=[       # one item, three things
    item.on("used", against="block", sneak=False, effect=fx.burst("spark", "#ffd060", 12), at="spot", sound="block.anvil.use"),
    item.on("used", against="creature", heal=4, to="aim", sound="block.anvil.land"),
    item.on("used", sneak=True, inflict=("speed", 4, 2), sound="block.lever.click")])
```

What `released` does goes along with how far it was charged. `take` is what it uses up besides itself, `sneak` and `against` say when it is meant. Two of them that both fit both happen, as here with a creature and somebody who sneaks.
On Bedrock all of this works the same, with the poses of that game; the pictures of `looks` are only for Java.

## Together with creatures

Creatures know your items by name: as food, as a key, as what they leave behind.

```python
from mcforall import Model, behavior as b, item, mat, mod, sound

HIDE = mat.fur("#8a6a4a")
beast = Model("hound")
body = beast.bone("body", pivot=(0, 9, 0))
body.box((7, 7, 13), HIDE, center=(0, 9, 0))
body.bone("head", pivot=(0, 11, -6)).box((6, 6, 6), HIDE, center=(0, 12, -9)).box((3, 3, 3), HIDE, center=(0, 10.6, -13))
for side in (-1, 1):
    for z in (-5, 5):
        beast.bone(f"leg_{'l' if side < 0 else 'r'}{'f' if z < 0 else 'b'}", pivot=(side * 2.2, 6, z)).box((2.4, 6, 2.4), HIDE, center=(side * 2.2, 3, z))
beast.clip("idle", 2, loop=True)
beast.clip("bite", 0.6).rotate("head", {0: (0, 0, 0), 0.25: (-25, 0, 0), 0.6: (0, 0, 0)}).mark("hit", at=0.3)
mod.entity("hound", beast, width=0.8, height=0.95, drops=["old_bone"], behavior=[b.wander(), b.tame("treat", chance=1), b.lure("treat"), b.melee("bite", damage=3)])

mod.item("old_bone", item.draw(".....WW.", "....WWWW", ".....WWW", "....WW..", "...WW...", "WWWW....", "WWWW....", ".WW.....", W="#e4dcc0"), recipe=item.recipe("bone", "sand"))
mod.item("treat", item.draw("..RRRR..", ".RROORR.", "RROOOORR", "ROOWOOOR", "ROOOOWOR", "RROOOORR", ".RROORR.", "..RRRR..", R="#8a4a24", O="#c88848", W="#f0dcb0"),
         food=(3, 2, True), recipe=item.recipe("wheat", "honey_bottle", count=3), does=[item.on("eaten", inflict=("speed", 6), sound="entity.fox.eat")])
mod.item("whistle", item.draw("..WW....", ".WWWW...", "WWWWWWWW", "WWWWWWWW", "WWW.WWWW", ".WWWW...", "..WW....", W="#c9ccd6"), title="Hound whistle",
         recipe=item.recipe("I ", "BI", B="old_bone", I="iron_ingot"),
         does=[item.on("used", summon="hound", most=1, sound=sound.tone(1800, 0.35, "flute"), cooldown=2)])
```

`b.on("used", item="whistle", toggle="open")` on scenery makes a door with a key. A recipe takes items of the game, tags, and items of your own by their name,
as the whistle here does with the bone that the hound leaves behind. Trading goes with a creature or a thing: `b.on("used", cost=("shard", 4), drop="ember_staff")`, as the altar in [living in the world](world.md).

## Other ways to make it

`recipe=` takes one or a list. Besides the crafting table there are the furnace, the blast furnace, the smoker, the campfire, the stonecutter and the smithing table.

```python
from mcforall import behavior as b, block, item, mat, mod

mod.block("silver_ore", mat.spots(mat.stone("#7f7f7f"), "#dfe6f2", amount=0.25), hardness=3, tool=("pickaxe", "stone"), drops=["raw_silver"], wild=block.vein(size=6, count=5, height=(-32, 40)))
mod.item("raw_silver", item.draw(".SSS..", "SDDSS.", "SDSSDS", ".SSDDS", "..SSS.", S="#aeb8c8", D="#7e889c"))
mod.item("silver_ingot", item.draw("......LL", "....LLLS", "..LLLSSD", "LLLSSSD.", "LSSSD...", "DDD.....", L="#f4f8ff", S="#c8d2e2", D="#8a94a8"),
         recipe=[item.cooked("raw_silver", at=["furnace", "blast_furnace"], xp=0.8), item.recipe("silver_block", count=9)])
mod.block("silver_block", mat.metal("#c8d2e2"), hardness=4, tool=("pickaxe", "stone"), recipe=item.recipe("SSS", "SSS", "SSS", S="silver_ingot"))
mod.block("silver_tile", mat.spots("#c8d2e2", "#9aa6ba", size=4, amount=0.5), hardness=4, tool=("pickaxe", "stone"), recipe=[item.cut("silver_block", count=4), item.recipe("SS", "SS", S="silver_block", count=16)])

mod.item("raw_ham", item.draw("..PPP...", ".PPPPP..", "PPWPPPP.", "PPPPWPP.", ".PPPPP..", "...PPWW.", ".....WW.", P="#e88a94", W="#f4e4d8"), food=(2, 1))
mod.item("ham", item.draw("..BBB...", ".BBBBB..", "BBOBBBB.", "BBBBOBB.", ".BBBBB..", "...BBWW.", ".....WW.", B="#a85a34", O="#d08a50", W="#f4e4d8"), food=(8, 10),
         recipe=item.cooked("raw_ham", at=["furnace", "smoker", "campfire"]))

mod.item("silver_sword", item.draw("......SS", ".....SSS", "....SSS.", "H..SSS..", "HHSSS...", ".HHS....", "BHHH....", "B..HH...", S="#dfe6f2", H="#7a5230", B="#5a3a20"), tool=True, damage=7, swings=1.6, lasts=700,
         recipe=[item.smithed("iron_sword", "silver_ingot", template="amethyst_shard"), item.recipe(" I", "SI", I="silver_ingot", S="iron_sword")])

mod.recipe("leather", item.cooked("rotten_flesh", at="smoker", seconds=20))              # for something of the game
```

A smithing table keeps the enchantments of the old one. **Bedrock players** cook as everybody does, but cannot cut an item of a mod or use these recipes of a smithing table: give those an `item.recipe` beside it, as here. A tag such as `"#logs"` lets any of them in. `seconds` is for a furnace: a blast furnace and a smoker take half, a campfire three times as long.

## Where players find it

Besides a recipe and what your own creatures leave behind, an item can turn up in what the game already has.

```python
from mcforall import behavior as b, item, mod

mod.item("ruby", item.draw("..RR..", ".RPPR.", "RPPRRR", "RRRRRD", ".RRDD.", "..DD..", R="#d02848", P="#ff8aa0", D="#8a1030"))
mod.item("ruby_seeds", item.draw("......", ".S..S.", "...S..", ".S..S.", "..S...", R="#d02848", S="#c86a5a"))
mod.item("old_letter", item.draw("PPPPPPPP", "PDDDDDPP", "PPPPPPPP", "PDDDDPPP", "PPPPPPRR", "PDDDPPRR", P="#e8dcb8", D="#7a6a50", R="#b03030"), stack=1)

mod.loot(["chests/simple_dungeon", "chests/abandoned_mineshaft"], b.drop("ruby", (1, 3), chance=0.4))
mod.loot("entities/zombie", b.drop("ruby", chance=0.05, looting=1))
mod.loot("blocks/short_grass", b.drop("ruby_seeds", chance=0.1))
mod.loot("gameplay/fishing", b.drop("old_letter", chance=0.03), b.drop("ruby", chance=0.02))          # instead of a fish

mod.trades("toolsmith", b.offer("ruby", ("emerald", 4)), level=2)                                       # buys
mod.trades(["cleric", "wandering_trader"], b.offer(("emerald", 9), "ruby", most=3), chance=0.5)          # sells
```

`mod.loot` adds to loot of the game, which itself stays as it is, also with a data pack or another mod that changes it. `mcfa names zombie` and `mcfa names dungeon` find the names. In `gameplay/...` one of yours comes in the place of what somebody
would get, everywhere else beside it; `instead=True` or `False` says so yourself. `mod.trades` gives villagers something more to sell or buy from the moment that they reach that `level`: who has it already keeps what they had.
On Bedrock all of this is the same.

## Something to wear

```python
from mcforall import Model, behavior as b, fx, item, mat, mod, shape

GOLD, HIDE = mat.metal("#d8a838"), mat.fur("#a08058")
crown = Model("crown")                      # around a head: (0, 0, 0) is the middle of the neck, and the head is 8 pixels wide, high and deep
ring = crown.bone("ring", pivot=(0, 7, 0))
for x, z, size in ((0, -4.6, (10, 2, 1)), (0, 4.6, (10, 2, 1)), (-4.6, 0, (1, 2, 8.2)), (4.6, 0, (1, 2, 8.2))):
    ring.box(size, GOLD, center=(x, 7, z))
for x, z in ((-4.4, -4.6), (0, -4.7), (4.4, -4.6), (-4.4, 4.6), (0, 4.7), (4.4, 4.6)):
    ring.box((1.6, 3, 1.4), GOLD, center=(x, 9, z))
ring.box((1.8, 1.8, 0.8), mat.crystal("#d02848"), center=(0, 7.2, -5.4))
mod.item("crown", crown, wear=item.wear("head", armor=2, health=4), recipe=item.recipe("G G", "GGG", G="gold_ingot"))

mod.item("ember_plate", item.draw("SS....SS", "SSS..SSS", "SSSSSSSS", ".SSRRSS.", ".SSRRSS.", ".SSSSSS.", ".SSSSSS.", "..SSSS..", S="#4a4650", R="#ff7a28"), lasts=300,
         wear=item.wear("chest", {"body": mat.metal("#4a4650"), "arms": mat.skin("#5a3a28")}, armor=6, tough=1, steady=0.2),
         does=[item.on("struck", burn=3, damage=2, effect=fx.burst("flame", "#ff7a20", 16))])
mod.item("wind_boots", item.draw(".WW..WW.", ".WW..WW.", ".WW..WW.", ".LL..LL.", "LLL..LLL", "LLL..LLL", W="#dfe8f0", L="#7a94b0"),
         wear=item.wear("feet", mat.cloth("#7a94b0"), armor=1, speed=0.3, cover=0.4), does=[item.on("worn", every=3, inflict=("jump_boost", 4, 2))])

ram = Model("ram")
body = ram.bone("body", pivot=(0, 11, 0))
body.box((9, 9, 15), HIDE, center=(0, 12, 0))
body.bone("barding", pivot=(0, 12, 0), visible_when="armored").box((10, 6, 12), mat.metal("#8a93a0"), center=(0, 14, 0))
body.bone("head", pivot=(0, 15, -7)).box((6, 6, 7), HIDE, center=(0, 17, -10))
for side in (-1, 1):
    for z in (-5, 5):
        ram.bone(f"leg_{'l' if side < 0 else 'r'}{'f' if z < 0 else 'b'}", pivot=(side * 2.8, 8, z)).box((3, 8, 3), HIDE, center=(side * 2.8, 4, z))
ram.clip("idle", 2, loop=True)
mod.entity("ram", ram, width=0.9, height=1.25, health=30, behavior=[b.wears("barding", flag="armored", armor=8, sound="item.armor.equip_iron"), b.wander()])
mod.item("barding", item.draw("SS....SS", "SSSSSSSS", "SSSSSSSS", "SS.SS.SS", "SS....SS", S="#8a93a0"))
```

`item.wear(slot, look, ...)` says where it goes: `"head"`, `"chest"`, `"legs"` or `"feet"`. The `look` is a material, painted around the body as the armor of the game. Without one, and only on the head, the
item itself is there: a crown, horns, a mask, a pot. `armor`, `tough`, `steady`, `speed` and `health` are what it does by itself, and `lasts` is how many blows it can take. A right click puts it on,
unless `on("used")` does something else with that click. Creatures of the game that wear things, such as a zombie, can have it too.

A creature of your own wears what `b.wears(item, flag=...)` says: a player puts it on, and the bones with `visible_when` that flag appear. Sneaking with an empty hand takes it off.

## What Bedrock players get

What is worn is in the pack: a skin on the shapes that Bedrock has for armor, or the model on the head. In the hand every item is its picture there. Things in the hand were seen in a real Bedrock game, worn things were not. The picture, the name, how many go together, wear, and eating. The rest happens on the server, so it is the same. The line of text below the name and the shine come from the server as well.
