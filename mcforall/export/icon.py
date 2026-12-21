"""A small picture of a model with nothing around it: for the item that places it, and for the icon of the mod."""
import numpy as np

from ..model import ir
from ..preview import render

SIZE = 32
YAW, PITCH = 145.0, 18.0           # from its front, a little to the side and from above
FINER = 6                          # rays per pixel, each way
BRIGHTER = 1.2                     # beside the flat items of the game it would look dull


def picture(e: ir.Entity, size: int = SIZE) -> np.ndarray:
    """(size, size, 4) uint8: the entity as it stands, as large as it fits. A pixel is there when half of it is covered."""
    model = e.model
    clip = model.clips.get(e.moves.get("idle") or e.default_clip or "")    # at rest a wing is often spread, and then the rest gets small
    if not model.cube_count:
        return np.zeros((size, size, 4), np.uint8)
    flags = {b.params["flag"] for b in e.behavior if getattr(b, "params", {}).get("event") == "spawn" and b.params["flag"]}     # as it comes into the world
    camera = render.fit(model, YAW, PITCH, ((clip, 0.0),), fov=20.0)
    dark, light = (np.asarray(render.render(model, camera, (size * FINER,) * 2, clip, 0.0, ground=False, background=(v, v, v), smooth=1, flags=flags), np.float32) for v in (0, 255))
    there = (np.abs(light - dark).max(2) < 128).astype(np.float32)
    small = there.reshape(size, FINER, size, FINER).mean((1, 3))
    color = (dark * there[..., None]).reshape(size, FINER, size, FINER, 3).mean((1, 3)) / np.maximum(small, 1e-6)[..., None]
    out = np.dstack([np.clip(np.round(color * BRIGHTER), 0, 255), np.where(small >= 0.5, 255, 0)]).astype(np.uint8)
    out[out[..., 3] == 0] = 0
    return out
