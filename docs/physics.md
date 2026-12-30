# Physics

Two kinds, for two purposes.

- **Bodies** react to the world: a rock that you throw bounces off that wall. The server works them out.
- **Baked physics** is worked out while building and becomes keyframes: a golem falls apart, a chain swings. It costs nothing in the game and looks
  the same on Java and Bedrock, but it goes the way that it was made, over the ground that it was made for.

```python
import math

from mcforall import Model, behavior as b, fx, mat, mod, physics, rig

# A body: a ball of stone that rolls, and bursts when it hits something hard
stone = Model("stone")
ball = stone.bone("ball", pivot=(0, 4.6, 0))
for size in ((8, 8, 8), (9.2, 5.4, 5.6), (5.4, 9.2, 5.4), (5.6, 5.6, 9.2)):
    ball.box(size, mat.color("#77706a"), center=(0, 4.6, 0))
mod.entity("stone", stone, width=0.58, height=0.58,
           behavior=[b.body(shape="ball", material="stone", on_hit=fx.explosion(1.2, strength=5, rubble=3), hit_speed=8)])

# A crate tumbles over its corners, floats, and weighs less than most wood
crate = Model("crate")
crate.bone("crate", pivot=(0, 5, 0)).box((10, 10, 10), mat.color("#8a6a3c", grain=0.2), center=(0, 5, 0))
mod.entity("crate", crate, width=0.62, height=0.62, behavior=[b.body(material=physics.material("wood", density=0.4), life=0)])

# A raft goes along with a stream, and with whoever stands on it
raft = Model("raft")
raft.bone("raft", pivot=(0, 3, 0)).box((30, 6, 30), mat.color("#7a5c36", grain=0.25), center=(0, 3, 0))
mod.entity("raft", raft, width=1.9, height=0.4, behavior=[b.body(shape="model", material=physics.material("wood", density=0.3), life=0, carries=True)])

# A post with a chain that throws stones, and falls over when it dies
post = Model("post")
low = post.bone("low", pivot=(0, 8, 0))
low.box((6, 16, 6), mat.color("#6d5a3f"), center=(0, 8, 0))
top = post.bone("top", pivot=(0, 22, 0))
top.box((7, 12, 7), mat.color("#7d6849"), center=(0, 22, 0))
top.locator("arm", (0, 26, -6))
links = rig.chain(top, "link", [(5, 26 - 3 * i, 0) for i in range(5)])
for i, link in enumerate(links):
    link.box((1.2, 3.4, 2) if i % 2 else (2, 3.4, 1.2), mat.color("#8b9097"), center=(5, 24.5 - 3 * i, 0))

toss = post.clip("toss", 1.2)
toss.rotate("top", {0: (0, 0, 0), 0.5: (-20, 0, 0), 0.65: (18, 0, 0), 1.2: (0, 0, 0)}, ease="smooth").mark("throw", at=0.6)
physics.hang(toss, links)                                          # after the movement that it has to follow
idle = post.clip("idle", 3, loop=True).rotate("top", lambda t: (0, 0, 3 * math.sin(2 * math.pi * t / 3)))
physics.hang(idle, links, wind=(1.5, 0, 0))
death = post.clip("death", 2.5)
physics.collapse(death, [low, top], start=0.2, burst=1)
physics.collapse(post.clip("death_2", 2.5), [low, top], start=0.2, burst=1, seed=4)                              # sometimes this way
physics.collapse(post.clip("death_3", 2.5), [low, top], start=0.2, push=(0, 0, -2), ground={"front": -16})         # over an edge
mod.entity("post", post, width=0.6, height=1.8, behavior=[b.hunt(players="always"), b.throw("toss", "stone", at="arm", speed=15, range=18)])
```

## Bodies

- `b.body(...)` replaces a will of its own. Such an entity falls, bounces, tumbles, rolls, slides on ice, floats and goes along with a stream, and knocks other
  bodies over. They stack: a wall of crates stands until something hits it. It is a [thing](projects.md#creatures-and-things), so it does not turn red or cry out.
- `knockback`: a blow moves it by its weight, from the place where it is hit. A fist makes a small stone jump and a crate tip or slide, and a rock stays where it is. 0 is never,
  3 is three times as hard. `returns=True` sends what flies back to where it came from, as the fire ball of a ghast: [below](#something-to-hit-back). `pushed=True` lets whoever walks into it push it along, as a football.
- `carries=True` lets players and creatures stand on it and go along: a raft on a stream, a lift, a crate that slides. They stand on its hitbox, so make that as large as the thing. The
  hitbox stays level when the thing tilts. Against a wall it slips away from under them.
- `shape`: `"box"` tumbles over its corners and comes to rest on a side, `"ball"` rolls. Both are as large as the hitbox and turn around the middle of it, so
  build the model around that point (`mcfa check` says when it is off). `(width, height, depth)` in blocks is a box of another size: a trunk, a plank. `"model"` takes the
  shape of the model, in at most eight boxes: a table stands on its legs, and a hammer falls on its head. `None` stays upright: then clips have to show the
  movement, `walk` as fast as its `speed` says and `fly` in the air.
- `material` sets the rest: `stone`, `metal`, `wood`, `glass`, `ice`, `dirt`, `flesh`, `rubber`, `slime` or `leaf`. Change one number with
  `b.body(material="stone", bounce=0.4)`, or make your own with `physics.Material(bounce, friction, density, drag)`.
  Something heavy moves less when it is hit, and something lighter than water (density 1) floats.
- **Try numbers in the game**: `/mcfa physics @e[type=my_mod:stone] bounce 0.5` changes those that are there, and without a number it shows what they have.
  `/mcfa push @e[type=my_mod:stone] 0 8 0` gives a blow in blocks per second. Put what you like in the Python source.
- `on_hit` plays an effect, with its damage, when it hits a block or a creature faster than `hit_speed`. The body is gone then.
- `hurt=6` hurts whoever is in its way when it goes faster than `hit_speed`, and throws them aside. It goes on, a little slower. For damage that grows with the speed, with a limit, an effect and more, add
  [`b.collide(...)`](behavior.md#running-into-somebody) instead: `behavior=[b.body(...), b.collide(damage=1, above=6)]`.
- `b.on("hit", over=8, ...)` does anything else when it hits something faster than 8 blocks per second: drop something, turn into another entity, run a command.
- A blow can be heard, louder when it is harder: the sound of the material, or your own with `knock`.
- `b.throw(clip, what, at, speed, range, cooldown, spread)` throws one in an arc that ends at the target, at the clip's mark `throw`.
- At most 64 bodies per world; the oldest goes first. `/mcfa status` counts them.
- For something that only has to stand there, use `mod.scenery`: see [projects](projects.md).

## What hangs, swings and turns

`hang` names a locator that stays where it is, while the rest swings around it.

```python
from mcforall import Model, behavior as b, fx, mat, mod

iron, wood = mat.color("#5b6069", grain=0.2), mat.wood("#a5793f")

# A lamp on its chain: walk into it or hit it, and it swings with its light
lamp = Model("lamp")
hanging = lamp.bone("lamp", (0, 32, 0)).locator("top", (0, 32, 0))
hanging.box((1, 22, 1), iron, center=(0, 21, 0))
hanging.box((6, 8, 6), mat.glow("#ffcf7a"), center=(0, 7, 0))
mod.entity("lamp", lamp, width=0.5, height=2, behavior=[b.body(shape="model", material="metal", hang="top", life=0)], effects=[fx.light("lamp", 13)])

# A door that only turns around its hinge, and closes by itself
door = Model("door")
leaf = door.bone("door", (-8, 16, 0)).locator("hinge", (-8, 16, 0))
leaf.box((16, 32, 2), wood, center=(0, 16, 0))
mod.entity("door", door, width=1, height=2, behavior=[b.body(shape="model", material="wood", hang="hinge", axis="y", spring=0.35, damping=0.4, life=0)])

# A crate that breaks when it falls far
crate = Model("crate")
crate.bone("crate", pivot=(0, 6, 0)).box((12, 12, 12), wood, center=(0, 6, 0))
mod.entity("crate", crate, width=0.75, height=0.75, behavior=[
    b.body(material="wood", life=0), b.on("hit", over=11, effect=fx.rubble(14, size=(0.1, 0.35), block="oak_planks", material="wood"), drop=b.drop("apple", (1, 3)), gone=True)])
```

- `axis`: leave it out and it swings every way. `"x"` is a swing or a wheel, `"y"` a door, `(1, 0, 1)` any other line.
- `spring`: how often per second it wants to swing back: a post that sways, a punching bag on its foot. `damping`: 0 swings on for long, 1 stops at once.
- It hangs where it was put, also after the world is saved. Put it up with `/summon` or `/mcfa spawn` and give its feet the right height: 2 blocks under the ceiling for this lamp.

## Something to hit back

`b.body(returns=True)` is what a ghast throws: who hits it in its flight sends it where they look, as fast as it came. It is theirs from then on, so what `on_hit` does hurts whoever threw it.
An arrow does the same. What lies still or rolls slowly gets the usual blow. With `seeks=60` it bends towards whom it was thrown at, 60 degrees per second, and towards who threw it when it was sent back.

```python
from mcforall import Model, behavior as b, fx, mat, mod

ember = Model("ember")
ember.bone("ball", (0, 4, 0)).box((8, 8, 8), mat.glow("#ff9a3c"), center=(0, 4, 0))
mod.entity("ember", ember, width=0.5, height=0.5, behavior=[b.body(shape="ball", gravity=4, drag=0, life=8, returns=True, on_hit=fx.explosion(2, strength=1, blocks=False), hit_speed=3)])

comet = Model("comet")                                   # shape=None: it does not tumble, its nose goes first
comet.bone("rock", (0, 5, 0)).box((7, 7, 9), mat.glow("#ffb45c"), center=(0, 5, -2)).box((3, 3, 9), mat.glow("#ff6a3c"), center=(0, 5, 7))
mod.entity("comet", comet, width=0.6, height=0.6, behavior=[b.body(shape=None, gravity=4, drag=0, life=8, returns=True, on_hit=fx.explosion(2, strength=1, blocks=False), hit_speed=3)])

imp = Model("imp")
body = imp.bone("body", (0, 0, 0)).box((10, 14, 8), mat.stone("#5a3a34"), center=(0, 7, 0))
arm = body.bone("arm", (6, 12, 0)).box((3, 10, 3), mat.stone("#6e473f"), center=(7, 7, 0)).locator("hand", (7, 2, 0))
imp.clip("toss", 0.8).rotate(arm, {0: (0, 0, 0), 0.3: (120, 0, 0), 0.4: (-70, 0, 0), 0.8: (0, 0, 0)}).mark("throw", 0.4)
mod.entity("imp", imp, width=0.7, height=0.9, health=12, behavior=[b.wander(), b.hunt(), b.throw("toss", "ember", at="hand", speed=14, range=16)])
```

## Blow, pull and whirl

`fx.force(way, speed, radius, seconds, lift, what)` is a part of an effect that moves whatever is near: players on Java and Bedrock, creatures, items, arrows, boats, bodies and rubble.

```python
from mcforall import fx, mod

mod.effect("shock", fx.wave(5) + fx.force("away", 12, radius=6, lift=5))                     # one blow
mod.effect("hole", fx.gather(radius=3, seconds=4) + fx.force("towards", 12, 9, seconds=4) + fx.force("around", 6, 9, seconds=4))
mod.effect("tornado", fx.whirl(radius=2.2, height=7, strength=11))                           # has its forces already
mod.effect("fan", fx.trail("puff", "#ffffff", rate=12) + fx.force("along", 9, radius=6, seconds=2, what=("players", "items")))
```

- `"away"`, `"towards"` and `"around"` the middle, or `"along"` the way of the effect. Together they make new ones.
- `speed` is what it gives in the middle, in blocks per second, less towards the edge. Nothing goes faster by it, however long it lasts, and something heavy gets there later.
- An explosion throws bodies and rubble by itself.

## Rubble

Pieces of blocks that fly away, tumble and lie still. They are only for the eye: they never land as a block or an item.

```python
from mcforall import fx, mod

mod.effect("blast", fx.explosion(3, rubble=8))                                             # what lies around it, in sizes that fit
mod.effect("window", fx.rubble(20, size=(0.08, 0.3), block="glass", material="glass", rough=0.8, spread=70, speed=5))
mod.effect("wall", fx.explosion(4, rubble=fx.Rubble(12, size=(0.3, 1.0), spin=300, speed=11, life=8)))
```

- `size` in blocks: one number, or the smallest and the largest. `rough`: 0 are cubes, 0.8 splinters. `spin`: degrees per second.
- `spread`: 0 is one line, 180 every way. `block`: leave it out for the blocks around the place. `dust=False` for no dust and knocks.
- `fx.rubble` also works in a clip, for a stomp or a blow: the pieces fly where the locator looks.
- At most 64 pieces per effect and 160 in a world; the oldest goes first.

## Baked physics

Call these last: they go on from what the clip already does.

- `physics.collapse(clip, bones, start, push, burst, spin, ...)`: every bone in the list comes loose and falls. Bones that are not in it stay with their parent. Leave `bones` out to let all of it fall apart; `keep=["*_eye"]` names what still stays on its parent then.
- `physics.ragdoll(clip, bones, start, bend, ...)`: the same, but joints hold. `bend` is how far one can turn.
- `physics.hang(clip, chain, stiffness, damping, wind, gusts, floor)`: a chain, a tail or a strip of cloth that follows its first bone. In a loop it ends as it
  starts. For a flag or a cape, hang a few chains next to each other with `stiffness=0.2`.
- `seed` gives another fall. Look at the sheet of the clip and pick one that you like. To die in more than one way, make clips named `death`, `death_2`, `death_3`: the game takes one at random. The
  same goes for `hurt`.
- Pieces have flat ground at height 0 and roughly keep out of each other. `ground={"front": -16}` makes one side lower or higher, in pixels (`mcfa preview` draws that ground), and the game chooses the clip whose ground looks most
  like the blocks around who dies. So one more clip that falls over an edge is enough for stairs, a ledge and a cliff.
