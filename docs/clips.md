# Clips

A clip moves bones over time. Values are added to the rest pose of the bone.

```python
import math
from mcforall import Model, mat, mod

bird = Model("bird")
body = bird.bone("body", pivot=(0, 6, 0))
body.box((4, 4, 6), mat.color("#c94f3d"), center=(0, 6, 0))
for side, x in (("right", -2), ("left", 2)):
    body.bone(f"{side}_wing", pivot=(x, 7, 0)).box((6, 1, 4), mat.color("#8f3428"), center=(x * 2.5, 7, 0))

bird.clip("fly", length=0.5, loop=True) \
    .rotate("right_wing", lambda t: (0, 0, 40 * math.sin(math.tau * 2 * t))) \
    .rotate("left_wing", lambda t: (0, 0, -40 * math.sin(math.tau * 2 * t))) \
    .move("body", lambda t: (0, -math.cos(math.tau * 2 * t), 0))

bird.clip("nod", length=0.8) \
    .rotate("body", {0: (0, 0, 0), 0.2: (25, 0, 0), 0.8: (0, 0, 0)}, ease="smooth")

mod.entity("bird", bird, width=0.5, height=0.6, default_clip="fly")
```

- `rotate` (degrees), `move` (pixels) and `scale` (1 is normal) take keys `{seconds: (x, y, z)}`, a function of the time, or one value for the whole clip. A 0 is the rest pose.
- `ease`: `linear`, `smooth`, `in` or `out`, between every two keys. `flow` runs through all keys without stopping. Eased keys and functions are sampled 20 times a
  second, so every platform plays exactly the same lines.
- `loop`: `True` starts over, `False` plays once and goes back to the default clip, `"hold"` stays on the last frame.
- `rotate`, `move` and `scale` set a track once. `add(bone, rotate=..., move=..., scale=...)` puts movement on top, as often as you like.
- `light("throat", {0: 1, 0.5: 2})` changes how strong a light glows, see [models](models.md).
- `fade({0: 1, 2: 0})` lets the whole model become see-through, with its glow and its shadow: see [a ghost](#a-ghost-that-fades).
- `mark("hit", at=0.5)` names a moment; behaviors do their damage exactly then.
- `sound("roar", at=0.2)` and `effect("breath", "mouth", start, end)`: see [effects](effects.md).
- The default clip is the first looping one, or `default_clip` of the entity.

## Two layers

A looping clip is a **base**: standing, walking, flying. The game picks it from how the creature moves (`idle`, `walk`, `run`, `fly`, `glide`, `hover`, `narrow`, `plunge`, `swim`, `float`). `glide` is flying with the wings still: on its way down, and in turns with beats when it flies level. Not while it gets going or climbs: then it beats its wings, at once and faster. `narrow` is flying where the wings have no room, between two walls: draw them in. `plunge` is coming down after it died in the air. Without a clip of that name it plays `fly`.
Every other clip is an **action** on top of the base, and only takes over the bones that it moves. So a bite without leg tracks also
works while walking. Every change between clips blends per bone, in a quarter of a second and longer for something large. What moves goes on the way that it was going while the next clip takes over, so nothing
freezes in between, and wings go on with the beat that they were in (on Bedrock a looping clip begins at its own beginning; an action comes in from the pose that was there, as on Java). `model.clip(..., blend=0.6)` says how long it takes to leave that clip: long for something heavy that comes to rest, `0` for a machine that snaps back.

`look=[*neck, head]` in `mod.entity` turns those bones towards the target, on top of every clip. `model.clip(..., look=0)` switches that off.

## A body that answers to its movement

A clip does not know that the creature turns, halts or lands just then. The game adds that on top of every clip, on Java and Bedrock, without any setting:

- it leans into a bend, on foot a little and in the air a lot; its nose goes up and down when it climbs, dives, gets going or halts
- it gives way for a moment when it lands
- tails, tentacles and other chains that point back or down swing after it, and swing out when it stands still again
- a neck goes ahead: into the bend, up before it climbs and down before it dives. A neck is what `look=` names when that is four bones or more, with the head
- wings beat faster when it climbs, and slower when it goes down (on Java; on Bedrock they always beat as fast as the clip)
- on foot it takes its time to get going and to halt: a fox two ticks, an elephant half a second
- it turns as slowly as its size asks, evenly and without jerks, and what flies or swims goes where its nose points: it never flies backwards, unless `drift=True` lets it hang like a ghost. `look=` bones follow a target in the same way

Two settings of `mod.entity` change it. `sways=[tail, left_ear, right_ear]` says what swings, with chains, bones or their names: `()` is nothing, and leaving it out is every `rig.chain` that points
back or down and carries nothing else. `weight=2` moves twice as heavy as its size, `0` starts, halts and turns without any of this.

```python
from mcforall import Model, behavior as b, chains, gait, mat, mod, rig

fur, tip = mat.color("#c8702e"), mat.color("#f0e3cc")
fox = Model("fox")
body = fox.bone("body", (0, 8, 0))
body.box((3.6, 5, 12), fur, center=(0, 10, 0))
legs = []
for end, z in (("front", -4), ("back", 4)):
    leg = rig.leg(body, f"left_{end}", [(2.4, 9, z), (2.6, 5, z + 0.8), (2.6, 1, z)]).dress([(1.8, 2.2), 1.4], fur)
    leg.foot.box((1.8, 1, 2.6), tip, center=(2.6, 0.5, z - 0.4))
    legs += [leg, leg.mirrored()]
tail = rig.chain(body, "tail", rig.curve((0, 10, 6), (0, 9, 11), (0, 8, 18), count=5)).dress([2.4, 3.4, 1.6], fur)
head = body.bone("head", (0, 11, -6))
head.box((4.4, 4, 5), fur, center=(0, 12, -8))
head.locator("mouth", (0, 11, -10.6))
ears = []
for side, x in (("left", 1.4), ("right", -1.4)):
    ear = head.bone(f"{side}_ear", (x, 14, -7))
    ear.box((1.4, 2.4, 0.8), tip, center=(x, 15, -7))
    ears.append(ear)

walk = fox.clip("walk", **gait.pace(legs, speed=1.8))  # the length that fits legs of this size
gait.body(walk, body, bob=0.3, sway=0.3, lower=1.2)
chains.follow(walk, tail)                              # the swing of the walk itself
gait.walk(walk, legs, lift=1.5)
gait.run(fox.clip("run", **gait.pace(legs, "run", speed=5)), legs, body, head)
bite = fox.clip("bite", 0.6, look=0.8).rotate("head", {0: (0, 0, 0), 0.2: (-25, 0, 0), 0.3: (25, 0, 0), 0.6: (0, 0, 0)}, ease="smooth").mark("hit", 0.3)

mod.entity("fox", fox, width=0.7, height=0.9, speed=0.26, look=head, sways=[tail, *ears], behavior=[b.wander(speed=0.6), b.hunt(), b.melee("bite", damage=3, reach=1.3, at="mouth")])
```

- An action that moves those bones itself, such as a blow with the tail, does so exactly as you drew it: they stop swinging for as long as it lasts.
- Hitboxes, locators and riders go along with all of it. A thing (`alive=False`) and what `b.body` moves have none of it: physics turn those.
- `mcfa check` and the pictures show the clips alone. Leave a tail some room beside the legs, for it goes up to 45 degrees aside in a sharp turn.
- An action that leaves the legs alone lets it walk on: see [how it fights](behavior.md).

## Building blocks

| Part | What it does |
|---|---|
| `clip.poses({0.4: "crouch"})` | from pose to pose, with the poses of `model.pose` |
| `life.idle(clip, body, legs, ...)` | stands and lives: breathes, blinks, looks around and shifts its weight; also apart as `life.breathe`, `blink` and `sway` |
| `gait.walk(clip, legs)` | legs walk; feet stand still on the ground at the `speed` of the clip |
| `gait.run(clip, legs, body, neck)` | legs run, with moments in the air: a gallop, a trot or bounds, and the body goes along |
| `gait.swim(clip, legs)` | legs hang loose in the water and trail behind the body, or paddle |
| `gait.pace(legs, "run", speed=5)` | the length, loop and speed of a clip in which legs of this size take steps as a real animal does |
| `gait.body(clip, body)` | the body bobs, rolls and turns over the feet |
| `gait.stand(clip, legs)` | feet stay where they are while the body moves |
| `gait.lift(clip, leg, path)` | one foot goes along a path: a stomp, a kick, a claw that rakes |
| `gait.fly(clip, legs, trail, fold)` | legs in the air: they hang from the body, stream out behind it or reach forward with their claws, and swing after its wing beats |
| `gait.tuck(clip, legs, amount)` | legs pulled up and kept there, for something small or for lying down |
| `gait.lie(clip, body, amount)` | the body comes down until it touches the ground, for who is stunned, sleeps or sits |
| `gait.hop(clip, body, legs)` | goes in jumps, with legs or without |
| `gait.roll(clip, wheels)` | wheels, a ball or a log roll at the `speed` of the clip |
| `chains.slither(clip, chain)` | a snake, an eel or a flying dragon: every part follows the same track |
| `wings.fold` / `wings.beat` / `wings.pose` | folded wings, a beat from shoulder to fingertip, or your own pose |
| `wings.dive(clip, wings, amount)` | a spear, as a falcon that stoops: wings shut, neck and tail in one line |
| `chains.wave` / `chains.bend` | a wave through a neck or tail, or a bend shared by its bones |
| `chains.reach(clip, neck, to, point="mouth")` | the end of a neck, tail or trunk goes to a point or along a path, and all its bones bend for it: a bite at the ground, a head that drinks |
| `chains.follow(clip, tail)` | the tail swings after the body, like a row of springs |
| `chains.rest_on_ground(clip, tail)` | bends it up where it would go through the ground |
| `chains.keep_clear(clip, tail, body)` | turns a tail, neck, arm, leg or wing just enough to stay out of other parts |
| `arms.reach(clip, arm, point)` | a hand goes to a point or along a path; shoulder and elbow follow |
| `arms.hold(clip, thing, way)` | what a hand holds stays upright, or points where you say, whatever the arm does |
| `arms.swing(clip, arms)` | arms swing against the legs while walking |
| `attack.Strike(clip, windup, hit)` | a curve with wind-up, hit and recovery; marks the moment `hit` |
| `motion.wave`, `step`, `bump`, `curve` | small curves for your own functions; `clip.rotate(crown, motion.wave(6, x=1, z=1.6))` sways like a treetop |

A leg has a hip, a knee and a foot, one more joint for a hock, or only `(hip, foot)` for something short: that one slides into the body a little.
They work on the parts that `rig.leg`, `rig.chain`, `rig.arm`, `rig.wing` and `rig.feathered` return. Call them after the movement of the body: feet and tails react to it.
For steps that are long for the legs the body comes down by itself, by a fifth of the legs at most; `gait.body(..., lower=2)` lets it go lower still. When that is not enough, `mcfa check`
tells which length of the clip, or which speed, does fit.

- `gait.walk` and `gait.stand` see from the joints how a leg stands. Under the body (dog, horse) it swings forward and back; sideways
  (spider, crab, scorpion) it turns around the hip, with the knee up. Use `toes=0` for sideways legs.
- Give legs in pairs from front to back: front left, front right, ... Two legs take turns, four walk like a horse, and with six or more
  neighbours take turns. `phases` sets your own order.
- The `speed` of the walking clip has to fit the `speed` of the entity: vanilla walks about `43 * speed * speed` blocks per second (0.2 is
  1.7, 0.3 is 3.9), and the clip plays at most 3 times faster to keep up. `mcfa check` warns when the feet would slide.
- `chains.keep_clear` comes after all other movement of those parts, and before `rest_on_ground`. Without bones to avoid it stays out of everything. When two parts are in each
  other's way, name the one that should give way: `chains.keep_clear(fly, wings)`. Where there is no room at all it lets go, and `mcfa check` tells.
- A folded wing (`wings.fold`) finds its own place beside the body, whatever its width; legs that swing past it need `chains.keep_clear(walk, wings)`.
- A bird walks and stands with its wings shut: `wings.fold(clip, wings)`. Half folded they stick out by more than half of what they do in flight, and `mcfa check` says so.
- For an overhead curved tail striking forward, base segments rotate `+X` while outer segments rotate `-X` to uncoil past the head instead of curling into the back.

### Walking, running, and legs in the water

An animal does not run by walking faster: its legs would only patter. Give it a clip `walk` for strolling and a clip `run` for hunting and fleeing. The game plays `run` by itself as soon as the creature goes faster than halfway between the
speeds of the two, and `walk` again when it slows down. In the water it plays `swim`, and `float` when it stays in one place.

```python
from mcforall import Model, behavior as b, chains, gait, life, mat, mod, rig, shape

hide, belly = mat.fur("#6b6a64"), mat.fur("#b9b2a2")
hound = Model("hound")
body = hound.bone("body", (0, 13, 0))
shape.round(body, (6, 7, 17), hide, center=(0, 13.5, 0))
neck = body.bone("neck", (0, 15, -7))
shape.round(neck, (4.4, 5, 6), hide, center=(0, 16.5, -9))
head = neck.bone("head", (0, 18, -11))
shape.round(head, (5, 5, 6), hide, center=(0, 18.5, -13))
head.box((2.6, 2.4, 4), belly, center=(0, 17.6, -17))
head.locator("mouth", (0, 17, -19))
tail = rig.chain(body, "tail", [(0, 15, 8), (0, 13, 13), (0, 10, 17)]).dress([2.4, 2.8, 1.4], hide)
front = rig.leg(body, "left_front", [(3.2, 11.4, -5), (3.4, 6.4, -4), (3.4, 1, -5)]).dress([(2.4, 3), 1.8], hide)
back = rig.leg(body, "left_back", [(3.4, 11.6, 6), (3.6, 7.4, 4.4), (3.6, 4.4, 8), (3.6, 1, 7)]).dress([(2.2, 3.4), 2, 1.6], hide)
for leg in (front, back):
    leg.foot.box((2, 1, 3), hide, center=(leg.joints[-1][0], 0.5, leg.joints[-1][2] - 0.6))
legs = [front, front.mirrored(), back, back.mirrored()]

life.idle(hound.clip("idle", 5, loop=True), body, legs, neck=[neck, head], tail=tail)
walk = hound.clip("walk", **gait.pace(legs, speed=1.7))
gait.body(walk, body, bob=0.4, lower=0.6)
gait.walk(walk, legs, lift=1.6)
run = hound.clip("run", **gait.pace(legs, "run", speed=5))
gait.run(run, legs, body, neck)
chains.wave(run, tail, pitch=8)
swim = hound.clip("swim", 0.9, loop=True)
gait.swim(swim, legs, paddle=0.8)                      # a dog rows; a crocodile only trails: paddle=0
bite = hound.clip("bite", 0.6).rotate(head, {0: (0, 0, 0), 0.2: (-20, 0, 0), 0.3: (20, 0, 0), 0.6: (0, 0, 0)}, ease="smooth").mark("hit", 0.3)

mod.entity("hound", hound, width=0.8, height=1.3, speed=0.26, look=[neck, head],
           behavior=[b.wander(speed=0.6), b.swim(speed=3, surface=True), b.hunt(), b.melee("bite", damage=3, reach=1.4, at="mouth")])
```

- `gait.pace(legs, speed=...)` knows how animals do it: long legs take slow, long steps, short legs quick ones. Give the speed that the creature really has, so that the clip plays as you made it. With `speed=0.26` that is `43 * 0.26 * 0.26`,
  so 2.9 blocks per second; strolling at `b.wander(speed=0.6)` 1.7, and hunting, which is 1.7 times as fast, 5.
- **What players can do**: they walk 4.3 and sprint 5.6 blocks per second. What flees faster than that cannot be hit without a bow. A rabbit that is fun to catch flees at 4 to 5, with pauses.
- Dogs, cats, horses and deer gallop (the default). `style="trot"` is for something heavy or calm, `style="bound"` for hares and weasels, or use `gait.hop` with a longer and higher jump in the clip `run`. Two legs run as people do.
- In the water nothing stands on the ground: `gait.walk` or `gait.tuck` in a clip `swim` leaves legs sticking out. What swims with its tail lets its legs trail (`gait.swim(clip, legs)`); what stays in one place paddles a little.
- In the air nothing stands either. `gait.fly(f, legs)` in a clip `fly` lets legs hang and swing after the beats, with trail=1 out behind it and with trail=0.1 straight down for a clip `hover`; `gait.fly(dive, front, trail=grab, toes=-35)`
  with a grab that goes to -0.8 brings the claws forward. `amount` lets them come from the ground and go back to it, for a takeoff and a landing. `mcfa check` says it when legs stand in the air, or hang there as of wood.
- The last thing that says how a leg stands is what counts: after `gait.stand`, a `gait.tuck` or `gait.fly` takes over.
- Something heavy shows it: `gait.walk(w, legs, step="entity.ravager.step", dust=fx.shake(0.2, 0.2, 12))` gives every foot that lands a sound and an effect.
- `mcfa check` counts the steps at the speeds that the creature really has, and says it when the legs patter.

### A dive that ends on the ground

`wings.dive` makes the shape, and in the air the game points the whole of it where it really goes; so the clip does not turn the body itself. `gait.lie` lets it down on the ground afterwards, and
`gait.tuck` comes after that. The attack does the moving: see [an attack of your own](behavior.md#an-attack-of-your-own).

```python
from mcforall import Model, behavior as b, chains, fx, gait, life, mat, mod, motion, rig, wings

m = Model("falcon")
BACK, WING = mat.color("#5b6b80", grain=0.1), mat.color("#46536a", grain=0.1)
body = m.bone("body", pivot=(0, 15, 0))
body.box((7, 6, 12), BACK, center=(0, 15, 0))
neck = rig.chain(body, "neck", [(0, 17, -5), (0, 20, -7), (0, 23, -8)]).dress([4, 3.4], BACK)
head = neck[-1].bone("head", pivot=(0, 23, -8))
head.box((4, 4, 5), BACK, center=(0, 24.5, -9.5))
head.box((1.4, 1.6, 2), mat.color("#e0b040"), center=(0, 24, -13))
tail = rig.chain(body, "tail", [(0, 15, 6), (0, 13.5, 11), (0, 12, 16)]).dress([5, 5], WING)
left = rig.feathered(body, "left_wing", (3, 17, -3), 7, 7, 16, WING, BACK)
leg = rig.leg(body, "left_leg", [(2.6, 14.5, 1), (2.6, 7.5, 2.5), (2.6, 1, 1)])
for part, high in zip(leg.bones, (6.5, 6.5, 1)):
    part.box((1.6, high, 1.6), mat.color("#e0b040"), center=(part.pivot[0], part.pivot[1] - high / 2 if high > 1 else 0.5, part.pivot[2]))
both, legs = [left, left.mirrored()], [leg, leg.mirrored()]

idle = m.clip("idle", 4, loop=True)
life.breathe(idle, body, then=[head])
wings.fold(idle, both)
gait.stand(idle, legs)
walk = m.clip("walk", 0.7, loop=True, speed=1.3)
wings.fold(walk, both)
gait.walk(walk, legs)
fly = m.clip("fly", 0.6, loop=True)
wings.beat(fly, both, body=body)
gait.fly(fly, legs)

stoop = m.clip("stoop", 4.2).mark("up", 0.1).mark("drop", 1.1).mark("land", 1.8)
spear, lies = motion.curve({0.7: 0, 1.0: 1, 1.75: 1, 1.9: 0}), motion.curve({1.75: 0, 1.9: 1, 3.4: 1, 4.0: 0})
wings.pose(stoop, both, fold=motion.curve({0: 1, 0.2: 0.2, 0.7: 0, 1.9: 0.1, 3.4: 0.1, 4.1: 1}), lift=motion.curve({0: 0, 0.4: 45, 0.8: 0, 4.2: 0}))
wings.dive(stoop, both, spear, neck=neck, head=head, tail=tail)
gait.lie(stoop, body, lies)
chains.rest_on_ground(stoop, tail)
gait.tuck(stoop, legs, motion.curve({0.1: 0, 0.5: 1, 3.4: 1, 4.0: 0}))
m.clip("peck", 0.8).rotate("neck1", {0: (0, 0, 0), 0.3: (-25, 0, 0), 0.4: (50, 0, 0), 0.8: (0, 0, 0)}, ease="smooth").mark("hit", 0.4)

mod.entity("falcon", m, width=0.9, height=1.5, health=30, speed=0.25, moves={"hover": "fly"}, behavior=[
    b.wander(fly=0.5), b.hunt(), b.fly(speed=12, low=5, high=9),
    b.melee("peck", damage=3, reach=1.6, at=None, where="ground"),
    b.attack("stoop", b.at("up", climb=5, until="drop"), b.at("up", to="spot", effect=fx.warn(2.5, seconds=1.6)), b.at("drop", leap=True, to="spot", until="land"),
             b.at("land", fly="down"), b.at("land", radius=2.5, damage=8, push=8, effect=fx.wave(3)), range=(0, 18), cooldown=6, where="air")])
```

### A walk and a bite

```python
from mcforall import Model, attack, chains, gait, mat, mod, rig

skin = mat.color("#7d6a4f")
lizard = Model("lizard")
body = lizard.bone("body", (0, 8, 0))
body.box((6, 5, 14), skin, center=(0, 9, 0))
legs = []
for end, z in (("front", -5), ("back", 5)):
    leg = rig.leg(body, f"left_{end}", [(3, 8, z), (4, 4, z + 1), (4, 1, z)]).dress([(2, 2.5), 1.5], skin)
    leg.foot.box((2.5, 1, 3), skin, center=(4, 0.5, z - 0.5))
    legs += [leg, leg.mirrored()]
tail = rig.chain(body, "tail", rig.curve((0, 9, 7), (0, 8, 14), (0, 6, 22), count=4))
tail.dress([3, 1.4], skin)
head = body.bone("head", (0, 10, -7))
head.box((4, 4, 5), skin, center=(0, 10, -9.5))

walk = lizard.clip("walk", 0.8, loop=True, speed=0.6)   # blocks per second
gait.body(walk, body, bob=0.3, sway=0.4, lower=1)
chains.follow(walk, tail)
gait.walk(walk, legs, lift=1.5)

bite = lizard.clip("bite", 0.8, look=0.5)
strike = attack.Strike(bite, windup=0.3, hit=0.4)
bite.add(head, rotate=strike((-20, 0, 0), (25, 0, 0)), move=strike((0, 0, 1), (0, 0, -3)))

mod.entity("lizard", lizard, width=0.8, height=0.8, look=head)
```

### A body that bends

A body of several bones bends along its length. Its legs hang on the first and the last bone, and `gait` keeps the feet in place whatever the spine does:

```python
from mcforall import Model, chains, gait, mat, mod, rig

fur = mat.color("#8a6f52")
hound = Model("hound")
hips = hound.bone("hips", (0, 13, 8))
hips.box((7, 7, 7), fur, center=(0, 13, 8))
spine = rig.chain(hips, "spine", [(0, 13.5, 5), (0, 13.5, 0), (0, 14, -5), (0, 14, -11)]).dress([(6.4, 6.6), (7, 8), (7.6, 9)], fur)
chest = spine[-1]
legs = []
for bone, end, z in ((chest, "front", -8), (hips, "back", 9)):
    leg = rig.leg(bone, f"left_{end}", [(4, 11, z), (4.8, 6, z + 1.5), (4.8, 1, z)]).dress([(2.6, 3.4), 2], fur)
    leg.foot.box((2.6, 1.6, 4), fur, center=(4.8, 0.8, z - 0.8))
    legs += [leg, leg.mirrored()]
neck = rig.chain(chest, "neck", [(0, 16, -10), (0, 19, -13), (0, 22, -15)]).dress([5, 4.4], fur)
head = neck[-1].bone("head", (0, 22, -15))
head.box((5, 5, 5), fur, center=(0, 23, -16.5)).box((3, 2.6, 4), fur, center=(0, 22, -20.5))

trot = hound.clip("trot", 0.7, loop=True, speed=1.3)
gait.body(trot, hips, bob=0.4, lower=1.8)
chains.wave(trot, spine, pitch=2.5, yaw=2)
gait.walk(trot, legs, lift=2.5)
mod.entity("hound", hound, width=0.8, height=1.4, speed=0.18, look=[*neck, head])
```

### Arms and hands

Arms reach for a point where the model stands, or for a place on one of its bones (`on=`). `amount` brings them there and back. What a hand holds turns along with the arm, so
a staff would point backwards as soon as the arm goes up: `arms.hold` keeps it upright, or points it where you say.

```python
from mcforall import Model, arms, chains, gait, mat, mod, motion, rig

skin, shirt = mat.color("#c08a5a"), mat.color("#3f5f8f")
guard = Model("guard")
hips = guard.bone("hips", (0, 13, 0))
hips.box((7.6, 4, 4.6), shirt, center=(0, 13, 0))
chest = hips.bone("chest", (0, 15, 0))
chest.box((9, 9.4, 5.4), shirt, center=(0, 19.4, 0))
head = chest.bone("head", (0, 24, 0))
head.box((7, 7, 7), skin, center=(0, 27.7, -0.4))
leg = rig.leg(hips, "left_leg", [(2.2, 12, 0), (2.3, 7, 0), (2.3, 1.5, 0)]).dress([(3.6, 4), 3.2], shirt)
leg.foot.box((3.6, 2, 6), skin, center=(2.3, 1, -1))
arm = rig.arm(chest, "left_arm", [(6.4, 22.6, 0), (6.9, 18, 0.4), (7.1, 13.6, 0)]).dress([3.2, 2.7], shirt)
arm.hand.box((3, 3, 3), skin, center=(7.1, 12.4, 0))
legs, both = [leg, leg.mirrored()], [arm, arm.mirrored()]
spear = both[1].hand.bone("spear", (-7.1, 12.4, -1))
spear.beam((-7.1, 1, -1), (-7.1, 33, -1), 1, mat.wood("#7a5230"), axis="y")
spear.beam((-7.1, 32, -1), (-7.1, 37, -1), (2, 0.8), mat.metal("#b8c0c8"), axis="y")

walk = guard.clip("walk", 0.9, loop=True, speed=1.2)
gait.body(walk, hips, bob=0.4, lower=2)
gait.walk(walk, legs, lift=2)
arms.swing(walk, both)
chains.keep_clear(walk, both)

salute = guard.clip("salute", 1.6, look=0.2)
arms.reach(salute, arm, (5.6, 28, -4), on=head, amount=motion.bump(0, 0.4, 1.6, hold=0.6))

thrust, there = guard.clip("thrust", 1.2), motion.bump(0, 0.3, 1.2, hold=0.4)
arms.reach(thrust, both[1], {0: (-9, 17, 1), 0.35: (-9, 17, 1), 0.5: (-5, 20, -7), 0.8: (-5, 20, -7), 1.2: (-9, 17, 1)}, amount=there)
arms.hold(thrust, spear, way=(0, 0, -1), amount=there)
mod.entity("guard", guard, width=0.7, height=2, speed=0.17, look=head)
```

## Without legs

Not everything walks. These three take the `speed` of the clip, so nothing slides, and go together with all other movement:

```python
from mcforall import Model, behavior as b, chains, gait, life, mat, mod, rig, shape

SCALES = mat.over(mat.spots(mat.scales("#5f7f2e", 2.2, contrast=0.5), "#2f3f1a", 6, 0.4), "#d0c08a", side="down")
snake = Model("snake")
body = snake.bone("body", pivot=(0, 4, 0))
neck = rig.chain(body, "neck", rig.curve((0, 4, 0), (0, 4, -12), (0, 12, -20), (0, 20, -20), count=5)).dress([(8, 7), (6, 6)], SCALES)
tail = rig.chain(body, "tail", [(0, 4, 7 * i) for i in range(11)]).dress([(8, 7), (9, 7), (8, 7), (5, 6), (1.6, 6)], SCALES)
head = neck[-1].bone("head", pivot=(0, 20, -20))
shape.loft(head, [((0, 20, -18), 6, 5), ((0, 20.5, -23), 9, 6), ((0, 20, -29), 6, 4)], SCALES)
shape.eyes(head, (1.6, 1.6), mat.eye("#f0c020"), SCALES, at=(4, 22, -25), side="left")
chains.slither(snake.clip("idle", 5, loop=True), tail)                       # no speed: it lies still in its bends
chains.slither(snake.clip("walk", 1.6, loop=True, speed=2.2), tail)
mod.entity("snake", snake, width=1.2, height=1.4, speed=0.23, look=[*neck, head], behavior=[b.wander()])

slime = Model("jelly")
blob = shape.round(slime.bone("blob", pivot=(0, 6, 0)), (13, 11, 13), mat.glow(mat.crystal("#6fd04a", size=4), 0.2), center=(0, 5.5, 0))
gait.hop(slime.clip("walk", 0.9, loop=True, speed=2), blob, high=9, step="entity.slime.squish")
life.breathe(slime.clip("idle", 4, loop=True), blob)
mod.entity("jelly", slime, width=0.8, height=0.75, speed=0.2, behavior=[b.wander()])

barrel = Model("barrel")
log = barrel.bone("log", pivot=(0, 7, 0))
shape.loft(log, [((-9, 7, 0), 12, 12), ((0, 7, 0), 14, 14), ((9, 7, 0), 12, 12)], mat.wood("#8a5e34"), round=0.3)
gait.roll(barrel.clip("walk", 1.1, loop=True, speed=2.5), log)
mod.entity("barrel", barrel, width=1, height=0.9, speed=0.24, behavior=[b.wander()])
```

`gait.hop` sinks in where it lands, and with legs all of them push off together. When `gait.roll` does not come out at a whole number of turns, it says which length of the clip does. A wave up and
down, for something long that flies or swims: `chains.slither(clip, chain, way="up")`.

## A ghost that fades

`clip.fade` says how much there is to see of the whole model: 1 is solid, 0 is gone. What glows on it and its shadow go along, and nobody sees the boxes inside. This ghost is half there while it floats, and goes
up in the air when it dies. `on_death=False` leaves out the cloud of the game.

```python
from mcforall import Model, behavior as b, mat, mod, shape, sound

SHEET = mat.fur("#b9d4e6")
m = Model("wisp")
body = m.bone("body", pivot=(0, 12, 0))
shape.round(body, (12, 18, 10), SHEET, center=(0, 14, 0))
head = body.bone("head", pivot=(0, 22, 0))
shape.round(head, (9, 9, 9), SHEET, center=(0, 27, 0))
eyes = head.bone("eyes", pivot=(0, 27, -4), light="eyes")
for x in (-2, 2):
    eyes.box((1.5, 2, 1), mat.glow("#7ffcff"), center=(x, 27, -4.6))

m.clip("idle", 4, loop=True).move(body, {0: (0, 0, 0), 2: (0, 1.5, 0), 4: (0, 0, 0)}, ease="flow").fade({0: 0.8, 2: 0.4, 4: 0.8})
m.clip("death", 2, loop="hold").move(body, {0: (0, 0, 0), 2: (0, 10, 0)}).fade({0: 0.8, 1.8: 0})
mod.entity("wisp", m, width=0.8, height=1.9, health=12, on_death=False, voice=b.voice(death=sound.sparkle()),
           behavior=[b.wander()])
```

After a clip that fades it is solid again, unless the clip that follows fades too: that is why `idle` and `death` both begin at 0.8. The hitbox and the name stay, so it can still be hit. For somebody who
cannot be seen at all, give it the effect of invisibility.

## Through a gate

`clip.gate` cuts a creature off at a plane: what is past it is not there. So it goes into a rift, a mirror or a painting nose first and is gone when its tail is in, and with `out=True` it comes out of the next one the
same way. The gate is a locator ahead of its nose, and stands still in the world from the moment that you give. An effect that comes out of that locator from then on stays there as well: that is the picture of the
gate. Put the locator on a bone that no clip moves, and let the creature really fly or run through: a dash, a leap, or `me.go` from its mind.

```python
from mcforall import Model, behavior as b, fx, mat, mod, shape

SKIN = mat.scales("#4a3d7a")
m = Model("slipper")
body = m.bone("body", pivot=(0, 8, 0))
shape.round(body, (8, 8, 26), SKIN, center=(0, 8, 0))
eyes = body.bone("eyes", pivot=(0, 9, -13), light="eyes")
for x in (-3, 3):
    eyes.box((1.4, 1.4, 1), mat.glow("#ffe08a"), center=(x, 10, -13.2))
m.bone("ahead", pivot=(0, 8, 0)).locator("gate", (0, 8, -40))                    # 2.5 blocks ahead of its middle

m.clip("idle", 2, loop=True).move(body, {0: (0, 0, 0), 1: (0, 0.6, 0), 2: (0, 0, 0)}, ease="flow")
m.clip("walk", 0.8, loop=True, speed=3).move(body, {0: (0, 0, 0), 0.4: (0, 1, 0), 0.8: (0, 0, 0)}, ease="flow")
slip = m.clip("slip", 1.4).mark("go", 0.3).mark("in", 1.0)
slip.gate("gate", 0.2).effect("rift", "gate", 0.2).fade({0: 1, 1.0: 1, 1.05: 0, 1.3: 0, 1.4: 1})
mod.effect("rift", fx.Effect([fx.particles("ring", burst=1, life=0.9, facing="forward", size={0: 0, 0.2: 2.4, 0.8: 2.4, 1: 0}, color="#b63cff")]))
mod.entity("slipper", m, width=0.8, height=0.9, behavior=[
    b.wander(), b.hunt("always"),
    b.attack("slip", b.at("go", dash=9, until="in"), b.at("in", to="spot", teleport=True, ahead=-2), range=(3, 12), cooldown=5)])
```

On Bedrock nothing can be cut off: there it fades while it goes through.

## Poses

An attack, a jump or a greeting is easiest as a few stances with a name: how it winds up, and how it lands. `clip.poses` goes from one to the next.

- `model.pose("coil", {"neck": -40, "head": (10, 20, 0)}, move={"body": (0, 0, 2)})`: degrees and pixels from rest. One number nods, and positive is down. The name of a
  chain shares the turn between its bones. `base="coil"` starts from another pose; `.mirrored()` is the other side and `.part(0.5)` half of it.
- `clip.poses({0.4: "coil", 0.55: "snap"})` begins at rest; an action also ends there, and a loop ends as it began.
- `ease` is the way to a pose, for all of them or per moment. `in` speeds up and fits a blow, `back` goes too far and returns, `hold` stays and then jumps, `flow` runs
  through all of them without stopping.
- `lag=0.03` lets the movement run from the body outwards, which makes it look alive. The tips (jaw, hand, tail) arrive at the moment that you wrote; the body is ahead.
- Give the pose of the blow twice, 0.1 s apart, and it gets weight.
- `gait.stand(clip, legs)` after it keeps the feet on the ground.

```python
from mcforall import Model, chains, gait, life, mat, mod, motion, rig, shape

FUR, DARK = mat.fur("#9a7b4f"), mat.fur("#4b3a28")
lynx = Model("lynx")
body = lynx.bone("body", (0, 12, 0))
shape.loft(body, [((0, 12, -9), 5, 6), ((0, 12, -5), 7, 8), ((0, 12.5, 3), 6, 6.6), ((0, 12.5, 8), 5, 5)], FUR)
legs = []
for end, z in (("front", -6), ("back", 6)):
    leg = rig.leg(body, f"left_{end}", [(2.4, 11, z), (2.7, 6, z + (0.6 if end == "front" else -1)), (2.7, 1.4, z)]).dress([(2.8, 3.6), 2], FUR)
    leg.foot.box((2.6, 1.6, 3.4), DARK, center=(2.7, 0.8, z - 0.6))
    legs += [leg, leg.mirrored()]
neck = rig.chain(body, "neck", [(0, 14, -8), (0, 16, -10.5), (0, 18, -12)]).dress([4.6, 4], FUR)
head = neck[-1].bone("head", (0, 18, -12))
shape.round(head, (6, 5.4, 5), FUR, center=(0, 19, -13.6))
head.box((3.2, 1.7, 2.6), FUR, center=(0, 18.1, -17)).box((1.4, 0.9, 0.6), DARK, center=(0, 18.7, -18.2))
for side in (1, -1):
    head.box((2, 3, 1), FUR, center=(side * 2.2, 22.6, -12.8), rotation=(0, 0, side * 14)).box((0.8, 1.6, 0.6), DARK, center=(side * 2.6, 24.5, -12.8), rotation=(0, 0, side * 14))
eyes = shape.eyes(head, (1.6, 1.3), mat.eye("#b8962e", glow=0), DARK, u=0.55, v=0.3)
jaw = shape.mouth(head, (0, 17.2, -14.4), 2.8, 3.6, FUR, height=1, teeth=mat.horn()).jaw
tail = rig.chain(body, "tail", rig.curve((0, 13.5, 8), (0, 13, 12), (0, 10, 17), count=4)).dress([1.8, 1.4], mat.fade(FUR, DARK, "z", 0.6, 0.8))

idle = lynx.clip("idle", 6, loop=True)
life.idle(idle, body, legs, neck=[*neck, head], tail=tail, eyes=eyes)

lynx.pose("coil", {"body": -4, "neck": -30, "head": 20, "jaw": 30}, move={"body": (0, -1, 2.5)})
lynx.pose("snap", {"body": 5, "neck": 40, "head": -30, "tail": -20}, move={"body": (0, -0.5, -4)})
bite = lynx.clip("bite", 0.9)
bite.poses({0.35: "coil", 0.48: "snap", 0.58: "snap"}, ease={0.48: "in"}, lag=0.02).mark("hit", 0.48)
gait.stand(bite, legs)

# One paw goes along a path while the others stand
swat = lynx.clip("swat", 1).mark("hit", 0.42)
swat.add(body, rotate={0: (0, 0, 0), 0.28: (-6, 0, -5), 0.42: (5, 6, 0), 1: (0, 0, 0)})
gait.stand(swat, legs[1:])
gait.lift(swat, legs[0], {0: (0, 0, 0), 0.28: (1, 5, -2), 0.42: (-1.5, 2, -5), 0.55: (-1.5, 0, -4), 0.9: (0, 0, 0)}, toes={0: 0, 0.28: -30, 0.42: 25, 0.6: 0})

# The mouth goes to the water, and the whole neck bends for it
head.locator("mouth", (0, 17.4, -18))
drink = lynx.clip("drink", 3)
drink.add(body, rotate={0: (0, 0, 0), 0.6: (13, 0, 0), 2.4: (13, 0, 0), 3: (0, 0, 0)}, move={0: (0, 0, 0), 0.6: (0, -2, 0), 2.4: (0, -2, 0), 3: (0, 0, 0)})
gait.stand(drink, legs)
chains.reach(drink, neck, (0, 7, -18), point="mouth", look=(0, -1, -0.8), amount=motion.curve({0: 0, 0.6: 1, 2.4: 1, 3: 0}))
mod.entity("lynx", lynx, width=0.7, height=1.2, look=[*neck, head])
```

## Checking

`mcfa check` finds feet that slide or sink, feet that cannot come where they should, parts that go through each other ([models](models.md)), tails that go
through the ground, walks that are too slow for their creature, loops that jump, bones that tremble, sudden snaps, unknown bones and scales of 0.

What is meant to be so, you say in the clip itself. The warning names the word for it: `ground`, `overlap`, `slide`, `reach`, `snap`, `shake`, `jump`, `wings`, `patter`, `air` (legs that stand in the air) or `swoop` (a dive that goes up again). After it come the bones, with `*` for any text; without bones it goes for the whole clip.

```python
from mcforall import Model, mat, mod

egg = Model("egg")
nest = egg.bone("nest").box((14, 3, 14), mat.color("#6b5236", grain=0.3), center=(0, 1.5, 0))
for k in range(4):
    x, z = ((4, 0), (0, 4), (-4, 0), (0, -4))[k]
    egg.bone(f"shard{k}", (x, 4, z)).box((3 + 3 * (k % 2), 8, 6 - 3 * (k % 2)), mat.color("#e8dcc0", grain=0.1), center=(x, 7, z))
idle = egg.clip("idle", 2, loop=True)
hatch = egg.clip("hatch", 1.2, loop="hold")
for k in range(4):
    x, z = ((1, 0), (0, 1), (-1, 0), (0, -1))[k]
    hatch.move(f"shard{k}", {0: (0, 0, 0), 0.4: (9 * x, 3, 9 * z), 1.2: (16 * x, -20, 16 * z)}, ease="in")
hatch.on_purpose("ground", "shard*")               # the pieces sink away
mod.entity("egg", egg, width=0.9, height=0.7, behavior=[])
```

For parts that lie in each other in every clip, such as a sword in its sheath, there is `bone.touches(...)`: see [models](models.md).

`mcfa preview --clip fly --times 0 0.1 0.2` draws chosen moments, and `mcfa preview --clip bite --trail jaw` the path of a bone or locator, with a dot for every moment: a good
blow is an arc, with its dots far apart just before the hit. `mcfa review` names clips that look stiff: a base in which the body or head never moves, and an action
in which all bones are furthest at the same moment. In the game: `/mcfa play` and `/mcfa pose`, see [commands](commands.md).
