"""A test object, not a creature: every face has its own color and letter, and the clip turns both bones around
different axes. Mirrored axes, a wrong rotation order and flipped textures are visible at once.

F front, B back, L and R the model's own left and right, U up, D down. The white corner is the texture's top-left.
"""
import numpy as np

from mcforall import Model, mat, mod

GLYPHS = {  # four columns, five rows
    "F": "#### #... ###. #... #...", "B": "###. #..# ###. #..# ###.", "L": "#... #... #... #... ####",
    "R": "###. #..# ###. #.#. #..#", "U": "#..# #..# #..# #..# .##.", "D": "###. #..# #..# #..# ###.",
}
FACES = {"north": ("F", "#d8443c"), "south": ("B", "#3f7fd6"), "west": ("L", "#48a84e"),
         "east": ("R", "#e0b52e"), "up": ("U", "#d9d4c8"), "down": ("D", "#8a4fc0")}


def marked(letter, color, ink="#15171c"):
    """A framed plate with a letter; the frame is darker at the bottom and right, so it reads as raised."""
    base = mat.color(color, grain=0.05, shade=0.12, edge=0)
    dark, white = mat.rgb(ink), mat.rgb("#ffffff")

    def paint(p):
        out = base(p)
        n = max(1, p.width // 16)
        low = (p.j >= p.height - n) | (p.i >= p.width - n)
        out[p.edge(n)] *= 1.18
        out[low] *= 0.62
        out[(p.i >= n) & (p.i < 4 * n) & (p.j >= n) & (p.j < 4 * n)] = white
        col, row = np.floor((p.u - 0.28) / 0.13).astype(int), np.floor((p.v - 0.22) / 0.13).astype(int)
        inside = (col >= 0) & (col < 4) & (row >= 0) & (row < 5)
        glyph = np.array([[c == "#" for c in line] for line in GLYPHS[letter].split()])
        out[inside & glyph[row.clip(0, 4), col.clip(0, 3)]] = dark
        return out
    return paint


probe = Model("probe", shade=0)
body = probe.bone("body", pivot=(0, 12, 0))
body.box((16, 16, 16), {f: marked(*v) for f, v in FACES.items()})
body.locator("seat", (0, 20, 0))
arm = body.bone("arm", pivot=(8, 16, 0))
pale = {f: (letter, mat.rgb(color) * 0.55 + 110) for f, (letter, color) in FACES.items()} | {"up": ("U", "#6fd0cf")}
arm.box((8, 8, 8), {f: marked(*v) for f, v in pale.items()}, center=(13, 16, 0))

probe.clip("turn", length=6, loop=True) \
    .rotate("body", {0: (0, 0, 0), 2: (30, 50, 0), 4: (-20, 50, 40), 6: (0, 0, 0)}) \
    .rotate("arm", {0: (0, 0, 0), 1.5: (0, 0, 55), 4: (70, -30, 55), 6: (0, 0, 0)}) \
    .move("arm", {0: (0, 0, 0), 2: (0, 0, 0), 4: (4, 3, -5), 6: (0, 0, 0)}) \
    .scale("arm", {0: (1, 1, 1), 2: (1, 1, 1), 4: (1, 1.5, 1), 6: (1, 1, 1)})

mod.entity("probe", probe, width=1.0, height=1.25, health=20, seats="seat")
