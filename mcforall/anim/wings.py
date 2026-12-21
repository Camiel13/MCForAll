"""Wings of rig.wing: folding, and a beat that runs from the shoulder to the fingertips."""
import math

from ..model.builder import swap_side
from .clear import ROOM, fold_room
from .motion import swing

# Directions in the plane of the wing when folded, in degrees from outward to straight back
FOLDED = {"arm": 78.0, "forearm": -18.0, "finger": 139.0, "fan": 7.5, "roll": 70.0, "out": 24.0}


def _pose(wing, fold: float, lift: float = 0.0, sweep: float = 0.0, twist: float = 0.0, bend=(0.0, 0.0, 0.0), room=ROOM):
    """Rotation, scale and shift per bone. fold: 0 spread, 1 folded. lift: degrees up from the shoulder. sweep: degrees back.
    twist: front edge down. bend: extra lift of the forearm, the fingers and the fingertips. room: see clear.py."""
    s = wing.side
    plane = {k: FOLDED[k] * fold for k in ("arm", "forearm")}
    roll = (FOLDED["roll"] - room[0]) * fold + lift

    def turn(x, back, up):
        return x, -back * s, -up * s
    out = {wing.arm.name: (turn(twist, plane["arm"] + sweep, roll), None, (room[3] * fold * s, room[4] * fold, 0.0)),
           wing.forearm.name: (turn(0, plane["forearm"] - plane["arm"], bend[0]), None, None)}
    webs = iter(wing.webs)
    n = len(wing.fingers)
    for k, (finger, angle) in enumerate(zip(wing.fingers, wing.angles)):
        wanted = FOLDED["finger"] + FOLDED["fan"] * k
        back = (wanted - FOLDED["forearm"] - angle) * fold
        out[finger[0].name] = (turn(0, back, bend[1] + (FOLDED["out"] + room[1]) * fold), None, None)
        out[finger[1].name] = (turn(0, 0, bend[2]), None, None)
        if k + 1 < n:
            gap = wing.angles[k + 1] - angle
            thin = 1 - fold * (1 - max(0.12, FOLDED["fan"] / gap * 1.3))
            for web in (next(webs), next(webs)):
                out[web.name] = (None, (1, 1, thin), None)
    # The skin of the forearm runs on past the wrist, up to the last finger. Folded it may not stick out there
    lower = wing.webs[-2]
    reach = min(1.0, abs(wing.fingers[0].points[0][0] - lower.pivot[0]) / lower.cubes[0].size[0])
    for web, narrow, short in zip(webs, (0.16, 0.5 * room[2]), (reach, 0.55)):
        out[web.name] = (None, (1 - fold * (1 - short), 1, 1 - fold * (1 - narrow)), None)
    return out


def pose(clip, wings, fold=0.0, lift=0.0, sweep=0.0, twist=0.0, bend=None):
    """Put wings in a pose. Every value is a number or a function of the time. A folded wing lies as close to the body as its
    skin can without going into it.

    fold: 0 is spread, 1 is folded against the body. lift: degrees up. sweep: degrees back. twist: front edge down.
    bend: function seconds -> (forearm, fingers, fingertips), extra degrees up.
    """
    f = {k: v if callable(v) else (lambda t, v=v: v) for k, v in (("fold", fold), ("lift", lift), ("sweep", sweep), ("twist", twist))}
    bend = bend or (lambda t: (0.0, 0.0, 0.0))
    times = clip.times()
    for wing in wings:
        frames = [_pose(wing, f["fold"](t), f["lift"](t), f["sweep"](t), f["twist"](t), bend(t)) for t in times]
        for name in frames[0]:
            turn, scale, _ = frames[0][name]
            if turn is not None:
                clip.add(name, rotate={t: p[name][0] for t, p in zip(times, frames)}, ease="linear")
            if scale is not None and any(p[name][1] != (1, 1, 1) for p in frames):
                clip.add(name, scale={t: p[name][1] for t, p in zip(times, frames)}, ease="linear")
        if any(f["fold"](t) > 0 for t in times):
            clip.solve(_beside(wing, wings, f["fold"]))
    return clip


def _beside(wing, wings, fold):
    """Solver: what a folded wing has to lean outward to stay beside the body, known only when the whole model is there."""
    model = wing.arm.model

    def solver(scene):
        known, size = model.__dict__.setdefault("_folds", {}), tuple(len(b.cubes) for b in model._bones)
        if (wing.name, size) not in known:
            known[wing.name, size] = fold_room(model, wing, lambda room: _pose(wing, 1.0, room=room), wings, known.get((swap_side(wing.name), size)))
        room, out = known[wing.name, size], {}
        frames = [(_pose(wing, fold(t), room=room), _pose(wing, fold(t))) for t in scene.times]
        for name in frames[0][0]:                      # turns around one axis add up with the rest, scales multiply with it
            for k, channel in enumerate(("rotation", "scale", "position")):
                if any(now[name][k] != was[name][k] for now, was in frames):
                    out[name, channel] = [tuple(a / b if k == 1 else a - b for a, b in zip(now[name][k], was[name][k])) for now, was in frames]
        return out
    return solver


def beat(clip, wings, body=None, up: float = 42.0, down: float = -32.0, period: "float | None" = None, share: float = 0.46,
         heave: float = 3.0, fold: float = 0.3, lag: float = 0.09, strength=1.0, base=None):
    """Beat the wings: a strong stroke down with spread skin, and a lighter one up with half folded wings.

    up, down: how far the shoulder goes, in degrees. period: seconds per beat (default: the whole clip). share: part of
    the beat for the stroke down. body, heave: bone that rises that many pixels with every stroke. fold: how far the wing
    folds on its way up. lag: how much later every next joint moves, as part of a beat. strength: 0..1 or a function of
    the time, to fade the beat in or out. base: function seconds -> (fold, lift) for where the wing is without a beat.
    """
    period = period or clip.length
    power = strength if callable(strength) else (lambda t: strength)
    base = base or (lambda t: (0.0, 0.0))
    middle = (up + down) / 2
    shoulder = swing(down - middle, up - middle, period, down=share)

    def late(k):
        """How much further up a joint still is than the one before it, because it follows later."""
        return lambda t: shoulder(t - lag * period * k) - shoulder(t - lag * period * (k - 1))

    def rising(t):
        u = (t / period) % 1.0
        return math.sin(math.pi * (u - share) / (1 - share)) ** 2 if u > share else 0.0
    pose(clip, wings,
         fold=lambda t: base(t)[0] + fold * rising(t) * power(t) * (1 - base(t)[0]),
         lift=lambda t: base(t)[1] + (middle + shoulder(t)) * power(t),
         sweep=lambda t: 7 * shoulder(t - period * 0.2) / max(1.0, up - middle) * power(t),
         twist=lambda t: -9 * shoulder(t - period * 0.25) / max(1.0, up - middle) * power(t),
         bend=lambda t: tuple(v * power(t) for v in (late(1)(t) * 0.75, late(2)(t) * 0.8, late(3)(t) * 0.9)))
    if body is not None:
        clip.add(body, move=lambda t: (0, -heave * shoulder(t - period * 0.06) / max(1.0, up - middle) * power(t), 0),
                 rotate=lambda t: (1.6 * shoulder(t - period * 0.2) / max(1.0, up - middle) * power(t), 0, 0))
    return clip


def fold(clip, wings, amount=1.0, lift=0.0):
    """Fold wings against the body. amount: 1 is folded, 0 spread; a number or a function of the time."""
    return pose(clip, wings, fold=amount, lift=lift)
