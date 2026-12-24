# MCForAll

Write a Minecraft mod in Python. MCForAll turns it into a Fabric mod for Java players and a resource pack for Bedrock players who join
through [Geyser](https://geysermc.org). There is no Java to write, and textures, animations and sounds are made in code too.

```python
from mcforall import Model, mat, mod

box = Model("box")
body = box.bone("body", pivot=(0, 0, 0))
body.box((10, 10, 10), mat.color("#c9983f", grain=0.1), center=(0, 5, 0))
box.clip("idle", length=2, loop=True).rotate("body", {0: (0, 0, -6), 1: (0, 0, 6), 2: (0, 0, -6)})

mod.entity("box", box, width=0.7, height=0.7, health=10)
```

## What it does

- **Creatures and scenery**: models with bones, hitboxes per body part, seats, parts that glow. Rounded bodies, eyes, mouths, claws, wheels,
  branches and materials such as fur, wood and metal take one line each, with light and shadow in the texture.
- **Animation**: keyframes, poses or formulas, walk cycles without sliding feet, crawling, hopping and rolling, breathing and blinking, wings of skin
  or feathers, tails, arms and chains.
- **Behavior**: hunting, attacks that you put together from leaps, beams, blows and effects, collisions that hurt more when they are faster, throwing, flying, swimming, taming, riding, and "when this
  happens, do that".
- **Items**: with a picture that is drawn or photographed from a model, recipes, food, and what they do when they are used, aimed, or held down: wands, bows, shields and beams. Status effects of your own, with drinks, bottles to throw and arrows that give them. Enchantments of your own.
- **Blocks**: ore, building blocks, lamps, crops, chests and machines that turn one thing into another. Doors, altars and tall plants of several blocks; fences, pipes, tables and stairs that go with their neighbors. Bedrock players see them too.
- **What glows**: lanterns, embers, eyes and ore that are as bright at night as by day, with real light on the blocks around them.
- **Rules, tasks and small games**: what happens when a player joins, kills, gets, breaks or enters something, when night falls, or when a number is reached. With a list and bars on the screen, teams, a countdown, a winner, and advancements of your own.
- **Structures**: ruins, camps, dungeons of rooms and villages, which the game puts together in new land by itself.
- **A place in the world**: voices, drops, biomes where creatures and scenery appear by themselves, boss bars, and an item with a picture for each of them.
- **Effects**: explosions with rubble, lightning, rays, fire, magic, weather and water, light and fog. Put your own together from particles that film, bounce, trail and burst.
  Burnt spots, rings and signs lie on the blocks, over steps and against walls.
- **Music**: written as notes in a few lines, or a file of your own. For a place, the night, a boss or a disc, and it fades from one into the other.
- **Screens of your own**: a machine with fuel and an arrow that fills, a shop with buttons, a bag. Bedrock players tap the same buttons.
- **The screen**: scenes with a moving camera, third person, fades, flashes, titles and locked controls. One call does the same on Java and on Bedrock, and `mcfa preview` draws the storyboard.
- **Sounds**: made from parts, so no files are needed, and heard from near and far.
- **Things**: a lamp, a chair or a crate is no creature. It does not turn red, cry out or walk about, and only breaks when you say so.
- **Physics**: things that fall, tumble, stack, float, swing from a chain and roll over who stands in their way; blows, whirlwinds and black holes that move everything near them.
- **Inside your own mod**: `mcfa link` puts what you made into any Fabric mod that uses Gradle, still as one jar. Its Java then says
  `Mcfa.effect(EventFx.Effect.KILL).by(killer).play(victim)`.
- **Checking**: `mcfa look` explains all mistakes at once, also misspelled items, creatures, sounds and commands of the game, draws what you changed without starting the game, and says what deserves another look: bare parts, stiff
  clips, a fight that is over in a second, an item that nobody can get.
- **A test lab**: a local server and a hidden client that you control from the command line, for photos, films and automatic tests.

## Versions

| Minecraft | Java | Players |
|---|---|---|
| 26.4.1 | 25 | Java and Bedrock |
| 26.4 | 25 | Java and Bedrock |
| 26.3 | 25 | Java and Bedrock |
| 26.2 | 25 | Java and Bedrock |
| 26.1.2 | 25 | Java and Bedrock |
| 26.1.1 | 25 | Java and Bedrock |
| 26.1 | 25 | Java and Bedrock |
| 1.21.11 | 21 | Java |
| 1.21.10 | 21 | Java |
| 1.21.8 | 21 | Java |
| 1.21.5 | 21 | Java |
| 1.21.4 | 21 | Java |
| 1.21.3 | 21 | Java |
| 1.21.1 | 21 | Java |

A mod is made for 26.2 unless its `mcfa.toml` says otherwise. One project can be built for several versions at once:

```toml
minecraft = ["26.2", "1.21.1"]
```

## Installing

You need Python 3.12 or newer and Java 25. Clone or download this repository, and run this in its folder:

```
python3 -m venv .venv
.venv/bin/pip install -e .
source .venv/bin/activate
```

The first `mcfa build` for a version of Minecraft also builds the runtime, the Java mod that travels inside yours. That downloads the game and takes a few minutes, once.

## Your first mod

```
mcfa new my_mod && cd my_mod      # starts with a small walking lantern
mcfa look                         # mistakes, advice and pictures of what you changed; again after every change
mcfa build                        # the finished files in dist/
```

Everything is in `content/*.py`. `mcfa list` shows the names of all functions, `mcfa list <subject or word>` what they do, and `mcfa describe <name>` explains one.

## Documentation

`mcfa docs` shows these pages on the command line too: `mcfa docs world talking` only the part of one that is about talking, `mcfa docs saddle` whatever is about saddles. The examples in them are complete, and work as they are.

- **Start**: [projects](docs/projects.md), [from an idea to a whole mod](docs/whole_mod.md), [making a beautiful model](docs/modeling.md), [installing on a server](docs/install.md), [versions](docs/versions.md), [limits](docs/limits.md)
- **Look and movement**: [models and materials](docs/models.md), [models from Blockbench](docs/blockbench.md), [animation clips](docs/clips.md), [effects](docs/effects.md), [the camera and the screen](docs/screen.md),
  [light](docs/light.md), [fog](docs/fog.md), [sounds](docs/sounds.md), [physics](docs/physics.md)
- **What it does**: [behavior](docs/behavior.md), [living in the world](docs/world.md), [riding](docs/riding.md), [items](docs/items.md), [blocks](docs/blocks.md), [structures](docs/structures.md), [rules for a whole mod](docs/rules.md), [status effects and drinks](docs/status.md), [enchantments](docs/enchantments.md), [screens](docs/menus.md), [music](docs/music.md), [advancements](docs/advancements.md), [commands](docs/commands.md)
- **For developers of mods**: [inside your own mod](docs/integrate.md), [the test lab](docs/lab.md), [files for viewers](docs/formats.md)

| Who | Installs |
|---|---|
| Server | [Fabric Loader](https://fabricmc.net/use/server/) and the `-server.jar` |
| Java player | [Fabric Loader](https://fabricmc.net/use/installer/) and the `-client.jar` |
| Bedrock player | nothing |

Everything else is inside these files: Fabric API, and in the server file from Minecraft 26.1 also Geyser, Floodgate and what they need. That
makes the server file about 60 MB. A newer Geyser in the mods folder wins from the one inside, so a server can update it by itself.
`mcfa build --no-bundle`, or `bundle = false` in `mcfa.toml`, leaves the other mods out.

### Bedrock players

They join on UDP port 19132, which must be open, from Minecraft 26.1: older versions of Geyser cannot show new creatures. Geyser is made for
26.3. On other versions ViaFabric translates, and 26.4 and 26.4.1 use a [preview of Geyser](https://github.com/GeyserMC/Geyser/pull/7018)
until its release.

## Testing in the real game

The lab works on Linux and needs `Xvfb` and about 2 GB of free memory.

```
mcfa lab start --accept-eula      # server and hidden client with your mod; accepts Minecraft's EULA
mcfa lab shot photo --of box      # a photo of an entity
mcfa lab showcase                 # a hall with a platform for everything in your mod, to walk through
mcfa lab cmd "time set noon"      # any command
mcfa lab test                     # tries everything in the mod
mcfa lab start --shipped          # the finished files on their own, as people get them
mcfa lab stop
```

The hidden client makes no sound, unless you start it with `--audio` to record films.

Everything it makes stays in `.mcfa/` and `.cache/`, which git ignores. Every command takes `--json`, which is useful for scripts and AI agents.

## Good to know

- On Bedrock the pack and what the server sends are tested, but only a part of the picture was ever looked at: [which part](docs/limits.md).
- Colored light is a glow around the source: the game itself only has white light on blocks.

## License

[MIT](LICENSE). Mods that you make with it are yours. The finished files also hold the work of others, which keeps its own license: each has a
list in `included-mods.txt`. ViaFabric is GPL-3.0. Keep that list when you share a file. See [NOTICE.md](NOTICE.md) for the origin of reused code.
