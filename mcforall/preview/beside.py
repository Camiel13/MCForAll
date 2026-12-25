"""Pictures of the game that are like one of a mod, to put next to it: does it look as if it belongs there? They come out of the copy of the game on this computer and go nowhere but into a preview."""
import io
import re
import zipfile
from functools import cache

import numpy as np
from PIL import Image

from .. import download

SAME = 0.35                        # what a word that both names have counts for, beside how much the outlines have in common


@cache
def _of_the_game(kind: str) -> dict:
    """{name: (16, 16, 4)} of every item or block, or nothing when the game was never on this computer: a preview downloads nothing."""
    jars = sorted((download.cache_dir() / "game" / "libraries" / "net" / "minecraft" / "client").glob("*/client-*.jar"), key=lambda p: (p.parent.name == download.VERSIONS["minecraft"], p.parent.name))
    if not jars:
        return {}
    out = {}
    with zipfile.ZipFile(jars[-1]) as z:
        for name in sorted(z.namelist()):
            if found := re.fullmatch(rf"assets/minecraft/textures/{kind}/([a-z0-9_]+)\.png", name):
                with Image.open(io.BytesIO(z.read(name))) as image:
                    if image.size == (16, 16):
                        out[found[1]] = np.asarray(image.convert("RGBA"))
    return out


def _words(name: str) -> set:
    return {w.rstrip("s") for w in name.split("_") if len(w) > 2}


def items(name: str, art: np.ndarray, many: int = 5) -> list:
    """[(name, picture)] of the items whose outline is most like this one, with those first that share a word with its name."""
    small = np.asarray(Image.fromarray(art).resize((16, 16), Image.Resampling.BOX))[..., 3] > 110
    mine, found = _words(name), []
    for other, picture in _of_the_game("item").items():
        if re.search(r"_(overlay|markings|pulling_\d|smithing_template|spawn_egg|door)$|^(clock|compass|recovery_compass|light)_\d+$", other):
            continue
        there = picture[..., 3] > 127
        found.append(((small & there).sum() / max(1, (small | there).sum()) + SAME * bool(mine & _words(other)), other, picture))
    return _different(found, many)


def blocks(name: str, side: np.ndarray, many: int = 5) -> list:
    """[(name, picture)] of the blocks that are most like this side of one: in color, in how much light and dark differ, and in their name."""
    def about(a):
        c = a[..., :3].astype(float)
        return np.array([*c.mean((0, 1)), 1.5 * (c @ (0.299, 0.587, 0.114)).std()])
    mine, here, found = _words(name), about(side), []
    for other, picture in _of_the_game("block").items():
        if (picture[..., 3] == 255).all() and not re.search(r"_(top|bottom|inner|front|back|side\d|stage\d+|\d+)$|^(water|lava|destroy)", other):
            found.append((-np.linalg.norm(about(picture) - here) / 100 + SAME * bool(mine & _words(other)), other, picture))
    return _different(found, many)


def _different(found: list, many: int) -> list:
    """The best ones, at most two with the same last word: five swords tell no more than two."""
    out, kinds = [], {}
    for _, name, picture in sorted(found, key=lambda f: (-f[0], f[1])):
        kind = name.split("_")[-1]
        if kinds.get(kind, 0) < 2:
            kinds[kind] = kinds.get(kind, 0) + 1
            out.append((name, picture))
        if len(out) == many:
            break
    return out
