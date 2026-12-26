"""Cube faces: their size and where their texture corners sit in model space."""
import numpy as np

FACE_SIZE = {
    "north": lambda s: (s[0], s[1]), "south": lambda s: (s[0], s[1]),
    "east": lambda s: (s[2], s[1]), "west": lambda s: (s[2], s[1]),
    "up": lambda s: (s[0], s[2]), "down": lambda s: (s[0], s[2]),
}
FACES = ("north", "south", "east", "west", "up", "down")
NORMALS = {"north": (0, 0, -1), "south": (0, 0, 1), "east": (-1, 0, 0), "west": (1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0)}
OF_BODY = {"front": "north", "back": "south", "left": "west", "right": "east"}       # as seen from the model itself
OPPOSITE = {"north": "south", "south": "north", "east": "west", "west": "east", "up": "down", "down": "up"}


def face_corners(origin, size, inflate, face):
    """Three corners of a face: texture top-left, top-right and bottom-left.

    "east" is the side at minimum X: geometry files are mirrored in X compared to the world.
    """
    x0, y0, z0 = (o - inflate for o in origin)
    x1, y1, z1 = (o + s + inflate for o, s in zip(origin, size))
    return {
        "north": ((x0, y1, z0), (x1, y1, z0), (x0, y0, z0)),
        "south": ((x1, y1, z1), (x0, y1, z1), (x1, y0, z1)),
        "east": ((x0, y1, z1), (x0, y1, z0), (x0, y0, z1)),
        "west": ((x1, y1, z0), (x1, y1, z1), (x1, y0, z0)),
        "up": ((x0, y1, z1), (x1, y1, z1), (x0, y1, z0)),
        "down": ((x0, y0, z0), (x1, y0, z0), (x0, y0, z1)),
    }[face]


def clipped(origin, size, face, spot, cuts) -> tuple:
    """What is left of a face when it stops at some lines: its corners, as parts of its width and height in the texture. spot: function that puts a point of the box in the model.
    cuts: [(direction, how far)]; what lies further that way goes."""
    a, b, c = (spot(np.array(p, float)) for p in face_corners(origin, size, 0.0, face))
    shape = [np.array(p, float) for p in ((0, 0), (1, 0), (1, 1), (0, 1))]
    for way, far in cuts:
        over = [float((a + u * (b - a) + v * (c - a)) @ np.array(way)) - far for u, v in shape]
        kept = []
        for i, (p, high) in enumerate(zip(shape, over)):
            q, other = shape[i - 1], over[i - 1]
            if (high > 0) != (other > 0):
                kept.append(q + (p - q) * other / (other - high))
            if high <= 0:
                kept.append(p)
        shape = kept
    return tuple((round(float(u), 5) + 0.0, round(float(v), 5) + 0.0) for u, v in shape)


def outline(cube) -> np.ndarray:
    """The corners of what is there of a box with an `edge`, in the model."""
    face = next(iter(getattr(cube, "uv", None) or cube.faces))
    a, b, c = np.array(face_corners(cube.origin, cube.size, cube.inflate, face), float)
    return np.array([a + u * (b - a) + v * (c - a) for u, v in cube.edge])
