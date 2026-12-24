"""Screens of a mod. Both games open an ordinary chest; what is in it that nobody can take are items of ours, one for each picture. What is behind it on Java is one large letter in the title."""

import numpy as np

from ..menu import CELL
from ..model import ir
from ..project import Mod
from .files import json_bytes, png_bytes
from .items import _since, definition, item_id, picture_files

WIDE = 32                                              # pixels of the texture of a part of a bar: it is drawn over the edge of its place, up to the next one


def steps(p: ir.MenuPart) -> int:
    """In how many steps a bar fills up: two pixels each."""
    return (CELL * (p.wide if p.way in ("left", "right") else p.high) - 2) // 2


def filled(p: ir.MenuPart, step: int) -> np.ndarray:
    """A bar that is `step` steps full, with the pixel around it that lies between two places."""
    h, w = p.full.shape[:2]
    there = np.zeros((h, w), bool)
    n = step * 2
    there[{"right": np.s_[:, :n], "left": np.s_[:, w - n:], "down": np.s_[:n], "up": np.s_[h - n:]}[p.way]] = True
    return np.pad(np.where(there[..., None], p.full, p.empty), ((1, 1), (1, 1), (0, 0)))


def looks(mod: Mod, menu: ir.Menu) -> tuple[list, dict]:
    """(per part and cell the names of its pictures, or None for nothing, {name: picture})."""
    out, art = [], {}
    for i, p in enumerate(menu.parts):
        own = f"menu.{menu.name}.{i}"
        if p.kind in ("button", "picture"):
            if not isinstance(p.picture, str):
                art[own] = p.picture
            out.append([[own if own in art else item_id(mod, p.picture)]])
        elif p.kind == "bar":
            seen, cells = {}, [[] for _ in p.cells]
            for k in range(steps(p) + 1):
                whole = filled(p, k)
                for cell, (x, y) in zip(cells, p.cells):
                    x, y = (x - p.cells[0][0]) * CELL, (y - p.cells[0][1]) * CELL
                    one = whole[y:y + CELL, x:x + CELL]
                    if not one[..., 3].any():
                        cell.append(None)
                        continue
                    name = seen.setdefault(one.tobytes(), f"{own}.{len(seen)}")
                    art[name] = one
                    cell.append(name)
            out.append(cells)
        else:
            out.append([])
    return out, art


def blank(menu: ir.Menu) -> np.ndarray:
    """What Bedrock players see at a place that is none: the color around it."""
    h, w = menu.art.shape[:2]
    middle = menu.art[17:17 + CELL * menu.rows, 7:169]
    there = middle[middle[..., 3] > 200]
    color = np.median(there[:, :3], axis=0).round().astype(np.uint8) if len(there) else np.full(3, 198, np.uint8)
    return np.dstack([np.broadcast_to(color, (16, 16, 3)), np.full((16, 16), 255, np.uint8)])


def pieces(mod: Mod) -> dict[str, np.ndarray]:
    """Every picture that lies in a screen, by the name of its item. Parts of a bar are 18 pixels large, the rest is as other items."""
    out = {}
    for m in mod.menus.values():
        out |= looks(mod, m)[1] | {f"menu.{m.name}.blank": blank(m)}
    return out


def small(art: np.ndarray) -> np.ndarray:
    """For Bedrock, where a picture stays within its place."""
    return art[1:-1, 1:-1] if len(art) == CELL else art


def menu_files(mod: Mod) -> dict[str, bytes]:
    from .java import _filled, _rule, whole
    if not mod.menus:
        return {}
    files, assets, parts, letters = {}, f"assets/{mod.id}", [], [{"type": "space", "advances": {"\ue000": -8}}]
    for name, art in pieces(mod).items():
        it = ir.Item(name, {"en_us": " "}, small(art))
        files[f"mcforall/items/{name}.json"] = json_bytes(definition(mod, it) | {"hidden": True}, compact=True)
        if len(art) != CELL:
            files |= picture_files(mod, name, art)
            continue
        at = (WIDE - CELL) // 2
        files[f"{assets}/textures/item/{name}.png"] = png_bytes(np.pad(art, ((at, at), (at, at), (0, 0))))
        files[f"{assets}/models/item/{name}.json"] = json_bytes({"parent": "minecraft:item/generated", "textures": {"layer0": f"{mod.id}:item/{name}"}, "display": {"gui": {"scale": [WIDE // 16] * 2 + [1]}}}, compact=True)
        files[f"{assets}/items/{name}.json"] = json_bytes({**({"oversized_in_gui": True} if _since("1.21.6") else {}), "model": {"type": "minecraft:model", "model": f"{mod.id}:item/{name}"}}, compact=True)
    for i, m in enumerate(mod.menus.values()):
        picture, back = chr(0xE100 + i), chr(0xE800 + i)
        files[f"{assets}/textures/menu/{m.name}.png"] = png_bytes(m.art)
        columns = np.flatnonzero(m.art[..., 3].any(0))
        letters[0]["advances"][back] = 8 - int(columns[-1] + 2 if len(columns) else 1)          # the game goes one further than the last column with something in it
        letters.append({"type": "bitmap", "file": f"{mod.id}:menu/{m.name}.png", "height": m.art.shape[0], "ascent": 13, "chars": [picture]})
        shown = looks(mod, m)[0]
        parts.append({"id": f"{mod.id}:{m.name}", "title": m.title, "rows": m.rows, "keeps": m.keeps, "light": m.light, "behind": {"text": "\ue000" + picture + back, "font": f"{mod.id}:menu", "color": "white"},
                      "blank": f"{mod.id}:menu.{m.name}.blank", "slots": [{"at": y * 9 + x, "only": [item_id(mod, n) for n in p.only], "out": p.out} for (x, y), p in m.slots()],
                      "parts": [{"at": [y * 9 + x for x, y in p.cells], "looks": [[n and (n if ":" in n else f"{mod.id}:{n}") for n in cell] for cell in own], "title": None if p.title is None else _filled(mod, p.title), "lore": [_filled(mod, x) for x in p.lore],
                                 "when": p.when and "&".join(whole(mod, w) for w in p.when.split("&")), "value": p.value and (p.value if "." not in p.value else whole(mod, p.value)), "most": p.most if p.most.isdigit() else whole(mod, p.most),
                                 "does": [_rule(mod, b) for b in p.does], "costs": p.costs and [item_id(mod, p.costs[0]), p.costs[1]], "closes": p.closes} for p, own in zip(m.parts, shown) if p.kind != "slot"]})
    files[f"{assets}/font/menu.json"] = json_bytes({"providers": letters})
    files["mcforall/menus.json"] = json_bytes(parts, compact=True)
    return files

