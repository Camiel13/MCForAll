"""Tests that a mod brings itself: what has to happen in *this* mod, played by a real player in the lab.

They stand in `tests/*.py` of the project. Every function there whose name does not begin with _ is one test, and gets a Play: `def third_gift_gives_a_lamp(t): ...`.
"""
import functools
import importlib.util
import inspect
import math
import re
import sys
import time
import traceback
from pathlib import Path

from ..behavior import ATTACKS
from ..errors import McfaError
from ..names import near
from . import alone, behave, lab, trial
from . import record as recording

G = lab.GROUND
SPEED = 1.0                                            # how many times as fast as usual the game runs
ALL = "container.*"
enter = None                                           # how the world gets there when the first test needs it: `mcfa test` gives this


class NoWorld(Exception):
    """The game cannot come, so no test can go on."""


def _world(f):
    """For what needs the game. The first thing of a test that does brings its empty field."""
    @functools.wraps(f)
    def there(self, *a, **k):
        self._begin()
        return f(self, *a, **k)
    return there


class Creature:
    """One that a test put in the world."""

    def __init__(self, play: "Play", kind: str, tag: str, wide: float, high: float):
        self._play, self.kind, self._tag, self._wide, self._high = play, kind, tag, wide, high
        self.selector = f"@e[tag={tag},limit=1]"
        self._last: list[float] = []                       # where it was seen last

    def __repr__(self) -> str:
        return self.kind.split(":")[1]

    @property
    def there(self) -> bool:
        """Whether it is still in the world, alive."""
        return trial.passed(f"execute if entity {self.selector}") and not self.health <= 0

    @property
    def health(self) -> float:
        """What is left of its health; 0 when it is gone."""
        n = trial.number(self.selector, "Health")
        return 0.0 if math.isnan(n) else n

    @property
    def at(self) -> list[float]:
        """Where its feet are, [x, y, z], or an empty list when it is gone or dying."""
        here = trial.place(self.selector)
        self._last = here or self._last
        return here

    @property
    def distance(self) -> float:
        """Blocks between it and the player."""
        here = self.at
        return math.dist(here, trial.place(lab.VIEWER)) if here else math.inf

    def _drawn(self) -> "dict | None":
        """This one as the client draws it, also while it dies."""
        here = self.at or self._last or trial.place(lab.VIEWER)
        seen = [e for e in lab.client_view()["entities"] if e["type"] == self.kind and "base" in e]
        return min(seen, key=lambda e: math.dist((e["x"], e["y"], e["z"]), here)) if here and seen else None

    @property
    def shown(self) -> list[float]:
        """Where a player sees its feet, [x, y, z], also while it dies; an empty list when it is gone: `t.expect("it lies on the ground", lambda: boss.shown[1] < floor + 1)`."""
        e = self._drawn()
        return [e["x"], e["y"], e["z"]] if e else []

    @property
    def clip(self) -> "str | None":
        """The clip that plays on top of the others now, or else the one that goes round; None when it stands still. Also while it dies, when the game no longer finds it: `t.expect("it falls", lambda: boss.clip == "death")`."""
        e = self._drawn()
        if not e:
            return None
        clips = list(self._play._entity(self.kind).model.clips)
        n = e["action"] if e["action"] >= 0 else e["base"]
        return clips[n] if 0 <= n < len(clips) else None

    def flag(self, name: str, on: "bool | None" = None) -> bool:
        """Whether a flag is on. on: first turn it on or off."""
        self._play._own(self, "flag", name)
        if on is not None:
            self._play._do(f"{self!r}: {name} {'on' if on else 'off'}", f"mcfa flag {self.selector} {name} {str(on).lower()}")
        return "true" in trial.cmd(f"mcfa flag {self.selector} {name}")[0].lower()

    def number(self, name: str, value: "int | None" = None) -> int:
        """A number that it remembers; "player.fed" is that of the player who plays the test. value: first make it this."""
        self._play._own(self, "number", name)
        me = f"execute as {lab.VIEWER} run mcfa number {self.selector} {name}"
        if value is not None:
            self._play._do(f"{self!r}: {name} = {value}", f"{me} {value}")
        found = re.search(r"=(-?\d+)", trial.cmd(me)[0])
        return int(found[1]) if found else 0

    def _about(self) -> str:
        if not trial.passed(f"execute if entity {self.selector}"):
            return f"{self!r} is gone"
        flags, numbers = self._play._names(self)
        said = [f"health {self.health:g}", f"{self.distance:.1f} blocks away", *(f for f in flags if self.flag(f)), *(f"{n}={self.number(n)}" for n in numbers), *([f"clip {c}"] if (c := self.clip) else [])]
        return f"{self!r}: {', '.join(said)}"


class Play:
    """What a test does with the world, and what it expects of it. The player stands at 0, 0 and looks to the south (+z); every test begins with an empty world, empty hands and full health at noon."""

    def __init__(self, mod, checks: trial.Trial, enter_=None):
        self.mod, self._checks, self._enter = mod, checks, enter_ or enter
        self._creatures: list[Creature] = []
        self._did: list[str] = []
        self._there = False                            # whether this test has used the world
        self._last: "record.Recording | None" = None

    def _begin(self) -> None:
        if self._there:
            return
        self._there = True
        if self._enter:
            self._enter()
        _empty(self)

    # ---- names ----

    def _known(self, kind: str, name: str) -> str:
        from ..check.named import HERE, problem
        if wrong := problem(self.mod, "state" if "[" in name else kind, name, self.mod.minecraft):
            raise McfaError(f"{kind} {name!r}", wrong.cause.replace(HERE, ""), wrong.fix)
        return name

    def _entity(self, kind: str):
        return self.mod.entities.get(kind.removeprefix(f"{self.mod.id}:"))

    def _names(self, c: Creature) -> tuple[list[str], list[str]]:
        """The flags and numbers of a creature of the mod."""
        from ..model import ir
        e = self._entity(c.kind)
        if not e:
            return [], []
        parts = [p for b in e.behavior for p in (b.parts() if hasattr(b, "parts") else [b])]
        numbers = [n for p in parts for n in (*ir.asked(p.params.get("when"))[1], *(p.params.get("add") or ()), *(p.params.get("set") or ()))]
        return [*ir.flags(e), *ir.states(e)], list(dict.fromkeys(numbers))

    def _own(self, c: Creature, what: str, name: str) -> None:
        there = self._names(c)[what == "number"]
        if self._entity(c.kind) and name not in there:
            close = near(name, there)
            raise McfaError(f"{what} {name!r}", f"{c!r} has no such {what}", f"did you mean {close[0]!r}?" if close else f"it has: {', '.join(there) or 'none'}")

    def _do(self, what: str, *commands: str) -> list[str]:
        self._did.append(what)
        return trial.cmd(*commands)

    # ---- the world ----

    @_world
    def spawn(self, name: str, x: float = 0, z: float = 4, still: bool = False) -> Creature:
        """Put a creature or thing of the mod, or of the game, in the world and wait until it is there. x: blocks to the east, z: blocks before the player. still: it has no will of its own, so it stays."""
        from ..export.java import kind
        whole = kind(self.mod, self._known("entity", name))
        e, tag = self._entity(whole), f"mcfa_play_{len(self._creatures)}"
        c = Creature(self, whole, tag, e.width if e else 0.9, e.height if e else 1.4)
        answer = self._do(f"spawn {name}", f'summon {whole} {x + 0.5} {G} {z + 0.5} {{Tags:["{tag}"],Rotation:[180f,0f],PersistenceRequired:1b{",NoAI:1b" if still else ""}}}')[0]
        if not trial.until(lambda: trial.passed(f"execute if entity {c.selector}"), 5):
            raise McfaError(f"spawn {name!r}", f"it did not come: {answer}", "look at `mcfa lab log server --errors`")
        trial.until(lambda: any(v["type"] == whole for v in lab.client_view()["entities"]), 5)
        if lab.guest():
            lab.sleep(0.4)                             # a client would hear of it only now: until then it has not begun with anything
        self._creatures.append(c)
        return c

    @_world
    def count(self, name: str, within: float = 48) -> int:
        """How many of a creature live within so many blocks of the player."""
        from ..export.java import kind
        answer = trial.cmd(f"execute at {lab.VIEWER} if entity @e[type={kind(self.mod, self._known('entity', name))},distance=..{within:g}]")[0]
        found = re.search(r"(?i)count: (\d+)", answer)
        return int(found[1]) if found else 0

    @_world
    def place(self, name: str, x: int = 0, y: int = 0, z: int = 3) -> tuple[int, int, int]:
        """Put a block of the mod or of the game, with its states if you like. x: to the east. y: height, 0 stands on the ground. z: before the player. Returns its place, for use() and block()."""
        from ..export.blocks import block_id
        name, bracket, states = self._known("block", name).partition("[")
        at = (x, G + y, z)
        self._do(f"place {name}", f"setblock {x} {G + y} {z} {block_id(self.mod, name)}{bracket}{states}")
        lab.sleep(0.2)
        return at

    @_world
    def block(self, at: tuple, name: str) -> bool:
        """Whether this block is at a place that place() gave."""
        from ..export.blocks import block_id
        name, bracket, states = self._known("block", name).partition("[")
        return trial.passed(f"execute if block {at[0]} {at[1]} {at[2]} {block_id(self.mod, name)}{bracket}{states}")

    @_world
    def time(self, when: str) -> None:
        """Make it "day", "noon", "night" or "midnight"."""
        if when not in ("day", "noon", "night", "midnight"):
            raise McfaError(f"time {when!r}", "there is no such time", 'use "day", "noon", "night" or "midnight"')
        self._do(f"time {when}", f"time set {when}")

    @_world
    def run(self, *commands: str) -> list[str]:
        """commands: those of the game, without /, as the server gives them. Returns the answers."""
        return self._do(f"run {commands[0]}", *commands)

    @_world
    def wait(self, seconds: float) -> None:
        """Let so many seconds go by in the game."""
        self._did.append(f"wait {seconds:g}")
        lab.sleep(seconds / SPEED)

    # ---- the player ----

    def _is(self, item: str) -> str:
        from ..export.items import item_id
        short = self._known("item", item).removeprefix(f"{self.mod.id}:")
        return f'*[custom_data~{{mcforall_item:"{self.mod.id}:{short}"}}]' if short in self.mod.items else item_id(self.mod, item)

    @_world
    def give(self, item: str, count: int = 1) -> None:
        """The player gets items of the mod or of the game."""
        self._is(item)
        short = item.removeprefix(f"{self.mod.id}:")
        self._do(f"give {count} {item}", f"mcfa give {self.mod.id}:{short} {lab.VIEWER} {count}" if short in self.mod.items else f"give {lab.VIEWER} {item} {count}")

    @_world
    def has(self, item: str) -> int:
        """How many of an item the player carries."""
        found = re.search(r"(?i)count: (\d+)", trial.cmd(f"execute if items entity {lab.VIEWER} {ALL} {self._is(item)}")[0])
        return int(found[1]) if found else 0

    @_world
    def dropped(self, item: str) -> int:
        """How many of an item there are for the player: on the ground, or picked up already since the test began."""
        from ..export.items import item_id
        short, n = item.removeprefix(f"{self.mod.id}:"), self.has(item)
        wanted = f'{{Item:{{components:{{"minecraft:custom_data":{{mcforall_item:"{self.mod.id}:{short}"}}}}}}}}' if short in self.mod.items else f'{{Item:{{id:"{item_id(self.mod, item)}"}}}}'
        found = re.search(r"(?i)count: (\d+)", trial.cmd(f"execute if entity @e[type=item,nbt={wanted}]")[0])
        return n + (int(found[1]) if found else 0)

    @_world
    def hold(self, item: "str | None") -> None:
        """Take an item in the hand: one that the player has, or else a new one. None: an empty hand. What was in the hand is gone."""
        if item and trial.passed(f"execute if items entity {lab.VIEWER} weapon.mainhand {self._is(item)}"):
            return
        trial.cmd(f"item replace entity {lab.VIEWER} hotbar.0 with minecraft:air")
        if not item:
            lab.sleep(0.2)
            return
        if not self.has(item):
            self.give(item)
        else:
            for i in range(1, 36):
                if trial.passed(f"execute if items entity {lab.VIEWER} container.{i} {self._is(item)}"):
                    trial.cmd(f"item replace entity {lab.VIEWER} hotbar.0 from entity {lab.VIEWER} container.{i}", f"item replace entity {lab.VIEWER} container.{i} with minecraft:air")
                    break
        lab.sleep(0.2)                                # the client has to know what it holds

    def _aim(self, to) -> None:
        """Stand before it and look at it. A creature stands still meanwhile, or the click would miss."""
        if isinstance(to, Creature):
            here = to.at
            if not here:
                raise McfaError(repr(to), "it is gone", "look at what happened before this")
            half = to._wide / 2 + 1.2
            trial.look(here[0], here[1] + 1.62, here[2] - half, (here[0], here[1] + min(1.6, to._high / 2), here[2]), floor=False, settle_ticks=3)
        else:
            x, y, z = to
            trial.look(x + 0.5, y + 1.62, z - 1.6, (x + 0.5, y + 0.4, z + 0.5), floor=False, settle_ticks=3)

    def _click(self, to, button: int) -> None:
        # Its speed, and not NoAI: a change of its data makes the game load it again, and then it forgets what it was doing
        speed = trial.attribute_base(to.selector, "movement_speed") if isinstance(to, Creature) else 0
        if speed:
            trial.cmd(f"attribute {to.selector} minecraft:movement_speed base set 0")
        try:
            for _ in range(4):
                self._aim(to)
                if not isinstance(to, Creature) or trial.until(lambda: lab.client_view()["aims_at"], 0.7):
                    break
            trial.click(button)
        finally:
            if speed:
                trial.cmd(f"attribute {to.selector} minecraft:movement_speed base set {speed}")

    @_world
    def use(self, to, item: "str | None" = None) -> None:
        """The player clicks with the right button on a creature or a block, with this item or with an empty hand: a gift, a key, a talk. to: what spawn() or place() gave."""
        self.hold(item)
        self._did.append(f"use {item or 'an empty hand'} on {to!r}")
        self._click(to, 3)

    @_world
    def press(self, seconds: float, item: "str | None" = None, at=None, sneak: bool = False) -> None:
        """The player holds the right button for so long: draws a bow, charges a staff, holds a shield up. at: what spawn() or place() gave, to aim at. sneak: meanwhile."""
        self.hold(item)
        self._did.append(f"press {item or 'an empty hand'} for {seconds:g} s")
        if at is not None:
            self._aim(at)
        trial.press(seconds, key="shift" if sneak else None)

    @_world
    def hit(self, to, item: "str | None" = None) -> None:
        """The player hits it with the left button, with what this item does as a weapon, or with a bare hand. to: what spawn() or place() gave."""
        self.hold(item)
        self._did.append(f"hit {to!r}")
        self._click(to, 1)

    @_world
    def hurt(self, who: "Creature | None" = None, amount: float = 1, to: "float | None" = None) -> None:
        """Damage for a creature, as if the player did it, or without `who` for the player. amount: 2 is one heart. to: take away so much that this share of its health is left, such as 0.4."""
        selector = who.selector if who else lab.VIEWER
        if to is not None:
            most = trial.attribute(selector, "max_health")
            amount = max(0.0, (who.health if who else trial.number(lab.VIEWER, "Health")) - most * to)
            if who:
                amount = _through(amount, trial.attribute(selector, "armor"), trial.attribute(selector, "armor_toughness")) + (to <= 0)      # dead is dead
        self._do(f"hurt {who or 'the player'} {amount:g}", f"damage {selector} {amount:g} " + (f"minecraft:player_attack by {lab.VIEWER}" if who else "minecraft:generic"))
        lab.sleep(0.6 / SPEED)                        # so long nothing else hurts it, as after every blow

    @_world
    def stand(self, x: float = 0, z: float = 0) -> None:
        """The player goes and stands at another place, and looks to the south again. x: to the east, z: to the south, in blocks from where every test begins."""
        self._did.append(f"stand at {x:g} {z:g}")
        trial.look(x + 0.5, G + 1.62, z + 0.5, (x + 0.5, G + 1.2, z + 8), floor=False, settle_ticks=3)

    @_world
    def number(self, name: str, value: "int | None" = None) -> int:
        """A number of the player ("score.tasks"), of their team ("team.points") or of the server ("world.bosses"). value: first make it this. Of a creature: `beetle.number("fed")`."""
        from ..behavior import SHARED
        from ..export.java import scores, whole
        full = whole(self.mod, name)
        if not re.match(SHARED, name) or full.split(".")[1] == self.mod.id and full not in scores(self.mod):
            there = [".".join((n.split(".")[0], n.split(".")[2])) for n in scores(self.mod) if n.split(".")[1] == self.mod.id]
            raise McfaError(f"number {name!r}", "nothing in the mod knows it", f"use one of: {', '.join(there)}" if there else 'the mod has none; add="score.tasks" makes one')
        if value is not None:
            self._do(f"{name} = {value}", f"execute as {lab.VIEWER} run mcfa score {full} {value}")
        found = re.search(r"=(-?\d+)", trial.cmd(f"execute as {lab.VIEWER} run mcfa score {full}")[0])
        return int(found[1]) if found else 0

    @property
    @_world
    def health(self) -> float:
        """What is left of the health of the player."""
        return trial.number(lab.VIEWER, "Health")

    @_world
    def choose(self, text: str) -> None:
        """Click on the button, or the thing in a chest or shop, with this text on it. It may take a moment to appear."""
        self._did.append(f"choose {text!r}")
        trial.until(lambda: trial.button(text), 4)
        trial.push(text)

    @_world
    def earned(self, name: str) -> bool:
        """Whether the player has this advancement, of the mod or of the game."""
        from ..export.java import advancement_id
        return trial.passed(f"execute if entity @a[name={lab.VIEWER},advancements={{{advancement_id(self.mod, self._known('advancement', name))}=true}}]")

    @_world
    def suffers(self, name: str, who: "Creature | None" = None) -> bool:
        """Whether somebody has a status effect, of `mod.status` or of the game. who: a creature; without it the player."""
        from .gametest import _suffers
        self._known("effect", name)
        return _suffers(self.mod, who.selector if who else lab.VIEWER, name if ":" in name else f"minecraft:{name}")

    @_world
    def reads(self, text: str) -> bool:
        """Whether this text is somewhere on the screen: in a menu or conversation that is open, in a list at the side, above a bar, or among the last twenty lines of the chat."""
        seen = lab.client_view()
        s, words = seen.get("open") or {"title": "", "buttons": [], "slots": []}, seen["words"]
        return any(text in x for x in (s["title"], *(b[0] for b in (*s["buttons"], *s["slots"], *words["bars"])), *words["side"], *words["chat"]))

    # ---- without the game ----

    def model(self, name: str) -> alone.ModelOf:
        """The model of a creature, item or block of the mod, to ask where its bones are. Needs no game: `t.model("dragon").clip("breath").at("fire").bone("jaw").turned`. name: of the creature, item or block."""
        for there in (self.mod.entities, self.mod.items, self.mod.blocks):
            if getattr(there.get(name), "model", None) is not None:
                return alone.ModelOf(there[name].model)
        alone._one_of("model", name, [n for a in (self.mod.entities, self.mod.items, self.mod.blocks) for n, x in a.items() if getattr(x, "model", None) is not None])

    def effect(self, name: str) -> alone.EffectOf:
        """An effect of the mod, to ask how long it goes on. Needs no game: `t.effect("storm").seconds`, `.particles` at most at once, and `.sounds` as (second, name). name: of the effect."""
        alone._one_of("effect", name, self.mod.effects)
        return alone.EffectOf(self.mod.effects[name])

    def damage(self, name: str, attack: str, armor="none", difficulty: str = "normal") -> alone.Lost:
        """Points of health that a player loses when every blow of an attack lands once; 2 is a heart, and 20 is all. Needs no game. attack: the name of its clip. armor: what the player wears, such as "iron", or armor points. difficulty: "easy",
        "normal" or "hard". Enchantments do not count; `.blows` has each of them apart."""
        alone._one_of("entity", name, self.mod.entities)
        return alone.damage(self.mod.entities[name], attack, armor, difficulty)

    def mind(self, name: str, enemy: "dict | None" = None, near=(), which: int = 0, answers: "dict | None" = None, seed: int = 1, flags=(), numbers: "dict | None" = None, **is_) -> alone.StandIn:
        """A `behavior.mind` that runs here in Python, with a stand-in for the creature: `m = t.mind("dragon", enemy={"distance": 3}, health=0.2)`, then `m.run(5)` and `m.times("attack", "bite")`. It moves over flat ground and nobody does
        anything back, so it finds mistakes in the order of things; for a fight there is `record`. enemy: what is true of whom it fights, by the names of `behavior.Someone`; without it there is nobody. near: others, in the same way. which: when it
        has more minds. answers: what questions about the world give, such as {"find": (3, 0, 3)}, or a function. seed: of its dice. flags, numbers: that it has. is_: what is true of itself, by the names of `behavior.Me`."""
        alone._one_of("entity", name, self.mod.entities)
        return alone.StandIn(self.mod.entities[name], which, enemy, near, answers, seed, flags, numbers, **is_)

    # ---- a recording ----

    def record(self, name, at=(0, 0, 6), *, attack: "str | None" = None, seconds: float = 20, minutes: float = 0, players: int = 1, way: str = "mix", stand=None, armor="none", armed: bool = False, health: "float | None" = None, calm: bool = False,
               land: "str | None" = None, where: str = "overworld", flags=(), numbers: "dict | None" = None, then: "dict | None" = None, count: int = 1, nbt: str = "", seed: int = 1, times: int = 1):
        """Let a creature fight or live for a while, much faster than in the game, and get everything that happened to ask about: `r = t.record("dragon", attack="storm", seconds=8)`, then `r.player.lost`, `r.attacks.broken` or `r.jerks()`. What did not
        change since the last time is not played again. `mcfa docs testing` shows what it can tell.

        name: of the creature, or what spawn() gave, for what is in the world already. at: where it begins, (x, height, z) in blocks from the middle. attack: it begins with this one. seconds, minutes: how long. players: how many it fights, who are not
        real: they walk, have health and armor, and get up again when they die. way: what these do: "stand", "circle", "run", "mix" of all three, or "me", the player of the test as you dressed them. stand: where the first of them begins, (x, z).
        armor: what they wear, such as "iron", or armor points. armed: they hit back. health: the share that it begins with, 0 to 1. calm: nobody is there. land: "flat", "rough", "narrow", "water" or "lava", and "island" for the real ground of the End.
        where: "overworld", "the_nether" or "the_end". flags, numbers: that it begins with. then: commands on the way, {2.5: "say hi"}, done by the creature after so many seconds. count: how many of them; the first one is watched. nbt: more of what it is
        summoned with. seed: of the dice. times: play it so often with other dice, and get a list."""
        from ..export.java import kind
        if isinstance(name, Creature):
            return self._watched(name, minutes * 60 or seconds)
        if way not in recording.WAYS or where not in recording.WORLDS:
            raise McfaError("record", f"there is no {'way' if way not in recording.WAYS else 'where'}={way if way not in recording.WAYS else where!r}", f"use one of: {', '.join(recording.WAYS if way not in recording.WAYS else recording.WORLDS)}")
        whole = kind(self.mod, self._known("entity", name))
        land = land or ("island" if where == "the_end" else behave.lands(self._entity(whole))[0] if self._entity(whole) else "flat")
        if land not in (*behave.LANDS, "island") or land == "island" and where != "the_end":
            raise McfaError("record", f"there is no land {land!r}" + (" but in the End" if land == "island" else ""), f"use one of: {', '.join(behave.LANDS)}")
        e = self._entity(whole)
        if attack and e:
            alone._one_of("attack", attack, [b.params["clip"] for b in e.behavior if b.type in ATTACKS])
        if len(at) == 2:
            at = (at[0], 0, at[1])
        if land in ("water", "lava") and not at[1]:
            at = (at[0], 5, at[2])
        out = recording.Recordings()
        for i in range(max(1, times)):
            scene = recording.Scene(whole, float(minutes * 60 or seconds), tuple(at), attack, players, way, tuple(stand) if stand else None, recording.wears(armor), armed, health, not calm, land, where, tuple(flags), dict(numbers or {}),
                                 {float(k): v for k, v in (then or {}).items()}, seed + i, nbt, count)
            had = None if way == "me" else recording.kept(self.mod, scene)      # of what the player has on nobody knows afterwards
            if had is None:
                if way == "me":
                    self._begin()
                elif self._enter:
                    self._enter()
                    self._there = False                # it leaves another field behind than a test begins with
                had = recording.make(self.mod, scene, keep=way != "me")
            out.append(had)
        self._last = out[-1]
        self._did.append(f"record {name}{f' with {attack}' if attack else ''}")
        return out if times > 1 else out[0]

    def _watched(self, c: Creature, seconds: float) -> recording.Recording:
        """One that is in the world already, with the player of the test."""
        self._last = recording.along(self.mod, c.kind, c.selector, seconds)
        self._did.append(f"record {c!r}")
        return self._last

    # ---- what has to be ----

    def expect(self, what: str, test, within: "float | recording.Recording" = 5) -> bool:
        """This has to be true now, or become true within so many seconds. what: in words, for who reads that it failed. test: a function, such as `lambda: t.count("helper") == 2`, or something that you worked out already. within: seconds, or a
        recording: then the function gets each moment of it, `t.expect("it lands", lambda now: now.ground, within=r)`."""
        if isinstance(within, recording.Recording):
            ok = within.first(test) is not None
            return self._checks.check(what, ok, "" if ok else f"at no moment; {within.story()}")
        ok = bool(trial.until(test, within / min(1.0, SPEED), 0.1)) if callable(test) else bool(test)
        return self._checks.check(what, ok, "" if ok else self._story())

    def never(self, what: str, test, during: "float | recording.Recording" = 3) -> bool:
        """This may not become true: `t.never("it bites a friend", lambda: t.health < 20)`. what: in words. test: a function. during: for how many seconds it watches, or a recording: then the function gets each moment of it."""
        if isinstance(during, recording.Recording):
            came = during.first(test)
            return self._checks.check(f"never: {what}", came is None, "" if came is None else during.story(came.at))
        came = trial.until(test, during / SPEED, 0.1)
        return self._checks.check(f"never: {what}", not came, "" if not came else self._story())

    def _story(self) -> str:
        """What led to this, and how everybody is doing, for who has to find out why."""
        if not self._there:
            return "; ".join([*([f"after {', '.join(self._did[-4:])}"] if self._did else []), *([self._last.story()] if self._last else [])])
        return "; ".join([f"after {', '.join(self._did[-4:]) or 'nothing'}", *(c._about() for c in self._creatures), f"the player: health {self.health:g}"])


def tests(mod) -> dict[str, tuple[str, object]]:
    """The tests of a project: "file.function" with the words for people and the function itself. A mistake in a file is told with its line."""
    out = {}
    for path in sorted((mod.root / "tests").glob("*.py")) if mod.root else ():
        spec = importlib.util.spec_from_file_location(f"mcfa_tests_{path.stem}", path)
        module, before = importlib.util.module_from_spec(spec), sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec.loader.exec_module(module)
        except Exception as e:
            raise McfaError(f"tests/{path.name}{_line(e, path)}", f"{type(e).__name__}: {e}", "correct the file; each test is a function that takes one thing, `def third_gift_gives_a_lamp(t):`") from None
        finally:
            sys.dont_write_bytecode = before
        for name, f in vars(module).items():
            if callable(f) and getattr(f, "__module__", "") == module.__name__ and not name.startswith("_") and not isinstance(f, type):
                out[f"{path.stem}.{name}"] = (name.replace("_", " "), f)
    return out


def _line(e: BaseException, path: Path) -> str:
    lines = [s.lineno for s in traceback.extract_tb(e.__traceback__) if Path(s.filename) == path]
    if isinstance(e, SyntaxError) and e.lineno:
        lines.append(e.lineno)
    return f":{lines[-1]}" if lines else ""


def _instead(e: Exception) -> str:
    """After a name or a parameter that is not there: what is."""
    if isinstance(e, AttributeError) and e.obj is not None and type(e.obj).__module__.startswith(__package__):
        there = [n for n in dir(e.obj) if not n.startswith("_")]
        close = near(str(e.name), there, 3)
        return f". Did you mean {' or '.join(close)}?" if close else f". It has: {', '.join(there)}"
    asked = isinstance(e, TypeError) and re.match(r"(\w+)\.(\w+)\(\) (?:got|missing|takes)", str(e))
    thing = asked and next((getattr(c, asked[2], None) for m in (sys.modules[__name__], alone, recording) for c in [getattr(m, asked[1], None)] if c), None)
    if not thing:
        return ""
    takes = [str(p.replace(annotation=p.empty)) for p in inspect.signature(thing).parameters.values()][1:]
    return f". It is {asked[2]}({', '.join(takes)}): `mcfa describe {asked[1]}.{asked[2]}`"


def chosen(mod, words: list[str]) -> dict:
    """The tests with one of these names: of the function, of the file, or both. Without words all of them."""
    return {k: v for k, v in tests(mod).items() if not words or any(w in (k, *k.split(".")) for w in words)}


def meant(mod, words: list[str]) -> list[str]:
    """The names of the tests that these words are about, for `mcfa test`: a word that is no whole name counts as a part of one. What fits nothing stays as it is."""
    parts = {w: [w] if chosen(mod, [w]) else [k for k in tests(mod) if w.replace(" ", "_") in k.partition(".")[2]] or [w] for w in words}
    return list(dict.fromkeys(k for w in words for k in parts[w]))


def _through(left: float, armor: float, toughness: float) -> float:
    """How hard a blow has to be for this much to come through armor, as the game counts it."""
    low, high = left, left * 5 + 0.01
    for _ in range(40):
        blow = (low + high) / 2
        stopped = min(20, max(armor / 5, armor - blow / (2 + toughness / 4))) / 25
        low, high = (blow, high) if blow * (1 - stopped) < left else (low, blow)
    return high


def run(mods: list, words: "list[str] | None" = None, speed: float = 1.0, checks: "trial.Trial | None" = None) -> trial.Trial:
    """Play the tests of these mods, each in an empty world."""
    global SPEED
    checks, SPEED, there = checks or trial.Trial("the tests of the mod"), speed, []

    def begin():
        """The world, when the first test needs it."""
        if there:
            return
        if enter:
            try:
                enter()
            except McfaError as e:
                raise NoWorld from e
        there.append(True)
        trial.setup_viewer(attack_damage=1.0, attack_speed=4.0)
        lab.RATE = speed
        if not lab.guest():
            trial.cmd(f"tick rate {20 * speed:g}")
    try:
        for mod in mods:
            for key, (title, test) in chosen(mod, words or []).items():
                checks.section(f"{mod.id}: {title}")
                before, play = len(checks.results), Play(mod, checks, begin)
                file, _, name = key.partition(".")
                path = mod.root / "tests" / f"{file}.py"
                try:
                    test(play)
                except NoWorld as e:
                    raise e.__cause__ from None
                except McfaError as e:
                    checks.check(title, False, f"tests/{path.name}{_line(e, path)}: {e.where}: {e.cause}; {e.fix}")
                except Exception as e:
                    checks.check(title, False, f"tests/{path.name}{_line(e, path)}: {type(e).__name__} {e}{_instead(e)}; {play._story()}")
                else:
                    if len(checks.results) == before:
                        checks.check(title, False, f"tests/{path.name}: {name} expects nothing; end it with t.expect(...)")
    finally:
        if there:
            _leave()
    return checks


def _leave() -> None:
    """The world as it was before the first test."""
    trial.close()
    trial.cmd(f"tp {lab.VIEWER} 0.5 {G} 0.5 0 0")        # the last test may have ended in another dimension
    trial.clear()
    trial.setup_viewer()
    lab.RATE = 1.0
    trial.cmd(*([] if lab.guest() else ["tick rate 20"]), f"gamemode spectator {lab.VIEWER}", f"clear {lab.VIEWER}")


def _empty(play: Play) -> None:
    """An empty field at noon, and a player who has nothing."""
    recording.level()
    trial.close()
    v = lab.VIEWER
    trial.cmd(f"gamemode creative {v}", f"tp {v} 0.5 {G} 0.5 0 0", f"clear {v}", f"effect clear {v}", f"team leave {v}", f"advancement revoke {v} everything",
              *(f"tag {v} remove {x}" for x in re.findall(r"mcforall\.from[^\s,]+", trial.cmd(f"tag {v} list")[0])))
    trial.whole()
    trial.clear()
    trial.cmd(f"gamemode survival {v}", f"effect give {v} minecraft:instant_health 1 5 true", f"effect give {v} minecraft:saturation 1 20 true")
    play.stand()
