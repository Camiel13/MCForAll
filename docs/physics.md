# Physics

Two kinds, for two purposes.

- **Bodies** react to the world: a rock that you throw bounces off that wall. The server works them out.
- **Baked physics** is worked out while building and becomes keyframes: a golem falls apart, a chain swings. It costs nothing in the game and looks
  the same on Java and Bedrock, but it always goes the same way, over flat ground.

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
mod.entity("post", post, width=0.6, height=1.8, behavior=[b.hunt(players="always"), b.throw("toss", "stone", at="arm", speed=15, range=18)])
```

## Bodies

- `b.body(material, shape, bounce, friction, density, drag, gravity, life, on_hit, hit_speed)` replaces a will of its own. Such an entity falls, bounces,
  tumbles, rolls, lies still, moves when somebody hits it or walks into it, and pushes other bodies.
- `shape`: `"box"` tumbles over its corners and comes to rest on a side, `"ball"` rolls. Both are as large as the hitbox and turn around the middle of it, so
  build the model around that point (`mcfa check` says when it is off). `None` stays upright: then clips have to show the movement, `walk` as fast as its
  `speed` says and `fly` in the air.
- `material` sets the rest: `stone`, `metal`, `wood`, `glass`, `ice`, `dirt`, `flesh`, `rubber`, `slime` or `leaf`. Change one number with
  `b.body(material="stone", bounce=0.4)`, or make your own with `physics.Material(bounce, friction, density, drag)`.
  Something heavy moves less when it is hit, and something lighter than water (density 1) floats.
- **Try numbers in the game**: `/mcfa physics @e[type=my_mod:stone] bounce 0.5` changes those that are there, and without a number it shows what they have.
  `/mcfa push @e[type=my_mod:stone] 0 8 0` gives a blow in blocks per second. Put what you like in the Python source.
- `on_hit` plays an effect, with its damage, when it hits a block or a creature faster than `hit_speed`. The body is gone then.
- `b.throw(clip, what, at, speed, range, cooldown, spread)` throws one in an arc that ends at the target, at the clip's mark `throw`.
- At most 64 bodies per world; the oldest goes first. `/mcfa status` counts them.
- For something that only has to stand there, use `mod.scenery`: see [projects](projects.md).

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

- `physics.collapse(clip, bones, start, push, burst, spin, ...)`: every bone in the list comes loose and falls. Bones that are not in it stay with their parent.
- `physics.ragdoll(clip, bones, start, bend, ...)`: the same, but joints hold. `bend` is how far one can turn.
- `physics.hang(clip, chain, stiffness, damping, wind, gusts, floor)`: a chain, a tail or a strip of cloth that follows its first bone. In a loop it ends as it
  starts. For a flag or a cape, hang a few chains next to each other with `stiffness=0.2`.
- `seed` gives another fall. Look at the sheet of the clip and pick one that you like.
- Pieces have flat ground at height 0 and roughly keep out of each other. On a slope they float or sink; keep a death clip short.
