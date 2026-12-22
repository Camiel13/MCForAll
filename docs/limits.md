# Limits

## Never checked

- **How anything looks on Bedrock.** `mcfa lab bot` proves what arrives there, not what is drawn.
- **`mcfa lab bedrock`**, for a Bedrock client on Linux, was never tried with a real game.
- **Using something on a touch screen** (`b.on("used")`, `b.tame`): the Bedrock bot does not touch anything.
- **Sounds** were measured (loudness, clipping), but nobody judged them by ear.
- **Soft particle edges with Sodium and a real graphics card** were played with and not complained about, but not compared.

## Known

- `mcfa check` finds a thin plate in a thick part, but not two thin ones (under two pixels) that cross, and not what already lies in each other at rest. It looks at 10
  moments per second, and at the head turned only on top of the default clip.
- `chains.keep_clear` lets go when there is no room: it leaves the part where the clip had it, without a jump, and `mcfa check` still says so.
- `wings.fold` finds room for a wing that is all the way in. For the way there, give the clip `chains.keep_clear` as well.
- The shading in the texture belongs to the pose at rest: a mouth that opens or a wing that unfolds keeps the light that it had. Parts of different bones that only touch in a clip do not
  shade each other. On faces of one or two texels it hardly shows.
- The blinks of `life.blink` come back with the clip. A clip of 6 seconds or more hides that.
- `arms.reach` has one direction in which the arm has to jump: straight behind the back. A path that passes there needs a detour.
- Neither game can color the light on blocks: it is always white, and the color is a glow around the source.
- Scattered scenery (`behavior.scatter`) comes only with new land. Where a player was before the mod was there, it stays away.
- What swims looks for its way in straight lines, not around a reef. The body stays level when it dives.
- The item of an entity is not in the creative menu of Bedrock.
- Riders on Minecraft 1.21.1 cannot sprint on a creature: that version does not tell the server which keys a rider holds.
- Without our mod, a Java player sees creatures and scenery as an illusioner, and with Fabric API Fabric refuses them: see [in a mod of your own](integrate.md).
- An item of a mod (`mod.item`) is a poisonous potato to the game, with everything of it replaced. On 1.21.1 all items with a wait show that wait at once.
  Without our mod, a player on 1.21.3 or older sees a potato.
- A recipe cannot ask for an item of a mod: the game compares only the kind of item.
- Rubble does not turn on Bedrock, and mist does not fade near the ground there.
- A mark on the ground (`facing="ground"`) shows on the side of a block what is above its edge, so a line of a sign becomes a stripe there. It does not go on a wall or creature that was hit from the
  side, and it does not lie on a creature or a body. On Bedrock it keeps the place where it began: it does not follow blocks that change under it.
- Fog on Bedrock changes in four steps.
- Baked physics expects flat ground and goes the same way every time.
- Nobody can stand on a body of `b.body`: players walk through it, or push it along with `pushed=True`. For something to stand on there is `mod.scenery(solid=...)`.
- Bedrock players hit the main box; the server works out which part they aimed at.
- When another mod adds entity types, Fabric may refuse Bedrock players: see [install](install.md).
- Shader packs (Iris) were never tried with the models, effects and lights of the runtime.
- On 26.1 and 26.2 Geyser 2.12 cannot read the patterns of decorated pots, a name that 26.3 changed. What a Bedrock player sees of such a pot was not tried.
