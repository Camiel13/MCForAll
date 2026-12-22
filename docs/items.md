# Items

`mod.item` makes something to carry: a wand, a weapon, a horn, a bomb, a snack, a key. You give it a picture and a list of what it does. Bedrock players get the same, with the same
picture. `/mcfa give my_mod:ember_staff` gives one, and Java has them in the creative menu under Tools & Utilities.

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

A **picture** is one of three things:

- `item.draw(...)`: rows of characters, each with a color. The light from the upper left, the dark outline and a little grain come by themselves; `light`, `edge` and `grain` change them.
- a `Model`: photographed from its front. With `tool=True` it leans to the right, so build a staff or a sword upright with its handle below. The same model can be a creature, a bomb or a statue too. A bone of a model works as well: `mod.item("wand", wand)`
  is what the wizard has in its hand, for `drops=["wand"]`.
- the path of a square .png of 16, 32 or 64 pixels in the project.

`mcfa preview ember_staff` shows it large and in a slot. What is less than three texels wide disappears at the size of a slot.

## What it does

`does` is a list of `item.on(event, ...)`. The **event** is `"used"` (right click), `"hit"` (a blow with it), `"eaten"` or `"held"` (every so many seconds in a hand). **to** says who it is for; without it, `"aim"` for a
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
| whistle | `on("used", summon="my_wolf", most=1, sound=...)`: one with `b.tame` or `b.ride` belongs to the player |

`lasts` makes it wear down: by one for every use and every blow, or by `cost`. For things that stack, `cost=1` takes one. `damage` and `swings` are those of its blow: an iron sword has 6 and 1.6.
Nobody hurts their own tamed creatures.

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
         does=[item.on("used", summon="hound", most=1, sound=sound.tone(1800, 0.35, "flute"), cooldown=2)])
```

`b.on("used", item="whistle", toggle="open")` on scenery makes a door with a key. A recipe takes items of the game and tags, not items of your own; for those, let
players trade with a creature or a thing: `b.on("used", cost=("shard", 4), drop="ember_staff")`, as the altar in [living in the world](world.md).

## What Bedrock players get

The picture, the name, how many go together, wear, and eating. The rest happens on the server, so it is the same. The line of text below the name and the shine come from the server as well.
