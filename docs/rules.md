# Rules for a whole mod

A creature, an item and a block each say what happens to them. What belongs to none of those goes in `mod.rules(rule.on(...), ...)`: a player joins, dies, kills or gets something, comes into a place, it becomes night, a number is
reached. What is done then has the same words as in [`b.on`](world.md#when-this-happens-do-that) and [`block.on`](blocks.md).

```python
from mcforall import behavior as b, fx, item, mod, rule

mod.item("guide", item.draw("bbb", "bpb", "bbb", b="#7a4a2a", p="#e8dcc0"), lore="Ten zombies before the third night")
mod.item("medal", item.draw(".g.", "ggg", ".g.", g="#f2cf63"))

mod.rules(
    rule.on("join", first=True, drop="guide"),                                       # once for every player
    rule.on("kill", of="zombie", add="score.zombies"),
    rule.on("kill", of="zombie", when="score.zombies==9", drop="medal"),             # the tenth: what fits is settled before the number changes
    rule.on("broken", of="#logs", chance=0.05, drop=b.drop("apple", (1, 2))),
    rule.on("got", of="diamond", first=True, sound="entity.player.levelup"),
    rule.on("enter", area=((20, -64, 20), (30, 100, 30)), inflict=("slowness", 5), add="score.visits"),
    rule.on("enter", dimension="the_nether", first=True, to="all", sound="entity.wither.spawn"),
    rule.on("night", add="world.nights"),
    rule.on("when", when="world.nights>=3", run="weather thunder"),                  # once, at the moment that it becomes true
    rule.on("every", every=5, when="score.visits>=1", dimension="overworld", effect=fx.burst("smoke", "#6a4f8a", 6)),
)

# tests/rules.py
def the_tenth_zombie_gives_a_medal(t):
    t.number("score.zombies", 8)
    for tenth in (False, True):
        t.hurt(t.spawn("zombie", still=True), amount=100)
        t.expect("a medal" if tenth else "nothing yet", lambda: t.dropped("medal") == tenth, within=3)


def a_place_slows_who_comes_in(t):
    t.stand(25, 25)
    t.expect("counted", lambda: t.number("score.visits") == 1)
    t.never("counted again while they stand there", lambda: t.number("score.visits") > 1, during=2)


def the_first_diamond_only(t):
    t.give("diamond")
    t.expect("the first", lambda: t.number("score.first_got_diamond") == 1)


def a_thunderstorm_is_no_night(t):
    t.time("noon")
    t.wait(1)
    nights = t.number("world.nights")
    t.run("weather thunder")
    t.never("counted as a night", lambda: t.number("world.nights") > nights, during=8)
    t.time("night")
    t.expect("the night is", lambda: t.number("world.nights") == nights + 1)
    t.run("weather clear")
```

## When

| Event | `of=` | |
|---|---|---|
| `join`, `back` | | a player comes on the server; stands up again after dying |
| `die`, `kill` | creatures, `"players"` | `die`: who killed them |
| `got` | items | has more of it than a moment ago: picked up, bought, made, or taken out of a chest again |
| `made` | items | took it out of a crafting table, furnace or shop |
| `used` | items | with success, as the game counts it; an item of a mod at every click |
| `broken`, `placed` | blocks | by a player |
| `enter`, `leave` | | a place, see below. Who joins inside it was there already |
| `day`, `night`, `every` | | about nobody: for all players who are there; who joins later has missed it. Night is by the clock, from 12542 to 23460: a thunderstorm is none |
| `when` | | the moment that `when=` becomes true, for each player when it is about a `score.` or `team.` |

- **Where**: `dimension`, `biome`, `structure` and `area` work with every event: `rule.on("kill", of="blaze", structure="fortress")`. With `enter` and `leave` they are the place itself. A structure counts where the game built it in new land, not where
  `/place template` or a player put it.
- **For whom**: who did it, `to="team"`, or `to="all"`. Numbers with `score.` and `team.` are always those of who did it; when nobody did, everyone's.
- **An effect at a player goes along with them**, for `day`, `night`, `every`, `when` and all that happens where they are. So a sound that is a little longer than `every` and flows into the next
  one is the air of a place: `rule.on("every", every=8, dimension="the_end", effect=fx.hum(sound.noise(10, 140, 700, loud=1), blend=2, volume=0.3))`.
- **Only once**: `first=True` is per player and stays. It is the number `score.first_...`; `/scoreboard players reset <player> my_mod.first_join` makes it new again. `cooldown` is per player too, until the server stops.
- `run` is one command, as who did it or as the server, however many players it is for: use `@a` in it.
- **What it can do more** than an item or a block: `say` a line, `take` an item away, bring somebody somewhere with `go=(x, y, z)` and `go="back"`, put them in a `team`, and choose only who has the most of something: `best`.
- `mod.rules` may stand in more than one file. Numbers: see [numbers of a player, a team and the server](world.md#numbers-of-a-player-a-team-and-the-server).

## What players see of it

Texts in `say`, `rule.board`, `rule.bar` and `b.talk` may have numbers in them. A board and a bar follow them by themselves, for each player their own.

| In a text | |
|---|---|
| `{score.tasks}` `{team.points}` `{world.left}` | the number |
| `{time world.left}` | as minutes and seconds, 1:05 |
| `{best score.points}` | the names of who has the most, of all who are on the server; `-` when all have 0 |
| `{player}` | the name of the player that it is about |

- `rule.board(title, line, ...)` is a list at the side. A line made with `rule.line(text, when=...)` is only there under its condition, and a board without lines is not there. A player sees one at a time: the first that fits.
- `rule.bar(text, value, most)` is a bar at the top.
- Words in the middle of the screen are an effect, `effect=fx.title("Go!")`, and have no numbers in them.

## Tasks in steps

One number says how far a player is. Creatures, rules and the list at the side all look at it.

```python
from mcforall import Model, behavior as b, item, mat, mod, rule

mod.item("letter", item.draw("wwwwww", "wrwwrw", "wwrrww", "wwwwww", w="#efe6cf", r="#b0413a"))
mod.item("oath_ring", item.draw(".gg.", "g..g", "g..g", ".gg.", g="#e8c04a"))


def person(name, robe, *talks):
    m = Model(name)
    m.bone("body").box((8, 12, 5), mat.color(robe), center=(0, 10, 0))
    m.bone("head", (0, 16, 0)).box((8, 8, 8), mat.color("#c99a76"), center=(0, 20, 0))
    mod.entity(name, m, width=0.7, height=1.5, health=20, behavior=list(talks))


person("miller", "#d8c9a8",
       b.talk("Vermin in my flour! Will you help?", b.choice("I will", set=("score.quest", 1)), b.choice("No"), when="score.quest==0"),
       b.talk("{score.vermin} of 3. Go on!", b.choice("Yes, yes"), when="score.quest==1"),
       b.talk("Well done, {player}. Bring this to the smith.", b.choice("I will", set=("score.quest", 3), drop="letter"), when="score.quest==2"),
       b.talk("Good flour, these days."))
person("smith", "#5a5f66",
       b.talk("What have you there?", b.choice("A letter", cost="letter", set=("score.quest", 4), drop="oath_ring", say="The task is done"), when="score.quest==3"),
       b.talk("I am busy."))

mod.rules(
    rule.on("kill", of="silverfish", when="score.quest==1", add="score.vermin"),
    rule.on("when", when="score.quest==1 & score.vermin>=3", set=("score.quest", 2), sound="entity.player.levelup"),
    rule.board("Tasks",
               rule.line("Vermin {score.vermin}/3", when="score.quest==1"),
               rule.line("Go back to the miller", when="score.quest==2"),
               rule.line("The letter is for the smith", when="score.quest==3")),
)

# tests/quest.py
def from_the_miller_to_the_smith(t):
    miller = t.spawn("miller", still=True)
    t.use(miller)
    t.choose("I will")
    t.expect("the list is there", lambda: t.reads("Vermin 0/3"))
    for i in range(3):
        t.hurt(t.spawn("silverfish", x=3, still=True), amount=100)
        t.expect("counted", lambda: t.number("score.vermin") == i + 1)
    t.expect("the next step", lambda: t.reads("Go back to the miller"))
    t.use(miller)
    t.choose("I will")
    t.expect("the letter is there", lambda: t.dropped("letter") == 1)
    smith = t.spawn("smith", x=-3, still=True)
    t.use(smith, "letter")
    t.choose("A letter")
    t.expect("it is over", lambda: t.number("score.quest") == 4 and t.has("letter") == 0 and t.reads("The task is done"))
```

## A small game

A game is a number of the server that is 0 or 1, and one more for the time. Those who play have a number that says so, and `to="score.playing==1"` is all of them.

```python
from mcforall import behavior as b, block, fx, item, mat, mod, rule

SECONDS = 60
mod.item("cup", item.draw("g.gg.g", "gggggg", ".gggg.", "..gg..", ".gggg.", g="#f0c648"))
mod.block("sign_up", mat.color("#4a7d5a"), does=[block.on("used", when="world.game==0", set=("score.playing", 1), say="You play along")])
mod.block("gong", mat.metal("#c9a13b"), does=[
    block.on("used", when="world.game==0 & score.playing==1", set={"world.game": 1, "world.left": SECONDS}, sound="block.bell.use")])

OVER = "world.game==1 & world.left<=0"
mod.rules(
    # It begins: everybody who plays goes to the field, with nothing
    rule.on("when", when="world.game==1", to="score.playing==1", set=("score.points", 0), go=(40.5, -60, 40.5), effect=fx.title("Catch them!"), say="Who hits the most chickens?"),
    # While it goes on
    rule.on("every", every=1, when="world.game==1", add=("world.left", -1)),
    rule.on("every", every=2, when="world.game==1", to="score.playing==1", summon="chicken", most=8),
    rule.on("kill", of="chicken", when="world.game==1 & score.playing==1", add="score.points", sound="entity.experience_orb.pickup"),
    # It is over
    rule.on("when", when=OVER, to="score.playing==1", best="score.points", drop="cup", effect=fx.title("You won!")),
    rule.on("when", when=OVER, to="score.playing==1", go="back", set=("score.playing", 0), say="The winner: {best score.points}"),
    rule.on("when", when=OVER, set=("world.game", 0)),
    rule.bar("{time world.left}", "world.left", SECONDS, color="yellow", when="world.game==1 & score.playing==1"),
    rule.board("Chickens", "You: {score.points}", "First: {best score.points}", when="world.game==1 & score.playing==1"),
)

# tests/catch.py
def a_whole_round(t):
    t.use(t.place("sign_up", x=-1))
    t.expect("told", lambda: t.reads("You play along"))
    t.use(t.place("gong", x=1))
    t.expect("the time and the list are there", lambda: t.reads("0:5") and t.reads("You: 0"))
    t.expect("chickens come", lambda: t.count("chicken") >= 2, within=8)
    t.hurt(t.spawn("chicken", x=42, z=43, still=True), amount=100)
    t.expect("a point", lambda: t.reads("You: 1") and t.reads("First: Viewer"))
    t.number("world.left", 1)
    t.expect("the cup", lambda: t.has("cup") == 1)
    t.expect("all is as it was", lambda: t.number("world.game") + t.number("score.playing") == 0 and not t.reads("You: 1"))
```

- What fits is settled before anything changes, so all three rules of `OVER` happen, whichever comes first.
- With teams: `team=("red", "blue")` at the start puts everybody in the smallest, `add="team.points"` counts for all of them, and `best="team.points"` gives the prize to the whole team.
- Somebody who leaves in the middle still plays when they come back. `rule.on("join", when="world.game==0", set=("score.playing", 0))` cleans up after a game that they missed.

## Good to know

The server does all of it, so Bedrock players get the same: the list, the bars, the chat and the titles are those of the game. `mcfa lab test rules` lets those happen that one player can do in the lab.
