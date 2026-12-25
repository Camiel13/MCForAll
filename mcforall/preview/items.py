"""Items as they look in a slot of the inventory, and large, beside those of the game that are most like them."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import beside

LARGE, SLOT, OTHER = 192, 36, 64
BACK, DARK, BRIGHT, FLOOR = (198, 198, 198), (55, 55, 55), (255, 255, 255), (139, 139, 139)


def preview_items(mod, names: list, root: Path, of: "dict | None" = None, what: str = "item") -> Path:
    """One sheet with every item: large on the left, and at the size of the game on the right, over a slot and over grass. of: something else with pictures, such as mod.statuses, and `what` that is."""
    rows = [(of or mod.items)[n] for n in names]
    others = [[] if of else beside.items(it.name, it.picture) for it in rows]
    sheet = Image.new("RGB", (LARGE + 150 + 3 * (OTHER + 26) * any(others), len(rows) * (LARGE + 30)), BACK)
    draw = ImageDraw.Draw(sheet)
    for i, it in enumerate(rows):
        top, n = i * (LARGE + 30) + 24, len(it.picture)
        draw.text((6, top - 18), f"{it.name}  {n}x{n}", fill=(20, 20, 20))
        large = Image.fromarray(np.kron(it.picture, np.ones((max(1, LARGE // n),) * 2 + (1,), np.uint8)))
        sheet.paste(Image.new("RGB", large.size, FLOOR), (6, top))
        sheet.paste(large, (6, top), large)
        small = Image.fromarray(it.picture).resize((32, 32), Image.Resampling.NEAREST)
        for k, back in enumerate((FLOOR, (104, 128, 92), (24, 26, 34))):
            x, y = LARGE + 24, top + k * (SLOT + 14)
            draw.rectangle((x - 1, y - 1, x + SLOT, y + SLOT), fill=BRIGHT)
            draw.rectangle((x - 1, y - 1, x + SLOT - 1, y + SLOT - 1), fill=DARK)
            draw.rectangle((x + 1, y + 1, x + SLOT - 1, y + SLOT - 1), fill=back)
            sheet.paste(small, (x + 2, y + 2), small)
        if others[i]:
            draw.text((LARGE + 96, top - 18), "like it in the game:", fill=(20, 20, 20))
        for k, (name, picture) in enumerate(others[i]):
            x, y, one = LARGE + 96 + k % 3 * (OTHER + 26), top + k // 3 * (OTHER + 22), Image.fromarray(picture).resize((OTHER, OTHER), Image.Resampling.NEAREST)
            sheet.paste(Image.new("RGB", one.size, FLOOR), (x, y))
            sheet.paste(one, (x, y), one)
            draw.text((x, y + OTHER + 2), name[:14], fill=(70, 70, 70))
    folder = root / ".mcfa" / "preview"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / (f"{what}_{names[0]}.png" if len(names) == 1 else f"{what.removesuffix('s')}es.png" if of else "items.png")
    sheet.save(out)
    return out
