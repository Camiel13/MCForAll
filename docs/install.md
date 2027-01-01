# Installing a mod

| Who | Installs |
|---|---|
| Server | Fabric Loader, `<id>-<version>+<minecraft>-server.jar` |
| Java player | Fabric Loader, `<id>-<version>+<minecraft>-client.jar` |
| Bedrock player | nothing |

- Exact versions: `mcfa versions`, and the `included-mods.txt` inside each jar.
- Server and players need the same version of Minecraft, and the jars that were built for it.
- Fabric API is inside both, and Geyser and Floodgate inside the server jar, on the versions where Bedrock players can join.
- Both jars hold the runtime. A server only loads the server jar, and the game of a player only the client jar.
- **Playing alone** needs only the client jar: a world of one's own has everything of the mod, creatures and rules too. Friends who join that world over the network need the client jar as well.
- Several MCForAll mods can be installed together. Fabric Loader takes the newest runtime among them and loads it once.

## One small jar, for a website

`mcfa build --no-bundle`, or `bundle = false` in `mcfa.toml`, makes one jar per version of Minecraft, `<id>-<version>+<minecraft>.jar`. Players and servers use the same one. It holds the mod, the runtime of
MCForAll and the Bedrock pack, and no mods of others. Use it where people install those themselves, such as Modrinth:

| Mod | Who needs it |
|---|---|
| Fabric API | everybody: a required dependency. The file asks for the version that it was tried with, or a newer one |
| Geyser | a server with Bedrock players: an optional dependency |
| Floodgate | the same server, so that they need no Java account: optional |

- **Take the Geyser that was made for that version of Minecraft.** Fabric refuses another one. The files with everything inside hold that same Geyser.
- On a version whose Geyser cannot show creatures of mods, the server says so in its log, and everything works for Java players. [Versions](versions.md#what-players-get) says which those are.
- Bedrock updates itself, and mostly only the newest Geyser knows the newest Bedrock. So promise Bedrock for the newest version of Minecraft, and Java for all that you build.

## A world to begin in

`mcfa lab world FOLDER` puts a mod in the game of somebody who wants to try it, with a world where they can begin at once. FOLDER is the folder of that game: the one with `mods` in it, which a launcher opens
for an instance. They start their game, choose Singleplayer and the world with the name of the mod. Fabric Loader has to be there already.

```
mcfa lab world ~/games/fabric                                  # open grass, 100 blocks of ground, survival, commands on
mcfa lab world ~/games/fabric --land normal --seed 7 --name "Wolf woods" --mode creative
```

- A player who comes in for the first time gets one of everything in the mod. Choose it yourself with a file `play.mcfunction` in the project: commands, one per line, as that player and from where they stand.
- What is in the world before anybody comes is in a file `world.mcfunction`: a building, creatures, signs, game rules, where they begin. It runs once, as the server. Land has to be there first: `forceload add`
  makes it, and is over when the file is.
- Run it again after a change: the mod in that game becomes the new one, and the world stays as it is. Another `--name` makes another world. It never changes or deletes a world that is there.
- It makes the world with the server of the lab, which has to be off. The world is for the version of Minecraft that you build for.

```
# world.mcfunction
gamerule spawn_mobs false
forceload add -60 -60 60 60
mcfa structure my_mod:shrine 0 120 0
mcfa place my_mod:lamp 4 121 0
setworldspawn 0 121 6
```

```
# play.mcfunction
mcfa give my_mod:ember_staff @s 1 hotbar.0
give @s bread 16
setblock ~2 ~ ~3 campfire
summon my_mod:wolf ~ ~ ~8
title @s title "Tame the wolf"
```

## Geyser

**Use the server jar, not the `.mcpack`.** The jar gives its pack to Geyser by itself. The pack alone is not enough: the
mod on the server tells Geyser which entity to show. A copy in Geyser's `packs` folder does no harm: it is skipped.

What the server needs per version of Minecraft is in the [README](../README.md#versions). The lab does it by itself.

## Other mods that add entity types

Fabric API refuses players without the same entity types, and Geyser has none. MCForAll tells Fabric that its own types are
optional. When other mods add entity types too, Java players still need those mods, and Bedrock players come in without: they do not see the creatures of those mods. When such a mod also adds
blocks or items, Fabric refuses Bedrock players, because Geyser would show the wrong ones; the log then says which. A mod that brings its own support for Geyser is not in the way.
