"""A screen of a mod as players of Java see it, and beside it those of Bedrock."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ..menu import CELL
from .items import BACK, BRIGHT, DARK, FLOOR

BIG = 3                                                # pixels on the sheet for one of the game


def preview_menu(mod, name: str, root: Path) -> Path:
    m = mod.menus[name]
    java, bedrock = _screen(mod, m, True), _screen(mod, m, False)
    w, h = java.width * BIG, java.height * BIG
    sheet = Image.new("RGB", (w * 2 + 36, h + 34), (30, 32, 38))
    draw = ImageDraw.Draw(sheet)
    for x, what, one in ((12, "Java, with its bars at 60%", java), (w + 24, "Bedrock: an ordinary chest, whose edges look a little different", bedrock)):
        draw.text((x, 8), f"{name}: {what}", fill=(235, 235, 235))
        sheet.paste(one.resize((w, h), Image.Resampling.NEAREST), (x, 24))
        for left, top, words in one.info["words"]:         # items of the game have no picture here
            draw.text((x + left * BIG + 2, 24 + top * BIG + 14), words, fill=(40, 40, 40))
    folder = root / ".mcfa" / "preview"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"menu_{name}.png"
    sheet.save(out)
    return out


def _slot(draw, x: int, y: int) -> None:
    draw.rectangle((x, y, x + 17, y + 17), fill=BRIGHT)
    draw.rectangle((x, y, x + 16, y + 16), fill=DARK)
    draw.rectangle((x + 1, y + 1, x + 16, y + 16), fill=FLOOR)


def _screen(mod, m, java: bool) -> Image.Image:
    from ..export.menus import blank, looks, small, steps
    h = 114 + CELL * m.rows
    out = Image.new("RGB", (176, h), (0, 0, 0))
    draw = ImageDraw.Draw(out)
    draw.rounded_rectangle((0, 0, 175, h - 1), 2, fill=BACK, outline=(0, 0, 0))
    draw.line((2, 1, 172, 1), fill=BRIGHT, width=1)
    for y in range(m.rows):
        for x in range(9):
            _slot(draw, 7 + CELL * x, 17 + CELL * y)
    for y in range(4):
        for x in range(9):
            _slot(draw, 7 + CELL * x, h - 83 + CELL * y + (4 if y == 3 else 0))
    if java:
        behind = Image.fromarray(m.art)
        out.paste(behind, (0, 0), behind)
    draw.text((8, 3), m.title["en_us"], fill=(235, 235, 235) if java and m.light else (64, 64, 64))
    draw.text((8, h - 96), "Inventory", fill=(64, 64, 64))
    words, used, (names, art) = [], set(), looks(mod, m)
    for p, own in zip(m.parts, names):
        if p.kind == "slot" or used & set(p.cells):        # of those that share a place, the first
            used |= set(p.cells)
            continue
        used |= set(p.cells)
        k = round(steps(p) * 0.6) if p.kind == "bar" else 0
        for (x, y), all_ in zip(p.cells, own):
            left, top, one = 8 + CELL * x, 18 + CELL * y, all_[k]
            if one is None:
                used.discard((x, y))
                continue
            if ":" in one and one.partition(":")[0] == mod.id:
                picture = mod.items[one.partition(":")[2]].picture
            elif ":" in one:
                draw.rectangle((left, top, left + 15, top + 15), fill=(168, 160, 140))
                words.append((left, top, one.partition(":")[2][:9]))
                continue
            else:
                picture = art[one]
            if len(picture) == CELL:
                left, top, picture = (left - 1, top - 1, picture) if java else (left, top, small(picture))
            elif len(picture) != 16:
                picture = np.asarray(Image.fromarray(picture).resize((16, 16), Image.Resampling.NEAREST))
            image = Image.fromarray(np.ascontiguousarray(picture))
            out.paste(image, (left, top), image)
    if not java:
        for x in range(9):
            for y in range(m.rows):
                if (x, y) not in used:
                    out.paste(Image.fromarray(blank(m)), (8 + CELL * x, 18 + CELL * y))
    out.info["words"] = words
    return out
