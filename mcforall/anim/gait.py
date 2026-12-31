"""Walking on planted feet. The feet stand still on the ground at the speed of the clip; the body moves over them."""
import functools
import math

import numpy as np

from ..errors import McfaError
from .motion import wave
from ..model.pose import around, euler, rotation_matrix, sample
from .solve import _corners, about, crouch, longest_step, nearest, plant, sideways, whole as takes_over


def walk(clip, legs, lift: float = 4.0, stand: float = 0.62, phases=None, toes: float = 32.0, step: "str | None" = None, loud: float = 0.4, dust=None):
    """Let legs walk at the speed of the clip: `w = m.clip("walk", **gait.pace(legs)); gait.walk(w, legs)`, or m.clip("walk", 1.2, loop=True, speed=2.5) with numbers of your own. Running is gait.run.

    The body comes down by itself when the steps are long for its legs, by a fifth of them at most; for longer steps `mcfa check` tells which
    length of the clip fits. legs: rig.Leg parts. lift: how high a foot comes, in pixels. stand: share of the cycle that a foot is on the ground.
    phases: moment in the cycle at which every foot lands, 0..1. Give the legs in pairs from front to back: front left,
    front right, ... Default for four legs: left back, left front, right back, right front. For six and more: neighbours
    take turns, as insects and spiders do. toes: how far they point down when a foot leaves the ground; for legs that
    stand out sideways 0 is best. Those turn around the hip by themselves, see anim/solve.py. step: a sound (mod.sound, or one of the game) at
    the moment that each foot lands, as loud as `loud`; give the entity `voice=behavior.voice(step=False)` then, or it has the steps of the game too.
    dust: an effect, a name (mod.effect) or `fx...`, under each foot that lands: dust, a splash, or for something huge `fx.shake(0.2, 0.2, 12)`.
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
        if dust is not None:
            clip.effect(dust, leg.bones[-1], phase % 1.0 * clip.length)
    return clip


GRAVITY = 9.8
BRISK, FAST = 0.25, 2.4            # how fast animals of any size walk and gallop: speed squared, over gravity times the length of their legs
QUICKEST = 0.32                    # seconds of the shortest cycle: with faster legs nobody sees steps, only flicker


def _leg_length(legs) -> float:
    """In blocks: from the hip to the ground, of the longest."""
    return max(leg.joints[0][1] - min(0.0, leg.joints[-1][1]) for leg in legs) / 16


def _natural(tall: float, speed: float) -> float:
    """Seconds of one cycle of legs that are so many blocks long, at so many blocks per second. Animals from a mouse to an elephant take longer steps as they go faster, and do so alike."""
    return 2.4 * tall * (speed * speed / GRAVITY / tall) ** 0.34 / speed


def pace(legs, how: str = "walk", speed: "float | None" = None) -> dict:
    """The length and the speed of a clip in which legs of this size take steps as those of a real animal, neither pattering nor floating: `m.clip("walk", **gait.pace(legs))`, `m.clip("run", **gait.pace(legs, "run"))`.

    legs: rig.Leg parts. how: "walk" or "run"; it chooses the speed when you give none. speed: blocks per second that it really goes, which is about 43 times the square of `speed` of the entity:
    2.7 for 0.25. Then the clip is not played faster or slower. Gives length, loop and speed for model.clip.
    """
    if how not in ("walk", "run"):
        raise McfaError("gait.pace", f"{how!r} is not known", 'use "walk" or "run"')
    if speed is not None and not 0.05 <= speed <= 60:
        raise McfaError("gait.pace", f"speed={speed!r} is not possible", "use 0.05 to 60 blocks per second")
    tall = max(0.05, _leg_length(legs))
    speed = speed or round(math.sqrt((BRISK if how == "walk" else FAST) * GRAVITY * tall), 2)
    length = _natural(tall, speed)
    if how == "walk":                                  # a foot stands for two thirds of it, and has to reach that far
        length = min(length, longest_step(legs) / (speed * 16 * 0.62))
    return {"length": round(max(QUICKEST, length), 2), "loop": True, "speed": speed}


# When every foot lands, for front left, front right, back left, back right, and the share of the time that it stands
GAITS = {"gallop": ((0.46, 0.60, 0.0, 0.13), 0.30), "trot": ((0.0, 0.5, 0.5, 0.0), 0.40), "bound": ((0.48, 0.52, 0.0, 0.04), 0.28)}


def run(clip, legs, body=None, neck=None, style: "str | None" = None, stand: "float | None" = None, lift: "float | None" = None, bend: float = 1.0, toes: float = 45.0,
        step: "str | None" = None, loud: float = 0.5, dust=None):
    """Let legs run: long steps with moments in which no foot touches the ground, and a body that goes along with them. `r = m.clip("run", **gait.pace(legs, "run")); gait.run(r, legs, body, neck)`.
    A creature with a looping clip "run" plays it by itself as soon as it goes much faster than its "walk" was made for: when it hunts, flees or charges. Do not use gait.body as well.

    legs: rig.Leg parts in pairs from front to back, as for gait.walk. body: the bone that carries them. neck: the first bone of the neck or the head, which stays level while the body rocks.
    style: for four legs "gallop" (default: hind legs one after the other, then the front legs; dogs, cats, horses, deer), "trot" (the legs across from each other together, the body level; for a heavy or a
    calm one) or "bound" (both hind legs together; hares, weasels). Two legs run as people do, six and more keep the order of gait.many.
    stand: share of the cycle that a foot is on the ground (default: what fits the style and the reach of the legs). lift: how high a foot comes, in pixels (default: what fits the legs). bend: how much the body rocks, goes up and down and leans, 1 as in an animal.
    toes: how far they point down in the air. step, loud: the sound of a foot that lands, dust: an effect under it, as in gait.walk.
    """
    where = f"run in clip {clip.name!r}"
    if clip.loop != "loop" or not clip.speed:
        raise McfaError(where, "running needs a looping clip with a speed", 'use m.clip("run", **gait.pace(legs, "run"))')
    if style is not None and (style not in GAITS or len(legs) != 4):
        raise McfaError(where, f"style={style!r} is not possible with {len(legs)} legs", f"use {', '.join(map(repr, GAITS))} for four legs, and no style for others")
    if stand is not None and not 0.1 <= stand <= 0.8:
        raise McfaError(where, f"stand={stand!r} is not possible", "use 0.1 to 0.8")
    if len(legs) == 4:
        phases, usual = GAITS[style or "gallop"]
    else:
        phases, usual = ((0.0, 0.5), 0.34) if len(legs) == 2 else (many(len(legs)), 0.5)
    tall, length = _leg_length(legs) * 16, clip.length
    if stand is None:                                  # who goes fast on short legs is in the air for longer
        stand = max(0.14, min(usual, 0.9 * longest_step(legs, 0.1) / (clip.speed * 16 * length)))
    rocks, lift = len(legs) == 4 and style != "trot", 0.27 * tall if lift is None else lift
    if body is not None:
        high = 0.10 * tall * bend
        if rocks:                                      # the hind legs throw its front up, and it comes down on its front legs
            def turned(t):
                return -7.0 * bend * math.sin(math.tau * (t / length - 0.10))

            def moved(t):                              # highest when it hangs with its feet together, lower when it is stretched out
                return high * (0.65 * math.cos(math.tau * (t / length - 0.95)) + 0.5 * math.cos(2 * math.tau * (t / length - 0.95)) - 0.9)
        else:
            lean = {2: 9.0, 4: 1.5}.get(len(legs), 0.0) * bend

            def turned(t):
                return lean + 1.5 * bend * math.sin(2 * math.tau * (t / length - 0.1))

            def moved(t):                              # highest halfway between two steps
                return high * (math.cos(2 * math.tau * (t / length - stand / 2 - 0.25)) - 1.0) * (1.0 if len(legs) <= 4 else 0.3)
        clip.add(body, rotate=lambda t: (turned(t), 0.0, 0.0), move=lambda t: (0.0, moved(t), 0.0))
        if neck is not None:
            clip.add(neck, rotate=lambda t: (-0.8 * turned(t), 0.0, 0.0))
    elif neck is not None:
        raise McfaError(where, "neck= without body=", "give the bone that carries the legs too: gait.run(clip, legs, body, neck)")
    stride = clip.speed * 16 * length * stand
    paths = [_step(length, stride, stand, phase, lift, toes) for phase in phases]
    clip.solve(crouch(legs, paths, clip.speed * 16 * stand))
    for leg, phase, path in zip(legs, phases, paths):
        clip.solve(plant(leg, path))
        if step:
            clip.sound(step, at=phase % 1.0 * length, volume=loud, pitch=1 + 0.06 * math.sin(2.4 * len(clip._sounds)))
        if dust is not None:
            clip.effect(dust, leg.bones[-1], phase % 1.0 * length)
    return clip


def swim(clip, legs, paddle: float = 0.0, sway: float = 9.0, spread: float = 14.0, down: float = 12.0):
    """Let legs hang loose in the water: they trail behind the body, and every part of them follows the one before it. For the clips "swim" and "float": `s = m.clip("swim", 1.6, loop=True); gait.swim(s, legs)`.
    A crocodile or a newt swims with its tail, and a frog, a dog or a duck with its legs: those get a paddle.

    legs: rig.Leg parts, in pairs from front to back. paddle: 0 lets them trail along the body, 1 lets them hang down and row, left and right in turn, as a dog; 0.5 is in between. sway: degrees that they wave.
    spread: degrees that they stand out from the body. down: degrees that they hang lower than the body. What stays in one place in the water, in a clip "float", looks best with paddle=0.6 or more.
    """
    if not 0 <= paddle <= 1 or not 0 <= sway <= 60 or not 0 <= spread <= 80 or not -30 <= down <= 90:
        raise McfaError(f"swim in clip {clip.name!r}", f"paddle={paddle}, sway={sway}, spread={spread}, down={down} is not possible", "use a paddle of 0 to 1, a sway of 0 to 60, a spread of 0 to 80 and -30 to 90 for down")
    for k, leg in enumerate(legs):
        clip.solve(_loose(leg, clip.length, (0.5 * (k % 2) + 0.5 * (k // 2)) % 1.0, paddle, sway, spread, down))
    return clip


def _loose(leg, length, phase, paddle, sway, spread, down):
    """Solver of one leg in the water. Every bone gets a direction, and turns the shortest way from how it stands to there."""
    joints, names = [np.array(j, float) for j in leg.joints], [b.name for b in leg.bones]
    side = math.copysign(1.0, joints[-1][0] or joints[0][0] or 1.0)
    wide = 0.0 if sideways(joints) is None else 16.0   # a leg that stands out keeps its hip a little turned out, and does not go through the body
    rests = [(b - a) / max(1e-6, float(np.linalg.norm(b - a))) for a, b in zip(joints, joints[1:])]

    def solver(scene):
        out, last = {(n, "rotation"): [] for n in names}, None
        for t in scene.times:
            u, whole, turns = math.tau * (t / length - phase), np.eye(3), []
            for i in range(len(names)):
                late = 0.9 * (i + 1)                   # what is farther from the body comes later
                stroke = math.sin(u - late * 0.8)
                hangs = down + (62 - 14 * i) * paddle - 38 * paddle * stroke + sway * 0.6 * (1 - paddle) * math.sin(u - late) * (0.6 + 0.4 * i)
                out_ = spread * (1 - 0.35 * i) + wide * (i == 0) + sway * 0.5 * (1 - paddle) * math.sin(u - late - 1.0)
                a, b = math.radians(hangs), math.radians(out_)
                if i < len(rests):
                    turn = _between(rests[i], np.array([side * math.sin(b) * math.cos(a), -math.sin(a), math.cos(b) * math.cos(a)]))
                else:                                  # the foot: its toes trail behind the leg, but a foot that rows stands flat against the water
                    turn = rotation_matrix((165 - down + sway * 0.8 * math.sin(u - late)) * (1 - paddle) + (55 + 25 * stroke) * paddle, 0, 0)
                turns.append(np.linalg.solve(whole, turn))
                whole = turn
            last = [nearest(euler(r), last[k] if last else np.zeros(3)) for k, r in enumerate(turns)]
            for n, angles in zip(names, last):
                out[n, "rotation"].append(tuple(angles))
        return out
    return takes_over(leg, solver)


def _between(first, second) -> np.ndarray:
    """The smallest turn that brings one direction to another."""
    axis = np.cross(first, second)
    sine = float(np.linalg.norm(axis))
    if sine < 1e-9:
        return np.eye(3) if first @ second > 0 else about(np.array([1.0, 0, 0]), 180)
    return about(axis / sine, math.degrees(math.atan2(sine, float(first @ second))))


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


def lift(clip, leg, path, toes=0.0, ease: str = "smooth"):
    """Take one foot off the ground along a path, while the body leans on the others: a stomp, a kick, a claw that rakes, a paw that is given. Call it after the movement of the body, and gait.stand for
    the legs that stay where they are.

    leg: the one that goes, as rig.leg returned it. path: how far it goes from the place where it stands, in pixels: {seconds: (x, y, z)}, or a function seconds -> (x, y, z). The front is -z, and (0, 0, 0) is back in its place.
    toes: degrees that they point down, below 0 up; {seconds: degrees} or a function. ease: between keys.
    Example: gait.lift(rake, legs[0], {0: (0, 0, 0), .5: (6, 26, 4), .7: (-8, 0, -14), 1.4: (0, 0, 0)}, toes={0: 0, .5: -30, .7: 25, 1.4: 0})
    """
    from .arms import _path
    where = f"clip {clip.name!r}, lift of a foot"
    if not hasattr(leg, "joints") or not hasattr(leg, "foot"):
        raise McfaError(where, "this is not one leg", "use what rig.leg returned, one at a time; the others stand with gait.stand")
    at = _path(where, path, ease)
    tip = toes if callable(toes) else _number(where, toes, ease)
    return clip.solve(plant(leg, lambda t: (*at(t), tip(t))))


def _number(where, value, ease):
    from .arms import _path
    if not isinstance(value, dict):
        return lambda t: value
    line = _path(where, {t: (v, 0, 0) for t, v in value.items()}, ease)
    return lambda t: line(t)[0]


def hop(clip, body, legs=(), high: float = 8.0, jumps: int = 1, stand: float = 0.4, lean: float = 8.0, step: "str | None" = None, loud: float = 0.4):
    """Go forward in jumps, as a rabbit, a frog or a slime does: model.clip("walk", 0.8, loop=True, speed=2.5). It sinks in when it lands, and that is where the next jump comes from.

    legs: rig.Leg parts, which all push off together. Without legs the body itself is squeezed where it lands, and stays in its place on the ground until it jumps. high: pixels.
    jumps: per loop. stand: share of the time on the ground. lean: degrees that it looks up when it leaves, and down when it lands. step: the sound of landing.
    """
    where = f"hop in clip {clip.name!r}"
    if not 0.15 <= stand <= 0.85 or jumps < 1 or jumps != int(jumps) or high <= 0:
        raise McfaError(where, f"high={high}, jumps={jumps}, stand={stand} is not possible", "use a height above 0, one whole jump or more, and 0.15 to 0.85 of the time on the ground")
    jumps = int(jumps)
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
    """Pull the legs up under the body, for flying; in the water they trail behind it with gait.swim. The feet then follow the body instead of the ground.

    amount: 0 stands on the ground, 1 is pulled up; a number or a function of the time. back, up: how far every foot goes
    from its place under the body, in pixels (default: what fits the leg, 14 and 9 at most). toes: how far they point down.
    """
    at = amount if callable(amount) else (lambda t: amount)
    for leg in legs:
        high = leg.joints[0][1] - leg.joints[-1][1]
        clip.solve(_tucked(leg, at, min(14.0, 0.75 * high) if back is None else back, min(9.0, 0.5 * high) if up is None else up, toes))
    return clip


DEEP = 0.3          # pixels that a foot may go into the ground


FOLDS = 7.0         # how many of the layers of _tucked a leg goes through in a second


def _eased(times, more):
    """A leg is folded further from one moment to the next when it would go through the ground. It begins a bit before and lets go a bit after, or it snaps from one way of lying to another."""
    if not more.any():
        return more
    apart = np.abs(times[:, None] - times[None])
    slope = (more[None] - FOLDS * apart).max(1).clip(0)
    near = (0.1 - apart).clip(0)
    return (near @ slope) / near.sum(1)


def _tucked(leg, amount, back, up, toes):
    def solver(scene):
        front = leg.joints[-1][2] < 0
        shift = (-leg.joints[-1][0] * 0.12, up * (1.22 if front else 1), back * (0.75 if front else 1.0), toes)
        # As if the body stands still: the feet keep their place under it
        body, foot = scene.still(scene.bones[leg.bones[0].name].parent), leg.bones[-1].name
        high = plant(leg, lambda t: shift)(body)
        low = _lowest(leg, scene)
        at = lambda i, one: {k: one[k][i] for k in one}
        sunk = any(low(i, at(i, high)) < -DEEP for i, t in enumerate(scene.times) if amount(t) > 0)
        if all(amount(t) >= 1 for t in scene.times) and not sunk:
            return high
        up_there = scene.missed[foot]
        layers = [high]
        if sunk:                                       # the body lies on them: folded as far as they go, beside it
            most = leg.joints[0][1] - leg.joints[-1][1]
            layers += [plant(leg, lambda t: (shift[0], share * most, back * 0.4, 0.0))(body) for share in (0.7, 0.95)]
        ground = plant(leg, lambda t: (0.0, 0.0, 0.0, 0.0))(scene)
        scene.missed[foot] = [h * amount(t) if amount(t) > 0.5 else g * (1 - amount(t)) for t, h, g in zip(scene.times, up_there, scene.missed[foot])]
        mix = lambda a, b, u: {k: tuple(x + (y - x) * u for x, y in zip(a[k], b[k])) for k in a}
        steps = [ground, *layers]

        def part(i, way):
            k = min(int(way), len(steps) - 2)
            return mix(at(i, steps[k]), at(i, steps[k + 1]), way - k)
        much = np.array([min(1.0, max(0.0, amount(t))) for t in scene.times])
        more = np.zeros(len(much))
        for i, way in enumerate(much):
            if way > 0 and low(i, part(i, way)) < -DEEP:      # it folds further where it would go through the ground, as one that stands up from lying does
                while way < len(steps) - 1 and low(i, part(i, way)) < -DEEP:
                    way = min(way + 0.08, len(steps) - 1)
                more[i] = way - much[i]
        parts = [part(i, way) for i, way in enumerate(np.minimum(much + _eased(np.array(scene.times), more), len(steps) - 1))]
        return {k: [p[k] for p in parts] for k in high}
    return takes_over(leg, solver)


def fly(clip, legs, trail=0.7, fold=0.5, swing: float = 10.0, beat: "float | None" = None, toes=65.0, amount=1.0):
    """Legs in the air: they hang from the body with their own weight, bent and with limp toes, and swing after its wing beats, every part a little later than the one before it. No two legs
    do the same. `gait.fly(f, legs)` in a clip "fly", and with trail=0.1 in a clip "hover". gait.tuck only pulls them up, as the wheels of a plane.

    legs: rig.Leg parts, in pairs from front to back; give front and hind legs a call of their own when they should hang differently. trail: 1 lets them stream out behind it, as when it goes
    fast, 0 hang straight down, as when it hangs on its wings, and below 0 reach forward, to -1: claws that come first in a dive. fold: 0 nearly straight, 1 folded up under the body. toes: degrees
    that the feet hang down from level; below 0 the claws stand up, to seize. Those three are a number or a function of the time. swing: degrees that they go along with the beats, 0 for legs as of
    wood. beat: seconds of one wing beat; by itself the length of the clip. amount: 1 is in the air, and 0 what they did before in this clip, or else standing on the ground; a function of the time
    for a takeoff and a landing.
    Call it after the movement of the body: they hang down in the world, however the body leans."""
    where = f"gait.fly in clip {clip.name!r}"
    if not 0 <= swing <= 60 or beat is not None and not 0.1 <= beat <= 60:
        raise McfaError(where, f"swing={swing}, beat={beat} is not possible", "use a swing of 0 to 60 degrees and a beat of 0.1 to 60 seconds")
    for name, given, low, high in (("trail", trail, -1, 1), ("fold", fold, 0, 1), ("toes", toes, -90, 180), ("amount", amount, 0, 1)):
        if not callable(given) and not low <= given <= high:
            raise McfaError(where, f"{name}={given} is not possible", f"use {low} to {high}, or a function of the time")
    at = [v if callable(v) else (lambda t, v=v: v) for v in (trail, fold, toes, amount)]
    beats = max(1, round(clip.length / (beat or clip.length)))
    for k, leg in enumerate(legs):
        clip.solve(_flown(leg, k, clip.length, beats, swing, *at))
    return clip


def _flown(leg, k, length, beats, swing, trail, fold, toes, amount):
    """Solver of one leg in the air. Every bone gets a direction in the plane of the leg, as an angle from down to behind."""
    joints, names = [np.array(j, float) for j in leg.joints], [b.name for b in leg.bones]
    rests = [(b - a) / max(1e-6, float(np.linalg.norm(b - a))) for a, b in zip(joints, joints[1:])]
    wide, front = sideways(joints) is not None, joints[-1][2] < 0
    chord = joints[-1] - joints[0]
    tilt = math.degrees(math.atan2(chord[2], -chord[1]))
    angles = [math.degrees(math.atan2(r[2], -r[1])) for r in rests]
    bends = [0.0 if wide or len(rests) < 2 else a - tilt for a in angles]                         # what makes a knee of it
    if not wide and len(rests) > 1 and max(map(abs, bends)) < 12:                                  # a post with a joint in it: an elbow behind, a knee in front
        bends = [(25.0 if front == (i % 2 == 0) else -25.0) for i in range(len(rests))]
    beat, slow = math.tau * beats / length, math.tau * max(1, round(beats / 3)) / length
    calm = 0.6 if beats > 1 else 0.25                                                              # share of the slow swing; with one beat it takes as long, and could undo the other
    late = 0.45 * (k % 2) + 0.9 * (k // 2 % 2)                                                     # its own moment

    def solver(scene):
        parent = scene.bones[names[0]].parent
        out, last = {(n, "rotation"): [] for n in names}, None
        ground, missed = None, scene.missed.get(names[-1])
        if any(amount(t) < 1 for t in scene.times):
            if scene.before:                               # what it did before: standing, lying, walking
                ground = {(b, "rotation"): [sample(scene.before[b].get("rotation", [(0.0, (0.0, 0.0, 0.0))]), t) for t in scene.times] for b in names}
            else:
                ground = plant(leg, lambda t: (0.0, 0.0, 0.0, 0.0))(scene)
                missed = scene.missed[names[-1]]
        for n, (t, mats) in enumerate(zip(scene.times, scene.matrices)):
            much, back, folded = min(1.0, max(0.0, amount(t))), min(1.0, max(-1.0, trail(t))), min(1.0, max(0.0, fold(t)))
            pulls = math.sin(beat * t - late)              # the body goes up, and they stay behind
            own = math.sin(slow * t + 2.4 * k + 1.0)
            lean = _hangs(mats[parent][:3, :3], 1 - 0.7 * abs(back))
            tilts = (58 if front else 66) * back if back > 0 else 72 * back
            bend = 0.4 + 2.3 * folded - 0.014 * swing * pulls
            whole, turns = np.eye(3), []
            for i, name in enumerate(names):
                sways = swing * (0.45 + 0.3 * i) * (math.sin(beat * t - late - 0.75 * (i + 1)) + calm * math.sin(slow * t + 2.4 * k + 1.0 - 0.6 * i)) / (0.7 + calm)
                if i < len(rests):
                    a = math.radians(max(-125.0, min(155.0, tilts + bends[i] * bend + sways + (tilt if wide else 0))))
                    x = rests[i][0] * (1.0 if wide else 0.8) + 0.05 * swing / 10 * own * math.copysign(1.0, joints[-1][0] or 1.0)
                    flat = math.sqrt(max(0.0, 1 - x * x))
                    if wide:                                # it stands out: it swings around its hip, and its feet hang
                        way = rotation_matrix(0.6 * math.degrees(a), 0, 0) @ rests[i] - np.array([0, 0.25 * folded + 0.1, 0])
                        way /= np.linalg.norm(way)
                    else:
                        way = np.array([x, -math.cos(a) * flat, math.sin(a) * flat])
                    turned = lean @ _between(rests[i], way)
                else:
                    turned = lean @ rotation_matrix(toes(t) + (0.9 * tilts if back > 0 else 0.3 * tilts) + 1.2 * sways, 0, 0)
                turns.append(np.linalg.solve(whole, turned))
                whole = turned
            if much < 1:
                turns = [_part(rotation_matrix(*ground[name, "rotation"][n]), r, much) for name, r in zip(names, turns)]
            last = [nearest(euler(r), last[j] if last else np.zeros(3)) for j, r in enumerate(turns)]
            for name, turn in zip(names, last):
                out[name, "rotation"].append(tuple(turn))
        scene.missed[names[-1]] = [m * (1 - min(1.0, max(0.0, amount(t)))) for m, t in zip(missed or [0.0] * len(scene.times), scene.times)]
        return out
    return takes_over(leg, solver)


def _hangs(body, share: float) -> np.ndarray:
    """The turn in the body that lets something hang straight down in the world however the body leans, up to 55 degrees from its own down. share: how much of it."""
    down = body.T @ np.array([0.0, -1.0, 0.0])
    own = np.array([0.0, -1.0, 0.0])
    away = math.acos(max(-1.0, min(1.0, float(own @ down))))
    if away < 1e-4:
        return np.eye(3)
    return _part(np.eye(3), _between(own, down), share * min(1.0, math.radians(55) / away) * min(1.0, 2 * (1 - away / math.pi)))


def _part(first, second, share: float) -> np.ndarray:
    """Part of the way from one turn to another, the shortest way."""
    turn = first.T @ second
    angle = math.acos(max(-1.0, min(1.0, (float(np.trace(turn)) - 1) / 2)))
    if angle < 1e-5:
        return second
    if angle > math.pi - 1e-3:                             # half a turn has no shortest way: any will do
        axis = np.sqrt(np.maximum(0.0, (np.diag(turn) + 1) / 2))
    else:
        axis = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / (2 * math.sin(angle))
    axis = axis / np.linalg.norm(axis)
    x, y, z = axis
    k, a = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]]), angle * share
    return first @ (np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * (k @ k))


def _lowest(leg, scene):
    """A function (number of the moment, turns on top): how high the lowest joint or foot of the leg comes with these, in pixels above where it stands at rest."""
    shapes = [np.c_[c, np.ones(len(c))] for c in map(_corners, leg.bones)]
    floors, pivots = [min(0.0, float(c[:, 1].min())) if len(c) else 0.0 for c in shapes], [np.array(b.pivot, float) for b in leg.bones]

    @functools.cache
    def steps(i):
        """From the bone above to every bone of the leg, without the turns."""
        m = scene.matrices[i]
        return m[scene.bones[leg.bones[0].name].parent], [np.linalg.inv(m[scene.bones[b.name].parent]) @ m[b.name] for b in leg.bones]

    def low(i, turns) -> float:
        (now, own), out = steps(i), math.inf
        for b, step, shape, floor, pivot in zip(leg.bones, own, shapes, floors, pivots):
            now = now @ step @ around(pivot, rotation_matrix(*turns.get((b.name, "rotation"), (0, 0, 0))))
            if len(shape):
                out = min(out, float((shape @ now[1]).min()) - floor)
        return out
    return low


def lie(clip, body, amount=1.0, on=None, sink: float = 0.5):
    """Let a body lie on the ground: it goes down until it touches, however it is turned. Call it after all other movement of the body, and before
    gait.tuck for its legs and chains.rest_on_ground for a neck and a tail.

    amount: 0 leaves it where it is, 1 lies; a number or a function of the time. on: the bones that it lies on (default: the body with what has no name of a part, so its own boxes).
    sink: pixels that it goes into the ground, for something soft. Pull the legs up with gait.tuck in the same moments, or they stay stretched out in the ground.
    """
    at, bone = amount if callable(amount) else (lambda t: amount), clip.model.find(getattr(body, "name", body))
    bones = [clip.model.find(getattr(b, "name", b)) for b in (on if isinstance(on, (list, tuple)) else [on] if on is not None else [bone])]

    def solver(scene):
        shapes = [(b.name, np.c_[p, np.ones(len(p))]) for b in bones if len(p := _corners(b))]
        if not shapes:
            raise McfaError(f"gait.lie in clip {clip.name!r}", f"{', '.join(repr(b.name) for b in bones)} has no boxes to lie on", "name the bones that do: on=[chest, belly]")
        out = []
        for t, mats in zip(scene.times, scene.matrices):
            low = min(float((p @ mats[name].T)[:, 1].min()) for name, p in shapes)
            above = np.linalg.inv(mats[scene.bones[bone.name].parent])[:3, :3]
            out.append(tuple(float(v) for v in above @ np.array([0, (-sink - low) * at(t), 0])))
        return {(bone.name, "position"): out}
    clip.solve(solver)
    return clip


def body(clip, bone, bob: float = 0.8, sway: float = 0.9, roll: float = 2.0, yaw: float = 2.5, pitch: float = 1.2, phase: float = 0.0,
         lower: float = 0.0):
    """The body over walking feet: up and down twice per cycle, from side to side once. Pixels and degrees.
    lower: how far it stands lower than at rest, which gives the legs room for longer steps. bob: up and down. sway: to the side. roll, yaw, pitch: turning."""
    once, twice = wave(clip.length, phase), wave(clip.length / 2, phase * 2 + 0.1)
    clip.add(bone, rotate=lambda t: (pitch * twice(t + clip.length / 8), yaw * once(t), roll * wave(clip.length, phase + 0.25)(t)),
             move=lambda t: (sway * wave(clip.length, phase + 0.2)(t), bob * twice(t) - bob - lower, 0))
    return clip
