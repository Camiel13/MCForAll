"""Finds feet that slide over the ground, and parts that sink into it."""
import numpy as np

from ..model import ir
from ..model.pose import Surface, on_base

TOUCH = 0.35       # pixels above the ground that count as standing on it
FOOT_SLIP = 8.0    # pixels per second, on top of the speed of the clip, before it shows
SLIP_SHARE = 0.45  # or this part of that speed: who walks fast lands and leaves fast
SINK = 2.0         # pixels that a part may go into the ground during an action
STEP = 0.05


def slips(clip: ir.Clip, surface: Surface):
    """Per foot that touches the ground during a looping clip: (bone, time of the worst slip, pixels per second, lowest point).
    Without bones marked as foot, a clip with a speed is checked as a whole: everything that comes off the ground and stands on it again. What
    always lies on it is a belly, a wheel or a tail."""
    bones = surface.model.bones
    marked = [k for k, b in enumerate(bones) if b.foot]
    feet = marked or (range(len(bones)) if clip.speed else [])
    if clip.loop != "loop" or not feet:
        return
    times = np.arange(0.0, clip.length + 1e-6, STEP)
    points = surface.path(clip, times)                                            # (time, face, corner, xyz)
    wanted = np.array([0.0, clip.speed * 16])                                     # the ground moves towards +Z
    speed = (points[1:, ..., (0, 2)] - points[:-1, ..., (0, 2)]) / np.diff(times)[:, None, None, None]
    error = np.linalg.norm(speed - wanted, axis=-1)
    down = (points[1:, ..., 1] < TOUCH) & (points[:-1, ..., 1] < TOUCH)
    error = np.where(down, error, 0.0)
    for k in feet:
        mine = surface.bone == k
        if not marked and mine.any():
            low, on = points[..., 1][:, mine].min(axis=(1, 2)), down[:, mine]
            if low.max() < TOUCH and low.min() >= -1.0:
                continue
            # A body that is squeezed grows to all sides: only where it goes as a whole counts
            whole = (speed[:, mine] * on[..., None]).sum(axis=(1, 2)) / np.maximum(1, on.sum(axis=(1, 2)))[:, None]
            error[:, mine] = np.where(on, np.linalg.norm(whole - wanted, axis=-1)[:, None, None], 0.0)
        if mine.any() and (down[:, mine].any() or points[:, mine, :, 1].min() < -1.0):
            worst = error[:, mine].max(axis=(1, 2))
            yield bones[k].name, float(times[int(worst.argmax())]), float(worst.max()), float(points[:, mine, :, 1].min())


def _above(clip: ir.Clip, does: "str | None", times) -> np.ndarray:
    """Pixels that the game has it above the ground at these moments of a landing or a takeoff, as Flight.java does it."""
    high = np.zeros(len(times))
    if does == "land" and (touch := clip.marks.get("touch")):
        at, falls = 1.8, [1.8]
        for _ in range(round(touch * 20)):
            at -= min(0.22, at * 0.2)
            falls.append(at)
        high = np.where(times < touch, np.interp(times * 20, range(len(falls)), falls), 0.0)
    elif does == "takeoff" and (lift := clip.marks.get("lift")):
        high = np.clip((times - lift) * 20, 0, None) * 0.3
    return high * 16


def sinks(clip: ir.Clip, base: "ir.Clip | None", surface: Surface, does: "str | None" = None):
    """Per bone that goes into the ground while an action plays on a base that stands on it: (bone, time, lowest point). does: "land" or "takeoff", which begins or ends in the air."""
    if clip.loop == "loop" or clip.ground or base is None or surface.points(base, 0.0)[..., 1].min() > 1.0:
        return
    shown = on_base(clip, base)
    times = np.arange(0.0, clip.length + 1e-6, STEP)
    low = surface.path(shown, times)[..., 1].min(axis=2) + _above(clip, does, times)[:, None]                  # (time, face)
    for k, bone in enumerate(surface.model.bones):
        mine = low[:, surface.bone == k]
        if mine.size and mine.min() < -SINK:
            yield bone.name, float(times[int(mine.min(axis=1).argmin())]), float(mine.min())
