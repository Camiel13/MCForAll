"""Lights, effects and parts that live by themselves, which a creature always has: `mod.entity(..., effects=[fx.light("core"), fx.loop("steam", "vent"), fx.lively("ring", turn=30)])`."""
import re
from dataclasses import dataclass, field

from ..errors import McfaError
from .effect import Effect, _rgba, particles


@dataclass
class Attached:
    """Something that a creature carries on a locator. when: a flag that switches it on, or "!flag"."""
    at: str
    effect: object = None                              # name of an effect, or an Effect that gets a name of its own
    level: int = 0
    flicker: float = 0.0
    when: "str | None" = None
    ground: bool = False                               # it comes out of the ground above or below that place
    stirs: dict = field(default_factory=dict)          # as in Lively
    rises: bool = False                                # nobody said which way that place looks, so smoke goes up

    def __post_init__(self):
        self.at = getattr(self.at, "name", self.at)    # a bone goes by its name


@dataclass
class Lively:
    """A part of the model that moves by itself. turn: degrees per second. bob, wobble, pulse: (how much, seconds). lag: seconds that it is behind. stirs: what happens -> how many times as lively."""
    at: str
    turn: float = 0.0
    around: str = "up"
    bob: tuple = (0.0, 1.0)
    wobble: tuple = (0.0, 1.0)
    pulse: tuple = (0.0, 1.0)
    lag: float = 0.0
    stirs: dict = field(default_factory=dict)
    when: "str | None" = None


FLOATS = {"hurt": 2.5, "attack": 1.6}                  # what livens up something that floats, when nobody says


def _stirs(where: str, stirs) -> dict:
    if not isinstance(stirs, dict) or not all(isinstance(n, str) and re.fullmatch(r"!?[a-z0-9_.-]+", n) and isinstance(v, (int, float)) and 0 <= v <= 10 for n, v in stirs.items()):
        raise McfaError(where, f"stirs={stirs!r} is not possible", 'write how many times as lively, 0 to 10: {"hurt": 3, "attack": 2, "speed": 1.5, "angry": 3}; the last is a flag')
    return {n: float(v) for n, v in stirs.items()}


def lively(at, turn: float = 0.0, around: str = "up", bob=0.0, wobble=0.0, pulse=0.0, lag: "float | None" = None, stirs=None, when: "str | None" = None) -> Lively:
    """A part of the model that moves by itself, whatever clip plays and also between two clips: a halo, runes that float around somebody, a propeller, a wheel of a machine, a shield, a crystal.
    `effects=[fx.lively(ring, turn=25, around="forward", bob=1, wobble=5)]` is a halo that is not stuck to its head; `fx.lively(rotor, turn=900)` a rotor.

    at: a bone; its boxes and all that hangs on it go along, also effects and lights from there. turn: degrees per second around its pivot, below 0 the other way. around: "up" (a rotor, a ring of runes), "forward" (a
    halo behind a head, a propeller at a nose) or "side" (a wheel), as the bone itself lies. bob: pixels that it goes up and down. wobble: degrees that it tips to and fro. pulse: share that it swells and shrinks,
    0.05 is a little; what glows on it goes brighter and darker along. Those three may be `(how much, seconds)`; by themselves they take 3, 4 and 2 seconds.
    lag: seconds that it is behind what carries it: 0.1 follows closely and swings on a little, 0.3 drifts after it. By itself 0.1 for what bobs or wobbles, and 0, fastened, for the rest. It never comes loose.
    stirs: what livens it up, and how many times as fast it then goes, brighter too: `{"hurt": 3, "attack": 2, "speed": 1.5, "angry": 3}`. "hurt" is a blow, "attack" a clip that plays once, "speed" how
    fast it goes, up to that when it goes as fast as it can, and every other name a flag; below 1 is calmer. By itself what bobs or wobbles answers to a blow and to an attack. when: only while this flag is
    on, or "!flag": else it runs down and stands still, as an engine that is off.

    On Bedrock it swings after its clips and the movement of the body, and not after a head that turns to look at somebody."""
    at = getattr(at, "name", at)
    where = f"fx.lively {at!r}"
    if not isinstance(at, str):
        raise McfaError("fx.lively", f"{at!r:.40} is not a bone", "give a bone of the model, or its name")
    if around not in ("up", "forward", "side"):
        raise McfaError(where, f"around={around!r} is not known", 'use "up", "forward" or "side"')
    if not isinstance(turn, (int, float)) or abs(turn) > 3600:
        raise McfaError(where, f"turn={turn!r} is not possible", "use degrees per second, up to 3600: ten times around")

    def swing(name, given, usual, most):
        much, seconds = given if isinstance(given, (tuple, list)) and len(given) == 2 else (given, usual)
        if not all(isinstance(v, (int, float)) for v in (much, seconds)) or not 0 <= much <= most or not 0.2 <= seconds <= 60:
            raise McfaError(where, f"{name}={given!r} is not possible", f"use 0 to {most:g}, or with how many seconds it takes: {name}=({most / 8:g}, {usual:g})")
        return float(much), float(seconds)
    bob, wobble, pulse = swing("bob", bob, 3.0, 32), swing("wobble", wobble, 4.0, 60), swing("pulse", pulse, 2.0, 0.5)
    floats = bool(bob[0] or wobble[0])
    lag = (0.1 if floats else 0.0) if lag is None else lag
    if not isinstance(lag, (int, float)) or lag and not 0.06 <= lag <= 1:
        raise McfaError(where, f"lag={lag!r} is not possible", "use 0 for fastened, or 0.06 to 1 seconds")
    if not (turn or floats or pulse[0] or lag):
        raise McfaError(where, "it does nothing", "give turn, bob, wobble, pulse or lag")
    return Lively(at, float(turn), around, bob, wobble, pulse, float(lag), _stirs(where, stirs if stirs is not None else FLOATS if floats else {}), when)


@dataclass
class Around:
    """A fog zone that goes along with a creature."""
    fog: str
    radius: float
    when: "str | None" = None


def light(at: str, level: int = 12, color: str = "#ffa64d", size: float = 2.5, flicker: float = 0.0, when: "str | None" = None) -> Attached:
    """A light on `at` that moves along: a locator, or a bone, and then it comes out of what glows there.
    Minecraft only knows white light: the blocks around it get `level` (1 to 15), and the color comes from a soft glow of `size` blocks
    around it (0: no glow). Paint what shines with mat.glow(...), or the lamp itself is dark at night. flicker: 0 to 1, as a fire.
    when: only while this flag of the creature is on (`/mcfa flag`), or "!flag" while it is off."""
    at = getattr(at, "name", at)
    where = f"light at {at!r}"
    _rgba(where, color)
    if not 0 <= level <= 15:
        raise McfaError(where, f"level {level} is not possible", "use 0 to 15; 0 is only the glow")
    if not 0 <= flicker <= 1:
        raise McfaError(where, f"flicker {flicker} is not possible", "use 0 to 1")
    halo = None
    if size:
        # Each glow swells and fades in a straight line, and a new one starts halfway: together they are steady
        glows = [particles("glow", rate=2, life=1.0, size=size, color={0: (color, 0), 0.5: (color, 0.55 * (1 - 0.5 * flicker)), 1: (color, 0)}, attach=True)]
        if flicker:
            glows.append(particles("glow", rate=9, life=(0.08, 0.3), size=size * (1 + 0.35 * flicker), color={0: (color, 0.4 * flicker), 1: (color, 0)}, attach=True))
        halo = Effect(glows, length=1.0)
    return Attached(at, halo, int(level), float(flicker), when)


def loop(effect, at: str, when: "str | None" = None, on: "str | None" = None, stirs=None) -> Attached:
    """An effect (a name from mod.effect, or an Effect) that goes on for as long as the creature is there. at: a locator or a bone.
    Its light goes along too, and so does an fx.force: a storm that always blows around it. Damage and what is on the screen do not repeat. when: only while this flag is on, or "!flag".

    Smoke, steam and fire go up, unless the locator says which way it looks, `bone.locator("exhaust", (0, 4, 9), looks="back")`, or its bone was turned; anything else goes the way that it looks.
    on: "ground" lets it come out of the ground above or below that place, up to 16 blocks away: steam from cracks around something, whatever the land there looks like. Without ground there is nothing.
    stirs: what makes it stronger, as in fx.lively: `{"hurt": 3, "angry": 2}` gives so many times as many particles, and what orbits goes faster. Java only; on Bedrock it stays the same."""
    at = getattr(at, "name", at)
    if not isinstance(at, str):
        raise McfaError("fx.loop", f"{at!r:.40} is not a locator", 'first the effect, then where: fx.loop(fx.mist("#a8d8e8"), "body")')
    if on not in (None, "ground"):
        raise McfaError(f"fx.loop at {at!r}", f"on={on!r} is not known", 'use on="ground", or leave it out')
    return Attached(at, effect, 0, 0.0, when, on == "ground", _stirs(f"fx.loop at {at!r}", stirs or {}))


def fog_around(fog: str, radius: float = 10.0, when: "str | None" = None) -> Around:
    """A ball of fog (a name from mod.fog) around the creature. Everyone inside sees it."""
    if not 1 <= radius <= 128:
        raise McfaError(f"fog_around {fog!r}", f"radius {radius} is not possible", "use 1 to 128 blocks")
    return Around(fog, float(radius), when)
