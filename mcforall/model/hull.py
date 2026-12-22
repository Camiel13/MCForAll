"""The shape that physics gives to a thing: a few straight boxes around the boxes of its model."""
import numpy as np

from .solid import Solids

MOST = 8            # every box costs time in the game
WASTE = 0.12        # share of empty space that two boxes may gain when they become one
THIN = 1.0          # pixels: nothing is thinner than this


def hull(model, most: int = MOST) -> np.ndarray:
    """(n, 2, 3): the lowest and the highest corner of at most `most` boxes, in pixels. Those that lie against each other become one, first where that adds the least."""
    corners = Solids([b for b in model.bones if b.visible_when is None]).corners()
    boxes = [np.array([c.min(0), c.max(0)]) for c in corners]
    for b in boxes:
        lack = np.maximum(0, THIN - (b[1] - b[0])) / 2
        b[0] -= lack
        b[1] += lack
    while len(boxes) > 1:
        low, high = np.array([b[0] for b in boxes]), np.array([b[1] for b in boxes])
        size = (high - low).prod(1)
        both = (np.maximum(high[:, None], high[None]) - np.minimum(low[:, None], low[None])).prod(2)
        shared = np.maximum(0, np.minimum(high[:, None], high[None]) - np.maximum(low[:, None], low[None])).prod(2)
        more = both - (size[:, None] + size[None] - shared)
        more[np.tril_indices(len(boxes))] = np.inf
        i, k = np.unravel_index(int(np.argmin(np.round(more, 3))), more.shape)
        if len(boxes) <= most and more[i, k] > WASTE * both[i, k]:
            break
        one = np.array([np.minimum(low[i], low[k]), np.maximum(high[i], high[k])])
        boxes = [b for n, b in enumerate(boxes) if n not in (i, k)] + [one]
    return np.array(sorted(boxes, key=lambda b: tuple(np.round(np.concatenate(b), 3)))).reshape(-1, 2, 3)


def body(entity, behavior) -> dict:
    """What the runtime needs besides the settings of `behavior.body`: its boxes (middle and half its size) and its hook, in blocks from the middle of the hitbox, as an entity that looks south."""
    p, up = behavior.params, entity.height / 2
    boxes, hook = None, None
    if p["size"]:
        boxes = [[0.0, 0.0, 0.0, *(v / 2 for v in p["size"])]]
    elif p["shape"] == "model":
        boxes = []
        for low, high in hull(entity.model):
            (x, y, z), half = (low + high) / 32, (high - low) / 32
            boxes.append([x, y - up, -z, *half])
    if p["hang"]:
        x, y, z = next(b.locators[p["hang"]] for b in entity.model.bones if p["hang"] in b.locators)
        hook = [x / 16, y / 16 - up, -z / 16]
    axis = p["axis"] and [p["axis"][0], p["axis"][1], -p["axis"][2]]
    return {"boxes": boxes and [[round(float(v), 4) + 0.0 for v in b] for b in boxes], "hook": hook and [round(float(v), 4) + 0.0 for v in hook], "axis": axis}
