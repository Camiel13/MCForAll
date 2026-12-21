"""Ready-made effects. Every number is a parameter of fx.particles, so copy one to make your own."""
import numpy as np

from ..errors import McfaError
from .effect import Blast, Effect, Flash, Rubble, particles

# core, hot, middle, dark, smoke, dust
PALETTES = {
    "fire": ("#fff6d8", "#ffc64a", "#ff7a18", "#a8200a", "#4b423d", "#9a8b7a"),
    "frost": ("#ffffff", "#bff3ff", "#5cc4ff", "#1c4fb0", "#c8d8e4", "#dfeaf2"),
    "soul": ("#eaffff", "#8ff6ee", "#23b9c4", "#0b4a66", "#1c2a30", "#5f7a80"),
    "poison": ("#f7ffd0", "#c8f04a", "#5fb81e", "#1f5a14", "#2a3320", "#7c8a55"),
    "void": ("#ffe8ff", "#e08cff", "#8a2be2", "#31095e", "#17101f", "#5a4a68"),
}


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


def fire_breath(palette="fire", length: float = 9.0, width: float = 1.0, sound: "str | None" = None) -> Effect:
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


def explosion(size: float = 3.0, palette="fire", strength: float = 10.0, blocks: bool = False, fire: bool = False,
              sound: "str | None" = None, shake: float = 1.0, glow: int = 15, phases=PHASES, rubble=0) -> Effect:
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


def rubble(count: int = 8, size=(0.2, 0.5), speed: float = 7.0, block: "str | None" = None, spread: float = 40.0, material="stone", **more) -> Effect:
    """Only pieces of blocks that fly up, tumble and bounce, without a blast: a stomp on the ground, a wall that breaks, a
    crate that falls apart. In a clip it comes out of the locator. The rest is in fx.Rubble: rough, spin, life, dust."""
    return Effect([], rubble=Rubble(int(count), float(speed), block=block, size=size, spread=float(spread), material=material, **more), length=0.1)


def phase(name: str, size: float = 3.0, palette="fire") -> Effect:
    """One phase of an explosion on its own, only the particles. name: from fx.PHASES. Add them up with +."""
    return explosion(size, palette, strength=0, shake=0, glow=0, phases=(name,)) if name != "flash" else flash(size, palette)


def flash(size: float = 2.0, palette="fire", level: int = 15, seconds: float = 0.25, strength: float = 0.5) -> Effect:
    """A short, bright light: a burst of rays with a glow, light on the blocks around it, and a view that lights up.
    size: radius in blocks. level: light level, 1 to 15. strength: how much the view lights up close by, 0 is not."""
    s = float(size)
    return Effect([e for _, e in _phases(s, palette)["flash"]], glow=(int(level), float(seconds), 0.0),
                  flash=Flash(_palette(palette)[1], float(strength), float(seconds), 6 + s * 8) if strength else None)


def lightning(height: float = 20.0, color: str = "#9fc4ff", branches: int = 4, damage: float = 0.0, width: float = 1.0,
              sound: "str | None" = "entity.lightning_bolt.thunder", vanilla: bool = False, seed: int = 1) -> Effect:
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


def mist(color: str = "#c9d3da", area: float = 8.0, height: float = 1.6, density: float = 1.0) -> Effect:
    """Ground fog: large, slow, soft clouds over a square of `area` blocks to every side. Let a fog zone bring it
    (`mod.fog(..., mist=...)`) or a creature (`effects=[fx.loop(...)]`). density: 1 is a thick layer."""
    rate = density * area * area * 0.11
    return Effect([
        particles("cloud", rate=_many(rate), area=area, height=height * 0.6, speed=(0.05, 0.3), flat=True, life=(5, 8), size={0: 1.8 + height, 1: 3.4 + height},
                  color={0: (color, 0), 0.25: (color, 0.58), 0.7: (color, 0.5), 1: (color, 0)}, spin=5, light=False),
    ], length=2.0)


def smoke_bank(color: str = "#3d3a38", area: float = 5.0, height: float = 4.0, density: float = 1.0) -> Effect:
    """A thick, slow bank of smoke that hangs in the air and drifts up a little."""
    return Effect([
        particles("cloud", rate=_many(density * area * area * 0.12), area=area, height=height, spread=60, speed=(0.05, 0.35), gravity=-0.03, life=(4, 7),
                  size={0: 2.2, 1: 4.6}, color={0: (color, 0), 0.25: (color, 0.45), 0.7: (color, 0.38), 1: (color, 0)}, spin=8, light=False),
    ], length=2.0)


def steam(length: float = 3.0, color: str = "#e8edf0", density: float = 1.0) -> Effect:
    """A jet of steam from wherever it is put, that swells and dissolves. length: how far it reaches in blocks."""
    v = float(length)
    return Effect([
        particles("cloud", rate=_many(16 * density), spread=9, speed=(v * 1.2, v * 1.7), drag=1.6, gravity=-0.9, life=(0.9, 1.7),
                  size={0: v * 0.1, 0.4: v * 0.36, 1: v * 0.7}, color={0: (color, 0), 0.08: (color, 0.6), 0.5: (color, 0.34), 1: (color, 0)}, spin=40, light=False),
    ], length=2.0)


_palette = palette
