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


class Studio:
    """One entity at 0, 0, frozen, with the camera at the place where all of it is in the picture."""

    def __init__(self, mod_id: str, entity: ir.Entity, clip: "ir.Clip | None", times: list[float], yaw: float, pitch: float, size=(480, 480)):
        m, w = entity.model, lab.SIZE
        self.kind, self.clip, self.size = f"{mod_id}:{entity.name}", clip, size
        self.shown = on_base(clip, m.clips.get(entity.default_clip))
        self.camera = fit(m, yaw, pitch, [(self.shown, t) for t in times], fov=70)
        self.crop = ((w[0] - w[1]) // 2, 0, (w[0] + w[1]) // 2, w[1])
        self.low = pitch < 0                           # from below: lift everything, or the ground is in the way
        x, y, z = self.camera.position
        floor = lab.GROUND + (8 if self.low else 0)
        lab.command(f"gamemode spectator {lab.VIEWER}",
                    f"tp {lab.VIEWER} {x + 0.5:.5f} {y + floor + LIFT - EYE:.5f} {z + 0.5:.5f} {yaw} {pitch}")
        lab.wait_for_view(lambda v: abs(v["player"]["x"] - x - 0.5) < 0.01, "the viewer at its place")
        lab.clear()
        self.empty = self.photo()
        lab.command(f"summon {self.kind} 0.5 {floor} 0.5 {{NoAI:1b,NoGravity:1b,Silent:1b,Rotation:[0f,0f],Tags:[\"{TAG}\"]}}")

    def photo(self) -> Image.Image:
        return Image.fromarray(lab.still_frame()).crop(self.crop).resize(self.size, Image.Resampling.BOX)

    def at(self, t: float) -> Image.Image:
        if self.clip:
            lab.command(f"mcfa pose @e[tag={TAG}] {self.clip.name} {t}")
        lab.wait_for_view(lambda v: any(e["type"] == self.kind and (not self.clip or abs(e.get("pose", -1) - t) < 1e-3) for e in v["entities"]),
                          f"{self.kind} at {t:g}s")
        return self.photo()

    def close(self) -> None:
        lab.command(f"mcfa remove @e[tag={TAG}]")


def portrait(mod_id: str, entity: ir.Entity, clip: "ir.Clip | None", times: list[float], yaw: float = 145, pitch: float = 18) -> Image.Image:
    """Photos from the game of one entity, at each time of a clip."""
    studio = Studio(mod_id, entity, clip, times, yaw, pitch, (lab.SIZE[1], lab.SIZE[1]) if len(times) == 1 else (480, 480))
    images = [studio.at(t) for t in times]
    studio.close()
    return images[0] if len(images) == 1 else sheet(images, [f"{clip.name} {t:g}s" if clip else "rest" for t in times], min(4, len(times)))


def compare(mod_id: str, entity: ir.Entity, clip: ir.Clip | None, times: list[float], out: Path, yaw: float = 145, pitch: float = 18) -> dict:
    """Pose one entity in the lab at each time, photograph it, and measure how well preview and game overlap."""
    m, s = entity.model, Studio(mod_id, entity, clip, times, yaw, pitch)
    empty, bare = np.asarray(s.empty), ir.Model("none", m.detail, [], {}, m.texture)
    images, labels, overlap = [], [], []
    for t in times:
        game, drawn = s.at(t), render(m, s.camera, s.size, s.shown, t, ground=not s.low)
        a = _mask(np.asarray(game), empty)
        b = _mask(np.asarray(drawn), np.asarray(render(bare, s.camera, s.size, ground=not s.low)))
        overlap.append(round(float((a & b).sum() / max(1, (a | b).sum())), 3))
        images += [drawn, game]
        name = f"{clip.name} {t:g}s" if clip else "rest"
        labels += [f"preview  {name}", f"Java client  {name}  overlap {overlap[-1]:.1%}"]
    s.close()
    order = [*range(0, len(images), 2), *range(1, len(images), 2)]   # previews on top, photos below
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet([images[i] for i in order], [labels[i] for i in order], len(times)).save(out)
    return {"image": out, "overlap": overlap}
