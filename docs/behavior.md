# Behavior and hitboxes

A creature does what its `behavior` list says. Each entry is a building block that the server runs. Attacks hurt at the moment a clip marks,
from a locator, so damage lands where and when the player sees it.

```python
from mcforall import Model, behavior as b, mat, mod

boar = Model("boar")
body = boar.bone("body", pivot=(0, 8, 0))
body.box((10, 8, 16), mat.color("#6b4a32"), center=(0, 9, 0))
head = body.bone("head", pivot=(0, 10, -8))
head.box((8, 7, 7), mat.color("#7a5438"), center=(0, 10, -11))
head.locator("snout", (0, 9, -15))
for side, x in (("left", 3), ("right", -3)):
    for end, z in (("front", -5), ("back", 5)):
        leg = body.bone(f"{end}_{side}_leg", pivot=(x, 5, z))
        leg.box((3, 5, 3), mat.color("#4f3624"), center=(x, 2.5, z))

boar.clip("idle", 2, loop=True).rotate("head", {0: (0, 0, 0), 1: (4, 0, 0), 2: (0, 0, 0)}, ease="smooth")
walk = boar.clip("walk", 1, loop=True)
for leg, swing in (("front_left_leg", 25), ("back_right_leg", 25), ("front_right_leg", -25), ("back_left_leg", -25)):
    walk.rotate(leg, {0: (swing, 0, 0), 0.5: (-swing, 0, 0), 1: (swing, 0, 0)}, ease="smooth")
boar.clip("gore", 1).rotate("head", {0: (0, 0, 0), 0.35: (-20, 0, 0), 0.5: (25, 0, 0), 1: (0, 0, 0)}, ease="smooth").mark("hit", at=0.5)

mod.entity(
    "boar", boar, width=1.0, height=1.1, health=30, speed=0.28,
    behavior=[b.wander(), b.hunt(players="hurt"), b.melee("gore", damage=5, reach=1.6, at="snout", knockback=1)],
    hitboxes=[b.hitbox("head", head, damage=1.5)],
)
```

## Building blocks

Most of them take `when="angry"` or `when="!angry"`: they only choose something while that flag is on or off. Two attacks can share one clip that way, and only the one that began does its work. `when="fed>=3"` asks for a number that it remembers. See [world.md](world.md) for what changes them.

- `b.wander(speed=1, fly=0)` strolls and looks around. With `fly` (0 to 1) and `b.fly(...)` it sometimes takes off and flies a round.
- `b.hunt(players="hurt", also=[])` chooses targets: `"hurt"` only who hurt it, `"always"` every player nearby, `"never"` nobody; `also` names other kinds.
- `b.melee(clip, damage, reach, at, cooldown, knockback)` hurts all in reach of locator `at`, with line of sight, at the clip's mark `hit`.
- `b.breath(clip, damage, range, angle, at, burn, cooldown)` hurts in a cone from `at` every 4 ticks between the marks `fire` and `stop`;
  `burn` sets victims alight. Put the effect on the same clip (`clip.effect(...)`), so fire and damage match.
- `b.swim(speed, turn, surface, sink, land)`: swimming, under water or on top of it: see [in the water](world.md#in-the-water).
- `b.fly(takeoff, land, speed, turn, low, high)`: flying, see [riding.md](riding.md). The takeoff clip marks `lift`, the land clip `touch`.
- `b.ride(...)`: a saddle and keys, see [riding.md](riding.md).
- `b.throw(clip, what, at, speed, range, cooldown, spread)` throws another entity at the mark `throw`, and `b.body(...)` gives such a thing
  physics instead of a will: see [physics](physics.md).
- `b.attack(clip, b.at(mark, ...), ...)`: an attack of your own, made of steps: [below](#an-attack-of-your-own).
- `inflict=("poison", 5, 2)` on `b.melee` and `b.breath`: an effect of the game for who it hits, with seconds and level.
- `b.on(event, ...)`: when something happens, do that. With a clip that belongs in one place, such as waking up or a roar, `stay=True` keeps it there until the clip ends. `b.flee`, `b.lure`, `b.tame`, `b.breed`, `b.talk`, `b.trade` and `b.boss`: see [world.md](world.md).
- `b.home`, `b.herd` and `b.guard`: a place or a round of its own, a group with a leader, and others that it protects: see [world.md](world.md#a-home-a-herd-and-a-guard).
- Clips named `hurt` and `death` play by themselves; with `death_2`, `death_3` and so on it is one of them, see [baked physics](physics.md#baked-physics). `on_death="blast"` plays an effect when the body is gone.

With attacks, the creature picks the first one that is ready and fits the distance: close ones when close, a breath from further away.
It never hurts its own rider, or a player it trusts (the one who saddled it).

## An attack of your own

`b.attack(clip, *steps)` is an attack that you put together yourself. A step, `b.at(mark, ...)`, says what happens at a mark of the clip, with the same words as
[items](items.md): an effect, damage, a push, something that is thrown or called, a jump. So the clip decides when, and the steps decide what.

```python
from mcforall import Model, arms, attack, behavior as b, fx, gait, life, mat, mod, rig, shape, sound

ROCK, GEM = mat.over(mat.stone("#6f7680"), mat.leaves("#4f7a3a"), size=3), mat.crystal("#59e0c8")
m = Model("idol")
body = m.bone("body", pivot=(0, 14, 0))
shape.loft(body, [((0, 13, 0), 9, 7), ((0, 19, 0), 15, 10), ((0, 26, 0), 13, 9)], ROCK)
shape.round(body, (5, 5, 3), mat.glow(GEM, 0.8), center=(0, 21, -5)).locator("gem", (0, 21, -7))
head = body.bone("head", pivot=(0, 26, -1))
shape.round(head, (9, 8, 8), ROCK, center=(0, 30, -2))
shape.eyes(head, (2, 1.4), mat.glow("#7ff5e0"), ROCK, at=(2.2, 30, -6), brow=15)
arm = rig.arm(body, "left_arm", [(8.5, 24, 0), (11, 17, 1), (11, 10, -2)]).dress([(5, 5), (6, 6)], ROCK)
shape.round(arm.bones[-1], (7, 6, 7), ROCK, center=(11, 8.5, -2))
leg = rig.leg(m, "left_leg", [(4, 12, 0), (4, 2, 0)]).dress([(5.5, 6)], ROCK)
leg.bones[-1].box((6.5, 2, 8), ROCK, center=(4, 1, -0.5))
both, legs = [arm, arm.mirrored()], [leg, leg.mirrored()]
body.touches("left_leg_upper", "right_leg_upper")

idle = m.clip("idle", 4, loop=True)
life.breathe(idle, body)
walk = m.clip("walk", 1, loop=True, speed=1.1)
gait.body(walk, body, bob=0.6, roll=3)
gait.walk(walk, legs, lift=2)
arms.swing(walk, both, 20)

# It jumps on its enemy, and the ground shakes where it comes down
slam = m.clip("slam", 1.6).mark("up", 0.4).mark("down", 1.0)
s = attack.Strike(slam, 0.4, 1.0, hold=0.2)
slam.rotate(body, s((-12, 0, 0), (18, 0, 0))).move(body, {0: (0, 0, 0), 0.35: (0, -1, 0), 0.5: (0, 0, 0), 1: (0, 0, 0), 1.1: (0, -1, 0), 1.6: (0, 0, 0)})
for one in both:
    slam.rotate(one.bones[0], s((-150, 0, 0), (-50, 0, 0)))

# A beam from the gem, that burns for as long as the clip says
beam = m.clip("beam", 2.2).mark("on", 0.8).mark("off", 1.8)
beam.rotate(body, {0: (0, 0, 0), 0.8: (-8, 0, 0), 1.8: (-8, 0, 0), 2.2: (0, 0, 0)}, ease="smooth").effect(fx.gather("#59e0c8", seconds=0.7), "gem", 0.1)

# Rocks out of the sky, where its enemy stood when it began
call = m.clip("call", 2).mark("aim", 0.2).mark("fall", 1.2)
for one in both:
    call.rotate(one.bones[0], attack.Strike(call, 0.6, 1.2)((-160, 0, 0), (-30, 0, 0)))

mod.entity("idol", m, width=1.1, height=2.1, health=60, speed=0.17, takes={"projectile": 0.5}, behavior=[
    b.wander(), b.hunt(), b.on("low", flag="angry", sound=sound.roar(0.8)), b.on("calm", flag="!angry"),
    b.attack("slam", b.at("up", leap=True, until="down"),
             b.at("down", radius=3.5, damage=8, push=9, lift=7, effect=fx.wave(3.5) + fx.rubble(2), sound=sound.hit("stone", 3)), range=(3, 10), cooldown=4),
    b.attack("beam", b.at("on", until="off", every=0.2, ray=fx.burst("glow", "#59e0c8", 1, size=0.3, speed=0.2, life=0.2), damage=2, burn=1), at="gem", range=(4, 16), cooldown=6),
    b.attack("call", b.at("aim", to="spot", effect=fx.warn(2, 1, "#59e0c8")),
             b.at("fall", to="spot", radius=2, damage=9, inflict=("slowness", 3, 2), effect=fx.explosion(1.5, "soul")), range=(0, 20), cooldown=9, when="angry")])
```

- **For whom**: `to="target"` is its enemy, when there is no wall in between; `"self"` is itself; `"spot"` is where its enemy stood when the clip began, so who keeps
  moving gets away. With `radius` it is for everyone around that place.
- **How long**: `until="off"` goes on up to that mark. With `every=0.2` all of it happens again and again; without it, whoever comes within `radius` in the meantime is touched once.
- **How it moves**: `leap=True` comes down at its enemy exactly at the mark `until`; `dash=12` runs at 12 blocks per second to where its enemy was; `teleport=True` appears behind
  its enemy.

**Warn first.** A blow that nobody can see coming is not fair. `fx.warn(radius, seconds)` draws a dark shape with a bright edge on the ground that fills up, and is full when the blow
lands: put it on a mark that is `seconds` before that one. `lane=(8, 2)` is a strip ahead for a charge or a beam, `cone=(6, 60)` for a breath or a sweep; those go where the creature
looks, so use them with `to="self"`.

Some that work:

| Idea | Steps |
|---|---|
| charge | `at("aim", to="self", effect=fx.warn(seconds=0.8, lane=(9, 2)))`, `at("go", until="stop", dash=12, radius=1.5, damage=7, push=14, lift=5)` |
| volley | `at(["one", "two", "three"], throw="arrow", speed=40, spread=4)` |
| pull closer | `at("pull", push=-14, lift=4, ray=...)` |
| call for help | `at("call", summon="minion", count=3, most=6)` |
| shield or rage | `at("roar", to="self", inflict=[("resistance", 6, 2), ("speed", 6)], flag="angry")` |
| blink and stab | `at("gone", teleport=True, effect=...)`, `at("stab", radius=2, damage=6)` |

What the clip shows, such as smoke from a mouth, stays in the clip: `clip.effect(...)`.

## Hitboxes

`b.hitbox(name, bones, damage)` gives each bone its own box, which follows the animation; `damage` multiplies the damage there. A chain
(`b.hitbox("tail", tail)`) gives one box per bone. A box covers the cubes of its bone and of the bones below it that no other hitbox takes;
the rest of the creature is its main box, with factor 1. Boxes are equal at every detail level: they are measured on `standard`.

Bedrock players hit the main box. The server then finds the part along the player's view, so a head shot still counts double; Geyser also
gets the boxes, at rest, to show.

## Your own behavior

A building block in Java is a class with `tick`, `mark` (a clip mark passed) and `save`/`load`, registered by name:

```java
Behaviors.register("my_mod:dig", (mob, params) -> new Dig(mob, params.number("speed", 1)));
```

In Python it is `b.java("my_mod:dig", speed=2)`. `mcfa check` reports unknown clips, locators and marks of the built-in ones.
