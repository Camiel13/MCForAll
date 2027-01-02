# Projects

## Making a mod

```
mcfa new my_mod && cd my_mod      # a small walking lantern to start from
mcfa look                         # one round: mistakes, what deserves a look and pictures to open, of what changed since the last time
mcfa check                        # only the mistakes, all of them at once, with place, cause and fix
mcfa names growl                  # every item, block, creature, sound, biome, status effect and tag of the game with this in its name
mcfa preview                      # only pictures, in .mcfa/preview/: every side, and a contact sheet per clip; with options for close-ups
mcfa review                       # only what deserves a look: every part up close, and numbers about models, items, effects, sounds and fights
mcfa build                        # dist/: client jar, server jar, .mcpack
mcfa test                         # your own tests in tests/*.py, in seconds; `--measure wolf`: numbers about its fights. See testing.md
mcfa lab start                    # a test world with this mod
mcfa lab test                     # tries everything in the mod in the real game
mcfa lab start --world hall       # an empty world with platforms, for photos and films: `mcfa lab stand`
mcfa lab showcase                 # a world in which a person tries everything by clicking on signs
mcfa lab world FOLDER             # the mod and a world to play in, in somebody's own game: see install.md
```

Every command has `--project` and `--detail`, and `--json` for a program: `mcfa describe behavior.hunt --json` gives every parameter with its type, default, limits, choices and meaning, and a mistake
has its place, cause and fix apart. For every model and clip: `mcfa look`, open the images that it names, improve at least two things, and look
again. Done means: a recognizable shape, no holes or flickering faces, loops without a jump, feet that do not slide, attacks that wind up, hit and
recover, and texture with material and shadow.

### One round

`mcfa look` loads the project once and tells of everything that is new or changed: its mistakes, what `mcfa review` has to say, and which pictures to open. Of a creature with one new clip that is only that clip. The
last line counts what went away and what came: `since the last time 3 solved and 1 new`. `mcfa look dragon` is about one thing, changed or not, and `mcfa look --all` about everything.

Besides shapes it says what is easy to forget. Nothing of it has to be repaired:

- an item that nobody can get, that is as strong as three iron swords, that does something without a sound, or that costs nothing and has no wait;
- an effect whose particles vanish at once, or that shines and lights nothing; a sound that is the same every time;
- a fight in numbers: what every attack does and how long after its start, how soon a player who stands still is dead, without armor and in iron, and how many blows of an iron sword it takes itself.

What can never work is another matter: an attack of a creature that never chooses an enemy, a phase or an answer that no order of events leads to (see [its logic](behavior.md#trying-its-logic-without-the-game)). `mcfa look`, `mcfa check`, `mcfa build` and `mcfa link` mark that with
`never works`, and repeat it in their last lines.

### Many of the same

What says the same is one line, with the worst of them and where the others are, and what is rare stands above what is common:

```
warn: entity 'egg', clip 'hatch', bone 'shard4' at 1.00s: it goes 60.0 pixels into the ground
  fix: raise the body or bend the part up; when it is meant to be so: clip.on_purpose('ground', 'shard4')
  and 9 more like it: entities shell (5), egg (4); clip hatch; bones shard*
```

`mcfa check --all` names each one, and `--json` always does. Errors are never put together. What is so on purpose you say in that clip, and it is not told again: see [clips](clips.md#checking).

### Only what changed takes time

Movement, textures and checks that took long are kept in `.mcfa/kept`, under everything that went into them. A change of one clip works out that clip again, another color only the texture, and a line that
changes no answer nothing at all. It holds at most 400 MB, and you can throw it away at any moment: then everything is worked out once more.

What takes long the first time, the most first: the check of a clip, which grows with how many boxes move times how long the clip is, and above all with thin plates that lie close together, such as feathers;
`chains`, `keep_clear` and baked physics; a large texture at `epic`. While you try things, `--detail lite` is quicker, and `mcfa preview wolf --clip bite` works out only that.

A function in your content counts with all that it uses: numbers, other functions, other content files. One that reads something of which the tool cannot see whether it changed, with `open` or `getattr` for instance, is worked out every time.
Read such a file at the top of the content file, and give what was in it to the function.

### Names of the game

Every item, block, creature, status effect, biome, sound and tag that you name is looked up, for each version that the project is made for. One that no version has stops the build, one that is missing in some
of them is a warning. `minecraft:` in front is not needed. What belongs to another mod keeps the id of that mod, as in `other_mod:gem`, and is never doubted.

A command in `run=` is read too, as the game would. A command that the game does not have is probably of another mod, so that is only mentioned, unless it looks like one of the game. When a server starts, it reads
all of them once more, with the commands of the other mods there, and its log names each one that cannot work.

A mistake in a content file does not hide the others: after it, the rest still runs, except what needs something that could not be made.

## Files

```
my_mod/
  mcfa.toml               id, name, version, detail level
  content/*.py            everything the mod contains; run in alphabetical order, may import each other
  tests/*.py              what has to happen in this mod, played by `mcfa test`: see testing.md
  play.mcfunction         what a player begins with in `mcfa lab world`, only if you want it; see install.md
  world.mcfunction        what is in that world before anybody comes, only if you want it; see install.md
  showcase/*.mcfunction   scenes for `mcfa lab showcase`, only if you want them; see lab.md
  bedrock-pack.lock.json  made by build, keep it in git
  dist/                   the results
  .mcfa/                  previews, photos, scene export, event log, and what the tool remembers; keep it out of git
  .mcfa/work/             your own temporary things: scripts to try something, films, copies; the tool never touches it
```

```toml
[project]
id = "my_mod"        # lowercase letters, digits and _; also the namespace in the game
name = "My mod"
version = "0.1.0"
detail = "standard"  # lite, standard or epic
minecraft = "26.2"   # or a list: ["26.2", "1.21.4"], see versions.md

# What players read in the list of mods (Java) and of packs (Bedrock). All of it may be left out.
description = "Machines that walk"
authors = ["Somebody"]
license = "MIT"
homepage = "https://example.org"     # also: source, issues
icon = "cart"                        # an entity, or a square .png such as "icon.png"; without it the first entity
```

An entity needs a model, and a locator for every seat:

```python
from mcforall import Model, mat, mod

cart = Model("cart")
bed = cart.bone("bed", pivot=(0, 4, 0))
bed.box((14, 4, 20), mat.color("#8a6238", grain=0.2), center=(0, 6, 0))
bed.locator("driver", (0, 8, -4)).locator("guest", (0, 8, 5))
mod.entity("cart", cart, width=1.1, height=0.6, health=30, speed=0.2, seats=["driver", "guest"])
```

In the game it is `my_mod:cart`: `/summon my_mod:cart`.

### Creatures and things

This cart is a thing, not a creature. A blow does not turn it red or make it cry out, it pushes nobody, nobody pushes it, monsters and potions leave it alone, and it does not walk around.

- What has something of a creature is one by itself: a clip that walks (`speed=...`), a hurt or death clip, a voice, or a behavior with a will, such as `wander`, `hunt`, `fly`, `swim` or
  `boss`. Everything else is a thing. Say it yourself with `alive=True` for a statue that feels pain, or `alive=False` for a boat with `b.swim`.
- Nothing breaks a thing, unless you give it `health`. Then it falls apart after so much damage, plays `on_death` and leaves its `drops`.
- With `b.body(...)` a thing falls, rolls and swings, and a blow moves it by its weight: see [physics](physics.md). `b.on("hurt", ...)` lets anything react to a blow, such as a bell or a target.

### Scenery

Furniture, lamps, statues, machines: things that only stand there. They have clips, flags, lights, effects and fog like any entity, but nobody can hit
them, push them or aim at them.

```python
from mcforall import Model, fx, mat, mod

brazier = Model("brazier")
brazier.bone("bowl", pivot=(0, 0, 0)).box((12, 10, 12), mat.color("#4b4f55"), center=(0, 5, 0)).locator("fire", (0, 11, 0))
mod.effect("flames", fx.Effect([fx.particles("flame", rate=14, spread=20, speed=(0.4, 1), life=(0.4, 0.8), size={0: 0.5, 1: 0.1}, color={0: "#ffb050", 1: ("#c03010", 0)})]))
mod.scenery("brazier", brazier, width=0.8, height=0.7, solid=True, effects=[fx.light("fire", flicker=0.3), fx.loop("flames", "fire")])
```

- `solid=True` fills its blocks with invisible barriers, `(wide, high, deep)` says how many, `False` lets everybody walk through.
- `/mcfa place my_mod:brazier` puts it in front of you, straight on the blocks and facing you. `/mcfa remove` takes the nearest one away, with its barriers.
- A model of an even number of blocks wide stands on the line between two blocks; with `/mcfa place` that goes by itself.

A project may also hold only effects, fogs or sounds.

## Building

`mcfa build` first checks; errors stop it, warnings do not. It writes to `dist/`:

- `<id>-<version>+<minecraft>-client.jar` for Java players: the content and the MCForAll runtime in one file.
- `<id>-<version>+<minecraft>-server.jar` for the server: the runtime, the Bedrock pack, and the content without pictures and sounds, which only a client needs.
- `<id>-<version>.mcpack`: that same Bedrock pack on its own.

Both jars also hold every other mod they need, listed in their `included-mods.txt`: Fabric API, and for servers Geyser and Floodgate,
on the versions where Bedrock players can join. They are downloaded once. Without them, with `--no-bundle` or `bundle = false` in `mcfa.toml`, there is one jar for players and servers,
`<id>-<version>+<minecraft>.jar`: see [one small jar](install.md#one-small-jar-for-a-website). The lab does not use `dist/`, but
builds small files in `.mcfa/lab/`.

Where they go: [install](install.md). Every [version of Minecraft](versions.md) needs its runtime. What you installed holds them all; in a copy of the source you build one with
`cd runtime && ./gradlew build -Pminecraft=<version>`.

Building twice gives the same bytes. Bedrock players only download a pack again when its version changes, so the pack
version goes up by itself with every change of content. `bedrock-pack.lock.json` remembers it: without that file the
count starts over and players can keep an old pack.
