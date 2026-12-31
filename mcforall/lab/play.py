"""Tests that a mod brings itself: what has to happen in *this* mod, played by a real player in the lab.

They stand in `tests/*.py` of the project. Every function there whose name does not begin with _ is one test, and gets a Play: `def third_gift_gives_a_lamp(t): ...`.
"""
import importlib.util
import math
import re
import sys
import time
import traceback
from pathlib import Path

from ..errors import McfaError
from . import lab, trial

G = lab.GROUND
SPEED = 1.0                                            # how many times as fast as usual the game runs
ALL = "container.*"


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

    def __init__(self, mod, checks: trial.Trial):
        self.mod, self._checks = mod, checks
        self._creatures: list[Creature] = []
        self._did: list[str] = []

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
            from ..names import near
            close = near(name, there)
            raise McfaError(f"{what} {name!r}", f"{c!r} has no such {what}", f"did you mean {close[0]!r}?" if close else f"it has: {', '.join(there) or 'none'}")

    def _do(self, what: str, *commands: str) -> list[str]:
        self._did.append(what)
        return trial.cmd(*commands)

    # ---- the world ----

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
        self._creatures.append(c)
        return c

    def count(self, name: str, within: float = 48) -> int:
        """How many of a creature live within so many blocks of the player."""
        from ..export.java import kind
        answer = trial.cmd(f"execute at {lab.VIEWER} if entity @e[type={kind(self.mod, self._known('entity', name))},distance=..{within:g}]")[0]
        found = re.search(r"(?i)count: (\d+)", answer)
        return int(found[1]) if found else 0

    def place(self, name: str, x: int = 0, y: int = 0, z: int = 3) -> tuple[int, int, int]:
        """Put a block of the mod or of the game, with its states if you like. x: to the east. y: height, 0 stands on the ground. z: before the player. Returns its place, for use() and block()."""
        from ..export.blocks import block_id
        name, bracket, states = self._known("block", name).partition("[")
        at = (x, G + y, z)
        self._do(f"place {name}", f"setblock {x} {G + y} {z} {block_id(self.mod, name)}{bracket}{states}")
        time.sleep(0.2)
        return at

    def block(self, at: tuple, name: str) -> bool:
        """Whether this block is at a place that place() gave."""
        from ..export.blocks import block_id
        name, bracket, states = self._known("block", name).partition("[")
        return trial.passed(f"execute if block {at[0]} {at[1]} {at[2]} {block_id(self.mod, name)}{bracket}{states}")

    def time(self, when: str) -> None:
        """Make it "day", "noon", "night" or "midnight"."""
        if when not in ("day", "noon", "night", "midnight"):
            raise McfaError(f"time {when!r}", "there is no such time", 'use "day", "noon", "night" or "midnight"')
        self._do(f"time {when}", f"time set {when}")

    def run(self, *commands: str) -> list[str]:
        """commands: those of the game, without /, as the server gives them. Returns the answers."""
        return self._do(f"run {commands[0]}", *commands)

    def wait(self, seconds: float) -> None:
        """Let so many seconds go by in the game."""
        self._did.append(f"wait {seconds:g}")
        time.sleep(seconds / SPEED)

    # ---- the player ----

    def _is(self, item: str) -> str:
        from ..export.items import item_id
        short = self._known("item", item).removeprefix(f"{self.mod.id}:")
        return f'*[custom_data~{{mcforall_item:"{self.mod.id}:{short}"}}]' if short in self.mod.items else item_id(self.mod, item)

    def give(self, item: str, count: int = 1) -> None:
        """The player gets items of the mod or of the game."""
        self._is(item)
        short = item.removeprefix(f"{self.mod.id}:")
        self._do(f"give {count} {item}", f"mcfa give {self.mod.id}:{short} {lab.VIEWER} {count}" if short in self.mod.items else f"give {lab.VIEWER} {item} {count}")

    def has(self, item: str) -> int:
        """How many of an item the player carries."""
        found = re.search(r"(?i)count: (\d+)", trial.cmd(f"execute if items entity {lab.VIEWER} {ALL} {self._is(item)}")[0])
        return int(found[1]) if found else 0

    def dropped(self, item: str) -> int:
        """How many of an item there are for the player: on the ground, or picked up already since the test began."""
        from ..export.items import item_id
        short, n = item.removeprefix(f"{self.mod.id}:"), self.has(item)
        wanted = f'{{Item:{{components:{{"minecraft:custom_data":{{mcforall_item:"{self.mod.id}:{short}"}}}}}}}}' if short in self.mod.items else f'{{Item:{{id:"{item_id(self.mod, item)}"}}}}'
        found = re.search(r"(?i)count: (\d+)", trial.cmd(f"execute if entity @e[type=item,nbt={wanted}]")[0])
        return n + (int(found[1]) if found else 0)

    def hold(self, item: "str | None") -> None:
        """Take an item in the hand: one that the player has, or else a new one. None: an empty hand. What was in the hand is gone."""
        if item and trial.passed(f"execute if items entity {lab.VIEWER} weapon.mainhand {self._is(item)}"):
            return
        trial.cmd(f"item replace entity {lab.VIEWER} hotbar.0 with minecraft:air")
        if not item:
            time.sleep(0.2)
            return
        if not self.has(item):
            self.give(item)
        else:
            for i in range(1, 36):
                if trial.passed(f"execute if items entity {lab.VIEWER} container.{i} {self._is(item)}"):
                    trial.cmd(f"item replace entity {lab.VIEWER} hotbar.0 from entity {lab.VIEWER} container.{i}", f"item replace entity {lab.VIEWER} container.{i} with minecraft:air")
                    break
        time.sleep(0.2)                                # the client has to know what it holds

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

    def use(self, to, item: "str | None" = None) -> None:
        """The player clicks with the right button on a creature or a block, with this item or with an empty hand: a gift, a key, a talk. to: what spawn() or place() gave."""
        self.hold(item)
        self._did.append(f"use {item or 'an empty hand'} on {to!r}")
        self._click(to, 3)

    def press(self, seconds: float, item: "str | None" = None, at=None, sneak: bool = False) -> None:
        """The player holds the right button for so long: draws a bow, charges a staff, holds a shield up. at: what spawn() or place() gave, to aim at. sneak: meanwhile."""
        self.hold(item)
        self._did.append(f"press {item or 'an empty hand'} for {seconds:g} s")
        if at is not None:
            self._aim(at)
        trial.press(seconds, key="shift" if sneak else None)

    def hit(self, to, item: "str | None" = None) -> None:
        """The player hits it with the left button, with what this item does as a weapon, or with a bare hand. to: what spawn() or place() gave."""
        self.hold(item)
        self._did.append(f"hit {to!r}")
        self._click(to, 1)

    def hurt(self, who: "Creature | None" = None, amount: float = 1, to: "float | None" = None) -> None:
        """Damage for a creature, as if the player did it, or without `who` for the player. amount: 2 is one heart. to: take away so much that this share of its health is left, such as 0.4."""
        selector = who.selector if who else lab.VIEWER
        if to is not None:
            most = trial.attribute(selector, "max_health")
            amount = max(0.0, (who.health if who else trial.number(lab.VIEWER, "Health")) - most * to)
            if who:
                amount = _through(amount, trial.attribute(selector, "armor"), trial.attribute(selector, "armor_toughness")) + (to <= 0)      # dead is dead
        self._do(f"hurt {who or 'the player'} {amount:g}", f"damage {selector} {amount:g} " + (f"minecraft:player_attack by {lab.VIEWER}" if who else "minecraft:generic"))
        time.sleep(0.6 / SPEED)                        # so long nothing else hurts it, as after every blow

    def stand(self, x: float = 0, z: float = 0) -> None:
        """The player goes and stands at another place, and looks to the south again. x: to the east, z: to the south, in blocks from where every test begins."""
        self._did.append(f"stand at {x:g} {z:g}")
        trial.look(x + 0.5, G + 1.62, z + 0.5, (x + 0.5, G + 1.2, z + 8), floor=False, settle_ticks=3)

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
    def health(self) -> float:
        """What is left of the health of the player."""
        return trial.number(lab.VIEWER, "Health")

    def choose(self, text: str) -> None:
        """Click on the button, or the thing in a chest or shop, with this text on it. It may take a moment to appear."""
        self._did.append(f"choose {text!r}")
        trial.until(lambda: trial.button(text), 4)
        trial.push(text)

    def earned(self, name: str) -> bool:
        """Whether the player has this advancement, of the mod or of the game."""
        from ..export.java import advancement_id
        return trial.passed(f"execute if entity @a[name={lab.VIEWER},advancements={{{advancement_id(self.mod, self._known('advancement', name))}=true}}]")

    def suffers(self, name: str, who: "Creature | None" = None) -> bool:
        """Whether somebody has a status effect, of `mod.status` or of the game. who: a creature; without it the player."""
        from .gametest import _suffers
        self._known("effect", name)
        return _suffers(self.mod, who.selector if who else lab.VIEWER, name if ":" in name else f"minecraft:{name}")

    def reads(self, text: str) -> bool:
        """Whether this text is somewhere on the screen: in a menu or conversation that is open, in a list at the side, above a bar, or among the last twenty lines of the chat."""
        seen = lab.client_view()
        s, words = seen.get("open") or {"title": "", "buttons": [], "slots": []}, seen["words"]
        return any(text in x for x in (s["title"], *(b[0] for b in (*s["buttons"], *s["slots"], *words["bars"])), *words["side"], *words["chat"]))

    # ---- what has to be ----

    def expect(self, what: str, test, within: float = 5) -> bool:
        """This has to be true now, or become true within so many seconds. what: in words, for who reads that it failed. test: a function, such as `lambda: t.count("helper") == 2`, or something that you worked out already."""
        ok = bool(trial.until(test, within / min(1.0, SPEED), 0.1)) if callable(test) else bool(test)
        return self._checks.check(what, ok, "" if ok else self._story())

    def never(self, what: str, test, during: float = 3) -> bool:
        """This may not become true: `t.never("it bites a friend", lambda: t.health < 20)`. what: in words. test: a function. during: for how many seconds it watches."""
        came = trial.until(test, during / SPEED, 0.1)
        return self._checks.check(f"never: {what}", not came, "" if not came else self._story())

    def _story(self) -> str:
        """What led to this, and how everybody is doing, for who has to find out why."""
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


def chosen(mod, words: list[str]) -> dict:
    """The tests with one of these names: of the function, of the file, or both. Without words all of them."""
    return {k: v for k, v in tests(mod).items() if not words or any(w in (k, *k.split(".")) for w in words)}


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
    checks, SPEED = checks or trial.Trial("the tests of the mod"), speed
    trial.setup_viewer(attack_damage=1.0, attack_speed=4.0)
    trial.cmd(f"tick rate {20 * speed:g}")
    try:
        for mod in mods:
            for key, (title, test) in chosen(mod, words or []).items():
                checks.section(f"{mod.id}: {title}")
                before, play = len(checks.results), Play(mod, checks)
                _empty(play)
                file, _, name = key.partition(".")
                path = mod.root / "tests" / f"{file}.py"
                try:
                    test(play)
                except McfaError as e:
                    checks.check(title, False, f"tests/{path.name}{_line(e, path)}: {e.where}: {e.cause}; {e.fix}")
                except Exception as e:
                    checks.check(title, False, f"tests/{path.name}{_line(e, path)}: {type(e).__name__} {e}; {play._story()}")
                else:
                    if len(checks.results) == before:
                        checks.check(title, False, f"tests/{path.name}: {name} expects nothing; end it with t.expect(...)")
    finally:
        trial.close()
        trial.cmd(f"tp {lab.VIEWER} 0.5 {G} 0.5 0 0")        # the last test may have ended in another dimension
        trial.clear()
        trial.setup_viewer()
        trial.cmd("tick rate 20", f"gamemode spectator {lab.VIEWER}", f"clear {lab.VIEWER}")
    return checks


def _empty(play: Play) -> None:
    """An empty field at noon, and a player who has nothing."""
    trial.close()
    v = lab.VIEWER
    trial.cmd(f"gamemode creative {v}", f"tp {v} 0.5 {G} 0.5 0 0", f"clear {v}", f"effect clear {v}", f"team leave {v}", f"advancement revoke {v} everything",
              *(f"tag {v} remove {x}" for x in re.findall(r"mcforall\.from[^\s,]+", trial.cmd(f"tag {v} list")[0])))
    trial.whole()
    trial.clear()
    trial.cmd(f"gamemode survival {v}", f"effect give {v} minecraft:instant_health 1 5 true", f"effect give {v} minecraft:saturation 1 20 true")
    play.stand()
