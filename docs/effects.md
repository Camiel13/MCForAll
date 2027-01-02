# Effects and sounds

An effect is a set of particles with sound, real light, damage, and what it does to [the camera and the screen](screen.md). It works on its own or from a creature, on Java and
Bedrock, from the same numbers.

```python
from mcforall import Model, behavior as b, fx, mat, mod, sound

mod.sound("roar", sound.roar(2.2, seed=1), sound.roar(2.0, seed=2), distance=48)      # the game picks a variant
mod.sound("fire", sound.fire(1.5))
mod.effect("breath", fx.fire_breath(palette="frost", length=6, sound="fire"))
mod.effect("blast", fx.explosion(size=3, strength=12, sound=mod.sound("boom", sound.explosion(3))))
mod.effect("dust", fx.Effect([
    fx.particles("smoke", rate=20, length=1.5, spread=60, speed=(0.5, 1.5), drag=1, gravity=-0.5, life=(0.8, 1.4),
                 size={0: 0.2, 1: 0.9}, color={0: ("#b8a88c", 0.6), 1: ("#b8a88c", 0)}, spin=40),
]))

toad = Model("toad")
body = toad.bone("body", pivot=(0, 3, 0))
body.box((8, 6, 8), mat.color("#5c7a3a"), center=(0, 3, 0))
body.locator("mouth", (0, 3, -4))
toad.clip("idle", 2, loop=True).rotate("body", {0: (0, 0, 0), 1: (2, 0, 0), 2: (0, 0, 0)}, ease="smooth")
toad.clip("spit", 2).rotate("body", {0: (0, 0, 0), 0.4: (-12, 0, 0), 0.6: (6, 0, 0), 2: (0, 0, 0)}, ease="smooth") \
    .effect("breath", "mouth", start=0.5, end=1.6).sound("roar", at=0.1, pitch=1.3).mark("fire", at=0.5).mark("stop", at=1.6)
mod.entity("toad", toad, width=0.6, height=0.5, behavior=[b.hunt(players="hurt"), b.breath("spit", damage=2, range=6, at="mouth")])
```

- **From a clip**: `clip.effect(name, locator, start, end)`, or with `fx.burst(...)` itself in place of a name, follows the locator, along with every turn of the head. It goes the way the
  locator looks: forward in the model. What an attack does `at=` a locator, a `ray` too, begins there as every Java player sees that locator at that moment. For flames and beams from a head with
  `shape.jaws`: `head.locator("mouth", jaws.breath)`, between the open jaws, and let the clip open them before it begins.
- **On its own**: `/mcfa effect my_mod:blast ~ ~ ~ 1.5` (place and scale), or from Java `Mcfa.effect("my_mod:blast").play(level, at)`: see [in a mod of your own](integrate.md).
- **Always**, for as long as a creature is there: `mod.entity(..., effects=[fx.loop("dust", "vent")])`, with the name of a locator or a bone, or the bone itself. An effect alone comes out of its body. See [light](light.md) and [fog](fog.md).
- Palettes: `fire`, `frost`, `soul`, `poison`, `void`, one color such as `"#b63cff"` that the rest is made from, or six of your own: core, hot, middle, dark, smoke, dust.
- `fx.particles` is the building block, and there are general ones with a sprite and a color: see [your own effects](#your-own-effects).
- **In a place, for good**: `/mcfa ambient place vent my_mod:dust ~ ~ ~` lets it go on there; it is saved with the world. Inside a block it comes out of the ground above that, and the
  answer says so, or how far it hangs above the ground. `/mcfa ambient list` and `/mcfa ambient remove vent`. In a structure: `plan.effect(...)`, see [structures](structures.md).
- **Soft edges**: clouds, smoke, fire and glows fade out just before the ground, a wall or a creature, so that no line shows where they meet. `soft=` on
  `fx.particles` says how far before, as a share of the size; 0 is a hard edge. Java only: on Bedrock ground mist starts a little higher instead.
- Look at it with `mcfa preview --effect blast` (a sheet by day and by night, with a small cross where the effect starts; `--moving 4` lets it fly along, for a trail), then in the
  game with `mcfa lab film`.
- `mcfa check` warns about effects with too many particles at once. `lite` has half as many, `epic` half as many more.

## Your own effects

```python
from mcforall import Model, behavior as b, fx, mat, mod, shape, sound

rune = fx.sprite(["..X..", ".X.X.", "X.X.X", ".X.X.", "..X.."], ["XXXXX", "X...X", "..X..", "X...X", "XXXXX"])       # two little pictures; each particle takes one
mod.effect("runes", fx.Effect([
    fx.particles(rune, rate=6, life=3, size={0: 0.1, 0.2: 0.3, 1: 0.3}, color={0: ("#c79bff", 0), 0.2: "#c79bff", 0.8: "#8a5cff", 1: ("#8a5cff", 0)}, attach=True, light=True,
                 orbit=fx.Orbit(radius=0.9, turn=60, rise={0: 0, 0.2: 0.3, 1: 0.5})),
], length=3))
mod.sound("cast", sound.tune("a4 e5 a5", 0.09, "chime") + sound.whoosh(0.9, 0.7).volume(0.4))
mod.effect("cast", fx.gather(color=["#ffffff", "#c79bff"], seconds=0.9) + (fx.circle("#c79bff", 1.6, 2.5) + fx.burst("star", "#e8d5ff", 24, speed=6)).after(0.9))
mod.effect("charge", fx.warn(seconds=1.2, lane=(8, 2)) + fx.wave(3).after(1.2))                      # shows where a blow comes, before it does
mod.effect("breath", fx.warn(seconds=1.5, cone=(6, 60), color="#c79bff"))
mod.effect("claws", fx.slash("#ffffff", marks=3) + fx.slash("#ffffff", angle=150, marks=3).after(0.25))
mod.effect("autumn", fx.fall("leaf", ["#c8742a", "#8a3d1a"], area=6, height=5, speed=0.9, size=0.3))
mod.effect("chips", fx.Effect([fx.particles("shard", burst=20, spread=80, speed=(3, 9), gravity=16, life=(0.6, 1.2), size=(0.08, 0.3), spin=400, color="#dff2ff")]))      # large and small ones
mod.effect("comet", fx.trail("star", ["#ffffff", "#8fd8ff", "#3a5cff"], rate=50, size=0.5, life=1))
mod.effect("lava", fx.burst("ember", ["#fff2c0", "#ff8a2a", "#7a1a08"], 9, size=0.35, speed=7, spread=30, gravity=14, life=1.6, bounce=0.4,       # drops that jump, smoke and hiss out
                            trail=fx.particles("puff", film="life", rate=16, life=0.8, size={0: 0.15, 1: 0.5}, color=("#5a504a", 0.5)),
                            end=fx.particles("spark", burst=4, spread=70, speed=(1, 3), gravity=9, life=0.4, size=0.12, color="#ffb45a", stretch=0.05, facing="speed")))
mod.effect("torch", fx.fire(0.6))
mod.effect("won", fx.pillar("#ffe9a0", 6) + fx.confetti(count=24) + fx.fireworks(["#ffd36a", "#ff5a7a"], height=9).after(2))
mod.effect("spot", fx.Effect([fx.particles("scorch", color="#1a1210", burst=1, life=20, size=1.5, facing="surface", light=False)]))      # on what was hit: the floor, a wall or a ceiling

stone = mat.stone("#5c5a66")
altar = Model("altar")
foot = altar.bone("foot")
foot.box((14, 3, 14), stone, center=(0, 1.5, 0))
shape.round(foot, (8, 9, 8), stone, center=(0, 7, 0))
foot.box((12, 2, 12), stone, center=(0, 12, 0))
gem = altar.bone("gem", pivot=(0, 19, 0))
gem.box((4, 6, 4), mat.glow("#c79bff"), center=(0, 19, 0), rotation=(0, 45, 0))
gem.locator("gem", (0, 19, 0))
altar.clip("idle", 4, loop=True).rotate(gem, {0: (0, 0, 0), 4: (0, 360, 0)}).move(gem, {0: (0, 0, 0), 2: (0, 1.5, 0), 4: (0, 0, 0)}, ease="smooth")
mod.scenery("altar", altar, width=0.9, height=1.4, effects=[fx.loop("runes", "gem"), fx.light("gem", 9, "#c79bff")],
            behavior=[b.on("used", effect="cast", sound="cast", at="gem", cooldown=3)])
```

### The ready-made ones

A color, a sprite, a palette, a block and numbers may come in any order: `fx.wave(3, "#59e0c8")` is `fx.wave("#59e0c8", 3)`.

| Effect | Is |
|---|---|
| `fx.burst(sprite, color, count, size, speed, spread, gravity)` | some that fly apart: a hit, coins, hearts, feathers |
| `fx.trail(sprite, color, rate, size, life)` | what something that moves leaves behind; with `long=6` a line without gaps behind something fast, such as a claw in a dive |
| `fx.aura(sprite, color, radius, height, turn, arms, around)` | around a creature or a thing; with `arms` a spiral, with `height=0` a halo; `around="forward"` stands up behind it |
| `fx.gather(sprite, color, radius, seconds)` | drawn in from all sides, before something big |
| `fx.fall(sprite, color, area, height, speed)` | snow, leaves, rain, ash over a place |
| `fx.splash(color, size)`, `fx.wave(color, radius)` | into water; a ring over the ground, up and down over the blocks |
| `fx.fire(size, palette, smoke, area)` | something that burns, as long as it plays: a torch, a campfire, a wreck |
| `fx.pillar(color, height, width, seconds)` | a curtain of light on its place: a treasure, a goal, somebody appears. Thin and tall, as `height=60, width=0.4`, it is a beam that you see from afar |
| `fx.fireworks(color, height, count, size)`, `fx.confetti(colors, count)` | a rocket that opens into stars; scraps that flutter down |
| `fx.whirl(color, radius, height, turn, debris, strength)`, `fx.swarm(sprite, color, count, radius)` | a tornado, a dust devil, which with `strength` takes along who comes near; fireflies, gnats, spirits |
| `fx.land(becomes, radius, chance, seconds, high)` | nothing to see: turns the surface into something else, see [below](#land-that-changes) |
| `fx.force(way, speed, radius, seconds, lift, what)` | nothing to see: moves players, creatures, items and [bodies](physics.md#blow-pull-and-whirl) away, towards, around or along |
| `fx.arc(color, length, branches, wild, strikes)`, `fx.ray(color, length, width, seconds)` | [from here to there](#from-here-to-there): electricity, a laser |
| `fx.slash(color, size, angle, marks)`, `fx.circle(color, radius, seconds, sprite, facing)` | the mark of a blade, or with `marks=3` of claws; a sign on the ground, or with `facing="forward"` a gate |
| `fx.warn(radius, seconds, color)`, with `lane=(8, 2)` or `cone=(6, 60)` | where a blow lands and when: a shape on the ground that fills up until then, readable on snow and in the dark |

### Particles in detail

- **A color** is one, or a list that every particle goes through: `["#ffffff", "#8fd8ff", "#1c4fb0"]`. White first and dark last looks like heat.
- **Sprites**: `glow`, `flame`, `fire`, `smoke`, `puff`, `cloud`, `spark`, `ember`, `ring`, `flash`, `chunk`, `beam`, `shaft`, `star`, `dot`, `drop`, `leaf`, `flake`, `bubble`, `slash`, `circle`, `shard`, `spiral`,
  `scorch`, `heart`, `note`, or your own with `fx.sprite`: rows of characters, a function, or a .png.
- **No two the same**: `size=(0.1, 0.3)` gives each a size of its own between those, and `vary=0.6` with a size that changes makes some of them up to 60% smaller.
- **Fewer on Bedrock**: `bedrock=0.4` shows Bedrock players four of ten. For what fills the air around everybody: a phone has to draw it too, on a small screen.
- **Around something**: `orbit=fx.Orbit(radius, turn, rise, arms, sweep, around)` on `fx.particles`. A tornado is `Orbit(radius={0: 0.3, 1: 2}, rise={0: 0, 1: 4}, turn=400)`.
- **Like a film**: `film="life"` goes through the pictures of a sprite once in the life of each particle, `film=12` goes round 12 a second. `puff` is smoke that swells and
  dissolves, `fire` a tongue of fire that licks; a sprite of your own takes as many pictures as you give it.
- **What it leaves**: `trail=fx.particles(..., rate=20)` comes out of a particle on its way, `end=fx.particles(..., burst=12)` where its life is over. With `collide="end"` that is
  where it hits something: a drop that splashes. On Bedrock the game does not tell these how large the effect was played, so they keep their own size.
- **How it moves**: `bounce=0.5` with `collide=True` jumps up again, `sway=(0.4, 2)` swings like a leaf, `stretch=0.05` with `facing="speed"` makes a fast spark a streak,
  `tall=3` a particle that is higher than wide, and `facing="upright"` one that stays straight up, as a flame does.
- **On whatever is hit**: `facing="surface"` is the same mark on what is nearest within a block, the floor, a wall or a ceiling: `b.body(on_hit=...)` with it leaves its spot on the wall that
  the ball flew against. On a wall the top of the picture is up.
- **On the ground**: `facing="ground"` is a mark that lies on the blocks, such as a burnt spot, a ring or a sign. It falls on them from straight above: over steps, slabs and stairs, down the sides of a
  hole and up a wall, weaker the further it is from the height of its middle. It looks for the ground up to 1.5 blocks under the effect. Higher in the air there is less of it, and then nothing. Soot does not
  stay on water. `facing="level"` floats flat in the air instead, `ahead` blocks high. On Bedrock a mark on uneven ground does not turn, and what a creature always carries, or
  comes in a stream, lies level.
  A stain, `scorch` or a sprite of your own, runs on over the edge of a block, as something wet would. For a ring or a line of your own, `runs=False` shows down the side what is at the edge, so it stays whole.
- **Which way**: from a clip or a locator it goes where that looks: forward, unless `bone.locator("exhaust", (0, 6, 8), looks="back")` says `"back"`, `"up"`, `"down"`, `"left"`, `"right"` or `(x, y, z)`. It turns
  along with the bone. What the server plays in a place (`b.on`, `on_death`, `/mcfa ambient`) goes up; `/mcfa effect` goes where you look, or up from the console. What burns, explodes or splashes goes up in any
  case: `up=True` on `fx.particles`. Smoke, puffs, clouds and flames that something always carries (`fx.loop`) go up by themselves when neither the locator nor its bone says which way; `up=False` stops that.
- **What is before what**: particles are drawn from far to near, so smoke hides a light behind it, and a light before it stays whole. On Bedrock the game decides.
- Good ones have **layers**: something bright and short, something colored that lasts, and a few slow ones that stay behind. Add them with `+` and `.after()`.
- **Larger or smaller**: `fx.explosion(3).larger(2)` is the same effect twice as large in as many seconds, with all that it does: how far its blast, its light and its shake reach goes along, and how hard they are does not.
  That is for a creature that became larger, or for a small one of the same kind.

## Parts that move by themselves, and where effects come out

`fx.lively(bone, ...)` lets a part of a model live on its own, whatever clip plays and also between two clips: a halo, runes that float around somebody, a rotor, a wheel, a crystal. Clips stay as they are.

```python
from mcforall import Model, behavior as b, fx, mat, mod

seer = Model("seer")
robe = seer.bone("robe", pivot=(0, 0, 0))
robe.box((8, 14, 6), mat.cloth("#3a3560"), center=(0, 7, 0))
head = seer.bone("head", pivot=(0, 14, 0))
head.box((6, 6, 6), mat.color("#c9a184"), center=(0, 17, 0))
halo = head.bone("halo", pivot=(0, 23, 4))
for turn in range(0, 180, 30):
    halo.box((14, 1, 0.6), mat.glow("#ffd86a"), center=(0, 23, 4), rotation=(0, 0, turn))
halo.locator("rim", (0, 23, 4))
head.touches("robe")                                                               # its chin goes into the collar, on purpose
runes = seer.bone("runes", pivot=(0, 9, 0))                                         # an empty middle, with four stones around it
for x, z in ((10, 0), (-10, 0), (0, 10), (0, -10)):
    runes.box((2, 3, 2), mat.glow("#8fd8ff"), center=(x, 9, z))
seer.clip("idle", 3, loop=True).rotate(head, {0: (0, 0, 0), 1.5: (6, 0, 0), 3: (0, 0, 0)}, ease="smooth")
mod.entity("seer", seer, width=0.7, height=1.4, look=head, behavior=[b.wander()], effects=[
    fx.lively(halo, turn=20, around="forward", bob=1, wobble=5),                     # turns behind the head, and swings after it
    fx.lively(runes, turn=60, bob=(1.5, 4), pulse=0.1, lag=0.25, stirs={"hurt": 4, "speed": 2}),     # faster and brighter as it runs, and wild when it is hit
    fx.loop(fx.aura("star", "#ffe9a0", radius=0.6, height=0, around="forward"), "rim")])            # goes along with the halo

copter = Model("copter")
hull = copter.bone("hull", pivot=(0, 6, 0))
hull.box((8, 6, 14), mat.metal("#8a93a0"), center=(0, 6, 0)).locator("exhaust", (0, 6, 7), looks="back")
rotor = hull.bone("rotor", pivot=(0, 10, 0))
rotor.box((26, 0.5, 2), mat.color("#2c3038"), center=(0, 10, 0))
copter.clip("hover", 2, loop=True).rotate(hull, {0: (0, 0, 0), 1: (3, 0, 0), 2: (0, 0, 0)}, ease="smooth")
mod.entity("copter", copter, width=0.9, height=0.7, behavior=[b.fly(), b.wander()], effects=[
    fx.lively(rotor, turn=1080, when="!broken"),                                     # runs down as soon as the flag is on
    fx.loop(fx.trail("smoke", ["#8a8f98", "#5a5f68"], rate=8, size=0.4, life=0.8), "exhaust")])

spring = Model("spring")
stone = spring.bone("stone")
stone.box((10, 3, 10), mat.stone("#7d7468"), center=(0, 1.5, 0))
for k, (x, z) in enumerate(((40, 10), (-30, 25), (5, -45))):
    stone.locator(f"crack{k}", (x, 2, z))                                            # blocks away from it, where the land may be higher or lower
mod.scenery("spring", spring, width=0.7, height=0.3, effects=[fx.loop(fx.steam(), f"crack{k}", on="ground") for k in range(3)])
```

- **What it does**: `turn` degrees per second around its pivot, `around` "up", "forward" or "side" as the bone lies; `bob` pixels up and down; `wobble` degrees to and fro; `pulse` swells and shrinks, and what glows on it goes
  along. The last three also take how long that lasts: `bob=(1.5, 4)`.
- **It hangs after what carries it**: `lag` seconds, 0.1 for something that floats close by, 0.3 for something that drifts. It swings on when that stops, and never comes loose. Without `bob` and `wobble` it is fastened, as a rotor is.
- **What livens it up**: `stirs={"hurt": 3, "attack": 2, "speed": 1.5, "angry": 3}` says how many times as fast it goes, and brighter too: at a blow, during a clip that plays once, by how fast it goes, or while a flag is on.
  What floats answers to a blow and an attack by itself. `fx.loop(..., stirs={...})` does it for an effect: more particles, and what orbits goes faster (Java).
- **Give it a bone of its own** with the pivot in its middle. What hangs on that bone goes along, also locators with effects and lights. `mcfa preview --clip` shows how it swings after the clip.
- **Out of the ground**: `fx.loop(effect, at, on="ground")` looks for the surface above or below its place, up to 16 blocks away, as the land is there. Without ground there is nothing, and the log of the server says so.
- `mcfa check` says it when an effect comes out of nothing, more than two blocks beside its model, and when something that lies on the ground (`fx.warn`, `fx.circle`) starts from a locator that is too high: then nobody would see it.
  Write `at="feet"` in that step. The log of the server says it when something that stands still has an effect inside a block.

## From here to there

```python
from mcforall import fx, item, mod

mod.effect("zap", fx.arc("#9fd8ff", length=8) + fx.Effect(sounds=["entity.lightning_bolt.impact"]))
mod.effect("laser", fx.ray("#ff6a5a", length=12, width=0.8, seconds=0.4))
mod.item("zapper", item.draw(" ca", " oc", "o  ", c="#7a4a2a", a="#9fd8ff", o="#4a3a5a"), stack=1, tool=True,
         does=[item.on("used", to="aim", ray="zap", damage=6, reach=20, cooldown=1)])
```

A line of light reaches exactly to where it is aimed, however far that is; it gets longer, not thicker, and sparks fly off at its end.

- **Aimed**: as `ray=` of an item or of behavior; `/mcfa effect my_mod:zap ~ ~1 ~ to ~ ~1 ~9`; or from Java `Mcfa.effect("my_mod:zap").play(level, from, to)`.
- **From a clip**, from `fx.loop` or without a goal it goes `length` blocks the way of the locator: a coil that crackles.
- **Your own**: `fx.particles("beam", paths=[...], along=True)` with pieces of a line along z, and `there=True` on what belongs at the far end.
- The ordinary particles of an effect that is used as a ray come once per block or so, all along it.

## Explosions and lightning

```python
from mcforall import Model, fx, mat, mod, sound

mod.sound("boom", sound.explosion(4))
mod.effect("blast", fx.explosion(3, strength=12, sound="boom", rubble=6))                              # everything, with pieces of blocks that fly away
mod.effect("puff", fx.explosion(2, "frost", strength=0, shake=0, phases=("flash", "shockwave", "smoke")))
mod.effect("mine", fx.explosion(4, blocks=True, sound="boom") + fx.phase("smoke", 7).after(0.4))       # a crater, and more smoke later
mod.effect("bolt", fx.lightning(24, "#b9a4ff", branches=5, damage=8))

keg = Model("keg")
keg.bone("keg", pivot=(0, 5, 0)).box((8, 10, 8), mat.color("#70502f"), center=(0, 5, 0))
mod.entity("keg", keg, width=0.5, height=0.65, health=4, on_death="mine")
```

- **Phases**: `flash`, `fireball`, `shockwave`, `debris`, `sparks`, `smoke`, `embers`, and `scorch`, a burnt spot that stays on the ground, steps and walls for a while and only comes when you name it:
  `phases=fx.PHASES`. Choose with `phases=`, or make one with `fx.phase(name, size)`.
  Effects add up with `+`, and `.after(seconds)` lets one come later, with its light, its shake and its damage.
- **Rubble** is of the blocks that lie there, and high in the air there is none: `rubble=8`, or `fx.Rubble(...)` for its size, spin and material. See [physics](physics.md).
- **Thrown back**: `knockback` pushes away from the middle, and who stands on the ground is soon held by it. `lift=8` throws them two blocks up as well, and then they fly: `fx.Blast(damage=4, radius=8, knockback=2, lift=8)`.
- **Damage** is strongest in the middle and less behind cover: what cannot see the middle gets less, or nothing. At the edge a fifth of it is left. Something large feels it against its side too, however far that is from its feet. For the same damage everywhere within the radius, put your own on it: `fx.Effect([], blast=fx.Blast(damage=8, radius=3, even=True))`, or use a
  [step of an attack](behavior.md#an-attack-of-your-own) with a `radius`.
- **Craters** are off. With `blocks=True` hard blocks resist as they do in vanilla, and nothing breaks while the game rule `mob_griefing` is off, whoever set it off.
- `fx.lightning(height, color, branches, damage, width, strikes, vanilla)` comes down on the place where you play it: a thin first line, the bolt, and `strikes` flashes in all, each
  along another way, with light that flickers. `vanilla=True` shows the ordinary bolt of the game, for both platforms, without its fire.


## Land that changes

`fx.land` turns the surface around the place into something else, up hills and down valleys. Everybody sees it, and it stays.

```python
from mcforall import behavior as b, fx, item, mod

wither = {"grass_block": ["podzol", "coarse_dirt"], "#leaves": "air", "short_grass": "dead_bush", "#flowers": "dead_bush"}
mod.effect("blight", fx.burst("smoke", "#4a3a5a", 30, spread=180) + fx.land(wither, radius=10, chance=0.8, seconds=3))
mod.effect("snowfall", fx.land({"air": ["snow", "snow[layers=2]"], "water": "ice"}, radius=7, seconds=1.5))
mod.item("frost_horn", item.draw("..w", ".ww", "cc.", c="#8fdcff", w="#ffffff"), does=[item.on("used", to="aim", effect="snowfall", reach=24, cooldown=4)])
```

- **What becomes what**: a block of the game or of your mod, or a group such as `"#leaves"`, becomes one block or one of a list. It keeps what both have, such as the way that stairs look.
- `"air"` is the place on top of the ground, for what lies or grows there: snow, flowers, a carpet, fire. Only where that block can stand.
- Only what lies open changes, so stone deep in the ground stays. `high` is how far up and down it reaches from the place: small in a room, larger on a hill.
- `chance=0.2` changes one in five, `seconds` lets it spread from the middle to the edge, which is a little ragged.
- Nothing changes while the game rule `mob_griefing` is off. To put back what was there, play a second effect with the blocks the other way around.

## Sounds

An effect takes the name of a sound: `fx.explosion(3, sound="boom")`, or more of them with `fx.Effect(sounds=[(0, "crack", 1, 1), (0.4, "rumble", 0.7, 1)])` as (seconds, sound,
volume, pitch). How to make one: [sounds.md](sounds.md).

## What each player gets

| | Java with the mod | Bedrock through Geyser |
|---|---|---|
| Particles | played by the client itself, smooth at any speed of the server | particles of the pack, from Bedrock's own animation or one packet |
| Faint light | as its opacity says | thinner in the pack: that game mixes light itself and not the numbers of colors, so a glow of 0.1 would look like one of 0.35 at night |
| Light | the server shows a light block for a moment; the world does not change | the same |
| Sound | from the client jar | from the pack |

What happens on the screen is in [the camera and the screen](screen.md). Effects that the server starts (`/mcfa effect`) reach Bedrock through a packet that Geyser's API does not offer. If a Geyser update changes it,
the log says so once and they see vanilla particles in about the same color instead. A Java player without the mod always sees those.
