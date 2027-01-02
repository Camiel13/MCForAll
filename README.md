<div align="center">

<img src=".github/images/title.png" alt="MCForAll" width="640">

**Write a Minecraft mod in Python. One project, for Java and Bedrock players.**

![Minecraft 1.21 to 26.4.1](https://img.shields.io/badge/Minecraft-1.21_–_26.4.1-6fae3c)
![Python 3.12+](https://img.shields.io/badge/Python-3.12+-3776ab?logo=python&logoColor=white)
![Fabric](https://img.shields.io/badge/loader-Fabric-dbd0b4)
[![MIT license](https://img.shields.io/badge/license-MIT-8a6142)](LICENSE)

[Installing](#installing) · [Your first mod](#your-first-mod) · [Documentation](#documentation) · [Versions](#versions)

<img src=".github/images/garden.gif" alt="A floating garden at dusk: a golden wheel lights up, and the season changes across the whole island" width="640">

<sub>The Floating Year Garden: one mod made with MCForAll, filmed in the real game.</sub>

</div>

MCForAll turns Python into a Fabric mod for Java players, and a resource pack for Bedrock players who join through [Geyser](https://geysermc.org).
There is no Java to write. Models, textures, animations and sounds are made in code too, so you need no other programs.

## This is a whole mod

```python
from mcforall import Model, behavior as b, fx, mat, mod

bomb = Model("bomb")
body = bomb.bone("body")
body.box((12, 11, 12), mat.color("#5b4a8a", grain=0.12), center=(0, 5.5, 0))
for x in (-3, 3):
    body.box((2, 3, 1), mat.glow("#ffd36a"), center=(x, 7, -6))
bomb.clip("idle", length=1, loop=True).scale("body", {0: (1, 1, 1), 0.5: (1.1, 0.85, 1.1), 1: (1, 1, 1)})

mod.entity("bomb", bomb, width=0.75, height=0.7, health=10,
           behavior=[b.wander(), b.on("hurt", effect=fx.explosion(2, rubble=8), gone=True)])
```

<div align="center"><img src=".github/images/bomb.gif" alt="A small purple creature that explodes when it is hit" width="320"></div>

## What you can make

The Floating Year Garden is an island with four seasons, one in each corner. Turn the wheel in the middle, and every corner goes on to the next one.
All of it is written in Python: how the land lies, the creatures, their light, the sounds and the music.

| | |
|:---:|:---:|
| <img src=".github/images/ride.gif" alt="A player flies over the garden on a large manta with glowing wings" width="400"><br>**Creatures to ride**: whistle, climb on, and fly over the island | <img src=".github/images/giant.gif" alt="A stone giant with a tree on its back fights a player at sunset" width="400"><br>**Bosses** that choose their attacks and change as they lose |
| <img src=".github/images/animals.gif" alt="A fox with a tail of leaves under blossom trees at sunset" width="400"><br>**Animals** with fur, a gait and a mind of their own | <img src=".github/images/staff.gif" alt="A staff makes it spring, autumn, summer and winter in the same place" width="400"><br>**Items and effects** that change the world around you |

- **Items and blocks**: bows, staffs, shields, food, drinks, enchantments, crops, machines, stairs and fences.
- **A living world**: loot, trades, recipes, boss bars, conversations, taming and riding.
- **Rules for a whole mod**: tasks, small games, scores, teams and advancements.
- **Sound and picture**: music written as notes, scenes with a moving camera, glowing light and fog.
- **Models from [Blockbench](docs/blockbench.md)**, and [a way into your own Java mod](docs/integrate.md).
- **Help while you work**: `mcfa look` explains mistakes and draws your work without starting the game, `mcfa test` plays [your own tests](docs/testing.md) in seconds, and [a test lab](docs/lab.md) shows it in the real one.

## Installing

You need Python 3.12 or newer. Download the `.whl` file of the [latest release](../../releases/latest), and run this in the folder where it is:

```
python3 -m venv mcforall
source mcforall/bin/activate            # Windows: mcforall\Scripts\activate
pip install ./mcforall-0.6.0-py3-none-any.whl
```

Only [the test lab](docs/lab.md), which runs the real game, also needs Java 25.

<details>
<summary>From the source</summary>

You need Python 3.12 or newer and Java 25. Clone or download this repository, and run this in its folder:

```
python3 -m venv .venv
.venv/bin/pip install -e .
source .venv/bin/activate
```

</details>

## Your first mod

```
mcfa new my_mod && cd my_mod      # starts with a small walking lantern
mcfa look                         # mistakes, advice and pictures; again after every change
mcfa build                        # the finished files in dist/
```

The first build for a version of Minecraft downloads the game and takes a few minutes, once. After that, everything is in `content/*.py`.
`mcfa list` shows what there is, and `mcfa describe <name>` explains one thing.

| Who | Installs |
|---|---|
| Server | [Fabric Loader](https://fabricmc.net/use/server/) and the `-server.jar` |
| Java player | [Fabric Loader](https://fabricmc.net/use/installer/) and the `-client.jar` |
| Bedrock player | nothing; see [which versions](#versions) |

Fabric API and Geyser are inside these files. For a website such as Modrinth, `mcfa build --no-bundle` makes one small jar for players and servers without them. More about ports, servers, and a world to try your mod in: [installing](docs/install.md).

## Documentation

`mcfa docs` shows these pages on the command line too. The examples in them are complete, and work as they are.

- **Start**: [projects](docs/projects.md), [from an idea to a whole mod](docs/whole_mod.md), [making a beautiful model](docs/modeling.md), [installing on a server](docs/install.md), [limits](docs/limits.md)
- **Look and movement**: [models](docs/models.md), [Blockbench](docs/blockbench.md), [clips](docs/clips.md), [effects](docs/effects.md), [camera and screen](docs/screen.md), [light](docs/light.md), [fog](docs/fog.md), [sounds](docs/sounds.md), [music](docs/music.md), [physics](docs/physics.md)
- **What it does**: [behavior](docs/behavior.md), [a mind of its own](docs/mind.md), [the world](docs/world.md), [riding](docs/riding.md), [items](docs/items.md), [blocks](docs/blocks.md), [textures of blocks](docs/textures.md), [structures](docs/structures.md), [rules](docs/rules.md), [status effects](docs/status.md), [enchantments](docs/enchantments.md), [screens](docs/menus.md), [advancements](docs/advancements.md)
- **For developers**: [inside your own mod](docs/integrate.md), [tests of your own](docs/testing.md), [the test lab](docs/lab.md), [commands](docs/commands.md), [files for viewers](docs/formats.md)

## Versions

A mod is made for 26.2 unless its `mcfa.toml` says otherwise. One project can be built for [several versions](docs/versions.md) at once.

<details>
<summary>All 14 versions, and who can play</summary>

| Minecraft | Needs Java | Java players | Bedrock players |
|---|---|---|---|
| 26.4.1 | 25 | ✅ | ✅ |
| 26.4 | 25 | ✅ | ❌ |
| 26.3 | 25 | ✅ | ✅ |
| 26.2 | 25 | ✅ | ⭕ |
| 26.1.2 | 25 | ✅ | ❌ |
| 26.1.1 | 25 | ✅ | ❌ |
| 26.1 | 25 | ✅ | ❌ |
| 1.21.11 | 21 | ✅ | ❌ |
| 1.21.10 | 21 | ✅ | ❌ |
| 1.21.8 | 21 | ✅ | ❌ |
| 1.21.5 | 21 | ✅ | ❌ |
| 1.21.4 | 21 | ✅ | ❌ |
| 1.21.3 | 21 | ✅ | ❌ |
| 1.21.1 | 21 | ✅ | ❌ |

The files for 1.21.10, 1.21.8, 1.21.3 and 1.21.1 also run on 1.21.9, 1.21.7, 1.21.6, 1.21.2 and 1.21, with Fabric API next to them: see [versions](docs/versions.md).

✅ works. ⭕ only for players with Bedrock 26.30 to 26.52, which is what the Geyser for that version lets in. ❌ there is no Geyser for that version that shows creatures of mods.

</details>

On Bedrock the pack and what the server sends are tested, but [only a part of the picture](docs/limits.md) was ever looked at.

## License

[MIT](LICENSE). Mods that you make with it are yours. The finished files also hold the work of others, listed in `included-mods.txt` in each file: keep that list when you share one. See [NOTICE.md](NOTICE.md).

<sub>Not an official Minecraft product. Not approved by or associated with Mojang or Microsoft.</sub>
