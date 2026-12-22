"""What an effect is made of. Both platforms and the preview play exactly these numbers."""
import math
from dataclasses import dataclass, field, replace

from ..errors import McfaError
from ..materials import material as _material
from .sprites import Sprite, check_name, gives_light

FACINGS = ("camera", "ground", "speed", "forward")
# How far before the ground, a wall or a creature a sprite begins to fade, as a share of its size
SOFT = {"cloud": 0.5, "smoke": 0.35, "flame": 0.2, "glow": 0.15, "flash": 0.15}


def _rgba(where: str, value) -> tuple[float, float, float, float]:
    """"#rrggbb", "#rgb" or "#rrggbbaa", or (color, opacity)."""
    opacity = 1.0
    if isinstance(value, (tuple, list)) and len(value) == 2:
        value, opacity = value
    text = str(value).lstrip("#")
    text = "".join(2 * c for c in text) if len(text) in (3, 4) else text
    try:
        parts = [int(text[i:i + 2], 16) / 255 for i in range(0, len(text), 2)]
        if len(parts) not in (3, 4) or not 0 <= opacity <= 1:
            raise ValueError
    except ValueError:
        raise McfaError(where, f"{value!r} is not a color", 'use "#rrggbb", "#rrggbbaa" or ("#rrggbb", opacity)') from None
    return (*(round(p, 4) for p in parts[:3]), round((parts[3] if len(parts) == 4 else 1.0) * opacity, 4))


def _range(v) -> tuple[float, float]:
    return (float(v), float(v)) if isinstance(v, (int, float)) else (float(v[0]), float(v[1]))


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


@dataclass
class Blast:
    """What an effect does to the world. damage: in the middle; it gets less with the distance, and blocks give cover.
    radius: in blocks. blocks: makes a crater (off by default): each block holds out as long as vanilla says, and nothing
    breaks while the game rule mobGriefing is off. fire: leaves fire behind, by the same rule."""
    damage: float = 10.0
    radius: float = 4.0
    knockback: float = 1.0
    blocks: bool = False
    fire: bool = False


@dataclass
class Rubble:
    """Pieces of blocks that fly away: of what lies around the place, or of `block`. They tumble, bounce, lie still and
    shrink away; they never drop anything and are never put back.

    count: how many, up to 64. speed: blocks per second. life: seconds. block: such as "minecraft:glass". size: in blocks,
    one number or (smallest, largest). rough: 0 are cubes, 0.8 are splinters. spin: how fast they turn, in degrees per
    second. spread: degrees around the way of the effect, 180 is every way. material: how they bounce and slide, a name
    from physics.MATERIALS or physics.material(...). dust: some dust and a knock where one lands.
    """
    count: int = 8
    speed: float = 9.0
    life: float = 5.0
    block: "str | None" = None
    size: "float | tuple[float, float]" = (0.2, 0.5)
    rough: float = 0.35
    spin: float = 540.0
    spread: float = 70.0
    material: object = "stone"
    dust: bool = True

    def __post_init__(self):
        self.size, self.material = _range(self.size), _material(self.material)
        if not 0 < self.count <= 64:
            raise McfaError("rubble", f"{self.count} pieces is not possible", "use 1 to 64: every piece is an entity")
        if not 0.05 <= self.size[0] <= self.size[1] <= 4:
            raise McfaError("rubble", f"size {self.size} is not possible", "use 0.05 to 4 blocks, the smallest first")
        for key, high in (("rough", 0.9), ("spread", 180), ("spin", 2000), ("speed", 60), ("life", 60)):
            if not 0 <= getattr(self, key) <= high:
                raise McfaError("rubble", f"{key} {getattr(self, key)} is not possible", f"use 0 to {high}")


@dataclass
class Flash:
    """The whole view lights up for a moment. strength: 0 to 1, close by. radius: in blocks. Players who hide lightning
    flashes in their settings do not see it."""
    color: str = "#ffffff"
    strength: float = 0.5
    seconds: float = 0.25
    radius: float = 24.0


@dataclass(repr=False)
class Effect:
    """Particles, sounds, light, shake and damage that belong together. Add two with +, and start one later with
    `effect.after(0.3)`.

    sounds: list of (seconds, sound, volume, pitch), or only sounds, which come at once. glow: (light level 1..15, seconds, blocks ahead) of
    real light on the blocks around it. shake: (strength, seconds, radius in blocks); strength 1 is a heavy blow close by. What you leave
    out at the end of these is 1 for volume and pitch, and else (12, 0.5, 0) and (0.5, 0.3, 16). length: seconds
    that streams go on when nothing else says so. flash: fx.Flash. rubble: fx.Rubble. bolt: a vanilla lightning bolt,
    only the picture.
    """
    emitters: list[Emitter] = field(default_factory=list)
    sounds: list = field(default_factory=list)
    glow: "tuple[int, float, float] | None" = None
    shake: "tuple[float, float, float] | None" = None
    blast: "Blast | None" = None
    length: float = 2.0
    flash: "Flash | None" = None
    rubble: "Rubble | None" = None
    bolt: bool = False

    def __repr__(self) -> str:
        return f"<effect of {', '.join(dict.fromkeys(getattr(e, 'sprite', '?') for e in self.emitters)) or 'no particles'}>"

    def __post_init__(self):
        if isinstance(self.emitters, Emitter):
            self.emitters = [self.emitters]
        for e in self.emitters:
            if not isinstance(e, Emitter):
                raise McfaError("effect", f"{e!r} is not a kind of particle", "make it with fx.particles(...)")
        several = isinstance(self.sounds, (list, tuple))
        self.sounds = [self._filled("sounds", s if isinstance(s, (list, tuple)) else (0.0, s), (0.0, None, 1.0, 1.0)) for s in (self.sounds if several else [self.sounds])]
        self.glow = self.glow and self._filled("glow", self.glow, (12, 0.5, 0.0))
        self.shake = self.shake and self._filled("shake", self.shake, (0.5, 0.3, 16.0))
        if self.glow and not 1 <= self.glow[0] <= 15:
            raise McfaError("effect", f"light level {self.glow[0]} is not possible", "use 1 to 15")
        if self.flash:
            _rgba("flash", self.flash.color)
            if not 0 < self.flash.strength <= 1:
                raise McfaError("flash", f"strength {self.flash.strength} is not possible", "use a number above 0, up to 1")

    @staticmethod
    def _filled(what: str, given, whole: tuple) -> tuple:
        """What was given, with the rest of `whole` behind it."""
        out = tuple(given) if isinstance(given, (list, tuple)) else (given,)
        if len(out) > len(whole) or len(out) < 2 and what == "sounds" or not all(isinstance(v, (int, float)) for i, v in enumerate(out) if (what, i) != ("sounds", 1)):
            order = {"sounds": "(seconds, sound, volume, pitch)", "glow": "(light level, seconds, blocks ahead)", "shake": "(strength, seconds, radius)"}[what]
            raise McfaError("effect", f"{what}: {given!r:.60} does not fit", f"give {order}; what is last may be left out")
        return out + whole[len(out):]

    def __add__(self, other: "Effect") -> "Effect":
        """Both at once. Of light, shake, flash, damage and rubble, which there can be one of, the strongest stays."""
        if not isinstance(other, Effect):
            return NotImplemented

        def most(a, b, size):
            return a if b is None or a is not None and size(a) >= size(b) else b
        return Effect([*self.emitters, *other.emitters], [*self.sounds, *other.sounds], most(self.glow, other.glow, lambda g: g[0]),
                      most(self.shake, other.shake, lambda s: s[0]), most(self.blast, other.blast, lambda b: b.damage),
                      max(self.length, other.length), most(self.flash, other.flash, lambda f: f.strength),
                      most(self.rubble, other.rubble, lambda r: r.count), self.bolt or other.bolt)

    def after(self, seconds: float) -> "Effect":
        """The same particles and sounds, but later. Light, shake, flash, damage and rubble always come at the start."""
        if seconds < 0:
            raise McfaError("effect.after", f"{seconds} seconds is not possible", "use 0 or more")
        return replace(self, emitters=[replace(e, start=e.start + seconds) for e in self.emitters],
                       sounds=[(t + seconds, *rest) for t, *rest in self.sounds], length=self.length + seconds)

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
