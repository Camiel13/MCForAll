# Music

`mod.music(name, ...)` gives a place, a time of day, a moment or a fight its own music. While it plays, the music of the game is still.

```python
from mcforall import Model, behavior as b, gait, item, mat, mod, rig, rule, shape, sound

DRUM, RATTLE = sound.hit("drum", 1.4, 0.4), sound.grains(0.12, 200, 4000, 9000, 0.004)

mod.music("fight", sound.song(0.16, ("buzz", "a2 a2 - a2 c3 - a2 g2 a2 a2 - a2 e3 - d3 c3", 0.5), (DRUM, "x - - x - - x -", 1.0), (RATTLE, "- - x -", 0.4),
                              ("horn", "a3:6 c4:2 e4:8 d4:6 c4:2 g3:8", 0.7)), fade=1)

mod.music("night", sound.song(0.5, ("string", "a2:4 f2:4 c3:4 g2:4", 0.7), ("chime", "e5 - c5 - a4:2 - - g4 - c5 - d5:2 - -", 0.4), echo=0.6), time="night", dimension="overworld", volume=0.35, fade=4)

mod.music("village", sound.song(0.22, ("string", "c4 e4 g4 e4 a3 c4 e4 c4 f3 a3 c4 a3 g3 b3 d4 b3", 0.6), ("flute", "g5:3 e5 c5:4 a4:3 c5 d5:4", 0.5)),
          sound.song(0.22, ("string", "a3 c4 e4 c4 f3 a3 c4 a3 c4 e4 g4 e4 g3 b3 d4 b3", 0.6), ("flute", "e5:3 d5 c5:4 e5:3 g5 d5:4", 0.5)),
          title={"en_us": "Market day", "nl_nl": "Marktdag"}, structure="#village", pause=20)

mod.music("still", dimension="the_end")

RECORD = item.draw("..kkkk..", ".kkkkkk.", "kkkrrkkk", "kkrwwrkk", "kkrwwrkk", "kkkrrkkk", ".kkkkkk.", "..kkkk..", k="#23252b", r="#d8743a", w="#f4e3c0")
mod.item("disc_village", RECORD, title="Music Disc", disc="village")

clay = mat.stone("#8a6a50")
g = Model("golem")
body = g.bone("body", (0, 10, 0))
shape.round(body, (12, 12, 9), clay, center=(0, 16, 0))
leg = rig.leg(body, "left_leg", [(3, 10, 0), (3, 1, 0)]).dress(4, clay)
gait.walk(g.clip("walk", 0.9, loop=True, speed=1), [leg, leg.mirrored()], lift=2)
g.clip("hit", 0.8).rotate("body", {0: (0, 0, 0), 0.3: (-15, 0, 0), 0.45: (25, 0, 0), 0.8: (0, 0, 0)}, ease="smooth").mark("hit", at=0.42)
mod.entity("golem", g, width=0.9, height=1.5, health=40, behavior=[b.wander(), b.hunt("always"), b.melee("hit", 3), b.boss("red"), b.music("fight", within=30)])
```

## Make it

`sound.song(every, ...)` is music of as many voices as you like. `every` is how long one step takes, and each voice is `(what plays, its notes, how loud)`.

- **What plays** is a kind of [`sound.tone`](sounds.md): `"string"`, `"bell"` and `"chime"` ring out, `"flute"`, `"horn"`, `"reed"`, `"buzz"` and `"pure"` go on. Or any sound: `(sound.hit("drum"), "x - - x")`, and with notes in place of `x` it is played higher or lower.
- **Notes** are `c4`, `f#3` or `eb5`. `c5:4` takes four steps, `-` is a rest, `-:4` a long one, and `c4+e4+g4` a chord.
- A short voice begins again until the longest is done: write the drums once. The end goes over into the start without a seam. `loop=False` is for a piece that ends.
- What works: a low voice with long notes, a middle one that keeps moving, a melody with rests in it, and only then drums. Use one key: the white notes, for example.

`sound.from_file("music/theme.ogg")` is music of your own, also with two channels. Use only what you may share. `mcfa preview --sound <name>` draws a piece and writes it as a file to listen to.

## When it plays

- **A place**: `dimension=`, `biome=`, `structure=` and `area=`, as in [`rule.on`](rules.md). **A time**: `time="night"`. **A moment**: `when="score.playing==1"`. With more than one, all have to fit. `always=True` is everywhere.
- Of all that fits, the first in your content files plays. Put `always=True` last.
- **A fight**: `behavior.music("fight", within=30)` plays for everybody near a creature that has an enemy, above the music of the place, and for a few seconds after. With `fight=False` it plays as long as the creature is there.
- **A disc**: `mod.item(..., disc="village")` is a record for a jukebox. While a jukebox plays within 64 blocks, music of a place is still.
- **By hand**: `/mcfa music my_mod:fight` plays it above everything until `/mcfa music stop`. A rule or a button does it with `run="mcfa music my_mod:fight @s"`.

More tracks play one after another, and `pause=` leaves silence between them. Music without a track is silence, also of the music of the game. `fade=` is how many seconds it takes to come up and to go over into other music.

On Java it follows the slider for music, and a disc the one for jukeboxes. **Bedrock players**, and Java players without the mod, hear the same music at the same moments, but it starts and stops at once instead of fading.
