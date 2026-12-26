"""Blocks: every look from two sides, the way it stands in the world, and as it is in a slot of the inventory."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ..block import layer
from ..model import ir, pieces
from . import beside
from .make import CORNERS, Shot, _save
from .render import sheet

SIZE = 260



def _side(model) -> "np.ndarray | None":
    """The north side of a whole block of one box, as it is in the texture."""
    cubes = [c for b in model.bones for c in b.cubes]
    if len(cubes) != 1 or tuple(cubes[0].size) != (16, 16, 16) or "north" not in cubes[0].uv:
        return None
    u, v, w, h = cubes[0].uv["north"]
    art = model.texture[v:v + h, min(u, u + w):max(u, u + w)]
    return art[:, ::-1] if w < 0 else art


def _wall(name: str, art: np.ndarray) -> Image.Image:
    """Three by three of them, in which a pattern that does not go on shows, over the blocks of the game that are most like it."""
    out = Image.new("RGB", (SIZE, SIZE), (40, 40, 44))
    draw, wide, one = ImageDraw.Draw(out), 192, 46
    out.paste(Image.fromarray(np.tile(art[..., :3], (3, 3, 1))).resize((wide, wide), Image.Resampling.NEAREST), ((SIZE - wide) // 2, 2))
    for k, (other, picture) in enumerate(beside.blocks(name, art)):
        out.paste(Image.fromarray(picture[..., :3]).resize((one, one), Image.Resampling.NEAREST), (6 + k * (one + 4), wide + 6))
        draw.text((6 + k * (one + 4), wide + one + 7), other[:8], fill=(190, 190, 190))
    return out


def preview_texture(block: str, to, root: Path) -> Path:
    """A block of the game, its parts, and what it is in other colors: every side that differs, and a wall of it."""
    from ..model import recolor
    where, images, labels = f"mat.recolor({block!r})", [], []
    before, after = recolor.faces(block), {k: v[0] for k, v in recolor.changed(where, block, to).items()}
    for what, sides in (("in the game", before), ("recolored", after)) if to is not None else (("in the game", before),):
        seen = set()
        for side, art in sides.items():
            if (key := before[side].tobytes()) in seen:
                continue
            seen.add(key)
            art = np.clip(art, 0, 255).round().astype(np.uint8)
            for many in (1, 3) if len(seen) == 1 else (1,):
                size = SIZE // (16 * many) * 16
                picture = Image.fromarray(np.tile(art, (many, many, 1))).resize((size * many, size * many), Image.Resampling.NEAREST)
                out = Image.new("RGB", (SIZE, SIZE), (40, 40, 44))
                out.paste(picture, ((SIZE - size * many) // 2,) * 2, picture)
                images.append(out)
                labels.append(f"{what}, {side}" + (", as a wall" if many > 1 else ""))
        if what == "in the game":
            out = Image.new("RGB", (SIZE, SIZE), (40, 40, 44))
            draw = ImageDraw.Draw(out)
            for k, (share, at) in enumerate(recolor.parts(block)):
                draw.rectangle((10, 10 + k * 40, 60, 42 + k * 40), fill=recolor.shown(at))
                draw.text((70, 20 + k * 40), f"{recolor.shown(at)}  {share:.0%}", fill=(230, 230, 230))
            images.append(out)
            labels.append("its parts")
    folder = root / ".mcfa" / "preview"
    folder.mkdir(parents=True, exist_ok=True)
    return _save(sheet(images, labels, 4), folder / f"texture_{block.removeprefix('minecraft:')}.png")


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
        if not b.joins and not b.corners and (side := _side(b.looks[-1])) is not None:
            images.append(_wall(name, side))
            labels.append(f"a wall of {name}; below: like it in the game")
        slot = Image.new("RGB", (SIZE, SIZE), (139, 139, 139))
        large = Image.fromarray(art).resize((SIZE - 40, SIZE - 40), Image.Resampling.NEAREST)
        slot.paste(large, (20, 20), large)
        images.append(slot)
        labels.append(f"{name} in the inventory")
    folder = root / ".mcfa" / "preview"
    folder.mkdir(parents=True, exist_ok=True)
    return _save(sheet(images, labels, 3 if len(names) == 1 else 6), folder / (f"block_{names[0]}.png" if len(names) == 1 else "blocks.png"))
