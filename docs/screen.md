# The camera and the screen

An effect can also take the camera, cover the view, hide the hotbar or hold a player still. It is part of an effect like particles are: add it with `+`, let it come
later with `.after()`, and start it from a clip, an item, a behavior, a command or your own Java. Java and Bedrock players get the same, at the same moment.

```python
from mcforall import Model, behavior as b, fx, item, mat, mod, sound

mod.fog("spores", "#7a8f4a", end=9, blend=0.8)
mod.sound("rise", sound.roar(2.4, seed=3), distance=48)

# The boss wakes up: behind black to its face, a slow turn around it, its name, and back
mod.effect("awakening",
           fx.scene(fx.shot((6, 1.2, 1), (0, 1.4, 0), seconds=0, hold=1.2), fx.circling(5, 2.2, turn=160, seconds=4, begin=20, into=0.8), back=1)
           + fx.title("The Old Cap", "it was only sleeping", color="#d8f08a").after(2) + fx.shake(0.8, 1.2, 32).after(0.9))
mod.effect("gas", fx.burst("cloud", "#9fb85a", 24, size=0.9, speed=3) + fx.haze("spores", 6, radius=8) + fx.sense("nausea", 6, radius=8))

cap = Model("old_cap")
stem = cap.bone("stem", pivot=(0, 0, 0))
stem.box((8, 14, 8), mat.color("#d9ceb0"), center=(0, 7, 0))
hat = stem.bone("hat", pivot=(0, 14, 0))
hat.box((18, 7, 18), mat.color("#7f3b2a"), center=(0, 17, 0))
hat.locator("crown", (0, 21, 0))
cap.clip("idle", 3, loop=True).scale(hat, {0: (1, 1, 1), 1.5: (1.04, 0.95, 1.04), 3: (1, 1, 1)}, ease="smooth")
cap.clip("wake", 7.4).rotate(stem, {0: (25, 0, 0), 1: (25, 0, 0), 2: (-8, 0, 0), 3: (0, 0, 0)}, ease="smooth").sound("rise", at=1) \
    .effect("awakening", "crown", start=0, end=7.4)
mod.entity("old_cap", cap, width=1, height=1.4, behavior=[b.on("used", clip="wake", cooldown=10), b.on("hurt", effect="gas", cooldown=8)])

# A leap that you see from behind, and a stone that takes you somewhere else for a moment
mod.item("spring_boots", item.draw("B...B.", "B...B.", "BB..BB", "BBB.BBB", "SSS.SSS", B="#5a7a9a", S="#d8e4ee"),
         does=[item.on("used", push=8, lift=11, effect=fx.burst("leaf", "#dff2ff", 14) + fx.view("behind", 1.6), cooldown=3)])
mod.item("dream_stone", item.draw(".PP.", "PLPP", "PPPP", ".PP.", P="#8a6ad0", L="#e8dcff"),
         does=[item.on("used", effect=fx.fade("#1a0f2e", 0.6, 0.8, 1.2, radius=0) + fx.sense("night_vision", 12).after(0.7) + fx.toast("You dream", "It is lighter here"), cooldown=15)])
```

| Effect | Is |
|---|---|
| `fx.shake(strength, seconds, radius, way)` | the camera shakes: a step, a blow, an engine. `way`: `turn`, `move` or `both` |
| `fx.flash(...)`, `fx.Flash(color, strength, seconds, radius)` | the view lights up for a moment |
| `fx.fade(color, into, hold, out)` | the whole view goes to one color and comes back |
| `fx.camera(*shots, back, around, follow)` | the camera leaves the player and goes along places |
| `fx.scene(*shots, back, black)` | [a scene](#a-scene): the camera with all that belongs to it |
| `fx.safe(seconds, radius)` | nothing hurts them for so long |
| `fx.view(of, seconds)` | from `behind`, from the `front` or through their own `eyes` |
| `fx.lock(seconds, look, walk)` | they cannot look around, or walk |
| `fx.hide(*parts, seconds)` | parts of the HUD go away; without names all |
| `fx.haze(fog, seconds)` | a fog of `mod.fog` before their eyes, wherever they go |
| `fx.sense(what, seconds)` | `darkness`, `blindness`, `nausea`, `night_vision` or `frost`, as the game itself does them |
| `fx.title(text, under, bar, color)`, `fx.toast(title, text)` | words in the middle, above the hotbar, or in a small message at the top |

Words are a text, or one per language: `fx.title({"en_us": "The Hollow King", "nl_nl": "De Holle Koning"}, bar={"en_us": "Run!", "nl_nl": "Ren!"})`. Who plays in another language reads the English one.

## For whom

`radius` says for whom, in blocks around the effect. With `radius=0` it is only for the player whom it is about: who uses the item, who rides the creature. That is the default of
`view`, `lock`, `hide`, `sense` and `toast`; the others reach everybody near. From Java, `Mcfa.effect(...).only(player)` chooses exactly who.

## The camera

- **A place** is `fx.shot(at, look, seconds, ease, hold)`. `at` and `look` are (ahead, up, right) in blocks from the effect: `(-5, 2, 0)` stands behind it, `(4, 1, 0)` looks it in the
  face. `seconds=0` cuts, anything else moves there.
- **Around something**: `fx.circling(radius, height, turn, seconds, begin)` between the shots, or as the only one.
- **Around the player**: `fx.camera(..., around="viewer")` measures from each player, so each sees their own body.
- **Along with it**: `follow=True` when the thing or the player moves. On Bedrock such a camera gets a new place ten times per second.
- **Ease** is `linear`, `smooth`, `spring`, or `in_`, `out_` or `in_out_` with `sine`, `quad`, `cubic`, `quart`, `quint`, `expo`, `circ`, `back`, `elastic` or `bounce`: the
  curves of Bedrock, and the same on Java.
- What is ahead? Where the effect goes; for one that goes up, such as a blast, where the creature or player behind it looks.
- A wall in between brings the camera closer.
- A camera alone leaves the player walking and in danger: that is for a short look at something. For more, make a scene.
- **Look at it first**: `mcfa preview --effect awakening` draws a storyboard, `camera_awakening.png`: what the player sees at every shot and on the way there, with the creature whose clip
  plays it, the particles, the fades and the words. There are no walls in it.
- Sounds and effects reach a player where their camera is, and also where they stand themselves.

## A scene

`fx.scene(*shots)` takes the same shots as `fx.camera`, and does the rest: they cannot look or walk, the HUD is gone and nothing can hurt them until they have their own eyes back. Every cut
(a shot with `seconds=0`) goes behind a moment of black, so nobody sees the world jump or load. A cut needs a shot before it that stays longer than that: `hold=1`. `black=0` cuts without it.

- `hud=True` leaves the HUD. `radius`, `around` and `follow` are those of the camera.
- What you add lies over it: `fx.scene(...) + fx.title("The Old Cap").after(2)`.
- Who joins in the middle comes in at the right moment, and who leaves gets everything back.
- A new scene takes over from one that still goes on, also with other players around: the camera goes on from where it was, what the old one held is let go, and what it still wanted to do does not come any more. So for something
  that takes nobody knows how long, let the last shot of the first scene wait with a long `hold=30`, and begin the second one at the moment that it is ready. A new `fx.fade` takes the place of an old one in the same way.
- Its time is that of the server. When that is busy, such as while a large structure is put down, the picture waits for it, so the camera, the creatures, the blocks and the words stay together.
- `back=1` flies in a straight line to the eyes of the player, also through a hill. From far away, or from below, `back=0` is better.
- To stop it early: `/mcfa release <players>`, or `Mcfa.release(player)` from [Java](integrate.md). That gives camera, controls, HUD and view back at once.
- `fx.safe` alone is for a moment in which somebody cannot defend themselves. Falling out of the world and `/kill` still work.

Everything is given back by itself: at the end, when the player dies, and in another world. Whoever had the camera behind them keeps that afterwards.

## What each player gets

| | Java with the mod | Bedrock through Geyser | Java without the mod |
|---|---|---|---|
| Shake, fade, camera, view, lock, hide | the client does it | Geyser's camera API | nothing |
| Safe | the server does it | the same | the same |
| Flash | over the view; not for who hides lightning flashes | the same strength and time, as a sheet of light before the eyes | nothing |
| Fog | fades in | comes in twelve steps | nothing |
| Senses, titles | the game itself | the same | the same |
| Toast | a message at the top | the same | above the hotbar |

- `fx.hide("tips", "paper_doll", "touch")` are things that only Bedrock has. Nobody can walk on a touch screen without `touch`, so it only goes when you name it.
- The words of a title have one color; Bedrock takes the nearest of its sixteen.
- `fx.sense("frost")` also makes slow, as in powder snow, and `blindness` stops sprinting.
- Shake becomes weaker with the player's own setting "damage tilt" on Java, and "camera shake" on Bedrock. Bedrock adds up all that shakes somebody, so there many blows at once shake no harder than one of strength 3.5.
