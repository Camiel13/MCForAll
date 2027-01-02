"""What an effect is made of. Both platforms and the preview play exactly these numbers."""
import math
from dataclasses import dataclass, field, replace

from ..errors import McfaError
from .parts import Blast, Bolt, Flash, Glow, Part, Rubble, Shake, between as _range, rgba as _rgba
from .sprites import Sprite, check_name, gives_light

FACINGS = ("camera", "ground", "surface", "level", "speed", "forward", "upright")
MARKS = ("ground", "surface")          # those lie on the blocks
LIGHTER = ("smoke", "puff", "cloud", "flame", "fire")                       # than air
TALLEST = 8.0      # how many times as long as it is wide a particle can be; the same number as in EffectParticle.java
# How far before the ground, a wall or a creature a sprite begins to fade, as a share of its size
SOFT = {"cloud": 0.5, "smoke": 0.35, "puff": 0.35, "flame": 0.2, "glow": 0.15, "flash": 0.15}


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
        """Where it is, from the middle, at part u of its life. axes: across, across and along the axis. angle: degrees around. u: how far in its life, 0 to 1."""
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
    paths: list = field(default_factory=list)          # variants of [(x, y, z, way x, way y, way z, length), ...]
    soft: float = 0.0
    orbit: "Orbit | None" = None
    angle: "float | None" = None
    film: float = 0.0                                  # pictures per second; -1 goes through them once in its life; 0 each particle has one
    bounce: float = 0.0
    gone: bool = False                                 # its life ends where it hits something
    sway: "tuple[float, float] | None" = None
    stretch: float = 0.0
    tall: float = 1.0
    along: float = 0.0                                 # the length of its lines, when they go the way of the effect
    there: bool = False
    trail: "Emitter | None" = None
    end: "Emitter | None" = None
    up: bool = False                                   # whatever way the effect goes
    spots: list = field(default_factory=list)          # for a mark: one at each of these places, as (ahead, right) in blocks
    hollow: float = 0.0                                # of a glow that is carried: how much of it, from the middle, is before the thing that gives the light. Only Bedrock needs it
    vary: float = 0.0                                  # how much smaller than the largest one of them can be, as a share of it
    runs: bool = False                                 # of a mark: a stain, that goes on over the edge of a block
    bedrock: float = 1.0                               # which share of them Bedrock shows
    rises: bool = False                                # lighter than air, and nobody said which way: it goes up when what carries it does not say either

    def aspect(self, size: float, speed: float) -> float:
        """How many times as long as it is wide it is, at a size and a speed."""
        return min(TALLEST, self.tall + (self.stretch * speed / size if self.stretch and size > 1e-6 else 0.0))

    def larger(self, times: float) -> "Emitter":
        """The same, so many times as large, in as many seconds."""
        orbit = replace(self.orbit, radius={t: v * times for t, v in self.orbit.radius}, rise={t: v * times for t, v in self.orbit.rise}) if self.orbit else None
        return replace(self, size=[(t, v * times) for t, v in self.size], area=self.area * times, ahead=self.ahead * times, speed=tuple(v * times for v in self.speed), gravity=self.gravity * times,
                       height=None if self.height is None else self.height * times, orbit=orbit, sway=(self.sway[0] * times, self.sway[1]) if self.sway else None, along=self.along * times,
                       paths=[[(*(round(v * times, 3) for v in p[:3]), *p[3:6], round(p[6] * times, 3)) for p in line] for line in self.paths], spots=[(round(a * times, 3), round(b * times, 3)) for a, b in self.spots],
                       trail=self.trail and self.trail.larger(times), end=self.end and self.end.larger(times))

    def longest(self) -> float:
        return TALLEST if self.stretch or self.paths else self.tall

    def alive(self) -> float:
        """About how many there are at once, with what they leave behind."""
        own = self.burst * max(1, len(self.paths[0]) if self.paths else 1, len(self.spots)) or self.rate * self.life[1]
        left = self.trail.rate * min(self.trail.life[1], self.life[1]) * self.trail.alive_each() if self.trail else 0
        return own * (1 + left + (self.end.burst * self.end.alive_each() * (1 if self.burst else min(1.0, self.end.life[1] / self.life[1])) if self.end else 0))

    def lies(self) -> bool:
        """One picture on the ground that stays where it is: that can be cut to the blocks there, also on Bedrock. The same as in EffectDefinition.java."""
        return self.facing in MARKS and 0 < self.burst <= 2 and not self.area and self.height is None and not self.speed[1] and self.orbit is None

    def alive_each(self) -> float:
        """The same for one of them, that something else leaves."""
        return replace(self, rate=0.0, burst=1).alive()

    def lasts(self) -> float:
        """Seconds until one of them and all that it leaves is gone."""
        return max([self.life[1]] + [self.life[1] + e.lasts() for e in (self.trail, self.end) if e])

    def family(self) -> list:
        """It, and what it leaves behind, as pairs of (what to add to its name, emitter)."""
        return [("", self), *((key + more, e) for key, child in (("t", self.trail), ("e", self.end)) if child for more, e in child.family())]


def particles(sprite, rate: float = 0, burst: int = 0, start: float = 0.0, length: "float | None" = None, spread: float = 0.0,
              area: float = 0.0, flat: bool = False, ahead: float = 0.0, speed=0.0, drag: float = 0.0, gravity: float = 0.0, life=1.0,
              size=0.5, color="#ffffff", light: "bool | None" = None, spin: float = 0.0, facing: str = "camera", collide: "bool | str" = False,
              inherit: float = 0.0, height: "float | None" = None, attach: bool = False, paths=(), soft: "float | None" = None,
              orbit: "Orbit | None" = None, angle: "float | None" = None, film: "float | str" = 0.0, bounce: float = 0.0, sway=None, stretch: float = 0.0, tall: float = 1.0,
              trail: "Emitter | None" = None, end: "Emitter | None" = None, along: bool = False, there: bool = False, up: "bool | None" = None, spots=(), vary: float = 0.0,
              runs: "bool | None" = None, bedrock: float = 1.0) -> Emitter:
    """One kind of particle in an effect.

    sprite: glow, flame, fire, smoke, puff, cloud, spark, ember, ring, flash, chunk, beam, shaft, star, dot, drop, leaf, flake, bubble, slash, circle, shard, spiral, scorch, heart
    or note, or one of your own: `fx.sprite([".X.", "XXX", ".X."])`. rate: particles per second, or burst: all at once.
    start, length: when it begins and for how many seconds (default: as long as the effect plays). spread: degrees away
    from forward, 180 is every way. area: radius in which they begin. flat: only sideways, along the ground. ahead: how
    far in front it begins, and with facing="level" how high. speed, life: a number or (least, most). drag: how fast it slows down, per second. gravity: 20
    falls like an item, below 0 rises. size: how wide, in blocks. size, color: one value or {part of its life: value}, such as {0: 0.2, 1: 1.5} and
    {0: "#ffe9a0", 1: ("#802010", 0)} with an opacity; a list of colors is what they go through. light: adds to what is behind it, instead of covering it (default:
    what shines). spin: most degrees per second. angle: how far it is turned at first, in degrees; it then turns exactly `spin` per second (default: any
    angle, for what spins). facing: camera, ground (a mark that lies on the blocks under it, up to 1.5 blocks lower, over steps and down their
    sides), surface (the same on what is nearest, within a block: the floor, a wall or a ceiling), level (flat in the air), speed (its top where it goes), forward (square to the way of the effect, as a slash or a gate) or upright (it turns to the camera but stays
    straight up: a flame, a pillar of light). orbit: fx.Orbit(...), to go around. collide: stops at blocks and slides
    on; with bounce, 0 to 1, it jumps up again; "end" is that its life ends there: a raindrop. inherit: share of the speed of whatever it comes out of. height: they begin in a flat box, `area` to every
    side and this high, instead of a ball. attach: they stay with whatever they come out of, such as a glow around a lamp.
    paths: for lines such as lightning, see fx.lightning and fx.arc: variants of [(x, y, z, way x, way y, way z, length), ...], with one
    particle for each piece; `size` is then how wide it is. soft: how far before the ground, a wall or a creature it fades out, as a share of its size, so that
    no line shows where they meet; 0 is a hard edge (default: soft for clouds, smoke, fire and glows). Only on Java.

    What makes it richer. vary: no two as large: 0.6 is that the smallest is 60% smaller than `size` says; size=(0.1, 0.3) says the same with the smallest and the largest. film: it goes through the pictures of its sprite, so many per second, or "life" for once in its life (fire, puff, or your own with more frames).
    sway: (blocks, seconds) that it swings from side to side, such as (0.4, 2) for a leaf. tall: how many times as high as wide it is, up to 8, with facing camera,
    speed or upright. stretch: with facing="speed" it is as much longer as it goes in so many seconds: 0.05 makes sparks into streaks. trail: what it
    leaves on its way, itself `fx.particles(..., rate=20)`: smoke behind a piece of debris. end: what comes when its life is over, `fx.particles(..., burst=12)`: the stars of a
    rocket, the splash of a drop. Both go up when they have a speed, or everywhere with spread=180. along: the lines of `paths` go
    the way of the effect (forward is z) and reach to where it is aimed: see fx.arc. there: it begins at that far end. up: True goes up, whatever way the effect is played, and False never by itself (default:
    smoke, puffs, clouds and flames that do not fall go up when a creature or a thing always carries them, from a locator that does not say which way it looks).
    spots: for a mark on the ground (facing="ground", burst=1): one at each of these places, `[(ahead, right), ...]` in blocks over the ground, up and down with it: the shape of
    a blow that comes, see fx.warn. runs: a mark goes on over the edge of a block as something wet would, and on Bedrock ends there; False: a side shows what is at its edge, all the way down, so
    that a ring stays a ring (default: True for scorch and for a sprite of your own).
    bedrock: which share of them Bedrock players get, 0.4 is four of ten: for what fills the air, as a phone has to draw it too and its screen is small. Of a burst at least one is left.
    """
    where = f"particles {sprite!r}"
    check_name(where, sprite)
    if paths:
        rate, burst, facing = 0, 1, "speed"
    if not rate and not burst:
        raise McfaError(where, "it has no rate and no burst", "give rate=30 for a stream, or burst=20 for all at once")
    if facing not in FACINGS:
        raise McfaError(where, f"unknown facing {facing!r}", f"use {', '.join(FACINGS)}")
    if facing in MARKS and ahead:
        raise McfaError(where, f"ahead={ahead:g}, but it lies on the blocks", 'leave out ahead, or let it float at that height with facing="level"')
    if orbit is not None and not isinstance(orbit, Orbit):
        raise McfaError(where, f"orbit={orbit!r} is not possible", "write orbit=fx.Orbit(radius=2, turn=90)")
    if orbit and (speed or gravity or drag or flat or collide or height is not None or paths):
        raise McfaError(where, "with an orbit it does not listen to speed, gravity, drag, flat, collide, height or paths", "leave those out, and let radius and rise of fx.Orbit say how it moves")
    if film == "life":
        film = -1
    if not isinstance(film, (int, float)) or film < -1 or film > 60:
        raise McfaError(where, f"film={film!r} is not possible", 'use pictures per second, such as 12, or "life" for once in its life')
    if (stretch or tall != 1) and not (0 <= stretch <= 1 and 1 <= tall <= TALLEST and facing in ("speed", "upright", "camera")) or stretch and facing != "speed":
        raise McfaError(where, f"tall={tall:g}, stretch={stretch:g} and facing={facing!r} do not go together", 'use tall from 1 to 8 with facing "camera", "speed" or "upright", and stretch from 0 to 1 with "speed"')
    if collide not in (True, False, "end") or not 0 <= bounce <= 1 or bounce and collide is not True:
        raise McfaError(where, f"collide={collide!r}, bounce={bounce:g} is not possible", 'use collide=True, with bounce from 0 to 1, or collide="end"')
    if sway is not None and not (isinstance(sway, (tuple, list)) and len(sway) == 2 and sway[0] >= 0 and sway[1] > 0.1) or sway and orbit:
        raise McfaError(where, f"sway={sway!r} is not possible", "write sway=(0.4, 2): so many blocks to each side, there and back in so many seconds; not with an orbit")
    if up is not None and paths:
        raise McfaError(where, "a line does not listen to up: it goes as it is drawn", "leave up out; in paths the second number is how high, and along=True lets the line go the way of the effect")
    if along and not paths or there and (attach or paths):
        raise McfaError(where, "along is for lines, and there for what is no line", "give paths too, or use fx.arc or fx.ray")
    for what, child in (("trail", trail), ("end", end)):
        if child is None:
            continue
        if not isinstance(child, Emitter) or child.paths or child.attach or child.start or child.orbit or not (child.rate if what == "trail" else child.burst):
            raise McfaError(where, f"{what}: that cannot be left behind", f"write {what}=fx.particles(..., {'rate=20' if what == 'trail' else 'burst=12'}), without start, attach, orbit or paths")
        if any(len(key) > 1 for key, _ in child.family()):
            raise McfaError(where, f"{what}: what it leaves, leaves something that leaves something", "at most two after each other: that is many particles")
    try:
        spots = [(round(float(a), 3), round(float(b), 3)) for a, b in spots]
    except (TypeError, ValueError):
        raise McfaError(where, f"spots={spots!r:.60} is not possible", "write (ahead, right) in blocks for each: spots=[(1, 0), (2, 0)]") from None
    if not isinstance(bedrock, (int, float)) or not 0 < bedrock <= 1:
        raise McfaError(where, f"bedrock={bedrock!r} is not possible", "use a share from 0.05 to 1: 0.4 is four of ten")
    if spots and (facing != "ground" or burst != 1 or orbit or area or _range(speed)[1] or height is not None or attach or len(spots) > 64):
        raise McfaError(where, "spots are for marks that stay where they are, 64 at most", 'use facing="ground" and burst=1, without speed, area, height, orbit and attach')
    if (trail or end) and paths:
        raise McfaError(where, "a line leaves nothing behind", "put it on particles of their own")
    life = _range(life)
    if not 0 < life[0] <= life[1]:
        raise McfaError(where, f"life {life} is not possible", "use seconds above 0, the shortest first")
    if soft is None:
        soft = SOFT.get(str(sprite), 0.0) if facing == "camera" else 0.0
    if not 0 <= soft <= 2:
        raise McfaError(where, f"soft {soft} is not possible", "use 0 to 2, as a share of its size")
    if isinstance(size, (tuple, list)):
        least, size = _range(size)
        vary = max(vary, 1 - least / size) if size > 0 else vary
    if not 0 <= vary < 1 or vary and (paths or facing in MARKS):
        raise McfaError(where, f"vary {vary:g} is not possible here", "use 0 to 0.95, for particles: a line and a mark on the ground have the size that you give")
    sizes = sorted(size.items()) if isinstance(size, dict) else [(0.0, size)]
    if isinstance(color, (list, tuple)) and len(color) > 1 and all(isinstance(c, str) for c in color):
        color = {i / (len(color) - 1): c for i, c in enumerate(color)}
    colors = sorted(color.items()) if isinstance(color, dict) else [(0.0, color)]
    return Emitter(sprite, gives_light(sprite) if light is None else bool(light), float(rate), int(burst), float(start),
                   None if length is None else float(length), float(spread), float(area), bool(flat), float(ahead), _range(speed),
                   float(drag), float(gravity), life, [(float(t), float(v)) for t, v in sizes],
                   [(float(t), _rgba(where, v)) for t, v in colors], float(spin), facing, bool(collide), float(inherit),
                   None if height is None else float(height), bool(attach),
                   [[tuple(round(float(v), 3) for v in p) for p in line] for line in paths], float(soft), orbit,
                   None if angle is None else float(angle), float(film), float(bounce), collide == "end", (float(sway[0]), float(sway[1])) if sway else None, float(stretch), float(tall),
                   max(z + wz * long / 2 for line in paths for _, _, z, _, _, wz, long in line) if along else 0.0, bool(there), trail, end, bool(up), spots,
                   vary=round(float(vary), 3), runs=facing in MARKS and (isinstance(sprite, Sprite) or sprite == "scorch" if runs is None else bool(runs)), bedrock=float(bedrock), rises=up is None and str(sprite) in LIGHTER and gravity <= 0 and not (flat or orbit or paths or facing in (*MARKS, "forward")))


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

    def sound(self, name, at: float = 0.0, volume: float = 1.0, pitch: float = 1.0) -> "Effect":
        """The same with a sound at so many seconds: `fx.arc().sound(sound.zap())`. name: one of mod.sound, a sound itself, or one of the game."""
        return replace(self, sounds=[*self.sounds, (at, name, volume, pitch)])

    def after(self, seconds: float) -> "Effect":
        """The same, but so many seconds later."""
        if seconds < 0:
            raise McfaError("effect.after", f"{seconds} seconds is not possible", "use 0 or more")
        return Effect([replace(e, start=e.start + seconds) for e in self.emitters], [(t + seconds, *rest) for t, *rest in self.sounds], length=self.length + seconds,
                      parts=[replace(p, start=p.start + seconds) for p in self.parts])

    def larger(self, times: float) -> "Effect":
        """The same, but so many times as large, in as many seconds: for a creature that is twice as large, `fx.explosion(3).larger(2)`. What it does goes along: how far a blast, a push, a light and a
        shake reach, but not how hard they are, nor sounds, titles and the camera. times: below 1 is smaller."""
        if not isinstance(times, (int, float)) or not 0.05 <= times <= 20:
            raise McfaError("effect.larger", f"{times!r} times is not possible", "use 0.05 to 20; 1 is as it is")
        return replace(self, emitters=[e.larger(times) for e in self.emitters], parts=[p.larger(times) for p in self.parts])

    def over(self) -> float:
        """Seconds until everything in it is over, but for what lies around after a blast."""
        return max([self.lasts(), *(t for t, *_ in self.sounds), *(p.start + p.lasts() for p in self.parts)])

    def lasts(self) -> float:
        """Seconds until its last particle is gone."""
        return max([e.start + (0 if e.burst else self.length if e.length is None else e.length) + e.lasts() for e in self.emitters] + [0.0])

    def most(self) -> float:
        """About how many particles there are at its busiest moment."""
        spans = [(e.start, e.start + (0 if e.burst else self.length if e.length is None else e.length) + e.lasts(), e.alive()) for e in self.emitters]
        return max([sum(n for a, b, n in spans if a <= t < b) for t, _, _ in spans] + [0.0])

    def reach(self) -> float:
        """How far its lines go, for an effect that can be aimed at a place; 0 is for one that cannot."""
        return max([e.along for e in self.emitters] + [0.0])


def at(keys, u: float):
    """A size or color at part u of a life: straight lines between the keys."""
    if u <= keys[0][0]:
        return keys[0][1]
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if u <= t1:
            w = (u - t0) / max(t1 - t0, 1e-9)
            return a + (b - a) * w if isinstance(a, float) else tuple(p + (q - p) * w for p, q in zip(a, b))
    return keys[-1][1]
