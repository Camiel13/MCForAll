"""Shapes and details made of ordinary boxes: rounded bodies, eyes, mouths, claws, spines and trim, placed on what is already there.

Everything scales with the detail level, and small parts are left out on `lite`. Bones, and so clips, are the same on every level.
Bedrock players get the same boxes.
"""
import math
from dataclasses import dataclass, replace

import numpy as np

from ..anim.motion import flow
from ..errors import McfaError
from . import ir, mat
from .bake import MIRROR
from .builder import Bone, Box, along, flip, rounded, settle, vec
from .pose import euler, rotation_matrix
from .rig import Chain, Limb
from .solid import Solids

# The small distances, in pixels, for everything here: no two faces may ever lie in one plane
SINK = 0.3          # how far a part goes into what it sits on
STEP = 0.06         # between two sides that would else be equally far out
PROUD = 0.25        # how far trim, sockets and lids stick out
SMALL = 1.6         # a part whose second largest side is below this is left out on lite

SIDES = {"front": (0, 0, -1), "back": (0, 0, 1), "left": (1, 0, 0), "right": (-1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0)}
LEFT, UP, FRONT = np.array([1.0, 0, 0]), np.array([0.0, 1, 0]), np.array([0.0, 0, -1])


def round(bone, size, material, center=None, rotation=None, axis: "str | None" = None, cut: "float | None" = None) -> Bone:       # noqa: A001
    """Add a block with rounded edges, made of two or three boxes: a skull, a belly, a cushion, a boiler.

    size: (x, y, z) in pixels, or one number. center: default the pivot of the bone. axis: "x", "y" or "z" rounds only the edges along that
    axis, like a barrel. cut: pixels off every edge (default: a sixth of the smallest side, a quarter with an axis). One box on `lite`.
    Example: shape.round(head, (8, 7, 9), SKIN, center=(0, 20, -6))
    """
    return rounded(bone, size, material, center, rotation, axis, cut)


def loft(part, sections, material, round: "float | None" = None, steps: "int | None" = None, bend: float = 30.0):       # noqa: A002
    """Build a body, a limb, a snout or a bottle through its cross-sections; the sizes in between follow a smooth line.

    part: a bone, or what rig.chain returned: then every bone gets its own piece, with room for joints that bend. sections:
    [((x, y, z), width, height), ...] from one end to the other, in pixels; the point is the middle of that section. round:
    how much of the edges along it is taken off, 0 (square) to 0.4 (default 0.18). steps: boxes from one section to the next
    (default: more where the size changes quickly, and on higher detail). Example, a body with a deep chest:
    shape.loft(body, [((0, 20, -14), 8, 8), ((0, 20, -8), 13, 14), ((0, 21, 4), 10, 10), ((0, 21, 14), 6, 6)], SKIN)
    """
    bones = part.bones if isinstance(part, Chain) else part.bones[:-1] if isinstance(part, Limb) else [part]
    where = f"loft on bone {bones[0].name!r}"
    try:
        rows = [(*vec(p, where), float(w), float(h)) for p, w, h in sections]
    except (TypeError, ValueError):
        raise McfaError(where, "a section is not (point, width, height)", "write it as ((0, 20, -8), 13, 14)") from None
    if len(rows) < 2 or any(min(r[3:]) <= 0 for r in rows):
        raise McfaError(where, "it has fewer than two sections, or one without a size", "give at least a start and an end, with sizes above 0")
    if any(math.dist(a[:3], b[:3]) < 0.05 for a, b in zip(rows, rows[1:])):
        raise McfaError(where, "two sections are at the same point", "move one along, 0.5 pixels is enough for a sharp step")
    detail = bones[0].model.detail
    off, coarse, most = 0.18 if round is None else round, detail.pick(8.0, 2.4, 1.7), detail.pick(1, 4, 5)
    run = [0.0]
    for a, b in zip(rows, rows[1:]):
        run.append(run[-1] + max(math.dist(a[:3], b[:3]), 1e-3))
    line = flow(list(zip(run, rows)))
    cuts = {run[-1]}
    for i, (a, b) in enumerate(zip(rows, rows[1:])):
        change = max(abs(p - q) for p, q in zip(a[3:], b[3:])) + 0.25 * math.dist(a[:3], b[:3]) / detail.pick(4, 2, 1)
        n = steps or min(most, max(1, math.ceil(change / coarse)))
        cuts |= {run[i] + (run[i + 1] - run[i]) * k / n for k in range(n)}
    joints = [0.0]
    if len(bones) > 1:                                 # cut at the joints, so that every box turns with one bone
        fine = np.linspace(0, run[-1], 400)
        path = np.array([line(s)[:3] for s in fine])
        joints = [0.0] + [float(fine[np.linalg.norm(path - b.pivot, axis=1).argmin()]) for b in bones[1:]]
        least = run[-1] / len(bones) / 4
        cuts = {c for c in cuts if all(abs(c - j) > least for j in joints[1:])} | set(joints)
    cuts, begin = sorted(cuts), [len(b.cubes) for b in bones]
    axis = "xyz"[int(np.abs(np.subtract(rows[-1][:3], rows[0][:3])).argmax())]
    ends = [np.array(line(s)[:3]) for s in cuts]
    ways = [(b - a) / max(np.linalg.norm(b - a), 1e-6) for a, b in zip(ends, ends[1:])]
    for k, (s, e) in enumerate(zip(cuts, cuts[1:])):
        *_, w, h = line((s + e) / 2)
        here = max(i for i, j in enumerate(joints) if j <= s + 1e-6)

        def more(other, at):
            """Overlap with the next piece: enough for the corner between them, and for a joint to bend."""
            if not 0 <= other < len(ways):
                return 0.0
            turn = math.degrees(math.acos(max(-1.0, min(1.0, float(ways[k] @ ways[other])))))
            turn += bend if any(abs(at - j) < 1e-6 for j in joints[1:]) else 0.0
            return max(w, h) / 2 * math.tan(math.radians(min(90.0, turn)) / 2)
        size, center, turn = along(ends[k], ends[k + 1], (w, h), axis, (more(k - 1, s), more(k + 1, e)))
        rounded(bones[here], size, material, center, turn, axis, off * min(w, h))
    for b, first in zip(bones, begin):
        b.lofts.append(slice(first, len(b.cubes)))
        for box in b.cubes[first:]:
            box.soft, box.way = box.soft or len(cuts) > 2, axis
    return part


@dataclass
class Spot:
    """A place on the outside of a bone, from shape.spot. normal: the direction away from the surface there. way: the direction of a row there, when it has one of its own."""
    bone: Bone
    point: tuple
    normal: tuple
    way: "tuple | None" = None

    def out(self, distance: float) -> tuple:
        """The point this many pixels above the surface; negative is below it. distance: pixels away from the surface."""
        return tuple(p + n * distance for p, n in zip(self.point, self.normal))


def spot(bone, side: str, u: float = 0.0, v: float = 0.0, at=None) -> Spot:
    """Find a place on the outside of the boxes that a bone has now, with its slope, so that nothing floats or sinks away.

    side: "front", "back", "left", "right", "up" or "down", seen from the model itself (left is +X). u, v: where on that side, from -1
    to 1: u runs to its left ("left" and "right": to the front), v runs up ("up" and "down": to the front). Small boxes, such as
    ears and horns, do not count for how large the side is. at: a point in pixels instead of u and v; the place on that side straight
    next to it. Example: shape.spot(head, "front", 0, -0.5)
    """
    where = f"spot on bone {bone.name!r}"
    look = _Side(bone, side, where)
    wanted = np.array(vec(at, where)) @ look.axes if at is not None else look.middle + look.half * (u, v)
    # Straight at it from outside. A place next to everything slides towards the middle until it hits something
    depth, normal, _ = look.hits(wanted + (look.middle - wanted) * np.linspace(0, 1, 41)[:, None])
    if not np.isfinite(depth).any():
        raise McfaError(where, f"there is nothing on the {side} side", "choose another side, or give a point with at=(x, y, z)")
    k = int(np.isfinite(depth).argmax())
    return look.spot(wanted + (look.middle - wanted) * k / 40, depth[k], normal[k])


class _Side:
    """What a bone looks like from one side. Places are (to its left or front, up or to the front), in pixels."""

    def __init__(self, bone, side: str, where: str):
        if side not in SIDES:
            raise McfaError(where, f"unknown side {side!r}", f"use {', '.join(SIDES)}")
        self.bone, solids = bone, Solids([bone])
        thick = solids.half.min(1) > 0.03 if len(solids.half) else np.zeros(0, bool)
        if not thick.any():
            raise McfaError(where, "the bone has no boxes yet", "first add its boxes, and then what goes on them")
        self.out = np.array(SIDES[side], float)
        self.axes = np.column_stack((FRONT, UP) if side in ("left", "right") else (LEFT, FRONT) if side in ("up", "down") else (LEFT, UP))
        volume = solids.half.prod(1)
        for k in bone.lofts:
            volume[k] = volume[k].sum()
        self.center, self.turn, self.box = solids.center[thick], solids.turn[thick], solids.half[thick]
        self.far = float((solids.corners()[thick] @ self.out).max()) + 1
        self.large = (volume >= volume.max() / 10)[thick]
        large = solids.corners()[volume >= volume.max() / 10].reshape(-1, 3) @ self.axes
        self.middle, self.half = (large.min(0) + large.max(0)) / 2, (large.max(0) - large.min(0)) / 2

    def spot(self, place, depth, normal) -> Spot:
        return Spot(self.bone, tuple(float(x) for x in self.axes @ place + self.out * (self.far - depth)), tuple(float(x) for x in normal))

    def hits(self, places):
        """How far away the first box is behind every place, seen straight from outside, the direction of the face there, and which box. inf: nothing."""
        way = -self.out
        o = np.einsum("nj,kji->nki", np.asarray(places) @ self.axes.T + self.out * self.far, self.turn) - np.einsum("kj,kji->ki", self.center, self.turn)
        d = np.einsum("j,kji->ki", way, self.turn)
        with np.errstate(divide="ignore", invalid="ignore"):
            near, far = (-self.box - o * np.sign(d)) / np.abs(d), (self.box - o * np.sign(d)) / np.abs(d)
        flat, inside = np.abs(d) < 1e-9, np.abs(o) <= self.box
        near, far = np.where(flat, np.where(inside, -np.inf, np.inf), near), np.where(flat, np.where(inside, np.inf, -np.inf), far)
        enter, leave = near.max(2), far.min(2)
        enter = np.where((enter <= leave) & (enter > 0), enter, np.inf)
        k, n = enter.argmin(1), np.arange(len(enter))
        axis = near[n, k].argmax(1)
        return enter[n, k], -np.sign(d[k, axis])[:, None] * self.turn[k, :, axis], k


def _even(bone, side: str, place: Spot, size) -> Spot:
    """The nearest place where something this large lies flat and looks to that side: an eye next to a snout, and not half on top of it."""
    look, (w, h) = _Side(bone, side, "eyes"), size
    wanted = np.array(place.point) @ look.axes
    step = np.arange(-10, 11) * 0.35
    shift = np.array([(x, y) for x in step for y in step if side != "front" or wanted[0] + x > w / 2 + 0.2 or x == 0])
    corners = np.array([(0, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]) * (w * 0.45, h * 0.45)
    depth, normal, _ = look.hits((wanted + shift[:, None] + corners[None]).reshape(-1, 2))
    depth, normal = depth.reshape(-1, 5), normal.reshape(-1, 5, 3)
    hole = ~np.isfinite(depth)
    rough = np.ptp(np.where(hole, np.nanmin(np.where(hole, np.nan, depth), initial=look.far, axis=1)[:, None], depth), axis=1)
    slope = np.degrees(np.arccos(np.clip(normal[:, 0] @ look.out, -1, 1)))
    cost = np.linalg.norm(shift, axis=1) + 1.5 * np.maximum(rough - 0.4, 0) + 0.15 * np.maximum(slope - 28, 0) + 2 * hole.sum(1) + 99 * hole[:, 0]
    k = int(np.round(cost, 6).argmin())
    return look.spot(wanted + shift[k], depth[k, 0], normal[k, 0])


def spots(bone, side: str, start, end, count: int) -> list:
    """`count` places in a row over a side of a bone, from start (u, v) to end (u, v). See shape.spot; for use with shape.row.
    Example: shape.spots(body, "up", (0, 0.9), (0, -0.9), 7) runs over the back from the neck to the tail."""
    _above_zero(f"spots on bone {bone.name!r}", count=count)
    return [spot(bone, side, *(a + (b - a) * k / max(1, count - 1) for a, b in zip(start, end))) for k in range(count)]


def scatter(bone, count: int, sides=("up", "left", "right", "front", "back"), apart: "float | None" = None, upright: bool = False, seed: int = 0) -> list:
    """`count` places strewn over a bone, as if they grew there, for use with shape.row: warts, mushrooms, crystals, barnacles, tufts, rivets of a wreck, flowers.

    sides: one side or a list, see shape.spot; larger sides get more. apart: pixels between two places at least (default: what divides them well; when they do not fit, they stand
    closer). upright: all the same way up, with the third size along the height, such as shelves of fungus or windows; else each is turned differently. seed: another number, another arrangement. Small parts, such as eyes and horns, stay free. A list of sizes in shape.row then gives every one a size of its own.
    Example: `shape.row(body, shape.scatter(body, 12, "up"), [(1, 1.5, 1), (3, 5, 3)], CRYSTAL, tip=True)`
    """
    where = f"scatter on bone {bone.name!r}"
    _above_zero(where, count=count)
    random, found = np.random.default_rng(seed), []
    looks = [_Side(bone, side, where) for side in ([sides] if isinstance(sides, str) else sides)]
    areas = np.array([4 * look.half.prod() for look in looks])
    for look, area in zip(looks, areas):
        places = look.middle + look.half * (random.random((max(8, int(60 * count * area / max(1e-6, areas.sum()))), 2)) * 1.76 - 0.88)
        depth, normal, box = look.hits(places)
        for k in np.flatnonzero(np.isfinite(depth) & (normal @ look.out > 0.6) & look.large[box]):
            found.append(look.spot(places[k], depth[k], normal[k]))
    if not found:
        raise McfaError(where, "there is no room on these sides", "choose other sides, or call it before the parts that cover them")
    found = [found[k] for k in random.permutation(len(found))]
    points = np.array([p.point for p in found])
    apart, taken = apart or 0.75 * math.sqrt(areas.sum() / count), []
    while len(taken) < min(count, len(found)):
        for k in range(len(found)):
            if len(taken) < count and k not in taken and (not taken or np.linalg.norm(points[taken] - points[k], axis=1).min() >= apart):
                taken.append(k)
        apart *= 0.8
    return [replace(found[k], way=(0.0, 1.0, 0.0)) if upright else found[k] for k in taken]


def row(bone, places, size, material, lean=0.0, sink: float = SINK, out=(0, 1, 0), count: "int | None" = None, tip=None) -> Bone:
    """Copies along a line or over spots, with a size and a slope that change: spines, teeth, rivets, buttons, planks.

    places: spots (shape.spots), points, or two points together with count. A copy stands on its place, and grows from there along `out`:
    the direction away from the surface, for points; spots know it themselves. size: (across the row, away from the surface, along the row)
    in pixels, one number for a cube, or a list of sizes that it runs through from the first copy to the last. lean: degrees that a copy leans
    to the end of the row; a number or a list. sink: pixels that it goes into the surface. tip: a material for a second,
    thinner box on top, which makes a point of it; True uses the same material. Small copies are left out on `lite`.
    Example: shape.row(body, shape.spots(body, "up", (0, .9), (0, -.9), 7), [(1.5, 3, 2), (2, 5, 3), (1, 2, 2)], HORN, lean=25, tip=True)
    """
    where = f"row on bone {bone.name!r}"
    places = list(places)
    if count is not None and len(places) == 2 and not isinstance(places[0], Spot):
        a, b = (np.array(vec(p, where)) for p in places)
        places = [tuple(a + (b - a) * k / max(1, count - 1)) for k in range(count)]
    if not places:
        raise McfaError(where, "it has no places", "give spots, points, or two points and count=5")
    points = np.array([p.point if isinstance(p, Spot) else vec(p, where) for p in places], float)
    size = (size,) * 3 if isinstance(size, (int, float)) else size
    sizes = [size] if len(size) == 3 and all(isinstance(s, (int, float)) for s in size) else list(size)
    sizes = np.array([vec((s,) * 3 if isinstance(s, (int, float)) else s, where + " size") for s in sizes])
    leans = [float(lean)] if isinstance(lean, (int, float)) else [float(v) for v in lean]
    n = len(places)

    def between(values, k):
        """The value for copy k of a list that runs from the first copy to the last."""
        u = k / max(1, n - 1) * (len(values) - 1)
        i = min(int(u), max(0, len(values) - 2))
        return values[i] + (values[min(i + 1, len(values) - 1)] - values[i]) * (u - i)
    for k, place in enumerate(places):
        across, tall, long = between(sizes, k)
        if _small(bone, (across, tall, long)):
            continue
        way = np.array(place.way) if getattr(place, "way", None) else points[min(k + 1, n - 1)] - points[max(k - 1, 0)]
        normal = np.array(place.normal if isinstance(place, Spot) else out, float)
        frame = _frame(normal / np.linalg.norm(normal), way if np.linalg.norm(way) > 1e-6 else -FRONT)
        frame = frame @ rotation_matrix(-between(leans, k), 0, 0)      # local Y is away from the surface and local Z along the row
        # A copy that leans lifts one edge: that much deeper, and it stays closed underneath
        deep = sink + long / 2 * abs(math.sin(math.radians(between(leans, k))))
        parts = [(1.0, 0.0, 1.0, material)]
        if tip is not None and bone.model.detail != ir.Detail.LITE and tall > 1.2:
            parts = [(1.0, 0.0, 0.55, material), (0.55, 0.5, 1.0, material if tip is True else tip)]
        whole = tall + deep
        for thin, low, high, what in parts:
            center = points[k] + frame @ np.array([0, -deep + whole * (low + high) / 2, 0])
            _put(bone, (across * thin, whole * (high - low), long * thin), what, center, frame)
    return bone


@dataclass
class Eyes:
    """What shape.eyes made. lids: the bone per eye that closes it, left and right. shut: the shift in pixels that closes the left one;
    for the right one x is the other way."""
    lids: list
    shut: tuple


def eyes(head, size, eye, skin, side: "str | None" = None, u: float = 0.5, v: float = 0.2, at=None, socket=None, brow: float = 0.0, lids: bool = True,
         name: str = "eye") -> Eyes:
    """Two eyes on a head: a socket, the eye itself, a brow, and lids that can blink. The other side is a mirror image.

    size: (width, height) of an eye in pixels. eye: its material, such as mat.eye("#ffb020"). skin: material of the lids and the brow.
    side: "front" for people and owls, "left" for animals that look to both sides. u, v: where the left eye is, as in shape.spot; it
    goes to the nearest place where it lies flat, such as beside a snout. at: a point where it has to be; without a side it looks out of the head there
    (default: the front). socket: a dark material around
    the eye. brow: degrees that a brow slopes down to the nose; it looks angry from 15 on, and 0 leaves it out. lids: make the bones
    `left_eye_lid` and `right_eye_lid`; they lie behind the eyes and come out in front of them with life.blink(clip, eyes), or with
    clip.move(eyes.lids[0], {0: (0, 0, 0), 0.05: eyes.shut, ...}). `lite` leaves out the socket and the brow.
    Example: shape.eyes(head, (2.5, 2), mat.eye(), SKIN, side="left", u=0.4, v=0.3, brow=20)
    """
    try:
        wide, high = (float(x) for x in ((size, size) if isinstance(size, (int, float)) else size))
    except (TypeError, ValueError):
        raise McfaError(f"eyes on bone {head.name!r}", f"size is {size!r}", "write it as (width, height) of one eye; its place is u and v, or at=(x, y, z)") from None
    _above_zero(f"eyes on bone {head.name!r}", width=wide, height=high)
    if side is None and at is not None:
        where = vec(at, f"eyes on bone {head.name!r}")
        side = min(("front", "left", "up"), key=lambda s: int(100 * math.dist(spot(head, s, at=where).point, where)))
    side = side or "front"
    place = spot(head, side, u, v, at)
    if at is None:
        place = _even(head, side, place, (wide, high))
    if place.point[0] <= 0.01:
        raise McfaError(f"eyes on bone {head.name!r}", "the left eye is not on the left side", "use u above 0 for the front, or side=\"left\"")
    normal = np.array(place.normal)
    frame = _look(normal)                              # local -Z looks out of the head, local Y is up along its surface
    point, begin = np.array(place.point), len(head.cubes)
    detail = head.model.detail

    def put(bone, w, h, thick, dx, dy, proud, material, turn=0.0):
        """A plate on the head: its outer side is `proud` pixels above the surface."""
        f = frame @ rotation_matrix(0, 0, turn)
        _put(bone, (w, h, thick), material, point + frame @ np.array([dx, dy, thick / 2 - proud]), f)
    if socket is not None and detail != ir.Detail.LITE:
        put(head, wide + 0.8, high + 0.8, 0.6, 0, 0, STEP, socket)
    put(head, wide, high, 0.8, 0, 0, 2 * STEP, {"north": eye, **{f: socket or skin for f in ("east", "west", "up", "down")}})
    if brow and detail != ir.Detail.LITE:
        put(head, wide + 1.2, max(0.8, high * 0.35), 1.4, 0, high / 2 + 0.35, 0.8, skin, -brow)           # local -X points to the nose, on the front and on a side
    _both(head, begin)
    made = Eyes([], tuple(float(v) for v in normal * 0.7))
    if lids:
        lid = head.bone(f"left_{name}_lid", tuple(point))
        put(lid, wide + 0.3, high + 0.2, 0.5, 0, 0, 4 * STEP - 0.7, skin)
        made.lids = [lid, head.model.mirror(lid)]
    return made


@dataclass
class Mouth:
    """What shape.mouth made. jaw: the bone that opens; turn it with +X in clips, 20 to 40 degrees is wide open."""
    jaw: Bone


def mouth(head, hinge, width: float, length: float, skin, height: float = 2.0, inside=None, teeth=None, count: int = 4, bite: "float | None" = None,
          name: str = "jaw") -> Mouth:
    """A lower jaw on its own bone under the snout of a head, with the inside of the mouth and teeth that show when it opens.

    hinge: the point (x, y, z) in the middle where the jaw turns; the bottom of the snout is at that height. width, length,
    height: of the jaw in pixels; it runs forward from the hinge. Keep it a little narrower than the snout. inside: material of the
    mouth (default dark red). teeth: material, or None for a mouth without teeth; count: per side, bite: how long they are (default 1.4, and less than the
    height of the jaw, so that they do not stick out below it).
    `lite` leaves out the teeth. Returns a Mouth with `.jaw`. Example: m = shape.mouth(head, (0, 18, -8), 5, 9, SKIN, teeth=mat.horn())
    """
    x, y, z = hinge = vec(hinge, f"mouth on bone {head.name!r} hinge")
    _above_zero(f"mouth on bone {head.name!r}", width=width, length=length, height=height)
    inside, bite = inside or mat.color("#5c1a1c", shade=0.3), min(1.4, height * 0.75) if bite is None else bite
    jaw = head.bone(name, hinge)
    front = z - length
    settle(jaw, (width, height, length + 1), skin, (x, y - STEP - height / 2, z - length / 2 + 0.5))
    if head.model.detail == ir.Detail.LITE:
        return Mouth(jaw)
    # Both plates look into the mouth: one on the jaw, one under the snout, with a slit in between that closes behind the lips
    lip = max(0.4, width * 0.12)
    settle(jaw, (width - 2 * lip, 0.5, length - 2 * lip), inside, (x, y - 0.2, z - length / 2 + lip))
    settle(head, (width - 2 * lip, 0.5, length - 2 * lip), inside, (x, y + 0.23, z - length / 2 + lip))
    if teeth is not None:
        thick, first, last = min(0.9, width / 5), front + 0.35 + min(0.9, width / 5) / 2, z - length * 0.35
        half = (last - first) / max(1, count - 1) / 2   # the lower ones stand between the upper ones, as in a crocodile
        for bone, edge, up, shift, long in ((head, width / 2 - thick / 2 + STEP, -1, 0, bite), (jaw, width / 2 - thick / 2 - STEP, 1, half, bite * 0.9)):
            for side in (1, -1):
                ends = [(x + side * edge, y, first + shift), (x + side * edge, y, last + shift)]
                row(bone, ends, [(thick, long, thick), (thick * 0.9, long * 0.6, thick * 0.9)], teeth, out=(0, up, 0), count=count)
    return Mouth(jaw)


def digits(bone, count: int, length: float, thickness: float, material, claw=None, side: str = "front", v: float = -1.0, spread: float = 24.0,
           droop: float = 0.0, width: float = 0.8) -> Bone:
    """Toes, fingers or claws in a fan on the boxes that a foot or hand has. One without boxes gets a small one at its pivot, on the ground when it is that low.

    length, thickness: in pixels. claw: material for a claw at the end of each. side, v: where they start, as in shape.spot; the default
    is low on the front. side="down" gives fingers on a hand that hangs. spread: degrees between the outer ones. droop: degrees
    that they bend down. width: part of the side that they use. `lite` leaves out the claws.
    Example: shape.digits(leg.foot, 3, 3, 1.6, SKIN, claw=mat.claw())
    """
    _above_zero(f"digits on bone {bone.name!r}", count=count, length=length, thickness=thickness)
    if not bone.cubes:
        size = np.array([thickness * (0.9 * count + 0.4), thickness * 1.1, thickness * 1.8])
        place = np.array(bone.pivot, float)
        place[1] = size[1] / 2 + STEP if place[1] < size[1] else place[1]
        settle(bone, tuple(size), material, tuple(place), None)
    begin = [spot(bone, side, (k / max(1, count - 1) * 2 - 1) * width if count > 1 else 0.0, v) for k in range(count)]
    out = np.array(SIDES[side], float)
    turns = LEFT if side in ("front", "back", "up", "down") else FRONT
    floor = min(p.point[1] for p in begin)
    for k, place in enumerate(begin):
        fan = math.radians((k / max(1, count - 1) - 0.5) * spread) if count > 1 else 0.0
        way = out * math.cos(fan) + turns * math.sin(fan)
        way = way * math.cos(math.radians(droop)) - UP * math.sin(math.radians(droop)) if side != "down" else way
        base = np.array(place.point) - out * min(1.0, thickness / 2)
        if side != "down":
            base[1] = floor + thickness / 2 + STEP if v <= -0.9 else base[1]
        end = base + way * (length + min(1.0, thickness / 2))
        axis = "y" if side == "down" else "x" if side in ("left", "right") else "z"
        _beam(bone, base, end, thickness, material, axis)
        if claw is not None and not _small(bone, (thickness, thickness, 1.0)):
            point = end + way * thickness * 1.1 - UP * (thickness * 0.2 if side != "down" else 0)
            _beam(bone, end - way * 0.4, point, thickness * 0.62, claw, axis)
    return bone


def ring(bone, radius: float, size, material, axis: str = "x", center=None, count: "int | None" = None, spokes: int = 0, hub=None, teeth: float = 0.0) -> Bone:
    """A round ring of beams: the rim of a wheel, a gear, a portal, a hoop, a collar.

    radius: pixels from the middle to the outside. size: (width along the axis, thickness from the outside to the inside). axis: "x", "y" or "z",
    what it turns around. center: default the pivot of the bone. count: beams (default 12; 8 on `lite`, 16 on `epic`, and fewer for a small one). spokes: how
    many, with a hub in the middle; hub: their material (default the same). teeth: pixels that every other beam sticks out, for a gear.
    Example: shape.ring(wheel, 8, (2, 1.6), IRON, spokes=6, hub=WOOD); turn it with clip.rotate(wheel, lambda t: (-360 * t, 0, 0))
    """
    where = f"ring on bone {bone.name!r}"
    if count is None:
        count = min(bone.model.detail.pick(8, 12, 16), max(6, 2 * int(radius * bone.model.detail.pick(1, 1.5, 2) + 0.5))) if isinstance(radius, (int, float)) else 12
    try:
        wide, thick = (float(v) for v in ((size, size) if isinstance(size, (int, float)) else size))
    except (TypeError, ValueError):
        raise McfaError(where, f"size is {size!r}", "write it as (width along the axis, thickness)") from None
    if axis not in ("x", "y", "z") or count < 3 or not 0 < thick < radius or not wide > 0 or spokes < 0:
        raise McfaError(where, f"axis={axis!r}, count={count!r}, radius={radius!r} and size={size!r} make no ring",
                        "use x, y or z, at least 3 beams, and a thickness below the radius")
    middle, i = np.array(vec(center if center is not None else bone.pivot, where)), "xyz".index(axis)
    along_, up, side = (np.eye(3)[(i + k) % 3] for k in range(3))

    def bar(turn, low, high, broad, width, made):
        """A box from `low` to `high` pixels from the middle, in the direction of this turn."""
        away, across = up * math.cos(turn) + side * math.sin(turn), side * math.cos(turn) - up * math.sin(turn)
        frame, box = np.zeros((3, 3)), [0.0, 0.0, 0.0]
        for k, (way, long) in enumerate(((along_, width), (away, high - low), (across, broad))):
            frame[:, (i + k) % 3], box[(i + k) % 3] = way, long
        _put(bone, box, made, middle + away * (low + high) / 2, frame)
    for k in range(count):
        bar(math.tau * k / count, radius - thick, radius, 2 * radius * math.tan(math.pi / count), wide, material)
        if teeth and k % 2 == 0:
            bar(math.tau * k / count, radius - thick / 2, radius + teeth, radius * math.tan(math.pi / count) * 1.1, wide * 0.8, material)
    for k in range(spokes if spokes % 2 else spokes // 2):          # an even number goes straight through the middle
        bar(math.tau * k / spokes, 0 if spokes % 2 else thick / 2 - radius, radius - thick / 2, max(0.8, thick * 0.65), wide * 0.6, hub or material)
    if spokes:
        box = [max(2.0, radius * 0.4)] * 3
        box[i] = wide * 1.15
        rounded(bone, box, hub or material, tuple(middle), axis=axis)
    return bone


def grow(bone, start, length: float, thickness, material, way=None, forks: int = 3, split: int = 2, spread: float = 40.0, lead: float = 0.5, rise: float = 0.0,
         wild: float = 0.3, flat: "str | None" = None, both: bool = False, seed: int = 0) -> list:
    """Something that branches, out of beams: antlers, a tree, roots, coral, thorns, veins, a frozen flash of lightning. Returns its tips, as spots.

    start: a spot or a point. length: pixels along the longest way to a tip. thickness: at the start, or (start, end). material: one, or a list from the start to the tips.
    way: the direction that it begins in (default: away from the surface, or up). forks: how often it splits, 0 to 7. split: in how many, 1 to 5; 1 is a stem that winds.
    spread: degrees between two branches. lead: 0 splits evenly, such as coral; 1 is one stem with side branches that do not split, such as an antler. rise: degrees that every piece
    turns up; below 0 it sags, for roots or a willow. Every fork doubles the boxes or more, except near lead=1: `forks=mod.detail.pick(2, 3, 4)` keeps `lite` small. wild: 0 is as regular as a drawing, 1 is chaos. flat: "x", "y" or "z": it does not grow in that
    direction, such as veins on a wall. both: the mirror image as well, for a pair. seed: another number, another shape.
    What sits on the tips: `shape.row(bone, shape.grow(...), (4, 4, 4), LEAVES)`, or every third one with `[::3]`.
    Example, a pair of antlers: `shape.grow(head, shape.spot(head, "up", 0.5, 0), 14, (1.8, 0.8), HORN, way=(0.7, 1, 0.4), forks=4, lead=1, both=True)`
    """
    where = f"grow on bone {bone.name!r}"
    thick = (thickness, thickness * 0.35) if isinstance(thickness, (int, float)) else tuple(thickness)
    if len(thick) != 2:
        raise McfaError(where, f"thickness={thickness!r} is not possible", "use one number, or (at the start, at the end)")
    _above_zero(where, length=length, thickness=min(thick))
    if not (isinstance(forks, int) and 0 <= forks <= 7 and isinstance(split, int) and 1 <= split <= 5):
        raise McfaError(where, f"forks={forks!r} and split={split!r} are not possible", "use whole numbers: forks 0 to 7, split 1 to 5")
    if not (0 <= lead <= 1 and 0 <= wild <= 1) or flat not in (None, "x", "y", "z"):
        raise McfaError(where, f"lead={lead!r}, wild={wild!r}, flat={flat!r} are not possible", 'use 0 to 1 for lead and wild, and "x", "y" or "z" for flat')
    random, begin, tips = np.random.default_rng(seed), len(bone.cubes), []
    materials = list(material) if isinstance(material, (list, tuple)) and not isinstance(material[0], (int, float)) else [material]
    point = np.array(start.point if isinstance(start, Spot) else vec(start, where + " start"), float)
    way = np.array(vec(way, where + " way") if way is not None else start.normal if isinstance(start, Spot) else UP, float)
    level = np.eye(3)["xyz".index(flat)] if flat else None
    if flat:
        way = way - (way @ level) * level
    if np.linalg.norm(way) < 1e-6:
        raise McfaError(where, "it has no direction to grow in", "give way=(x, y, z)" + (f", not only along {flat}, which flat={flat!r} leaves out" if flat else ""))
    shares = 0.8 ** np.arange(forks + 1)
    pieces = length * shares / shares.sum()

    def turned(v, axis, degrees):
        """v turned around an axis."""
        a = math.radians(degrees)
        return v * math.cos(a) + np.cross(axis, v) * math.sin(a) + axis * (axis @ v) * (1 - math.cos(a))

    def piece(at, way, axis, k, left, scale):
        """One beam from here, and what grows out of its end. axis: what the branches at its end turn around; left: how often it still splits."""
        u = 1 - left / max(1, forks) if forks else 0.0
        wide, long = max(thick[1], thick[0] + (thick[1] - thick[0]) * max(u, k / max(1, forks))), pieces[k] * scale * (1 + wild * 0.5 * (random.random() - 0.5))
        end, what = at + way * long, materials[min(len(materials) - 1, int(k / (forks + 1) * len(materials)))]
        fine = left == 0 and bone.model.detail != ir.Detail.LITE and wide > 0.9 and long > 2.5
        for low, high, thin in ((0, 0.55, 1.0), (0.5, 1, 0.6)) if fine else ((0, 1, 1.0),):          # a last piece ends in a point
            size, center, turn = along(tuple(at + way * long * low), tuple(at + way * long * high), (wide * thin,) * 2, "y", (0 if low else wide * 0.35, 0))
            settle(bone, size, what, center, turn)
        if left == 0:
            tips.append(Spot(bone, tuple(float(v) for v in end), tuple(float(v) for v in way)))
            return
        sign = 1 if k % 2 else -1
        for n in range(split):
            if flat or split <= 2:                     # beside each other: evenly, or one straight on and the other to alternating sides
                tilt, around = ((n - (split - 1) / 2) + (0 if split % 2 else lead / 2)) * spread * sign, axis
            else:                                      # around the stem
                tilt, around = spread * (0.58 * (1 - lead) if n == 0 else 0.58 + 0.42 * lead), turned(axis, way, 360 * n / split)
            first = n == ((split - 1) // 2 if flat or split <= 2 else 0)
            tilt += wild * 24 * (random.random() - 0.5)
            new = turned(way, around, tilt)
            if rise and abs(new[1]) < 0.999 and not (flat == "y"):
                up = math.degrees(math.acos(np.clip(new[1], -1, 1)))
                new = turned(new, np.cross(new, UP) / np.linalg.norm(np.cross(new, UP)), min(rise, up) if rise > 0 else -min(-rise, 180 - up))
            new = new / np.linalg.norm(new)
            side = level if flat else turned(axis - (axis @ new) * new, new, 90 + wild * 90 * (random.random() - 0.5)) if split <= 2 else turned(axis - (axis @ new) * new, new, 137.5)
            rest = left - 1 if first else _rest(left, lead)
            share = 1.0 if first else (1 - 0.35 * lead) * pieces[k + 1:].sum() / pieces[k + 1:k + 2 + rest].sum()       # a side branch that splits less is as long
            piece(end, new, side / np.linalg.norm(side), k + 1, rest, scale * share)
    many = _pieces(forks, split, lead)
    if many * (2 if both else 1) > 400:
        raise McfaError(where, f"this makes {many * (2 if both else 1)} boxes", "use fewer forks, a smaller split, or a lead nearer to 1")
    way = way / np.linalg.norm(way)
    piece(point, way, level if flat else _frame(way, FRONT)[:, 2], 0, forks, 1.0)
    if both:
        _both(bone, begin)
        tips += [Spot(bone, (-t.point[0], *t.point[1:]), (-t.normal[0], *t.normal[1:])) for t in tips]
    return tips


def _rest(left: int, lead: float) -> int:
    """How often a side branch still splits."""
    return int(math.floor((left - 1) * (1 - lead) + 0.5))


def _pieces(left: int, split: int, lead: float) -> int:
    """How many beams shape.grow makes."""
    return 1 + (_pieces(left - 1, split, lead) + (split - 1) * _pieces(_rest(left, lead), split, lead) if left else 0)


def trim(bone, material, kind: str = "edges", width: float = 1.0, axis: "str | None" = None, at=(0.0, 1.0), side: str = "front", box: int = -1, proud: float = PROUD) -> Bone:
    """Edges, bands or a frame on a box: armor, chests, machines, doors.

    kind: "edges" covers all twelve edges, with a box each; "bands" lays bands around it; "frame" goes around one side. width: pixels. axis, at: for
    bands: the axis that they go around (default: along the loft, or "y"), and where along it, 0 to 1. side: for a frame: "front", "back", "left", "right", "up" or "down".
    box: which box of the bone, in the order in which they were added (default: the last one; bands go around the whole shape when that is a loft, such as a
    belt around a waist: shape.trim(body, GOLD, "bands", at=(0.6,)) after shape.loft). proud: pixels that it sticks out.
    `lite` leaves out edges and frames, and keeps bands. Example: shape.trim(lid.box((14, 5, 14), WOOD), IRON, "bands", axis="x", at=(.2, .8))
    """
    where = f"trim on bone {bone.name!r}"
    if kind not in ("edges", "bands", "frame"):
        raise McfaError(where, f"unknown kind {kind!r}", 'use "edges", "bands" or "frame"')
    if not -len(bone.cubes) <= box < len(bone.cubes):
        raise McfaError(where, f"there is no box {box}", "first add the box that it goes on")
    if axis not in (None, "x", "y", "z") or side not in SIDES:
        raise McfaError(where, f"unknown axis {axis!r} or side {side!r}", f"use x, y or z, and one of {', '.join(SIDES)}")
    if kind == "bands" and box == -1 and bone.lofts and bone.lofts[-1].stop == len(bone.cubes):
        return _bands(bone, bone.cubes[bone.lofts[-1]], material, width, "xyz".index(axis) if axis else None, at, proud)
    base = bone.cubes[box]
    size = np.array(base.size) + 2 * base.inflate
    middle = np.array(base.origin) + np.array(base.size) / 2
    turn = rotation_matrix(*base.rotation) if base.rotation else np.eye(3)
    middle = np.array(base.pivot) + turn @ (middle - base.pivot) if base.rotation else middle

    def put(shift, extent):
        settle(bone, extent, material, middle + turn @ np.array(shift, float), base.rotation)
    if kind != "bands" and bone.model.detail == ir.Detail.LITE:
        return bone
    k = "xyz".index(axis or "y")
    if kind == "bands":
        for share in at:
            extent = size + 2 * proud
            extent[k] = width
            shift = np.zeros(3)
            shift[k] = (share - 0.5) * (size[k] - width) + (2 * share - 1) * proud
            put(shift, extent)
        return bone
    if kind == "edges":
        reach = size / 2 + proud - width / 2
        for a, b, other in ((0, 1, 2), (1, 2, 0), (0, 2, 1)):      # four beams along each axis
            for p in (1, -1):
                for q in (1, -1):
                    shift, extent = np.zeros(3), np.full(3, width)
                    shift[a], shift[b] = p * reach[a], q * reach[b]
                    extent[other] = size[other] + 2 * proud - (0 if other == 2 else 2 * width - 2 * STEP)
                    put(shift, extent)
        return bone
    out = np.array(SIDES[side], float)
    k = int(np.abs(out).argmax())
    a, b = (j for j in range(3) if j != k)
    for one, two, long in ((a, b, 0.0), (b, a, 2 * width - 2 * STEP)):       # two long beams, and two in between
        for p in (1, -1):
            shift, extent = out * (size[k] / 2 + proud / 2 - 0.1), np.zeros(3)
            shift[one] = p * (size[one] / 2 - width / 2 - STEP)
            extent[one], extent[k], extent[two] = width, proud + 0.2, size[two] - 2 * STEP - long
            put(shift, extent)
    return bone


def _bands(bone, pieces, material, width: float, k: "int | None", at, proud: float) -> Bone:
    """Bands around a loft, each as round as the shape is there. k: the axis along it, or None for the way in which it is made."""
    turns = [rotation_matrix(*c.rotation) if c.rotation else np.eye(3) for c in pieces]
    middles = [np.array(c.pivot if c.rotation else (0, 0, 0)) + t @ (np.array(c.origin) + np.array(c.size) / 2 - (c.pivot if c.rotation else 0)) for c, t in zip(pieces, turns)]
    k = int(np.ptp(middles, axis=0).argmax()) if k is None else k
    reach = [abs(t[k]) @ np.array(c.size) / 2 for c, t in zip(pieces, turns)]
    low, high = min(m[k] - r for m, r in zip(middles, reach)), max(m[k] + r for m, r in zip(middles, reach))
    for share in at:
        place = low + share * (high - low - width) + width / 2
        near = min(range(len(pieces)), key=lambda i: (max(0.0, abs(middles[i][k] - place) - reach[i]), abs(middles[i][k] - place), i))
        for c, t, m in zip(pieces, turns, middles):
            if np.abs(m - middles[near]).max() < 0.05:                         # the two or three boxes that make this piece round
                extent = np.array(c.size) + 2 * proud
                extent[k] = width
                settle(bone, extent, material, m + t[:, k] * (place - m[k]) / t[k, k], c.rotation)
    return bone


def _above_zero(where: str, **sizes) -> None:
    for name, value in sizes.items():
        if not value > 0:
            raise McfaError(where, f"{name}={value!r} is not possible", "use a number above 0")


def _small(bone, size) -> bool:
    return bone.model.detail == ir.Detail.LITE and sorted(size)[1] < SMALL


def _frame(y, z) -> np.ndarray:
    """Axes with Y in this direction, and Z as near to the other one as it can be."""
    z = z - (z @ y) * y
    if np.linalg.norm(z) < 1e-6:
        z = np.cross(y, LEFT) if abs(y @ LEFT) < 0.9 else np.cross(y, UP)
    z = z / np.linalg.norm(z)
    return np.column_stack([np.cross(y, z), y, z])


def _look(normal) -> np.ndarray:
    """Axes with -Z in this direction, and Y as far up as it can be."""
    z = -np.array(normal, float)
    y = (UP if abs(z @ UP) < 0.95 else FRONT) * 1.0
    y = y - (y @ z) * z
    y = y / np.linalg.norm(y)
    return np.column_stack([np.cross(y, z), y, z])


def _put(bone, size, material, center, frame) -> None:
    turn = tuple(float(np.round(v, 3)) + 0.0 for v in euler(frame))
    settle(bone, size, material, center, turn if any(turn) else None)


def _beam(bone, start, end, thickness: float, material, axis: str) -> None:
    size, center, turn = along(start, end, (thickness, thickness), axis)
    settle(bone, size, material, center, turn)


def _both(bone, begin: int) -> None:
    """Copy the boxes added since then to the other side of the same bone, with the same texture."""
    for c in bone.cubes[begin:]:
        bone.cubes.append(Box((-c.origin[0] - c.size[0] + 0.0, *c.origin[1:]), c.size, {MIRROR[f]: m for f, m in c.faces.items()}, c.inflate,
                              flip(c.rotation, True) if c.rotation else None, flip(c.pivot) if c.pivot else None, None, c))
