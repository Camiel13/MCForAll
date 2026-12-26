"""Blocks of the game in other colors: their own pictures, read from the copy of Minecraft on this computer, with every light and dark texel in its place."""
import io
import json
import zipfile
from functools import cache

import numpy as np

from ..errors import McfaError
from .tones import ramp, seen, space

SIDES = ("north", "south", "east", "west", "up", "down")
GRASS = (0.569, 0.741, 0.349)        # what the game gives grass and leaves in the plains: their pictures are grey
APART = 0.15                         # how unlike two colors have to be to count as two parts, such as the stone and the gems of an ore
SMALL = 0.03                         # share of the picture below which a part is no part
GREY = 0.032                         # saturation below which something is stone, and not colored
FAMILY = 0.9                         # radians between two hues of one family: the glow and the rock of magma, but not the grass and the earth below it


@cache
def _jar() -> zipfile.ZipFile:
    from ..download import client_jar
    from ..paths import PINNED
    return zipfile.ZipFile(client_jar(PINNED["default"]))                 # of the default version, so that a mod looks the same whatever it is built for


@cache
def _json(path: str) -> dict:
    return json.loads(_jar().read(f"assets/minecraft/{path}.json"))


@cache
def _names() -> tuple:
    start, end = "assets/minecraft/blockstates/", ".json"
    return tuple(sorted(n[len(start):-len(end)] for n in _jar().namelist() if n.startswith(start) and n.endswith(end)))


@cache
def _picture(name: str) -> np.ndarray:
    """(16, 16, 4), 0 to 255. Of something that moves, such as magma, it is the first picture."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(_jar().read(f"assets/minecraft/textures/{name}.png"))) as image:
            art = np.asarray(image.convert("RGBA")).astype(np.float32)
    except KeyError:
        raise McfaError(f"mat.recolor({name!r})", "the game has no such picture", "see `mcfa names stone` for names of blocks") from None
    return art[:16, :16]


def _bare(name) -> str:
    return (name["sprite"] if isinstance(name, dict) else name).removeprefix("minecraft:")


@cache
def faces(block: str) -> dict:
    """{side: (16, 16, 4)} of a block of the game, as it stands when nobody turned it. Something that is no whole block gives the picture that it is mostly made of, on every side."""
    where, name = f"mat.recolor({block!r})", str(block).removeprefix("minecraft:")
    if name not in _names():
        import difflib
        near = difflib.get_close_matches(name, _names(), 3) or [n for n in _names() if name in n][:3]
        raise McfaError(where, "Minecraft has no block with this name", f"did you mean {', '.join(near)}?" if near else "`mcfa names stone` searches in the names of the game")
    state = _json(f"blockstates/{name}")
    if "variants" in state:
        there = state["variants"]
        first = there.get("axis=y") or next((v for k, v in there.items() if "facing=north" in k), None) or next(iter(there.values()))
    else:
        first = state["multipart"][0]["apply"]
    model = _bare((first[0] if isinstance(first, list) else first)["model"])
    textures, elements = {}, None
    while model and not model.startswith("builtin/"):
        made = _json(f"models/{model}")
        textures = {**made.get("textures", {}), **textures}
        elements = elements or made.get("elements")
        model = _bare(made.get("parent", ""))

    def texture(ref):
        while isinstance(ref, str) and ref.startswith("#"):
            ref = textures.get(ref[1:])
        return None if ref is None else _bare(ref)
    whole = [e for e in elements or () if e["from"] == [0, 0, 0] and e["to"] == [16, 16, 16]]
    out = {}
    for side in SIDES if whole else ():
        for e in whole:                                  # the sides of grass are earth with a green picture over it
            if (face := e["faces"].get(side)) and (path := texture(face["texture"])):
                art = _picture(path).copy()
                if "tintindex" in face:
                    art[..., :3] *= GRASS
                if side in out:
                    over = art[..., 3:] / 255
                    art = np.dstack([out[side][..., :3] * (1 - over) + art[..., :3] * over, np.maximum(out[side][..., 3], art[..., 3])])
                out[side] = art
    if len(out) < 6:
        path = next((t for k in ("all", "texture", "side", "cross", "wall", "particle", *textures) if k in textures and (t := texture(textures[k]))), None)
        if path is None:
            raise McfaError(where, "this block has no picture on its sides, for the game draws it in another way", "take a block that looks like it")
        out = {side: out.get(side, _picture(path)) for side in SIDES}
    return out


@cache
def parts(block: str) -> tuple:
    """The parts of a block that have a color of their own, the largest first, each as (share of the picture, its middle in `space`): one for stone, two for an ore."""
    seen_, texels = set(), []
    for art in faces(block).values():
        if (key := art.tobytes()) not in seen_:
            seen_.add(key)
            texels.append(art[art[..., 3] > 25][:, :3])
    colors, many = np.unique(np.concatenate(texels).round(), axis=0, return_counts=True)
    groups = [[space(c), float(n)] for c, n in zip(colors, many)]
    while len(groups) > 1:                               # the two that are most alike become one, until all are unlike
        at = np.array([g[0] for g in groups]) * (0.42, 2.0, 2.0)
        far = np.linalg.norm(at[:, None] - at[None], axis=2)
        far[np.diag_indices(len(groups))] = 9.0
        i, j = sorted(np.unravel_index(int(far.argmin()), far.shape))
        if far[i, j] > APART and min(g[1] for g in groups) >= SMALL * many.sum():
            break
        if far[i, j] > APART:                            # a few texels of something else belong to what is nearest
            i = min(range(len(groups)), key=lambda k: (groups[k][1], k))
            i, j = sorted((i, int(far[i].argmin())))
        (a, n), (b, m) = groups[i], groups.pop(j)
        groups[i] = [(a * n + b * m) / (n + m), n + m]
    return tuple((n / many.sum(), tuple(float(v) for v in at)) for at, n in sorted(groups, key=lambda g: (-g[1], *g[0])))


def shown(at) -> str:
    return "#" + "".join(f"{int(round(float(v))):02x}" for v in np.clip(seen(at), 0, 255))


def _full(at) -> float:
    return float(np.hypot(at[1], at[2]))


def wanted(where: str, block: str, to) -> list:
    """What every part becomes, in the order of `parts`: None to stay, or (color, which part has that color as its middle): what is darker than that part stays so."""
    from .mat import rgb
    there = parts(block)
    if to is None:
        return [None] * len(there)
    if isinstance(to, dict):
        out = [None] * len(there)
        for old, new in to.items():
            at = space(rgb(old)) * (0.42, 2.0, 2.0)
            k = min(range(len(there)), key=lambda k: float(np.linalg.norm(np.array(there[k][1]) * (0.42, 2.0, 2.0) - at)))
            if out[k] is not None:
                raise McfaError(where, f"two of these colors are the same part of {block}, about {shown(there[k][1])}", f"it has {len(there)}: {', '.join(shown(a) for _, a in there)}")
            out[k] = (rgb(new), k)
        return out
    if isinstance(to, list):
        if len(to) != len(there):
            raise McfaError(where, f"{len(to)} colors, and this block has {len(there)} parts: {', '.join(f'{shown(a)} ({n:.0%})' for n, a in there)}",
                            "give one for each, None for what stays as it is; or a single color for all that is colored")
        return [None if c is None else (rgb(c), k) for k, c in enumerate(to)]
    main = brightest(block)
    if _full(there[main][1]) < GREY:
        return [(rgb(to), main)] * len(there)
    hue = [np.arctan2(a[2], a[1]) for _, a in there]
    return [(rgb(to), main) if _full(a) >= GREY / 2 and abs((h - hue[main] + np.pi) % (2 * np.pi) - np.pi) < FAMILY else None for (_, a), h in zip(there, hue)]


def brightest(block: str) -> int:
    """Which of its parts one color is for: the one with the most color, such as the gems of an ore. Of a grey block it is the largest."""
    there = parts(block)
    return max(range(len(there)), key=lambda k: (_full(there[k][1]) if _full(there[k][1]) >= GREY else 0.0, there[k][0]))


def turned(block: str) -> bool:
    """Whether the game itself lays it turned here and there, as stone, sand and earth."""
    state = _json(f"blockstates/{str(block).removeprefix('minecraft:')}").get("variants", {})
    return any(isinstance(v, list) for v in state.values())


def changed(where: str, block: str, to, contrast: float = 1.0) -> dict:
    """{side: ((16, 16, 4), (16, 16))}: the picture, and which texels are of the part with the most color. With every part in its new color. Light and dark stay as far apart as they were, and a shadow stays as much cooler or warmer than the light beside it."""
    there, new, out = parts(block), wanted(where, block, to), {}
    middles = np.array([a for _, a in there])
    for side, art in faces(block).items():
        at = space(art[..., :3])
        near = np.linalg.norm((at[..., None, :] - middles) * (0.42, 2.0, 2.0), axis=-1).argmin(-1)
        made = art.copy()
        for group in dict.fromkeys(w[1] for w in new if w is not None):
            mine = [k for k, w in enumerate(new) if w is not None and w[1] == group]
            color, here = next(w[0] for w in new if w is not None and w[1] == group), np.isin(near, mine)
            if here.any():
                made[here, :3] = _toned(at[here], middles[group], space(color), color, contrast)
        out[side] = made, near == brightest(block)
    return out


def _toned(at: np.ndarray, middle: np.ndarray, goal: np.ndarray, color, contrast: float) -> np.ndarray:
    more = (at[:, 0] - middle[0]) * contrast
    # Close to black or white there is less room: everything comes nearer together, and nothing is cut off
    room = np.where(more > 0, 0.985 - goal[0], goal[0] - 0.05)
    light = goal[0] + np.sign(more) * room * np.tanh(np.abs(more) / np.maximum(room, 1e-3))
    if _full(middle) < GREY or _full(goal) < GREY:       # grey says nothing of warm and cold: as this tool shades every color
        row = space(ramp(color))
        row = row[np.argsort(row[:, 0], kind="stable")]
        return seen(np.stack([light, np.interp(light, row[:, 0], row[:, 1]), np.interp(light, row[:, 0], row[:, 2])], -1))
    full, hue = np.hypot(at[:, 1], at[:, 2]) / _full(middle), np.arctan2(at[:, 2], at[:, 1]) - np.arctan2(middle[2], middle[1])
    full, hue = np.clip(full, 0.25, 1.5) * _full(goal), 0.7 * ((hue + np.pi) % (2 * np.pi) - np.pi) + np.arctan2(goal[2], goal[1])
    return seen(np.stack([light, full * np.cos(hue), full * np.sin(hue)], -1))
