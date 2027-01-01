# Versions of Minecraft

`mcfa versions` shows them, with the Java that each needs. A project chooses in `mcfa.toml`:

```toml
minecraft = "1.21.4"                  # or a list: ["26.2", "1.21.4"]
```

With a list, `mcfa build` makes jars for every one, and the other commands use the first. `--minecraft 1.21.4` on any command wins from the file. The content stays the
same for all of them: you write it once.

Older versions have fewer items, blocks, creatures and biomes. `mcfa check` knows them all, and says which version lacks something that you name. Ask in the content for which version it is:

```python
from mcforall import item, mod

gem = item.draw(".RR.", "RRRR", ".RR.", R="#d03018")
mod.item("ember", gem, recipe=item.recipe("CCC", C="copper_ingot" if mod.minecraft.startswith("1.21") else "copper_nugget"))
```

A few versions run the files of the one after them, when Fabric API is a mod of its own there (`mcfa build --no-bundle`): 1.21 those of 1.21.1, 1.21.2 those of 1.21.3, 1.21.6 and 1.21.7 those of 1.21.8, and 1.21.9 those of 1.21.10. So 14 files are
for all 19 versions from 1.21 on. On 1.21 and 1.21.2 that takes the Fabric API of 1.21.1 and 1.21.3, which runs there too: the last ones of their own lack what the runtime needs, and the game says so when it starts. Launchers that install Fabric API by themselves pick those last ones, so tell players of 1.21 and 1.21.2 which one to take. To try one: `mcfa lab start --minecraft 1.21`.

Each version needs its own runtime, a Java mod that travels inside yours. In a copy of the repository the first `mcfa build` for that version builds it, with Java 25; a release has them all inside.

## What players get

| Minecraft | Differs |
|---|---|
| 26.4.1 and 26.3 | Java players, and Bedrock players with version 26.40 to 26.71 |
| 26.2 | Java players, and Bedrock players with version 26.30 to 26.52: its Geyser lets no newer one in |
| 26.4, 26.1 and before | Java players only: there is no Geyser for that version that shows entities of mods |
| 1.21.1 | sprint does nothing while riding, and all items with a wait show that wait at once |

Bedrock updates itself, and mostly only the newest Geyser knows the newest Bedrock: for Bedrock players, build for the newest version of Minecraft.

Before you share a mod for a version, play it there: `mcfa lab start --shipped --minecraft 1.21.4` and `mcfa lab test --minecraft 1.21.4`. See [the lab](lab.md).
