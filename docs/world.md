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

gait.walk(m.clip("walk", **gait.pace(legs, speed=1.3), look=0.3), legs, lift=1.2)
life.idle(m.clip("idle", 5, loop=True, look=0.7), body, legs, neck=head, eyes=eyes)
sit = m.clip("sit", 4, loop=True, look=0.6)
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
| `voice=b.voice(ambient, hurt, death, step, every, volume, pitch)` | its sounds: a name of `mod.sound`, a sound of the game, or one you make on the spot; `False` for silence, such as `step=False` |
| `drops=["bone", b.drop("feather", (0, 2), chance=0.5, looting=1)]` | what it leaves behind |
| `xp=5` | experience for the player who kills it |
| `wild=b.wild(["plains", "#is_forest"], weight, group, kind, light, height)` | where it appears by itself |
| `replaces="ender_dragon"` | it comes instead of the dragon of the End: see [below](#instead-of-the-ender-dragon) |
| `attributes={"armor": 8, "knockback_resistance": 1}` | other numbers of the game |
| `takes={"fire": 0, "projectile": 0.5, "freezing": 2}` | what kinds of damage count for; with fire at 0 it does not burn |
| `flinch=12` | how many degrees a blow throws it back for a moment, on top of whatever it does. By itself a small creature a lot and a large one hardly, and one with a clip `hurt` not; `0` for never |
| `weight=2`, `sways=[tail, ear]` | how heavy it moves, and what swings after its body: see [clips](clips.md) |

- `kind="monster"` comes near players, mostly in the dark, goes away far from them, and is not there in Peaceful. `kind="animal"` comes with new
  land and stays. What you summon or place yourself always stays.
- `/mcfa wild my_mod:mossling` lists the biomes where it lives, and says whether it could appear where you stand, or why not.
- `/mcfa give my_mod:mossling` gives an item with a picture of the model that puts it in the world; it is with the spawn eggs in creative too.
  Scenery stands straight in its block, with its front to you.

## Instead of the ender dragon

`replaces="ender_dragon"` lets a creature come where the game would put its dragon: in a new End, when somebody calls it back with four crystals, and in a world where the dragon still lives, with the health that it had left.

```python
from mcforall import Model, behavior as b, fx, mat, mod

m = Model("moth_queen")
body = m.bone("body", pivot=(0, 14, 0))
body.box((12, 10, 26), mat.fur("#2a2338"), center=(0, 14, 0))
head = body.bone("head", pivot=(0, 16, -13)).box((9, 9, 8), mat.fur("#3b3150"), center=(0, 17, -17))
head.box((2, 3, 1), mat.glow("#c04cff"), center=(3, 18, -21.2)).box((2, 3, 1), mat.glow("#c04cff"), center=(-3, 18, -21.2))
for side, x in (("left", 1), ("right", -1)):
    body.bone(f"{side}_wing", pivot=(6 * x, 18, 3)).box((44, 1, 18), mat.membrane("#4a3f63", "#c04cff"), center=(28 * x, 18, 3))
fly, flap = m.clip("fly", 0.8, loop=True), m.clip("flap", 1.2).mark("gust", 0.6)
for side, x in (("left", 1), ("right", -1)):
    fly.rotate(f"{side}_wing", {0: (0, 0, 20 * x), 0.4: (0, 0, -35 * x), 0.8: (0, 0, 20 * x)}, ease="smooth")
    flap.rotate(f"{side}_wing", {0: (0, 0, 0), 0.5: (0, 0, -50 * x), 0.65: (0, 0, 20 * x), 1.2: (0, 0, 0)}, ease="smooth")
m.clip("death", 4, loop="hold").move(body, {0: (0, 0, 0), 4: (0, 40, 0)}, ease="smooth").fade({0: 1, 2: 1, 4: 0})

mod.entity("moth_queen", m, width=2, height=1.6, health=250, replaces="ender_dragon", title="Moth Queen", look=head, on_death=fx.explosion(4, "void", strength=0), behavior=[
    b.fly(speed=13, low=8, high=20), b.wander(fly=1), b.hunt("always", within=64), b.on("low", flag="angry"),
    b.attack("flap", b.at("gust", to="spot", radius=3, damage=7, push=12, lift=6, effect=fx.wave(3, "#c04cff")), range=(0, 24), cooldown=3)])
```

- **What stays as it is**: the bar at the top, with its name and health, the music, the portal, the egg, the gateways, the experience, both advancements and calling it back. So leave out `b.boss()`. `xp` and `drops` come on top of that.
- **What it brings itself**: everything else. For crystals that heal it, with the beam of the game, and that hurt it when somebody breaks one: `b.feed("end_crystal", heal=2, within=32, loses=10)`. For more health with more players:
  [`b.crowd()`](behavior.md#what-gives-it-strength). The dragon breaks blocks; yours only with a blast that does (`fx.explosion(3, blocks=True)`).
- **When the portal opens** and its experience comes free: at the end of its clip `death`, or at the mark `portal` in it. `death.mark("portal", 6)` lets that happen when it bursts, and its pieces can lie there for ten seconds more. The [fog around it](fog.md) is gone by then, for that is when the sky of the End comes back.
- It cannot `become` something else, for the fight would go on without it: give it phases with a flag. One mod can have one such creature, and with two of those mods the first one comes.
- **Dragon's breath** goes into a bottle when the cloud is its own: `run="data modify entity @e[type=area_effect_cloud,distance=..9,limit=1,sort=nearest] Owner set from entity @s UUID"`.
- Looking at it through a spyglass does not give "Is It a Plane?": that asks for the dragon of the game.
- `/summon ender_dragon` still gives the dragon of the game. When this mod is taken away, that one comes back within a minute.

## When this happens, do that

`b.on(event, ...)` is the block for ideas of your own. Put as many in the list as you like.

- **Events**: `used` (a player uses `item` on it; `"empty"` is a bare hand), `hurt`, `kill`, `target` and `calm` (it gets an enemy, it has none any
  more), `low` (health below the share `below`), `near` and `away` (a player comes `within` so many blocks, the last one leaves), `spawn`, `every`
  so many seconds, `day` and `night`, `battered`: it lost the share `lost` of its health in `during` seconds ([an example](behavior.md#harder-to-get-away-from)), `hit`: something with [physics](physics.md) hits anything faster than `over` blocks per second, `when`: what `when=` says becomes true, and
  `dying`: [a blow would kill it, and does not](#not-dead-yet).
- **What it does**: `clip`, `effect`, `sound`, `flag` or `toggle`, `add` or `set` a [number](#what-it-remembers), `drop`, `heal`, `summon` with `count` and `most`, `variant` to look like another of its [variants](#not-all-the-same-and-young-ones), `become` another entity of the mod (a chest that bites, a troll that turns to stone), `gone=True` to
  disappear, or `run` a command such as `"effect give @p speed 10"`. For `used`, `use="consume"` takes the item and `"wear"` wears it down, by `cost`.
- **A click gets one reaction**: the first `b.on("used", ...)` that fits what is in the hand and its `when`. So put the special ones, such as the third gift, before the usual one. Of every other event all reactions happen.
- **Whether**: `chance`, `cooldown` in seconds, and `when` a flag is on (`"angry"`) or off (`"!angry"`), or a number is right (`"fed>=3"`); `"tame & fed<3"` asks for both.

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
        b.on("low", below=0.5, flag="angry", clip="roar", stay=True, sound="entity.ravager.roar", summon="magma_cube", count=2, most=4),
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

It can also follow a number that everybody shares: `b.on("when", when="world.gate==1", flag="open")` opens every gate of the map at once, wherever the switch is.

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

`/mcfa wild crystal` says in which land it stands, and whether it could stand where you are. Land where players were before stays as it is, unless you ask for it with `b.scatter(..., old=True)`: then every piece of old land
gets it once, when somebody comes there again. Places where players spent more than 20 minutes stay empty, so nothing appears in a house.

### Not dead yet

With `b.on("dying", ...)` the blow that takes its last health does not kill it. It keeps one point, gets what `heal=` adds, does what you say and goes on; the next time it dies, unless you give a `cooldown=`. `on("low", ...)` is something
else: that happens while it still lives, so who kills it with one big blow skips it. What has to happen in any case, such as a second form, belongs in `dying`. What becomes something else that way did not die: its `drops=` and `xp=` belong to what it becomes. With `one_of=` a reaction does one thing out of a list, and never the same twice in a row.

```python
from mcforall import Model, behavior as b, fx, mat, mod

m = Model("knight")
m.bone("body", (0, 8, 0)).box((8, 12, 5), mat.metal("#8a93a0"), center=(0, 14, 0))
m.clip("idle", 2, loop=True).rotate("body", {0: (0, 0, 0), 1: (2, 0, 0), 2: (0, 0, 0)}, ease="smooth")
m.clip("kneel", 3).rotate("body", {0: (0, 0, 0), 0.6: (30, 0, 0), 2.4: (30, 0, 0), 3: (0, 0, 0)}, ease="smooth").move("body", {0: (0, 0, 0), 0.6: (0, -6, 0), 2.4: (0, -6, 0), 3: (0, 0, 0)}, ease="smooth")
m.clip("salute", 1).rotate("body", {0: (0, 0, 0), 0.5: (-12, 0, 0), 1: (0, 0, 0)}, ease="smooth")
m.clip("look", 1.5).rotate("body", {0: (0, 0, 0), 0.4: (0, 25, 0), 1.1: (0, -25, 0), 1.5: (0, 0, 0)}, ease="smooth")

mod.entity("knight", m, width=0.8, height=1.3, health=20, behavior=[
    b.wander(), b.hunt(),
    b.on("dying", clip="kneel", stay=True, heal=9, flag="humble", effect=fx.burst("spark", "#ffe9a0", 20), sound="item.totem.use"),
    b.on("every", every=8, one_of=[{"clip": "salute", "sound": "item.armor.equip_iron"}, {"clip": "look"}, {"effect": fx.burst("spark", "#cfd6e0", 6)}])])
```

## What it remembers

A flag is on or off. For everything that has more than two states a creature remembers whole numbers, by names that you choose. They all start at 0, and stay when the world is closed.

- `add="fed"` is one more, `add=("fed", -2)` two less, and `set=("phase", 2)` makes it 2; `{"fed": 1, "phase": 2}` does several.
- `when` compares them: `>=`, `<=`, `==`, `!=`, `>` or `<`. `b.on("when", when="fed>=3", ...)` happens once, at the moment that it becomes true.
- A name that begins with `player.` belongs to one player, and to this creature: who uses it, hurts it, is killed by it, becomes its enemy, or comes near. So `"player.gifts>=3"` is only true for who gave three.
- A bone, a light and an effect only know flags: let `b.on("when", ..., flag="full")` turn one on.
- `/mcfa number <who> fed` shows a number, and with a value behind it changes it.

### What goes along when it becomes something else

`become=` puts another entity of the mod in its place, with the same owner, name, enemy, variant and numbers. Its flags and its health do not go along: the new one begins with none and with full health. So a count goes on where it was,
which is what you want for how often somebody fed it, and not for how long a form lasts: a second form that waits for `turn>=5` as well would be over in the same moment. `mcfa check` warns about that. `keep=` says which numbers go along:

```python
from mcforall import Model, behavior as b, mat, mod

def slime(name, size, color):
    m = Model(name)
    m.bone("body").box((size, size, size), mat.color(color), center=(0, size / 2, 0))
    return m

# Every form lasts five seconds and counts by itself; how often it was fed stays
mod.entity("blob", slime("blob", 8, "#5fae5a"), title="Blob", health=20, behavior=[
    b.wander(), b.boss(), b.on("used", item="slime_ball", use="consume", add="fed"),
    b.on("every", every=1, add="turn"), b.on("when", when="turn>=5", become="big_blob", keep="fed")])
mod.entity("big_blob", slime("big_blob", 16, "#3f8f5a"), title="Big blob", health=60, behavior=[
    b.wander(), b.boss(), b.on("every", every=1, add="turn"), b.on("when", when="turn>=5&fed>=3", gone=True), b.on("when", when="turn>=8", become="blob", keep=False)])
```

`keep=True` is all of them and the usual way, `keep=False` none, `keep=("fed", "player.gifts")` these two.

## Numbers of a player, a team and the server

What a creature remembers is gone when the creature is. A number whose name begins with one of these belongs to nobody in particular, so every creature, item and block of the mod can change it and ask for it:

- `score.tasks`: of a player, wherever they are. `team.points`: of the team of the game that they are in (`/team`); who has none is a team of one. `world.bosses`: of the whole server.
- They work in `add`, `set` and `when` of `b.on`, `b.choice`, `item.on` and `block.on`. `when="world.bosses>=2"` fits everywhere where a `when` does; one about a player or team only where a player takes part, as with `player.`.
- An item or block remembers nothing itself, so these are the only ones that it knows.

```python
from mcforall import Model, behavior as b, block, item, mat, mod

mod.item("token", item.draw(".gg.", "gyyg", "gyyg", ".gg.", g="#b8862b", y="#f2cf63"))
for name, robe, wants in (("baker", "#d8c9a8", "wheat"), ("smith", "#5a5f66", "iron_ingot")):
    m = Model(name)
    m.bone("body").box((8, 12, 5), mat.color(robe), center=(0, 10, 0))
    m.bone("head", (0, 16, 0)).box((8, 8, 8), mat.color("#c99a76"), center=(0, 20, 0))
    # Each of them has a task once for every player, and both count for the village
    mod.entity(name, m, width=0.7, height=1.5, health=20, behavior=[
        b.on("used", item=wants, use="consume", when="player.done==0", add={"player.done": 1, "score.tasks": 1}, drop="token")])

m = Model("troll")
m.bone("body").box((14, 18, 10), mat.color("#5d7a4a"), center=(0, 9, 0))
mod.entity("troll", m, width=1, height=1.2, health=8, behavior=[b.wander(), b.on("hurt", when="!beaten", flag="beaten", add="world.trolls")])

mod.block("shrine", mat.color("#7d7a86"), does=[
    block.on("used", when="score.tasks>=2", heal=6, sound="block.beacon.activate"),
    block.on("used", when="world.trolls>=1", drop="diamond", set=("world.trolls", 0))])
mod.item("whistle", item.draw("ww.", "www", ".w.", w="#cfd6dd"), does=[item.on("used", summon="baker", when="score.tasks>=1", add="score.calls", cooldown=1)])

# tests/village.py
def tasks_of_two_people_count_together(t):
    t.use(t.spawn("baker", x=-2), "wheat")
    t.expect("one", lambda: t.number("score.tasks") == 1)
    t.use(t.spawn("smith", x=2), "iron_ingot")
    t.expect("two", lambda: t.number("score.tasks") == 2)
    t.use(t.spawn("baker"), "wheat")
    t.expect("another baker does not know this player", lambda: t.number("score.tasks") == 3)


def the_shrine_gives_once_for_a_troll(t):
    shrine = t.place("shrine", z=2)
    t.use(shrine)
    t.never("it gives something for nothing", lambda: t.dropped("diamond"), during=1)
    t.hit(t.spawn("troll", x=3))
    t.expect("the server knows", lambda: t.number("world.trolls") == 1)
    t.use(shrine)
    t.expect("a diamond", lambda: t.dropped("diamond") == 1)
    t.expect("and it is over", lambda: t.number("world.trolls") == 0)
```

They are scores of the game: they stay after a restart, `/scoreboard` shows and changes them as `my_mod.tasks`, `my_mod.points.team` and `my_mod.bosses.world`, and `/scoreboard objectives setdisplay sidebar my_mod.tasks` puts them on the screen, for
Bedrock players too. `/mcfa score score.my_mod.tasks 3` does it for yourself. The game keeps scores by the name of a player, so who takes another name begins again. `score.other_mod.tasks` is the number of another mod made with this tool.
Of several `on` of one item or block that fit, all happen; which ones fit is settled before the first changes a number.

## A home, a herd and a guard

- `b.home(within, chase, patrol, pause)`: it belongs where it appeared. `b.wander()` stays within so many blocks, and it comes back when it was led away. It leaves enemies alone that are more
  than `chase` blocks from its home. `patrol` is a round, in places seen from its home. `/mcfa home <who> [place]` gives it another home.
- `b.herd(leader, within, near, help)`: it lives with its own kind, and with everyone who has the same `leader`, another entity of the mod. They stay near who leads, never fight each other, and a blow
  on one is a blow on all: those with `b.hunt()` fight back together, those with `b.flee()` run together.
- `b.guard(of, within, follow)`: it stays with others, such as `"villager"`, `"players"` or something of the mod, and fights who hurts them or is after them.

Here a ram that leads its sheep around a stone, and a shrine keeper that knows who brought it something:

```python
from mcforall import Model, behavior as b, fx, mat, mod, shape


def beast(name, wool, size, horns=False):
    m = Model(name)
    body = m.bone("body", pivot=(0, 7, 0))
    shape.round(body, (9 * size, 8 * size, 13 * size), mat.fur(wool, length=2), center=(0, 7 + 3 * size, 0))
    head = body.bone("head", pivot=(0, 11 * size, -6 * size))
    shape.round(head, (5, 5, 6), mat.skin("#4a4038"), center=(0, 11.5 * size, -9 * size))
    shape.eyes(head, (1, 1), mat.eye("#2a2018", slit=False), mat.skin("#4a4038"))
    for x in (2.5, -2.5):
        if horns:
            head.beam((x, 13 * size, -8 * size), (x * 2.4, 11 * size, -6 * size), (2, 2), mat.stone("#d8ccb0"))
        for z in (-4 * size, 4 * size):
            leg = m.bone(f"leg_{'l' if x > 0 else 'r'}{'f' if z < 0 else 'b'}", pivot=(x, 7, z))
            leg.box((2.5, 7, 2.5), mat.skin("#4a4038"), center=(x, 3.5, z))
    m.clip("butt", 0.9).rotate("head", {0: (0, 0, 0), 0.3: (-25, 0, 0), 0.5: (35, 0, 0), 0.9: (0, 0, 0)}, ease="smooth").mark("hit", at=0.5)
    return m


mod.entity("ram", beast("ram", "#cfc4ae", 1.2, horns=True), width=1.0, height=1.3, health=24, speed=0.22, behavior=[
    b.wander(), b.home(12, chase=20, patrol=[(8, 0), (8, 8), (0, 8), (0, 0)], pause=2), b.herd("ram"), b.hunt(), b.melee("butt", damage=4, reach=1.8, knockback=1.5)])
mod.entity("ewe", beast("ewe", "#efe8da", 1.0), width=0.9, height=1.1, health=10, speed=0.22, behavior=[b.wander(), b.herd("ram", near=6), b.flee()])

keeper = Model("keeper")
robe = keeper.bone("robe", pivot=(0, 0, 0))
robe.box((9, 18, 7), mat.cloth("#4d5a78"), center=(0, 9, 0))
robe.bone("sash", pivot=(0, 12, 0), visible_when="pleased").box((9.6, 2, 7.6), mat.glow("#ffd27a"), center=(0, 12, 0))
face = robe.bone("face", pivot=(0, 18, 0))
face.box((7, 7, 7), mat.skin("#c9a184"), center=(0, 21.5, 0))
shape.eyes(face, (1.5, 1), mat.eye("#3a5a78", slit=False), mat.skin("#c9a184"))
keeper.clip("bow", 1.2).rotate("robe", {0: (0, 0, 0), 0.5: (18, 0, 0), 1.2: (0, 0, 0)}, ease="smooth")
keeper.clip("strike", 0.8).rotate("robe", {0: (0, 0, 0), 0.4: (25, 0, 0), 0.8: (0, 0, 0)}, ease="smooth").mark("hit", at=0.4)
mod.entity("keeper", keeper, width=0.7, height=1.6, health=30, speed=0.24, behavior=[
    b.home(4), b.wander(), b.guard("ewe"), b.hunt(players="hurt"), b.melee("strike", damage=5),
    b.on("used", item="wheat", use="consume", add={"gifts": 1, "player.gifts": 1}, clip="bow"),
    b.on("used", item="empty", when="player.gifts>=3", set=("player.gifts", 0), drop="emerald", clip="bow"),
    b.on("when", when="gifts>=5", flag="pleased", effect=fx.burst("spark", "#ffd27a", 16))])
```

## Not all the same, and young ones

`variants` gives a creature other looks, made with the same function: the bones stay the same, and boxes and materials differ. `sizes` says between which sizes one is made. Each one that comes into the world gets its own,
and keeps it. `b.breed(item)` lets two of them have a young one, small at first, that looks as one of its parents.

```python
from mcforall import Model, behavior as b, gait, life, mat, mod, rig, shape


def hen(name, color, tail):
    feathers, legs = mat.feathers(color, size=2), []
    m = Model(name)
    body = m.bone("body", pivot=(0, 5, 0))
    shape.round(body, (6, 6, 8), feathers, center=(0, 7, 0))
    body.bone("tail", pivot=(0, 9, 3.5), rotation=(-30, 0, 0)).box((3, 5, 1.5), mat.feathers(tail, size=2), center=(0, 11, 4))
    head = body.bone("head", pivot=(0, 9, -3))
    shape.round(head, (3.6, 5, 3.6), feathers, center=(0, 12, -4))
    shape.eyes(head, (1, 1), mat.eye("#20160c", slit=False), feathers, side="left", u=0.2, v=0.35)
    head.box((1.6, 1.2, 2), mat.color("#e0a13a"), center=(0, 12, -6.6))
    head.bone("comb", pivot=(0, 14, -4), visible_when="!young").box((0.8, 2, 3), mat.color("#c8322a"), center=(0, 15.2, -4))
    leg = rig.leg(body, "left", [(1.6, 5, 0), (1.6, 0.8, 0)])
    leg.dress(0.9, mat.color("#e0a13a"))
    leg.foot.box((2, 0.6, 2.6), mat.color("#e0a13a"), center=(1.6, 0.3, -0.6))
    legs += [leg, leg.mirrored()]
    gait.walk(m.clip("walk", **gait.pace(legs, speed=1.7)), legs, lift=1)
    life.idle(m.clip("idle", 4, loop=True), body, legs, neck=head)
    return m


mod.entity(
    "hen", hen("hen", "#c98a4a", "#5a3420"), width=0.5, height=0.9, health=6, speed=0.2, drops=["feather"],
    variants={"white": hen("white", "#ece6d8", "#d8cfba"), "black": (hen("black", "#34303a", "#1f2c30"), 0.3)}, sizes=(0.85, 1.1),
    behavior=[b.wander(), b.flee(), b.lure("wheat_seeds"), b.breed("wheat_seeds", grow=900, young=0.45), b.on("used", item="black_dye", use="consume", variant="black")])
```

- A variant has the weight 1, as the model itself has; `(model, 0.3)` comes less often. `/mcfa variant <who> black` changes one, and `own` is the model itself. `mcfa look` draws them all.
- The hitbox, its parts, seats and effects follow the size. The clips belong to all variants; a small one makes quicker steps.
- The flag `young` is on until it is grown: for what only a grown one has, or does (`when="!young"`). Food makes it grow faster.
- `variants` and `sizes` work for [scenery](#things-to-find-pick-and-trade) too, so that no two rocks are the same.

## Talking and trading

`b.talk` is a conversation: pages with a text, and choices that go to another page or do what `b.on` can do. `b.trade` is a shop, with items of the game and your own.

```python
from mcforall import Model, behavior as b, item, life, mat, mod, shape

mod.item("lens", item.draw("..GGGG..", ".GWLLLG.", "GWLLLLLG", "GLLLLLLG", "GLLLLLLG", "GLLLLDLG", ".GLLDLG.", "..GGGG..", G="#c99a3a", L="#8fd0e8", W="#eefaff", D="#5fa0c4"),
         title={"en_us": "Lens", "nl_nl": "Lens"}, lore="Ground by the peddler")

m = Model("peddler")
coat = m.bone("coat", pivot=(0, 0, 0))
coat.box((9, 16, 7), mat.cloth("#6a4a2e"), center=(0, 8, 0))
coat.box((10, 9, 5), mat.wood("#8a6238", plank=3), center=(0, 11, 6))
face = coat.bone("face", pivot=(0, 16, 0))
face.box((7, 7, 7), mat.skin("#c9a184"), center=(0, 19.5, 0))
shape.eyes(face, (1.5, 1), mat.eye("#4a3a20", slit=False), mat.skin("#c9a184"))
face.box((12, 1.5, 12), mat.cloth("#3f5a3a"), center=(0, 23.5, 0))
face.box((7.4, 4, 7.4), mat.cloth("#3f5a3a"), center=(0, 26, 0))
life.idle(m.clip("idle", 4, loop=True), coat, neck=face)
m.clip("bow", 1.2).rotate("coat", {0: (0, 0, 0), 0.5: (16, 0, 0), 1.2: (0, 0, 0)}, ease="smooth")

mod.entity("peddler", m, width=0.7, height=1.7, health=20, speed=0.2, look="face", behavior=[
    b.wander(), b.home(6),
    b.talk({
        "hello": ({"en_us": "Good day! What brings you here?", "nl_nl": "Goedendag! Wat brengt je hier?"}, [
            b.choice({"en_us": "What do you sell?", "nl_nl": "Wat verkoop je?"}, shop=True),
            b.choice("Do you need help?", to="work", when="player.errand==0"),
            b.choice("Here is your bread", cost=("bread", 3), set=("player.errand", 2), drop="lens", clip="bow", to="thanks", when="player.errand==1"),
            b.choice("Goodbye")]),
        "work": ("I have not eaten since the river.\nThree loaves of bread, and a lens is yours.", [
            b.choice("I will bring them", set=("player.errand", 1)), b.choice("Maybe later", to="hello")]),
        "thanks": ("You are too kind. Look at the stars with it!", [])}),
    b.trade(b.offer(("emerald", 6), "lens", most=3), b.offer("lens", ("emerald", 4)), b.offer(("glass", 4), "lens", also="gold_ingot"), again=600)])
```

- A choice can have a price (`cost`), a condition (`when`) and everything that `b.on` does. With `player.errand` it knows how far each player is; the server decides, so nobody can choose what is not there.
- Without choices a page has only a button to close it. `talk("Beware of the dog", title="Sign")` on [scenery](#things-to-find-pick-and-trade) makes something to read.
- More than one `talk`, each with a `when`, gives a friend another conversation than a stranger. What asks for an item, such as `b.lure` or `b.on("used", item=...)`, goes before a conversation.
- Everybody buys from the same stock, which is full again `again` seconds after the first sale. An item of yours is only paid with that item, not with what it looks like.
- Players get a dialog of the game, and on Bedrock a form. Before Minecraft 1.21.6 there are no dialogs: there it is a chest with a book to read and papers to click on. `/mcfa choose 1` picks the first choice too.

## Friends and enemies

- `b.tame(item, chance, follow, sit, defend)`: a player makes it theirs. It follows, appears beside its owner when they are far away, and fights
  who fights them. The flag `tame` is on from then, and `sitting` while it sits. `b.ride(item)` makes an owner as well.
- `b.lure(item)`: it comes to who holds that. `b.flee(of, within, hurt)`: it runs, or flies when it can, from who hurt it and from those kinds.
- `b.hunt(also=["sheep", "#undead", "mossling"])`: creatures of the game, tags, and entities of this mod.
- `inflict=("poison", 5)` on `b.melee` and `b.breath` gives who it hits an effect of the game, for so many seconds; a third number is the level.
- `b.boss(color, within, parts)`: a bar with its name and health. `b.bar(text, value, most)` is one for any other number that it remembers, see [what gives it strength](behavior.md#what-gives-it-strength).

It never hurts its owner, its riders, or creatures with the same owner.

## On Bedrock

Sounds, drops, bars, flags and items work the same. The item has its own name and picture there, but it is not in the creative menu: use `/mcfa give`.
On a touch screen the game shows no button for things that you can use; whether a long press does it was not checked.

## In the water

`behavior.swim` lets a creature live in water, or in lava: a fish, a duck, a crocodile, a sea monster, or a boat that somebody steers. Everything else works there as it does on land: `wander`, `hunt`,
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

- `surface=True` stays on top, with `sink` of its height below the water. Without it a creature dives, and leans up to `tilt` degrees (45) up or down while it does.
- `liquid="lava"` swims in lava and does not burn, `"any"` in every liquid, those of other mods too. `b.swim(liquid="lava", surface=True, sink=0.05)` walks over lava like a strider. `b.wild("#is_nether", place="lava")` lets it live there.
  A [mind](mind.md#above-and-below-the-ground) can let it dive, come up and leap out.
- It swims where its nose points, and turns in a curve. With `drift=True` it swims any way without turning, such as a jellyfish.
- It goes around what is in its way: a reef, a wall with a gap, a pillar. What cannot be reached it comes as near to as it can.
- `land`: `"walk"` also climbs ashore (`wander(swim=0.8)`: how much of its time it is in the water), `"gasp"` jumps about and dries out, `"stay"` lies there.
- Its clips are `swim` and `float`; without them it plays `walk` and `idle`. Bedrock players see the same, since the server moves it.
