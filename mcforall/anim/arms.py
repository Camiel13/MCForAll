"""Arms of rig.arm: a hand that goes to a point, what it holds, and arms that swing while walking."""
import math

import numpy as np

from ..errors import McfaError
from ..model.pose import rotation_matrix
from .clip import EASE, _sampled
from .motion import swing as _between
from .solve import about, euler, nearest, triangle

REST_POLE = (0.0, -0.5, 1.0)     # where the elbow of a straight arm points: back when it hangs, down and back when it is held out


def swing(clip, arms, degrees: float = 26.0, elbow: float = 16.0, period: "float | None" = None, out: float = 3.0):
    """Let arms swing from the shoulder while walking, each against the leg on its own side (as gait.walk moves two legs).

    degrees: how far forward and back. elbow: how much it bends on its way forward. period: seconds for both steps
    (default: the whole clip). out: degrees away from the body. Example: arms.swing(walk, [arm, arm.mirrored()])
    """
    period = period or clip.length
    for a in arms:
        side = 1 if a.joints[0][0] > 0 else -1
        move = _between(-degrees, degrees, period, 0.96 + (0.0 if side > 0 else 0.5))
        later = _between(-1.0, 1.0, period, 0.88 + (0.0 if side > 0 else 0.5))
        clip.add(a.bones[0], rotate=lambda t, m=move, s=side: (m(t), 0.0, -out * s))
        clip.add(a.bones[1], rotate=lambda t, m=later: (-elbow * (0.6 - 0.4 * m(t)), 0.0, 0.0))
    return clip


def reach(clip, arm, to, on=None, amount=1.0, ease: str = "smooth", swivel: float = 0.0):
    """Bring the wrist of an arm to a point or along a path; shoulder and elbow follow. Call it after the movement of the body.

    to: (x, y, z) in pixels where the model stands, {seconds: (x, y, z)}, or a function seconds -> (x, y, z).
    on: a bone that the point belongs to, such as the grip of a sword or the head; then `to` is a place on it at rest.
    amount: 0 leaves the arm to the rest of the clip and 1 is there; a number or a function of the time, such as
    motion.bump(.2, .5, 1). swivel: degrees that the elbow turns outward. The hand keeps its angle to the forearm; turn it
    with clip.add(arm.hand, ...). `mcfa check` tells when a point is out of reach.
    Example: arms.reach(wave, arm, {0: (7, 20, -8), .5: (9, 30, -6), 1: (7, 20, -8)})
    """
    where = f"clip {clip.name!r}, reach of {arm.name!r}"
    if not hasattr(arm, "joints") or len(arm.joints) != 3:
        raise McfaError(where, "this is not an arm with a shoulder, an elbow and a wrist", "use what rig.arm returned; a leg moves with gait")
    path, share = _path(where, to, ease), amount if callable(amount) else (lambda t: amount)
    carrier = getattr(on, "name", on)
    if carrier is not None and clip.model.find(carrier) is None:
        raise McfaError(where, f"there is no bone {carrier!r}", "give a bone of this model, or leave `on` out")
    return clip.solve(_reach(arm, path, carrier, share, swivel))


def hold(clip, what, way=None, points=(0, 1, 0), amount=1.0, ease: str = "smooth"):
    """Keep what a hand holds pointing one way while the arm moves: a staff upright, a sword at the enemy, a lantern that hangs, a cup that does not spill.
    Call it after arms.reach and other movement.

    what: the bone of the thing, with its pivot in the hand, or an arm for its hand. way: the direction (x, y, z) that it has to point in where the model stands, {seconds: (x, y, z)} or a
    function; the front is (0, 0, -1). Default: as it is at rest. points: which direction of the thing that is, as you built it: up for a staff that stands, (0, 0, -1) for a sword
    that lies forward. amount: 0 to 1, a number or a function of the time, as in arms.reach.
    Example: arms.reach(cast, arm, (5, 24, -9), amount=up); arms.hold(cast, staff, way=(0, 1, -0.4), amount=up)
    """
    bone = what.hand if hasattr(what, "joints") and hasattr(what, "hand") else what
    where = f"clip {clip.name!r}, hold of {getattr(bone, 'name', bone)!r}"
    if not hasattr(bone, "pivot"):
        raise McfaError(where, "this is not a bone or an arm", "give the bone of what the hand holds, or what rig.arm returned")
    bone.touches(*[p for p in (bone.parent, getattr(bone.parent, "parent", None)) if p])           # it turns in the hand, against the arm
    path = None if way is None else _path(where, way, ease)
    if not any(points) or path and not any(path(0.0)):
        raise McfaError(where, "(0, 0, 0) is not a direction", "use for example (0, 1, 0) for up and (0, 0, -1) for forward")
    return clip.solve(_hold(bone, path, np.array(points, float) / np.linalg.norm(points), amount if callable(amount) else (lambda t: amount)))


def _hold(bone, path, points, share):
    def solver(scene):
        def turn(matrix):
            return matrix[:3, :3] / np.linalg.norm(matrix[:3, :3], axis=0)
        parent, rest = scene.bones[bone.name].parent, np.array(scene.bones[bone.name].rotation, float)
        still, last, out, over = turn(scene.rest(bone.name)), None, [], np.zeros(3)
        for t, mats, now in zip(scene.times, scene.matrices, scene.angles(bone.name)):
            w, was, stands = min(1.0, max(0.0, float(share(t)))), rest + now, still
            if path:
                way = np.array(path(t), float)
                stands = _arc(still @ points, way / max(1e-9, np.linalg.norm(way))) @ still
            wanted = turn(mats[parent]).T @ stands
            if w < 1:                                  # part of the way there, and past half a turn it goes on in the same direction
                free = rotation_matrix(*was)
                over = _along(free.T @ wanted, over)
                far = float(np.linalg.norm(over))
                wanted = free @ about(over / far, far * w) if far > 1e-6 else free
            last = nearest(euler(wanted), was if last is None else last)
            out.append(tuple(last - was))
        return {(bone.name, "rotation"): out}
    return solver


def _path(where: str, to, ease: str):
    """A function of the time, from a point, keys or a function."""
    if callable(to):
        return to
    if not isinstance(to, dict):
        return lambda t: to
    if ease not in EASE:
        raise McfaError(where, f"unknown easing {ease!r}", f"use {', '.join(EASE)}")
    keys = _sampled(sorted((float(t), tuple(float(x) for x in v)) for t, v in to.items()), EASE[ease])
    when, what = [t for t, _ in keys], np.array([v for _, v in keys])
    return lambda t: [float(np.interp(t, when, what[:, k])) for k in range(3)]


def _arc(a, b) -> np.ndarray:
    """The shortest turn that brings direction a to b."""
    v, c = np.cross(a, b), float(a @ b)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / max(1 + c, 1e-6)


def _reach(arm, path, carrier, share, swivel):
    shoulder, elbow, wrist = (np.array(j, float) for j in arm.joints)
    a, b = float(np.linalg.norm(elbow - shoulder)), float(np.linalg.norm(wrist - elbow))
    straight = (wrist - shoulder) / np.linalg.norm(wrist - shoulder)
    bow = (elbow - shoulder) - ((elbow - shoulder) @ straight) * straight
    side = 1.0 if shoulder[0] >= 0 else -1.0
    pole = bow if np.linalg.norm(bow) > 0.02 * a else np.array(REST_POLE)
    # Every direction is reached by the shortest turn from a place in front of the body. The elbow is then where people have it, and
    # the one direction in which it would jump lies behind the back
    front = np.array([0.0, -0.45, -0.9])
    front /= np.linalg.norm(front)
    to_front = _arc(straight, front)
    names = [bone.name for bone in arm.bones[:2]]
    bow0 = _elbow_out(straight, pole)

    def whole(upper, lower, along, bow):
        """The frame of both bones, with the elbow in the same plane."""
        normal = np.cross(along, bow)
        return [np.column_stack([d, np.cross(normal, d), normal]) for d in (upper, lower)]
    rest = whole((elbow - shoulder) / a, (wrist - elbow) / b, straight, bow0)

    def solver(scene):
        parent = scene.bones[names[0]].parent
        out, last, missed = {(n, "rotation"): [] for n in names}, None, []
        now = [scene.angles(n) for n in names]
        for k, (t, mats) in enumerate(zip(scene.times, scene.matrices)):
            w = min(1.0, max(0.0, float(share(t))))
            goal = np.append(np.array(path(t), float), 1.0)
            goal = mats[carrier] @ goal if carrier else goal
            away = np.linalg.solve(mats[parent] if parent else np.eye(4), goal)[:3] - shoulder
            far = max(float(np.linalg.norm(away)), 1e-6)
            along = away / far
            bent, past = triangle(a, b, far)
            turn = _arc(front, along) @ to_front
            bow = turn @ bow0
            if swivel:
                bow = about(along, swivel * side) @ bow
            upper = math.cos(past) * along + math.sin(past) * bow
            lower = math.cos(bent - past) * along - math.sin(bent - past) * bow
            tip = a * upper + b * lower
            missed.append(float(np.linalg.norm(away - tip)) * w)
            first, second = (now_there @ before.T for now_there, before in zip(whole(upper, lower, along, bow), rest))
            turns = [first, first.T @ second]
            was = [np.array(now[j][k]) for j in (0, 1)]
            if w < 1:                                  # part of the way from what the clip does by itself
                turns = [_blend(rotation_matrix(*was[j]), turns[j], w) for j in (0, 1)]
            last = [nearest(euler(r), last[j] if last else was[j]) for j, r in enumerate(turns)]
            for j, name in enumerate(names):
                out[name, "rotation"].append(tuple(last[j] - was[j]))
        hand = arm.bones[-1].name
        scene.missed[hand] = missed
        return out
    return solver


def _elbow_out(straight, pole) -> np.ndarray:
    v = pole - (pole @ straight) * straight
    return v / np.linalg.norm(v)


def _blend(a, b, w: float) -> np.ndarray:
    """Turn part of the way from a to b, along the shortest way."""
    v = _along(a.T @ b, np.zeros(3))
    size = float(np.linalg.norm(v))
    return a if size < 1e-6 else a @ about(v / size, size * w)


def _along(r, last) -> np.ndarray:
    """A turn as its axis times its degrees. Every turn can be made in two ways: the one that is nearest to `last`, so (0, 0, 0) gives the shortest."""
    v = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    size = float(np.linalg.norm(v))
    if size < 1e-9:
        return np.zeros(3) if np.trace(r) > 0 else np.array(last, float)
    angle = math.degrees(math.acos(max(-1.0, min(1.0, (float(np.trace(r)) - 1) / 2))))
    return min((v / size * angle, v / size * (angle - 360)), key=lambda one: float(np.linalg.norm(one - last)))
