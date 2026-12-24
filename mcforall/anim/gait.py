"""Walking on planted feet. The feet stand still on the ground at the speed of the clip; the body moves over them."""
import math

import numpy as np

from ..errors import McfaError
from .motion import wave
from .solve import _corners, crouch, plant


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


def hop(clip, body, legs=(), high: float = 8.0, jumps: int = 1, stand: float = 0.4, lean: float = 8.0, step: "str | None" = None, loud: float = 0.4):
    """Go forward in jumps, as a rabbit, a frog or a slime does: model.clip("walk", 0.8, loop=True, speed=2.5). It sinks in when it lands, and that is where the next jump comes from.

    legs: rig.Leg parts, which all push off together. Without legs the body itself is squeezed where it lands, and stays in its place on the ground until it jumps. high: pixels.
    jumps: per loop. stand: share of the time on the ground. lean: degrees that it looks up when it leaves, and down when it lands. step: the sound of landing.
    """
    where = f"hop in clip {clip.name!r}"
    if not 0.15 <= stand <= 0.85 or jumps < 1 or high <= 0:
        raise McfaError(where, f"high={high}, jumps={jumps}, stand={stand} is not possible", "use a height above 0, one jump or more, and 0.15 to 0.85 of the time on the ground")
    period, air = clip.length / jumps, 1 - stand
    low, top = _reach(body)
    tall = min(b.joints[0][1] - b.joints[-1][1] for b in legs) if legs else top - low
    # It sinks as fast as it falls, and rises as fast as it leaves, so nothing jerks; but not further than it can
    deep = min(4 * high * stand / (air * math.pi), 0.4 * tall)
    stride = clip.speed * 16 * period * stand
    # Short legs cannot reach that far: then the body waits over its feet while they stand, and makes up for it in the air
    waits = 1.0 if not legs else max(0.0, 1 - 2 * min(_room(leg) for leg in legs) / max(stride, 1e-6))

    def at(t):
        """Height above the ground, share of the way over the ground from -0.5 to 0.5, and how far it looks up from -1 to 1."""
        u = (t / period) % 1.0
        if u < stand:
            return -deep * math.sin(math.pi * u / stand), u / stand - 0.5, -math.cos(math.pi * u / stand)
        s = (u - stand) / air
        return high * 4 * s * (1 - s), 0.5 - s * s * (3 - 2 * s), math.cos(math.pi * s)

    def moved(t):
        y, z, _ = at(t)
        return (0.0, y if legs else max(y, 0.0) - (body.pivot[1] - low) * (1 - _squeeze(y)), waits * z * stride)

    def _squeeze(y):
        return 1 + (y / tall if y < 0 else 0.12 * math.sin(math.pi * min(1.0, y / high)) ** 2)
    clip.add(body, move=moved, rotate=lambda t: (-lean * at(t)[2] if legs else -lean * at(t)[2] * (at(t)[0] > 0) * min(1.0, 4 * at(t)[0] / high), 0.0, 0.0))
    if legs:
        def path(t):
            y, z, up = at(t)
            u = (t / period) % 1.0
            return 0.0, 0.0 if u < stand else y + 0.12 * tall * math.sin(math.pi * (u - stand) / air), z * stride, 0.0 if u < stand else 26.0 * math.sin(math.pi * (u - stand) / air)
        clip.solve(crouch(legs, [path] * len(legs), clip.speed * 16 * stand))
        for leg in legs:
            clip.solve(plant(leg, path))
    else:
        clip.scale(body, lambda t: ((wide := 1 / math.sqrt(_squeeze(at(t)[0]))), _squeeze(at(t)[0]), wide))
    for i in range(jumps if step else 0):
        clip.sound(step, at=i * period, volume=loud)
    return clip


def _room(leg) -> float:
    """How far a foot can go forward and back from its place without a leg that is drawn straight, in pixels."""
    joints = [np.array(j, float) for j in leg.joints]
    size, away = sum(float(np.linalg.norm(b - a)) for a, b in zip(joints, joints[1:])), joints[-1] - joints[0]
    return max(0.0, math.sqrt(max(0.0, (0.94 * size) ** 2 - away[0] ** 2 - away[1] ** 2)) - abs(away[2]))


def _reach(bone) -> tuple[float, float]:
    """The lowest and the highest point of a bone with everything that hangs on it, at rest."""
    model, below = bone.model, [bone]
    for b in model._bones:
        if b.parent in below and b not in below:
            below.append(b)
    ys = np.concatenate([_corners(b) for b in below])[:, 1]
    if not len(ys):
        raise McfaError(f"bone {bone.name!r}", "there are no boxes on it", "give it its boxes first")
    return float(ys.min()), float(ys.max())


def roll(clip, wheels):
    """Let wheels, a ball or a log roll over the ground at the speed of the clip. wheels: bones, each with its pivot in the middle, and that is as high above the ground as the wheel is
    large; a small one turns faster. The clip has to be as long as
    a whole number of turns: when it is not, this says which length fits."""
    wheels = [wheels] if hasattr(wheels, "cubes") else list(wheels)
    if not clip.speed:
        raise McfaError(f"roll in clip {clip.name!r}", "the clip has no speed", 'give it one: model.clip("walk", 1, loop=True, speed=2.5)')
    for wheel in wheels:
        turns = clip.speed * 16 * clip.length / (2 * math.pi * max(wheel.pivot[1], 0.1))
        whole = max(1, round(turns))
        if abs(turns / whole - 1) > 0.08:
            fits = [f"{clip.length * n / turns:.2f}" for n in (max(1, int(turns)), int(turns) + 1)]
            raise McfaError(f"roll in clip {clip.name!r}, bone {wheel.name!r}", f"it turns {turns:.2f} times in this clip, so it would jump at the end", f"make the clip {' or '.join(dict.fromkeys(fits))} seconds long")
        clip.add(wheel, rotate={0: (0, 0, 0), clip.length: (360 * whole, 0, 0)}, ease="linear")
    return clip


def tuck(clip, legs, amount=1.0, back: "float | None" = None, up: "float | None" = None, toes: float = 50.0):
    """Pull the legs up under the body, for flying. The feet then follow the body instead of the ground.

    amount: 0 stands on the ground, 1 is pulled up; a number or a function of the time. back, up: how far every foot goes
    from its place under the body, in pixels (default: what fits the leg, 14 and 9 at most). toes: how far they point down.
    """
    at = amount if callable(amount) else (lambda t: amount)
    for leg in legs:
        high = leg.joints[0][1] - leg.joints[-1][1]
        clip.solve(_tucked(leg, at, min(14.0, 0.75 * high) if back is None else back, min(9.0, 0.5 * high) if up is None else up, toes))
    return clip


def _tucked(leg, amount, back, up, toes):
    def solver(scene):
        front = leg.joints[-1][2] < 0
        shift = (-leg.joints[-1][0] * 0.12, up * (1.22 if front else 1), back * (0.75 if front else 1.0), toes)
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
    lower: how far it stands lower than at rest, which gives the legs room for longer steps. bob: up and down. sway: to the side. roll, yaw, pitch: turning."""
    once, twice = wave(clip.length, phase), wave(clip.length / 2, phase * 2 + 0.1)
    clip.add(bone, rotate=lambda t: (pitch * twice(t + clip.length / 8), yaw * once(t), roll * wave(clip.length, phase + 0.25)(t)),
             move=lambda t: (sway * wave(clip.length, phase + 0.2)(t), bob * twice(t) - bob - lower, 0))
    return clip
