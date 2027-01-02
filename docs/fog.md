# Fog and mist

Two building blocks that belong together. A **fog zone** changes the air itself for whoever is inside: the color of the distance and how far you see.
**Mist** is soft particles that you also see from outside.

```python
from mcforall import Model, fx, mat, mod

mod.fog("swamp", color="#5c6b58", start=1, end=22, blend=2.5, mist=fx.mist("#9fb09a", density=0.8))
mod.effect("vapor", fx.steam(1.5, density=0.5))

kettle = Model("kettle")
pot = kettle.bone("pot", pivot=(0, 0, 0))
pot.box((10, 8, 10), mat.color("#3c4043"), center=(0, 4, 0))
rim = pot.bone("rim", pivot=(0, 8, 0), rotation=(-90, 0, 0))      # a locator looks along the front of its bone: this one looks up
rim.locator("steam", (0, 8, 0))
mod.entity("kettle", kettle, width=0.7, height=0.55, effects=[fx.loop("vapor", "steam"), fx.fog_around("swamp", radius=10)])
```

- **In a place**: `/mcfa fog place pond my_mod:swamp -20 60 -20 20 72 20` makes the zone `pond` between two corners. It is saved with the world.
  `/mcfa fog list` and `/mcfa fog remove pond`.
- **Around a creature**: `fx.fog_around(fog, radius, when)`. It goes along, and goes away with the creature.
- `start` and `end` are blocks from the eye: where the fog begins, and where you see nothing else. `end=20` is thick, `end=60` a haze.
  `blend`: seconds to change when you walk in or out.
- An `end` further away than the fog of the game clears the air: `mod.fog("clear", "#1c1030", start=40, end=300)` lets you look far in the Nether or the End, as far as the world is loaded. Java only.
- By day the color is as you give it, and at night darker, as the sky is. The Nether and the End have no night.
- `mist=` lets an effect drift over the floor of the zone, only close to players: `fx.mist(color, area, height, density)`.
- Mist fades out before the ground and walls. If you still see a line, make the clouds larger or raise `soft` (see [effects](effects.md)).
- `fx.smoke_bank()` hangs in the air, `fx.steam(length)` is a jet out of a vent. Let a creature carry them with `fx.loop(effect, locator, when)`,
  play them once with `/mcfa effect`, or let them stay in a place with `/mcfa ambient place`.

## What each player gets

| | Java with the mod | Bedrock through Geyser |
|---|---|---|
| Zone | color, distance and sky change smoothly | fog definitions of the pack, in twelve steps from thin to full |
| Mist | particles | the same particles, from the pack |

Java players without the mod see neither.

The sky of the End has a grain. On Java a fog covers it, and during the fight with the dragon that game draws no sky at all. On Bedrock a fog only gives it another color. `mod.end_sky()` makes it smooth there, and `mod.end_sky(0.3)` leaves
a little of the grain. That is for all of the End and always, also when there is no fog: a pack cannot change while somebody plays.

Fog depends on distance only: there are no shafts of light, and no zone that hangs lower than your eyes. For fog over the ground, use mist.
