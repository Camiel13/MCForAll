# Advancements

`mod.advancement(name, title, text, icon)` adds one to the page of advancements (L). Its picture is an item or block, of this mod or of the game, or a creature of this mod.

```python
from mcforall import Model, behavior as b, block, item, mat, mod, rule

mod.item("troll_tooth", item.draw(".ww.", ".ww.", ".wy.", "..y.", w="#efe9d6", y="#c9b98a"))
mod.block("gate", mat.stone("#6d6a75"), does=[block.on("used", item="troll_tooth", use="consume", earn="opened")])
m = Model("troll")
m.bone("body").box((14, 18, 10), mat.color("#5d7a4a"), center=(0, 9, 0))
mod.entity("troll", m, width=1, height=1.2, health=8, drops=[b.drop("troll_tooth")], behavior=[b.wander()])

# A page of its own: the first one has no parent, and everybody has it from the start
mod.advancement("trolls", "Trolls", "Something lives under the bridge", icon="troll", background="mossy_cobblestone")
mod.advancement("first_blood", "First Blood", "Beat a troll", icon="iron_sword", parent="trolls")
mod.advancement("slayer", {"en_us": "Troll Slayer", "nl_nl": "Trollenjager"}, {"en_us": "Beat 5 trolls", "nl_nl": "Versla 5 trollen"}, icon="troll_tooth", when="score.trolls>=5", parent="first_blood", frame="challenge")
mod.advancement("opened", "Who Goes There?", "Open the gate", icon="gate", parent="first_blood", frame="goal", hidden=True)
# On a page of the game, for a thing of the game
mod.advancement("full_pockets", "Full Pockets", "Get an emerald", icon="emerald", parent="adventure/root")

mod.rules(
    rule.on("kill", of="troll", add="score.trolls", earn="first_blood"),
    rule.on("got", of="emerald", earn="full_pockets"),
    rule.on("earned", of="slayer", drop=b.drop("golden_apple", (3, 3)), say="The bridge is yours"),        # a reward
    rule.on("earned", of="story/mine_diamond", add="score.trolls"),                                       # one of the game counts too
)

# tests/advancements.py
def five_trolls(t):
    t.expect("the page is there from the start", lambda: t.earned("trolls"))
    for i in range(5):
        t.hurt(t.spawn("troll", still=True), amount=100)
        t.expect("counted", lambda: t.number("score.trolls") == i + 1)
    t.expect("both", lambda: t.earned("first_blood") and t.earned("slayer"))
    t.expect("the reward", lambda: t.has("golden_apple") == 3 and t.reads("The bridge is yours"))


def the_gate(t):
    t.use(t.place("gate"), "troll_tooth")
    t.expect("opened", lambda: t.earned("opened"))
```

- **How somebody gets it**: with `when=` a condition on numbers, as in [rules](rules.md); one such as `"score.trolls>=5"` shows how far they are, 3/5, up to 100. Or something gives it: `earn="name"` works in `rule.on`, `b.on`, `b.choice`,
  `item.on` and `block.on`. An advancement of the game goes by its folder: `earn="story/mine_diamond"`; `mcfa names diamond` finds them.
- **What comes of it**: `rule.on("earned", of=...)`, for one of this mod or of the game. Without `of` it is about every advancement, but not about recipes.
- **`frame`**: "task", "goal" or "challenge". `hidden`: only seen by who has it. `quiet`: without a message.
- `/advancement grant` and `revoke` know them too.

## What Bedrock players get

A message at the top of their screen, with the title in the language of the server's file: English. The pages are lists of text, which they open with `/geyser advancements`. They do not see the pictures, and what they earn does
not go to the achievements of their own account.
