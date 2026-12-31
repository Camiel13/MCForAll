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

- `b.wander(speed=1, fly=0)` strolls and looks around. `speed` here, in `flee`, `home`, `herd` and `me.go` is times its walking speed: 2 is twice as fast. An animal strolls slower than it can: `speed=0.6` looks calm, and leaves its [clip `run`](clips.md#walking-running-and-legs-in-the-water) for the hunt. With `fly` (0 to 1) and `b.fly(...)` it sometimes takes off and flies a round.
- `b.hunt(players="hurt", also=[])` chooses targets: `"hurt"` only who hurt it, `"always"` every player nearby, `"never"` nobody; `also` names other kinds.
- `b.melee(clip, damage, reach, at, cooldown, knockback)` hurts all in reach of locator `at`, with line of sight, at the clip's mark `hit`.
- `b.breath(clip, damage, range, angle, at, burn, cooldown)` hurts in a cone from `at` every 4 ticks between the marks `fire` and `stop`;
  `burn` sets victims alight. Put the effect on the same clip (`clip.effect(...)`), so fire and damage match.
- `b.swim(speed, turn, surface, sink, land, liquid)`: swimming, under water, on top of it, or in lava: see [in the water](world.md#in-the-water).
- `b.fly(takeoff, land, speed, turn, low, high)`: flying, see [riding.md](riding.md). The takeoff clip marks `lift`, the land clip `touch`. It feels for walls beside its wings, as wide as they are in the clips `fly` and `hover`: it goes to the side with room, over what is too narrow, and lands where it has the most room. A looping clip `narrow` with its wings drawn in is for where there is no other way. With a looping clip `plunge` it comes down first when it dies in the air, on flat ground nearby, and its clip `death` begins when it lies there.
- `b.ride(...)`: a saddle and keys, see [riding.md](riding.md).
- `b.throw(clip, what, at, speed, range, cooldown, spread)` throws another entity at the mark `throw`, and `b.body(...)` gives such a thing
  physics instead of a will: see [physics](physics.md).
- `b.crowd(more=0.75)`: a boss that is a match for one player and for ten: the more of them take part, the less a blow takes off. The bar does not jump when somebody comes, and everybody's blows count.
- `b.toughen(after=4, within=1.5, to=0.25)`: who hits it many times in a row gets less out of that: see [below](#it-takes-hold-and-does-not-let-itself-be-beaten).
- `b.might(pierce=0.5, most=0.85)`: how hard all that comes from it lands: partly through armor, and never enough to kill who is unhurt: see [below](#harder-to-get-away-from).
- `b.peace("enderman")`: those never fight it and it never hurts them, also not by accident. For a boss that shares its home with monsters of the game. A thing works too: with `b.peace("end_crystal")` its own blasts do not break the crystals that heal it.
- `b.feed("end_crystal", heal=2)`: it draws strength from something near until somebody breaks that, a crystal, a totem or a priest: see [below](#what-gives-it-strength).
- `b.count("end_crystal", "crystals", within=90)` and `b.bar("Crystals {crystals}/10", "crystals", 10)`: how many of something are left, on the screen of everybody near: see [below](#what-gives-it-strength).
- `b.collide(damage, above, most, push, who, hitbox, cooldown)` hurts whoever it runs into, more when it goes faster: [below](#running-into-somebody).
- `b.attack(clip, b.at(mark, ...), ...)`: an attack of your own, made of steps: [below](#an-attack-of-your-own).
- `inflict=("poison", 5, 2)` on `b.melee` and `b.breath`: an effect of the game for who it hits, with seconds and level.
- `b.on(event, ...)`: when something happens, do that. With a clip that belongs in one place, such as waking up or a roar, `stay=True` keeps it there until the clip ends. `b.flee`, `b.lure`, `b.tame`, `b.breed`, `b.talk`, `b.trade` and `b.boss`: see [world.md](world.md).
- `b.home`, `b.herd` and `b.guard`: a place or a round of its own, a group with a leader, and others that it protects: see [world.md](world.md#a-home-a-herd-and-a-guard).
- Clips named `hurt` and `death` play by themselves; with `death_2`, `death_3` and so on it is one of them, see [baked physics](physics.md#baked-physics). `on_death="blast"` plays an effect when the body is gone, instead of the small cloud of the game; `on_death=False` with a clip named `death` shows neither, for what fades or sinks away.

With attacks, the creature chooses which one it wants to do next and goes to where that works: closer, further away, or up in the air. See [how it fights](#how-it-fights).
It never hurts its own rider, or a player it trusts (the one who saddled it).

## How it fights

A creature with attacks and `b.hunt()` fights well without any setting. It chooses its next attack by what suits the moment and by what it did not do for a while, walks or flies to where that one works, does it, takes a breath,
and moves around its enemy in the meantime. Somebody small is quick and circles, somebody large takes its time, who only reaches far keeps its distance, and who can fly spends part of the fight in the air. When it gets no
further it goes around, jumps, or flies.

A blow begins out of its walk, and it steps in until that lands. A shot goes on while it walks around its enemy, when the clip leaves its legs alone; give the clip legs, with `gait.stand` for example, and it
stands still for it. An attack that shows something at its own feet (`to="self"`, `at="feet"`), such as a cone or a ring that warns, stays there and
no longer turns along from that mark on: who steps out of what is drawn, is safe. It looks straight at its enemy before it begins. `stays=True` on `b.attack` does the same without a drawing, for a blow
that its clip announces.

`b.fight(...)` changes that. Everything that you leave out stays as fits its body.

```python
from mcforall import Model, behavior as b, fx, mat, mod

m = Model("harrier")
body = m.bone("body", pivot=(0, 8, 0))
body.box((6, 6, 12), mat.color("#7a4b2a"), center=(0, 8, 0))
head = body.bone("head", pivot=(0, 10, -6))
head.box((5, 5, 5), mat.color("#e8d8b0"), center=(0, 11, -8))
head.locator("beak", (0, 10, -11))
for side, x in (("left", 1), ("right", -1)):
    wing = body.bone(f"{side}_wing", pivot=(3 * x, 10, 0))
    wing.box((12, 1, 8), mat.color("#5c3820"), center=(9 * x, 10, 0))
    leg = body.bone(f"{side}_leg", pivot=(2 * x, 5, 1))
    leg.box((1, 5, 1), mat.color("#d9a441"), center=(2 * x, 2.5, 1))

m.clip("idle", 2, loop=True).rotate("head", {0: (0, 0, 0), 1: (5, 0, 0), 2: (0, 0, 0)}, ease="smooth")
walk, fly = m.clip("walk", 0.6, loop=True), m.clip("fly", 0.6, loop=True)
for side, x in (("left", 1), ("right", -1)):
    walk.rotate(f"{side}_leg", {0: (25 * x, 0, 0), 0.3: (-25 * x, 0, 0), 0.6: (25 * x, 0, 0)}, ease="smooth")
    fly.rotate(f"{side}_wing", {0: (0, 0, 30 * x), 0.3: (0, 0, -30 * x), 0.6: (0, 0, 30 * x)}, ease="smooth")
m.clip("peck", 0.7).rotate("head", {0: (0, 0, 0), 0.25: (-25, 0, 0), 0.35: (35, 0, 0), 0.7: (0, 0, 0)}, ease="smooth").mark("hit", 0.35)
m.clip("stoop", 1.6).rotate("body", {0: (0, 0, 0), 0.4: (-20, 0, 0), 0.7: (35, 0, 0), 1.2: (0, 0, 0)}, ease="smooth").mark("go", 0.5).mark("land", 1.1)
m.clip("crash", 3.4).rotate("body", {0: (0, 0, 0), 0.6: (-25, 0, 0), 1.1: (50, 0, 0), 1.6: (40, 0, 0), 2.8: (35, 0, 0), 3.4: (0, 0, 0)}, ease="smooth").mark("up", 0.1).mark("drop", 0.9).mark("land", 1.5)
m.clip("feathers", 1).rotate("body", {0: (0, 0, 0), 0.4: (-20, 0, 0), 1: (0, 0, 0)}, ease="smooth").mark("hit", 0.5)

mod.entity("harrier", m, width=0.9, height=0.9, health=40, speed=0.25, behavior=[
    b.wander(fly=0.4), b.hunt(), b.fly(speed=11, low=4, high=9),
    b.fight("swoop", when="angry"), b.fight("skirmish", air=0.5, area=24),
    b.on("low", flag="angry"), b.on("calm", flag="!angry"),
    b.melee("peck", damage=3, reach=1.5, at="beak", weight=2, where="ground"),
    b.attack("stoop", b.at("go", leap=True, until="land"), b.at("land", radius=2, damage=6, push=6, effect=fx.wave(2)), range=(5, 18), cooldown=6, where="air"),
    b.attack("crash", b.at("up", climb=5, until="drop"), b.at("up", to="spot", effect=fx.warn(2.5, seconds=1.4)), b.at("drop", leap=True, to="spot", until="land"),
             b.at("land", fly="down"), b.at("land", radius=2.5, damage=9, push=9, effect=fx.wave(3)), range=(4, 18), cooldown=12, where="air"),
    b.attack("feathers", b.at("hit", throw="arrow", count=3, spread=6, speed=30), range=(6, 20), cooldown=5)])
```

- **A style** is a set to begin with, and every part of it can be changed: `"brute"` comes straight at you, `"skirmish"` circles close by and jumps in and out, `"shoot"` stays at a distance, `"swoop"` stays in the air, and
  with `"pack"` one attacks while the others circle.
- **Where it is between two attacks**: `keep=(3, 6)` blocks from its enemy, `circle=0.8` stepping around it instead of standing, `area=24` blocks from its `b.home()`, or from where the fight began, that it does not leave by itself.
  `range=` of an attack is only about that attack.
- **In the air**: `air=0.6` is the part of the fight that it flies, `height=(5, 9)` how high. `0` only takes off when there is no other way, `1` does not land.
- **An attack for the air or for the ground**: `where="air"` or `where="ground"` on an attack, so that a player can see from where it is what may come. When it has nothing to do where it is, it takes off or comes down
  by itself instead of waiting there.
- **Which attack**: `pick="mix"` is the usual way, and `weight=2` on an attack makes that one come twice as often. `"other"` never takes the same one twice in a row, while there is another that it may do. `"turns"` goes through the list in order, for a fight that players can learn. `"first"` takes the first of the list that is ready.
- **How fast**: `rest=(0.4, 1.2)` seconds between two attacks.
- **Phases**: more than one `b.fight`, the one with `when=` first.
- **Something that none of this covers**: write [a will of its own](mind.md), and let it use this with `me.usual()` for the rest.

A condition can also ask what it is doing, and nothing has to turn that on: `is.flying`, `is.swimming`, `is.fighting` and `is.busy` (an attack or another clip of its own plays). `where="air"` on an attack is short for `when="is.flying"`.
In a step, `fly="up"` takes it into the air in the middle of an attack and `fly="down"` lets it come down.

**Two kinds of dive.** The shape of one, wings shut and the body as a spear, comes from [`wings.dive`](clips.md#a-dive-that-ends-on-the-ground). After a `leap` through the air it sweeps on past its enemy and up again: `stoop` above. A dive that ends on the ground, where it sits stunned for a moment and can be hit, needs `fly="down"` at the mark
where it lands: `crash` above. Without that it flies up while its clip still shows it in the ground, and `mcfa check` warns about it. `climb=5` first takes it five blocks higher. Do not move a creature with `run="tp @s ..."` every
tick: it does not get going or halt then, its body does not lean, and flight pulls it back to its own height.

See what it does with `mcfa lab behave`: [lab.md](lab.md#how-it-behaves).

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
somebody with `/mcfa flag` does it cannot know either: `mod.outside("storm", "player.phase")` says that something else changes those. And about a creature with thousands of states, such as one that counts to a thousand, it says that it is too much.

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
  moving gets away. With `radius` it is for everyone around that place, all with the same damage.
- **Somewhere else**: `ahead=4, aside=-2` is four blocks further on than its feet, and two to its left; with `to="spot"` than that place. A leap to the spot with `ahead=-3` ends three blocks short of it, so that the claws or the mouth of something long arrive there and not its middle. `line=True` is for everyone between it and that place, within `radius` of the line and up to the first
  wall. `cover=True` spares who stands behind a block.
- **How long**: `until="off"` goes on up to that mark. With `every=0.2` all of it happens again and again; without it, whoever comes within `radius` in the meantime is touched once.
- **How it moves**: `leap=True` comes down at its enemy exactly at the mark `until`; `dash=12` runs at 12 blocks per second to where its enemy was; in the air and in the water both go straight through it, so a leap from above is a dive, after which it sweeps on past its enemy and up again; `teleport=True` appears behind
  its enemy.
- **For everybody in the fight**: `each=48` does the step for every player within so many blocks, each on a spot of their own, and `again=True` looks once more where they stand, for an attack that takes aim twice. With `apart=3` who stands closer than that to another shares their spot, so a group does not get everything on top of each other.
- **A wave**: `wave=14` lets the blow run out over the ground at 14 blocks per second, up to `radius`, and who jumps over it feels nothing. `cone=70` hits only who is within that many degrees in front of it.
- **Where it stays**: after a warning at its own feet, and after a dive with `fly="down"`, it stands still and does not turn along any more, so that who saw it coming can get away, or hit back.

### Warnings, and attacks that work

A blow that nobody can see coming is not fair. Often the clip shows it: something large that draws itself up needs no drawing. For what comes out of nowhere, such as something that falls from the sky, `fx.warn(radius, seconds)` draws a dark shape with a bright edge on the ground that fills up, and is full when the blow
lands: put it on a mark that is `seconds` before that one. `lane=(8, 2)` is a strip ahead for a charge or a beam, `cone=(6, 60)` for a breath or a sweep; those go where the creature
looks, so use them with `to="self"`.

Ideas:

| Idea | Steps |
|---|---|
| charge | `at("aim", to="self", effect=fx.warn(seconds=0.8, lane=(9, 2)))`, `at("go", until="stop", dash=12, radius=1.5, damage=7, push=14, lift=5)` |
| volley | `at(["one", "two", "three"], throw="arrow", speed=40, spread=4)` |
| pull closer | `at("pull", push=-14, lift=4, ray=...)` |
| call for help | `at("call", summon="minion", count=3, most=6)` |
| shield or rage | `at("roar", to="self", inflict=[("resistance", 6, 2), ("speed", 6)], flag="angry")` |
| three blows next to each other | `at("one", ahead=4, aside=-3, radius=1.6, damage=7, effect=fx.wave(2))`, and the same at `"two"` with `aside=0` and at `"three"` with `aside=3` |
| a beam to walk out of | `at("aim", to="self", effect=fx.warn(seconds=1, lane=(16, 1.6)))`, `at("fire", ahead=16, line=True, radius=0.8, damage=9, ray=fx.burst("spark", "#ff5030", 4))` |
| a stamp to jump over | `at("hit", radius=18, wave=14, damage=8, lift=9)`, with `effect=fx.wave(18, seconds=18 / 14)` in the same step |
| something out of the sky for all of them | `at("aim", to="spot", each=48, again=True, effect=fx.warn(2.5, 1.2))`, `at("fall", to="spot", each=48, radius=2.5, damage=9, effect=fx.explosion(2))` |
| three gusts of wind | `at(["one", "two", "three"], to="self", radius=24, cone=70, cover=True, push=20, lift=6)` |
| a blast to hide from | `at("burst", radius=12, damage=14, cover=True, effect=fx.explosion(3))` |
| blink and stab | `at("gone", teleport=True, effect=...)`, `at("stab", radius=2, damage=6)` |

What the clip shows, such as smoke from a mouth, stays in the clip: `clip.effect(...)`.

### Harder to get away from

Who keeps running leaves most blows behind. These change that, and each of them still has an answer that a player can find:

- **It leads**: `at("aim", to="spot", again=True, lead=0.8)` takes the place where they will be 0.8 seconds later when they go on like that. Running straight on does not help, and turning does.
- **It chases**: `at("fire", to="spot", chase=4.8, until="out", ...)` lets the spot go after them at 4.8 blocks per second, for a ray that follows over the ground. A player walks 4.3 and sprints 5.6, so they have to run, or get behind something.
- **It seeks**: `b.body(seeks=60)` lets what is thrown bend towards its target, 60 degrees per second. Once it is past them it goes straight on: stepping aside late works, and early does not.
- **It is felt**: in good armor a blow of 10 is a scratch, and a blow that is felt there kills who wears nothing. `b.might(pierce=0.6, most=0.85)` lets 60% of what armor and enchantments would stop through, and takes no more than 85% of somebody's full health at once, and with `within=2.5` no more than that in 2.5 seconds. It counts for its blows,
  what it throws, its blasts and its breath.
- **It comes down where it is seen**: `at("fire", to="look", every=0.15, until="out", radius=2, damage=3, effect="lands")` is for the first block that the locator `at` looks at, within the range of the attack. Fire out of a mouth hurts there and nowhere else, whatever way the neck
  bends and however fast it flies. Give the breath itself `fx.fire_breath(..., inherit=0)`, so that its flames go exactly there too. With `line=True` also who stands in the stream is hurt. A head looks no more than 45 degrees down, so what flies eight blocks high needs a `range` from eight blocks on.
- **It throws them off**: `b.on("battered", lost=0.15, during=3, cooldown=8, breaks=False, effect=...)` happens when it lost that share of its health in so many seconds, whoever did it. With an `fx.Blast` in the effect everybody around it is thrown back (`lift=8` takes them off the ground, which would hold them), so that nobody can
  go on hitting it without end. `breaks=False` lets it finish an attack that it is busy with: then only its clip is left out.

A leap in the air goes through its target and sweeps up again. `above=3` lets it end three blocks over them, and it stays there: something with wings that does not touch the ground.
What a [mind](mind.md) sends to a place right over the ground, `me.go((x, me.ground(place).y + 2, z))`, hangs there as well, whatever `low` says.

```python
import math
from mcforall import Model, behavior as b, fx, life, mat, mod, physics, shape

bolt = Model("bolt")
shape.round(bolt.bone("ball", (0, 4, 0)), (6, 6, 6), mat.glow("#8affd0"), center=(0, 4, 0))
mod.entity("bolt", bolt, width=0.5, height=0.5, behavior=[
    b.body(shape="ball", gravity=3, drag=0, life=6, seeks=70, returns=True, hit_speed=2, on_hit=fx.explosion(1.6, "soul", strength=0) + fx.Effect(blast=fx.Blast(damage=8, radius=2)))])

STONE = mat.stone("#3b4a52")
m = Model("warden_eye")
body = m.bone("body", (0, 12, 0))
shape.round(body, (14, 14, 14), STONE, center=(0, 12, 0))
eye = body.bone("eye", (0, 12, -5), light="eye").locator("pupil", (0, 12, -9))
shape.round(eye, (8, 8, 5), mat.glow("#8affd0"), center=(0, 12, -6))
plates = []
for k in range(4):                                                       # beside the eye, not before it
    a = math.radians(45 + 90 * k)
    x, z = 13 * math.cos(a), 13 * math.sin(a)
    plates.append(body.bone(f"plate{k}", (x, 12, z)).box((5, 12, 5), STONE, center=(x, 12, z), rotation=(0, -45 - 90 * k, 0)))

for name, seconds in (("idle", 4), ("fly", 3), ("hover", 3)):
    life.breathe(m.clip(name, seconds, loop=True), body, amount=1.5)
m.clip("plunge", 1.2, loop=True).rotate(body, {0: (0, 0, 0), 1.2: (0, 360, 0)}).on_purpose("ground")          # it comes down like this when it dies up there
death = m.clip("death", 5, loop="hold").light("eye", {0: 1, 1: 0.2, 5: 0}).effect(fx.explosion(1.5, "soul", strength=0), "pupil", 1.0).fade({0: 1, 4: 1, 5: 0})
death.on_purpose("ground")
physics.collapse(death, [eye, *plates], start=1.0, burst=5, spin=300)

spits = m.clip("spits", 1.2).rotate(eye, {0: (0, 0, 0), 0.4: (12, 0, 0), 0.5: (-14, 0, 0), 1.2: (0, 0, 0)}).mark("shot", 0.5)
scorch = m.clip("scorch", 2.6, look=1).mark("fire", 0.6).mark("out", 2.2).effect(fx.fire_breath("soul", length=14, width=0.7, inherit=0), "pupil", 0.6, 2.2)
ray = m.clip("ray", 3.2).mark("aim", 0.1).mark("fire", 1.0).mark("out", 2.8).effect(fx.gather("glow", "#8affd0", radius=1.5, seconds=0.9), "pupil", 0.1)
stoop = m.clip("stoop", 2.0).mark("aim", 0.05).mark("dive", 0.8).mark("hit", 1.4)

mod.entity("warden_eye", m, width=1, height=1.4, health=30, look=eye, behavior=[
    b.wander(fly=1), b.hunt("always"), b.fly(speed=9, low=4, high=8), b.might(pierce=0.6, most=0.85, within=2.5),
    b.attack("spits", b.at("shot", throw="bolt", speed=16), at="pupil", range=(5, 24), cooldown=4, where="air"),
    b.attack("ray", b.at("aim", to="spot", again=True, lead=0.5, effect=fx.warn(1.4, 0.9)),
             b.at("fire", to="spot", chase=4.8, until="out", every=0.2, at="pupil", line=True, radius=0.9, damage=5, ray=fx.ray("#8affd0", seconds=0.25)), at="pupil", range=(4, 20), cooldown=8, where="air"),
    b.attack("scorch", b.at("fire", to="look", every=0.2, until="out", line=True, radius=1.4, damage=3, burn=2, effect=fx.burst("flame", ["#d8fff4", "#59e0c8", "#1c5a6e"], 6, size=0.7, speed=3)), at="pupil", range=(8, 18), cooldown=6, where="air"),
    b.on("battered", lost=0.3, during=2, cooldown=6, breaks=False, effect=fx.wave(5) + fx.Effect(blast=fx.Blast(damage=3, radius=5, knockback=1.5, lift=8, even=True)), at="pupil"),
    b.attack("stoop", b.at("aim", to="spot", again=True, lead=0.8, effect=fx.warn(3, 1.35)), b.at("dive", leap=True, to="spot", above=1.5, until="hit"),
             b.at("hit", to="self", radius=3.5, damage=9, push=12, lift=5, effect=fx.wave(3.5)), range=(3, 20), cooldown=7, where="air")])
```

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

## It takes hold, and does not let itself be beaten

`b.at(mark, hold="claw", radius=2)` takes whom it reaches around that locator, its enemy before others: they hang there, go along with every move of it, and cannot get off. They can still hit it. With `until=` it lets go at that mark. Without
it, that is up to a [mind](mind.md): `me.holds` is who it has, and `me.let_go(place, high=4)` throws them there in an arc. A looping clip that it is given meanwhile, such as flying with closed claws, ends by itself when it has nobody any more. After 15 seconds, or when it dies, it lets go anyway; when it dies high up, a player comes down slowly.
In the meantime a player sees both of them from behind, and can look around with the mouse: between its claws they would see the inside of its body. `sight=12` is from how many blocks, by itself what fits its size, and `sight=0` leaves
them their own eyes.

A strong player can win from many bosses by standing before them and hitting. `b.toughen(after=4)` lets only so many blows in a row count in full, until they leave it alone for `within` seconds. Show it with `effect` or `flag`, or they think that
something is broken; and let it do something about it, with `me.blows(3)`: how many times it was hit in the last 3 seconds.

```python
from mcforall import Model, arms, attack, behavior as b, fx, gait, life, mat, mod, rig, shape

FUR, FACE, HORN = mat.fur("#8d949c", 3), mat.skin("#5d6a78"), mat.horn("#d8cdb8")
m = Model("yeti")
body = m.bone("body", pivot=(0, 20, 0))
shape.loft(body, [((0, 16, 1), 15, 11), ((0, 26, 0), 20, 13), ((0, 37, -1), 22, 13), ((0, 43, -1), 13, 10)], FUR)
head = body.bone("head", pivot=(0, 42, -4))
shape.round(head, (11, 11, 10), FUR, center=(0, 46, -7))
shape.round(head, (8, 7, 3), FACE, center=(0, 45, -11.4))
shape.eyes(head, (2, 1.4), mat.glow("#9fe8ff"), FACE, at=(2.2, 47, -12.6), brow=15)
shape.horn(head, (4.5, 50, -7), 8, 3, HORN, way=(1, 0.5, -0.3), curl=50, to="up", both=True)
arm = rig.arm(body, "left_arm", [(13, 38, 0), (17, 27, 1), (16, 15, -4)]).dress([(8, 8), (8, 8)], FUR)
shape.round(arm.bones[-1], (8, 8, 8), FACE, center=(16, 12, -5))
arm.bones[-1].locator("left_hand", (16, 9, -7))
leg = rig.leg(m, "left_leg", [(5.5, 18, 0), (6, 3, 0)]).dress([(8, 9)], FUR)
leg.bones[-1].box((8, 3, 11), FACE, center=(6, 1.5, -1.5))
both, legs = [arm, arm.mirrored()], [leg, leg.mirrored()]
body.touches("left_leg_upper", "right_leg_upper")
for one in both:
    one.bones[0].touches(body, head)
head.touches(body)

idle = m.clip("idle", 4, loop=True)
life.breathe(idle, body)
walk = m.clip("walk", 1.1, loop=True, speed=0.9)
gait.body(walk, body, bob=0.8, roll=3)
gait.walk(walk, legs, lift=3)
arms.swing(walk, both, 22)
run = m.clip("run", **gait.pace(legs, "run", speed=5))
gait.run(run, legs, body)
arms.swing(run, both, 45)

# It takes them up in one hand
grab = m.clip("grab", 1.4, look=0.5).mark("aim", 0.05).mark("hit", 0.6)
grab.rotate(both[0].bones[0], attack.Strike(grab, 0.35, 0.6, hold=0.6)((25, 0, 0), (-62, 0, 0)))
# and throws them as far as it can
toss = m.clip("toss", 1.2, look=0.5).rotate(both[0].bones[0], {0: (-62, 0, 0), 0.3: (15, 0, 0), 0.7: (-125, 0, 0), 1.2: (0, 0, 0)}, ease="smooth")
toss.rotate(body, {0: (0, 0, 0), 0.3: (-8, 0, 0), 0.65: (14, 0, 0), 1.2: (0, 0, 0)}, ease="smooth")
# Both arms wide: away from me
shove = m.clip("shove", 1.1, look=0.5).mark("hit", 0.4)
for one, s in zip(both, (1, -1)):
    shove.rotate(one.bones[0], {0: (0, 0, 0), 0.25: (-60, 6 * s, 0), 0.42: (-75, -45 * s, 0), 0.6: (-65, -45 * s, 0), 1.1: (0, 0, 0)}, ease="smooth")


def fights(me):
    foe = me.enemy
    if me.holds:
        yield 0.8
        me.do(clip="toss")
        yield 0.5
        me.let_go(me.ahead(14), high=4)
        yield 0.8
    elif not foe:
        me.usual()
    elif me.blows(3) > 3 and me.can("shove"):
        me.attack("shove")
    elif me.can("grab"):
        me.attack("grab")
        while me.busy and not me.holds:
            yield 0.05
    else:
        me.go(foe, near=2, speed=1.6)


mod.entity("yeti", m, width=1.4, height=3, health=80, speed=0.18, look=head, behavior=[
    b.wander(), b.hunt("always"), b.mind(fights), b.peace("polar_bear", "stray"),
    b.toughen(after=4, within=1.5, to=0.3, effect=fx.burst("spark", "#cfe6f2", 8), sound="block.snow.break"),
    b.attack("grab", b.at("aim", to="self", effect=fx.warn(1.8, 0.55)), b.at("hit", hold="left_hand", radius=2.4, damage=3), range=(0, 2.6), cooldown=9),
    b.attack("shove", b.at("hit", radius=3.5, damage=4, push=18, lift=6, effect=fx.wave(3.5)), range=(0, 3.5), cooldown=5)])
```

## What gives it strength

A boss that heals until its players find out why gives a fight a beginning. `b.feed` does that with anything that can be broken, of your mod or of the game, and `b.crowd` keeps it a match for a group.

```python
from mcforall import Model, behavior as b, fx, mat, mod

t = Model("totem")
t.bone("body").box((6, 18, 6), mat.wood("#5a3f2a"), center=(0, 9, 0)).box((4, 4, 1), mat.glow("#8affc0"), center=(0, 13, -3.2))
mod.entity("totem", t, width=0.5, height=1.2, health=12, on_death=fx.explosion(1.5, "soul", strength=0))

m = Model("shaman")
body = m.bone("body")
body.box((9, 20, 7), mat.cloth("#3d4a3a"), center=(0, 10, 0))
head = body.bone("head", pivot=(0, 20, 0)).box((8, 8, 8), mat.wood("#c9a56b"), center=(0, 24, 0)).box((5, 1.5, 1), mat.glow("#8affc0"), center=(0, 25, -4.2))
m.clip("reel", 0.9).rotate(body, {0: (0, 0, 0), 0.15: (-18, 0, 10), 0.9: (0, 0, 0)}, ease="smooth")
m.clip("smack", 0.8).rotate(body, {0: (0, 0, 0), 0.25: (-14, 0, 0), 0.4: (22, 0, 0), 0.8: (0, 0, 0)}, ease="smooth").mark("hit", 0.4)
mod.entity("shaman", m, width=0.7, height=1.8, health=120, look=head, behavior=[
    b.wander(), b.hunt("always"), b.melee("smack", damage=5, reach=2), b.crowd(0.75),
    b.feed("totem", heal=3, every=1, within=16, ray=fx.ray("#8affc0"), loses=10, clip="reel", effect=fx.burst("spark", "#8affc0", 20)),
    b.boss("green"), b.count("totem", "totems", within=16), b.bar({"en_us": "Totems: {totems}", "nl_nl": "Totems: {totems}"}, "totems", 6, "white", parts=6, when="totems>=1"),
    b.on("when", when="totems==0", effect=fx.title(bar="Nothing feeds it any more", radius=24))])
```

- The nearest one feeds it, one at a time, and `ray` shows from where. A crystal of the End shows its own beam. Both end in the middle of the creature, or with `at="heart"` at that locator, wherever it is. When that one is broken it loses `loses` health, though never the last, and its clip breaks off the attack that it was busy with; `breaks=False` leaves the clip out then, so that it does what it announced.
- Tell players what is left. `b.count(on, number, within)` keeps a number at how many there are around the place where it came into the world, or its `b.home`, wherever it is itself. `b.bar(text, value, most)` shows a number of a
  creature at the top of the screen, below the bar of `b.boss` when it stands after it in the list. The numbers in its text are its own, `{totems}`, or of who reads it, `{score.tasks}`. `when="totems>=1"` takes it away after the last one.
- `b.crowd(more, within, stays)`: who is in creative or only watches does not count, and who left or died counts for two minutes more. Its own damage stays the same: give it attacks with `each=` for more to do.

## Hitboxes

`b.hitbox(name, bones, damage)` gives each bone its own box, which follows the animation; `damage` multiplies the damage there. A chain
(`b.hitbox("tail", tail)`) gives one box per bone. A box covers the cubes of its bone and of the bones below it that no other hitbox takes;
the rest of the creature is its main box, with factor 1. Boxes are equal at every detail level: they are measured on `standard`.

Bedrock players hit the main box. The server then finds the part along the player's view, so a head shot still counts double; Geyser also
gets the boxes, at rest, to show.

## Your own behavior

For something small a command does: `run=` in a step or in `b.on` runs it as the creature, from its feet and in the direction that it looks, so `run="summon pig ^ ^ ^2"` puts a pig in front of it.

A building block in Java is a class with `tick`, `mark` (a clip mark passed) and `save`/`load`, registered by name:

```java
Behaviors.register("my_mod:dig", (mob, params) -> new Dig(mob, params.number("speed", 1)));
```

In Python it is `b.java("my_mod:dig", speed=2)`. `mcfa check` reports unknown clips, locators, marks and names of the built-in ones, and wrong commands in `run=`.
