"""Pieces that end thinner than they begin, with a skin of boxes that lie in their sides: what bodies, limbs, horns, claws and jaws are made of."""
import math

import numpy as np

from . import ir
from .builder import FINE, along, rounded, settle
from .geometry import NORMALS, clipped
from .pose import around, euler, rotation_matrix


def boxed(bone, size, material, center, frame) -> None:
    turn = tuple(float(np.round(v, 3)) + 0.0 for v in euler(frame))
    settle(bone, size, material, center, turn if any(turn) else None)


def bends(line, length: float, near: float) -> set:
    """Where to cut a line so that straight pieces stay this many pixels near it: many where it bends, few where it runs straight."""
    fine = np.linspace(0, length, 129)
    rows = np.array([line(s) for s in fine]) * (1, 1, 1, 0.5, 0.5)
    gone = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(rows[:, :3], axis=0), axis=1))])          # the line may run slower at its ends, which is no bend
    out, todo = {0, 128}, [(0, 128)]
    while todo:
        a, b = todo.pop()
        u = ((gone[a:b + 1] - gone[a]) / max(gone[b] - gone[a], 1e-9))[:, None]
        off = np.abs(rows[a:b + 1] - rows[a] * (1 - u) - rows[b] * u)
        off = np.linalg.norm(off[:, :3], axis=1) + off[:, 3:].max(1)
        k = a + int(off.argmax())
        if off.max() <= near:
            continue
        if k not in (a, b):
            out.add(k)
            todo += [(a, k), (k, b)]
    return {float(fine[k]) for k in out}


class Slice:
    """A piece of a loft between two cross-sections, each with a size of its own: its sides run from the edge of one to the edge of the other."""

    def __init__(self, a, b, first, last, axis: str):
        self.a, self.b, self.first, self.last, self.axis = a, b, np.array(first, float), np.array(last, float), axis
        _, _, turn = along(tuple(a), tuple(b), (1, 1), axis)
        self.turn = rotation_matrix(*turn) if turn else np.eye(3)
        self.long = "xyz".index(axis)
        self.way = (self.b - self.a) / max(np.linalg.norm(self.b - self.a), 1e-9)
        self.over = {"x": (1, 2), "y": (0, 2), "z": (0, 1)}[axis]              # which axis of a box is its width, and which its height
        self.sides = [[self.turn[:, k], self.turn[:, k]] for k in self.over]                # directions of width and height at both ends

    def meet(self, other: "Slice") -> None:
        for i in (0, 1):
            both = self.sides[i][1] + other.sides[i][0]
            both = both / np.linalg.norm(both)
            self.sides[i] = [self.sides[i][0], both]
            other.sides[i] = [both, other.sides[i][1]]

    def stand(self, way, much: float) -> None:
        """Let both ends look along this way instead of along the slice itself. much: 0 to 1."""
        straight = Slice(self.a, self.a + way, self.first, self.first, self.axis).turn
        for i, k in enumerate(self.over):
            for end in (0, 1):
                side = self.sides[i][end] * (1 - much) + straight[:, k] * much
                self.sides[i][end] = side / np.linalg.norm(side)

    def ring(self, end: int, cut: float) -> np.ndarray:
        """The corners of the cross-section at an end, in order: four, or eight when so many pixels go off its edges."""
        middle, (w, h) = (self.a, self.b)[end], (self.first, self.last)[end] / 2
        wide, high = self.sides[0][end], self.sides[1][end]
        corners = [(w, -h), (w, h), (-w, h), (-w, -h)] if not cut else \
            [(w, cut - h), (w, h - cut), (w - cut, h), (cut - w, h), (-w, h - cut), (-w, cut - h), (cut - w, -h), (w - cut, -h)]
        return np.array([middle + wide * x + high * y for x, y in corners])

    def simple(self, slack: float) -> bool:
        """Whether one box does it: it hardly tapers, and its ends stand straight."""
        return np.abs(self.first - self.last).max() / 2 <= slack and all(abs(d @ self.turn[:, k]) > 0.995 for k, side in zip(self.over, self.sides) for d in side)

    def build(self, bone, material, cuts=(0.0, 0.0), more=(0.0, 0.0)) -> None:
        """Its skin: every side is laid out with boxes that lie in it and stick out nowhere, so that the next slice goes on where this one ends.
        cuts: pixels off its edges at both ends. more: pixels that it goes on, when one box does it."""
        slack = bone.model.detail.pick(SLACK, SLACK, SLACK / 2)
        middle = (self.first + self.last) / 2
        if not max(cuts) and (self.simple(slack) or max(middle) < TINY):
            size, center, turn = along(tuple(self.a), tuple(self.b), tuple(float(v) for v in middle), self.axis, more)
            settle(bone, size, material, center, turn)
            return
        one, two = self.ring(0, cuts[0]), self.ring(1, cuts[1])
        for i in range(len(one)):
            j = (i + 1) % len(one)
            if ((two[i] - one[i]) + (two[j] - one[j])) @ self.way > 0.3 * np.linalg.norm(self.b - self.a):          # else the inside of a sharp bend: the pieces beside it are there already
                self._side(bone, material, one[i], one[j], two[j], two[i], slack)
        core = np.minimum(self.first, self.last) - 0.2
        core[1 if core[1] > core[0] else 0] -= 2 * max(cuts)
        if min(core) > 0.3:                            # closed inside: nobody looks through a seam, and what bumps into it finds something solid
            size, center, turn = along(tuple(self.a), tuple(self.b), tuple(float(v) for v in core), self.axis, (-0.3 - more[0], -0.3 - more[1]))
            settle(bone, size, material, center, turn)

    def _side(self, bone, material, a, b, c, d, slack: float) -> None:
        """One side, with a and b at the beginning and d and c at the end: one strip, or two that each lie along an edge of it."""
        middle = (a + b + c + d) / 4
        out = np.cross(c - a, d - b)
        if np.linalg.norm(out) < 1e-6:
            return
        out = out / np.linalg.norm(out)
        out = out if out @ (middle - (self.a + self.b) / 2) > 0 else -out
        ends = []                                      # where it stops: at the edges that it shares with the next pieces
        for p, q, back in ((a, b, -self.way), (d, c, self.way)):
            way = np.cross(q - p, out)
            if np.linalg.norm(way) < 1e-3:
                way = back
            way = way / np.linalg.norm(way) * (1 if way @ back > 0 else -1)
            ends.append((tuple(float(v) for v in way), float(max(p @ way, q @ way)) + 0.01))
        half, wide = [(a + b) / 2, (d + c) / 2], [float(np.linalg.norm(b - a)), float(np.linalg.norm(c - d))]
        if abs(wide[0] - wide[1]) <= slack or min(wide) < 0.4:
            self._strip(bone, material, out, half[1] - half[0], half, sum(wide) / 2, 0.0, ends, [a, b, c, d])
        else:
            for p, q, r, s in ((a, d, b, c), (b, c, a, d)):
                far = np.cross(s - r, out)
                far = far / np.linalg.norm(far) * (1 if far @ (middle - r) < 0 else -1)
                self._strip(bone, material, out, q - p, [p, q], None, 1.0, [*ends, (tuple(float(v) for v in far), float(r @ far) + 0.02)], [p, q, *half], r - p)

    def _strip(self, bone, material, out, way, line, wide, one_sided, ends, reach, inwards=None) -> None:
        """A strip in a side, along a line in it. wide: across that line, on both sides; without it, from the line as far as the points of `reach`."""
        way = way - (way @ out) * out
        way = way / np.linalg.norm(way)
        up = np.cross(out, way)
        if one_sided:
            up = up * (1 if up @ inwards > 0 else -1)
            low, high = 0.0, max((p - line[0]) @ up for p in reach) + 0.1
        else:
            low, high = -wide / 2, wide / 2
        far = [(p - line[0]) @ way for p in reach]
        begin, end, deep = min(far), max(far), 0.5
        frame, size, left = np.zeros((3, 3)), [0.0] * 3, [0, 1, 2]
        for w, much in sorted(((way, end - begin), (up, high - low), (out, deep)), key=lambda w: -np.abs(w[0] @ self.turn).max()):
            k = max(left, key=lambda k: abs(w @ self.turn[:, k]))             # the axis of the piece that it lies along most, for the way of the texture
            left.remove(k)
            frame[:, k], size[k] = w * (1 if w @ self.turn[:, k] >= 0 else -1), float(much)
        if np.linalg.det(frame) < 0:
            frame[:, k] *= -1
        center = line[0] + way * (begin + end) / 2 + up * (low + high) / 2 + out * ((sum(p @ out for p in reach) / len(reach) - line[0] @ out) - deep / 2)
        self._face(bone, material, size, center, frame, out, ends)

    @staticmethod
    def _face(bone, material, size, center, frame, out, ends=()) -> None:
        """A box of which only the outside is there."""
        k = int(np.abs(out @ frame).argmax())
        look = tuple(int(round(float(out @ frame[:, k]))) if j == k else 0 for j in range(3))
        face = next(f for f, n in NORMALS.items() if n == look)
        boxed(bone, size, {face: material}, center, frame)
        box = bone.cubes[-1]
        turn = around(box.pivot, rotation_matrix(*box.rotation)) if box.rotation else np.eye(4)
        box.edge = clipped(box.origin, box.size, face, lambda p: turn[:3, :3] @ p + turn[:3, 3], ends)
        if len(box.edge) < 3:                          # nothing left of it
            bone.cubes.pop()

    def lid(self, bone, material, end: int, cut: float) -> None:
        """Close an end."""
        ring, out, wide = self.ring(end, 0.0), self.way * (1 if end else -1), (self.first, self.last)[end]
        normal = np.cross(self.sides[0][end], self.sides[1][end])
        out = normal * (1 if normal @ out > 0 else -1) / np.linalg.norm(normal)
        frame = np.zeros((3, 3))
        frame[:, self.over[0]] = self.sides[0][end]
        frame[:, self.long] = out * (1 if out @ self.turn[:, self.long] > 0 else -1)
        frame[:, self.over[1]] = np.cross(frame[:, (self.over[1] + 1) % 3], frame[:, (self.over[1] + 2) % 3])
        middle, corners = ring.mean(0), []
        if cut:                                        # the corners in between, just within the edge
            for p in ring:
                way = np.sign((p - middle) @ self.sides[0][end]) * self.sides[0][end] + np.sign((p - middle) @ self.sides[1][end]) * self.sides[1][end]
                way = way / np.linalg.norm(way)
                corners.append((tuple(float(v) for v in way), float((p - way * cut / math.sqrt(2)) @ way) - 0.05))
        size = [0.0] * 3
        size[self.long], size[self.over[0]], size[self.over[1]] = 0.5, float(wide[0]), float(wide[1])
        self._face(bone, material, size, (self.a, self.b)[end] - out * 0.25, frame, out, corners)

    def knot(self, bone, material, end: int, size, cut: float, low: float, high: float) -> None:
        """A core in the cross-section at an end, just below the surface: what closes its corners, and a joint that bends. low, high: how far it goes back and on."""
        frame = np.zeros((3, 3))
        one, two = (self.sides[i][end] for i in (0, 1))
        two = two - (two @ one) * one
        frame[:, self.over[0]], frame[:, self.over[1]] = one, two / np.linalg.norm(two)
        frame[:, self.long] = np.cross(frame[:, (self.long + 1) % 3], frame[:, (self.long + 2) % 3])
        ahead = frame[:, self.long] * (1 if frame[:, self.long] @ self.way > 0 else -1)
        if min(size) - 2 * cut < 0.3 or low + high < 0.1:
            return
        for i in (0, 1) if cut else (0,):
            box = [0.0] * 3
            box[self.long], box[self.over[i]], box[self.over[1 - i]] = low + high, float(size[i]), float(size[1 - i]) - 2 * cut
            boxed(bone, box, material, (self.a, self.b)[end] + ahead * (high - low) / 2, frame)


def corner(bone, material, points, out) -> None:
    """A flat side with three corners."""
    points = np.array(points, float)
    middle, long = points.mean(0), max(range(3), key=lambda k: np.linalg.norm(points[k] - points[k - 1]))
    normal = np.cross(points[1] - points[0], points[2] - points[0])
    if np.linalg.norm(normal) < 0.1:
        return
    normal = normal / np.linalg.norm(normal) * (1 if normal @ out > 0 else -1)
    way = points[long] - points[long - 1]
    way = way / np.linalg.norm(way)
    frame = np.column_stack([way, np.cross(normal, way), normal])
    flat = (points - middle) @ frame
    low, high, ends = flat.min(0), flat.max(0), []
    for k in range(3):
        side = np.cross(points[k] - points[k - 1], normal)
        side = side / np.linalg.norm(side) * (1 if side @ (points[k] - middle) > 0 else -1)
        ends.append((tuple(float(v) for v in side), float(points[k] @ side) + 0.12))
    Slice._face(bone, material, [float(high[0] - low[0]), float(high[1] - low[1]), 0.3], middle + frame @ np.array([*(low + high)[:2] / 2, -0.15]), frame, normal, ends)


def skin(parts, off: float, fine: "bool | None" = None, bend: float = 0.0) -> None:
    """One smooth skin over slices in a row. parts: [(bone, material, slice), ...]. off: part of the size that goes off the edges. fine: whether it does; default when that is enough to see.
    bend: degrees that a joint between two bones turns; 0 when something else closes it."""
    detail = parts[0][0].model.detail
    slices = [one for _, _, one in parts]
    for one, two in zip(slices, slices[1:]):
        one.meet(two)

    def corners(k):
        """Pixels that a box goes on at both ends, to be closed on the outside of the bends in the row."""
        turn = [math.degrees(math.acos(np.clip(slices[k].way @ slices[j].way, -1, 1))) if 0 <= j < len(parts) else 0.0 for j in (k - 1, k + 1)]
        return [float(max(size)) / 2 * math.tan(math.radians(min(90, t)) / 2) for t, size in zip(turn, (slices[k].first, slices[k].last))]
    if detail == ir.Detail.LITE:
        for k, (bone, material, one) in enumerate(parts):
            more = [m + (float(max(one.first + one.last)) / 4 * math.tan(math.radians(bend) / 2) if 0 <= j < len(parts) and parts[j][0] is not bone else 0.0) for m, j in zip(corners(k), (k - 1, k + 1))]
            size, center, turn = along(tuple(one.a), tuple(one.b), tuple(float(v) for v in (one.first + one.last) / 2), one.axis, tuple(more))
            rounded(bone, size, material, center, turn, one.axis, off * float(min(one.first + one.last)) / 2)
        return
    if fine is None:
        fine = off * float(np.mean([min(*one.first, *one.last) for one in slices])) >= FINE
    off = off if fine else 0.0
    slack = detail.pick(SLACK, SLACK, SLACK / 2)
    for k, (bone, material, one) in enumerate(parts):
        thin = not off and max(one.first + one.last) / 2 < TINY
        more = corners(k)
        joint = k and parts[k - 1][0] is not bone
        ahead, behind = (0 <= j < len(parts) and parts[j][0] is not bone for j in (k + 1, k - 1))
        plain = not off and one.simple(slack)
        flush = [plain and near and (thin or slices[j].simple(slack)) for near, j in ((behind, k - 1), (ahead, k + 1))]          # two straight beams close their joint by themselves, when they go on far enough
        if bend and any(flush):
            more = [m + (float(max(one.first)) / 2 * math.tan(math.radians(bend) / 2) if near else 0.0) for m, near in zip(more, flush)]
        one.build(bone, material, (off * float(min(one.first)), off * float(min(one.last))), tuple(more))
        if thin:
            continue
        if joint:
            if bend and not flush[0]:
                half, turn = float(max(one.first)) / 2, math.radians(min(80.0, bend + 10))
                high, low = half * math.tan(turn / 2) + 0.3, half * math.sin(turn)             # back as far as the end of the piece before it, when that turns away
                before = slices[k - 1]
                inside = [np.interp(r, (0, max(1e-6, np.linalg.norm(s.b - s.a))), (0, 1)) for r, s in ((high, one), (low, before))]        # it stays under the skin as far as it reaches
                least = np.minimum(one.first + (one.last - one.first) * inside[0], one.first + (before.first - before.last) * inside[1])
                one.knot(bone, parts[k - 1][1], 0, np.minimum(one.first * 0.94, least - 0.1), off * float(min(one.first)), low, high)
        elif not k and not plain:
            one.lid(bone, material, 0, off * float(min(one.first)))
        if k == len(parts) - 1 and not plain:
            one.lid(bone, material, 1, off * float(min(one.last)))


SLACK = 0.18       # pixels that a box may stick out of its side, or stay away from its edge: less is not seen
TINY = 0.5         # so thin that nobody sees more than one box
