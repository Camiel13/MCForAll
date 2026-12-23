"""Lights and effects that a creature always has: `mod.entity(..., effects=[fx.light("core"), fx.loop("steam", "vent")])`."""
from dataclasses import dataclass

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

    def __post_init__(self):
        self.at = getattr(self.at, "name", self.at)    # a bone goes by its name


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


def loop(effect, at: str, when: "str | None" = None) -> Attached:
    """An effect (a name from mod.effect, or an Effect) that goes on for as long as the creature is there. at: a locator or a bone.
    Its light goes along too, and so does an fx.force: a storm that always blows around it. Damage and what is on the screen do not repeat. when: only while this flag is on, or "!flag"."""
    at = getattr(at, "name", at)
    if not isinstance(at, str):
        raise McfaError("fx.loop", f"{at!r:.40} is not a locator", 'first the effect, then where: fx.loop(fx.mist("#a8d8e8"), "body")')
    return Attached(at, effect, 0, 0.0, when)


def fog_around(fog: str, radius: float = 10.0, when: "str | None" = None) -> Around:
    """A ball of fog (a name from mod.fog) around the creature. Everyone inside sees it."""
    if not 1 <= radius <= 128:
        raise McfaError(f"fog_around {fog!r}", f"radius {radius} is not possible", "use 1 to 128 blocks")
    return Around(fog, float(radius), when)
