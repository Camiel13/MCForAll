# Status effects and drinks

`mod.status(name, picture)` makes a status effect of your own, for players and for creatures. `inflict=(name, seconds, level)` gives it, wherever that is possible with one of the game: in `item.on`, `block.on`, `rule.on`,
`behavior.on`, `behavior.at`, `behavior.melee` and others. With 0 seconds it takes it away.

```python
from mcforall import fx, item, mod, status

mod.status("frostbite", item.draw("...cc...", "c..cc..c", ".c.cc.c.", "ccccwccc", "cccwcccc", ".c.cc.c.", "c..cc..c", "...cc...", c="#8fdcff", w="#ffffff"), title={"en_us": "Frostbite", "nl_nl": "Bevriezing"},
           changes={"speed": -0.15, "jump": -0.2}, does=[                           # for each level
    status.on("start", sound="block.powder_snow.place"),
    status.on("every", every=2, damage=1, effect=fx.burst("flake", "#d8f4ff", 8)),
    status.on("end", inflict=("speed", 3))])

mod.status("blessed", item.draw("...yy...", "...yy...", ".yyyyyy.", ".yywwyy.", "...yy...", "...yy...", "...yy...", "...oo...", y="#ffd860", w="#fff6c8", o="#c89030"), bad=False, milk=False,
           changes={"health": 4, "damage": 0.25}, does=status.on("hit", to="self", heal=1))          # who has it drinks life out of its blows

def flask(color):
    return item.draw("..bb..", "..gg..", ".gccg.", "gcwccg", "gccccg", ".gggg.", b="#8a6a48", g="#b8c8d0", c=color, w="#ffffff")

mod.item("frost_flask", flask("#58c8ff"), stack=16, recipe=item.recipe("snowball", "snowball", "glass_bottle"), does=[
    item.on("used", throw="itself", speed=20, cost=1, sound="entity.splash_potion.throw"),
    item.on("landed", radius=3, inflict=("frostbite", 8), effect=fx.burst("flake", "#a8e8ff", 40), sound="block.glass.break")])

mod.item("frost_arrow", item.draw("......cc", ".....ccc", "....scc.", "...s....", "..s.....", "ws......", "www.....", ".ww.....", c="#8fdcff", s="#8a6a48", w="#e8e8f0"), arrow=True,
         recipe=item.recipe(" i ", " a ", " i ", i="ice", a="arrow", count=2), does=item.on("landed", inflict=("frostbite", 5, 2), sound="block.glass.hit"))

mod.item("warm_tea", flask("#d08a40"), drink=True, leaves="glass_bottle", stack=16, recipe=item.recipe("sweet_berries", "honey_bottle"),
         does=item.on("eaten", inflict=[("frostbite", 0), ("blessed", 30)]))

# tests/cold.py
def a_flask_and_tea(t):
    cow = t.spawn("cow", z=4)
    t.press(0.1, "frost_flask", at=cow)
    t.expect("the cow is cold", lambda: t.suffers("frostbite", cow))
    t.run(f"mcfa inflict @a {t.mod.id}:frostbite 60")
    t.press(2.5, "warm_tea")
    t.expect("tea helps", lambda: not t.suffers("frostbite") and t.suffers("blessed"))
```

`/mcfa inflict @s my_mod:frostbite 30 2` gives it for 30 seconds at level 2, and `/mcfa inflict @s` says what you have.

- **What it changes** goes with the level: `speed`, `jump`, `damage`, `swings`, `size`, `gravity` and `mining` are parts of what it was, `health`, `armor`, `steady`, `falls` and `reach` are so much more.
- **What it does** is a list of `status.on(...)`: at the start, every so many seconds, at the end, and when who has it hits or is struck. `damage` and `heal` there go with the level as well.
- **It goes away** in time, at a death, with milk (unless `milk=False`) and with `inflict=(name, 0)`. It stays through leaving the server.
- **What players see**: with the mod on Java its picture and time, below the effects of the game. Bedrock players, and Java players without the mod, read its name and time above the hotbar; on Bedrock the picture stands in that line.

## Drinks, bottles to throw, and arrows

- `drink=True` makes an item that is drunk, also by who is not hungry. `item.on("eaten", ...)` says what comes of it, and `leaves="glass_bottle"` what is left.
- `throw="itself"` with `cost=1` throws the item away, and `item.on("landed", ...)` says what happens where it comes down: with `radius` to everyone around, else to whom it hits. For Bedrock players a snowball flies.
  `landed` also counts for anything else that the item throws, such as the arrows of a bow of your own.
- `arrow=True` lets bows and crossbows of the game shoot it. The game of Bedrock players only draws a bow for who also carries an ordinary arrow.
