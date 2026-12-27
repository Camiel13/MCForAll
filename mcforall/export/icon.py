"""A small picture of a model with nothing around it: for the item that places it, and for the icon of the mod."""
import io

import numpy as np
from PIL import Image

from ..errors import McfaError
from ..kept import kept
from ..model import ir, tones
from ..preview import render
from .files import png_bytes

SIZE = 32
LARGE = 128                         # for the mod itself
YAW, PITCH = 145.0, 18.0           # from its front, a little to the side and from above
CORNER = 135.0, 30.0               # as the game shows a block in a slot
COLORS = 20                         # of the game have 6 to 16 on a quarter of the pixels
OUTLINE = (0.5, 0.74)              # how light the rim is below and to the right, and above and to the left
FINER = 6                          # rays per pixel, each way; 3 for a large one
BRIGHTER = 1.2                     # beside the flat items of the game it would look dull


def picture(e: ir.Entity, size: int = SIZE) -> np.ndarray:
    """(size, size, 4) uint8: the entity as it stands, as large as it fits. A pixel is there when half of it is covered."""
    clip = e.model.clips.get(e.moves.get("idle") or e.default_clip or "")  # at rest a wing is often spread, and then the rest gets small
    return still(e.model, size, clip, {b.params["flag"] for b in e.behavior if getattr(b, "params", {}).get("event") == "spawn" and b.params["flag"]})   # as it comes into the world


def still(model: ir.Model, size: int = SIZE, clip=None, flags=(), roll: float = 0, block: bool = False) -> np.ndarray:
    """A picture of a model as in `picture`. block: as the game shows a block: from a corner, and without an outline. roll: degrees that it leans to the right, for a tool that is held by its lower left corner."""
    looks = [model.bones, model.texture, model.glow, clip and (clip.length, clip.loop, clip.tracks, clip.lights)]
    return kept("still", (looks, size, sorted(flags), roll, block), lambda: _still(model, size, clip, flags, roll, block))


def _still(model: ir.Model, size: int, clip, flags, roll: float, block: bool) -> np.ndarray:
    if not model.cube_count:
        return np.zeros((size, size, 4), np.uint8)
    finer = FINER if size <= SIZE else 3
    camera = render.fit(model, *(CORNER if block else (YAW, PITCH)), ((clip, 0.0),), fov=20.0)
    dark, there = (a.astype(np.float32) for a in render.raster(model, camera, (size * finer,) * 2, clip, background=(0, 0, 0), flags=set(flags)))
    if roll:
        dark, there = _leaning(dark, there, roll)
    small = there.reshape(size, finer, size, finer).mean((1, 3))
    color = (dark * there[..., None]).reshape(size, finer, size, finer, 3).mean((1, 3)) / np.maximum(small, 1e-6)[..., None]
    out = np.dstack([np.clip(np.round(color * BRIGHTER), 0, 255), np.where(small >= 0.5, 255, 0)]).astype(np.uint8)
    out[out[..., 3] == 0] = 0
    return out if block or size > SIZE else outlined(out)


def outlined(art: np.ndarray) -> np.ndarray:
    """A picture of a model in few colors and with a dark rim in its own color, so that it goes with the drawn pictures of the game and stands out in a slot."""
    there = art[..., 3] > 0
    if not there.any():
        return art
    out, around = art.copy(), np.pad(there, 1)
    under, over = ~around[2:, 1:-1] | ~around[1:-1, 2:], ~around[:-2, 1:-1] | ~around[1:-1, :-2]
    core = np.pad(there & ~under & ~over, 1)
    held = core[2:, 1:-1] | core[:-2, 1:-1] | core[1:-1, 2:] | core[1:-1, :-2]          # what is so thin that it is all rim stays itself on the side of the light
    color = tones.few(art[..., :3].astype(float), COLORS, there)
    dark = np.where(under, OUTLINE[0], np.where(over & held, OUTLINE[1], 1.0))
    out[..., :3] = np.round(np.where(there[..., None], color * dark[..., None], 0))
    return out


def _leaning(color: np.ndarray, there: np.ndarray, roll: float) -> tuple[np.ndarray, np.ndarray]:
    """The same picture turned to the right, and as large as fits."""
    side = len(there)
    whole = Image.fromarray(np.dstack([np.clip(color, 0, 255), there * 255]).astype(np.uint8)).rotate(-roll, Image.Resampling.NEAREST, expand=True)
    left, top, right, bottom = whole.getchannel("A").getbbox()
    room = max(right - left, bottom - top)
    out = Image.new("RGBA", (room, room))
    out.paste(whole.crop((left, top, right, bottom)), ((room - right + left) // 2, (room - bottom + top) // 2))
    turned = np.asarray(out.resize((side, side), Image.Resampling.NEAREST), np.float32)
    return turned[..., :3], turned[..., 3] / 255


def mod_icon(mod) -> "bytes | None":
    """The picture of the whole mod, for the list of mods on Java and the list of packs on Bedrock: `icon` in mcfa.toml, or its first entity."""
    if not hasattr(mod, "_icon"):
        mod._icon = _mod_icon(mod)
    return mod._icon


def _mod_icon(mod) -> "bytes | None":
    icon, names = mod.about.icon, list(mod.entities)
    if icon and icon.endswith(".png"):
        path = mod.root / icon
        if not path.is_file():
            raise McfaError("mcfa.toml", f"icon {icon!r} does not exist", "give the path of a .png from the folder of the project, or the name of an entity")
        with Image.open(io.BytesIO(path.read_bytes())) as image:
            if image.width != image.height or not 16 <= image.width <= 1024:
                raise McfaError("mcfa.toml", f"icon {icon!r} is {image.width}x{image.height} pixels", "make it square, 16 to 1024 pixels")
            return png_bytes(np.asarray(image.convert("RGBA")))
    if icon and icon not in names:
        raise McfaError("mcfa.toml", f"icon {icon!r} is no entity of this mod", f"use {' or '.join(names) or 'a .png'}, or the path of a .png")
    if names:
        return png_bytes(picture(mod.entities[icon or names[0]], LARGE))
    if not mod.items:
        return None
    art = next(iter(mod.items.values())).picture
    return png_bytes(np.kron(art, np.ones((max(1, LARGE // len(art)),) * 2 + (1,), np.uint8)))
