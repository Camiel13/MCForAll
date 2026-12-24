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
        t.expect("a medal" if tenth else "nothing yet", lambda: t.dropped("medal") + t.has("medal") == tenth, within=3)


def a_place_slows_who_comes_in(t):
    t.stand(25, 25)
    t.expect("counted", lambda: t.number("score.visits") == 1)
    t.never("counted again while they stand there", lambda: t.number("score.visits") > 1, during=2)


def the_first_diamond_only(t):
    t.give("diamond")
    t.expect("the first", lambda: t.number("score.first_got_diamond") == 1)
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
| `day`, `night`, `every` | | about nobody: for all players who are there |
| `when` | | the moment that `when=` becomes true, for each player when it is about a `score.` or `team.` |

- **Where**: `dimension`, `biome`, `structure` and `area` work with every event: `rule.on("kill", of="blaze", structure="fortress")`. With `enter` and `leave` they are the place itself. A structure counts where the game built it in new land, not where
  `/place template` or a player put it.
- **For whom**: who did it, `to="team"`, or `to="all"`. Numbers with `score.` and `team.` are always those of who did it; when nobody did, everyone's.
- **Only once**: `first=True` is per player and stays. It is the number `score.first_...`; `/scoreboard players reset <player> my_mod.first_join` makes it new again. `cooldown` is per player too, until the server stops.
- `run` is one command, as who did it or as the server, however many players it is for: use `@a` in it.
- `mod.rules` may stand in more than one file. Numbers: see [numbers of a player, a team and the server](world.md#numbers-of-a-player-a-team-and-the-server).

The server does all of it, so Bedrock players get the same. `mcfa lab test rules` lets those happen that one player can do in the lab.
