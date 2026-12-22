"""Cube faces: their size and where their texture corners sit in model space."""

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
