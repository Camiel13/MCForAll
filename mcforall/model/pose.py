"""Skeleton maths: bone matrices of a model at a moment in a clip, as the runtime and Bedrock compute them.

File convention for rotations: X and Z turn clockwise, Y counter-clockwise (seen along the positive axis
in this right-to-left mirrored space). Order: X first, then Y, then Z. Verified against in-game photos.
"""
import dataclasses
import math

import numpy as np

from .geometry import FACES, NORMALS, OPPOSITE, face_corners
from .ir import FADE, REST, Clip, Look, Model


def rotation_matrix(rx: float, ry: float, rz: float) -> np.ndarray:
    a, b, c = -math.radians(rx), math.radians(ry), -math.radians(rz)
    ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
    x = np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]])
    y = np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]])
    z = np.array([[cc, -sc, 0], [sc, cc, 0], [0, 0, 1]])
    return z @ y @ x


def matrix(linear=None, move=(0, 0, 0)) -> np.ndarray:
    m = np.eye(4)
    if linear is not None:
        m[:3, :3] = linear
    m[:3, 3] = move
    return m


def around(pivot, linear) -> np.ndarray:
    """Apply a 3x3 matrix around a pivot point."""
    p = np.asarray(pivot, float)
    return matrix(move=p) @ matrix(linear) @ matrix(move=-p)


def clip_time(clip: Clip, t: float) -> float:
    """The time inside the clip after t seconds: loops start over, other clips stay on their last frame."""
    if clip.loop == "loop" and t > clip.length:
        return t % clip.length
    return min(max(t, 0.0), clip.length)


def sample(keys, t: float):
    """Value of a track at time t (linear between keys)."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if t <= t1:
            u = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
            return tuple(p + (q - p) * u for p, q in zip(a, b))
    return keys[-1][1]


def light_strength(clip: Clip | None, light: str | None, t: float) -> float:
    """How strong a light glows at this moment; 1 is as painted."""
    keys = clip.lights.get(light) if clip and light else None
    return sample([(at, (v,)) for at, v in keys], clip_time(clip, t))[0] if keys else 1.0


def seen(clip: Clip | None, t: float) -> float:
    """How much there is to see of the whole model at this moment, 0 to 1."""
    return min(1.0, max(0.0, light_strength(clip, FADE, t)))


def on_base(clip: Clip | None, base: Clip | None) -> Clip | None:
    """A clip as it looks in the game: an action plays on top of the looping base clip and only takes over its own bones."""
    if clip is None or base is None or clip.loop == "loop" or clip is base:
        return clip
    n = max(1, math.ceil(clip.length * 20))
    times = [clip.length * i / n for i in range(n + 1)]
    under = {b: {c: [(t, sample(keys, clip_time(base, t))) for t in times] for c, keys in tracks.items()}
             for b, tracks in base.tracks.items() if b not in clip.tracks}
    lights = {n: [(t, light_strength(base, n, t)) for t in times] for n in base.lights if n not in clip.lights}
    return dataclasses.replace(clip, tracks={**under, **clip.tracks}, lights={**lights, **clip.lights})


def looking(clip: Clip | None, look: Look, yaw: float, pitch: float) -> Clip:
    """A clip with the head turned as well, as the game does with `look`: yaw to its right and pitch down, in degrees from the body.
    The same shares and limits as Animator.turnHead of the runtime and the look animation of the Bedrock pack."""
    clip = clip or Clip("rest", 1.0, "hold", {})
    yaw, pitch = max(-look.yaw, min(look.yaw, yaw)), max(-look.pitch, min(look.pitch, pitch))
    tracks = dict(clip.tracks)
    for bone, share in look.bones:
        more = (pitch * share * clip.look, yaw * share * clip.look, 0.0)
        keys = tracks.get(bone, {}).get("rotation", [(0.0, REST["rotation"])])
        tracks[bone] = {**tracks.get(bone, {}), "rotation": [(t, tuple(a + b for a, b in zip(v, more))) for t, v in keys]}
    return dataclasses.replace(clip, tracks=tracks)


def bone_matrices(model: Model, clip: Clip | None = None, t: float = 0.0) -> dict[str, np.ndarray]:
    """World matrix per bone, in model pixels."""
    t = clip_time(clip, t) if clip else 0.0
    out: dict[str, np.ndarray] = {}
    for bone in model.bones:
        tracks = clip.tracks.get(bone.name, {}) if clip else {}
        turn, move, scale = (sample(tracks[c], t) if c in tracks else REST[c] for c in ("rotation", "position", "scale"))
        angles = [r + d for r, d in zip(bone.rotation, turn)]
        local = matrix(move=move) @ around(bone.pivot, rotation_matrix(*angles) @ np.diag(scale))
        out[bone.name] = out[bone.parent] @ local if bone.parent else local
    return out


def euler(m: np.ndarray) -> tuple[float, float, float]:
    """Rotation in degrees, in file convention, of a rotation matrix (the reverse of rotation_matrix)."""
    y = math.asin(max(-1.0, min(1.0, -m[2, 0])))
    if abs(m[2, 0]) > 0.99999:
        return 0.0, math.degrees(y), -math.degrees(math.atan2(-m[0, 1], m[1, 1]))
    return -math.degrees(math.atan2(m[2, 1], m[2, 2])), math.degrees(y), -math.degrees(math.atan2(m[1, 0], m[0, 0]))


def rotations(angles) -> np.ndarray:
    """(..., 3, 3): rotation_matrix for many turns (..., 3) at once."""
    x, y, z = np.moveaxis(np.radians(angles) * (-1, 1, -1), -1, 0)
    (a, b, c), (d, e, f) = np.cos([x, y, z]), np.sin([x, y, z])
    return np.stack([np.stack([b * c, d * e * c - a * f, a * e * c + d * f], -1),
                     np.stack([b * f, d * e * f + a * c, a * e * f - d * c], -1),
                     np.stack([-e, d * b, a * b], -1)], -2)


def bone_poses(model: Model, clip: Clip | None, times) -> np.ndarray:
    """(times, bones, 4, 4): the same as bone_matrices for many moments at once, in the order of model.bones."""
    at = np.array([clip_time(clip, float(t)) if clip else 0.0 for t in times])
    index = {b.name: i for i, b in enumerate(model.bones)}
    out = np.zeros((len(at), len(model.bones), 4, 4))
    for i, bone in enumerate(model.bones):
        tracks = clip.tracks.get(bone.name, {}) if clip else {}

        def value(channel):
            keys = tracks.get(channel)
            if keys is None:
                return np.broadcast_to(np.array(REST[channel]), (len(at), 3))
            when, what = np.array([t for t, _ in keys]), np.array([v for _, v in keys], float)
            return np.column_stack([np.interp(at, when, what[:, k]) for k in range(3)])
        turn, move, scale = (value(c) for c in ("rotation", "position", "scale"))
        local = np.zeros((len(at), 4, 4))
        local[:, :3, :3] = rotations(turn + bone.rotation) * scale[:, None]
        local[:, :3, 3] = np.array(bone.pivot) + move - local[:, :3, :3] @ np.array(bone.pivot, float)
        local[:, 3, 3] = 1
        out[:, i] = out[:, index[bone.parent]] @ local if bone.parent else local
    return out


class Surface:
    """All visible faces of a model as arrays, so that posing them at many moments is fast.

    corners (n, 3, 3): texture top-left, top-right and bottom-left in model pixels. bone (n): index in model.bones.
    uv (n, 4). thin (n): the face belongs to a box without thickness. flat (n): and its other side is there too, in the same
    place, so that only the one towards the eye is drawn. A skin with one face shows that face from both sides.
    """

    def __init__(self, model: Model):
        self.model = model
        corners, normals, bone, uv, cube_of, names, thin, flat = [], [], [], [], [], [], [], []
        for i, b in enumerate(model.bones):
            for j, cube in enumerate(b.cubes):
                turn = around(cube.pivot, rotation_matrix(*cube.rotation)) if cube.rotation else np.eye(4)
                for face in FACES:
                    if face in cube.uv:
                        p = np.array(face_corners(cube.origin, cube.size, cube.inflate, face), float)
                        corners.append(p @ turn[:3, :3].T + turn[:3, 3])
                        normals.append(turn[:3, :3] @ np.array(NORMALS[face], float))
                        bone.append(i)
                        cube_of.append(j)
                        names.append(face)
                        uv.append(cube.uv[face])
                        thin.append(min(cube.size) + 2 * cube.inflate < 1e-3)
                        flat.append(thin[-1] and OPPOSITE[face] in cube.uv)
        self.corners, self.normals = np.array(corners).reshape(-1, 3, 3), np.array(normals).reshape(-1, 3)
        self.bone, self.cube, self.face, self.uv = np.array(bone, int), np.array(cube_of, int), names, np.array(uv, int).reshape(-1, 4)
        self.thin, self.flat = np.array(thin, bool), np.array(flat, bool)
        edges = [model.bones[i].cubes[j].edge for i, j in zip(bone, cube_of)]
        self._still = None
        self.places = None                             # (n, corners, 2): where the corners are, as parts of the face; only when some are not in the corners
        if any(edges):
            most = max(4, *(len(e) for e in edges if e))
            whole = ((0, 0), (1, 0), (0, 1), (1, 1))
            self.places = np.array([[(e or whole)[min(k, len(e or whole) - 1)] for k in range(most)] for e in edges], float)

    def at(self, clip: Clip | None = None, t: float = 0.0):
        """(corners, normals) of every face at a moment."""
        if not len(self.bone):
            return self.corners, self.normals
        mats = bone_matrices(self.model, clip, t)
        m = np.array([mats[b.name] for b in self.model.bones])[self.bone]
        corners = np.einsum("nij,nkj->nki", m[:, :3, :3], self.corners) + m[:, None, :3, 3]
        normals = np.einsum("nij,nj->ni", m[:, :3, :3], self.normals)
        return corners, normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)

    def points(self, clip: Clip | None = None, t: float = 0.0) -> np.ndarray:
        """(n, 4 or more, 3): all corners of every face at a moment. Of skin that is cut off along a line: those of what is left, some of them more than once to get as many."""
        return self._all(self.at(clip, t)[0])

    def path(self, clip: Clip | None, times) -> np.ndarray:
        """(times, n, 4 or more, 3): the same for many moments, which is much faster than one after the other."""
        if self._still is None:
            self._still = self._all(self.corners)
        m = bone_poses(self.model, clip, times)[:, self.bone]
        return self._still @ m[..., :3, :3].swapaxes(-1, -2) + m[..., None, :3, 3]

    def _all(self, c) -> np.ndarray:
        if self.places is None:
            return np.concatenate([c, (c[:, 1] + c[:, 2] - c[:, 0])[:, None]], axis=1)
        return c[:, :1] + self.places[..., :1] * (c[:, 1] - c[:, 0])[:, None] + self.places[..., 1:] * (c[:, 2] - c[:, 0])[:, None]
