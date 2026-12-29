# Models

A model is a tree of bones with boxes. Units are pixels: 16 is one block.

```python
import math
from mcforall import Detail, Model, mat, mod

STONE = mat.color("#7d7f86", grain=0.15)

def eyes(p):
    """A material is a function: it gets a patch and returns colors (height, width, 3)."""
    out = STONE(p)
    out[(abs(abs(p.u - 0.5) - 0.22) < 0.1) & (abs(p.v - 0.4) < 0.1)] = mat.rgb("#7df0ff")
    return out

golem = Model("golem")
body = golem.bone("body", pivot=(0, 8, 0))
body.box((10, 10, 6), STONE, center=(0, 13, 0))
head = body.bone("head", pivot=(0, 18, 0))
head.box((6, 6, 5), {**{f: STONE for f in ("south", "east", "west", "up", "down")}, "north": eyes}, center=(0, 21, -1))
head.locator("hat", (0, 24, -1))
for side, x in (("right", -3), ("left", 3)):
    golem.bone(f"{side}_leg", pivot=(x, 8, 0)).box((4, 8, 4), STONE, center=(x, 4, 0))
if golem.detail >= Detail.STANDARD:
    body.box((2, 4, 2), STONE, center=(4, 19, 1), rotation=(0, 0, 20))

mod.entity("golem", golem, width=0.8, height=1.5)
```

- **Directions:** +Y is up and the model looks towards -Z. Its own left is at +X and its right hand at -X. Sides are called as the model itself has them: `front`, `back`,
  `left`, `right`, `up` and `down`. The names of the game work too: `north` is the front, `west` the left and `east` the right.
- **Coordinates** are always model coordinates, also pivots of child bones.
- **Rotation** in degrees, applied X, then Y, then Z. Seen along the positive axis X and Z turn clockwise, Y the other way.
  `rotate x +` leans forward, `y +` turns to its right hand, `z +` drops its left side.
  A limb that hangs down goes the other way at its end: `x +` swings an arm or leg back, and `z +` swings it to its right, so a left arm goes in and a right arm goes out.
- **Faces** left out of a material dict stay open. Faces that sit inside another box of the same bone are left out
  by themselves, and equal faces share one piece of texture.
- **A box along a line:** `bone.beam(start, end, (width, height), material, axis)` for legs, horns and fingers. One number is enough for a square one, and for a cube in `bone.box`.
- One material covers a whole box, and `{"front": face, "*": skin}` gives sides their own: `"*"` is every side that is not named. Without it those stay open.
- **Skin without thickness:** a box with one size 0 and one face, such as `box((20, 0, 12), {"up": skin})`. It shows from
  both sides. Cut its outline with `mat.cut(material, shape)`.
- **Two boxes in one plane flicker** in the game. The tool lets the smaller one grow by 0.03 pixels, also between bones and inside clips, so you can put boxes on each other as they come.
- **A locator looks forward**, and what comes out of it goes that way. `bone.locator("exhaust", (0, 6, 8), looks="back")` looks another way: `"back"`, `"up"`, `"down"`, `"left"`, `"right"` or `(x, y, z)`.
- **A bone where a locator is asked** stands for the middle of its boxes, for a light the middle of what glows there, and for a seat the top: `fx.light("lamp")`, `seats="back"`.
- **Flag-driven bone visibility:** pass `visible_when="flag"` (or `"!flag"` to hide when set) to `bone(...)`, for example
  `body.bone("saddle", pivot=..., visible_when="saddled")`. Child bones inherit the condition and `model.mirror(...)` preserves it.
  Java hides matching bones via the synced `mcforall:flags` attachment; Bedrock exports a `part_visibility` render controller driven
  by entity properties (`q.property('<mod_id>:<flag>')`). `mcfa preview` writes `<entity>_<flag>.png` with each flag active.

## Materials

A material paints a face. They all take a color; `contrast` (0 to 1.5) makes the pattern of most of them calmer or rougher.

| For | Materials |
|---|---|
| the colors of a whole animal: back, belly, socks, spots | `mat.coat` |
| skin and coats | `mat.skin`, `scales`, `plates`, `fur`, `feathers`, `membrane` |
| hard parts, one feather | `horn`, `claw`, `eye`, `feather` |
| things | `wood`, `metal`, `stone`, `cloth`, `crystal`, `bark`, `leaves`, `color`; for [blocks](textures.md) also `cobble`, `soil`, `ore`, `planks`, `panel`, `veins`, and `recolor` for one of the game |
| patterns | `cells` (uneven: cobbles, a giraffe, a mosaic, lava with a crust), `bricks` (even: tiles, slates, panels with rivets); both take a list of colors or materials |
| a drawing | `picture`: rows of characters or a .png on one face: a robot's face, a sign, buttons |
| light | `ember`, and `glow(material, strength)` |
| two in one | `fade` (over a whole part, such as dark feet), `spots`, `stripes`, `blend`, `worn` (bare edges), `over` (snow, moss, mud, rust: what lies on top and hangs over the edge), `cut` (an outline) |

`P = mat.palette("#4a6b3c")` gives `P.shadow`, `P.base`, `P.light` and `P.accent` that belong together. Two or three colors and one accent are enough for most models.

They go into each other, and that gives far more than the list: here steel panels that rust from above, a face as a drawing, and a chest of lava.

```python
from mcforall import Model, mat, mod, shape

steel = mat.bricks(mat.metal("#7d8794"), 10, 9, shift=0, rivets=True, vary=0.06)
old = mat.over(mat.worn(steel), mat.stone("#8a4b22", crack=0), depth=3, amount=0.45)
face = mat.picture(old, ["XXXXXXXX",
                         "XooXXooX",
                         "XooXXooX",
                         "XXXXXXXX",
                         "X-X-X-XX"], {"o": mat.glow("#7fe8ff"), "-": "#6d7480"})
heart = mat.cells("#2c2325", 4, 0.7, mat.glow("#ff7a1a"))

robot = Model("robot")
body = robot.bone("body", pivot=(0, 8, 0))
shape.trim(body.box((12, 12, 8), old, center=(0, 14, 0)), mat.metal("#565e69"))
body.box((6, 6, 1), heart, center=(0, 14.5, -4.2))
head = body.bone("head", pivot=(0, 20, 0))
head.box((10, 7, 8), {"*": old, "north": face}, center=(0, 24.5, 0))
head.box((1, 4, 1), mat.metal(), center=(3, 30, 0)).box((2, 2, 2), mat.crystal("#ff5050", 2, glow=0.8), center=(3, 32.5, 0))
for side, x in (("right", -1), ("left", 1)):
    body.bone(f"{side}_leg", pivot=(3 * x, 8, 0)).box((4, 8, 4), mat.over(old, "#4a3524", "down", 1.5), center=(3 * x, 4, 0))
    body.bone(f"{side}_arm", pivot=(7.5 * x, 18, 0)).box((3, 10, 4), old, center=(8 * x, 14, 0))
mod.scenery("robot", robot, width=0.9, height=2)
```

Your own material is a function that gets a patch `p`: `p.u`, `p.v` (0..1, from the top-left), `p.x`, `p.y`, `p.z` (place on the model), `p.noise(seed)`,
`p.grain(seed)`, `p.cloud(size)`, `p.along(axis)` (0..1 over the box), `p.over(axis)` (0..1 over the whole part), `p.looks` (the way that this side looks: `p.looks[1]` is 1 on top and -1 below), `p.edge(n)`, and `p.rim(n)`: the edges that really stand out. It returns colors `(height, width, 3 or 4)` in
`0..255`, or `(colors_rgb, glow_rgb)` where **both** arrays have shape `(height, width, 3)` in `0..255` (use `mat.glow(...)` to apply a 2D `0..1` mask).
More in `mcfa describe Patch`.

**Light and shadow come by themselves.** While building, every model gets darker corners and joints, lighter upper edges, and a slow change from the top of each
part to its bottom. So do not paint shadow into a material. `Model("x", shade=0)` leaves it out, `shade=1.5` makes it stronger. It never makes the texture larger. What gives
light stays as bright as it is. It is worked out for the pose at rest. When something is mostly seen another way, a mouth that stays open or somebody who sits, take the light of that moment:
`m.light_from("roar", 0.5)`, or with `rest=True` the average of both. Compare `mcfa preview --plain` with the painted model: the texture should make the same shape clearer.

## Light

The glow of a material is drawn as added light, also at night. By day it keeps its own color: the tool takes the light out of the texture below it. Give a bone a light name to change its strength in a clip:

```python
from mcforall import Model, mat, mod

lamp = Model("lamp")
post = lamp.bone("post")
post.box((2, 14, 2), mat.horn("#3a3a42", "#777788"), center=(0, 7, 0))
fire = post.bone("fire", pivot=(0, 16, 0), light="flame")
fire.box((5, 5, 5), mat.ember(heat=0.7), center=(0, 16.6, 0))
lamp.clip("flicker", length=2, loop=True).light("flame", {0: 1, 0.7: 0.5, 1.2: 1.6, 2: 1})
mod.entity("lamp", lamp, width=0.4, height=1.2)
```

## Shapes

A bare box looks like a box. `shape` puts several together, on every detail level and without two sides in one plane:

| Function | Makes |
|---|---|
| `shape.loft(bone or chain, [(point, width, height), ...], material)` | a body, head, limb, bottle or leg of a table through its cross-sections; its sides run on smoothly from one to the next |
| `shape.round(bone, size, material)` | a block with slanting edges; with `axis="z"` a barrel or a wheel |
| `shape.jaws(head, [(point, width, height), ...], material, hook, teeth)` | a beak, muzzle or snout in two halves that fit on each other, the lower one on a bone of its own. `head.locator("mouth", jaws.breath)` is between them when they are open: for fire, a beam or what it spits |
| `shape.horn(bone, start, length, size, material, curl, to)` | what runs out into a point, straight or bent: a horn, tusk, claw, fang, ear, spike. `boxes=3` makes it of plain boxes, far cheaper, for spines and claws of which there are many |
| `shape.spot(bone, "left", u, v)`, `shape.spots(...)` | places on the outside of what is there, with their slope |
| `shape.row(bone, places, size, material, lean, tip)` | copies over those places: spines, rivets, buttons, planks |
| `shape.scatter(bone, count, sides)` | places strewn over a body, for `shape.row`: warts, crystals, mushrooms, tufts, flowers |
| `shape.grow(bone, start, length, thickness, material)` | something that branches: antlers, a tree, roots, coral, thorns, veins; it returns its tips |
| `shape.eyes(head, size, eye, skin)` | both eyes with a socket, a brow and lids on bones of their own; with `at=` they look out of the side that the point is on |
| `shape.mouth(head, hinge, width, length, skin, teeth=...)` | a flat jaw under a snout that is there already, the inside of the mouth, and teeth |
| `shape.digits(foot, count, length, thickness, material, claw, back=1)` | toes, fingers or claws, also those that point back |
| `shape.ring(bone, radius, (width, thickness), material, axis, spokes=6)` | the rim of a wheel, a gear with `teeth`, a portal, a hoop |
| `shape.trim(bone, material, "edges", "bands" or "frame")` | metal or wood along the box that was added last |

Eyes look for the nearest place where they lie flat, and ears or horns do not change where that is.

Work from large to small (see [modeling](modeling.md)): first the body and the head, then look with `mcfa preview --plain`, and only then the rest. What sits on something uses a spot of it,
so it neither floats nor sinks when the size below it changes.

```python
from mcforall import Model, gait, mat, mod, rig, shape

FUR, DARK, SNOUT = mat.coat("#7a5640", lambda c: mat.fur(c, 3), socks="#3a2a22"), mat.fur("#3a2a22"), mat.color("#a8776a")
TUSK = mat.horn("#d9cda8", "#fffaf0")

boar = Model("boar")
body = boar.bone("body", (0, 11, 0))
shape.loft(body, [((0, 12, -8), 8, 9), ((0, 12.4, -4), 10, 11.5), ((0, 11.4, 3), 8.6, 9), ((0, 11, 9), 6, 6)], FUR)
head = body.bone("head", (0, 12, -8))
shape.loft(head, [((0, 12.4, -8), 7, 7.6), ((0, 11.6, -12), 6, 6), ((0, 10, -17.4), 3.4, 3.2)], FUR)
shape.round(head, (3.8, 3.4, 1), SNOUT, center=(0, 9.9, -17.8), axis="z")
shape.eyes(head, (1.1, 1.1), mat.color("#15100d"), FUR, side="left", at=(3, 13, -12.4), brow=16)
mouth = shape.mouth(head, (0, 8.6, -12), 2.4, 4.6, FUR, height=1.2)
for x in (1, -1):
    shape.horn(mouth.jaw, (1.2 * x, 8, -15.8), 4, 1.1, TUSK, way=(x, 0.4, -0.3), curl=65)
    head.beam((2.6 * x, 15, -9.4), (3.8 * x, 17.4, -9), (2, 0.8), DARK, axis="y")
shape.row(body, shape.spots(body, "up", (0, 0.95), (0, -0.7), 8), [(1, 1.6, 2), (1.4, 2.4, 2.8), (0.8, 0.8, 2)], DARK, lean=45)
tail = rig.chain(body, "tail", [(0, 13, 9.4), (0, 11.6, 11.6), (0, 9, 12.4)]).dress([1, 0.7], DARK)
legs = []
for end, z in (("front", -5), ("back", 6)):
    leg = rig.leg(body, f"left_{end}", [(3.4, 9, z), (3.7, 5, z + (0.6 if end == "front" else -1)), (3.7, 1.6, z)]).dress([(3, 4), 2], FUR)
    shape.digits(leg.foot.box((2.4, 1.6, 2.4), DARK, center=(3.7, 0.8, z)), 2, 0.8, 0.9, DARK, spread=0, width=0.5)
    legs += [leg, leg.mirrored()]
walk = boar.clip("walk", length=0.7, loop=True, speed=1.1)
gait.body(walk, body, lower=0.8, bob=0.3)
gait.walk(walk, legs, lift=1.6)
mod.entity("boar", boar, width=0.8, height=0.9, speed=0.2)

WOOD, IRON, BRASS = mat.wood("#8a5c34", plank=3.5, axis="x"), mat.worn(mat.metal("#565d68")), mat.metal("#c09840")

chest = Model("strongbox")
box = chest.bone("box")
shape.trim(box.box((14, 9, 11), WOOD, center=(0, 4.5, 0)), IRON, "edges", width=1.4)
shape.row(box, [(-4, 0, -5.4), (4, 0, -5.4)], (1.4, 9, 1), IRON)
lid = chest.bone("lid", (0, 9, 5.5))
shape.round(lid, (14, 6, 11), WOOD, center=(0, 11.4, 0), axis="x")
shape.trim(lid, IRON, "bands", axis="x", at=(0.2, 0.8), width=1.6)
shape.row(lid, [shape.spot(lid, "front", 0, -0.45)], (2.6, 0.9, 3.4), BRASS)
mod.scenery("strongbox", chest, width=0.9, height=0.9)
```

`shape.grow` and `shape.scatter` make what is never the same twice, out of a few numbers. `lead` goes from an even fork (coral) to one stem with side branches (an antler), `rise` lets it
reach up or hang down, `flat` keeps it against a wall, and `seed` is another one of the same kind. What it returns are spots again, so leaves, lanterns or flames go on the tips.

```python
from mcforall import Model, mat, mod, motion, shape

BARK, LEAF, HORN = mat.bark("#5a4632"), mat.leaves("#4f7a34"), mat.horn("#6b5138", "#e0cfa8")
CAP, STEM = mat.spots(mat.skin("#b8402f"), "#f2e6d0", size=1.2), mat.color("#d9cfb6")
forks = mod.detail.pick(1, 2, 3)

elder = Model("elder")
trunk = elder.bone("trunk")
shape.loft(trunk, [((0, 0, 0), 11, 10), ((0, 5, 0), 7, 7), ((0, 14, 0), 6.4, 6), ((0, 22, 0), 7, 7)], BARK)
shape.grow(trunk, (3, 1.6, -1), 10, (3, 1), BARK, way=(1, -0.1, -0.4), forks=forks, rise=-8, both=True)        # roots
shelf = shape.scatter(trunk, 7, ("left", "front", "back"), upright=True, seed=3)
shape.row(trunk, shelf, [(2.4, 1.6, 1.2), (4, 2.6, 1.6)], CAP)
crown = trunk.bone("crown", (0, 21, 0))
tips = []
for k, way in enumerate(((1, 1, 0.2), (-0.8, 1, 0.5), (0.1, 1, -0.9))):
    tips += shape.grow(crown, (way[0] * 2, 20.5, way[2] * 2), 20, (3.4, 1.4), BARK, way=way, forks=forks, rise=8, seed=k)
shape.row(crown, tips, [(9, 6, 9), (6, 4.6, 7)], LEAF, sink=2.4)
sway = elder.clip("idle", length=6, loop=True)
sway.rotate(crown, motion.wave(6, x=1, z=1.6))
mod.scenery("elder", elder, width=0.8, height=2.4)
```

## Heads, beaks and claws

People look at a head first, and know a creature by its outline: `mcfa preview wolf --outline` draws only that, large and as it is from far. Make a skull with `shape.loft`, put the
jaws in front of it so that they begin one or two pixels inside, then the eyes, and ears or horns last. In sizes of the skull:

| | Skull | Jaws | Eyes |
|---|---|---|---|
| hunting bird | as high as long, flat on top | two thirds as long as the skull, as high as wide or higher; `hook` as large as the beak is high, `share=0.3`, `short` | on the sides near the beak, `brow=20` |
| duck, spoonbill | round and high | wide and flat, wider at the tip, `hook=0`, `share=0.4` | on the sides, small and round, no brow |
| wolf, fox, cat | wide behind, with ears far apart | half as wide as the skull; for a cat short and high, for a fox long and thin; `teeth` | in front, close to the muzzle, `brow=16` |
| lizard, crocodile | low and flat | as long as the skull or twice, a little wider at the tip, `share=0.45`, 6 to 8 `teeth` | on top of the sides, `slit=True` |
| horse, deer, cow | long and narrow, sloping down | as long as the skull, half as high at the tip, a little wider there | on the sides, high and far back, dark |

A loft is smoothest when its sections stand behind each other. Where a neck climbs out of a chest, begin a second loft in the body instead of letting one run up steeply.

A foot tells as much. A bird has `spread=70` to `90`, `back=1` and thin legs under a thick thigh: `leg.dress([4, 1.8, 1.4], [FEATHERS, SCALES])`. A paw has `spread=24` and short toes; a hoof is one
`shape.round`. Hunters have a `nail` of 2 to 2.5.

```python
from mcforall import Model, behavior as b, gait, life, mat, mod, rig, shape

WHITE, BROWN, BEAK, LEGS = mat.feathers("#e6dcc8"), mat.feathers("#6d4a30"), mat.horn("#dc9c22"), mat.scales("#dfa62c")
eagle = Model("eagle")
body = eagle.bone("body", pivot=(0, 13, 1))
shape.loft(body, [((0, 15.4, -6.4), 6, 6.4), ((0, 14.8, -3), 9, 9.6), ((0, 13.2, 3), 8, 8), ((0, 12, 9), 4, 3)], BROWN)
shape.loft(body, [((0, 15, -4), 6.6, 7), ((0, 20, -5), 5, 5.4)], BROWN)
head = body.bone("head", pivot=(0, 19, -5)).touches(body)
shape.loft(head, [((0, 21, -1.6), 5, 5.4), ((0, 21.4, -5), 6.6, 6.8), ((0, 21.2, -9), 4.6, 4.8)], WHITE)
beak = shape.jaws(head, [((0, 20.8, -8.4), 3.4, 3.8), ((0, 20.6, -11), 2.6, 3)], BEAK, hook=2.4, share=0.3, short=0.8)
beak.jaw.locator("call", beak.tip)
eyes = shape.eyes(head, (1.8, 1.5), mat.eye("#ffd040"), WHITE, side="left", at=(3, 22, -6.6), brow=20)
wing = body.bone("left_wing", pivot=(4, 17, -2))
shape.loft(wing, [((4.6, 16, -3), 1.6, 8), ((5, 14, 4), 1.6, 7), ((4.4, 12.4, 12), 1, 3)], BROWN)
wing.touches(body)
eagle.mirror(wing)
tail = body.bone("tail", pivot=(0, 12, 8)).box((5, 0.8, 8), mat.fade(BROWN, WHITE, axis="z"), center=(0, 11.6, 12), rotation=(-8, 0, 0))
leg = rig.leg(body, "left_leg", [(2.4, 10, 2), (2.8, 6.4, 0), (3, 3.4, 2.4), (3, 0.9, 1)]).dress([(4, 4.6), 1.8, 1.4], [BROWN, LEGS])
shape.digits(leg.foot, 3, 2.8, 1.3, LEGS, claw=mat.claw("#26221f"), spread=76, back=1, nail=2.2)
legs = [leg, leg.mirrored()]

idle = eagle.clip("idle", 6, loop=True)
life.breathe(idle, body, then=[head])
life.blink(idle, eyes)
gait.stand(idle, legs)
walk = eagle.clip("walk", 0.7, loop=True, speed=0.6)
gait.walk(walk, legs, lift=1.2)
call = eagle.clip("call", 1.2).rotate(beak.jaw, {0: (0, 0, 0), 0.3: (26, 0, 0), 0.8: (22, 0, 0), 1.2: (0, 0, 0)}).rotate(head, {0: (0, 0, 0), 0.3: (-18, 0, 0), 0.8: (-18, 0, 0), 1.2: (0, 0, 0)})
gait.stand(call, legs)
mod.entity("eagle", eagle, width=0.7, height=1.4, health=12, speed=0.14, look=head, behavior=[b.wander()])
```

## Skeleton parts and large creatures

`rig` makes the bones of a neck, tail, leg, arm or wing. `.dress(...)` puts tapering pieces along them with just enough overlap that no gap opens when they bend; a limb swells below every joint and runs out into the body (`muscle=0` for a straight post), or you
add your own boxes. These parts also work with the clips in [clips.md](clips.md). `model.mirror(bone)` copies a finished side to the other side with the same texture.

```python
from mcforall import Model, mat, mod, rig

SKIN, HIDE = mat.coat("#4f7a48", lambda c: mat.scales(c, 3), belly="#e0a040"), mat.color("#2c3b2b")

newt = Model("newt")
body = newt.bone("body", pivot=(0, 6, 0))
body.box((7, 5, 14), SKIN, center=(0, 6, 0))
tail = rig.chain(body, "tail", rig.curve((0, 6, 6.5), (0, 5, 14), (0, 3, 24), count=4))
tail.dress([(5, 4.4), (1.6, 1.4)], SKIN)
leg = rig.leg(body, "left_leg", [(3, 6, -4), (6, 5, -3), (6.5, 1, -5)]).dress([2.4, 2], HIDE)
leg.foot.box((3, 1, 4), HIDE, center=(6.5, 0.5, -6))
leg.mirrored()
mod.entity("newt", newt, width=0.8, height=0.6)
```

- Sizes run from the first bone to the last: `8`, `[8, 5]` or `[(9, 8), (6, 5), (2, 2)]`, with (from side to side, the other way). `bend` is how far a joint turns in clips.
- `bone.joint(size, material)` is a rounded block around a pivot: a knee, an elbow, a shoulder. `leg.dress` and `arm.dress` make them by themselves.
- `rig.wing` is a wing of skin between fingers, for dragons, bats and demons; its fingers run out into points, `ragged=0.4` tears its edge, and `mat.cut` makes holes in the skin. Something mighty has wings that are from tip to tip longer than itself, and holds them a little open at rest (`wings.fold(idle, both, amount=0.8)`), so that their skin shows; `rig.feathered` one of feathers: see below. `wings.beat`, `wings.fold` and `wings.pose` move both.
- `rig.arm(chest, "left_arm", [shoulder, elbow, wrist], fingers=[...])` has a `.hand`, and `.fingers` that are chains.
- A long body bends when it is a chain itself, with the legs on its first and last bone: see the hound in [clips.md](clips.md).

A wing with feathers has a bone for every feather, so it opens and closes like a fan. How long the parts are makes the bird: long and narrow for a gull, short and broad for an owl.
`mat.feather` is one feather that fills a flat box, also for a tail, a crest or a hat.

```python
import math

from mcforall import Model, behavior as b, chains, gait, life, mat, mod, rig, shape, wings

PLUME, LONG, SHORT = mat.feathers("#8a5a34", 3), mat.feather("#4a2f1e", "#20130c"), mat.feather("#a87446", "#e0bd8a")
FUR, GOLD = mat.fur("#b98a55"), mat.skin("#e0a83a")
m = Model("gryphon")
body = m.bone("body", pivot=(0, 15, 0))
shape.loft(body, [((0, 17, -10), 8, 9), ((0, 16, -5), 11, 12), ((0, 15, 4), 8, 9), ((0, 15, 11), 7, 8)], mat.fade(PLUME, FUR, axis="z", start=0.35, end=0.55))
head = body.bone("head", pivot=(0, 21, -10))
head.beam((0, 17, -9), (0, 25, -14), (6, 7), PLUME)
shape.loft(head, [((0, 26.6, -10.4), 6, 6), ((0, 27.4, -14), 7.4, 7.6), ((0, 27, -18.6), 4.8, 5)], PLUME)
beak = shape.jaws(head, [((0, 26.6, -18), 3.8, 4), ((0, 26.4, -21), 2.8, 3.2)], mat.horn("#e8b030", "#fbe08a", axis="z", up=False), hook=2.4, short=0.8, share=0.3)
shape.eyes(head, (1.9, 1.6), mat.eye("#f0b020"), PLUME, side="left", at=(3.4, 28.4, -15.6), brow=18)
tail = rig.chain(body, "tail", rig.curve((0, 17, 14), (0, 14, 20), (0, 17, 28), count=4)).dress([2.4, 1.4], FUR)
shape.round(tail[-1], (4, 4, 6), PLUME, center=(0, 17, 29))

left = rig.feathered(body, "left_wing", (5, 21, -6), 12, 13, 30, PLUME, LONG, SHORT)
both = [left, left.mirrored()]
front = rig.leg(body, "left_front", [(3.5, 13, -7), (3.8, 7.5, -5.5), (3.8, 1, -8)]).dress([4, 2.2], [PLUME, GOLD])
shape.digits(front.foot, 3, 3, 1.5, GOLD, claw=mat.claw(), spread=70, back=1, nail=2)
front.bones[0].touches(body)                       # in the air it goes up into the feathers of the belly
back = rig.leg(body, "left_back", [(3, 13, 9), (3.4, 8, 6.5), (3.4, 5, 11), (3.4, 1, 9.5)]).dress([5, 3, 2.4], FUR)
back.foot.box((3.4, 2, 4.4), FUR, center=(3.4, 1, 8.8))
legs = [front, front.mirrored(), back, back.mirrored()]

idle = m.clip("idle", 6, loop=True)
life.breathe(idle, body, then=[head])
chains.wave(idle, tail, yaw=6)
wings.fold(idle, both)
gait.stand(idle, legs)
fly = m.clip("fly", 1.2, loop=True)
wings.beat(fly, both, body=body)
gait.fly(fly, legs)
chains.wave(fly, tail, pitch=5)
glide = m.clip("glide", 4, loop=True)              # wings still: on its way down, and now and then in between
wings.pose(glide, both, lift=lambda t: 9 + 2 * math.sin(math.tau * t / 4), bend=lambda t: (-5, -5, -4))
gait.fly(glide, legs, trail=1, swing=6)
chains.wave(glide, tail, pitch=3)
mod.entity("gryphon", m, width=1.2, height=1.8, health=60, behavior=[b.wander(fly=0.5), b.fly()], moves={"hover": "fly"})
```

A texture stays small through `density` (texels per pixel, per model or per bone), mirrored parts and
`box(..., share="name")` for equal boxes. `mcfa check` warns when a texture or the number of boxes is too large for phones.
Creatures over four blocks long may use twice the numbers below.

## Detail levels

Skeleton, bone names, clips and hitboxes must be the same on every level; only boxes and textures differ.

| Level | Boxes, guideline | Texels per pixel |
|---|---|---|
| `lite` | 60 | 1 |
| `standard` | 240 | 2 |
| `epic` | 600 | 4 |

The sides of a loft, a horn or a dressed limb are skin: boxes of which only the outside is there. Four of those count as one box.
Try another level with `mcfa preview --detail epic`. The project's own level is in `mcfa.toml`.

## Looking at a model

`mcfa preview` draws every side and a contact sheet per clip. Options combine, and with one of them only the sides are drawn, unless you add `--clip`:

```
mcfa preview wolf --close head --close tail     # these bones and what is below them; what is in front of them is left out
mcfa preview wolf --view 180 0 --plain          # one direction (180 0 is its front, 90 0 its left side), in grey: only shape and light
mcfa preview wolf --outline                     # only its shadow, large and small: can you tell what it is?
mcfa preview wolf --bones                       # pivots, lines and names on top
mcfa preview wolf --flag angry                  # with what shows only with that flag
mcfa preview wolf --variant snowy               # how a variant looks, also with --clip and all others
mcfa preview wolf --clip bite --look 60 -20     # with the head turned as far as `look` allows
mcfa review wolf                                # shape and surface from two corners, every part up close, and numbers
mcfa preview wolf --overlap                     # red where parts go through each other; with --clip that clip
```

`mcfa check` reports parts that go through each other in a clip and do not at rest, at the worst moment, with how deep and over how many square pixels; also with
the head turned as far as `look` allows, in every clip that leaves it free, and with thin plates that cross. It says how much of the turn stays free. A bend at a joint does not count, nor does a box with an open face (a bowl)
or physics that falls apart. It also says when a head or a leg hangs loose from the body. What is meant to be so: `sword.touches("sheath")`, which goes for everything that hangs on that bone too; or in one clip `clip.on_purpose("overlap", "sword")`.

`mcfa review` tells what deserves a look and never fails: boxes used and the budget, boxes per part, the largest faces with next to nothing on them, and
boxes that touch nothing, and parts that lie in each other before anything moves. A part is a limb of the body, or what hangs on a limb with a name of its own and three boxes or more, such as a head.
