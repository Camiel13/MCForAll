"""Blocks: every look from two sides, the way it stands in the world, and as it is in a slot of the inventory."""
from pathlib import Path

from PIL import Image

from ..block import layer
from ..model import ir, pieces
from .make import CORNERS, Shot, _save
from .render import sheet

SIZE = 260


def preview_blocks(mod, names: list, root: Path) -> Path:
    """One sheet: per block a picture of each stage, one from behind, and its item."""
    images, labels = [], []
    for name in names:
        b, art = mod.blocks[name], mod.items[name].picture
        for i, m in enumerate(b.looks):
            e = ir.Entity(name, m, 1, 1, None, 0, None, [])
            for k in (0, 1) if len(b.looks) == 1 else (0,):
                images.append(Shot().draw(e, *CORNERS[k], SIZE))
                labels.append(f"{b.file(i)}, {('front', 'back')[k]}" + (f", light {b.light[i]}" if b.light[i] else "") + (", you can look through it" if layer(b.looks) == "translucent" else ""))
        if b.joins:                                        # alone, at an end, around a corner, in the middle
            for sides in ((), ("east",), ("north", "west"), pieces.SIDES):
                e = ir.Entity(name, pieces.beside(b.joins, sides), 1, 1, None, 0, None, [])
                images.append(Shot().draw(e, *CORNERS[0], SIZE))
                labels.append(f"{name}, joined to {', '.join(sides) or 'nothing'}")
        for m, what in zip(b.corners, ("outer", "inner")):
            images.append(Shot().draw(ir.Entity(name, m, 1, 1, None, 0, None, []), *CORNERS[0], SIZE))
            labels.append(f"{name}, {what} corner")
        slot = Image.new("RGB", (SIZE, SIZE), (139, 139, 139))
        large = Image.fromarray(art).resize((SIZE - 40, SIZE - 40), Image.Resampling.NEAREST)
        slot.paste(large, (20, 20), large)
        images.append(slot)
        labels.append(f"{name} in the inventory")
    folder = root / ".mcfa" / "preview"
    folder.mkdir(parents=True, exist_ok=True)
    return _save(sheet(images, labels, 3 if len(names) == 1 else 6), folder / (f"block_{names[0]}.png" if len(names) == 1 else "blocks.png"))
