"""What an effect is made of. Both platforms and the preview play exactly these numbers."""
import math
from dataclasses import dataclass, field, replace

from ..errors import McfaError
from .parts import Blast, Bolt, Flash, Glow, Part, Rubble, Shake, between as _range, rgba as _rgba
from .sprites import Sprite, check_name, gives_light

FACINGS = ("camera", "ground", "speed", "forward")
# How far before the ground, a wall or a creature a sprite begins to fade, as a share of its size
SOFT = {"cloud": 0.5, "smoke": 0.35, "flame": 0.2, "glow": 0.15, "flash": 0.15}


@dataclass
class Orbit:
    """Particles that go around the place they come out of, for `fx.particles(orbit=fx.Orbit(...))`: a halo, a whirl, a tornado, a spell that gathers,
    a double helix. It says where they are, so speed, drag and gravity do nothing.

    radius: blocks from the middle; rise: blocks along the axis; both one number or {part of its life: value}, such as {0: 3, 1: 0} for what is drawn in.
    turn: degrees per second that each goes around. around: "up", "forward" (the way that the effect goes) or "any" (each its own way, which fills a ball).
    arms: they begin at so many places around the middle instead of everywhere, and those places go around at `sweep` degrees per second: with
    turn=0 that draws spirals. In something that repeats, let `sweep` times its length be whole turns.
    """
    radius: object = 1.0
    turn: float = 90.0
    rise: object = 0.0
    arms: int = 0
    sweep: float = 0.0
    around: str = "up"

    def __post_init__(self):
        if self.around not in ("up", "forward", "any"):
            raise McfaError("fx.Orbit", f"around={self.around!r} is not known", 'use "up", "forward" or "any"')
        if not 0 <= self.arms <= 64:
            raise McfaError("fx.Orbit", f"arms={self.arms} is not possible", "use 0 for everywhere, or up to 64")
        try:
            self.radius, self.rise = ([(float(t), float(x)) for t, x in sorted(v.items())] if isinstance(v, dict) else [(0.0, float(v))] for v in (self.radius, self.rise))
        except (TypeError, ValueError):
            raise McfaError("fx.Orbit", "radius and rise are numbers, or numbers over its life", "write radius=2, or radius={0: 3, 1: 0}") from None

    def place(self, axes, angle: float, u: float) -> tuple:
        """Where it is, from the middle, at part u of its life. axes: across, across and along the axis."""
        a, b, c = axes
        far, high = at(self.radius, u), at(self.rise, u)
        cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        return tuple((x * cos + y * sin) * far + z * high for x, y, z in zip(a, b, c))


@dataclass
class Emitter:
    """One kind of particle. Sizes and distances in blocks, speeds in blocks per second, angles in degrees."""
    sprite: "str | Sprite"
    light: bool
    rate: float
    burst: int
    start: float
    length: "float | None"
    spread: float
    area: float
    flat: bool
    ahead: float
    speed: tuple[float, float]
    drag: float
    gravity: float
    life: tuple[float, float]
    size: list[tuple[float, float]]
    color: list[tuple[float, tuple[float, float, float, float]]]
    spin: float
    facing: str
    collide: bool
    inherit: float
    height: "float | None" = None
    attach: bool = False
    paths: list = field(default_factory=list)          # variants of [(x, y, z, way x, way y, way z, size), ...]
    soft: float = 0.0
    orbit: "Orbit | None" = None
    angle: "float | None" = None


def particles(sprite, rate: float = 0, burst: int = 0, start: float = 0.0, length: "float | None" = None, spread: float = 0.0,
              area: float = 0.0, flat: bool = False, ahead: float = 0.0, speed=0.0, drag: float = 0.0, gravity: float = 0.0, life=1.0,
              size=0.5, color="#ffffff", light: "bool | None" = None, spin: float = 0.0, facing: str = "camera", collide: bool = False,
              inherit: float = 0.0, height: "float | None" = None, attach: bool = False, paths=(), soft: "float | None" = None,
              orbit: "Orbit | None" = None, angle: "float | None" = None) -> Emitter:
    """One kind of particle in an effect.

    sprite: glow, flame, smoke, cloud, spark, ember, ring, flash, chunk, beam, star, dot, drop, leaf, flake, bubble, slash, circle, shard, spiral, heart or
    note, or one of your own: `fx.sprite([".X.", "XXX", ".X."])`. rate: particles per second, or burst: all at once.
    start, length: when it begins and for how many seconds (default: as long as the effect plays). spread: degrees away
    from forward, 180 is every way. area: radius in which they begin. flat: only sideways, along the ground. ahead: how
    far in front it begins, and with facing="ground" how high. speed, life: a number or (least, most). drag: how fast it slows down, per second. gravity: 20
    falls like an item, below 0 rises. size, color: one value or {part of its life: value}, such as {0: 0.2, 1: 1.5} and
    {0: "#ffe9a0", 1: ("#802010", 0)} with an opacity. light: adds to what is behind it, instead of covering it (default:
    what shines). spin: most degrees per second. angle: how far it is turned at first, in degrees; it then turns exactly `spin` per second (default: any
    angle, for what spins). facing: camera, ground (flat on it), speed (its top where it goes) or forward (square to the way of the effect, as a
    slash or a gate). orbit: fx.Orbit(...), to go around. collide: stops at blocks. inherit: share of the speed of whatever it comes out of. height: they begin in a flat box, `area` to every
    side and this high, instead of a ball. attach: they stay with whatever they come out of, such as a glow around a lamp.
    paths: for lines such as lightning, see fx.lightning: variants of [(x, y, z, way x, way y, way z, size), ...], with one
    particle for each. soft: how far before the ground, a wall or a creature it fades out, as a share of its size, so that
    no line shows where they meet; 0 is a hard edge (default: soft for clouds, smoke, fire and glows). Only on Java.
    """
    where = f"particles {sprite!r}"
    check_name(where, sprite)
    if paths:
        rate, burst, facing = 0, 1, "speed"
    if not rate and not burst:
        raise McfaError(where, "it has no rate and no burst", "give rate=30 for a stream, or burst=20 for all at once")
    if facing not in FACINGS:
        raise McfaError(where, f"unknown facing {facing!r}", f"use {', '.join(FACINGS)}")
    if orbit is not None and not isinstance(orbit, Orbit):
        raise McfaError(where, f"orbit={orbit!r} is not possible", "write orbit=fx.Orbit(radius=2, turn=90)")
    if orbit and (speed or gravity or drag or flat or collide or height is not None or paths):
        raise McfaError(where, "with an orbit it does not listen to speed, gravity, drag, flat, collide, height or paths", "leave those out, and let radius and rise of fx.Orbit say how it moves")
    life = _range(life)
    if not 0 < life[0] <= life[1]:
        raise McfaError(where, f"life {life} is not possible", "use seconds above 0, the shortest first")
    if soft is None:
        soft = SOFT.get(str(sprite), 0.0) if facing == "camera" else 0.0
    if not 0 <= soft <= 2:
        raise McfaError(where, f"soft {soft} is not possible", "use 0 to 2, as a share of its size")
    sizes = sorted(size.items()) if isinstance(size, dict) else [(0.0, size)]
    colors = sorted(color.items()) if isinstance(color, dict) else [(0.0, color)]
    return Emitter(sprite, gives_light(sprite) if light is None else bool(light), float(rate), int(burst), float(start),
                   None if length is None else float(length), float(spread), float(area), bool(flat), float(ahead), _range(speed),
                   float(drag), float(gravity), life, [(float(t), float(v)) for t, v in sizes],
                   [(float(t), _rgba(where, v)) for t, v in colors], float(spin), facing, bool(collide), float(inherit),
                   None if height is None else float(height), bool(attach),
                   [[tuple(round(float(v), 3) for v in p) for p in line] for line in paths], float(soft), orbit,
                   None if angle is None else float(angle))


@dataclass(init=False, repr=False)
class Effect:
    """Particles, sounds, light, damage and effects on the screen that belong together. Add two with +, and start one later with `effect.after(0.3)`.

    sounds: list of (seconds, sound, volume, pitch), or only sounds, which come at once. What you leave out at the end is 1. length: seconds that streams go on
    when nothing else says so. The rest comes at the start, one of each or a list of them: glow: (light level 1..15, seconds, blocks ahead) of real light on the
    blocks around it. shake: (strength, seconds, radius in blocks); strength 1 is a heavy blow close by. blast: fx.Blast. flash: fx.Flash. rubble: fx.Rubble.
    bolt: a vanilla lightning bolt, only the picture. parts: all of these, each with its own `start`.
    """
    emitters: list[Emitter]
    sounds: list
    parts: list[Part]
    length: float

    def __init__(self, emitters=(), sounds=(), glow=None, shake=None, blast=None, length: float = 2.0, flash=None, rubble=None, bolt: bool = False, parts=()):
        self.emitters = [emitters] if isinstance(emitters, Emitter) else list(emitters)
        for e in self.emitters:
            if not isinstance(e, Emitter):
                raise McfaError("effect", f"{e!r} is not a kind of particle", "make it with fx.particles(...)")
        self.sounds = [self._filled("sounds", s if isinstance(s, (list, tuple)) else (0.0, s), (0.0, None, 1.0, 1.0)) for s in (sounds if isinstance(sounds, (list, tuple)) else [sounds])]
        self.length = float(length)
        self.parts = list(parts)
        for what, given, kind, whole in (("glow", glow, Glow, (12, 0.5, 0.0)), ("shake", shake, Shake, (0.5, 0.3, 16.0)), ("blast", blast, Blast, None), ("flash", flash, Flash, None),
                                         ("rubble", rubble, Rubble, None), ("bolt", bolt and Bolt(), Bolt, None)):
            for one in given if isinstance(given, list) else [given] if given else []:
                self.parts.append(one if isinstance(one, kind) or whole is None else kind(*self._filled(what, one, whole)))
                if not isinstance(self.parts[-1], kind):
                    raise McfaError("effect", f"{what}: {one!r:.60} does not fit", f"give fx.{kind.__name__}(...)")
        for p in self.parts:
            if not isinstance(p, Part):
                raise McfaError("effect", f"{p!r:.60} is not a part of an effect", "add two effects with +: fx.burst() + fx.shake()")

    def __repr__(self) -> str:
        return f"<effect of {', '.join(dict.fromkeys([str(e.sprite) for e in self.emitters] + [p.kind for p in self.parts])) or 'nothing that shows'}>"

    @staticmethod
    def _filled(what: str, given, whole: tuple) -> tuple:
        """What was given, with the rest of `whole` behind it."""
        out = tuple(given) if isinstance(given, (list, tuple)) else (given,)
        if len(out) > len(whole) or len(out) < 2 and what == "sounds" or not all(isinstance(v, (int, float)) for i, v in enumerate(out) if (what, i) != ("sounds", 1)):
            order = {"sounds": "(seconds, sound, volume, pitch)", "glow": "(light level, seconds, blocks ahead)", "shake": "(strength, seconds, radius)"}[what]
            raise McfaError("effect", f"{what}: {given!r:.60} does not fit", f"give {order}; what is last may be left out")
        return out + whole[len(out):]

    def of(self, kind) -> list:
        """Its parts of one kind, such as fx.Blast."""
        return [p for p in self.parts if isinstance(p, kind)]

    def __add__(self, other: "Effect") -> "Effect":
        """Both at once, with all that is in them."""
        if not isinstance(other, Effect):
            return NotImplemented
        return Effect([*self.emitters, *other.emitters], [*self.sounds, *other.sounds], length=max(self.length, other.length), parts=[*self.parts, *other.parts])

    def after(self, seconds: float) -> "Effect":
        """The same, but so many seconds later."""
        if seconds < 0:
            raise McfaError("effect.after", f"{seconds} seconds is not possible", "use 0 or more")
        return Effect([replace(e, start=e.start + seconds) for e in self.emitters], [(t + seconds, *rest) for t, *rest in self.sounds], length=self.length + seconds,
                      parts=[replace(p, start=p.start + seconds) for p in self.parts])

    def over(self) -> float:
        """Seconds until everything in it is over, but for what lies around after a blast."""
        return max([self.lasts(), *(t for t, *_ in self.sounds), *(p.start + p.lasts() for p in self.parts)])

    def lasts(self) -> float:
        """Seconds until its last particle is gone."""
        return max([e.start + (0 if e.burst else self.length if e.length is None else e.length) + e.life[1] for e in self.emitters] + [0.0])


def at(keys, u: float):
    """A size or color at part u of a life: straight lines between the keys."""
    if u <= keys[0][0]:
        return keys[0][1]
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if u <= t1:
            w = (u - t0) / max(t1 - t0, 1e-9)
            return a + (b - a) * w if isinstance(a, float) else tuple(p + (q - p) * w for p, q in zip(a, b))
    return keys[-1][1]
