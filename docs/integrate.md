# In a mod of your own

Not everything has to be made here. A mod with Java of its own, such as a battle royale, a minigame or a boss event, can take only what it needs: a kill effect, a
crate that opens, a fog for the zone, a medal. Its rules stay in its own Java.

## Put it in

Make a project with only those things, beside that mod or in a folder inside it, and link it:

```
mcfa new event_fx                 # content/*.py: what you see below
cd event_fx
mcfa link ../event_mod            # a Fabric mod with a build.gradle
```

- `mcfa link` writes the folder `mcfa/` in that mod and adds one line to its `build.gradle` (or `build.gradle.kts`): `apply from: 'mcfa/mcfa.gradle'`.
- The content and the runtime go inside the jar of that mod: it stays one file to install, for players and for servers. To build it nobody needs Python or this tool,
  so keep `mcfa/` in git.
- It is made for the version in `minecraft_version` of its `gradle.properties`. Without that: for the versions in `mcfa.toml`, or `--minecraft`. The runtime for that version
  must be [built once](projects.md).
- After every change here: `mcfa link` again. More than one project can be linked to the same mod.
- With Yarn names in that mod it works too: Loom translates.

`mcfa preview`, `mcfa check` and `mcfa lab` work as always, so you see an effect before that mod knows about it.

## Call it

The content, `content/main.py`:

```python
from mcforall import Model, fx, item, mat, mod, shape, sound

GOLD, WOOD = mat.metal("#d8b04a"), mat.wood("#7a4a2a", plank=5)
mod.effect("kill", fx.burst("star", "#fff2b0", 40, speed=6) + fx.burst("smoke", "#6a3a48", 8, size=0.6)
           + fx.Effect(sounds=[sound.tune("a5 e6", 0.12, "bell")], shake=(0.4, 0.4, 10), glow=12))
mod.effect("streak", fx.trail("flame", "#ffb040"))
mod.fog("zone", "#7030a0", start=2, end=16)

crate = Model("crate")
box = crate.bone("box", (0, 0, 0)).box((14, 9, 14), WOOD, center=(0, 4.5, 0))
shape.trim(box, GOLD, "bands", axis="x", at=(0.1, 0.9), width=1.5)
lid = box.bone("lid", (0, 9, 7)).box((14.6, 4, 14.6), WOOD, center=(0, 11, 0))
crate.clip("open", 1.2).rotate(lid, {0: 0, 0.6: (-110, 0, 0), 1.2: 0}).mark("loot", 0.6)
mod.scenery("crate", crate, width=1, height=0.8, solid=True)
mod.item("medal", item.draw(".BB.", ".BB.", "GGGG", "GYYG", "GYYG", "GGGG", B="#3050c0", G="#b08020", Y="#ffe070"), title="Medal")
```

And the Java of the other mod. `mcfa.EventFx` holds the names, so javac finds a typing mistake; `mcforall.api.Mcfa` does the work:

```java
package event;

import mcfa.EventFx;
import mcforall.api.Mcfa;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;

public final class EventMod implements ModInitializer {
    @Override
    public void onInitialize() {
        ServerLivingEntityEvents.AFTER_DEATH.register((victim, source) -> {                 // your own rules: only in the arena, only in a match
            if (!(source.getEntity() instanceof ServerPlayer killer)) return;
            Mcfa.effect(EventFx.Effect.KILL).by(killer).scale(1.2).play(victim);
            Mcfa.effect(EventFx.Effect.STREAK).follow(killer, 4);
        });
        Mcfa.MARK.register((entity, clip, mark) -> {                                        // the lid is up: what is in it is up to you
            if (!mark.equals(EventFx.Mark.LOOT) || !(entity.level() instanceof ServerLevel level)) return;
            Block.popResource(level, entity.blockPosition().above(), new ItemStack(Items.DIAMOND));
            Block.popResource(level, entity.blockPosition().above(), Mcfa.item(EventFx.Item.MEDAL, 1, level));
        });
    }
}
```

| `Mcfa.` | What |
|---|---|
| `effect(name)` | then `.by(killer)` whom a blast spares, `.scale(2)`, `.toward(way)`, `.only(player)` for a private one; and at the end `.play(level, place)`, `.play(entity)`, `.follow(entity, seconds)`, or `.play(level, from, to)` for lightning, a ray and the like between two places |
| `spawn(name, level, place, yaw)` | a creature or scenery; `play(entity, clip)`, `flag(entity, flag, true)`, `locator(entity, name)` and `id(entity)` work on it |
| `item(name, count, level)` | a stack; `id(stack)` says which one of yours it is |
| `inflict(entity, name, seconds, level)` | a status effect of `mod.status`; 0 seconds takes it away, and `suffers(entity, name)` tells whether somebody has it |
| `sound(name, level, place, volume, pitch)` | for everybody nearby |
| `release(player)` | ends the scene, camera, lock and fade that this player has now, for who wants to skip it |
| `block(name)` | a block of `mod.block`, to put down with `level.setBlockAndUpdate(place, Mcfa.block(...).defaultBlockState())` or to compare with |
| `ambient(...)`, `fog(...)` | go on at a place, also after a restart, until `removeAmbient` and `removeFog`. The same name again moves it: a zone that closes in |
| `MARK` | tells you when a clip comes to a `clip.mark`: the moment that something is open, hits or lands |

- Call it on the server thread, from your events. In `onInitialize` nothing is there yet.
- A wrong name of an effect is a line in the log, and the match goes on. A wrong name of anything that you get back, such as an item, is an exception.
- `play(entity)` stays where it was, also when a victim is gone; `follow` goes along. What `follow` returns stops it: `Runnable stop = ...; stop.run();`
- Behavior of your own in Java: `Behaviors.register`, see [behavior](behavior.md).

## Without Java

Data packs, command blocks and mods with a setting for a command can do the same: `/execute at @s run mcfa effect event_fx:kill ~ ~1 ~`, `/mcfa play`, `/mcfa flag`,
`/mcfa give`, `/mcfa fog place`. Then put the files of `mcfa build` in the mods folder, beside that mod.

## Who sees what

| | |
|---|---|
| Java player with the mod | everything |
| Java player with nothing installed | effects made of particles of the game, in about the same color, place and size; on the screen only titles and what they sense, such as darkness. Fog and own sounds are missing, an own item looks like a potato, and creatures and scenery look like an illusioner |
| Java player with Fabric API and without the mod | the same, when there are no creatures or scenery in it. With those Fabric refuses them |
| Bedrock player | everything, when the server has Geyser: [install](install.md) |

So a mod that is only on the server can use effects, fog, sounds and items. For creatures and scenery, give the players the jar too. With [blocks](blocks.md) they need it: without it they do not get in.
