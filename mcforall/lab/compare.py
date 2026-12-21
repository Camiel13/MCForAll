"""Puts the preview next to a photo from the game, from exactly the same camera."""
from pathlib import Path

import numpy as np
from PIL import Image

from ..model import ir
from ..model.pose import on_base
from ..preview.render import fit, render, sheet
from . import lab

EYE = 1.62                                             # a player's eyes above its feet
LIFT = 0.01                                            # GeckoLib draws every entity this much higher
TAG = "mcfa_compare"


def _mask(image: np.ndarray, empty: np.ndarray) -> np.ndarray:
    return np.abs(image.astype(int) - empty.astype(int)).max(-1) > 12


def compare(mod_id: str, entity: ir.Entity, clip: ir.Clip | None, times: list[float], out: Path, yaw: float = 145, pitch: float = 18) -> dict:
    """Pose one entity in the lab at each time, photograph it, and measure how well preview and game overlap."""
    m = entity.model
    shown = on_base(clip, m.clips.get(entity.default_clip))
    w, h = size = (480, 480)
    camera = fit(m, yaw, pitch, [(shown, t) for t in times], fov=70)
    crop = ((lab.SIZE[0] - lab.SIZE[1]) // 2, 0, (lab.SIZE[0] + lab.SIZE[1]) // 2, lab.SIZE[1])
    x, y, z = camera.position
    low = pitch < 0                                    # from below: lift everything, or the ground is in the way
    floor = lab.GROUND + (8 if low else 0)
    lab.command(f"gamemode spectator {lab.VIEWER}",
                f"tp {lab.VIEWER} {x + 0.5:.5f} {y + floor + LIFT - EYE:.5f} {z + 0.5:.5f} {yaw} {pitch}")
    lab.wait_for_view(lambda v: abs(v["player"]["x"] - x - 0.5) < 0.01, "the viewer at its place")
    lab.clear()

    def photo():
        return Image.fromarray(lab.still_frame()).crop(crop).resize(size, Image.Resampling.BOX)
    empty = np.asarray(photo())
    lab.command(f"summon {mod_id}:{entity.name} 0.5 {floor} 0.5 {{NoAI:1b,NoGravity:1b,Silent:1b,Rotation:[0f,0f],Tags:[\"{TAG}\"]}}")
    images, labels, overlap = [], [], []
    for t in times:
        if clip:
            lab.command(f"mcfa pose @e[tag={TAG}] {clip.name} {t}")
        lab.wait_for_view(lambda v: any(e["type"] == f"{mod_id}:{entity.name}" and (not clip or abs(e.get("pose", -1) - t) < 1e-3) for e in v["entities"]),
                          f"{entity.name} at {t:g}s")
        game, drawn = photo(), render(m, camera, size, shown, t, ground=not low)
        a = _mask(np.asarray(game), empty)
        b = _mask(np.asarray(drawn), np.asarray(render(ir.Model("none", m.detail, [], {}, m.texture), camera, size, ground=not low)))
        overlap.append(round(float((a & b).sum() / max(1, (a | b).sum())), 3))
        images += [drawn, game]
        name = f"{clip.name} {t:g}s" if clip else "rest"
        labels += [f"preview  {name}", f"Java client  {name}  overlap {overlap[-1]:.1%}"]
    lab.command(f"kill @e[tag={TAG}]")
    order = [*range(0, len(images), 2), *range(1, len(images), 2)]   # previews on top, photos below
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet([images[i] for i in order], [labels[i] for i in order], len(times)).save(out)
    return {"image": out, "overlap": overlap}
