# The test lab

A test world on its own server, and a real Java client on a hidden display. It needs Xvfb, the Java of that [version](versions.md)
(21 or 25), and the runtime, which is part of what you installed. Only in a copy of the source you build it first: `cd runtime && ./gradlew build`. The first start downloads the game from Mojang, Fabric and Modrinth into `.cache/`.

```
mcfa lab start                 # builds the project, starts server and client (--only server, --fresh for a new world,
                               #   --also ../other for more projects at once, --bedrock for Geyser, --minecraft 1.21.4)
mcfa lab start --world hall    # an empty world with a corridor, to show things: see "The hall"
mcfa lab stand den --of wolf   # there: a platform with a wolf on it, and then `mcfa lab shot den --stand den`
mcfa lab reload                # after a change: what runs becomes the new one in two seconds (--watch: after every change of a file)
mcfa lab restart               # for what reload cannot do: builds again and starts the same things; the world stays
mcfa lab status                # what runs, and the free memory
mcfa lab cmd "summon my_mod:wolf 0 -60 5" "mcfa play @e[type=my_mod:wolf] bite"
mcfa lab shot front --at 0 -59 9 180 10     # photo from x y z, yaw, pitch
mcfa lab shot bite --of wolf --clip bite --times 0.2 0.4    # portrait of one entity, at these moments of a clip
mcfa lab press w --seconds 2                # hold a key; mcfa lab click left|right for the mouse
mcfa lab compare wolf --clip walk --times 0 0.3 0.6     # preview above, game below, from the same camera
mcfa lab film fight --seconds 4 --slow 2 --do "0.5:mcfa play @e[type=my_mod:wolf] bite"     # .mp4 + contact sheet; sound after `start --audio`
mcfa lab behave wolf                                   # lets it fight on flat and rough land, and says what a player would notice
mcfa lab bench wolf --count 5 --seconds 10             # server mspt before/after spawning N entities
mcfa lab test                  # tries everything in the mod and reports what is wrong
mcfa lab showcase --op NAME    # a world to walk through, with signs to click for everything in the mod
mcfa lab world FOLDER          # the mod and a world to play in, in somebody's own game: see install.md
mcfa lab view                  # what the client knows: class, place, hitbox, vehicle and clip of every entity
mcfa lab log client --errors
mcfa lab stop                  # `--discard`: quicker, without saving the world, so the next start makes a new one
```

## What the commands do

- `test` tries all entities, clips, flags, effects and fogs of the running mods: do they appear with their size, fall, fly, land, die, and leave nothing behind.
  Run it after every change, with `mcfa lab reload` before it. `mcfa lab test wolf` does one entity. The game runs at twice its speed meanwhile; `--speed 1` when a check only fails now and then. It cannot see how things look: open a photo or a film for that.
- `test` also plays the [tests of your own](#tests-of-your-own).
- `reload` changes the mod while the game goes on: see [below](#a-change-while-the-game-runs).
- `stress` throws keys, commands, blows, getting off and logging out at a creature with `b.ride`, at random. `--seed` repeats a run.
- `bot` joins as a Bedrock player without a screen and checks what arrives: the pack byte for byte, entities with their hitbox, poses, particles, fog, screens, buildings, what villagers sell. It needs
  Node.js and `mcfa lab start --only server --raknet`, and downloads its library once.
- `showcase` makes a path with a stand for every creature, thing, effect, sound and fog of the project (and of `--also ../other`), so that a person can try it all
  by clicking, in [the hall](#the-hall) or with `--world flat` on grass: clips, flags, materials, craters that repair themselves, what a sound is like from far, day and night. It starts the server when it is off; join at
  `localhost:25610`. A [scene](#scenes-in-the-showcase) shows things together.
  `--op NAME` makes a player operator, before the server starts or once they are on it, `--install FOLDER` copies the client jars, with everything they need inside, to a mods folder, and `--try` first runs what is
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
- `--at` makes the viewer a spectator, so that it stays there. No creature attacks a spectator, and it counts as nobody who hurt or killed something. Also in creative no creature hunts it, whatever `hunt()` says: for a film of a fight, `--do "0:gamemode survival Viewer"`.
  Back to normal: `mcfa lab cmd "gamemode creative Viewer"` before you `press` or `click` again.
- The client makes no sound at all. For a film with sound: `mcfa lab start --audio` (needs PulseAudio or PipeWire), which sends it to a virtual output that
  nobody hears. `film` then records it by itself; `film --audio` fails when there is none, `film --no-audio` leaves it out.
- `film --slow 3` runs the game three times slower and speeds the film up again. Without a graphics card that is the way to a smooth film. Sounds still play at
  their own speed while the game is slow, so they come out short and hurried: judge sound in a film without `--slow`.
- `film` reports the peak of the sound. `(silent)` means that nothing made a sound, or that the client played it somewhere else.
- `bench [entity] --count N` measures server tick time (mspt) before and after spawning `N` entities, writes JSON under `.mcfa/bench/`,
  and kills spawned entities afterward (unless `--keep`). It averages over all of `--seconds` and fails when the creatures did not come into the world. Then it says how many pigs of the game one of them costs the server:
  milliseconds differ per computer, that number hardly does. With few creatures there is nothing to compare, so take `--count 50`. `--no-pigs` leaves it out. Use `--fly K` to command `K` entities airborne and `--budget MS` to fail if over budget.
- Existing launcher folders (`~/.ATLauncher`, `~/.minecraft`, or `MCFA_LAUNCHERS`) are only read, to save downloads.
- An offline client always logs a few authentication errors (401, Realms). `mcfa lab log client --errors` leaves those out.

## How it behaves

`mcfa lab behave wolf` lets a creature fight for a minute with a player who walks, circles, stands still and runs off, the same way every time. The server writes down where it is and what it does, and the command says in
numbers what somebody who plays would notice. What is worth a look has a `>` in front, with what usually causes it.

```text
$ mcfa lab behave wolf --land rough
wolf, rough: 60 s, 3.4 blocks per second, at most 17 from the middle
    22 attacks per minute (bite 11, pounce 11), 13 hits, usually 4.2 blocks from the player, 2.4 s from one to the next, at most 6.5
  > a wing, tail or neck in a block: 14% (at most 12)
        it is much wider than its hitbox
  .mcfa/behave/wolf_rough.png
```

- The picture is a map of its way: blue on the ground, orange in the air, red where it stood still while the player was out of reach.
- `--land flat|rough|narrow|water|lava|both` is the ground (`narrow`: towers and walls, for wings), `--seed 2` another land and another player, `--count 5` a group, `--calm` no enemy, `--seconds 120` longer.
- `--armed` lets the player hit back, for what it does when it is hurt.
- `--players 4` gives it four players at once, and says what each of them gets: whether a boss is a match for a group, and does not forget anybody.
- `--film` also films it from behind, at the usual speed. It needs the client.
- Compare before and after a change with the same `--seed`. One minute says little about something rare: try a few seeds.
- It cannot see whether a fight is fun, or whether an animation looks right.

## A change while the game runs

`mcfa lab reload` checks the project and gives the running game what is different. Creatures that changed leave the world for a moment and come back as the game had saved them: same place, health, name, owner, flags and
numbers. With a change of their health or speed they get all of the new. With `mcfa lab reload --watch` in a second terminal it happens at every save.

| What you changed | |
|---|---|
| models, textures, clips, hitboxes, seats, behavior, health, speed, voice, drops | at once |
| effects, sounds, fogs, items, recipes, loot, names; new ones too | at once. What players carry becomes the new kind |
| how a block looks, what it does, makes and drops | at once |
| a plan of a structure | the next time that somebody puts it down |
| a new creature or block, or one less; the hardness, shape, light and stages of a block; `solid` scenery; where something lives or lies in new land | after `mcfa lab restart` |

It says itself what needs a restart, and a photo or test of a lab that is older than the project ends with a note about it. What is lost: who somebody was fighting, a clip that was playing, and who sat on whom.

**Bedrock players** meet the new behavior at once. New looks and sounds come with the pack, which they get when they join again. Geyser learns only at its start how many clips, flags and variants a creature has and
what items are, so a change in those needs a restart for them; the command says so.

**Who plays along with a game of their own**, as in a showcase, has the files that they installed: the behavior is new, the looks are not until they install the new client file and start their game again.

Only the lab can do this. A finished mod reads its file once, and has no command for it.

## Tests of your own

`mcfa lab test` knows what any creature should do. What *your* mod is about, only you know: write it down in `tests/*.py` of the project. Every function there is one test, its name says what it is about, and it gets one thing, `t`:

```text
# tests/beetle.py
def third_ember_gives_a_lamp(t):
    beetle = t.spawn("beetle")
    for _ in range(2):
        t.use(beetle, "ember")
    t.expect("two are not enough", t.dropped("ember_lamp") == 0)
    t.use(beetle, "ember")
    t.expect("a lamp for the third", lambda: t.dropped("ember_lamp") == 1)

def it_flees_when_hurt(t):
    beetle = t.spawn("beetle")
    t.hit(beetle)
    t.expect("it ran away", lambda: beetle.distance > 3, within=8)
```

`mcfa lab test` plays them after its own, `mcfa lab test --own` plays only these, and `mcfa lab test third_ember_gives_a_lamp` only that one (or `beetle` for the whole file). Change something, `mcfa lab reload`, and again.

- **Every test begins the same**: an empty field at noon, and a player with full health and empty hands who looks to the south. What a test before it left there, or dug away, is gone. Below the grass are 64 blocks of stone, for what digs.
- A function that is no test, but helps others, gets a name with `_` in front: `def _armed(t): ...`.
- The game runs twice as fast meanwhile; `--speed 1` is as usual. `t.wait` and `within=` know that, `time.time()` does not: measure how long something takes with `t.run("time query gametime")`, 20 for each second.
- **The world**: `t.spawn(name)`, `t.place(block)`, `t.time("night")`, `t.wait(seconds)`, and `t.run("any command")` for all else. Names are those of your mod or of the game; a wrong one is told.
- **The player**, with a real mouse: `t.use(who, item)` is a click with the right button, `t.hit(who)` with the left, `t.press(seconds, item, at=who)` holds the right one down. `t.give`, `t.has`, `t.hold`, `t.stand`, `t.health`, `t.suffers("poison")`, and `t.choose("Yes")` for a button of a conversation or shop.
- **A creature**: `beetle.health`, `.at`, `.distance`, `.clip` and `.shown`, where a player sees it (both also while it dies), `.there`, `.flag("tame")`, `.number("player.fed")`. With a second value it is set: `boss.flag("angry", True)`. `t.hurt(boss, to=0.4)` leaves 40% of its health.
- **What has to be**: `t.expect("what", lambda: ...)` waits until it is true, at most `within` seconds. `t.never("what", lambda: ...)` watches for `during` seconds. `t.count(name)` and `t.dropped(item)` help. An `assert` works too.

When something fails you read the last things that the test did and how everybody is: `FAIL a lamp for the third: after use 'ember' on beetle; beetle: health 8, 1.5 blocks away, player.fed=2; ...`.
All of it: `mcfa describe Play`, `mcfa describe Creature`. What it looks like it cannot see: take a photo or a film for that.

## A trial of your own

A script that does everything itself, outside a project, uses `mcforall.lab.trial` (see `mcfa describe trial`):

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

## The hall

There are two worlds. `flat` (what `start` takes) is endless grass, for whatever walks, digs, flies or falls: `test`, `stress`, `bot` and `bench` need it. `hall` is for looking: there is nothing in it but
a corridor, with a platform at its side for each thing, so that photos and films all have the same quiet background. `mcfa lab restart --world hall` goes from one to the other, and both keep what is in them.

```
mcfa lab start --world hall
mcfa lab stand den --of wolf wolf cub              # a platform that fits them, in a row, standing still, looking at the corridor
mcfa lab stand den --do "mcfa play @e[tag=den] bite"             # what --of puts there has the name of the stand as tag
mcfa lab stand tower --room 12 --height 20 --do "fill ~-2 ~ ~-2 ~2 ~18 ~2 stone" "setblock ~ ~19 ~ lantern"
mcfa lab shot den --stand den                      # the camera finds its own place; --from YAW PITCH looks from elsewhere
mcfa lab film tower --stand tower --seconds 4 --do "1:mcfa effect my_mod:blast ~ ~8 ~"
mcfa lab stand                                     # what stands there, and where; with --json for a program
mcfa lab stand den --clear                         # an empty platform again; --remove takes it away
```

- No coordinates are needed. A stand gets the first free place, the corridor grows with it, and `~ ~ ~` in `--do` is the middle of its floor. `^ ^ ^3` is three blocks towards the corridor.
- `--room` is the number of blocks from the middle to every side (2 to 32), `--height` how high the things on it are (1 to 64), which the camera needs to know.
- Invisible walls stand around the corridor and every platform, at least 5 blocks high and without a roof, so nothing walks or rolls off. What flies can get over them.
- Behind the gate are signs with what helps while testing: netherite, weapons, food, buckets, blocks, effects, survival and creative, time, weather, slow motion, a dummy and enemies to fight. There is also
  water to swim in. A program runs them with `mcfa lab cmd "execute as NAME run function mcfa_tools:netherite_set"`; the other names are the words on the signs.
- Stands are for now: `start --fresh` and `showcase` begin the hall again. What has to come back every time is a [scene](#scenes-in-the-showcase).
  After `showcase`, its own stands work with `--stand` too, by the name above them: `mcfa lab shot wolf --stand wolf`.
- `shot --of` and `compare` work here as well, on a platform of their own far away from the corridor.
- The names in the air are not in photos and films of a stand. Bedrock players never see them, and read them on a sign beside each platform.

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
`~ ~ ~` is the middle of the stand, on the ground. The stand gets `# room` blocks to every side (2 to 32, on grass 16) and is `# height` blocks high for the camera and the name above it (6 without it), and after `# wait` the rest comes that many seconds later.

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
