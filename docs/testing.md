# Tests of your own

`mcfa lab test` knows what any creature should do. What *your* mod is about, only you know: write it down in `tests/*.py` of the project, and `mcfa test` plays it. Every function there is one test, its name says what it is about, and it gets one
thing, `t`.

```text
# tests/beetle.py
def it_opens_its_jaws_before_it_bites(t):
    bite = t.model("beetle").clip("bite")
    t.expect("wide open", bite.at("hit").bone("jaw").turned[0] > 20)

def a_bite_is_felt_and_kills_nobody(t):
    r = t.record("beetle", attack="bite", seconds=3)
    t.expect("it is felt", r.player.lost >= 2)
    t.expect("nobody dies of one", r.player.lowest > 0)

def third_ember_gives_a_lamp(t):
    beetle = t.spawn("beetle")
    for _ in range(3):
        t.use(beetle, "ember")
    t.expect("a lamp for the third", lambda: t.dropped("ember_lamp") == 1)
```

```
mcfa test                       # all of them
mcfa test third_ember beetle    # only these, or all of a file: part of a name will do
mcfa test --times 5             # again and again, for what happens by chance
mcfa test --minecraft all       # in every version of mcfa.toml, or in the one that you name
mcfa test --show third_ember    # plays that one before a client and films it, when a failure makes no sense
mcfa test --measure beetle      # no tests, but numbers about a fight: see below
```

There are three ways to ask something, from fast to slow. Take the first one that can answer it.

- **[In Python](#in-python)**: where a bone is in a clip, what a blow costs, what a mind does next. No game at all.
- **[A recording](#a-recording)**: a creature fights or lives for some seconds or minutes, much faster than in the game. You ask it whatever you like afterwards. It is made once, and again only when something changed that it is about.
- **[Played](#played)**: a player who clicks, gives, talks and hits, for what is about doing things.

The game that the last two need has no window and no client. Nothing in it waits for a clock: it goes on only while a test waits for something, and then as fast as your computer can. It starts with the first test that needs it, in some twenty seconds, and
stays for the next time: then a change is there at once. It stops by itself after ten minutes without tests, or when your computer runs out of memory; `mcfa lab stop` stops it now. The very first time it needs `--accept-eula`.

## In Python

| | |
|---|---|
| `t.model("beetle").clip("bite").at("hit")` | a clip at a mark, or at a second: `.at(0.4)` |
| `.bone("jaw").turned`, `.moved` | degrees and pixels that the clip gives that bone, (x, y, z) |
| `.bone("jaw").at`, `.locator("mouth")` | where it is in the whole model, in pixels; a low z is in front |
| `.seen` | how much of the model there is to see, 0 to 1 |
| `t.effect("dust").seconds`, `.particles`, `.sounds` | how long an effect goes on, how many particles it has at most, and when each sound comes |
| `t.damage("beetle", "bite", armor="iron")` | health that a player loses when every blow of it lands once. 2 is a heart, 20 is all |
| `t.mind("beetle", enemy={"place": (0, 0, 3)}, health=0.2)` | a [mind](mind.md) that thinks here, with a stand-in for the creature |

```text
def it_bites_again_after_a_rest(t):
    m = t.mind("beetle", enemy={"place": (0, 0, 2)})
    t.expect("it bites", m.until(lambda: m.times("attack", "bite"), within=5))
    m.run(10)
    t.expect("not all the time", 2 <= m.times("attack", "bite") <= 4)
```

`enemy=`, `near=` and everything else that you say about the creature have the names of `behavior.Someone` and `behavior.Me`. `m.did` is all that it did, `m.notes` what it said with `me.note`, `m.remembers("name")` what it remembers, and `m.doing` how it
moves now. What it asks the world, such as `me.find`, answers nothing unless you say what: `answers={"find": (3, 0, 3)}`. It walks over flat ground and nobody does anything back, so this finds mistakes in the order of things. How a fight goes, only a
recording can tell.

## A recording

`t.record(name)` lets one live for 20 seconds with a player who walks, circles, stands still and runs off. The server writes down in every tick where it is, what it does, how each bone is turned, who is hurt and by what, and what comes and goes.

```text
def the_storm_is_fair(t):
    r = t.record("dragon", attack="storm", seconds=8, armor="iron")
    t.expect("one storm kills nobody", r.player.worst(8) < 20)
    t.never("it goes through the ground", lambda now: now.high < 0, during=r)
    t.expect("nothing jumps", not r.jerks())

def four_players_all_have_a_fight(t):
    r = t.record("dragon", minutes=3, players=4, health=0.6)
    t.expect("it finishes what it begins", not r.attacks.broken)
    t.expect("it uses all it has", not r.attacks.never)
    t.expect("nobody is left alone", r.players.longest_rest < 20)
```

- **How it begins**: `at=(x, height, z)`, `attack="storm"`, `health=0.3`, `flags=["angry"]`, `numbers={"fed": 2}`. With `attack=` the recording begins when the attack does.
- **Whom it meets**: `players=4`, `armor="iron"`, `armed=True` (they hit back), `way="stand"` and `stand=(0, 12)`, or `calm=True` for nobody. They are not real: they walk, have health and armor, and get up again when they die. `way="me"` is the player of
  the test, with what you gave them.
- **Where**: `land="rough"`, `"narrow"`, `"water"` or `"lava"`, and `where="the_nether"` or `"the_end"`, where it stands on the real island.
- **On the way**: `then={2.5: "damage @s 20 minecraft:generic"}` is a command that the creature does after so many seconds.
- **Chance**: the same `seed` gives the same players and the same land, and nearly the same fight. `times=5` plays it with five, and gives a list: `r.worst(lambda x: x.player.lost)`, `.least(...)`, `.mean(...)`.

What you can ask of it:

| | |
|---|---|
| `r.player`, `r.players[2]` | `.lost`, `.hits`, `.lowest`, `.per_minute`, `.worst(3)` in three seconds, `.by("bite")`, `.longest_rest` |
| `r.attacks` | what it did, in order: each has `.name`, `.at`, `.seconds`, `.lost`, `.hits`. And `.broken`, `.never`, `.longest_rest`, `.per_minute`, `.count("bite")` |
| `r.jerks()` | where a bone, its lean or its place jumps in a way that anybody would see, in words |
| `r.now(2.5)`, `r.moments` | a moment: `now.high`, `.x`, `.y`, `.z`, `.clip`, `.attack`, `.ground`, `.health`, `.apart`, `.flag("angry")`, `.turned("jaw")` and more |
| `r.first(lambda now: now.ground)` | the first moment for which that is so; `.at` is when |
| `r.share(lambda now: now.air)` | for how much of the time, 0 to 1 |
| `r.happened("came", "egg")` | `"hurt"`, `"died"`, `"came"`, `"gone"`, `"effect"`, `"flag"` or `"number"`, with `"at"` in seconds |
| `r.died`, `r.behavior` | when it died; the numbers of `mcfa lab behave` |

With `within=r` and `during=r` the function of `t.expect` and `t.never` gets every moment of the recording. `t.record(beetle)` with what `t.spawn` gave watches one that is in the world already, and the player of the test.

Recordings are kept in `.mcfa/recordings/`. One is played again when the creature changed or anything that it refers to, the scene, the tool, or the version of the game; not for another creature, a picture or a sound. `--fresh` plays all of them again.

**Numbers about a fight.** `mcfa test --measure dragon` needs no tests. It records three minutes with one player at full, 60% and 30% health, and three with four players, and tells how often it attacks, what each attack costs, what it breaks off or never
does, how long somebody is left alone, and where it jerks. What has a `>` deserves a look. `--minutes`, `--players`, `--health`, `--armor`, `--land`, `--where` and `--at X HEIGHT Z` choose another scene.

## Played

- **Every test begins the same**: an empty field at noon, and a player with full health and empty hands who looks to the south. What a test before it left there, or dug away, is gone. Below the grass are 64 blocks of stone, for what digs.
- A function that is no test, but helps others, gets a name with `_` in front: `def _armed(t): ...`.
- **The world**: `t.spawn(name)`, `t.place(block)`, `t.time("night")`, `t.wait(seconds)`, and `t.run("any command")` for all else. Names are those of your mod or of the game; a wrong one is told.
- **The player**: `t.use(who, item)` is a click with the right button, `t.hit(who)` with the left, `t.press(seconds, item, at=who)` holds the right one down. `t.give`, `t.has`, `t.hold`, `t.stand`, `t.health`, `t.suffers("poison")`, and `t.choose("Yes")`
  for a button of a conversation or shop.
- **A creature**: `beetle.health`, `.at`, `.distance`, `.clip` and `.shown`, where a player sees it (both also while it dies), `.there`, `.flag("tame")`, `.number("player.fed")`. With a second value it is set: `boss.flag("angry", True)`.
  `t.hurt(boss, to=0.4)` leaves 40% of its health.
- **What has to be**: `t.expect("what", lambda: ...)` waits until it is true, at most `within` seconds. `t.never("what", lambda: ...)` watches for `during` seconds. `t.count(name)` and `t.dropped(item)` help. An `assert` works too.
- Seconds are those of the game, and most of them cost no time. `time.time()` knows nothing of that: measure with `t.run("time query gametime")`, 20 for each second.

When something fails you read the last things that the test did and how everybody is: `a lamp for the third: after use 'ember' on beetle; beetle: health 8, 1.5 blocks away, player.fed=2; ...`, and of a recording what happened in the seconds before.
All of it: `mcfa describe Play`, `Creature`, `Recording`, `Now`, `Attacks`, `Opponent` and `StandIn`.

## What a test cannot see

- **How it looks.** Without a client nothing is drawn: no model, fog, light, shake of the screen or sound. Take a [photo or film](lab.md) for that. `mcfa lab test --eyes` tries what only a client can tell.
- **A player who walks, jumps, swims or rides** with the keys. For a creature with `b.ride` there is `mcfa lab stress`.
- **What Bedrock players get**: that is `mcfa lab bot`, and a real Bedrock player for how it looks.

In a lab that was started with `mcfa lab start`, `mcfa test` uses what runs there, also its client: then the tests go at the pace of the game. `mcfa lab test` plays them after its own.

A good set is small: one test for each thing that would be a pity to lose, and one for each mistake that you repaired.
