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

- **Creatures and scenery**: models with bones, hitboxes per body part, seats, parts that glow.
- **Animation**: keyframes or formulas, walk cycles without sliding feet, wings, tails and chains.
- **Behavior**: hunting, attacks that hit at the right moment of a clip, throwing, flying, taming and riding.
- **Effects**: particles, light, fog, camera shake, explosions with rubble, and generated sounds.
- **Physics**: things that fall, bounce, roll and break.
- **Checking**: `mcfa check` explains mistakes, `mcfa preview` draws every model and clip without starting the game.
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

You need Python 3.13 and Java 25. Clone or download this repository, and run this in its folder. The first build of the runtime downloads
Minecraft and takes a few minutes.

```
python3 -m venv .venv
.venv/bin/pip install -e .
(cd runtime && ./gradlew build)                       # other version: add -Pminecraft=1.21.1
source .venv/bin/activate
```

## Your first mod

```
mcfa new my_mod && cd my_mod      # starts with a small walking lantern
mcfa check                        # find mistakes
mcfa preview                      # pictures in .mcfa/preview/
mcfa build                        # the finished files in dist/
```

Everything is in `content/*.py`. `mcfa list` shows all functions and `mcfa describe <name>` explains one.

| Who | Installs |
|---|---|
| Server | Fabric Loader, Fabric API and the `-server.jar` |
| Java player | Fabric Loader, Fabric API and the `-client.jar` |
| Bedrock player | nothing: the server does it, see below |

### Bedrock players

Put [Geyser-Fabric](https://geysermc.org/download) on the server. The `-server.jar` gives it the resource pack by itself. Bedrock players can
join from Minecraft 26.1, because older versions of Geyser cannot show new creatures. Geyser 2.12 is made for 26.3, so other versions need more:

| Minecraft | What the server needs |
|---|---|
| 26.4.1 | the preview of Geyser for 26.4 ([pull request 7018](https://github.com/GeyserMC/Geyser/pull/7018)), until its release |
| 26.4 | the same, and [ViaFabric](https://modrinth.com/mod/viafabric) |
| 26.3 | Geyser 2.12 |
| 26.2 | Geyser 2.12, ViaFabric and the file below |
| 26.1, 26.1.1, 26.1.2 | the same, and [cloud-fabric 2.0.0-beta.16](https://repo1.maven.org/maven2/org/incendo/cloud-fabric/2.0.0-beta.16/) as a mod |

The file is `config/fabric_loader_dependencies.json`. It lets Geyser load on another version. On 26.1 leave the line of `cloud` out.

```json
{"version": 1, "overrides": {
  "cloud": {"-depends": {"minecraft": ""}},
  "geyser-fabric": {"-depends": {"minecraft": ""}}
}}
```

The lab does all of this by itself: `mcfa lab start --bedrock`.

## Testing in the real game

The lab works on Linux and needs `Xvfb` and about 2 GB of free memory.

```
mcfa lab start --accept-eula      # server and hidden client with your mod; accepts Minecraft's EULA
mcfa lab shot photo --of box      # a photo of an entity
mcfa lab cmd "time set noon"      # any command
mcfa lab test                     # tries everything in the mod
mcfa lab stop
```

The hidden client makes no sound, unless you start it with `--audio` to record films.

Everything it makes stays in `.mcfa/` and `.cache/`, which git ignores. Every command takes `--json`, which is useful for scripts and AI agents.

## Good to know

- How things look on Bedrock has never been compared with Java. The pack and what the server sends are tested, the picture is not.
- Colored light is a glow around the source: the game itself only has white light on blocks.

## License

[MIT](LICENSE). Mods that you make with it are yours. See [NOTICE.md](NOTICE.md) for the origin of reused code.
