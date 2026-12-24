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
mod.item("ember", gem, recipe=item.recipe("CC", "CC", C="copper_ingot" if mod.minecraft.startswith("1.21") else "copper_nugget"))
```

Each version needs its own runtime, a Java mod that travels inside yours. In a copy of the repository the first `mcfa build` for that version builds it, with Java 25; a release has them all inside.

## What players get

| Minecraft | Differs |
|---|---|
| 26.1 and newer | Java and Bedrock players |
| before 26.1 | Java players only: the Geyser of those versions cannot show entities of mods |
| 1.21.1 | sprint does nothing while riding, and all items with a wait show that wait at once |

Before you share a mod for a version, play it there: `mcfa lab start --shipped --minecraft 1.21.4` and `mcfa lab test --minecraft 1.21.4`. See [the lab](lab.md).
