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
- `b.collide(damage, above, most, push, who, hitbox, cooldown)` hurts whoever it runs into, more when it goes faster: [below](#running-into-somebody).
- `b.attack(clip, b.at(mark, ...), ...)`: an attack of your own, made of steps: [below](#an-attack-of-your-own).
- `inflict=("poison", 5, 2)` on `b.melee` and `b.breath`: an effect of the game for who it hits, with seconds and level.
- `b.on(event, ...)`: when something happens, do that. With a clip that belongs in one place, such as waking up or a roar, `stay=True` keeps it there until the clip ends. `b.flee`, `b.lure`, `b.tame`, `b.breed`, `b.talk`, `b.trade` and `b.boss`: see [world.md](world.md).
- `b.home`, `b.herd` and `b.guard`: a place or a round of its own, a group with a leader, and others that it protects: see [world.md](world.md#a-home-a-herd-and-a-guard).
- Clips named `hurt` and `death` play by themselves; with `death_2`, `death_3` and so on it is one of them, see [baked physics](physics.md#baked-physics). `on_death="blast"` plays an effect when the body is gone.

With attacks, the creature picks the first one that is ready and fits the distance: close ones when close, a breath from further away.
It never hurts its own rider, or a player it trusts (the one who saddled it).

## Trying its logic without the game

Flags, numbers, conditions, clicks and conversations together decide what can ever happen. `mcfa logic` goes through all of it, in every order in which players and events can come, and prints the shortest way to each reaction, phase, page and answer:

```text
$ mcfa logic miller
entity miller: 12 states
  on('used') with gem, when fed<3   at once
  on('when') fed>=3                 used with gem 3 times
  melee, when angry                 NEVER
  talk with empty                   at once
    page 'hello'                    used with empty
      choice('A favor?'), when full used with gem 3 times, when fed>=3, used with empty
  warn: melee never happens: 'angry' is never on
    fix: something has to turn it on first: flag="angry"
```

Read it as a script: is this the order in which a player should find it? The mistakes also come out of `mcfa look`, `mcfa check` and `mcfa build`:

- a phase, an attack or a reaction whose condition can never be true, with how far a number does come;
- a click that something before it in the list always takes;
- a page where nobody can come, an answer that is never there, a page that can be left without any answer, and a conversation without an end;
- two offers of shops in this mod that make something out of nothing together.

It knows what *can* happen, and not whether it will. Seconds, chance, distance, who wins a fight, and whether a player understands it only show in the game: [tests of your own](lab.md#tests-of-your-own) are for that. What Java of another mod or
somebody with `/mcfa flag` does it cannot know either, and about a creature with thousands of states, such as one that counts to a thousand, it says that it is too much.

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

## Running into somebody

`b.collide(...)` makes a collision hurt: a rock that a golem throws, a ram that charges, a ball on a chain. Only what has it does so. Walking creatures and crates that lie around do nothing to anybody.

```python
from mcforall import Model, behavior as b, fx, mat, mod

STONE, WOOL, HORN = mat.stone("#7a7d80"), mat.color("#d8cfbd", grain=0.2), mat.color("#5b4a36")

# A rock: at 16 blocks per second it takes (16 - 6) x 1 = 10 points, and a tap takes nothing
rock = Model("rock")
rock.bone("rock", pivot=(0, 5, 0)).box((10, 10, 10), STONE, center=(0, 5, 0))
mod.entity("rock", rock, width=0.62, height=0.62, behavior=[
    b.body(shape="ball", material="stone", life=10), b.collide(damage=1, above=6, most=16, push=0.8, effect=fx.burst("smoke", "#8a8d90", 8))])

golem = Model("golem")
body = golem.bone("body", pivot=(0, 12, 0))
body.box((14, 16, 10), STONE, center=(0, 20, 0))
arm = body.bone("arm", pivot=(0, 27, 0))
arm.box((22, 5, 5), STONE, center=(0, 27, 0))
arm.box((5, 14, 5), STONE, center=(9, 20, 0)).box((5, 14, 5), STONE, center=(-9, 20, 0))
arm.locator("hands", (0, 12, -4))
for side, x in (("left", 4), ("right", -4)):
    golem.bone(f"{side}_leg", pivot=(x, 12, 0)).box((5, 12, 6), STONE, center=(x, 6, 0)).touches("body")
walk = golem.clip("walk", 1.2, loop=True, speed=1)
for leg, swing in zip(("left_leg", "right_leg"), (22, -22)):
    walk.rotate(leg, {0: (swing, 0, 0), 0.6: (-swing, 0, 0), 1.2: (swing, 0, 0)}, ease="smooth")
golem.clip("toss", 1.4).rotate("arm", {0: (0, 0, 0), 0.6: (-170, 0, 0), 0.8: (-60, 0, 0), 1.4: (0, 0, 0)}, ease="smooth").mark("throw", at=0.7)
mod.entity("golem", golem, width=1.2, height=1.9, health=50, speed=0.2, behavior=[
    b.wander(), b.hunt(), b.throw("toss", "rock", at="hands", speed=20, range=18)])

# A ram: only its horns, and only while it charges
ram = Model("ram")
trunk = ram.bone("trunk", pivot=(0, 9, 0))
trunk.box((9, 9, 15), WOOL, center=(0, 11, 0))
head = trunk.bone("head", pivot=(0, 13, -7))
head.box((6, 6, 6), WOOL, center=(0, 14, -10))
horns = head.bone("horns", pivot=(0, 16, -12))
horns.box((12, 4, 4), HORN, center=(0, 15, -13))
for side, x in (("left", 3), ("right", -3)):
    for end, z in (("front", -5), ("back", 5)):
        ram.bone(f"{end}_{side}_leg", pivot=(x, 7, z)).box((3, 7, 3), HORN, center=(x, 3.5, z))
ram.clip("charge", 2).mark("aim", 0.1).mark("go", 0.9).mark("stop", 1.7).rotate("head", {0: (0, 0, 0), 0.6: (35, 0, 0), 1.7: (35, 0, 0), 2: (0, 0, 0)}, ease="smooth")
mod.entity("ram", ram, width=0.9, height=1.1, health=20, behavior=[
    b.wander(), b.hunt(),
    b.attack("charge", b.at("aim", to="self", effect=fx.warn(seconds=0.8, lane=(9, 2))), b.at("go", until="stop", dash=13, flag="charging"), b.at("stop", flag="!charging"), range=(3, 9), cooldown=4),
    b.collide(damage=0.8, above=7, most=12, push=1, hitbox="horns", when="charging")], hitboxes=[b.hitbox("horns", horns)])
```

- **How much**: `damage` points for every block per second above `above`, up to `most`. The speed is that of the two together: running away helps, and running into it is worse. As with any
  blow of a creature, a player takes less on easy and more on hard, and armor and a shield help.
- **When**: only while it goes faster than `above` itself. Somebody who runs into a thing that stands still is not hurt. A player walks 4.3 blocks per second and sprints 5.6, so with `above=6` nobody is hurt by what
  only walks. `when="charging"` asks for a flag as well.
- **What counts**: its whole body, or with `hitbox="horns"` only those hitboxes. Then the speed of that bone counts, so a tail that sweeps around hits while the creature stands still.
- **For whom**: `who="players"` or `"creatures"`, or everybody. Not who threw it, riders, friends, and creatures of its own mod that it does not fight. The same one is hit again after `cooldown` seconds.
- `push` is the share of the speed that they get. A light body gives less of it and is stopped, a heavy one goes on. `burn`, `inflict`, `effect` and `sound` as in an attack; `b.on("hit", over=8, ...)` for anything else.
- **What it costs**: a server looks for others only in the ticks in which it is that fast, and only close around it. However fast it goes, it does not pass through somebody without hitting.
- It is not a wall: nobody stands on it or is stopped by it. For that there is `b.body(carries=True)`, see [physics](physics.md#bodies).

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

In Python it is `b.java("my_mod:dig", speed=2)`. `mcfa check` reports unknown clips, locators, marks and names of the built-in ones, and wrong commands in `run=`.
