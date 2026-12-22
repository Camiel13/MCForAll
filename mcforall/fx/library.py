"""Ready-made effects. Every number is a parameter of fx.particles, so copy one to make your own."""
import functools
import inspect

import numpy as np

from ..errors import McfaError
from .effect import Effect, Orbit, particles
from .parts import Blast, Flash, Rubble
from .sprites import Sprite

# core, hot, middle, dark, smoke, dust
PALETTES = {
    "fire": ("#fff6d8", "#ffc64a", "#ff7a18", "#a8200a", "#4b423d", "#9a8b7a"),
    "frost": ("#ffffff", "#bff3ff", "#5cc4ff", "#1c4fb0", "#c8d8e4", "#dfeaf2"),
    "soul": ("#eaffff", "#8ff6ee", "#23b9c4", "#0b4a66", "#1c2a30", "#5f7a80"),
    "poison": ("#f7ffd0", "#c8f04a", "#5fb81e", "#1f5a14", "#2a3320", "#7c8a55"),
    "void": ("#ffe8ff", "#e08cff", "#8a2be2", "#31095e", "#17101f", "#5a4a68"),
}


def _any_order(make):
    """A color, a sprite, a palette, a block and numbers say themselves what they are, so they may come in any order: wave(3, "#59e0c8") is wave("#59e0c8", 3)."""
    names = list(inspect.signature(make).parameters)

    @functools.wraps(make)
    def made(*given, **more):
        named = {}
        for v in given:
            texts = ("color", "palette") if isinstance(v, (list, tuple)) and isinstance(v[0], (str, tuple, list)) or isinstance(v, str) and v[:1] == "#" else ("sprite", "palette", "block") if isinstance(v, (str, Sprite)) else ()
            name = next((n for n in texts if n in names), None) or next((n for n in names if n not in ("color", "sprite", "palette", "block", *named, *more)), None)
            if name is None or name in named or name in more:
                return make(*given, **more)                                     # that cannot be: let Python say so
            named[name] = v
        return make(**named, **more)
    return made


def palette(value) -> tuple:
    """A palette by name, or your own six colors: core, hot, middle, dark, smoke, dust."""
    if isinstance(value, str):
        if value not in PALETTES:
            raise McfaError("palette", f"unknown palette {value!r}", f"use {', '.join(PALETTES)}, or six colors")
        return PALETTES[value]
    if len(value) != 6:
        raise McfaError("palette", f"it has {len(value)} colors", "give six: core, hot, middle, dark, smoke, dust")
    return tuple(value)


def _many(count: float) -> float:
    """Fewer particles on lite, more on epic."""
    from ..project import active_detail
    return count * active_detail().pick(0.5, 1.0, 1.5)


@_any_order
def fire_breath(palette="fire", length: float = 9.0, width: float = 1.0, sound=None) -> Effect:
    """A stream of fire from wherever it is put: a white-hot core, flames that grow and cool, smoke, embers and a glow.

    palette: a name from fx.PALETTES or six colors. length: how far it reaches, in blocks. width: 1 is about three blocks
    wide at the end. sound: plays at the start.
    """
    core, hot, middle, dark, smoke, _ = _palette(palette)
    v, w = length * 2.0, width
    return Effect([
        particles("smoke", rate=_many(14), start=0.12, spread=8 * w, ahead=length * 0.12, speed=(v * 0.6, v * 0.85), drag=1.9, gravity=-2.2,
                  life=(0.9, 1.6), size={0: 0.4 * w, 1: 2.4 * w}, color={0: (smoke, 0), 0.3: (smoke, 0.5), 0.6: (smoke, 0.35), 1: (smoke, 0)},
                  spin=60, collide=True, inherit=0.5),
        particles("flame", rate=_many(100), spread=8.5 * w, speed=(v * 0.75, v * 1.05), drag=1.5, gravity=-1.6, life=(0.45, 0.75),
                  size={0: 0.45 * w, 0.4: 1.35 * w, 1: 2.3 * w},
                  color={0: (hot, 0.8), 0.3: (middle, 0.75), 0.65: (dark, 0.55), 1: (dark, 0)}, spin=160, collide=True, inherit=0.6),
        particles("flame", rate=_many(45), spread=8 * w, speed=(v * 0.8, v * 1.1), drag=1.4, gravity=-2.2, life=(0.4, 0.8),
                  size={0: 0.3 * w, 0.6: 0.75 * w, 1: 0.9 * w},
                  color={0: (core, 0.8), 0.4: (hot, 0.75), 0.75: (middle, 0.6), 1: (dark, 0)}, spin=260, collide=True, inherit=0.6),
        particles("flame", rate=_many(70), spread=3 * w, speed=(v * 0.9, v * 1.1), drag=1.2, life=(0.22, 0.4),
                  size={0: 0.4 * w, 1: 1.1 * w}, color={0: (core, 0.95), 0.4: (hot, 0.8), 1: (middle, 0)}, spin=200, collide=True, inherit=0.6),
        particles("glow", rate=24, speed=(v * 0.2, v * 0.5), life=(0.1, 0.16), size=1.7 * w, color={0: (middle, 0.5), 1: (middle, 0)}, inherit=1),
        particles("ember", rate=_many(26), spread=13 * w, speed=(v * 0.5, v * 1.1), drag=1.4, gravity=5, life=(0.6, 1.3),
                  size={0: 0.14, 1: 0.06}, color={0: core, 0.5: hot, 1: (middle, 0.4)}, collide=True, inherit=0.6),
    ], sounds=[(0.0, sound, 1.6, 1.0)] if sound else [], glow=(13, 0.2, length * 0.45))


def _phases(size: float, palette) -> dict:
    """The particles of an explosion per phase, each with its place in the drawing order: smoke lies under fire."""
    core, hot, middle, dark, smoke, dust = _palette(palette)
    s = float(size)
    up = s * 0.3                                       # the ground cuts off whatever starts on it
    return {
        "smoke": [
            (0, particles("smoke", burst=round(_many(22)), start=0.15, spread=110, area=s * 0.45, ahead=up * 1.4, speed=(s * 0.4, s * 2.2), drag=2.1, gravity=-1.0,
                          life=(1.2, 2.6), size={0: s * 0.25, 0.25: s * 0.7, 1: s * 1.1},
                          color={0: (dark, 0), 0.1: (dark, 0.3), 0.3: (smoke, 0.7), 0.5: (smoke, 0.5), 1: (smoke, 0)}, spin=35)),
            (1, particles("smoke", burst=round(_many(14)), start=0.3, spread=28, area=s * 0.3, ahead=up * 2, speed=(s * 0.7, s * 2.3), drag=1.1, gravity=-0.8,
                          life=(1.6, 3.2), size={0: s * 0.25, 0.4: s * 0.8, 1: s * 1.3},
                          color={0: (smoke, 0), 0.12: (smoke, 0.6), 0.5: (smoke, 0.45), 1: (smoke, 0)}, spin=30))],
        "fireball": [
            (2, particles("flame", burst=round(_many(20)), start=0.15, spread=120, area=s * 0.45, ahead=up * 1.2, speed=(s * 0.5, s * 1.9), drag=3, gravity=-2.5,
                          life=(0.3, 0.8), size={0: s * 0.2, 0.4: s * 0.5, 1: s * 0.35}, color={0: (core, 0.8), 0.3: (hot, 0.8), 0.7: (middle, 0.6), 1: (dark, 0)}, spin=180)),
            (5, particles("flame", burst=round(_many(40)), spread=110, area=s * 0.25, ahead=up, speed=(s * 0.8, s * 3.2), drag=4.5, gravity=-1.5, life=(0.4, 0.95),
                          size={0: s * 0.35, 0.3: s * 0.8, 1: s * 0.95},
                          color={0: (core, 0.9), 0.15: (hot, 0.85), 0.45: (middle, 0.7), 0.75: (dark, 0.55), 1: (dark, 0)}, spin=110))],
        "shockwave": [
            (3, particles("smoke", burst=round(_many(30)), flat=True, area=s * 0.2, speed=(s * 2.4, s * 3.4), drag=3.2, gravity=-0.3, life=(0.6, 1.2),
                          size={0: s * 0.15, 1: s * 0.7}, color={0: (dust, 0.8), 0.5: (dust, 0.6), 1: (dust, 0)}, spin=50)),
            (7, particles("ring", burst=1, life=0.5, size={0: s * 0.6, 0.4: s * 3.0, 1: s * 4.2}, color={0: (hot, 0.9), 0.5: (middle, 0.5), 1: (dark, 0)},
                          facing="ground"))],
        "debris": [
            (4, particles("chunk", burst=round(_many(24)), spread=75, speed=(s * 2.2, s * 4.6), gravity=20, drag=0.25, life=(0.9, 1.7),
                          size={0: s * 0.1, 0.85: s * 0.09, 1: 0}, color=dust, spin=600, collide=True))],
        "sparks": [
            (6, particles("spark", burst=round(_many(34)), spread=100, ahead=up, speed=(s * 3, s * 6.5), drag=2.2, gravity=7, life=(0.35, 0.85),
                          size={0: s * 0.22, 1: s * 0.1}, color={0: core, 0.4: hot, 1: (middle, 0)}, facing="speed"))],
        "flash": [
            (8, particles("glow", burst=2, ahead=up, life=(0.35, 0.45), size={0: s * 2.4, 1: s * 3.2}, color={0: (hot, 0.8), 1: (middle, 0)})),
            (9, particles("flash", burst=2, ahead=up * 1.3, life=(0.12, 0.2), size={0: s * 1.6, 1: s * 3.4}, color={0: core, 1: (hot, 0)}, spin=90))],
        "embers": [
            (10, particles("ember", burst=round(_many(26)), start=0.1, spread=95, area=s * 0.4, ahead=up, speed=(s * 0.6, s * 2.6), drag=1.6, gravity=2.2,
                           life=(1.6, 3.6), size={0: 0.16, 0.8: 0.11, 1: 0.04}, color={0: core, 0.2: hot, 0.7: (middle, 0.9), 1: (dark, 0)}, collide=True)),
            (11, particles("glow", burst=round(_many(5)), start=0.25, area=s * 0.5, height=0.1, life=(1.4, 2.6), size=s * 0.7,
                           color={0: (middle, 0), 0.15: (middle, 0.3), 1: (dark, 0)}))],
    }


PHASES = ("flash", "fireball", "shockwave", "debris", "sparks", "smoke", "embers")


@_any_order
def explosion(size: float = 3.0, palette="fire", strength: float = 10.0, blocks: bool = False, fire: bool = False,
              sound=None, shake: float = 1.0, glow: int = 15, phases=PHASES, rubble=0) -> Effect:
    """A blast, from phases that you choose: flash, fireball, shockwave along the ground, debris, sparks, a column of smoke
    and embers that glow on, with light, shake and damage.

    size: radius in blocks. palette: a name from fx.PALETTES or six colors. strength: damage in the middle, 0 for only the
    picture. blocks: makes a crater (off by default), see fx.Blast. fire: leaves fire behind. sound: plays at once. shake:
    how much the camera of players near it shakes, 0 is not. glow: light level on the blocks around it, 0 is none.
    phases: names from fx.PHASES, all by default. rubble: how many pieces of the blocks around it fly away, or an
    fx.Rubble(...) with their size, spin and material. For more say over a phase,
    make it on its own and add it: `fx.explosion(3, phases=("fireball",)) + fx.phase("smoke", 5).after(0.2)`.
    """
    parts, unknown = _phases(size, palette), [p for p in phases if p not in PHASES]
    if unknown:
        raise McfaError("explosion", f"unknown phase {unknown[0]!r}", f"use {', '.join(PHASES)}")
    s = float(size)
    chosen = sorted((entry for p in dict.fromkeys(phases) for entry in parts[p]), key=lambda entry: entry[0])
    return Effect([e for _, e in chosen], sounds=[(0.0, sound, 4.0, 1.0)] if sound else [],
                  glow=(int(glow), 0.45 + 0.1 * s if "embers" in phases else 0.45, 0.0) if glow else None,
                  shake=(float(shake), 0.25 + 0.09 * s, 10 + s * 7) if shake else None,
                  flash=Flash(_palette(palette)[0], 0.35, 0.22, 4 + s * 4) if "flash" in phases else None,
                  rubble=rubble if isinstance(rubble, Rubble) else Rubble(int(rubble), 4 + s * 2.2, size=(0.1 + 0.03 * s, min(1.0, 0.25 + 0.1 * s))) if rubble else None,
                  blast=Blast(float(strength), s * 1.5, 1.0, bool(blocks), bool(fire)) if strength or blocks or fire else None)


@_any_order
def rubble(count: int = 8, size=(0.2, 0.5), speed: float = 7.0, block: "str | None" = None, spread: float = 40.0, material="stone", **more) -> Effect:
    """Only pieces of blocks that fly up, tumble and bounce, without a blast: a stomp on the ground, a wall that breaks, a
    crate that falls apart. In a clip it comes out of the locator. The rest is in fx.Rubble: rough, spin, life, dust."""
    return Effect([], rubble=Rubble(int(count), float(speed), block=block, size=size, spread=float(spread), material=material, **more), length=0.1)


def phase(name: str, size: float = 3.0, palette="fire") -> Effect:
    """One phase of an explosion on its own, only the particles. name: from fx.PHASES. Add them up with +."""
    return explosion(size, palette, strength=0, shake=0, glow=0, phases=(name,)) if name != "flash" else flash(size, palette)


@_any_order
def flash(size: float = 2.0, palette="fire", level: int = 15, seconds: float = 0.25, strength: float = 0.5) -> Effect:
    """A short, bright light: a burst of rays with a glow, light on the blocks around it, and a view that lights up.
    size: radius in blocks. level: light level, 1 to 15. strength: how much the view lights up close by, 0 is not."""
    s = float(size)
    return Effect([e for _, e in _phases(s, palette)["flash"]], glow=(int(level), float(seconds), 0.0),
                  flash=Flash(_palette(palette)[1], float(strength), float(seconds), 6 + s * 8) if strength else None)


@_any_order
def lightning(height: float = 20.0, color: str = "#9fc4ff", branches: int = 4, damage: float = 0.0, width: float = 1.0,
              sound="entity.lightning_bolt.thunder", vanilla: bool = False, seed: int = 1) -> Effect:
    """A bolt that comes down on the place where you play it: a white core in a colored glow, branches, light and thunder.

    height: in blocks. branches: side arms per bolt. damage: to whatever is close to the end. width: 1 is a thin bolt.
    vanilla: the ordinary lightning of the game instead (only the picture: it lights no fire and hurts nobody by itself).
    It has a few shapes, of which the game picks one each time. It works from the server (`/mcfa effect`, `Effects.play`,
    on_hit, on_death), not from a clip.
    """
    rest = dict(sounds=[(0.0, sound, 6.0, 1.0)] if sound else [], glow=(15, 0.35, 0.0), shake=(0.5, 0.3, 24.0),
                flash=Flash(color, 0.6, 0.3, 48.0), blast=Blast(float(damage), 3.0, 0.4) if damage else None)
    if vanilla:
        return Effect([], bolt=True, **{**rest, "sounds": [], "flash": None})       # it brings its own
    lines = [_bolt(np.random.default_rng([seed, k]), float(height), int(branches)) for k in range(4)]
    fade = {0: 1.0, 0.25: 0.35, 0.4: 1.0, 1: 0.0}      # it flickers once
    return Effect([
        particles("beam", paths=lines, life=0.38, size=1.0 * width, color={t: (color, v) for t, v in fade.items()}),
        particles("beam", paths=lines, life=0.3, size=0.55 * width, color={t: ("#ffffff", v) for t, v in fade.items()}),
        particles("glow", burst=2, life=0.35, size={0: 5.0, 1: 7.0}, color={0: (color, 0.8), 1: (color, 0)}),
        particles("spark", burst=round(_many(18)), spread=80, speed=(4, 11), gravity=14, drag=1.0, life=(0.25, 0.7), size={0: 0.5, 1: 0.2},
                  color={0: "#ffffff", 0.4: color, 1: (color, 0)}, facing="speed"),
    ], **rest)


def _bolt(random, height: float, branches: int) -> list:
    """A line from the sky to the origin, in pieces of about one length, with arms that go down sideways."""
    step = max(1.0, height / 14)

    def walk(at, way, length):
        out, left = [], length
        while left > 1e-6:
            piece = min(step, left)
            turn = random.normal(size=3) * (0.55, 0.12, 0.55)
            aim = way + turn
            aim = aim / np.linalg.norm(aim)
            out.append((at, aim, piece))
            at, left = at + aim * piece, left - piece
        return out
    up = walk(np.zeros(3), np.array([0, 1.0, 0]), height)
    pieces, nodes = list(up), [at for at, _, _ in up[3:]]
    for k in range(min(branches, len(nodes))):
        a = random.random() * np.pi * 2
        way = np.array([np.cos(a) * 0.8, -0.6, np.sin(a) * 0.8])
        pieces += walk(nodes[random.integers(len(nodes))], way, height * (0.12 + 0.16 * random.random()))
    at, aim, piece = up[-1]
    grow = height / (at + aim * piece)[1]              # it wanders, so it comes out too short
    # The picture fades at its ends, so pieces overlap
    return [(*((at + aim * piece / 2) * grow), *aim, piece * grow * 1.45) for at, aim, piece in pieces]


@_any_order
def mist(color: str = "#c9d3da", area: float = 8.0, height: float = 1.6, density: float = 1.0) -> Effect:
    """Ground fog: large, slow, soft clouds over a square of `area` blocks to every side. Let a fog zone bring it
    (`mod.fog(..., mist=...)`) or a creature (`effects=[fx.loop(...)]`). density: 1 is a thick layer."""
    rate = density * area * area * 0.11
    return Effect([
        particles("cloud", rate=_many(rate), area=area, height=height * 0.6, speed=(0.05, 0.3), flat=True, life=(5, 8), size={0: 1.8 + height, 1: 3.4 + height},
                  color={0: (color, 0), 0.25: (color, 0.58), 0.7: (color, 0.5), 1: (color, 0)}, spin=5, light=False),
    ], length=2.0)


@_any_order
def smoke_bank(color: str = "#3d3a38", area: float = 5.0, height: float = 4.0, density: float = 1.0) -> Effect:
    """A thick, slow bank of smoke that hangs in the air and drifts up a little."""
    return Effect([
        particles("cloud", rate=_many(density * area * area * 0.12), area=area, height=height, spread=60, speed=(0.05, 0.35), gravity=-0.03, life=(4, 7),
                  size={0: 2.2, 1: 4.6}, color={0: (color, 0), 0.25: (color, 0.45), 0.7: (color, 0.38), 1: (color, 0)}, spin=8, light=False),
    ], length=2.0)


@_any_order
def steam(length: float = 3.0, color: str = "#e8edf0", density: float = 1.0) -> Effect:
    """A jet of steam from wherever it is put, that swells and dissolves. length: how far it reaches in blocks."""
    v = float(length)
    return Effect([
        particles("cloud", rate=_many(16 * density), spread=9, speed=(v * 1.2, v * 1.7), drag=1.6, gravity=-0.9, life=(0.9, 1.7),
                  size={0: v * 0.1, 0.4: v * 0.36, 1: v * 0.7}, color={0: (color, 0), 0.08: (color, 0.6), 0.5: (color, 0.34), 1: (color, 0)}, spin=40, light=False),
    ], length=2.0)


# ---- general ones: choose a sprite and a color ----

def _fading(where: str, color, strong: float = 0.9, begin: float = 0.0) -> dict:
    """One color, or several that follow each other, that goes away at the end and comes up in the first `begin` of its life."""
    colors = [color] if isinstance(color, str) else list(color)
    if not colors:
        raise McfaError(where, "there is no color in it", 'give one, "#8fd8ff", or several that follow each other')
    keys = {begin + (1 - begin) * i / len(colors) * 0.9: (c, strong) for i, c in enumerate(colors)}
    return ({0: (colors[0], 0)} if begin else {}) | keys | ({0.6: (colors[0], strong)} if len(colors) == 1 and begin < 0.6 else {}) | {1: (colors[-1], 0)}


@_any_order
def burst(sprite="star", color="#ffe9a0", count: int = 16, size: float = 0.25, speed: float = 4.0, spread: float = 180.0, gravity: float = 0.0,
          life: float = 0.8, spin: float = 0.0) -> Effect:
    """Some of one kind that fly apart: a hit, a pop, coins out of a chest, leaves from a kick, hearts. color: one, or a list that they go through. speed: how far
    they come in a second, in blocks. spread: degrees around the way of the effect; 180 is every way. gravity: 12 falls down, -2 floats up."""
    return Effect([particles(sprite, burst=max(1, round(_many(count))), spread=spread, speed=(speed * 0.5, speed * 1.2), drag=2.2, gravity=gravity, life=(life * 0.6, life * 1.2),
                             size={0: size, 0.6: size, 1: size * 0.3}, color=_fading("fx.burst", color), spin=spin, collide=gravity > 0)], length=0.1)


@_any_order
def trail(sprite="glow", color="#8fd8ff", rate: float = 45, size: float = 0.35, life: float = 0.7, drift: float = 0.2, gravity: float = 0.0, spin: float = 0.0) -> Effect:
    """What something that moves leaves behind: a comet, a spell, a wing tip, dust under wheels. Put it on a locator with `clip.effect(...)` or
    `effects=[fx.loop(fx.trail(...), "tail")]`. drift: how fast it wanders off, in blocks per second. life: seconds, so also how long the trail is."""
    return Effect([particles(sprite, rate=_many(rate), spread=180, area=size * 0.2, speed=(0, drift), gravity=gravity, life=(life * 0.7, life), size={0: size, 0.4: size * 0.85, 1: size * 0.3},
                             color=_fading("fx.trail", color, 0.8), spin=spin)], length=2.0)


@_any_order
def aura(sprite="star", color="#ffe9a0", radius: float = 1.0, height: float = 1.6, rate: float = 14, size: float = 0.22, turn: float = 90, arms: int = 0, life: float = 1.6) -> Effect:
    """Something that goes around a creature or a thing and rises: a blessing, a curse, fireflies, a whirl of leaves. height: how far it rises, below 0
    comes down, 0 is a halo. turn: degrees per second. arms: 2 or 3 draw spirals, 0 is everywhere. For `effects=[fx.loop(fx.aura(...), "middle")]`."""
    orbit = Orbit(radius={0: radius * 0.9, 0.5: radius, 1: radius * 0.8}, rise={0: 0, 1: height}, turn=0 if arms else turn, arms=arms, sweep=(1 if turn >= 0 else -1) * 360 if arms else 0)
    return Effect([particles(sprite, rate=_many(rate * (3.5 if arms else 1)), orbit=orbit, area=0 if arms else radius * 0.12, life=(life * 0.8, life), attach=True,
                             size={0: size * 0.4, 0.3: size, 1: size * 0.4}, color=_fading("fx.aura", color, 0.9, 0.15), spin=60)], length=2.0)


@_any_order
def gather(sprite="glow", color=("#ffffff", "#8fd8ff"), radius: float = 2.5, seconds: float = 1.2, rate: float = 60, size: float = 0.25, turn: float = 160) -> Effect:
    """Light or dust that is drawn in from all sides to one point, that grows: the moment before a spell or a shot. seconds: how long. Let what follows start
    then: `fx.gather(seconds=1) + fx.burst(speed=8).after(1)`."""
    colors = [color] if isinstance(color, str) else list(color)
    return Effect([
        particles(sprite, rate=_many(rate), length=max(0.1, seconds - 0.45), life=(0.35, 0.6), orbit=Orbit(radius={0: radius, 0.5: radius * 0.62, 1: 0.05}, turn=turn, around="any"),
                  attach=True, size={0: size * 0.5, 0.6: size, 1: size * 0.6}, color={0: (colors[-1], 0), 0.3: (colors[-1], 0.8), 1: (colors[0], 0.9)}),
        particles("glow", rate=14, length=seconds, life=0.16, attach=True, size=size * 3.2, color={0: (colors[-1], 0.55), 1: (colors[-1], 0.2)}),
        particles("star", burst=1, start=0.05, life=seconds, attach=True, angle=0, spin=220, size={0: 0, 0.8: size * 4, 1: size * 5}, color={0: (colors[0], 0.5), 0.8: colors[0], 1: (colors[0], 0)}),
    ], length=seconds)


@_any_order
def fall(sprite="flake", color="#ffffff", area: float = 8.0, height: float = 6.0, speed: float = 1.5, rate: "float | None" = None, size: float = 0.14, sway: float = 0.4,
         spin: float = 60.0) -> Effect:
    """What comes down over a place: snow, leaves, petals, rain, ash. It begins up to `height` blocks above the effect, over `area` blocks to every side. speed: blocks per
    second; rain is 14, a leaf 1. sway: how far it drifts aside. For a place for good: `/mcfa ambient place`. For rain: `fx.fall("spark", "#a8c4e0", speed=14, sway=0, spin=0)`."""
    life = height / max(speed, 0.05)
    fast = speed > 6
    return Effect([particles(sprite, rate=_many(rate if rate is not None else min(180.0, area * area * 3.2 / life)), area=area, height=height, flat=True, speed=(0, sway), drag=3.0, gravity=speed * 3.0,
                             life=(life * 0.8, life * 1.3), size=size * (4 if fast else 1), color=_fading("fx.fall", color, 0.9, 0.08), spin=0 if fast else spin,
                             facing="speed" if fast else "camera", collide=True)], length=2.0)


@_any_order
def splash(color: str = "#8fc4e8", size: float = 1.0) -> Effect:
    """Something that lands in water, mud, lava or slime: drops that fly up and fall back, a ring on the surface, and spray. size: 1 is a stone, 4 a whale."""
    s = float(size)
    return Effect([
        particles("ring", burst=1, life=0.7, size={0: s * 0.3, 1: s * 2.6}, color={0: (color, 0.8), 1: (color, 0)}, facing="ground", light=False),
        particles("cloud", burst=round(_many(6)), spread=70, area=s * 0.2, speed=(s * 0.4, s * 1.4), drag=2, gravity=2, life=(0.35, 0.7), size={0: s * 0.3, 1: s * 1.1},
                  color={0: (color, 0.5), 1: (color, 0)}, light=False),
        particles("drop", burst=round(_many(26)), spread=38, area=s * 0.25, speed=(1.5 + s, 3.5 + s * 2.2), gravity=13, drag=0.2, life=(0.5, 1.0), size={0: 0.1 + s * 0.08, 1: 0.05 + s * 0.04},
                  color={0: "#ffffff", 0.3: color, 1: (color, 0.4)}, collide=True),
    ], length=0.1)


@_any_order
def slash(color="#dff2ff", size: float = 2.5, angle: float = -25.0, seconds: float = 0.28, sprite="slash", ahead: float = 1.0, marks: int = 1) -> Effect:
    """The mark that a blade or a claw leaves in the air: a crescent that turns, square to the way of the effect. angle: how it leans, in degrees; 0 is level, 90 from top to bottom,
    -180 comes from below. marks: how many beside each other; 3 are claws. Two blows: `fx.slash(angle=-40) + fx.slash(angle=140).after(0.2)`. Start it in the clip at the
    moment of the hit."""
    if not 1 <= marks <= 6:
        raise McfaError("fx.slash", f"marks={marks} is not possible", "use 1 to 6")
    colors = [color] if isinstance(color, str) else list(color)
    return Effect([
        *(particles(sprite, burst=1, life=seconds, ahead=ahead, facing="forward", angle=angle + 60, spin=-150 / seconds * 0.9, size={0: s * 0.8, 0.4: s, 1: s * 1.15},
                    color={0: (colors[0], 0.95), 0.5: (colors[-1], 0.8), 1: (colors[-1], 0)}) for s in (size * (1 - 0.27 * i / max(1, (marks - 1) / 2)) for i in range(marks))),
        particles("spark", burst=round(_many(6)), start=seconds * 0.3, spread=75, area=size * 0.25, ahead=ahead, speed=(3, 7), drag=3, life=(0.15, 0.35), size={0: 0.35, 1: 0.1},
                  color=_fading("fx.slash", color), facing="speed"),
    ], length=seconds)


@_any_order
def wave(color="#ffe9a0", radius: float = 4.0, seconds: float = 0.6, sprite="ring", ahead: float = 0.1, facing: str = "ground") -> Effect:
    """A ring that runs out over the ground: a stomp, a call, a shield that breaks. radius: how far it comes. facing: "forward" sends it square to the way of the effect."""
    colors = [color] if isinstance(color, str) else list(color)
    return Effect([particles(sprite, burst=1, life=seconds, ahead=ahead, facing=facing, size={0: radius * 0.2, 0.4: radius * 1.5, 1: radius * 2}, angle=0,
                             color={0: (colors[0], 0.95), 0.5: (colors[-1], 0.6), 1: (colors[-1], 0)})], length=seconds)


@_any_order
def circle(color="#c79bff", radius: float = 2.0, seconds: float = 3.0, sprite="circle", turn: float = 40.0, motes: float = 14, facing: str = "ground") -> Effect:
    """A picture that opens on the ground, turns, and goes out, with sparks that rise from its edge: a summoning, a trap, a healing place, a gate (sprite="spiral",
    facing="forward"). motes: how many sparks per second. sprite: one of your own is a sign that nobody else has."""
    colors = [color] if isinstance(color, str) else list(color)
    flat = facing == "ground"
    return Effect([
        particles(sprite, burst=1, life=seconds, ahead=0.06 if flat else 0, facing=facing, angle=0, spin=turn, size={0: radius * 0.4, 0.12: radius * 2.1, 0.18: radius * 2, 0.9: radius * 2, 1: radius * 1.6},
                  color={0: (colors[0], 0), 0.1: colors[0], 0.85: (colors[-1], 0.9), 1: (colors[-1], 0)}),
        particles("glow", burst=1, life=seconds, ahead=0.05 if flat else 0, facing=facing, size=radius * 2.6, color={0: (colors[-1], 0), 0.15: (colors[-1], 0.4), 0.85: (colors[-1], 0.3), 1: (colors[-1], 0)}),
        *([particles("ember", rate=_many(motes), length=max(0.1, seconds - 0.8), life=(0.6, 1.1), size={0: 0.12, 1: 0.04}, color=_fading("fx.circle", color),
                     orbit=Orbit(radius={0: radius, 1: radius * 0.9}, rise={0: 0, 1: radius * 0.8}, turn=turn, around="up" if flat else "forward"))] if motes else []),
    ], length=seconds, glow=(8, seconds, 0.0))


_palette = palette
