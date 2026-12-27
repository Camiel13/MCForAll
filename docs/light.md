# Light

A thing that glows, light that a creature carries, and light for a moment. Light really lights up the blocks around it, on Java and Bedrock, and moves along.

## What glows

Paint what shines with `mat.glow(color)`: on a creature, on scenery, on an item and on a block. It is as bright at night as by day, pixel by pixel. `mat.ember` and `mat.crystal` glow by themselves.
A lantern needs three things: a glass that glows, light on the blocks around it, and a soft glow in the air. `fx.light` does the last two.

```python
from mcforall import Model, fx, mat, mod

iron = mat.metal("#3a3d44")
lantern = Model("lantern")
glass = lantern.bone("glass", pivot=(0, 5, 0))
glass.box((5, 6, 5), mat.glow("#ffc766"), center=(0, 5, 0))
frame = lantern.bone("frame", pivot=(0, 0, 0))
frame.box((7, 2, 7), iron, center=(0, 1, 0)).box((7, 1, 7), iron, center=(0, 8.5, 0)).box((3, 2, 3), iron, center=(0, 10, 0))
for x in (-3, 3):
    for z in (-3, 3):
        frame.box((1, 6, 1), iron, center=(x, 5, z))
mod.scenery("lantern", lantern, width=0.45, height=0.7, effects=[fx.light("glass", 14, "#ffb347", size=2.2)])

mod.block("glow_ore", mat.spots(mat.stone("#4b4a55"), mat.glow("#58e0d0"), amount=0.25), hardness=3, tool="pickaxe", light=4)
```

On a block that is per pixel from 1.21.2. Bedrock lights a block only as a whole, with its `light`: give what must shine there a high one. What is worn there gives no light of its own either.

## Light that is carried

```python
from mcforall import Model, behavior as b, fx, mat, mod

lamp = Model("wisp")
ball = lamp.bone("ball", pivot=(0, 5, 0), light="core")
ball.box((5, 5, 5), mat.ember("#7a3a08", "#ffb52e", "#fff6cf", heat=0.9), center=(0, 5, 0))
ball.locator("core", (0, 5, 0))
lamp.clip("idle", 2, loop=True).move("ball", {0: (0, 0, 0), 1: (0, 2, 0), 2: (0, 0, 0)}, ease="smooth") \
    .light("core", {0: 1, 1: 1.6, 2: 1}, ease="smooth")

mod.effect("spark", fx.flash(1.2, "soul", level=12, seconds=0.3))
mod.entity("wisp", lamp, width=0.5, height=0.7, behavior=[b.wander()], on_death="spark",
           effects=[fx.light("core", level=13, color="#ffb52e", size=2.4, flicker=0.3, when="!out")])
```

- `fx.light(at, level, color, size, flicker, when)` hangs a light on a locator, or on a bone: then it comes out of what glows there. `level` is the light on the blocks (1 to 15).
  **Minecraft only knows white light on blocks**, so the color comes from a soft glow of `size` blocks around the locator. `flicker` makes it
  restless, as a fire. `when="!out"` puts it out with `/mcfa flag @e[type=my_mod:wisp] out true`.
- The light is a block that nobody sees or touches. A command that asks for air says no to it: `execute if block ~ ~ ~ #minecraft:replaceable` is right, and `if block ~ ~ ~ air` is not. `mcfa check` warns about that.
- **What shines has to be painted with `mat.glow(...)`** (or `mat.ember`, `mat.crystal`): that part of the texture is as bright at night as by day. `fx.light` only lights up what is
  around it, so without a glow the lamp itself is dark, and `mcfa check` says so.
- `light=` gives the glow of a bone a name, and `clip.light(...)` changes how strong it is.
- `glow=(level, seconds, start)` on an effect is light for a moment, also from a clip: a breath of fire then lights the ground below it.
- `fx.flash(...)` is a burst of light that also lights up the view of players close by. "Hide lightning flashes" in the Java options switches that off.
- `fx.lightning(height, color, branches, damage)` strikes where you play it. See [effects](effects.md).

## How it works, and what it costs

The server tells players that there is a light block. The world itself does not change: nothing is saved, nothing can stay behind, and a
build is never touched. It needs air: inside a wall there is no light.

Every change makes each client work out its light again. So each world sends at most **24 changes per tick**. What does not fit waits: new light
first, close to a player first, and only then the places that go dark. A creature moves its light every 6, 3 or 2 ticks on `lite`, `standard`
and `epic`. `mcfa check` warns above 1, 3 or 6 lights per creature.

`/mcfa status` shows how many lights there are, the changes in the last tick, the most ever, and how many wait. Measured in the lab with 40 creatures
that all move every tick, first without and then with their light: 22 changes per tick,
no measurable extra time on the server (3.5 and 2.1 ms per tick), and 17.9 to 16.4 frames per second on a client without a graphics card.
