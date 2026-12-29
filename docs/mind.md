# A will of its own

The [building blocks](behavior.md) cover what many creatures do. For everything else you write the mind yourself: `b.mind(think)` takes a function in Python that says what the creature does. It runs in the game, in every
version, for Java and Bedrock players, and needs no Java. `mcfa describe behavior.Me` lists all that it can ask and do, `mcfa describe behavior.Someone` what it can ask about others.

## Every moment

The function gets the creature and runs 20 times per second. What it says last holds. This one only moves while nobody looks at it:

```python
from mcforall import Model, behavior as b, mat, mod

m = Model("sentinel")
body = m.bone("body", pivot=(0, 12, 0))
body.box((8, 12, 4), mat.color("#8d8f94"), center=(0, 18, 0))
body.bone("head", pivot=(0, 24, 0)).box((8, 8, 8), mat.color("#a4a6ab"), center=(0, 28, 0))
for side, x in (("left", 1), ("right", -1)):
    body.bone(f"{side}_arm", pivot=(6 * x, 23, 0)).box((3, 12, 3), mat.color("#8d8f94"), center=(5.5 * x, 17, 0))
    m.bone(f"{side}_leg", pivot=(2 * x, 12, 0)).box((3.5, 12, 3.5), mat.color("#6d6f74"), center=(2 * x, 6, 0))
m.clip("idle", 2, loop=True)
walk = m.clip("walk", 0.7, loop=True)
for bone, a in (("left_leg", 32), ("right_leg", -32), ("left_arm", -24), ("right_arm", 24)):
    walk.rotate(bone, {0: (a, 0, 0), 0.35: (-a, 0, 0), 0.7: (a, 0, 0)}, ease="smooth")
m.clip("strike", 0.7).rotate("right_arm", {0: (0, 0, 0), 0.2: (-130, 0, 0), 0.35: (-20, 0, 0), 0.7: (0, 0, 0)}, ease="smooth").mark("hit", 0.32)


def stalk(me):
    foe = me.enemy
    if not foe:
        me.usual()                                  # wander and hunt, as below
    elif foe.sees_me:
        me.stop()
        me.note("frozen")
    elif me.can("strike"):
        me.attack("strike")
    else:
        me.go(me.around(foe, 1, 180) if foe.distance > 3 else foe, speed=1.6)      # 180: behind them
        me.note("sneaks")


mod.entity("sentinel", m, width=0.7, height=2, health=40, speed=0.3,
           behavior=[b.wander(), b.hunt("always"), b.mind(stalk), b.melee("strike", damage=6, reach=2.2)])
```

- **What it knows**: itself (`me.place`, `me.health` from 1 to 0, `me.time`, `me.light`), its enemy (`me.enemy.distance`, `.sees_me`, `.blocking`, `.item`), who is near (`me.near("players", 20)`, `me.nearest("cow")`; `foe.safe` is somebody who only builds or watches), and the world
  (`me.sees(place)`, `me.find("campfire")`, `me.cover(foe)`, `me.block(place)`). `me.blows(3)` is how many times it was hit in the last 3 seconds, and `me.clear(place)` whether it fits all the way there in a straight line, with its wings when it flies.
- **How it moves**: `go`, `away`, `circle`, `step`, `stop`, and `look` at something else meanwhile. It finds its way around walls, up ledges, through water and through the air by itself. `jump`, `push`, `teleport`, `rise` and
  `land` happen at once. `me.teleport(place, look=foe)` comes out with its nose towards them, and flies on that way.
- **What it does**: `me.attack("strike")` begins one of its attacks, and `me.attack(me.pick(["strike", "lunge"]))` one of two. On foot it stands for that until the clip is over, unless you say where to go meanwhile or its clip
  leaves the legs alone. `me.holds` is whom it has in its claws, and `me.let_go(place)` throws them there: see [taking hold](behavior.md#it-takes-hold-and-does-not-let-itself-be-beaten). `me.do(...)` does all that [`b.on`](behavior.md) can, with the same names: `me.do(clip="howl", sound="howl", summon="pup", count=2)`.
- **`me.usual()`** leaves it to the rest of its behavior: with an enemy it fights by itself, without one it wanders, goes home or follows its herd. So you only write what is special.
- **`me.enemy`** is chosen by `b.hunt`, or by you: `me.enemy = me.nearest("monsters")`.

## A plan with steps

With `yield` in it, the function is a plan that goes on where it was: `yield 1.5` waits so many seconds, `yield` waits for the next moment. At its end it begins again. `yield from` does another function that waits.
Names that you give to `b.mind` are what it remembers, as `me.side`, also when the world is loaded again.

```python
from mcforall import Model, behavior as b, fx, mat, mod

m = Model("duelist")
body = m.bone("body", pivot=(0, 12, 0))
body.box((8, 12, 4), mat.color("#6b2430"), center=(0, 18, 0))
body.bone("head", pivot=(0, 24, 0)).box((8, 8, 8), mat.color("#e0b48c"), center=(0, 28, 0))
for side, x in (("left", 1), ("right", -1)):
    body.bone(f"{side}_arm", pivot=(6 * x, 23, 0)).box((3, 12, 3), mat.color("#6b2430"), center=(5.5 * x, 17, 0))
    m.bone(f"{side}_leg", pivot=(2 * x, 12, 0)).box((3.5, 12, 3.5), mat.color("#2c2a30"), center=(2 * x, 6, 0))
m.clip("idle", 2, loop=True)
walk = m.clip("walk", 0.7, loop=True)
for bone, a in (("left_leg", 32), ("right_leg", -32), ("left_arm", -24), ("right_arm", 24)):
    walk.rotate(bone, {0: (a, 0, 0), 0.35: (-a, 0, 0), 0.7: (a, 0, 0)}, ease="smooth")
m.clip("strike", 0.7).rotate("right_arm", {0: (0, 0, 0), 0.2: (-130, 0, 0), 0.35: (-20, 0, 0), 0.7: (0, 0, 0)}, ease="smooth").mark("hit", 0.32)
m.clip("lunge", 1).rotate("body", {0: (0, 0, 0), 0.3: (-12, 0, 0), 0.5: (25, 0, 0), 1: (0, 0, 0)}, ease="smooth").mark("go", 0.35).mark("hit", 0.55)


def comes_to(me, place, seconds):
    until = me.time + seconds
    while me.time < until and not me.go(place, speed=1.3):
        yield


def duel(me):
    foe = me.enemy
    if not foe:
        me.usual()
        yield 0.5
    elif me.health < 0.4 and not me.tired:          # once: behind something, and a moment to heal
        me.tired = True
        yield from comes_to(me, me.cover(foe, 16) or me.home, 5)
        me.do(heal=10, effect=fx.burst("glow", "#8fe08a", 8))
        yield 1.5
    elif foe.blocking:                              # a shield: around it
        yield from comes_to(me, me.around(foe, 1.5, 180), 2)
        me.attack("strike")
        yield 0.7
    elif 4 < foe.distance < 7 and me.ready("lunge"):
        me.look(foe)
        yield 0.3
        me.attack("lunge")
        yield 1.2
    elif foe.distance < 4:
        for i in range(3):                          # three in a row, and then a breath that you can use
            me.go(foe)
            yield 0.2
            me.attack("strike")
            yield 0.7
        me.side = -me.side
        me.circle(foe, me.keep, me.side)
        yield me.pause
    else:
        me.go(foe)
        yield 0.2


mod.entity("duelist", m, width=0.7, height=2, health=60, speed=0.32,
           behavior=[b.wander(), b.hunt(), b.mind(duel, side=1, tired=False, keep=5.0, pause=2.0), b.melee("strike", damage=5, reach=2.4, cooldown=0.2),
                     b.attack("lunge", b.at("go", dash=20, until="hit"), b.at("hit", radius=2.2, damage=7, push=6), range=(3, 7), cooldown=4)])
```

- **Phases**: more than one `b.mind`, the one with `when=` first: `b.mind(rage, when="angry"), b.mind(duel)`. `b.on("low", flag="angry")` or `me.do(flag="angry")` turns that on.
- **Together**: `me.call("help")` tells the others of your mod nearby, who get it with `me.heard("help")`: that gives who called, so they can go there or take the same enemy.
- **Something else while it waits**: a plan does not look up during `yield 2`. Wait in a loop with `yield` when it has to notice something meanwhile, as `comes_to` does.

## Above and below the ground

The same words work everywhere: `me.go`, `me.away` and `me.circle` work on foot, in the air and in the water, wherever it is at that moment. A place may be anywhere: `foe.place - (0, 5, 0)` is below them, for a creature that comes from the deep.

```python
from mcforall import Model, behavior as b, fx, mat, mod

m = Model("magma_eel")
skin = mat.color("#3a1d18")
body = m.bone("body", pivot=(0, 4, 0))
body.box((7, 6, 12), skin, center=(0, 4, 0))
head = body.bone("head", pivot=(0, 4, -6))
head.box((6, 5, 6), mat.color("#e2622a"), center=(0, 4, -9))
head.locator("mouth", (0, 4, -12))
tail = body.bone("tail", pivot=(0, 4, 6))
tail.box((4, 5, 14), skin, center=(0, 4, 13))
m.clip("idle", 2, loop=True).rotate("tail", {0: (0, 8, 0), 1: (0, -8, 0), 2: (0, 8, 0)}, ease="smooth")
m.clip("swim", 0.8, loop=True).rotate("tail", {0: (0, 25, 0), 0.4: (0, -25, 0), 0.8: (0, 25, 0)}, ease="smooth")
m.clip("snap", 0.6).rotate("head", {0: (0, 0, 0), 0.2: (-25, 0, 0), 0.3: (25, 0, 0), 0.6: (0, 0, 0)}, ease="smooth").mark("hit", 0.3)


def ambush(me):
    foe = me.enemy
    if not foe:
        me.usual()
        yield 0.5
    elif not me.swimming:                           # on land: back into the lava
        me.go(me.pool(20) or foe)
        me.attack("snap")
        yield 0.2
    else:
        me.note("below")
        until = me.time + 3
        while me.time < until and not me.go(foe.place - (0, 5, 0)):
            yield
        me.note("up")
        until = me.time + 4
        while me.time < until and not me.can("snap"):
            me.go(foe)
            if foe.depth == 0 and me.swimming and me.depth < me.height + 1:      # they stand above the lava: out of it
                me.do(effect=fx.splash("#ff7a1e", 1.5))
                me.jump(foe)
                yield 0.3
            yield
        me.attack("snap")
        me.go(foe)
        yield 0.6


mod.entity("magma_eel", m, width=0.8, height=0.6, health=30, wild=b.wild("#is_nether", weight=20, group=1, kind="monster", place="lava"),
           behavior=[b.swim(speed=7, liquid="lava"), b.wander(), b.hunt("always"), b.mind(ambush), b.melee("snap", damage=5, reach=1.8, at="mouth")])
```

- **Water and lava**: `b.swim(liquid="lava")` lives in lava and does not burn, `"any"` takes every liquid. `me.swimming`, `me.depth`, `me.water` and `me.lava` say where it is, also of others: `foe.depth`. `me.surface(place)` is the top of
  the water there, `me.pool()` the nearest place deep enough for it and `me.shore()` the nearest dry ground, each `None` when there is none.
- **Out of it**: `me.jump(foe)` also leaps out of the water, from near the surface. With `b.swim(land="walk")`, the usual, `me.go` climbs ashore.
- **In the air**: `me.rise()` takes off, also from water, and `me.land()` comes down, also into water when it has `b.swim`. `height=` of `go` and `circle` is how high above the ground it flies.
  It stays up as long as the mind says where to go; with `me.usual()` it comes down after half a minute without anything to do. What falls from somewhere high, over an edge or because it was put in the air, catches itself with its wings.
- **Its nose goes first**: in the air and in the water it turns in a curve to where it has to go. `me.look(foe)` turns its head meanwhile, and its body once it hangs still. Something that may float sideways and backwards, such as a ghost or a
  jellyfish, gets `b.fly(drift=True)` or `b.swim(drift=True)`.
- `mcfa lab behave magma_eel --land lava` watches it there; `--land water` is the same with water.

This kite flies rounds above the place where it came into the world, also when that is far above the ground, such as an island in the air:

```python
import math

from mcforall import Model, behavior as b, mat, mod, motion

RED, TAIL = mat.cloth("#d8483a"), mat.cloth("#f2c14e")


def rounds(me):
    """Every point is a bit further around than the last one, and a bit higher or lower."""
    me.rise()
    turn = math.radians(me.turn)
    if me.go(me.home + (9 * math.cos(turn), 5 + 2 * math.sin(3 * turn), 9 * math.sin(turn)), near=4) or me.stuck:
        me.turn = (me.turn + 30) % 360
    yield 0.1


m = Model("kite")
body = m.bone("body")
body.box((12, 1, 12), RED, center=(0, 4, 0))
m.bone("tail", parent=body, pivot=(0, 4, 6)).box((2, 1, 14), TAIL, center=(0, 4, 13))
m.clip("fly", 1.2, loop=True).rotate("body", motion.wave(1.2, z=8)).rotate("tail", motion.wave(1.2, 0.3, y=14))
mod.entity("kite", m, width=0.9, height=0.6, health=6, behavior=[b.fly(speed=7, turn=140, low=2), b.mind(rounds, turn=0.0)])

# tests/kite.py
def it_stays_up(t):
    kite = t.spawn("kite")
    ground = -60                          # of the world for tests. The kite is already on its way up
    t.expect("it goes up", lambda: kite.at[1] > ground + 2.5, within=10)
    t.never("it comes down when nobody told it to", lambda: kite.at[1] < ground + 1, during=60)
```

## What works in such a function

`if`, `for`, `while`, `yield`, `return`, numbers, texts, lists, `[x for x in ...]`, `min` and `max` with `key=lambda`, `sorted`, `len`, `sum` and the like, `math`, other functions of your file, and names outside of it that do not
change, such as `SPEED = 1.4`. Places count as numbers: `foe.place + (0, 2, 0)`, `(foe.place - me.place).length`, `foe.place + foe.way` is where they are in a second, `(foe.place - me.place).level.unit` one block towards them over the ground.

No classes, dictionaries, `try` or `import`, and `me.random()` or `me.chance(0.3)` instead of `random`. Names of blocks and creatures, and all in `me.do(...)`, are written out, so that the build can check them. A
mistake is told with its line. What only goes wrong in the game, such as asking for the health of nobody, is told with its line in the log; the creature does what is usual for two seconds and begins again.

## Making it good

1. `mcfa lab start`, and `mcfa lab reload --watch` in a second terminal: every time that you save the file, the creatures in the game think the new way, within some seconds.
2. `mcfa lab behave duelist --armed` lets it fight for a minute with a player who hits back, and says what somebody who plays would notice. With `me.note("breathes")` in the function it also tells how much of the time it did what.
   One thing at a time goes with commands: after `/mcfa mind @e[type=my_mod:duelist] false` it does nothing by itself, and `/mcfa attack @e[type=my_mod:duelist] lunge` lets it do that attack.
3. `mcfa lab train duelist keep=3..9 pause=0.3..4` tries other numbers for what it remembers, fight after fight and much faster than usual, and keeps what works:

```text
$ mcfa lab train duelist keep=3..9 pause=0.3..4 --tries 8
>   0  keep=5 pause=2  1.00
>   4  keep=3.17 pause=0.761  1.32
>   6  keep=4.99 pause=0.394  1.74
tried 8; the best: keep=4.99 pause=0.394
  in the fights that it learned with: hits 9.5 -> 16.5
  against a player that it did not know: hits 10 -> 16.5
```

The strongest is not always the most fun: `--goal hits=8` looks for a creature that hits as near as possible to 8 times in a fight, `--goal hits,-spin` for more hits with little turning. Training changes numbers, not the
plan: what it can do is what you wrote.
