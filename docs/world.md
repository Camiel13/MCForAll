# Living in the world

A model that walks is not yet a creature. This page is about the rest: a voice, what it leaves behind, where it appears by itself, who its
friends are, and what happens when something happens to it. All of it works for players on Java and on Bedrock.

```python
from mcforall import Model, behavior as b, gait, life, mat, mod, rig, shape

moss, skin = mat.fur("#5d7f3a", length=2), mat.color("#8a7a5c")

m = Model("mossling")
body = m.bone("body", pivot=(0, 6, 0))
shape.round(body, (8, 6, 11), skin, center=(0, 7.5, 0))
coat = body.bone("coat", pivot=(0, 9, 0), visible_when="moss")
shape.round(coat, (9, 4, 8), moss, center=(0, 10.5, 2))
head = body.bone("head", pivot=(0, 8, -5))
shape.round(head, (5, 5, 5), skin, center=(0, 10, -8))
eyes = shape.eyes(head, (1.5, 1.5), mat.eye("#5a3a1c", hot="#7a5230", glow=0, slit=False), skin, side="left", u=0.4, v=0.3)
head.bone("scarf", pivot=(0, 7, -5), visible_when="tame").box((7, 2, 2), mat.cloth("#b5432e"), center=(0, 7, -5.2))
legs = []
for end, z in (("front", -3.5), ("back", 3.5)):
    leg = rig.leg(body, f"{end}_left", [(2.5, 6, z), (2.5, 1, z)])
    leg.dress(2.6, skin)
    leg.foot.box((2.8, 1.2, 3), skin, center=(2.5, 0.6, z - 0.3))
    legs += [leg, leg.mirrored()]

gait.walk(m.clip("walk", 0.5, loop=True, speed=1, look=0.7), legs, lift=1.2)
life.idle(m.clip("idle", 5, loop=True, look=0.7), body, legs, neck=head, eyes=eyes)
sit = m.clip("sit", 4, loop=True)
sit.move("body", {0: (0, -2, 0)}).rotate("head", {0: (-4, 0, 0), 2: (6, 0, 0), 4: (-4, 0, 0)}, ease="smooth")
gait.stand(sit, legs)

mod.entity(
    "mossling", m, width=0.7, height=0.8, health=12, speed=0.2, look=[head],
    title={"en_us": "Mossling", "nl_nl": "Mosbeestje"},
    voice=b.voice(ambient="entity.rabbit.ambient", hurt="entity.fox.hurt", step="block.moss.step", every=6, pitch=1.3),
    drops=[b.drop("moss_carpet", (0, 2), looting=1)], xp=3,
    wild=b.wild(["#is_forest", "swamp"], weight=8, group=(2, 4)),
    behavior=[
        b.wander(when="!sitting"), b.swim(speed=3, surface=True), b.lure("glow_berries"), b.tame("glow_berries", chance=0.5, sit="sit"),
        b.flee(of=["wolf", "#undead"]),
        b.on("spawn", flag="moss"),
        b.on("used", item="shears", when="moss", use="wear", flag="!moss", drop=b.drop("moss_block", (1, 2)), sound="entity.sheep.shear"),
        b.on("every", every=240, when="!moss", flag="moss"),
    ],
)
```

## Its place

| In `mod.entity` | What it does |
|---|---|
| `title="Fire fox"` | its name for players; per language with `{"en_us": ..., "nl_nl": ...}` |
| `voice=b.voice(ambient, hurt, death, step, every, volume, pitch)` | its sounds: a name of `mod.sound`, a sound of the game, or one you make on the spot; `step=False` for none |
| `drops=["bone", b.drop("feather", (0, 2), chance=0.5, looting=1)]` | what it leaves behind |
| `xp=5` | experience for the player who kills it |
| `wild=b.wild(["plains", "#is_forest"], weight, group, kind, light, height)` | where it appears by itself |
| `attributes={"armor": 8, "knockback_resistance": 1}` | other numbers of the game |
| `takes={"fire": 0, "projectile": 0.5, "freezing": 2}` | what kinds of damage count for; with fire at 0 it does not burn |

- `kind="monster"` comes near players, mostly in the dark, goes away far from them, and is not there in Peaceful. `kind="animal"` comes with new
  land and stays. What you summon or place yourself always stays.
- `/mcfa wild my_mod:mossling` lists the biomes where it lives, and says whether it could appear where you stand, or why not.
- `/mcfa give my_mod:mossling` gives an item with a picture of the model that puts it in the world; it is with the spawn eggs in creative too.
  Scenery stands straight in its block, with its front to you.

## When this happens, do that

`b.on(event, ...)` is the block for ideas of your own. Put as many in the list as you like.

- **Events**: `used` (a player uses `item` on it; `"empty"` is a bare hand), `hurt`, `kill`, `target` and `calm` (it gets an enemy, it has none any
  more), `low` (health below the share `below`), `near` and `away` (a player comes `within` so many blocks, the last one leaves), `spawn`, `every`
  so many seconds, `day` and `night`, and `hit`: something with [physics](physics.md) hits anything faster than `over` blocks per second.
- **What it does**: `clip`, `effect`, `sound`, `flag` or `toggle`, `drop`, `heal`, `summon` with `count` and `most`, `become` another entity of the mod (a chest that bites, a troll that turns to stone), `gone=True` to
  disappear, or `run` a command such as `"effect give @p speed 10"`. For `used`, `use="consume"` takes the item and `"wear"` wears it down, by `cost`.
- **Whether**: `chance`, `cooldown` in seconds, and `when` a flag is on (`"angry"`) or off (`"!angry"`).

Flags hold it together. A bone can show with one (`visible_when="angry"`), a light or effect can wait for one (`fx.light("eyes", when="angry")`), and
every behavior that chooses something takes `when`. So moods and phases are a few lines:

```python
from mcforall import Model, behavior as b, fx, mat, mod, shape

rock, ember = mat.stone("#6d6a66"), mat.glow("#ff7a2a")
g = Model("guard")
torso = g.bone("torso", pivot=(0, 16, 0))
torso.box((16, 18, 10), rock, center=(0, 22, 0))
torso.bone("core", pivot=(0, 22, -5), visible_when="angry").box((6, 6, 1), ember, center=(0, 23, -5.6))
torso.locator("core", (0, 23, -7))
head = torso.bone("head", pivot=(0, 31, 0))
head.box((9, 8, 9), rock, center=(0, 35, 0))
shape.eyes(head, (2, 1.5), mat.eye("#ff7a2a"), rock, brow=18)
arms = [torso.bone(f"{side}_arm", pivot=(x, 29, 0)) for side, x in (("left", 11), ("right", -11))]
for arm, x in zip(arms, (11, -11)):
    arm.box((5, 20, 6), rock, center=(x, 20, 0))
    arm.locator(f"{arm.name}_fist", (x, 10, 0))
    g.bone(f"{arm.name[:-4]}_leg", pivot=(x / 2, 13, 0)).box((6, 13, 7), rock, center=(x / 2, 6.5, 0))
g.clip("idle", 4, loop=True).rotate(torso, {0: (0, 0, 0), 2: (2, 0, 0), 4: (0, 0, 0)}, ease="smooth")
g.clip("slam", 1.4).rotate("right_arm", {0: (0, 0, 0), 0.6: (-150, 0, 0), 0.8: (-40, 0, 0), 1.4: (0, 0, 0)}, ease="smooth").mark("hit", at=0.8)
g.clip("roar", 1.6).rotate(head, {0: (0, 0, 0), 0.4: (-25, 0, 0), 1.2: (-25, 0, 0), 1.6: (0, 0, 0)}, ease="smooth")

mod.entity(
    "guard", g, width=1.4, height=2.4, health=80, speed=0.2, xp=30, drops=[b.drop("magma_block", (2, 5))],
    attributes={"knockback_resistance": 1, "armor": 6}, takes={"fire": 0, "projectile": 0.5},
    voice=b.voice(hurt="entity.iron_golem.hurt", death="entity.iron_golem.death", step="entity.iron_golem.step"),
    effects=[fx.light("core", when="angry")],
    behavior=[
        b.wander(when="!angry"), b.hunt(also=["zombie"]), b.boss("red", when="angry"),
        b.melee("slam", damage=6, at="right_arm_fist", cooldown=2, when="!angry"),
        b.melee("slam", damage=9, at="right_arm_fist", cooldown=0.4, inflict=("slowness", 3), when="angry"),
        b.on("low", below=0.5, flag="angry", clip="roar", sound="entity.ravager.roar", summon="magma_cube", count=2, most=4),
        b.on("calm", flag="!angry", heal=80),
    ],
)
```

Scenery takes `b.on` as well, so a player can use it:

```python
from mcforall import Model, behavior as b, fx, mat, mod

lamp = Model("lamp")
post = lamp.bone("post")
post.box((4, 14, 4), mat.wood("#5a4128"), center=(0, 7, 0))
post.bone("glass", pivot=(0, 17, 0), visible_when="lit").box((7, 7, 7), mat.glow("#ffd27a"), center=(0, 17.5, 0))
post.bone("dark", pivot=(0, 17, 0), visible_when="!lit").box((7, 7, 7), mat.color("#5c5648"), center=(0, 17.5, 0))
post.locator("flame", (0, 17.5, 0))
mod.scenery("lamp", lamp, width=0.8, height=1.4, effects=[fx.light("flame", when="lit")],
            behavior=[b.on("used", toggle="lit", sound="block.lever.click"), b.on("night", flag="lit"), b.on("day", flag="!lit")])
```

## Things to find, pick and trade

`behavior.scatter` lets scenery stand in new land by itself: on the ground, in caves or on the bottom of the water. With `b.on("used", drop=...)` a player gets something from it, `become=` or
`gone=True` changes it or takes it away, and `cost=("shard", 4)` on another thing makes a trade (short for `item="shard", use="consume", cost=4`). Here a crystal that grows back, and an altar that wants its shards:

```python
from mcforall import Model, behavior as b, fx, item, mat, mod, shape

GEM, ROCK = mat.glow(mat.crystal("#58d0c8", size=3), 0.4), mat.over(mat.stone("#6d6f78"), "#5f7d3a", amount=0.6)
POINTS = [((0, 0, 0), (1, 15, -1), 5), ((3, 0, 2), (8, 10, 4), 3.5), ((-3, 0, 1), (-7, 9, 3), 3.5), ((0, 0, -3), (-2, 8, -8), 3), ((1, 0, 4), (2, 6, 8), 2.5)]


def cluster(name, grown):
    m = Model(name)
    root = m.bone("root")
    shape.round(root, (13, 4, 12), ROCK, center=(0, 1, 0))
    for (x, y, z), (tx, ty, tz), wide in POINTS:
        end = tuple(a + (b - a) * (1 if grown else 0.3) for a, b in zip((x, y, z), (tx, ty, tz)))
        root.beam((x, y + 1, z), end if grown else (end[0], end[1] + 2, end[2]), (wide, wide), GEM, axis="y")
        if grown:
            tip = tuple(e + (e - s) * 0.16 for s, e in zip((x, y, z), end))
            root.beam(end, tip, (wide * 0.55, wide * 0.55), GEM, axis="y")
    return m


mod.item("shard", item.draw("...W....", "..WLL...", "..LLLK..", ".WLLKK..", ".LLLKK..", ".LLKK...", "..LK....", W="#e8fffb", L="#58d0c8", K="#2f8f92"))
mod.scenery("crystal", cluster("crystal", True), width=1.0, height=1.1, effects=[fx.light("root", 6, "#58d0c8", 0)], wild=b.scatter("#is_overworld", chunks=10, group=(1, 3)),
            behavior=[b.on("used", drop=b.drop("shard", (1, 3)), sound="block.amethyst_cluster.break", effect=fx.burst("spark", "#9ff0e8", 14), become="stump")])
mod.scenery("stump", cluster("stump", False), width=1.0, height=0.5, behavior=[b.on("every", every=600, become="crystal")])

altar = Model("altar")
base = altar.bone("base")
base.box((14, 3, 14), ROCK, center=(0, 1.5, 0)).box((8, 9, 8), mat.stone("#7d7f88"), center=(0, 7, 0)).box((13, 3, 13), mat.stone("#8b8d96"), center=(0, 13, 0))
gem = altar.bone("gem", pivot=(0, 20, 0), rotation=(0, 45, 0))
gem.box((3, 5, 3), GEM, center=(0, 20, 0))
altar.clip("idle", 6, loop=True).rotate("gem", {0: (0, 0, 0), 6: (0, 360, 0)}, ease="linear").move("gem", lambda t: (0, 1 - abs(t - 3) / 1.5, 0))
mod.scenery("altar", altar, width=1.0, height=1.5, solid=(1, 1, 1),
            behavior=[b.on("used", cost=("shard", 4), drop="diamond", effect=fx.aura("star", "#9ff0e8"), sound="block.beacon.activate", at="gem")])
```

`/mcfa wild crystal` says in which land it stands, and whether it could stand where you are. Land where players were before stays as it is.

## Friends and enemies

- `b.tame(item, chance, follow, sit, defend)`: a player makes it theirs. It follows, appears beside its owner when they are far away, and fights
  who fights them. The flag `tame` is on from then, and `sitting` while it sits. `b.ride(item)` makes an owner as well.
- `b.lure(item)`: it comes to who holds that. `b.flee(of, within, hurt)`: it runs, or flies when it can, from who hurt it and from those kinds.
- `b.hunt(also=["sheep", "#undead", "mossling"])`: creatures of the game, tags, and entities of this mod.
- `inflict=("poison", 5)` on `b.melee` and `b.breath` gives who it hits an effect of the game, for so many seconds; a third number is the level.
- `b.boss(color, within, parts)`: a bar with its name and health.

It never hurts its owner, its riders, or creatures with the same owner.

## On Bedrock

Sounds, drops, bars, flags and items work the same. The item has its own name and picture there, but it is not in the creative menu: use `/mcfa give`.
On a touch screen the game shows no button for things that you can use; whether a long press does it was not checked.

## In the water

`behavior.swim` lets a creature live in water: a fish, a duck, a crocodile, a sea monster, or a boat that somebody steers. Everything else works there as it does on land: `wander`, `hunt`,
`melee`, `flee`, `lure`, `tame` and `ride`.

```python
from mcforall import Model, behavior as b, chains, life, mat, mod, shape

SCALES = mat.fade(mat.scales("#f0e2bc", 2, contrast=0.3), mat.scales("#e0762a", 2, contrast=0.4), "y", 0.25, 0.6)
FIN = mat.stripes("#f0a050", "#c8661e", "y", every=1.5, width=0.5, wobble=0)
BACK, TAIL = (mat.cut(FIN, there) for there in (lambda p: p.v > 0.7 - 1.4 * p.along("z"), lambda p: abs(p.y - 4) > 2.4 * p.along("z") - 1.2))

fish = Model("carp")
body = fish.bone("body", pivot=(0, 4, 0))
shape.loft(body, [((0, 4, -6), 2, 2.4), ((0, 4, -3.5), 3.4, 5), ((0, 4.2, 1), 3.6, 6), ((0, 4, 5), 2, 3)], SCALES)
shape.eyes(body, (1, 1), mat.eye("#d8c060", glow=0, slit=False), SCALES, side="left", at=(1.6, 5, -4.4), lids=False)
body.box((0, 3, 6), BACK, center=(0, 8, 1))
tail = body.bone("tail", pivot=(0, 4, 5))
tail.box((1.4, 2.4, 3), SCALES, center=(0, 4, 6.2)).box((0, 6, 4), TAIL, center=(0, 4, 9.2))
for name, x in (("left_fin", 1.8), ("right_fin", -1.8)):
    body.bone(name, pivot=(x, 3, -1)).box((0, 2, 3), FIN, center=(x, 2, 0.4), rotation=(0, 0, 20 if x > 0 else -20))


def stroke(name, seconds, wide):
    clip = fish.clip(name, seconds, loop=True)
    chains.wave(clip, [body, tail], yaw=wide, lag=0.2, grow=1.8)
    return clip


stroke("swim", 0.6, 9)
stroke("float", 2, 3)
stroke("idle", 0.5, 14).add(body, rotate={0: (0, 0, 90), 0.5: (0, 0, 90)})                                # on land it lies on its side
mod.entity("carp", fish, width=0.5, height=0.5, health=4, drops=["cod"],
           wild=b.wild(["#is_river", "#is_ocean"], weight=6, group=(2, 5), place="water"),
           behavior=[b.swim(speed=3, land="gasp"), b.wander(), b.flee(["players"], within=5)])

raft = Model("raft")
deck = raft.bone("deck", pivot=(0, 2, 0))
for i in range(5):
    shape.round(deck, (4.4, 4.4, 28 - i % 2 * 2), mat.bark("#7a5636", seed=i), center=(4.6 * (i - 2), 2.2, 0))
for z in (-9, 9):
    deck.box((23, 0.8, 2.4), mat.cloth("#b89a62", fold=0), center=(0, 4.6, z))
deck.locator("seat", (0, 5, 3))
life.breathe(raft.clip("float", 4, loop=True), deck, amount=0.6)
mod.entity("raft", raft, width=1.4, height=0.5, alive=False, health=10, drops=["oak_log"], seats="seat",
           behavior=[b.swim(speed=6, turn=90, surface=True, sink=0.5, land="stay"), b.ride(item=None)])
```

- `surface=True` stays on top, with `sink` of its height below the water. Without it a creature dives.
- `land`: `"walk"` also climbs ashore (`wander(swim=0.8)`: how much of its time it is in the water), `"gasp"` jumps about and dries out, `"stay"` lies there.
- Its clips are `swim` and `float`; without them it plays `walk` and `idle`. Bedrock players see the same, since the server moves it.
