# Installing a mod

| Who | Installs |
|---|---|
| Server | Fabric Loader, `<id>-<version>+<minecraft>-server.jar` |
| Java player | Fabric Loader, `<id>-<version>+<minecraft>-client.jar` |
| Bedrock player | nothing |

- Exact versions: `mcforall/versions.json`.
- Server and players need the same version of Minecraft, and the jars that were built for it.
- Fabric API is inside both, and Geyser, Floodgate, ViaFabric and cloud inside the server jar: see `mcforall/export/bundle.py`. Not with `--no-bundle`.
- Both jars hold the runtime. Each only loads on its own side.
- Several MCForAll mods can be installed together. Fabric Loader takes the newest runtime among them and loads it once.

## Geyser

**Use the server jar, not the `.mcpack`.** The jar gives its pack to Geyser by itself. The pack alone is not enough: the
mod on the server tells Geyser which entity to show. A copy in Geyser's `packs` folder does no harm: it is skipped.

What the server needs per version of Minecraft is in the [README](../README.md#bedrock-players). The lab does it by itself.

## Other mods that add entity types

Fabric API refuses players without the same entity types, and Geyser has none. MCForAll tells Fabric that its own types are
optional. When other mods add entity types too, Java players still need those mods, and Bedrock players come in without: they do not see the creatures of those mods. When such a mod also adds
blocks or items, Fabric refuses Bedrock players, because Geyser would show the wrong ones; the log then says which. A mod that brings its own support for Geyser is not in the way.
