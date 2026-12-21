"""The images and scene files that `mcfa preview` writes."""
from pathlib import Path

import numpy as np

from ..export.files import json_bytes, png_bytes
from ..model import ir
from ..model.pose import on_base
from .render import Camera, fit, render, sheet

# The entity looks south, so a camera that looks north (yaw 180) sees its front.
SIDES = [("front", 180, 8), ("right side", -90, 8), ("back", 0, 8), ("left side", 90, 8), ("above", 145, 40), ("below", -35, -40)]


def preview(entity: ir.Entity, root: Path, clip: str | None = None, times=None, frames: int = 8, flags=None) -> list[Path]:
    """Write the scene export, a sheet with every side, and a contact sheet per clip."""
    out, scene = root / ".mcfa" / "preview", root / ".mcfa" / "scene"
    out.mkdir(parents=True, exist_ok=True)
    scene.mkdir(parents=True, exist_ok=True)
    (scene / f"{entity.name}.png").write_bytes(png_bytes(entity.model.texture))
    if entity.model.glow is not None:
        (scene / f"{entity.name}_glow.png").write_bytes(png_bytes(entity.model.glow))
    (scene / f"{entity.name}.json").write_bytes(json_bytes(ir.scene_dict(entity, f"{entity.name}.png", f"{entity.name}_glow.png")))
    m, written = entity.model, []
    if clip is None and times is None:
        images = [render(m, fit(m, yaw, pitch), (360, 360), ground=pitch > 0, flags=flags) for _, yaw, pitch in SIDES]
        written.append(_save(sheet(images, [s[0] for s in SIDES], 3), out / f"{entity.name}_sides.png"))
        if flags is None:
            for flag in m.flags:
                flag_images = [render(m, fit(m, yaw, pitch), (360, 360), ground=pitch > 0, flags={flag}) for _, yaw, pitch in SIDES]
                written.append(_save(sheet(flag_images, [f"{s[0]} ({flag})" for s in SIDES], 3), out / f"{entity.name}_{flag}.png"))
    base = m.clips.get(entity.default_clip)
    for c in [m.clips[clip]] if clip else m.clips.values():
        c = on_base(c, base)
        at = list(times) if times else [c.length * i / frames for i in range(frames)]
        # One camera that holds the whole clip, so movement between frames is real movement
        camera = fit(m, 145, 18, [(c, float(t)) for t in (*at, *np.linspace(0, c.length, 9))])
        images = [render(m, camera, (300, 300), c, t, flags=flags) for t in at]
        written.append(_save(sheet(images, [f"{c.name} {t:.2f}s" for t in at], min(4, len(at))), out / f"{entity.name}_{c.name}.png"))
    return written


def preview_effect(name: str, effect, root: Path, times=None) -> Path:
    """A sheet of an effect over time, by day and by night. A blast is seen from in front, anything else from its side."""
    import math
    from .effects import frames
    out = root / ".mcfa" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    if effect.bolt and not effect.emitters:                            # such as the lightning of the game itself: nothing to draw
        return None
    last = effect.lasts()
    times = sorted(times) if times else [0.05, 0.1, 0.2, 0.4, last * 0.35, last * 0.7] if effect.blast or effect.shake else [last * k / 6 for k in (0.4, 1, 2, 3, 4.5, 5.6)]
    biggest = max((v for e in effect.emitters for _, v in e.size), default=0)
    reach = max([0.8] + [                              # a few small sparks may fly out of the picture
        abs(e.ahead) + e.area + max(v for _, v in e.size) * 0.6 + e.speed[1] * e.life[1] / (1 + e.drag * e.life[1] * 0.5)
        for e in effect.emitters if max(v for _, v in e.size) >= biggest * 0.25
    ] + [abs(piece[1]) for e in effect.emitters for line in e.paths for piece in line])
    fov = 50.0
    if effect.blast or effect.shake:                   # a blast or a bolt
        origin = (0.0, 0.5, 0.0)
        target = np.array([0.0, max(0.8, reach * 0.3), 0.0])
        eye = np.array([0.0, max(0.8, reach * 0.45), -max(2.2, reach * 2.1)])
        kw = {"origin": origin, "forward": (0, 1, 0), "mark_origin": True}
    else:
        origin = (0.0, 1.5 if reach < 2.5 else 2.2, 0.0)
        target = np.array([0.0, origin[1], reach * 0.45])
        dist = max(2.2, reach * 1.15)
        eye = target + np.array([dist, max(0.35, reach * 0.22), 0.0])
        kw = {"origin": origin, "mark_origin": True}
    delta = target - eye
    yaw = math.degrees(math.atan2(-delta[0], delta[2]))
    pitch = math.degrees(-math.atan2(delta[1], math.hypot(delta[0], delta[2])))
    view = Camera(tuple(float(v) for v in eye), yaw, pitch, fov)
    images = [i for day in (1.0, 0.12) for i in frames(effect, times, view, (360, 250), world_light=day, **kw)]
    return _save(sheet(images, [f"{name} {t:.2f}s{night}" for night in ("", " at night") for t in times], 3), out / f"effect_{name}.png")


def _save(image, path: Path) -> Path:
    image.save(path)
    return path
