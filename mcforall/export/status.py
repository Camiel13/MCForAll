"""Status effects of a mod. Neither game knows them, so there is nothing of the game to write: only what the runtime needs, and the picture."""
import zlib

import numpy as np
from PIL import Image

from ..project import Mod
from ..status import CHANGES
from .files import json_bytes, png_bytes
from .geometry import number
from .items import _since


def letter(mod: Mod, name: str) -> str:
    """The letter that its picture has on Bedrock. Every mod has a page of its own in the font, of those that the game leaves empty."""
    return chr((0xE2 + zlib.crc32(mod.id.encode()) % 23) * 256 + [*mod.statuses].index(name))


def status_files(mod: Mod) -> dict[str, bytes]:
    from .java import params
    if not mod.statuses:
        return {}
    out = {f"assets/{mod.id}/textures/status/{s.name}.png": png_bytes(s.picture) for s in mod.statuses.values()}
    out["mcforall/statuses.json"] = json_bytes([{
        "id": f"{mod.id}:{s.name}", "title": s.title, "bad": s.bad, "milk": s.milk, "letter": letter(mod, s.name),
        "changes": [[f"minecraft:{'' if _since('1.21.3') else CHANGES[k][1] + '.'}{a}", number(v), CHANGES[k][2]] for k, v in s.changes.items() for a in CHANGES[k][0]],
        "does": [params(mod, b) for b in s.does]} for s in mod.statuses.values()], compact=True)
    return out


def font_page(mod: Mod) -> dict[str, bytes]:
    """The pictures as letters, 16 by 16 on a page, for the Bedrock pack."""
    if not mod.statuses:
        return {}
    cell = max(16, *(len(s.picture) for s in mod.statuses.values()))
    page = np.zeros((cell * 16, cell * 16, 4), np.uint8)
    for i, s in enumerate(mod.statuses.values()):
        y, x = i // 16 * cell, i % 16 * cell
        page[y:y + cell, x:x + cell] = np.asarray(Image.fromarray(s.picture).resize((cell, cell), Image.Resampling.NEAREST))
    return {f"font/glyph_{ord(letter(mod, next(iter(mod.statuses)))) >> 8:X}.png": png_bytes(page)}
