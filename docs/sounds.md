# Sounds

A sound is made from parts, as a model is made from boxes. Every part is a few numbers, so an idea is a line of text and there is nothing to record or to download.

```python
from mcforall import Model, behavior as b, gait, life, mat, mod, rig, shape, sound

mod.sound("clank", *[sound.step("metal", 0.5, seed=s) + sound.grains(0.1, 60, 2500, 6000, 0.004, seed=s).volume(0.3) for s in (1, 2, 3)])
mod.sound("whirr", (sound.tone([(0, 90), (0.5, 120), (1, 90)], 1.6, "buzz").volume(0.5) + sound.hit("bone", 0.5).repeat(16, 0.1, 0.05)).fade(0.3, 0.5), volume=0.5)
mod.sound("alarm", sound.tune("e5 c5 e5 c5", 0.12, "reed").rough(0.3), distance=40, subtitle={"en_us": "Robot sounds the alarm", "nl_nl": "Robot slaat alarm"})
mod.sound("break", sound.hit("metal", 2, 0.9, ring=0.3) + sound.hit("glass", 0.7, 1).after(0.05).volume(0.7) + sound.grains(0.9, [(0, 60), (1, 4)], 2000, 7000, 0.03, "ring").volume(0.4))

tin, dark = mat.metal("#9aa3a8"), mat.metal("#4c5257")
r = Model("tinker")
body = r.bone("body", pivot=(0, 8, 0))
shape.round(body, (9, 8, 8), tin, center=(0, 12, 0))
head = body.bone("head", pivot=(0, 15.6, 0))
shape.round(head, (7, 6, 6), tin, center=(0, 18.6, 0))
eyes = shape.eyes(head, (2, 2), mat.eye("#ffcf5a", slit=False), dark)
leg = rig.leg(body, "left_leg", [(2.5, 8, 0), (2.5, 1, 0)]).dress(2, dark)
leg.foot.box((3, 1.5, 5), dark, center=(2.5, 0.75, -0.8))
legs = [leg, leg.mirrored()]
gait.walk(r.clip("walk", 0.7, loop=True, speed=1), legs, lift=1.5, step="clank")
life.idle(r.clip("idle", 4, loop=True), body, legs, neck=head, eyes=eyes)

mod.entity("tinker", r, width=0.7, height=1.4, health=16, look=[head],
           voice=b.voice(ambient="whirr", hurt=sound.hit("metal", 1.5, 0.7), death="break", step=False),
           behavior=[b.wander(), b.on("target", sound="alarm")])
```

## Parts

| Part | Makes |
|---|---|
| `sound.voice(length, pitch, mouth, rough, breath, size, trill)` | a throat: howl, growl, squeak, chirp, bleat, purr, hiss. The melody of `pitch` is what people recognize |
| `sound.hit(material, size, hard, ring)` | something struck: wood, stone, metal, glass, crystal, bone, drum, earth |
| `sound.noise(length, low, high, loud, gusts, sharp)` | air, water, friction: wind, a hiss, a jet, the sea |
| `sound.grains(length, rate, low, high, size, kind)` | many small ones: crackling, gravel, rain, a rattle, bubbles, coins |
| `sound.tone(pitch, length, kind, vibrato)` | a note: bell, chime, string, flute, horn, reed, buzz, pure |
| `sound.tune("c5 e5 g5")`, `sound.step("gravel", size)`, `sound.whoosh(length, size)` | a row of notes, a foot, something that passes |
| `sound.roar`, `wing_beat`, `fire`, `explosion`, `snap`, `thud` | ready at once, with a size |

Anything that can change during the sound is a number or a list of keys from 0 to 1: `pitch=[(0, 230), (0.2, 480), (1, 260)]`. `seed` gives another one of the same kind.

## Change and mix

- `a + b` is both at once, `a + b.after(0.2)` one after the other, and `b.volume(0.3)` is how loud it is in the mix.
- `pitch(0.5)` an octave lower and twice as long, `only(low, high)` keeps some of the tones, `rough(0.5)` overdriven, `echo(0.4, 2.5)` a cave, `shake(8)` a flutter.
- `repeat(6, 0.12)` again and again with small differences, `reverse()`, `cut(0.1, 0.5)`, `fade(0.2, 0.4)`, `looped()` for something that goes on.
- `sound.from_file("sounds/howl.ogg")` can do all of this too. One channel, or the game hears it everywhere at the same loudness.

What goes into a mod is always made as loud as every other sound. Make something quiet with `volume=` of `mod.sound`, or where you play it.

Give two or three variants of what is heard often, with other seeds: `mod.sound("step", *[sound.step("snow", seed=s) for s in (1, 2, 3)])`.

## Where they go

- In a clip at a moment: `clip.sound("alarm", at=0.3, pitch=1.2)`. When a foot lands: `gait.walk(..., step="clank")`. The voice of a creature: `b.voice(...)`.
- With something that happens: `b.on("used", sound="alarm")`. In an effect: `fx.explosion(3, sound="break")`.
- Everywhere a name fits, the sound itself fits too: `clip.sound(sound.roar(), at=0.3)`, `b.on("used", sound=sound.hit("metal", 4))`. `mod.sound` is for a distance, a volume or a subtitle.
- Sounds of the game work everywhere by name, without adding them: `"entity.wolf.growl"`.
- Players on Java who turned subtitles on read the `subtitle`, or the name.

## Look at what you made

`mcfa preview --sound alarm` draws how loud it is over time, and below that its tones from low to high. It also writes files to listen to. Look for:

- **One thick band at the bottom**: a dull thump that small speakers do not play. Add something above 300 Hz.
- **Everything equally bright**: noise without a character. Narrow it, or add one clear tone.
- **A straight line**: a machine. A living throat moves: give `pitch` three keys or more.
- **A long tail**: `hit("metal", 5)` rings for seconds. Give `ring=0.3`, or `cut` it.

`mcfa check` measures every sound as it is shipped: peak, and the loudness (RMS) of its loudest 0.4 seconds. Making sounds needs `ffmpeg`.
