"""Screens of a mod: places for items, buttons, pictures and bars, for `mod.menu(...)`. A machine shows how far it is, a shop has buttons, a bag keeps things.

`mod.menu("mill", menu.slot(2, 1), menu.bar(4, 1, "work", look="arrow"), menu.slot(6, 1, out=True), rows=3)`, and then `mod.block("mill", ..., holds="mill")`, or `opens="mill"` in item.on, block.on, rule.on, behavior.on
and behavior.choice. A screen has 9 columns, 0 to 8 from the left, and 1 to 6 rows, 0 at the top; what a player carries is below it. The server does all of it, so players of Java and Bedrock get the same.
"""
import re

import numpy as np

from .behavior import NAME, SHARED, _filled, _names, _shared
from .errors import McfaError
from .model.ir import MenuPart

CELL = 18                                              # pixels from one place to the next
WAYS = ("right", "left", "up", "down")
UNLIT = (108, 108, 108)                                # of an arrow and a flame: a little darker than in a furnace, for on Bedrock they lie in the grey of a slot
LOOKS = ("bar", "arrow", "flame")
FLAME = ("................", "................", "...1.......1....", "...21...1..21...", "....2...2...2...", "...12..12..12...", "..123..13..231..", "..13..123..132..",
         ".123..134..1231.", ".134..134...341.", ".1341.1431..341.", "..143..143.1431.", "..143..143.143..", ".1343.1343.1343.", ".2343.2343.2343.", "................")      # 1 is its edge, 4 its white heart


def _cells(where: str, x, y, wide=1, high=1) -> list:
    if not all(type(v) is int for v in (x, y, wide, high)) or not (0 <= x and 0 <= y and wide >= 1 and high >= 1 and x + wide <= 9 and y + high <= 6):
        raise McfaError(where, f"x={x!r}, y={y!r}, wide={wide!r}, high={high!r} is not possible", "use columns 0 to 8 and rows 0 to 5; it may not stick out")
    return [(x + i, y + k) for k in range(high) for i in range(wide)]


def _said(where: str, title, lore, when) -> dict:
    return {"title": None if title is None else _filled(where, "title", title, 80), "lore": [_filled(where, "lore", line, 80) for line in ([lore] if isinstance(lore, (str, dict)) else lore)],
            "when": _shared(where, when, None, None, True)["when"]}


def slot(x: int, y: int, wide: int = 1, high: int = 1, only=(), out: bool = False) -> MenuPart:
    """A place for an item, or a field of them: `menu.slot(1, 0, wide=3, high=3)`.

    x, y: its column, 0 to 8, and its row, 0 at the top. wide, high: of a field. only: what can lie there, names and tags: `only=("coal", "#logs")`. out: players and hoppers only take from it; what a machine makes comes there."""
    where = "menu.slot"
    cells = _cells(where, x, y, wide, high)
    if out and only:
        raise McfaError(where, "nobody can put something in a place with out=True", "leave out only=")
    return MenuPart("slot", cells, only=_names(where, only, own=True), out=bool(out))


def button(x: int, y: int, picture, title, *does, lore=(), costs=None, when: "str | None" = None, closes: bool = False) -> MenuPart:
    """A button: a picture that does something when a player clicks or taps it. `menu.button(4, 1, "diamond", "Buy a diamond", rule.on("clicked", drop="diamond"), costs=("emerald", 3))`.

    x, y: its column and row. picture: `item.draw(...)`, a Model, the path of a .png, or the name of an item of the game or of this mod, which then looks like that item. title: its name, that players see when they point at it, with numbers when you like, as in rule.board. does:
    `rule.on("clicked", ...)`, as many as you like: all that a rule can do, for who clicked. With a block, effects and commands are at that block. lore: lines below the name. costs: an item, or `("emerald", 3)`: it is taken, and who has less can click but
    nothing happens. when: only there while this holds: `when="score.level>=3"`. Of parts at the same place the first one that holds is there. closes: the screen closes after it."""
    where = "menu.button"
    for b in does:
        if getattr(b, "type", None) != "mcforall:rule" or b.params["event"] != "clicked":
            raise McfaError(where, f"{getattr(b, 'type', b)!r} is not what a click does", 'use rule.on("clicked", ...)')
    if not does and not closes:
        raise McfaError(where, "nothing happens when somebody clicks it", 'give rule.on("clicked", ...), or closes=True; menu.picture is something to look at')
    if costs is not None:
        name, count = (costs, 1) if isinstance(costs, str) else costs if isinstance(costs, (tuple, list)) and len(costs) == 2 else (None, 0)
        if not isinstance(name, str) or name[:1] == "#" or type(count) is not int or not 1 <= count <= 2304:
            raise McfaError(where, f"costs={costs!r} is not possible", 'use one item, "emerald", or with how many: ("emerald", 3)')
        costs = [_names(where, name, own=True)[0], count]
    return MenuPart("button", _cells(where, x, y), picture=picture, does=list(does), costs=costs, closes=bool(closes), **_said(where, title, lore, when))


def picture(x: int, y: int, picture, title=None, lore=(), when: "str | None" = None) -> MenuPart:
    """Something to look at, with words for who points at it: `menu.picture(8, 0, "clock", "Left: {time world.left}")`.

    x, y, picture, title, lore, when: as in menu.button. The numbers in it are as they are now, also while the screen is open. Without a title nothing appears when somebody points at it."""
    where = "menu.picture"
    return MenuPart("picture", _cells(where, x, y), picture=picture, **_said(where, title, lore, when))


def bar(x: int, y: int, shows: str, most: "int | str" = 100, color: str = "#6fc23a", wide: int = 1, high: int = 1, way: str = "right", look: str = "bar", title=None, lore=(), when: "str | None" = None,
        full=None, empty=None) -> MenuPart:
    """Something that fills up: `menu.bar(3, 1, "work", look="arrow", wide=2)`, `menu.bar(0, 0, "score.mana", 20, "#3f7de0", high=3, way="up")`.

    x, y: the column and row of its upper left place. shows: "work", how far a machine is; "fuel", how much of its fuel is left (needs `fuel=` of mod.block); or a number, "score.mana", "team.points" or "world.left". most: with how much of a number it is full, or the name of a number.
    color: of the full part. wide, high: over how many places it goes. way: to where it fills: right, left, up or down. look: "bar", "arrow" as in a furnace, or "flame", that burns down with way="up".
    title, lore, when: as in menu.picture. full, empty: pictures of your own instead, both of them, `item.draw(...)` of at most 18 pixels less 2 per place: 16 for one, 34 for two."""
    where = "menu.bar"
    if not isinstance(shows, str) or shows not in ("work", "fuel") and not re.fullmatch(rf"{SHARED}{NAME}", shows):
        raise McfaError(where, f"shows={shows!r} is not possible", 'use "work", "fuel", or a number such as "score.mana"')
    if not (type(most) is int and most > 0) and not (isinstance(most, str) and re.fullmatch(rf"{SHARED}{NAME}", most)):
        raise McfaError(where, f"most={most!r} is not possible", 'use a whole number above 0, or the name of a number such as "score.most_mana"')
    if way not in WAYS or look not in LOOKS:
        raise McfaError(where, f"way={way!r}, look={look!r} is not possible", f"way: {', '.join(WAYS)}; look: {', '.join(LOOKS)}")
    if (full is None) != (empty is None):
        raise McfaError(where, "it has one picture of its own", "give both full= and empty=")
    cells = _cells(where, x, y, wide, high)
    size = (high * CELL - 2, wide * CELL - 2)
    pictures = _drawn(where, size, color, look, way) if full is None else _own(where, size, full, empty)
    return MenuPart("bar", cells, value=shows, most=str(most), way=way, wide=wide, high=high, full=pictures[0], empty=pictures[1], **_said(where, title, lore, when))


def _own(where: str, size: tuple, full, empty) -> tuple:
    """Two pictures in the middle of the places that they have, moved alike."""
    from .item import Picture
    if not isinstance(full, Picture) or not isinstance(empty, Picture) or full.art.shape != empty.art.shape:
        raise McfaError(where, "full and empty are not two pictures of the same size", "use item.draw(...) for both, with as many rows and columns")
    there = (full.art[..., 3] > 0) | (empty.art[..., 3] > 0)
    rows, columns = np.flatnonzero(there.any(1)), np.flatnonzero(there.any(0))
    if not len(rows) or rows[-1] - rows[0] >= size[0] or columns[-1] - columns[0] >= size[1]:
        raise McfaError(where, "its pictures do not fit", f"they have {size[1]} x {size[0]} pixels here: draw them smaller, or give it more places with wide= and high=")
    out = []
    for art in (full.art, empty.art):
        cut = art[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]
        whole = np.zeros((*size, 4), np.uint8)
        y, x = (size[0] - cut.shape[0]) // 2, (size[1] - cut.shape[1]) // 2
        whole[y:y + cut.shape[0], x:x + cut.shape[1]] = cut
        out.append(whole)
    return tuple(out)


def _drawn(where: str, size: tuple, color: str, look: str, way: str) -> tuple:
    """(full, empty), drawn as the screens of the game do: a bar is a tube with a dark line around it and a light one on it, an arrow is flat with a shadow below it, and a flame has three tongues."""
    from .fx.effect import _rgba
    from .model.tones import ramp
    h, w = size
    base = np.array(_rgba(where, color)[:3], float) * 255
    line, dark, shade, middle, light, bright = ramp(base)
    full, empty = np.zeros((h, w, 4)), np.zeros((h, w, 4))
    if look == "bar":
        along = way in ("right", "left")
        length, thick = (w, h) if along else (h, w)
        rows = np.arange(thick) - max(0, (thick - 8) // 2 if thick <= 16 else 3)            # eight pixels thick in one place, and thicker over more of them
        deep = thick - 2 * max(0, (thick - 8) // 2 if thick <= 16 else 3)
        there = (rows >= 0) & (rows < deep)
        tone = np.select([rows == 1, rows == 2, rows >= deep - 2], [5, 4, 2], 3)
        for art, tones, edge in ((full, np.array([line, dark, shade, base, light, bright]), line * 0.45), (empty, ramp(base * 0.30 + 12)[[0, 0, 1, 1, 2, 2]], line * 0.35)):
            tube = np.zeros((thick, length, 4))
            tube[there] = np.append(edge, 255)
            inner = there & (rows > 0) & (rows < deep - 1)
            tube[inner, 1:-1, :3] = tones[tone[inner]][:, None]
            tube[there & ((rows == 0) | (rows == deep - 1)), :1] = tube[there & ((rows == 0) | (rows == deep - 1)), -1:] = 0         # its corners are round
            art[:] = tube if along else tube.transpose(1, 0, 2)
    elif look == "arrow":
        length, half = (w, h / 2) if way in ("right", "left") else (h, w / 2)
        head = min(8, half)
        along, across = np.arange(length) + 0.5, np.abs(np.arange(round(half * 2)) + 0.5 - half)
        inside = np.where(along[:, None] < length - head, across[None] < 2, across[None] < (length - along[:, None]) * half / head)
        inside = {"right": inside.T, "left": inside[::-1].T, "down": inside, "up": inside[::-1]}[way]
        around = np.pad(inside, 1)
        below = inside & ~(around[2:, 1:-1] & around[2:, 2:])
        full[inside], full[below], empty[inside] = (*base, 255), (*base * 0.45, 255), (*UNLIT, 255)
    else:
        rows, columns = ((np.arange(n) - (n - n // 16 * 16) // 2) // (n // 16) for n in (h, w))
        flame = np.array([[0 if c == "." else int(c) for c in row] for row in FLAME])
        tone = flame[np.clip(rows, 0, 15)][:, np.clip(columns, 0, 15)] * (np.isin(rows, range(16))[:, None] & np.isin(columns, range(16))[None])
        full[..., :3], full[..., 3] = np.array([line, shade, middle, light, bright])[tone], 255 * (tone > 0)
        empty[tone > 0] = (*UNLIT, 255)
        full[tone == 0] = 0
    return tuple(np.clip(a, 0, 255).round().astype(np.uint8) for a in (full, empty))


def _panel(where: str, rows: int, color: "str | None", parts: list) -> np.ndarray:
    """What is behind it on Java: the screen of a chest without the places that are not used. (17 + 18 * rows, 176, 4)."""
    from .fx.effect import _rgba
    h = 17 + CELL * rows
    base = np.array(_rgba(where, color)[:3], float) * 255 if color else np.full(3, 198.0)
    art = np.full((h, 176, 4), 255, np.uint8)
    art[..., :3] = base
    if color:                                          # over the whole upper part, with the edge of the game around it
        art[:2, 3:-3, :3] = art[3:, :3, :3] = np.minimum(255, base + 57)
        art[3:, -3:, :3] = base * 0.45
        art[0], art[:, 0], art[:, -1] = (0, 0, 0, 255), (0, 0, 0, 255), (0, 0, 0, 255)
        art[0, :2] = art[1, 0] = art[0, -3:] = art[1, -2:] = art[2, -1] = 0
        art[1, 1] = art[1, -3] = art[2, -2] = (0, 0, 0, 255)
    else:
        art[:16] = art[:, :7] = art[:, 169:] = 0
    dark, bright, floor = (np.clip(v, 0, 255) for v in ((55, 55, 55), (255, 255, 255), (139, 139, 139))) if not color else (base * 0.35, np.minimum(255, base * 1.2 + 40), base * 0.65)
    for x, y in (c for p in parts if p.kind == "slot" for c in p.cells):
        x, y = 7 + CELL * x, 17 + CELL * y
        art[y:y + 18, x:x + 18, :3] = floor
        art[y, x:x + 17, :3] = art[y:y + 17, x, :3] = dark
        art[y + 17, x + 1:x + 18, :3] = art[y + 1:y + 18, x + 17, :3] = bright
    # What can be clicked stands out of the screen, as buttons of the game do. Not where nothing may be left at some moment
    face = np.full(3, 152.0) if not color else np.minimum(255, base * 0.9 + 34)
    for x, y in {c for p in parts if p.kind == "button" for c in p.cells if any(q.when is None for q in parts if c in q.cells)}:
        x, y = 7 + CELL * x, 17 + CELL * y
        art[y:y + 18, x:x + 18] = (*np.clip(base * 0.12, 0, 255), 255)
        art[y + 1:y + 17, x + 1:x + 17, :3] = face * 0.62
        art[y + 1:y + 16, x + 1:x + 16, :3] = np.minimum(255, face * 1.25 + 24)
        art[y + 2:y + 16, x + 2:x + 16, :3] = face
    if color:                                          # and it ends above what the player carries, which keeps the grey of the game
        art[-1, 1:-1, :3] = base * 0.45
    return art
