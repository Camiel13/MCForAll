# From an idea to a whole mod

A mod is more than the sum of its parts when they need each other: the ore gives what the animal eats, the animal gives what the lamp is made of, and the ruin is where a player first hears of it. This page is about
how parts hold together, in which order to make them, and how to spread them over files. It is no template: every function here is only an example of its kind.

## From words to parts

Write down in five or ten sentences what a player finds, does and gets. Then look at the words:

| In your sentences | Is |
|---|---|
| somebody with a will of their own; a thing that moves, or that one rides | `mod.entity` with a [behavior](behavior.md) |
| something that stands there and does something | `mod.scenery`, or a [block](blocks.md) when players place and mine it |
| what a player carries, wears, eats, throws | [`mod.item`](items.md) |
| a place that players find | [`mod.structure`](structures.md), or `wild=` for what grows or lives there |
| when this happens, then that | `b.on`, `item.on`, `block.on`: see [living in the world](world.md) |
| only after, only while, the third time | a flag or a number, asked for with `when=` |
| it speaks, sells, asks for something | `b.talk` and `b.trade` |
| a flash, a bang, a mood | `mod.effect`, `mod.sound`, `mod.fog`, or a [scene](screen.md) |

For a word that is not here, `mcfa list <word>` finds the function, and says so when there is none. Look there before you build around an idea: [limits](limits.md) says what cannot be done.

Then cut. A player remembers one creature that does three things well better than five that only walk. What is left over can come in the next version.

## The thread

Parts are tied to each other by **names**. A drop, a recipe, a shop, a home in a structure and a command all say who they mean with a text such as `"ember"`, so the order in which you make them does not matter: the names are
looked up when everything is there, and `mcfa check` tells which one does not exist.

Follow one player through the mod, and make sure that every step gives what the next one asks for:

1. **How do they find out?** Something in the world: an ore, a ruin, a creature that is hard to miss.
2. **What do they do with it?** The item from step 1 is good for something: a recipe, a gift, a key.
3. **What does it change?** A creature that is theirs, a tool, a door that opens: a flag that is turned on or a number that has been reached.
4. **What is it for, afterwards?** Something to come back to: a machine, a shop, a stronger enemy.

What nobody can reach is easy to make by mistake. `mcfa look` tells of an item that nobody can get and of a creature that never appears, and the last lines of `mcfa build` of what can never work.

## The order of making

1. **Everything, small and ugly.** Each part with its name, a box as its model and its behavior, the whole thread from first to last. Half an hour of playing `mcfa lab start` now tells whether the idea is any good, and
   nothing is lost when it is not.
2. **The look that they share**: three or four materials and colors, and a sound or two, in a file of their own.
3. **Models**, the most important creature first, as in [making a beautiful model](modeling.md). Then the clips, and the marks where a blow lands.
4. **Items and blocks** in the same colors.
5. **Effects and sounds** at the moments that matter. Most of what makes a blow feel heavy is here.
6. **The world**: where it lives, how rare it is, the structures. Last, because the numbers can only be judged when the rest is there.
7. **`mcfa test`**, with [tests of your own](testing.md) for the thread, `mcfa lab test` for everything else, and then a look at everything together: `mcfa lab showcase`.

After every step `mcfa look`. Work at one part at a time and leave the others as they are: they keep working, also when they are still boxes.

## Files

Everything may stand in one file, and up to some 200 lines that is easiest. After that, one file for each thing that you would think of on its own: a creature with its clips, its sounds and its attacks, not all sounds together.
What more than one of them uses goes in a file that they import. They run in alphabetical order, but an import makes sure that the other one is there.

```
content/
  look.py       colors, materials, and the effects and sounds that everybody uses
  things.py     items and blocks
  beetle.py     the creature
  places.py     structures
tests/
  beetle.py     what has to happen, played in the real game by `mcfa lab test`
```

## An example

Ember ore lies in the hills. The ember out of it draws a small beetle near, and who gives it three gets a lamp in return. An old kiln in the plains has some ember in a chest, and a beetle that lives there.

```python
# content/look.py
from mcforall import fx, mat, mod, sound

SHELL, DARK, GLOW = mat.scales("#5b3a2e", size=3), mat.color("#2a2020"), mat.glow("#ff9a3c")
mod.effect("sparks", fx.burst("spark", ["#ffe9a0", "#ff8a2a"], 8, speed=3) + fx.burst("glow", "#ff9a3c", 3, size=0.6, speed=0.6))
mod.sound("chirp", sound.voice(0.15, [(0, 2400), (0.5, 3600), (1, 2800)], "i", 0, size=0.2), vary=0.1)

# content/things.py
from mcforall import behavior as b, block, item, mat, mod
from look import GLOW

mod.item("ember", item.draw("..OO..", ".OYYO.", "OYWYYO", "OYYYYO", ".OYYO.", "..OO..", O="#b5481a", Y="#ff9a3c", W="#ffe9a0"), lore="Warm, and something out there can smell it")
mod.block("ember_ore", mat.spots(mat.stone("#7f7f7f"), "#ff9a3c", amount=0.2), hardness=3, tool=("pickaxe", "stone"), drops=[b.drop("ember", (1, 2))], wild=block.vein(size=5, count=6, height=(40, 200)))
mod.block("ember_lamp", mat.spots(GLOW, "#7a3a18", size=5, amount=0.35), light=14, hardness=0.5, recipe=item.recipe(" E ", "EGE", " E ", E="ember", G="glass"))

# content/beetle.py
from mcforall import Model, behavior as b, gait, life, mat, mod, rig, shape
from look import DARK, GLOW, SHELL

beetle = Model("beetle")
body = beetle.bone("body", (0, 4, 0))
shape.round(body, (7, 5, 9), SHELL, center=(0, 5, 1))
body.box((1, 1, 7), GLOW, center=(0, 7.6, 1))
head = body.bone("head", (0, 4.5, -3.5))
shape.round(head, (4.6, 3.6, 3.4), DARK, center=(0, 4.5, -4.8))
eyes = shape.eyes(head, (1, 1.2), mat.eye("#ff9a3c"), DARK, u=0.6)
legs = []
for place, z in (("front", -2), ("middle", 1), ("back", 4)):
    leg = rig.leg(body, f"left_{place}", [(3, 4, z), (5.4, 5, z), (6.4, 0.6, z)]).dress([1.4, 1], DARK)
    legs += [leg, leg.mirrored()]
walk = beetle.clip("walk", 0.5, loop=True, speed=0.9)
gait.body(walk, body, bob=0.2, sway=0.2)
gait.walk(walk, legs, lift=1, toes=0)
life.idle(beetle.clip("idle", 6, loop=True), body, legs, neck=head, eyes=eyes)

mod.entity("beetle", beetle, width=0.6, height=0.5, health=8, speed=0.2, look=head, voice=b.voice(ambient="chirp", hurt="chirp"), drops=[b.drop("ember", chance=0.3)],
           wild=b.wild(["#is_hill", "#is_mountain"], weight=8, group=(1, 3)),
           behavior=[b.wander(), b.flee(hurt=True), b.lure("ember"), b.home(within=12),
                     b.on("used", item="ember", when="player.fed==2", use="consume", add="player.fed", effect="sparks", sound="chirp", drop="ember_lamp"),
                     b.on("used", item="ember", use="consume", add="player.fed", effect="sparks", sound="chirp")])

# content/places.py
from mcforall import behavior as b, mod, structure

kiln = structure.Plan().box((0, -2, 0), (6, 0, 6), "cobblestone").walls((0, 1, 0), (6, 3, 6), "bricks").box((3, 1, 0), (3, 2, 0), "air").pillar((3, 4, 3), 4, "bricks", radius=3, top=1)
kiln.set((3, 1, 5), "ember_lamp").chest((1, 1, 5), [b.drop("ember", (2, 4)), b.drop("bread", (1, 3))]).entity("beetle", (4.5, 1, 3.5))
mod.structure("kiln", kiln.worn(bricks={"air": 0.12, "mossy_cobblestone": 0.1}), wild=b.scatter(["plains", "#is_hill"], chunks=250))

# tests/beetle.py
def third_ember_gives_a_lamp(t):
    beetle = t.spawn("beetle")
    for _ in range(2):
        t.use(beetle, "ember")
    t.expect("two are not enough", t.dropped("ember_lamp") == 0)
    t.use(beetle, "ember")
    t.expect("a lamp for the third", lambda: t.dropped("ember_lamp") == 1)


def it_flees_when_hurt(t):
    beetle = t.spawn("beetle")
    t.hit(beetle)
    t.expect("it ran away", lambda: beetle.distance > 3, within=8)
```

See how the thread runs: ore, ember, beetle, lamp, and the kiln shows all of it at once to who has not found the ore yet. `ember` is only a word in five places, and the lamp that the beetle gives is the one that the kiln has.
`player.fed` counts for each player apart. The third gift stands before the others, because a click gets the first reaction that fits.

## When it grows

- **Numbers that belong together** stand at the top of a file with a name: how much damage, how rare, how long. You will change them often.
- **The same thing with small differences** is a function that makes it, or `variants=`, not a copy.
- **More than one version of the game**: write it once, see [versions](versions.md).
- **A part that this tool cannot do** goes in Java of your own beside it: [in a mod of your own](integrate.md).
- **Detail** costs most in creatures that come in groups. `mcfa check` counts boxes and texture, and `mcfa lab bench beetle --count 50` measures the server, and says how many pigs one of them costs.
