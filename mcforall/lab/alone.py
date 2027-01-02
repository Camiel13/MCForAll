"""What a test can work out in Python, without the game: where a bone is in a clip, what a blow costs somebody in armor, and a mind that gets a stand-in for the creature."""
from __future__ import annotations

import inspect
import math
import random

from ..behavior import ATTACKS
from ..behavior.me import Me, Someone
from ..errors import McfaError
from ..model import ir
from ..model.pose import bone_matrices, sample, seen
from ..names import near
from .record import wears

HARD = {"easy": lambda d: min(d / 2 + 1, d), "normal": lambda d: d, "hard": lambda d: d * 1.5}


def _one_of(what: str, name: str, there) -> None:
    if name not in there:
        close = near(name, list(there))
        raise McfaError(f"{what} {name!r}", f"there is no such {what}", f"did you mean {close[0]!r}?" if close else f"there are: {', '.join(there) or 'none'}")


# ---- models ----

class Bone:
    """One bone at one moment."""

    def __init__(self, matrix, bone, tracks: dict, t: float):
        self._matrix, self._bone, self._tracks, self._t = matrix, bone, tracks, t

    @property
    def turned(self) -> tuple:
        """Degrees that the clip turns it, (x, y, z)."""
        return tuple(round(v, 3) for v in (sample(self._tracks["rotation"], self._t) if "rotation" in self._tracks else (0, 0, 0)))

    @property
    def moved(self) -> tuple:
        """Pixels that the clip moves it from its place."""
        return tuple(round(v, 3) for v in (sample(self._tracks["position"], self._t) if "position" in self._tracks else (0, 0, 0)))

    @property
    def at(self) -> tuple:
        """Where its pivot is in the whole model, (x, y, z) in pixels: 16 is a block, and a low z is in front."""
        return tuple(round(float(v), 3) for v in (self._matrix @ [*self._bone.pivot, 1])[:3])


class Moment:
    """A clip at one moment."""

    def __init__(self, model, clip, t: float):
        self._model, self._clip, self.seconds, self._all = model, clip, t, None

    def bone(self, name: str) -> Bone:
        """One of its bones, as it is then."""
        _one_of("bone", name, [b.name for b in self._model.bones])
        self._all = self._all or bone_matrices(self._model, self._clip, self.seconds)
        return Bone(self._all[name], next(b for b in self._model.bones if b.name == name), self._clip.tracks.get(name, {}) if self._clip else {}, self.seconds)

    def locator(self, name: str) -> tuple:
        """Where a locator is, (x, y, z) in pixels."""
        there = {n: (b.name, at) for b in self._model.bones for n, at in b.locators.items()}
        _one_of("locator", name, there)
        self._all = self._all or bone_matrices(self._model, self._clip, self.seconds)
        bone, at = there[name]
        return tuple(round(float(v), 3) for v in (self._all[bone] @ [*at, 1])[:3])

    @property
    def seen(self) -> float:
        """How much there is to see of the whole model, 0 to 1."""
        return seen(self._clip, self.seconds)


class ClipOf:
    """A clip of a model."""

    def __init__(self, model, clip):
        self._model, self._clip = model, clip
        self.seconds, self.marks = clip.length, dict(clip.marks)

    def at(self, when) -> Moment:
        """It at a moment: seconds, or the name of a mark."""
        if isinstance(when, str):
            _one_of("mark", when, self.marks)
            when = self.marks[when]
        return Moment(self._model, self._clip, float(when))


class ModelOf:
    """The model of a creature, item or block."""

    def __init__(self, model):
        self._model = model

    def clip(self, name: str) -> ClipOf:
        """One of its clips."""
        _one_of("clip", name, self._model.clips)
        return ClipOf(self._model, self._model.clips[name])

    def bone(self, name: str) -> Bone:
        """A bone as the model stands by itself."""
        return Moment(self._model, None, 0).bone(name)


class EffectOf:
    """An effect of the mod. seconds: until nothing of it is left. particles: at most at once. sounds: (second, name) of each."""

    def __init__(self, effect):
        self.seconds, self.particles, self.sounds = round(effect.over(), 3), round(effect.most()), [(t, name) for t, name, *_ in effect.sounds]


# ---- blows ----

class Lost(float):
    """Points of health that somebody loses; 2 is a heart. blows: the same for each blow apart, as (when, how much)."""
    blows: list


def after_armor(blow: float, armor: float, tough: float) -> float:
    """What is left of a blow, as the game counts it."""
    return blow * (1 - min(20, max(armor / 5, armor - blow / (2 + tough / 4))) / 25)


def _blows(clip, steps) -> list[tuple]:
    """(mark, damage) of each blow. What goes on between two marks comes again and again, and the game lets two a second through."""
    out = []
    for p in (s.params for s in steps if s.params.get("damage")):
        for m in p["marks"]:
            lasts = clip.marks[p["until"]] - clip.marks[m] if p["every"] and p["until"] in clip.marks and m in clip.marks else 0
            out += [(m, p["damage"])] * (1 + int(lasts / max(0.5, p["every"]) + 1e-6) if lasts > 0 else 1)
    return out


def damage(e: ir.Entity, attack: str, armor="none", difficulty: str = "normal") -> Lost:
    """What one attack costs a player when each of its blows lands once."""
    _one_of("difficulty", difficulty, HARD)
    all_ = [b for b in e.behavior if b.type in ATTACKS]
    _one_of("attack", attack, list(dict.fromkeys(b.params["clip"] for b in all_)))
    mine = next(b for b in all_ if b.params["clip"] == attack)
    clip = e.model.clips[attack]
    blows = _blows(clip, mine.params["steps"]) if mine.type == "mcforall:attack" else [("hit", mine.params.get("damage") or 0)]
    if not any(d for _, d in blows):
        raise McfaError(f"damage of {attack!r}", "the attack itself hurts nobody: that does what it throws or summons, or a command", f"record it: t.record({e.name!r}, attack={attack!r}).player.lost")
    might = next((b.params for b in e.behavior if b.type == "mcforall:might"), {"pierce": 0, "most": 0})
    points, tough = wears(armor)
    out = []
    for when, much in blows:
        much = HARD[difficulty](much)
        lost = after_armor(much, points, tough)
        lost += (much - lost) * might["pierce"]
        out.append((when, round(min(lost, 20 * might["most"]) if might["most"] else lost, 2)))
    total = Lost(round(sum(x for _, x in out), 2))
    total.blows = out
    return total


# ---- a mind ----

class Place(tuple):
    """Three numbers, with the arithmetic that a mind has in the game."""

    def __new__(cls, *v):
        return super().__new__(cls, map(float, v[0] if len(v) == 1 else v))

    x, y, z = (property(lambda self, i=i: self[i]) for i in range(3))
    length = property(lambda self: math.sqrt(sum(a * a for a in self)))
    flat = property(lambda self: math.hypot(self[0], self[2]))
    level = property(lambda self: Place(self[0], 0, self[2]))
    unit = property(lambda self: self / self.length if self.length else self)

    def __add__(self, o):
        return Place(a + b for a, b in zip(self, o))

    def __sub__(self, o):
        return Place(a - b for a, b in zip(self, o))

    def __mul__(self, k):
        return Place(a * k for a in self)

    def __truediv__(self, k):
        return Place(a / k for a in self)

    def __neg__(self):
        return self * -1

    __radd__, __rmul__ = __add__, __mul__


USUAL = {"way": Place(0, 0, 0), "health": 1.0, "width": 0.6, "height": 1.8, "kind": "player", "name": "Somebody", "alive": True, "ground": True, "flying": False, "water": False, "lava": False, "swimming": False, "depth": 0.0, "burning": False,
         "safe": False, "sneaking": False, "sprinting": False, "blocking": False, "using": False, "item": None, "enemy": None, "hurt": 1000.0, "sees_me": True, "aims_at_me": False}
OF_ME = {"owner": None, "hurt_by": None, "day": True, "rain": False, "light": 15.0, "stuck": False}


def _facts(given: dict, known, what: str) -> dict:
    for name in given:
        _one_of(what, name, known)
    return {k: Place(v) if k in ("place", "way", "look", "eyes", "home") and v is not None else v for k, v in given.items()}


class Pretended(Someone):
    """Somebody whom a test makes up: give what it is, as `behavior.Someone` has it."""

    def __init__(self, mind: "StandIn", **is_):
        self.__dict__["_mind"] = mind
        self.__dict__["_is"] = {**USUAL, "place": Place(0, 0, 0), **_facts(is_, _SENSES, "thing to know of somebody")}

    def __getattribute__(self, name):
        if name.startswith("_") or name not in _SENSES:
            return object.__getattribute__(self, name)
        return self._get(name)

    def __setattr__(self, name, v):
        self._is.update(_facts({name: v}, _SENSES, "thing to know of somebody"))

    def _get(self, name):
        have = self._is
        if name in have:
            return have[name]
        if name == "eyes":
            return have["place"] + (0, have["height"] * 0.9, 0)
        if name == "look":
            return (self._mind.me._is["place"] - have["place"]).unit
        if name == "speed":
            return have["way"].length
        if name == "distance":
            return self._mind._gap(self)
        if name == "player":
            return have["kind"] == "player"
        raise McfaError(f"mind, .{name}", "the test did not say what that is", f"give it: t.mind(..., enemy={{{name!r}: ...}})")


_SENSES = {n for n, v in vars(Someone).items() if isinstance(v, property)}
_MINE = _SENSES | {n for n, v in vars(Me).items() if isinstance(v, property)}
_METHODS = {n: inspect.signature(v) for n, v in vars(Me).items() if inspect.isfunction(v)}


class _Itself(Pretended, Me):
    """What the function gets."""

    def __init__(self, mind: "StandIn", remembers: dict, **is_):
        self.__dict__["_mind"], self.__dict__["_remembers"] = mind, {k: list(v) if isinstance(v, (list, tuple)) else v for k, v in remembers.items()}
        self.__dict__["_is"] = {**USUAL, **OF_ME, "place": Place(0, 0, 0), **_facts(is_, _MINE, "thing to know of itself")}
        self._is.setdefault("home", self._is["place"])

    def __getattribute__(self, name):
        if name.startswith("_"):
            return object.__getattribute__(self, name)
        if name in self._remembers:
            return self._remembers[name]
        if name in _METHODS:
            def call(*a, **k):
                given = _METHODS[name].bind(self, *a, **k)
                given.apply_defaults()
                return self._mind._call(name, {n: v for n, v in given.arguments.items() if n != "self"})
            return call
        mind = self._mind
        if name == "time":
            return mind.seconds
        if name == "busy":
            return mind.seconds < mind._busy
        if name in ("distance",):
            return 0.0
        if name in ("sees_me", "aims_at_me"):
            return True
        if name == "holds":
            return mind.holds
        return self._get(name)

    def __setattr__(self, name, v):
        if name in self._remembers:
            self._remembers[name] = v
        elif name == "enemy":
            self._is["enemy"] = v
        else:
            raise McfaError(f"mind, me.{name}", "it does not remember that", f"give it a beginning: behavior.mind(think, {name}=...)")


class StandIn:
    """A mind that runs without the game. It moves in a straight line over flat ground and nobody does anything back, so this finds mistakes in the order of things, and proves nothing about a fight: for that there is `t.record`.

    seconds: how long it has thought. did: what it did, as (second, what, with what). doing: how it moves now, such as ("go", ...). notes: what it said, in order. me: the creature, and me.enemy whom it fights; change what they are in between."""

    def __init__(self, e: ir.Entity, which: int = 0, enemy: "dict | None" = None, near_: list = (), answers: "dict | None" = None, seed: int = 1, flags=(), numbers: "dict | None" = None, **is_):
        minds = [b for b in e.behavior if b.type == "mcforall:mind"]
        if not minds:
            raise McfaError(f"mind of {e.name}", "it has none", "give it behavior.mind(...), or record what it does with t.record")
        if which >= len(minds):
            raise McfaError(f"mind of {e.name}", f"it has {len(minds)}", f"use which=0 to {len(minds) - 1}")
        b = minds[which]
        self._e, self._think, self._every = e, b.think, max(1, round(b.params["every"] * 20))
        self._remembers, self._waits = b.params["remembers"], b.params["waits"]
        self._dice = random.Random(seed)
        self._answers = dict(answers or {})
        for name in self._answers:
            _one_of("thing that it asks", name, _METHODS)
        self._ticks, self._next, self._plan, self._busy, self._ready, self._speed = 0, 0, None, 0.0, {}, e.speed * 21.6
        self.flags, self.numbers, self.did, self.notes, self.doing, self.holds = set(flags), dict(numbers or {}), [], [], ("stop",), None
        self.me = _Itself(self, self._remembers, **{"width": e.width, "height": e.height, "kind": e.name, **is_})
        if enemy is not None:
            self.me.enemy = Pretended(self, **{"place": (0, 0, 8), **enemy})
        self.others = [Pretended(self, **o) for o in near_]

    def __repr__(self) -> str:
        return f"the mind of {self._e.name}"

    @property
    def seconds(self) -> float:
        """How long it has thought."""
        return self._ticks / 20

    def remembers(self, name: str):
        """What it remembers under this name now."""
        _one_of("name that it remembers", name, self._remembers)
        return self.me._remembers[name]

    def times(self, what: str, name: "str | None" = None) -> int:
        """How often it did something, such as times("attack", "bite"). what: a method of `behavior.Me`. name: only with this, such as the name of the attack."""
        return sum(w == what and (name is None or name in with_.values()) for _, w, with_ in self.did)

    def run(self, seconds: float = 0.05) -> "StandIn":
        """Let it think for so long; without a number for one moment."""
        for _ in range(max(1, round(seconds * 20))):
            self._moment()
        return self

    def until(self, test, within: float = 30) -> bool:
        """Let it think until this is true, and say whether that came. test: a function without anything, `lambda: m.times("attack")`. within: seconds at most."""
        for _ in range(round(within * 20)):
            if test():
                return True
            self._moment()
        return bool(test())

    # ---- how it goes on ----

    def _moment(self) -> None:
        if self._ticks >= self._next:
            if self._waits:
                self._plan = self._plan or self._think(self.me)
                try:
                    wait = next(self._plan)
                    self._next = self._ticks + max(1, round((wait or 0) * 20))
                except StopIteration:
                    self._plan, self._next = None, self._ticks + self._every
            else:
                self.doing = ("stop",)
                self._think(self.me)
                self._next = self._ticks + self._every
        self._move()
        self._ticks += 1

    def _move(self) -> None:
        what, *more = self.doing
        here = self.me._is["place"]
        if what == "go":
            to, speed, near_ = more
            way = self._spot(to) - here
            if way.length > max(near_, 0.3):
                self.me._is["place"] = here + way.unit * min(way.length, self._speed * speed / 20)
        elif what == "away":
            self.me._is["place"] = here + (here - self._spot(more[0])).level.unit * (self._speed * more[1] / 20)
        elif what == "circle":
            who, blocks, side, speed = more
            out = (here - self._spot(who)).level
            out = out.unit if out.length else Place(0, 0, 1)
            way = Place(-out.z * side, 0, out.x * side) + out * max(-1.5, min(1, (blocks - (here - self._spot(who)).flat) * 0.6))
            self.me._is["place"] = here + way.unit * (self._speed * speed / 20)

    @staticmethod
    def _spot(to) -> Place:
        return to._is["place"] if isinstance(to, Pretended) else Place(to)

    def _gap(self, to) -> float:
        here, there = self.me._is, self._spot(to)
        if not isinstance(to, Pretended):
            return (there - here["place"]).length
        wide = (here["width"] + to._is["width"]) / 2
        up = max(0.0, there.y - here["place"].y - here["height"], here["place"].y - there.y - to._is["height"])
        return math.sqrt(max(0.0, abs(there.x - here["place"].x) - wide) ** 2 + max(0.0, abs(there.z - here["place"].z) - wide) ** 2 + up ** 2)

    def _attack(self, name: str) -> dict:
        all_ = {b.params["clip"]: b for b in self._e.behavior if b.type in ATTACKS}
        _one_of("attack", name, all_)
        return all_[name].params

    def _holds(self, when: "str | None") -> bool:
        from ..check.logic import _parts
        how = {">=": float.__ge__, "<=": float.__le__, "==": float.__eq__, "!=": float.__ne__, ">": float.__gt__, "<": float.__lt__}
        return all((n in self.flags) == (k == "on") if k in ("on", "off") else how[k](float(self.numbers.get(n, 0)), float(v)) for n, k, v in _parts(when))

    def _call(self, name: str, v: dict):
        if name in self._answers:
            said = self._answers[name]
            out = said(**v) if callable(said) else said
            return Place(out) if isinstance(out, tuple) and len(out) == 3 else out
        return getattr(self, f"_do_{name}", None)(**v) if hasattr(self, f"_do_{name}") else self._note_it(name, v)

    def _note_it(self, name: str, v: dict):
        usual = {"heard": None, "free": True, "block": "air", "find": None, "shore": None, "pool": None, "cover": None, "clear": True, "blows": 0, "sees": True}
        if name in usual:
            return usual[name]
        self.did.append((self.seconds, name, v))
        return None

    # ---- what it asks ----

    def _do_ground(self, place):
        return Place(place).level                      # flat, at height 0

    def _do_surface(self, place):
        return Place(place)

    def _do_near(self, kinds, within):
        want = kinds if isinstance(kinds, (list, tuple)) else [kinds]
        fits = lambda o: any(k in ("any", o.kind) or k == "players" and o.player or k in ("monsters", "animals", "own") and not o.player for k in want)      # noqa: E731
        enemy = self.me._is["enemy"]
        return sorted((o for o in [*([enemy] if enemy is not None else []), *self.others] if o.alive and fits(o) and self._gap(o) <= within), key=self._gap)

    def _do_nearest(self, kinds, within):
        return next(iter(self._do_near(kinds, within)), None)

    def _do_far(self, to):
        return self._gap(to)

    def _do_ready(self, attack):
        self._attack(attack)
        return self.seconds >= max(self._busy, self._ready.get(attack, 0))

    def _do_can(self, attack):
        p, foe = self._attack(attack), self.me._is["enemy"]
        reach = p.get("range", p.get("reach", 16))
        least, most = reach if isinstance(reach, (list, tuple)) else (0, reach)
        return foe is not None and self._do_ready(attack) and self._holds(p["when"]) and least <= self._gap(foe) <= most

    def _do_flag(self, name):
        return name in self.flags

    def _do_number(self, name):
        return self.numbers.get(name, 0)

    def _do_ahead(self, blocks, aside, up):
        foe = self.me._is["enemy"]
        way = (self._spot(foe) - self.me._is["place"]).level.unit if foe is not None else Place(0, 0, 1)
        return self.me._is["place"] + way * blocks + Place(-way.z, 0, way.x) * aside + (0, up, 0)

    def _do_around(self, who, blocks, angle):
        front = (self.me._is["place"] - self._spot(who)).level
        if isinstance(who, Pretended):
            front = who.look.level
        a = math.radians(angle)
        front = front.unit if front.length else Place(0, 0, 1)
        return self._spot(who) + Place(front.x * math.cos(a) - front.z * math.sin(a), 0, front.x * math.sin(a) + front.z * math.cos(a)) * blocks

    def _do_random(self, least, most):
        return self._dice.uniform(least, most)

    def _do_chance(self, share):
        return self._dice.random() < share

    def _do_pick(self, things):
        return self._dice.choice(list(things)) if things else None

    # ---- what it does ----

    def _do_go(self, to, speed, near, height):
        to = to if height is None else self._spot(to).level + (0, height, 0)
        self.doing = ("go", to, speed, near)
        return self._gap(to) <= max(near, 0.5)

    def _do_away(self, who, speed):
        self.doing = ("away", who, speed)

    def _do_circle(self, who, blocks, side, speed, height):
        self.doing = ("circle", who, blocks, side, speed)

    def _do_step(self, ahead, aside, speed):
        self.doing = ("step", ahead, aside, speed)

    def _do_stop(self):
        self.doing = ("stop",)

    def _do_usual(self):
        self.doing = ("usual",)

    def _do_look(self, at):
        return None

    def _do_rise(self):
        self.did.append((self.seconds, "rise", {}))
        self.me._is.update(flying=True, ground=False)

    def _do_land(self):
        self.did.append((self.seconds, "land", {}))
        self.me._is.update(flying=False, ground=True)

    def _do_teleport(self, to, look):
        self.did.append((self.seconds, "teleport", {"to": Place(self._spot(to))}))
        self.me._is["place"] = Place(self._spot(to))
        return True

    def _do_let_go(self, to, high):
        held, self.holds = self.holds, None
        if held is not None:
            self.did.append((self.seconds, "let_go", {"to": to}))
        return held is not None

    def _do_attack(self, name):
        p = self._attack(name)
        if not self._do_ready(name) or not self._holds(p["when"]) or self.me._is["enemy"] is None:
            return False
        self._busy = self.seconds + self._e.model.clips[name].length
        self._ready[name] = self._busy + p["cooldown"]
        self.did.append((self.seconds, "attack", {"name": name}))
        return True

    def _do_do(self, who, **v):
        given = {k: x for k, x in v.items() if x != _METHODS["do"].parameters[k].default}
        self.did.append((self.seconds, "do", given))
        if v["clip"]:
            self._busy = max(self._busy, self.seconds + self._e.model.clips[v["clip"]].length)
        if v["flag"]:
            (self.flags.discard if v["flag"].startswith("!") else self.flags.add)(v["flag"].lstrip("!"))
        if v["toggle"]:
            self.flags ^= {v["toggle"]}
        for n, k in (v["add"] or {}).items() if isinstance(v["add"], dict) else [(v["add"], 1)] if v["add"] else []:
            self.numbers[n] = self.numbers.get(n, 0) + k
        self.numbers |= v["set"] or {}
        self.me._is["health"] = min(1.0, self.me._is["health"] + v["heal"] / (self._e.health or 20))

    def _do_note(self, text):
        if not self.notes or self.notes[-1] != text:
            self.notes.append(text)
