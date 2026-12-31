"""Ready-made effects. Every number is a parameter of fx.particles, so copy one to make your own."""
import functools
import inspect
import math
from dataclasses import replace

import numpy as np

from ..errors import McfaError
from .effect import Effect, Orbit, particles
from .parts import Blast, Flash, Force, Glow, Land, Rubble, Shake, rgba
from .sprites import Sprite, sprite

# core, hot, middle, dark, smoke, dust
PALETTES = {
    "fire": ("#fff6d8", "#ffc64a", "#ff7a18", "#a8200a", "#5a504a", "#a89a88"),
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
    """A palette by name, made from one color such as "#b63cff", or your own six: core, hot, middle, dark, smoke, dust. value: one of those."""
    if isinstance(value, str):
        if value[:1] == "#":                           # from nearly white, through the color itself, to its own dark
            own = rgba("palette", value)[:3]
            return tuple("#" + "".join(f"{round(255 * (c * much + other * (1 - much))):02x}" for c in own)
                         for much, other in ((0.12, 1.0), (0.5, 1.0), (1.0, 0.0), (0.4, 0.0), (0.12, 0.1), (0.25, 0.4)))
        if value not in PALETTES:
            raise McfaError("palette", f"unknown palette {value!r}", f"use {', '.join(PALETTES)}, one color such as \"#b63cff\", or six")
        return PALETTES[value]
    if len(value) != 6:
        raise McfaError("palette", f"it has {len(value)} colors", "give one color as a text, or six: core, hot, middle, dark, smoke, dust")
    return tuple(value)


def _many(count: float) -> float:
    """Fewer particles on lite, more on epic."""
    from ..project import active_detail
    return count * active_detail().pick(0.5, 1.0, 1.5)


@_any_order
def fire_breath(palette="fire", length: float = 9.0, width: float = 1.0, sound=None, inherit: float = 1.0) -> Effect:
    """A stream of fire from wherever it is put: a white-hot core, flames that grow and cool, smoke, embers and a glow.

    palette: a name from fx.PALETTES or six colors. length: how far it reaches, in blocks. width: 1 is about three blocks
    wide at the end. sound: plays at the start. inherit: how much of the speed of whoever breathes it goes along with the flames, 1 is as usual. With 0 they go exactly where the mouth points at that
    moment, also out of something that flies fast: for fire that has to come down where `behavior.at(..., to="look")` says.
    """
    core, hot, middle, dark, smoke, _ = _palette(palette)
    v, w = length * 2.0, width
    return Effect([replace(e, rises=False, inherit=e.inherit * inherit) for e in (
        particles("puff", film="life", rate=_many(14), start=0.12, spread=8 * w, ahead=length * 0.12, speed=(v * 0.6, v * 0.85), drag=1.9, gravity=-2.2,
                  life=(0.9, 1.6), size={0: 0.4 * w, 1: 2.4 * w}, color={0: (smoke, 0), 0.3: (smoke, 0.6), 1: (smoke, 0.4)},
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
    )], sounds=[(0.0, sound, 1.6, 1.0)] if sound else [], glow=(13, 0.2, length * 0.45))


def _phases(size: float, palette) -> dict:
    """The particles of an explosion per phase, each with its place in the drawing order: smoke lies under fire."""
    core, hot, middle, dark, smoke, dust = _palette(palette)
    s = float(size)
    up = s * 0.3                                       # the ground cuts off whatever starts on it
    grey = {0: (smoke, 0.55), 0.6: (smoke, 0.35), 1: (smoke, 0)}
    phases = {
        "scorch": [
            (-1, particles("scorch", burst=1, start=0.1, life=9, facing="ground", size=s * 2.1, color={0: ("#120d0a", 0.85), 0.7: ("#120d0a", 0.7), 1: ("#120d0a", 0)}, spin=0.1, light=False)),
            (-1, particles("scorch", burst=1, start=0.1, life=2.2, facing="ground", size=s * 1.3, color={0: (hot, 0.8), 0.4: (middle, 0.5), 1: (dark, 0)}, spin=0.1, light=True))],
        "smoke": [
            (0, particles("puff", film="life", burst=round(_many(16)), start=0.18, spread=110, area=s * 0.45, ahead=up * 1.4, speed=(s * 0.4, s * 1.9), drag=2.1, gravity=-1.0,
                          life=(1.4, 3.0), size={0: s * 0.35, 0.25: s * 0.85, 1: s * 1.35}, color={0: (dark, 0), 0.08: (dark, 0.5), 0.25: (smoke, 0.85), 1: (smoke, 0.7)}, spin=30)),
            (1, particles("puff", film="life", burst=round(_many(12)), start=0.32, spread=24, area=s * 0.3, ahead=up * 2, speed=(s * 0.8, s * 2.6), drag=1.1, gravity=-0.8,
                          life=(1.8, 3.6), size={0: s * 0.35, 0.4: s * 0.95, 1: s * 1.6}, color={0: (smoke, 0), 0.1: (smoke, 0.8), 1: (smoke, 0.6)}, spin=25))],
        "fireball": [
            # Fire that burns out into smoke: one and the same ball
            (2, particles("puff", film="life", burst=round(_many(24)), spread=115, area=s * 0.3, ahead=up * 1.1, speed=(s * 0.7, s * 2.7), drag=3.4, gravity=-1.6, life=(0.7, 1.5),
                          size={0: s * 0.35, 0.25: s * 0.85, 1: s * 1.1}, color={0: (core, 0.95), 0.1: (hot, 0.95), 0.28: (middle, 0.9), 0.5: (dark, 0.85), 0.75: (smoke, 0.7), 1: (smoke, 0.3)},
                          spin=70, light=True)),
            (5, particles("flame", burst=round(_many(34)), spread=110, area=s * 0.25, ahead=up, speed=(s * 0.8, s * 3.2), drag=4.5, gravity=-1.5, life=(0.35, 0.8),
                          size={0: s * 0.35, 0.3: s * 0.75, 1: s * 0.8},
                          color={0: (core, 0.9), 0.2: (hot, 0.85), 0.55: (middle, 0.65), 0.8: (dark, 0.4), 1: (dark, 0)}, spin=110))],
        "shockwave": [
            (3, particles("puff", film="life", burst=round(_many(30)), flat=True, area=s * 0.2, speed=(s * 4.2, s * 6.0), drag=2.8, gravity=-0.25, life=(0.7, 1.5),
                          size={0: s * 0.2, 1: s * 0.75}, color={0: (dust, 0.85), 0.5: (dust, 0.65), 1: (dust, 0.2)}, spin=50)),
            (7, particles("ring", burst=1, life=0.5, size={0: s * 0.6, 0.4: s * 3.4, 1: s * 5.0}, color={0: (hot, 0.9), 0.5: (middle, 0.5), 1: (dark, 0)},
                          facing="ground"))],
        "debris": [
            (4, particles("chunk", burst=round(_many(20)), spread=70, speed=(s * 2.2, s * 4.6), gravity=20, drag=0.25, life=(0.9, 1.9),
                          size={0: s * 0.1, 0.85: s * 0.09, 1: 0}, color=dust, spin=600, collide=True, bounce=0.4)),
            # A few that burn, and draw a line of smoke through the air
            (4, particles("ember", burst=max(3, round(_many(5))), spread=55, ahead=up, speed=(s * 2.8, s * 4.4), gravity=13, drag=0.3, life=(0.9, 1.6), size={0: s * 0.12, 1: s * 0.05},
                          color={0: core, 0.4: hot, 1: middle}, collide=True, bounce=0.3,
                          trail=particles("puff", film="life", rate=26, life=(0.6, 1.1), speed=(0, s * 0.12), spread=180, size={0: s * 0.09, 1: s * 0.3}, color=grey, spin=40)))],
        "sparks": [
            (6, particles("spark", burst=round(_many(34)), spread=100, ahead=up, speed=(s * 3, s * 7), drag=2.2, gravity=9, life=(0.35, 0.95), stretch=0.05, collide=True, bounce=0.5,
                          size={0: s * 0.12, 1: s * 0.05}, color={0: core, 0.4: hot, 1: (middle, 0)}, facing="speed"))],
        "flash": [
            (8, particles("glow", burst=2, ahead=up, life=(0.35, 0.45), size={0: s * 2.4, 1: s * 3.4}, color={0: (hot, 0.8), 1: (middle, 0)})),
            (9, particles("flash", burst=2, ahead=up * 1.3, life=(0.12, 0.2), size={0: s * 1.6, 1: s * 3.6}, color={0: core, 1: (hot, 0)}, spin=90))],
        "embers": [
            (10, particles("ember", burst=round(_many(26)), start=0.1, spread=95, area=s * 0.4, ahead=up, speed=(s * 0.6, s * 2.6), drag=1.6, gravity=1.6, sway=(0.25, 1.3),
                           life=(1.6, 3.8), size={0: 0.16, 0.8: 0.11, 1: 0.04}, color={0: core, 0.2: hot, 0.7: (middle, 0.9), 1: (dark, 0)}, collide=True)),
            (11, particles("glow", burst=round(_many(5)), start=0.25, area=s * 0.5, height=0.1, life=(1.4, 2.6), size=s * 0.7,
                           color={0: (middle, 0), 0.15: (middle, 0.3), 1: (dark, 0)}))],
    }
    return {name: [(order, replace(e, up=True)) for order, e in some] for name, some in phases.items()}


PHASES = ("flash", "fireball", "shockwave", "debris", "sparks", "smoke", "embers", "scorch")


@_any_order
def explosion(size: float = 3.0, palette="fire", strength: float = 10.0, blocks: bool = False, fire: bool = False,
              sound=None, shake: float = 1.0, glow: int = 15, phases=PHASES[:-1], rubble=0) -> Effect:
    """A blast, from phases that you choose: flash, a fireball that burns out into smoke, a shockwave along the ground, debris with smoke behind it, sparks, a
    column of smoke and embers that glow on, with light, shake and damage.

    size: radius in blocks. palette: a name from fx.PALETTES or six colors. strength: damage in the middle, 0 for only the
    picture. blocks: makes a crater (off by default), see fx.Blast. fire: leaves fire behind. sound: plays at once. shake:
    how much the camera of players near it shakes, 0 is not. glow: light level on the blocks around it, 0 is none.
    phases: names from fx.PHASES. By default all but scorch, a burnt spot that stays for a while on the ground, and on the steps and walls there. rubble: how many pieces of the blocks around it fly away, or an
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
    crate that falls apart. In a clip it comes out of the locator. The rest is in fx.Rubble: rough, spin, life, dust. more: those settings."""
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


FLICKER = {0: 1.0, 0.18: 0.35, 0.3: 1.0, 0.5: 0.5, 1: 0.0}


def _shining(lines, color: str, width: float, seconds: float, start: float = 0.0, strong: float = 1.0, along: bool = True, flicker: bool = True) -> list:
    """A line of light: a colored glow around a white core that gets thinner while it goes out. Those of one moment have the same shape."""
    fade = FLICKER if flicker else {0: 1.0, 0.5: 0.8, 1: 0.0}
    return [particles("beam", paths=lines, along=along, start=start, life=seconds * more, size={0: width * wide, 1: width * wide * 0.45}, color={t: (tint, v * strong) for t, v in fade.items()})
            for tint, wide, more in ((color, 1.7, 1.0), ("#ffffff", 0.55, 0.85))]


@_any_order
def lightning(height: float = 24.0, color: str = "#9fc4ff", branches: int = 5, damage: float = 0.0, width: float = 1.0,
              sound="entity.lightning_bolt.thunder", vanilla: bool = False, seed: int = 1, strikes: int = 3) -> Effect:
    """A bolt that comes down on the place where you play it: a weak first line that feels its way down, then the bolt itself, white in a colored glow, and after that a few more
    along other ways, with light that flickers, a pool of light and sparks where it hits, and thunder.

    height: in blocks. branches: side arms per bolt. damage: to whatever is close to the end. width: 1 is a thin bolt. strikes: how many times it flashes.
    vanilla: the ordinary lightning of the game instead (only the picture: it lights no fire and hurts nobody by itself).
    It has a few shapes, of which the game picks one each time. From one place to another: fx.arc.
    """
    if vanilla:                                        # it brings its own light and thunder
        return Effect([], bolt=True, shake=(0.5, 0.3, 24.0), glow=(15, 0.35, 0.0), blast=Blast(float(damage), 3.0, 0.4) if damage else None)
    if not 1 <= strikes <= 6:
        raise McfaError("fx.lightning", f"strikes={strikes} is not possible", "use 1 to 6")
    main = [_upward(_bolt([seed, k], float(height), int(branches), 0.16)) for k in range(4)]
    size = 1.5 * width
    moments = [0.08 + 0.13 * i + 0.05 * (i % 2) for i in range(int(strikes))]
    emitters = _shining(main, color, size * 0.45, 0.1, 0.0, 0.5, False, False)
    for i, t in enumerate(moments):
        emitters += _shining(main, color, size * (1 if i == 0 else 0.8), 0.32 if i == 0 else 0.2, t, 1.0 if i == 0 else 0.75, False)
    t = moments[0]
    emitters += [
        particles("glow", burst=1, start=t, life=0.5, facing="ground", size={0: 9.0 * width, 1: 5.0 * width}, color={0: (color, 0.9), 0.3: (color, 0.5), 1: (color, 0)}),
        particles("glow", up=True, burst=2, start=t, life=0.4, size={0: 4.0, 1: 6.5}, color={0: (color, 0.85), 1: (color, 0)}),
        particles("flash", up=True, burst=2, start=t, life=(0.1, 0.18), ahead=0.3, size={0: 2.0, 1: 3.6}, color={0: "#ffffff", 1: (color, 0)}, spin=60),
        particles("spark", up=True, burst=round(_many(22)), start=t, spread=80, speed=(5, 13), gravity=16, drag=1.0, life=(0.3, 0.9), size={0: 0.26, 1: 0.1}, stretch=0.05, collide=True, bounce=0.5,
                  color={0: "#ffffff", 0.4: color, 1: (color, 0)}, facing="speed"),
        particles("puff", up=True, film="life", burst=round(_many(6)), start=t + 0.1, spread=50, area=0.4, speed=(0.4, 1.4), drag=1.2, gravity=-0.7, life=(1.0, 2.2), size={0: 0.5, 1: 1.6},
                  color={0: ("#8a8d99", 0.6), 1: ("#8a8d99", 0.4)}, spin=30),
    ]
    return Effect(emitters, sounds=[(t, sound, 6.0, 1.0)] if sound else [], shake=Shake(0.5, 0.35, 28.0, start=t), glow=[Glow(15, 0.12, start=m) for m in moments] + [Glow(9, 0.4, start=moments[-1])],
                  flash=[Flash(color, 0.6 if i == 0 else 0.3, 0.3, 48.0, start=m) for i, m in enumerate(moments)], blast=Blast(float(damage), 3.0, 0.4, start=t) if damage else None, length=0.5)


def _bolt(seed, length: float, branches: int, wild: float) -> list:
    """A crooked line along +z in pieces (place, way, length), with arms. Each half is bent less than the whole, which gives large bends with small ones in them."""
    random = np.random.default_rng(seed)

    def bent(a, b, size, depth):
        if depth == 0:
            return [a]
        middle = (a + b) / 2 + random.normal(size=3) * (size, size, size * 0.35)
        return bent(a, middle, size * 0.55, depth - 1) + bent(middle, b, size * 0.55, depth - 1)
    depth = 4 if length > 6 else 3
    points = [*bent(np.zeros(3), np.array([0, 0, length]), length * wild * 0.55, depth), np.array([0, 0, length])]
    lines = [points]
    for _ in range(branches):
        k = int(random.integers(1, max(2, len(points) * 3 // 4)))
        turn, far = random.random() * np.pi * 2, length * (0.12 + 0.2 * random.random()) * (1 - 0.5 * k / len(points))
        end = points[k] + np.array([np.cos(turn) * 0.75, np.sin(turn) * 0.75, 0.8]) * far
        lines.append([*bent(points[k], end, far * wild * 0.6, 2), end])
    # The picture fades at its ends, so pieces overlap a little
    return [(*((a + b) / 2), *((b - a) / max(np.linalg.norm(b - a), 1e-6)), np.linalg.norm(b - a) * 1.18) for line in lines for a, b in zip(line, line[1:])]


def _upward(line: list) -> list:
    """The same line, but from high in the air down to the origin."""
    high = max(p[2] + p[5] * p[6] / 2 for p in line)
    return [(x, high - z, y, wx, -wz, wy, size) for x, y, z, wx, wy, wz, size in line]


@_any_order
def arc(color: str = "#9fd8ff", length: float = 8.0, width: float = 1.0, branches: int = 2, wild: float = 1.0, strikes: int = 3, seconds: float = 0.18, seed: int = 1) -> Effect:
    """Electricity that jumps from here to there: out of a staff, between two poles, from one enemy to the next, inside a machine. As `ray=` of an item or an attack, with
    `/mcfa effect my_mod:zap ~ ~1 ~ to ~ ~1 ~9` or `Mcfa.effect(...).play(level, from, to)` it reaches exactly to that place; from a clip or with fx.loop it goes `length` blocks the way of
    the locator. wild: how crooked it is, 0 is straight. strikes: how many times it jumps, each time another way, each `seconds` long. For the sky: fx.lightning."""
    if not 1 <= strikes <= 12:
        raise McfaError("fx.arc", f"strikes={strikes} is not possible", "use 1 to 12")
    lines = [_bolt([seed, k, 7], float(length), int(branches), 0.13 * float(wild)) for k in range(6)]
    beat = seconds * 0.8
    emitters = [e for i in range(int(strikes)) for e in _shining(lines, color, 0.55 * width, seconds, round(i * beat, 2), 1.0 if i == 0 else 0.8)]
    return Effect(emitters + [
        particles("glow", burst=2, life=beat * strikes, size={0: 0.9 * width, 1: 1.3 * width}, color={0: (color, 0.8), 1: (color, 0)}),
        particles("glow", burst=2, there=True, life=beat * strikes, size={0: 1.3 * width, 1: 1.8 * width}, color={0: (color, 0.9), 1: (color, 0)}),
        particles("spark", burst=round(_many(12)), there=True, spread=180, speed=(2, 6), gravity=12, drag=1.5, life=(0.2, 0.6), size={0: 0.16, 1: 0.06}, stretch=0.05, collide=True, bounce=0.5,
                  color={0: "#ffffff", 0.4: color, 1: (color, 0)}, facing="speed"),
    ], glow=(10, beat * strikes, 0.0), length=max(0.1, beat * strikes))


@_any_order
def ray(color: str = "#ff6a5a", length: float = 12.0, width: float = 1.0, seconds: float = 0.5) -> Effect:
    """A straight ray of light from here to there: a laser, a spell that heals, the look of a statue, a beam that pulls. It is aimed as fx.arc is. It comes at full width at once and gets
    thinner until it is gone; for one that stays, let it begin again, as `effects=[fx.loop(...)]` does."""
    pieces = max(1, round(length / 2.5))
    step = length / pieces
    line = [(0, 0, step * (i + 0.5), 0, 0, 1, step * 1.112) for i in range(pieces)]            # so much overlap that the soft ends add up to one
    return Effect(_shining([line], color, 0.75 * width, seconds, flicker=False) + [
        particles("glow", burst=2, life=seconds, size={0: 1.0 * width, 1: 0.4 * width}, color={0: (color, 0.9), 1: (color, 0)}),
        particles("glow", burst=2, there=True, life=seconds, size={0: 1.7 * width, 1: 0.8 * width}, color={0: (color, 0.9), 1: (color, 0)}),
        particles("spark", rate=_many(60), length=seconds * 0.7, there=True, spread=180, speed=(2, 5), gravity=8, drag=1.5, life=(0.2, 0.5), size={0: 0.14, 1: 0.05}, stretch=0.05,
                  color={0: "#ffffff", 0.4: color, 1: (color, 0)}, facing="speed"),
    ], glow=(9, seconds, 0.0), length=seconds)


@_any_order
def fire(size: float = 1.0, palette="fire", smoke: bool = True, area: float = 0.0) -> Effect:
    """Something that burns, for as long as it plays: tongues of fire that lick up, sparks that whirl up from it, and smoke. For `effects=[fx.loop(fx.fire(0.5), "wick")]`, a
    campfire, a torch, a burning head, a wreck, `/mcfa ambient place`. size: height in blocks. area: over how many blocks to every side it burns. With light: add fx.light(...)."""
    core, hot, middle, dark, grey, _ = _palette(palette)
    s, a = float(size), float(area)
    many = 1 + a * a * 2.5
    return Effect([
        *([particles("puff", up=True, film="life", rate=_many(3.5 * min(many, 6)), start=0.0, area=a + s * 0.12, ahead=s * 0.9, height=0.05, speed=(s * 0.5, s * 0.9), spread=14, drag=0.3, gravity=-0.25, life=(1.6, 2.8),
                     size={0: s * 0.3, 1: s * 1.3}, color={0: (grey, 0), 0.15: (grey, 0.5), 1: (grey, 0.35)}, spin=25, inherit=0.3)] if smoke else []),
        particles("fire", up=True, film=12, rate=_many(9 * many), area=a + s * 0.14, height=0.02, ahead=s * 0.42, facing="upright", tall=1.35, speed=(0, s * 0.35), life=(0.35, 0.6),
                  size={0: s * 0.35, 0.3: s * 0.72, 1: s * 0.4}, color={0: (dark, 0.2), 0.2: (middle, 0.9), 0.7: (middle, 0.75), 1: (dark, 0)}, inherit=0.7),
        particles("fire", up=True, film=14, rate=_many(8 * many), area=(a + s * 0.06) * 0.9, height=0.02, ahead=s * 0.3, facing="upright", tall=1.25, speed=(0, s * 0.3), life=(0.25, 0.45),
                  size={0: s * 0.22, 0.3: s * 0.45, 1: s * 0.25}, color={0: (hot, 0.4), 0.3: (core, 0.95), 0.7: (hot, 0.9), 1: (middle, 0)}, inherit=0.7),
        particles("glow", up=True, rate=8, life=0.28, ahead=s * 0.45, size=s * 2.4, color={0: (middle, 0.22), 1: (middle, 0.12)}, attach=True),
        particles("ember", up=True, rate=_many(4 * min(many, 8)), area=a + s * 0.2, height=0.05, ahead=s * 0.3, spread=20, speed=(s * 0.9, s * 1.9), drag=0.5, gravity=-0.5, sway=(0.18, 0.9), life=(0.7, 1.6),
                  size={0: 0.07 + 0.03 * s, 1: 0.03}, color={0: core, 0.3: hot, 0.8: (middle, 0.9), 1: (dark, 0)}, inherit=0.4),
    ], length=2.0)


@_any_order
def pillar(color="#ffe9a0", height: float = 6.0, width: float = 1.0, seconds: float = 4.0, motes: float = 10) -> Effect:
    """A curtain of light that stands on its place, with a ring and motes that rise in it: over a treasure, at a goal, where somebody appears or goes up a level. height, width: in blocks, as thin and as
    tall as you like: from thirteen times as high as wide it is a beam with a white core, up to 128 blocks. For good: `/mcfa ambient place`, or fx.loop with `seconds` as long as the effect."""
    if not 0.5 <= height <= 128 or not 0.05 <= width <= 32:
        raise McfaError("fx.pillar", f"height={height!r}, width={width!r} is not possible", "use 0.5 to 128 blocks high and 0.05 to 32 wide")
    colors = [color] if isinstance(color, str) else list(color)
    lasts = lambda c, v: {0: (c, 0), 0.08: (c, v), 0.85: (colors[-1] if c == colors[0] else c, v * 0.85), 1: (c, 0)}
    if height > 8 * width * 1.6:
        pieces = max(1, round(height / 2.5))
        step = height / pieces
        line = [(0, step * (i + 0.5), 0, 0, 1, 0, step * 1.112) for i in range(pieces)]        # as in ray, but it stands
        shaft = [particles("beam", paths=[line], burst=1, life=seconds, size=width * wide, color=lasts(tint, v)) for tint, wide, v in ((colors[0], 1.7, 0.9), ("#ffffff", 0.5, 0.8))]
    else:
        tall = max(1.0, height / (width * 1.6))
        shaft = [particles("shaft", up=True, burst=1, life=seconds, ahead=height / 2, facing="upright", tall=tall, size=height / tall, color=lasts(colors[0], 0.95))]
    return Effect([
        *shaft,
        particles("glow", burst=1, life=seconds, facing="ground", size=width * 2.6, color={0: (colors[0], 0), 0.1: (colors[0], 0.7), 0.85: (colors[-1], 0.6), 1: (colors[-1], 0)}),
        particles("ring", burst=1, life=min(0.7, seconds), facing="ground", size={0: width * 0.6, 1: width * 3}, color={0: (colors[0], 0.9), 1: (colors[-1], 0)}),
        *([particles("ember", up=True, rate=_many(motes), length=max(0.1, seconds - 1), area=width * 0.45, height=0.2, speed=(height * 0.2, height * 0.35), sway=(0.12, 1.4), life=(1.4, 2.4), size={0: 0.05, 0.2: 0.11, 1: 0.03},
                     color=_fading("fx.pillar", color, 0.95, 0.1))] if motes else []),
    ], length=seconds, glow=(11, seconds, 0.5))


@_any_order
def fireworks(color=("#ffd36a", "#ff5a7a"), height: float = 9.0, count: int = 32, size: float = 8.0, sprite="star", sound="entity.firework_rocket.blast", launch="entity.firework_rocket.launch") -> Effect:
    """A rocket that climbs with a line of sparks behind it, opens into stars that each draw their own line and rain down. color: one or a list that the stars go through.
    height: where it opens, in blocks. size: how wide it opens. Without height it opens at once: for a hit, a win, a birthday. launch: the sound at the start."""
    colors = [color] if isinstance(color, str) else list(color)
    up = max(0.0, height / 13)
    drag = 2.0
    stars = [
        particles("glow", up=True, burst=2, start=up, ahead=height, life=(0.3, 0.45), size={0: size * 0.9, 1: size * 1.5}, color={0: (colors[0], 0.8), 1: (colors[0], 0)}),
        particles(sprite, up=True, burst=round(_many(count)), start=up, ahead=height, spread=180, speed=(size * drag * 0.42, size * drag * 0.55), drag=drag, gravity=1.6, life=(1.2, 1.9), size={0: 0.3 + 0.045 * size, 0.6: 0.25 + 0.04 * size, 1: 0.08},
                  color={0: "#ffffff", 0.12: colors[0], 0.7: colors[-1], 1: (colors[-1], 0)}, spin=90,
                  trail=particles("glow", rate=14, life=(0.35, 0.6), speed=0, gravity=0.6, size={0: 0.2 + 0.03 * size, 1: 0.1}, color={0: (colors[0], 0.6), 1: (colors[-1], 0)})),
        particles("spark", up=True, burst=round(_many(count * 0.4)), start=up, ahead=height, spread=180, speed=(size * 1.2, size * 1.9), drag=2.6, gravity=3, life=(0.4, 0.8), size={0: 0.24, 1: 0.08}, stretch=0.06,
                  color={0: "#ffffff", 1: (colors[0], 0)}, facing="speed")]
    rocket = [particles("ember", up=True, burst=1, life=up, speed=height / max(up, 0.01), size=0.3, color="#fff2c8",
                        trail=particles("spark", rate=80, life=(0.25, 0.6), facing="speed", spread=180, speed=(0.2, 1.2), gravity=5, size={0: 0.3, 1: 0.06}, color={0: "#fff2c8", 0.4: colors[0], 1: (colors[-1], 0)}))] if height else []
    return Effect(rocket + stars, sounds=([(0.0, launch, 1.0, 1.0)] if launch and height else []) + ([(up, sound, 2.0, 1.0)] if sound else []), glow=[Glow(12, 0.5, height, start=up)], length=0.1)


@_any_order
def whirl(color="#cfd8dc", radius: float = 1.6, height: float = 5.0, turn: float = 420, sprite="puff", debris="leaf", density: float = 1.0, strength: float = 0.0) -> Effect:
    """A whirlwind, narrow at its foot and wide at its top: a tornado, a dust devil, a wizard who disappears, water that spins (sprite="bubble"). Goes on for as long as it plays.
    debris: a sprite that it carries along, or None. strength: blocks per second with which it takes along who comes near, see fx.force; 0 is only the picture."""
    colors = [color] if isinstance(color, str) else list(color)
    film = {"film": "life"} if sprite == "puff" else {}
    r = float(radius)

    def orbit(more=1.0):
        return Orbit(radius={0: r * 0.22 * more, 0.35: r * 0.42 * more, 1: r * more}, rise={0: 0.1, 1: height}, turn=turn)
    return Effect([
        particles(sprite, up=True, rate=_many(52 * density), life=(1.2, 1.9), orbit=orbit(), size={0: r * 0.22, 1: r * 0.75}, color=_fading("fx.whirl", color, 0.42, 0.12), spin=60, **film),
        particles("puff", up=True, film="life", rate=_many(12 * density), life=(0.6, 1.0), orbit=Orbit(radius={0: r * 0.3, 1: r * 1.1}, rise={0: 0.05, 1: 0.35}, turn=turn * 0.7), size={0: r * 0.25, 1: r * 0.6},
                  color=_fading("fx.whirl", colors[-1], 0.5), spin=60),
        *([particles(debris, up=True, rate=_many(9 * density), life=(1.4, 2.4), orbit=orbit(1.15), size=(0.12 + 0.05 * r), color=_fading("fx.whirl", colors[-1], 0.95), spin=500)] if debris else []),
    ], parts=[Force("around", strength, r * 2.5, 2.0, strength * 0.6), Force("towards", strength * 0.8, r * 2.5, 2.0)] if strength else [], length=2.0)


def force(way: str = "away", speed: float = 10.0, radius: float = 5.0, seconds: float = 0.0, lift: float = 0.0, what=("players", "creatures", "items", "bodies")) -> Effect:
    """Moves whatever is near: a shock wave, a black hole, a whirlwind, a fan, a magnet. Nothing to see by itself, so add it to what players see: `fx.burst("flash") + fx.force("away", 12)`.

    way: "away" from the middle, "towards" it, "around" it, or "along" the way of the effect. speed: blocks per second that it gives in the middle, less towards `radius`; nothing goes
    faster by it, and what is heavy gets there later. seconds: 0 is one blow, more keeps on moving them. lift: blocks per second up. what: "players", "creatures", "items" (also arrows
    and boats) and "bodies" (whatever has behavior.body, and rubble). Whoever makes the effect is left out. More than one works together: around and towards make a whirl that holds on to things."""
    return Effect(parts=[Force(way, float(speed), float(radius), float(seconds), float(lift), what)], length=max(0.05, float(seconds)))


def land(becomes: dict, radius: float = 6.0, chance: float = 1.0, seconds: float = 0.0, high: int = 8) -> Effect:
    """Turns the surface around the place into something else, over hills and into valleys: a forest that withers, snow that falls, a trail of flowers, ice around a frozen thing. Everybody sees it and it stays.
    `fx.land({"grass_block": "podzol", "short_grass": "dead_bush", "#leaves": "air"}, radius=12, chance=0.8, seconds=3)`

    becomes: which block becomes what, or one of a list. A block, "#" and a group of the game, or a block of this mod. Only what lies open changes, not what is deep in the ground. "air" is the place on top of
    the ground, for what can lie or grow there: `{"air": ["snow", "poppy"]}`. radius: blocks around the place, up to 48. chance: of every block, 0.1 for a few here and there. seconds: it spreads from the middle
    to the edge, 0 is at once. high: how many blocks higher and lower it still reaches. Nothing changes while the game rule mobGriefing is off."""
    return Effect(parts=[Land(becomes, float(radius), float(chance), float(seconds), int(high))], length=max(0.05, float(seconds)))


def hum(sound, blend: float = 0.5, volume: float = 1.0) -> Effect:
    """A sound that goes on without a seam, for as long as something is there: a fire that crackles, an engine, a gate, a waterfall. Each time flows into the next one, `blend`
    seconds long, on both platforms. For `effects=[fx.loop(fx.fire() + fx.hum(sound.fire(4)), "wick")]` or `/mcfa ambient place`. sound: 1 to 30 seconds that stay about equally loud."""
    long = getattr(sound, "length", 0)
    if not isinstance(long, float) or not 0.05 <= blend <= long / 3 or long > 30:
        raise McfaError("fx.hum", f"{sound!r:.60} with blend={blend:g} cannot go on", "give a sound itself, not a name, of 1 to 30 seconds and at least three times as long as blend: fx.hum(sound.hum(4))")
    b = blend / long
    return Effect(sounds=[(0.0, sound.volume([(0, 0), (b / 2, 0.71), (b, 1), (1 - b, 1), (1 - b / 2, 0.71), (1, 0)]), float(volume), 1.0)], length=round(long - blend, 2))


@_any_order
def swarm(sprite="glow", color=("#f4ff9a", "#a8d84a"), count: int = 14, radius: float = 2.5, height: float = 1.6, size: float = 0.3, speed: float = 1.0, blink: bool = True) -> Effect:
    """Small ones that hang around a place, each its own way: fireflies, gnats, bees, spirits, dust in the light, fish. count: how many at once. blink: they light up and go out."""
    colors = [color] if isinstance(color, str) else list(color)
    life = 5.0
    lit = {0: (colors[0], 0), 0.1: (colors[0], 0.95), 0.22: (colors[-1], 0.1), 0.38: (colors[0], 0.95), 0.52: (colors[-1], 0.08), 0.7: (colors[0], 0.95), 0.86: (colors[-1], 0.15), 1: (colors[-1], 0)}
    return Effect([particles(sprite, rate=_many(count / life), area=radius, height=height, spread=180, speed=(0.05 * speed, 0.3 * speed), sway=(0.45, 2.6 / max(speed, 0.1)), life=(life * 0.7, life), size={0: size * 0.6, 0.5: size, 1: size * 0.6},
                             color=lit if blink else _fading("fx.swarm", color, 0.95, 0.12))], length=2.0)


@_any_order
def confetti(colors=("#ff4d6d", "#ffd23f", "#3bceac", "#4d9de0", "#f7f7f7"), count: int = 60, speed: float = 14.0, spread: float = 32.0, sprite="shard", size: float = 0.2) -> Effect:
    """Scraps of many colors that shoot up, slow down and flutter to the ground: a win, a party, a piñata, the feathers of a cushion. colors: each scrap has one of them."""
    colors = [colors] if isinstance(colors, str) else list(colors)
    each = max(1, round(_many(count) / len(colors)))
    return Effect([particles(sprite, burst=each, spread=spread, area=0.15, speed=(speed * 0.4, speed * 1.25), drag=2.6, gravity=3.4, sway=(0.35, 1.1), life=(2.2, 3.8), size={0: size, 0.85: size, 1: size * 0.2}, color=c, spin=420,
                             collide=True, light=False) for c in colors], length=0.1)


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
          life: float = 0.8, spin: float = 0.0, **more) -> Effect:
    """Some of one kind that fly apart: a hit, a pop, coins out of a chest, leaves from a kick, hearts. color: one, or a list that they go through. speed: how far
    they come in a second, in blocks. spread: degrees around the way of the effect; 180 is every way. gravity: 12 falls down, -2 floats up. more: anything of fx.particles, such as
    bounce=0.6, trail=fx.particles(...) or film="life"."""
    return Effect([particles(sprite, **{"burst": max(1, round(_many(count))), "spread": spread, "speed": (speed * 0.5, speed * 1.2), "drag": 2.2, "gravity": gravity, "life": (life * 0.6, life * 1.2),
                                        "size": {0: size, 0.6: size, 1: size * 0.3}, "color": _fading("fx.burst", color), "spin": spin, "collide": gravity > 0, **more})], length=0.1)


@_any_order
def trail(sprite="glow", color="#8fd8ff", rate: float = 45, size: float = 0.35, life: float = 0.7, drift: float = 0.2, gravity: float = 0.0, spin: float = 0.0, long: float = 0.0, **more) -> Effect:
    """What something that moves leaves behind: a comet, a spell, a wing tip, dust under wheels. Put it on a locator with `clip.effect(...)` or
    `effects=[fx.loop(fx.trail(...), "tail")]`. drift: how fast it wanders off, in blocks per second. life: seconds, so also how long the trail is.
    long: for what goes fast, such as a claw in a dive, a sword or the tip of a wing: every piece lies along the way and is so many times as long as it is wide, 1 to 8, so that they flow into one line where dots
    would fall apart: `fx.trail(size=0.6, long=6)`. more: anything of fx.particles."""
    if long:                                                  # a touch of the speed of what draws it says which way it lies, and it stops at once
        more = {"facing": "speed", "tall": long, "inherit": 0.05, "drag": 18, "speed": 0, "area": 0, "spin": 0, **more}
    return Effect([particles(sprite, **{"rate": _many(rate * (2 if long else 1)), "spread": 180, "area": size * 0.2, "speed": (0, drift), "gravity": gravity, "life": (life * 0.7, life),
                                        "size": {0: size, 0.4: size * 0.85, 1: size * 0.3}, "color": _fading("fx.trail", color, 0.8), "spin": spin, **more})], length=2.0)


@_any_order
def aura(sprite="star", color="#ffe9a0", radius: float = 1.0, height: float = 1.6, rate: float = 14, size: float = 0.22, turn: float = 90, arms: int = 0, life: float = 1.6, around: str = "up") -> Effect:
    """Something that goes around a creature or a thing and rises: a blessing, a curse, fireflies, a whirl of leaves. height: how far it rises, below 0
    comes down, 0 is a halo. turn: degrees per second. arms: 2 or 3 draw spirals, 0 is everywhere. around: "up" stays level, "forward"
    is square to the way that its locator looks and turns along with it: a halo behind a head, a ring around a wrist. For `effects=[fx.loop(fx.aura(...), "middle")]`; on a part that
    moves by itself, see fx.lively, it goes along."""
    orbit = Orbit(radius={0: radius * 0.9, 0.5: radius, 1: radius * 0.8}, rise={0: 0, 1: height}, turn=0 if arms else turn, arms=arms, sweep=(1 if turn >= 0 else -1) * 360 if arms else 0, around=around)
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
    second; rain is 14, a leaf 1; what falls faster than 6 is a streak that makes a ring where it lands. sway: how far it swings from side to side. For a place for good: `/mcfa ambient place`. For rain: `fx.fall("spark", "#a8c4e0", speed=14, sway=0, spin=0)`."""
    life = height / max(speed, 0.05)
    fast = speed > 6
    look = {"facing": "speed", "tall": 7.0, "collide": "end", "sway": None, "spin": 0,
            "end": particles("ring", burst=1, facing="ground", life=(0.25, 0.4), size={0: size, 1: size * 5}, color=_fading("fx.fall", color, 0.5), light=False)} if fast else \
           {"facing": "camera", "collide": True, "sway": (sway, max(1.2, 2.4 / max(speed, 0.4))) if sway else None, "spin": spin}
    return Effect([particles(sprite, rate=_many(rate if rate is not None else min(180.0, area * area * 3.2 / life)), area=area, height=height, drag=3.0, gravity=speed * 3.0,
                             life=(life * 0.8, life * 1.3), size=size, color=_fading("fx.fall", color, 0.9, 0.08), **look)], length=2.0)


@_any_order
def splash(color: str = "#8fc4e8", size: float = 1.0) -> Effect:
    """Something that lands in water, mud, lava or slime: drops that fly up and fall back, a ring on the surface, and spray. size: 1 is a stone, 4 a whale."""
    s = float(size)
    return Effect([
        particles("ring", burst=1, life=0.7, size={0: s * 0.3, 1: s * 2.6}, color={0: (color, 0.8), 1: (color, 0)}, facing="ground", light=False),
        particles("cloud", up=True, burst=round(_many(6)), spread=70, area=s * 0.2, speed=(s * 0.4, s * 1.4), drag=2, gravity=2, life=(0.35, 0.7), size={0: s * 0.3, 1: s * 1.1},
                  color={0: (color, 0.5), 1: (color, 0)}, light=False),
        particles("drop", up=True, burst=round(_many(26)), spread=38, area=s * 0.25, speed=(1.5 + s, 3.5 + s * 2.2), gravity=13, drag=0.2, life=(0.5, 1.0), size={0: 0.1 + s * 0.08, 1: 0.05 + s * 0.04},
                  color={0: "#ffffff", 0.3: color, 1: (color, 0.4)}, collide="end",
                  end=particles("ring", burst=1, facing="ground", life=0.35, size={0: 0.08 * s, 1: 0.45 * s}, color={0: (color, 0.6), 1: (color, 0)}, light=False)),
    ], length=0.1)


@_any_order
def slash(color="#dff2ff", size: float = 2.5, angle: float = -25.0, seconds: float = 0.28, sprite="slash", ahead: float = 1.0, marks: int = 1) -> Effect:
    """The mark that a blade or a claw leaves in the air: a crescent that turns, square to the way of the effect. angle: how it leans, in degrees; 0 is level, 90 from top to bottom,
    -180 comes from below. marks: how many beside each other; 3 are claws. Two blows: `fx.slash(angle=-40) + fx.slash(angle=140).after(0.2)`. Start it in the clip at the
    moment of the hit. ahead: how many blocks in front it appears."""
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
def wave(color="#ffe9a0", radius: float = 4.0, seconds: float = 0.6, sprite="ring", ahead: "float | None" = None, facing: str = "ground") -> Effect:
    """A ring that runs out over the ground, up and down over the blocks there: a stomp, a call, a shield that breaks. radius: how far it comes. facing: "level" lets it float,
    `ahead` blocks high, and "forward" sends it square to the way of the effect."""
    colors = [color] if isinstance(color, str) else list(color)
    return Effect([particles(sprite, burst=1, life=seconds, ahead=(0 if facing == "ground" else 0.1) if ahead is None else ahead, facing=facing, size={0: radius * 0.2, 0.4: radius * 1.5, 1: radius * 2}, angle=0,
                             color={0: (colors[0], 0.95), 0.5: (colors[-1], 0.6), 1: (colors[-1], 0)})], length=seconds)


@_any_order
def circle(color="#c79bff", radius: float = 2.0, seconds: float = 3.0, sprite="circle", turn: float = 40.0, motes: float = 14, facing: str = "ground") -> Effect:
    """A picture that opens on the ground, turns, and goes out, with sparks that rise from its edge: a summoning, a trap, a healing place, a gate (sprite="spiral",
    facing="forward"). motes: how many sparks per second. sprite: one of your own is a sign that nobody else has."""
    colors = [color] if isinstance(color, str) else list(color)
    flat = facing in ("ground", "level")
    return Effect([
        particles(sprite, burst=1, life=seconds, facing=facing, angle=0, spin=turn, size={0: radius * 0.4, 0.12: radius * 2.1, 0.18: radius * 2, 0.9: radius * 2, 1: radius * 1.6},
                  color={0: (colors[0], 0), 0.1: colors[0], 0.85: (colors[-1], 0.9), 1: (colors[-1], 0)}),
        particles("glow", burst=1, life=seconds, facing=facing, size=radius * 2.6, color={0: (colors[-1], 0), 0.15: (colors[-1], 0.4), 0.85: (colors[-1], 0.3), 1: (colors[-1], 0)}),
        *([particles("ember", rate=_many(motes), length=max(0.1, seconds - 0.8), life=(0.6, 1.1), size={0: 0.12, 1: 0.04}, color=_fading("fx.circle", color),
                     orbit=Orbit(radius={0: radius, 1: radius * 0.9}, rise={0: 0, 1: radius * 0.8}, turn=turn, around="up" if flat else "forward"))] if motes else []),
    ], length=seconds, glow=(8, seconds, 0.0))


# For fx.warn. They give light and cover: so a warning can be read in a dark cave and on snow
DISC = sprite(lambda x, y, r, a: (r < 0.97) * 0.9, size=64, cover=0.9, light=True)
EDGE = sprite(lambda x, y, r, a: (r < 0.98) * (r > 0.9) + (r <= 0.9) * (r > 0.8) * 0.25, size=64, cover=0.9, light=True)
STEPS = 8          # in so many times at most a lane or a cone fills


def warn(radius: float = 2.5, seconds: float = 1.2, color: str = "#ff4a2a", lane=None, cone=None) -> Effect:
    """Shows on the ground where a blow is going to land and when: a dark shape with a bright edge that fills up, and is full at the blow. Everybody can read it, on snow and in the dark.

    radius: a circle, in blocks. lane: `(length, width)` instead, a strip ahead that fills away from the effect: a charge, a beam, a row of spikes. cone: `(length, degrees)`, for a breath
    or a sweep. seconds: from its start to the blow. What is ahead: where the effect goes, or where the creature behind it looks. Lanes and cones are rows of round marks, because Bedrock
    cannot turn a picture on uneven ground. It does no damage: let that come after so many seconds, `fx.warn(3, 1.2) + fx.explosion(3).after(1.2)`, or in an attack:
    `b.at("aim", to="spot", effect=fx.warn(2, 1))` with the mark of the blow a second later."""
    where = "fx.warn"
    if lane and cone:
        raise McfaError(where, "a lane and a cone at once", "give one of them, or add two warnings with +")
    if not 0.2 <= seconds <= 30:
        raise McfaError(where, f"seconds={seconds!r} is not possible", "use 0.2 to 30, and more than half a second when somebody has to get away")

    def mark(sprite, size, colors, start=0.0, spots=()):
        return particles(sprite, burst=1, start=start, life=round(seconds - start, 3), facing="ground", angle=0, size=size, color=colors, spots=spots)
    fades = min(0.12, seconds / 5) / seconds           # in and out
    dark, edge = ({0: (c, 0), fades: (c, a), 1: (c, a)} for c, a in (("#140a08", 0.4), (color, 0.95)))
    if not lane and not cone:
        if not 0.3 <= radius <= 20:
            raise McfaError(where, f"radius={radius!r} is not possible", "use 0.3 to 20 blocks")
        return Effect([mark(DISC, radius * 2, dark), mark(EDGE, radius * 2, edge), mark(DISC, {0: 0.0, 1: radius * 2}, {0: (color, 0.55), 0.85: (color, 0.65), 1: ("#ffffff", 0.75)})], length=seconds)
    try:
        long, wide = (float(v) for v in lane or cone)
    except (TypeError, ValueError):
        raise McfaError(where, f"{lane or cone!r} is not possible", "write lane=(8, 2) or cone=(6, 60)") from None
    if not 1 <= long <= 32 or lane and not 0.5 <= wide <= long or cone and not 10 <= wide <= 180:
        raise McfaError(where, f"{'lane' if lane else 'cone'}=({long:g}, {wide:g}) is not possible", "use 1 to 32 blocks long, a lane no wider than it is long, and a cone of 10 to 180 degrees")
    if lane:
        rows = max(1, round(long / wide))
    else:
        rows = max(2, min(6, round(long / 1.4)))
    size = wide if lane else long / rows               # of one mark
    places = []                                        # one list per row
    for i in range(rows):
        far = (i + 0.5) * long / rows
        beside = max(1, round((i + 0.5) * math.radians(wide))) if cone else 1      # so that they touch
        turns = [math.radians(wide) * ((k + 0.5) / beside - 0.5) for k in range(beside)] if cone else [0.0]
        places.append([(far * math.cos(t), far * math.sin(t)) for t in turns])
    steps = min(STEPS, rows)
    every, out = [p for row in places for p in row], []
    for k in range(steps):
        row = [p for i, r in enumerate(places) if i * steps // rows == k for p in r]
        begin = round(seconds * k / steps, 2)
        full = min(0.95, seconds / steps / (seconds - begin))
        out.append(mark(DISC, {0: size * 0.2, full: size, 1: size}, {0: (color, 0.55), 0.85: (color, 0.65), 1: ("#ffffff", 0.75)}, begin, row))
    return Effect([mark(DISC, size, dark, 0.0, every), mark(EDGE, size, edge, 0.0, every), *out], length=seconds)


_palette = palette
