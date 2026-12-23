# The test lab

A flat world on its own server, and a real Java client on a hidden display. It needs Xvfb, the Java of that [version](versions.md)
(21 or 25), and the runtime (`cd runtime && ./gradlew build`). The first start downloads the game from Mojang, Fabric and Modrinth into `.cache/`.

```
mcfa lab start                 # builds the project, starts server and client (--only server, --fresh for a new world,
                               #   --also ../other for more projects at once, --bedrock for Geyser, --minecraft 1.21.4)
mcfa lab restart               # after a change: builds again and starts the same things; the world stays
mcfa lab status                # what runs, and the free memory
mcfa lab cmd "summon my_mod:wolf 0 -60 5" "mcfa play @e[type=my_mod:wolf] bite"
mcfa lab shot front --at 0 -59 9 180 10     # photo from x y z, yaw, pitch
mcfa lab shot bite --of wolf --clip bite --times 0.2 0.4    # portrait of one entity, at these moments of a clip
mcfa lab press w --seconds 2                # hold a key; mcfa lab click left|right for the mouse
mcfa lab compare wolf --clip walk --times 0 0.3 0.6     # preview above, game below, from the same camera
mcfa lab film fight --seconds 4 --slow 2 --do "0.5:mcfa play @e[type=my_mod:wolf] bite"     # .mp4 + contact sheet; sound after `start --audio`
mcfa lab bench wolf --count 5 --seconds 10             # server mspt before/after spawning N entities
mcfa lab test                  # tries everything in the mod and reports what is wrong
mcfa lab showcase --op NAME    # a world to walk through, with signs to click for everything in the mod
mcfa lab view                  # what the client knows: class, place, hitbox, vehicle and clip of every entity
mcfa lab log client --errors
mcfa lab stop
```

- `test` tries all entities, clips, flags, effects and fogs of the running mods: do they appear with their size, fall, fly, land, die, and leave nothing behind.
  Run it after every change. `mcfa lab test wolf` does one entity. It cannot see how things look: open a photo or a film for that.
- `stress` throws keys, commands, blows, getting off and logging out at a creature with `b.ride`, at random. `--seed` repeats a run.
- `bot` joins as a Bedrock player without a screen and checks what arrives: the pack byte for byte, entities with their hitbox, poses, particles, fog. It needs
  Node.js and `mcfa lab start --only server --raknet`, and downloads its library once.
- `showcase` makes a path with a stand for every creature, thing, effect, sound and fog of the project (and of `--also ../other`), so that a person can try it all
  by clicking: clips, flags, materials, craters that repair themselves, what a sound is like from far, day and night. It starts the server when it is off; join at
  `localhost:25610`. A [scene](#scenes-in-the-showcase) shows things together.
  `--op NAME` gives a player the commands that the signs need, `--install FOLDER` copies the client jars to a mods folder, and `--try` first runs what is
  behind every sign and reports what fails.
- Minecraft's EULA: add `--accept-eula` once, if you accept it.
- It runs small files from `.mcfa/lab/`, and adds Fabric API and, with `--bedrock`, Geyser itself. `mcfa lab start --shipped` runs the files of
  `mcfa build` on their own instead, always with Geyser where it exists. Do that once before you give a mod to others.
- `mcfa lab start --with sodium.jar iris.jar pack.zip` puts other mods beside yours, on the server, the client or both, as each of them says, and switches the shader pack on. So you see whether
  they go together before a player does.
- Ports 25610 (Java, only this computer), 25611 (console), 19142 (Bedrock); display `:88`; player `Viewer`, offline.
- It stops only processes it started, and refuses to start without enough free memory or while Gradle runs.
- It is small: the server takes about 430 MB and the client 900 MB. Geyser only starts with `--bedrock`, which needs 1.8 GB in all.
- The client draws 3 frames per second until a command needs a picture. For your own scripts: `lab.wake(seconds)` wakes it.
- `MCFA_LAB=2` in the environment is a second lab next to the first, with its own world, ports (10 higher) and display. Give it to every command. Two of them with a client need about 4 GB.
- `MCFA_LAB_JAVA` points to another Java than the one the lab finds.
- Another version of the game gets a new world. Write commands as in the newest version: the lab translates names of game rules.
- `compare` also measures the overlap of the two shapes. Expect 95% or more. Much less means the pose, size or camera is wrong.
  Glow and sparks around a creature count as shape in the photo, so one that carries light gives 85 to 93%: look at the pictures then.
  `--from YAW PITCH` chooses the camera; a negative pitch looks from below.
- `--at` makes the viewer a spectator, so that it stays there. `mcfa lab cmd "gamemode creative Viewer"` before you `press` or `click` again.
- The client makes no sound at all. For a film with sound: `mcfa lab start --audio` (needs PulseAudio or PipeWire), which sends it to a virtual output that
  nobody hears. `film` then records it by itself; `film --audio` fails when there is none, `film --no-audio` leaves it out.
- `film --slow 3` runs the game three times slower and speeds the film up again. Without a graphics card that is the way to a smooth film. Sounds still play at
  their own speed while the game is slow, so they come out short and hurried: judge sound in a film without `--slow`.
- `film` reports the peak of the sound. `(silent)` means that nothing made a sound, or that the client played it somewhere else.
- `bench [entity] --count N` measures server tick time (mspt) before and after spawning `N` entities, writes JSON under `.mcfa/bench/`,
  and kills spawned entities afterward (unless `--keep`). It averages over all of `--seconds` and fails when the creatures did not come into the world. Use `--fly K` to command `K` entities airborne and `--budget MS` to fail if over budget.
- For scripted in-game tests, use `mcforall.lab.trial` (see `mcfa describe trial`):

```text
from mcforall.lab import trial

t = trial.Trial("my_mob")
e = trial.fresh_entity("my_mod:my_mob", ai=True)
trial.look(e["x"] - 3.0, e["y"] + 1.62, e["z"], (e["x"], e["y"] + 1.0, e["z"]))
trial.click(1)
t.check("takes damage", trial.until(lambda: trial.number("@e[tag=t,limit=1]", "Health") < 20, 3) is not None)
t.check("one in overworld", trial.count_entities("my_mod:my_mob", "overworld") == 1)
raise SystemExit(t.finish())
```

  Minecraft quirks that `trial` handles:
  1. `@e` searches **all dimensions** unless scoped with `execute in minecraft:<dim>` and a location/distance (`trial.count_entities` / `trial.count_all_dimensions`).
  2. Integer `tp` coordinates snap to the **block center (+0.5)** (`trial.tp` formats explicit floats; pass `block_center=True` only when wanted).
  3. Real X11 key and mouse inputs arrive **at least one game tick later** (`trial.click` and `trial.hold` wait `settle_ticks=1` after acting).
  4. A viewer in survival falls, so `trial.look` puts an invisible barrier under it and takes it away at the next `look`.
  5. `data merge entity` loads the creature again and resets what it was doing (a landing, an attack). Do not use it halfway a test;
     heal with `effect give ... minecraft:instant_health`.
- Existing launcher folders (`~/.ATLauncher`, `~/.minecraft`, or `MCFA_LAUNCHERS`) are only read, to save downloads.
- An offline client always logs a few authentication errors (401, Realms). `mcfa lab log client --errors` leaves those out.

## With a phone

This only works on a computer that other devices on the network can reach. Linux on a Chromebook, a virtual machine or a container usually
has an internal address that they cannot: put the server jar on a server elsewhere then, see [install](install.md).

1. Look up the address of this computer on your Wi-Fi, for example 192.168.1.20.
2. `mcfa lab start --only server --phone-host 192.168.1.20`
3. The phone must reach port 19142 on this computer, over **TCP and UDP**.
4. On the phone: Play, Servers, Add server, that address, port 19142. The phone must be signed in to a Microsoft account.

`--raknet` also opens the older Bedrock connection and switches the login check off, for test programs only.

## Scenes in the showcase

A file `showcase/<name>.mcfunction` in the project becomes a stand of its own: what comes first builds it, and every `#> label` is a sign with the commands under it.
A last sign, "Again", runs the first part once more, so let that also take away what an earlier try left behind.
`~ ~ ~` is the middle of the stand, on the ground. The stand gets `# room` blocks to every side (2 to 16), and after `# wait` the rest comes that many seconds later.

```text
# room 7
fill ~-4 ~ ~-4 ~4 ~5 ~4 minecraft:air
mcfa remove @e[tag=pile]
summon my_mod:crate ~ ~ ~ {Tags:["pile"]}
summon my_mod:crate ~ ~1 ~ {Tags:["pile"]}

#> Blow it up
mcfa effect my_mod:fuse ~ ~ ~
# wait 1.5
mcfa effect my_mod:blast ~ ~1 ~
```

The commands are those of the game and of [`/mcfa`](commands.md).
