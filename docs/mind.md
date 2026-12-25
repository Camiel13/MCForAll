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

- **What it knows**: itself (`me.place`, `me.health` from 1 to 0, `me.time`, `me.light`), its enemy (`me.enemy.distance`, `.sees_me`, `.blocking`, `.item`), who is near (`me.near("players", 20)`, `me.nearest("cow")`), and the world
  (`me.sees(place)`, `me.find("campfire")`, `me.cover(foe)`, `me.block(place)`).
- **How it moves**: `go`, `away`, `circle`, `step`, `stop`, and `look` at something else meanwhile. It finds its way around walls, up ledges, through water and through the air by itself. `jump`, `push`, `teleport`, `rise` and
  `land` happen at once.
- **What it does**: `me.attack("strike")` begins one of its attacks. `me.do(...)` does all that [`b.on`](behavior.md) can, with the same names: `me.do(clip="howl", sound="howl", summon="pup", count=2)`.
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
    elif 4 < foe.distance < 9 and me.ready("lunge"):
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
                     b.attack("lunge", b.at("go", dash=14, until="hit"), b.at("hit", radius=2.2, damage=7, push=6), range=(3, 10), cooldown=4)])
```

- **Phases**: more than one `b.mind`, the one with `when=` first: `b.mind(rage, when="angry"), b.mind(duel)`. `b.on("low", flag="angry")` or `me.do(flag="angry")` turns that on.
- **Together**: `me.call("help")` tells the others of your mod nearby, who get it with `me.heard("help")`: that gives who called, so they can go there or take the same enemy.
- **Something else while it waits**: a plan does not look up during `yield 2`. Wait in a loop with `yield` when it has to notice something meanwhile, as `comes_to` does.

## What works in such a function

`if`, `for`, `while`, `yield`, `return`, numbers, texts, lists, `[x for x in ...]`, `min` and `max` with `key=lambda`, `sorted`, `len`, `sum` and the like, `math`, other functions of your file, and names outside of it that do not
change, such as `SPEED = 1.4`. Places count as numbers: `foe.place + (0, 2, 0)`, `(foe.place - me.place).length`, `foe.place + foe.way` is where they are in a second.

No classes, dictionaries, `try` or `import`, and `me.random()` or `me.chance(0.3)` instead of `random`. Names of attacks, blocks and creatures, and all in `me.do(...)`, are written out, so that the build can check them. A
mistake is told with its line. What only goes wrong in the game, such as asking for the health of nobody, is told with its line in the log; the creature does what is usual for two seconds and begins again.

## Making it good

1. `mcfa lab start`, and `mcfa lab reload --watch` in a second terminal: every time that you save the file, the creatures in the game think the new way, within some seconds.
2. `mcfa lab behave duelist --armed` lets it fight for a minute with a player who hits back, and says what somebody who plays would notice. With `me.note("breathes")` in the function it also tells how much of the time it did what.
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
