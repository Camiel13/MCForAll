# Limits

## Never checked

- **Most of what is drawn on Bedrock.** `mcfa lab bot` proves what arrives there, not how it looks. Somebody looked with a real game, version 1.26.70 for computers, at separate things on 2026-12-23, and played a whole mod on 2026-12-27 and the fight of a
  large dragon on 2027-01-01:
  - seen, and as it should be: models, textures, poses, things in a hand and in flight, a boss bar, dust, rings, lightning, rain, glow, rubble and physics; and that whole mod, a garden with creatures, blocks, items, a boss and land that changes, but it
    was hard to judge there what glows;
  - changed after that and not seen since: things that swing, and the hole in the glow around a lamp;
  - changed after that whole mod, and not seen since: the wings of what flies, which stood still there, and the text that says how to get off a creature;
  - wrong in that fight, changed since, and not seen since: what glows was too bright and jumped between two strengths, so the model changed color; actions began with a jerk; faint particles were far too bright; a shake was too heavy; a death clip was not
    there; the bar of a boss that waits in another world was an empty place; a cloud of dragon's breath had blue curls; what fades away left a solid block;
  - seen in that fight, and good: the color of a fog, and a bar that counts;
  - nobody said how these look: `fx.warn`, `fx.scene`, flames that go along with who burns, and items that are worn. A phone was never tried.
- **Lanes and cones of `fx.warn` on Bedrock** over uneven ground: every round mark is flat on its own spot.
- **`mcfa lab bedrock`**, for a Bedrock client on Linux, was never tried with a real game.
- **Using something on a touch screen** (`b.on("used")`, `b.tame`): the Bedrock bot does not touch anything.
- **Sounds** were measured (loudness, clipping). Who heard them in a game found some of them not quite right yet.
- **A real graphics card.** Photos of the lab are drawn without one. There effects, their soft edges and lights look the same with Sodium as without it.

## Known: creatures and effects

- `mcfa check` leaves out thin plates (under two pixels) that cross at a flat angle, as the feathers of a wing do. What lies in each other at rest is no warning but a line of `mcfa review`.
  It looks 20 times per second at what moves fast and at every moment at which a part turns back, so what is wrong for a shorter moment can escape it.
- `chains.keep_clear` lets go when there is no room: it leaves the part where the clip had it, without a jump, and `mcfa check` still says so.
- What flies looks ahead as far as it needs for a bend, and goes around or over what stands there. It does not search for a way as a walker does: out of a closed room or a long tunnel it does not find one.
- Only the hitbox collides. Close along a high wall, when it takes off, or on the ground among trees, a wing, tail or neck still goes into blocks: 3% of the time for a large bird among towers, as `mcfa lab behave --land narrow` measures.
- A [mind](mind.md) runs on the server, 20 times per second at most. It does not know what a player clicks (`b.on("used", flag=...)` can tell it), and what it asks about creatures and blocks reaches 64 and 16 blocks. `mcfa lab train` changes its numbers, never what it does.
- `mcfa lab behave` measures one player, who with `--armed` hits back, without shield or bow. Fights with several players were not measured, and how a fight feels only somebody who plays can say.
- `wings.fold` finds room for a wing that is all the way in. For the way there, give the clip `chains.keep_clear` as well.
- `gait.lie` lets a body down on flat ground, also where there is a slope or a step. Wings and head are not laid down; `chains.rest_on_ground` does a neck and a tail.
- Models are boxes on both platforms, so a slanting side is a turned box and there are no triangles. `shape.loft`, `shape.horn` and `leg.dress` cover a shape with skin: turned
  sides that are cut off in the texture where the next one begins. Where two shapes go through each other, such as a shoulder in a chest, you see the line where they meet. `lite` has straight blocks.
- The shading is in the texture, which cannot change while something moves. It belongs to the pose at rest, or to the moments that `model.light_from` names. Parts that are not joined do not shade
  each other. On faces of one or two texels it hardly shows.
- The blinks of `life.blink` come back with the clip. A clip of 6 seconds or more hides that.
- `arms.reach`: straight behind the back an arm has to jump. A path that passes there needs a detour.
- Neither game can color the light on blocks: it is always white, and the color is a glow around the source.
- With `behavior.scatter(old=True)` old land that already had this scenery from an earlier version of the mod, but where a player took it away, gets it once more.
- How a body leans and what swings after it is calculated on Bedrock with the formulas of Java, and a test compares them; how it looks there was not checked.
- What swings after a body can go through its own legs or a wall in a sharp turn: neither `mcfa check` nor the game looks at that.
- A small or large creature (`sizes`) has the hitbox that the server says, on Bedrock too; whether that game makes it as large as the picture was not checked.
- Before Minecraft 1.21.6 a conversation is a chest with papers to click on, because that game has no dialogs.
- The item of an entity is not in the creative menu of Bedrock.
- Bedrock draws no creature beyond about 64 blocks. One of 2 blocks or more, with its wings, is shown to them at 56 blocks on the same line of sight, and as much smaller, so it looks as far
  away as it is. Smaller ones, what is ridden, and what stands partly behind a hill disappear there. The particles of its clips keep their size, so from far they are too large.
- Riders on Minecraft 1.21.1 cannot sprint on a creature: that version does not tell the server which keys a rider holds.
- Without our mod, a Java player sees creatures and scenery as an illusioner, and with Fabric API Fabric refuses them: see [in a mod of your own](integrate.md).
- Rubble on Bedrock has the texture of about 200 common blocks; another block looks like one with the same color on a map. Mist does not fade near the ground there.
- A mark on the ground (`facing="ground"`) shows on the side of a block what is above its edge, so a line of a sign becomes a stripe there. On a wall that was hit it lies with `facing="surface"`; on Bedrock without the
  edges of what stands out of that wall, and nobody checked there that the picture is not mirrored. It does not lie on a creature or a body: a picture cannot follow a skin that moves on Bedrock. A spot
  on a creature is a part of its model that `visible_when` shows. On Bedrock it keeps the place where it began: it does not follow blocks that change under it.
- Baked physics knows only the ground that a clip was made for: flat, or a step up or down on some sides. The game chooses between the clips for `death`, but a slope or a wall that none of them has
  still goes through the pieces.
- Who stands on a body (`b.body(carries=True)`) stands on its hitbox, which stays level when it tilts. For Bedrock players it is made solid as a boat is; whether that game takes them along was not
  checked.
- `b.collide` works on the server, so a Bedrock player loses health and is pushed as a Java player is: a program that joins as one got both. How that push feels in that game was not checked.
- Whom a creature holds (`b.at(hold=...)`) hangs from the locator for Bedrock players too, seen from behind. How that looks was not checked.
- Bedrock players hit the main box; the server works out which part they aimed at. Of what swings (`b.body(hang=...)`) that box stays where it hangs at rest there.
- Pixels of a block that glow (`mat.glow`) shine at night on Java from 1.21.2. On Bedrock a block shines only as a whole, by its `light`, and what is worn there gives no light of its own.
- Bedrock players do not see the creatures of other mods, and cannot join when another mod adds blocks or items that Geyser does not know: see [install](install.md).

- A model from a file (`Model.from_file`) loses what Bedrock or our clips do not have: meshes, half see-through pixels, moving textures, inverse kinematics that was not baked. `mcfa check` names each of them. It was tried on projects of Blockbench 4.10 and 5.0 and
  on files of Bedrock; what older ones write was read in the source of Blockbench.

## Known: effects, light and fog

- A stain on the ground (`runs`) ends at the edge of a block for Bedrock players, instead of running down its side.
- `clip.fade` lets a whole model become see-through, not one part of it; hide a part with a flag, or let it shrink. On Bedrock its boxes inside may show halfway, and how it looks there was not checked.

- `fx.lively` on Bedrock swings after clips and the body, not after a head that looks at somebody, and an effect with `stirs` stays the same. `on="ground"` comes from the server there, in steps. How they look was not checked.
- Particles go from far to near within one mod; those of two mods, or of the game, come one after the other. Bedrock has an order of its own.
- Fog on Bedrock changes in twelve steps: that game cannot let one fog go over into another.
- Bedrock mixes light, and Java the numbers of colors. What glows on a model is worked out to look the same on a place that is half dark, and differs a little elsewhere. Faint particles that give light are a little strong at night and weak by day.
- With a shader pack (Iris) the game draws effects and what glows with the shaders of that pack. So particles have no soft edges, light in an effect covers a little of what is behind it, and
  a glow is not stronger than 1. Tried on 26.2 with MakeUp Ultra Fast; other packs have their own look.

## Known: items, blocks and structures

- An item of a mod (`mod.item`) is a poisonous potato to the game, with everything of it replaced. On 1.21.1 all items with a wait show that wait at once.
  Without our mod, a player on 1.21.3 or older sees a potato.
- An item whose button is held (`item.press`) shows its `looks` only on Java from 1.21.4. On 1.21.1 a player without our mod cannot hold the button. On Bedrock a bot drew a bow and let go, and the arrow left; how the poses look
  there was not checked. Bedrock has no pose for a horn, or for "none": players there see that of drinking.
- Geyser knows only the status effects of the game, so one of a mod is not in the list of effects of Bedrock: those players read it above the hotbar. A bot received that line with its picture as a letter; how it looks was not checked,
  nor whether every one of its `changes` is felt there: walking speed goes through Geyser, jumping and reach may not.
- Bottles that a player throws (`throw="itself"`) are snowballs to the eye on Bedrock. Arrows of a mod (`arrow=True`) look like ordinary ones in flight, and a Bedrock player draws a bow of the game only with an ordinary arrow in the bag.
- An enchantment of a mod has no name in the enchanting table of Bedrock, which knows only its own; the button works. On the item its name and level are lines below its title: a bot received those. Not checked: whether that table and the anvil
  take items of a mod on a real Bedrock game; Geyser is told that they can be enchanted.
- What an enchantment of a mod does with `does=` is for players. Creatures that carry it only have its `changes`.
- In the hand an item is flat on Bedrock, and on Java before 1.21.11 when a box of its model turns around two axes or by more than 45 degrees. On 1.21.1 only what is worn on the head is seen;
  armor for the chest, legs and feet does protect.
- Bedrock players cannot cut an item of a mod in a stonecutter, or use a recipe of a mod in a smithing table. Geyser 2.12.2 tells their game that the first asks for a poisonous potato, which our items are underneath, and does not tell
  about the second at all. Whether an item of a mod can be put in a furnace there was not checked.
- Advancements reach Bedrock players as a message with the title and as lists of text (`/geyser advancements`): Geyser passes on no pictures. The bot gets those messages; how they look was not checked.
- The creative menu of Bedrock does not have the items: what a player takes from it reaches the server as an ordinary poisonous potato, because Geyser passes on only the kind and the number of what is
  taken there. `/mcfa items` opens a chest with all of them.
- A mod with blocks (`mod.block`) asks every Java player to have the mod; without it they are told so and do not get in. Bedrock players need nothing.
- `mat.recolor` takes only the first picture of a block that moves in the game, such as magma: it stands still. Chests, beds, banners and water have no picture on their sides, and cannot be recolored. It needs the game itself, which the tool
  downloads the first time.
- A block is at most 3 blocks in each direction, and does not move. Bedrock shows no block model that sticks out more than 7 pixels, so a larger one is cut into a piece per block; a turned box cannot be cut, and then `mod.block` refuses it.
- Music does not fade on Bedrock or without the mod, and when it begins again there may be a very short silence. On Bedrock the first piece also cuts off other sounds of that moment, because that is the only way to stop the music of the game from a server; whether the game starts its own music again in the middle was not checked.
- A screen of `mod.menu` is a chest on Bedrock: the picture and the color behind it are for Java players with the mod. Its title does not change while it is open; the names of its parts do. A Java player who clicks a button sees its picture on the mouse for a moment.
- Doors, stairs and fences of a mod are not those of the game to creatures: villagers do not open them, and a fence of the game joins one of a mod only from the side of the mod. Water does not stand in them.
- On Bedrock a player can try to jump on a block with `high=True`; the server then puts them back. A bot received larger, joined and cornered blocks as they are; how they look was not checked.
- Veins, patches and structures only come in land that is made after the mod was installed. `behavior.scatter(old=True)` is the only one that also goes to old land.
