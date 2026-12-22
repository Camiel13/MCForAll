"""Walking on planted feet. The feet stand still on the ground at the speed of the clip; the body moves over them."""
import math

from ..errors import McfaError
from .motion import wave
from .solve import crouch, plant


def walk(clip, legs, lift: float = 4.0, stand: float = 0.62, phases=None, toes: float = 32.0, step: "str | None" = None, loud: float = 0.4):
    """Let legs walk at the speed of the clip: model.clip("walk", 1.2, loop=True, speed=2.5).

    The body comes down by itself when the steps are long for its legs, by a fifth of them at most; for longer steps `mcfa check` tells which
    length of the clip fits. legs: rig.Leg parts. lift: how high a foot comes, in pixels. stand: share of the cycle that a foot is on the ground.
    phases: moment in the cycle at which every foot lands, 0..1. Give the legs in pairs from front to back: front left,
    front right, ... Default for four legs: left back, left front, right back, right front. For six and more: neighbours
    take turns, as insects and spiders do. toes: how far they point down when a foot leaves the ground; for legs that
    stand out sideways 0 is best. Those turn around the hip by themselves, see anim/solve.py. step: a sound (mod.sound, or one of the game) at
    the moment that each foot lands, as loud as `loud`; give the entity `voice=behavior.voice(step=False)` then, or it has the steps of the game too.
    """
    if clip.loop != "loop" or not clip.speed:
        raise McfaError(f"clip {clip.name!r}", "walking needs a looping clip with a speed", "use model.clip(name, length, loop=True, speed=2.5)")
    if phases is None:
        phases = {4: (0.25, 0.75, 0.0, 0.5), 2: (0.0, 0.5)}.get(len(legs)) or many(len(legs))
    stride = clip.speed * 16 * clip.length * stand     # how far the ground passes while a foot stands on it
    paths = [_step(clip.length, stride, stand, phase, lift, toes) for phase in phases]
    clip.solve(crouch(legs, paths, clip.speed * 16 * stand))
    for leg, phase, path in zip(legs, phases, paths):
        clip.solve(plant(leg, path))
        if step:                                       # no two feet sound quite the same
            clip.sound(step, at=phase % 1.0 * clip.length, volume=loud, pitch=1 + 0.06 * math.sin(2.4 * len(clip._sounds)))
    return clip


def many(count: int) -> list[float]:
    """Phases for six legs or more, in pairs from front to back: a foot stands while its neighbours step, and a wave runs
    along the body."""
    if count % 2:
        return [i / count for i in range(count)]
    return [(0.5 * ((i // 2 + i % 2) % 2) - 0.06 * (i // 2)) % 1.0 for i in range(count)]


def _step(period, stride, stand, phase, lift, toes):
    def at(t):
        u = (t / period - phase) % 1.0
        if u < stand:
            return 0.0, 0.0, stride * (u / stand - 0.5), 0.0
        s = (u - stand) / (1 - stand)
        # Leaves the ground and lands with the speed of the ground, so nothing jerks
        v = stride / stand * (1 - stand)
        a, b = stride / 2, -stride / 2
        z = a * (2 * s ** 3 - 3 * s * s + 1) + v * (s ** 3 - 2 * s * s + s) + b * (3 * s * s - 2 * s ** 3) + v * (s ** 3 - s * s)
        y = lift * math.sin(math.pi * s ** 0.75)
        pitch = toes * math.sin(math.pi * min(1.0, s / 0.62)) * (1 - s) - toes * 0.35 * max(0.0, math.sin(math.pi * (s - 0.55) / 0.45)) * (s > 0.55)
        return 0.0, y, z, pitch
    return at


def stand(clip, legs, spread=0.0):
    """Keep all feet where they are while the body moves: breathing, looking around, a bite.
    spread: how far they slide outward, in pixels; a number or a function of the time."""
    at = spread if callable(spread) else (lambda t: spread)
    for leg in legs:
        side = 1 if leg.joints[-1][0] > 0 else -1
        clip.solve(plant(leg, lambda t, side=side: (side * at(t), 0.0, 0.0, 0.0)))
    return clip


def tuck(clip, legs, amount=1.0, back: float = 14.0, up: float = 9.0, toes: float = 50.0):
    """Pull the legs up under the body, for flying. The feet then follow the body instead of the ground.

    amount: 0 stands on the ground, 1 is pulled up; a number or a function of the time. back, up: how far every foot goes
    from its place under the body, in pixels. toes: how far they point down.
    """
    at = amount if callable(amount) else (lambda t: amount)
    for leg in legs:
        clip.solve(_tucked(leg, at, back, up, toes))
    return clip


def _tucked(leg, amount, back, up, toes):
    def solver(scene):
        front = leg.joints[-1][2] < 0
        shift = (-leg.joints[-1][0] * 0.12, up + (2 if front else 0), back * (0.75 if front else 1.0), toes)
        # As if the body stands still: the feet keep their place under it
        high = plant(leg, lambda t: shift)(scene.still(scene.bones[leg.bones[0].name].parent))
        if all(amount(t) >= 1 for t in scene.times):
            return high
        foot = leg.bones[-1].name
        up_there = scene.missed[foot]
        ground = plant(leg, lambda t: (0.0, 0.0, 0.0, 0.0))(scene)
        scene.missed[foot] = [h * amount(t) if amount(t) > 0.5 else g * (1 - amount(t)) for t, h, g in zip(scene.times, up_there, scene.missed[foot])]
        return {k: [tuple(g + (h - g) * amount(t) for g, h in zip(a, b)) for t, a, b in zip(scene.times, ground[k], high[k])] for k in high}
    return solver


def body(clip, bone, bob: float = 0.8, sway: float = 0.9, roll: float = 2.0, yaw: float = 2.5, pitch: float = 1.2, phase: float = 0.0,
         lower: float = 0.0):
    """The body over walking feet: up and down twice per cycle, from side to side once. Pixels and degrees.
    lower: how far it stands lower than at rest, which gives the legs room for longer steps."""
    once, twice = wave(clip.length, phase), wave(clip.length / 2, phase * 2 + 0.1)
    clip.add(bone, rotate=lambda t: (pitch * twice(t + clip.length / 8), yaw * once(t), roll * wave(clip.length, phase + 0.25)(t)),
             move=lambda t: (sway * wave(clip.length, phase + 0.2)(t), bob * twice(t) - bob - lower, 0))
    return clip
