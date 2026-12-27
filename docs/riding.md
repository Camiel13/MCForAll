# Riding and flying

`b.ride` makes a creature a mount: a saddle on it, then an empty hand climbs on. With `b.fly` it also flies, alone and under a rider.

```python
from mcforall import Model, behavior as b, mat, mod

moth = Model("moth")
body = moth.bone("body", pivot=(0, 10, 0))
body.box((8, 6, 14), mat.color("#8c7a5b"), center=(0, 10, 0))
body.locator("saddle", (0, 14, 1))
head = body.bone("head", pivot=(0, 11, -7))
head.box((6, 5, 5), mat.color("#6e5f45"), center=(0, 11, -9.5))
for side, x in (("left", 1), ("right", -1)):
    wing = body.bone(f"{side}_wing", pivot=(4 * x, 12, -1))
    wing.box((14, 1, 10), mat.color("#d9c9a3"), center=(11 * x, 12, 0))
    leg = body.bone(f"{side}_leg", pivot=(2 * x, 7, 0))
    leg.box((2, 7, 2), mat.color("#4a3f2e"), center=(2 * x, 3.5, 0))


def flap(clip, length, angle):
    clip.rotate("left_wing", {0: (0, 0, -angle), length / 2: (0, 0, angle), length: (0, 0, -angle)}, ease="smooth")
    clip.rotate("right_wing", {0: (0, 0, angle), length / 2: (0, 0, -angle), length: (0, 0, angle)}, ease="smooth")
    return clip


moth.clip("idle", 2, loop=True).rotate("head", {0: (0, 0, 0), 1: (3, 0, 0), 2: (0, 0, 0)}, ease="smooth")
walk = moth.clip("walk", 0.8, loop=True)
walk.rotate("left_leg", {0: (25, 0, 0), 0.4: (-25, 0, 0), 0.8: (25, 0, 0)}, ease="smooth")
walk.rotate("right_leg", {0: (-25, 0, 0), 0.4: (25, 0, 0), 0.8: (-25, 0, 0)}, ease="smooth")
flap(moth.clip("fly", 0.6, loop=True), 0.6, 35)
flap(moth.clip("hover", 0.5, loop=True), 0.5, 45)
flap(moth.clip("takeoff", 1), 0.5, 50).mark("lift", at=0.4)
flap(moth.clip("land", 1), 0.5, 40).mark("touch", at=0.8)

mod.entity(
    "moth", moth, width=1.4, height=1.2, health=40, speed=0.25, seats="saddle",
    behavior=[b.wander(fly=0.2), b.fly(takeoff="takeoff", land="land", speed=9, low=3, high=10), b.ride(walk=5, fly=12)],
)
```

## Keys

| Java | What it does |
|---|---|
| W / S | walk forward or back; in the air fly where you look, or sink and land near the ground; in water swim where you look |
| mouse | turn; the head looks where you look |
| space | take off, and climb in the air; breaks off a landing |
| sprint | faster |
| left click | the `attack` clip of `b.ride`, such as a fire breath |
| shift | get off |

Bedrock players steer with the same input that Geyser passes on: the stick or touch pad moves, jump climbs, sneak gets off. Their game says how to get off, in
English, German, Spanish, French, Italian, Dutch or Portuguese. That has not been tried on a phone yet.

## How it works

- The server moves the creature from the rider's keys; the client never decides where it goes, so nobody can fly it into a wall.
- `b.ride(item, walk, fly, turn, attack, swim)`: `item` is what makes it rideable (`None`: no saddle needed), `walk` and `fly` are blocks per
  second, `turn` degrees per second. Whoever saddled it is trusted: it never attacks that player.
- The rider sits on the locator in `seats`, which moves with the animation.
- Saddling it plays a sound with a few green sparks and switches the flag `saddled` on. Give the saddle bone `visible_when="saddled"` and
  it shows from then on, on both platforms: see [models](models.md).
- Getting off in the air, by shift or because the creature dies, gives slow falling. Getting off while it lands lets it finish the
  landing. Logging out takes the creature along, logging in brings it back with the rider. Dying or going to another world leaves it
  where it is.
- In a fight, `b.fight(air=0.6, height=(5, 9))` says how much of it it spends in the air and how high; see [how it fights](behavior.md#how-it-fights).
- Its nose points where it flies: it turns in curves, at most `turn` degrees per second, and hangs still for a moment to aim. `drift=True` is for what goes any way without turning, such as a ghost or a drone.
- Flying alone: `b.fly` keeps `low` to `high` blocks above the ground, climbs over walls and lands only on dry ground. Left alone in the air it comes down after 35
  seconds; above water it first flies back to where it last saw dry ground, and above the void it never comes down. `/mcfa fly @e up`
  and `/mcfa go @e x y z` steer it from a command, for tests and maps.
