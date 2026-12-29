"""The images and scene files that `mcfa preview` writes."""
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from PIL import Image

from ..check.overlap import buried, find, moments
from ..export.files import json_bytes, png_bytes
from ..model import ir
from ..errors import McfaError
from ..model.lively import shown
from ..model.parts import branches, one_side
from ..model.pose import Surface, bone_matrices, looking, on_base
from ..model.solid import Solids
from .render import TRAILS, Camera, dots, fit, render, sheet, skeleton, to_world, trail, visible_bones

# The entity looks south, so a camera that looks north (yaw 180) sees its front.
SIDES = [("front", 180, 8), ("right side", -90, 8), ("back", 0, 8), ("left side", 90, 8), ("above", 145, 40), ("below", -35, -40)]


@dataclass
class Shot:
    """How to draw a model. close: only these bones and what is below them (`only`: without what is below). view: yaw and pitch of the camera instead of every
    side. plain: grey. outline: only its shadow, large and as it is from far. bones: pivots and names on top. look: how far the head is turned, yaw and pitch. overlap: red where a part is inside another. variant: how that one looks. They combine."""
    close: tuple = ()
    view: "tuple[float, float] | None" = None
    plain: bool = False
    bones: bool = False
    look: "tuple[float, float] | None" = None
    overlap: bool = False
    flags: "set | None" = None
    only: bool = False
    outline: bool = False
    variant: str = ""

    @property
    def name(self) -> str:
        """What sets its files apart from those without options."""
        words = [*([self.variant] if self.variant else []), *self.close, *(["view"] if self.view else []), *(["plain"] if self.plain else []), *(["bones"] if self.bones else []),
                 *(["look"] if self.look else []), *(["overlap"] if self.overlap else []), *(["outline"] if self.outline else [])]
        return "".join(f"_{w}" for w in words)

    def focus(self, model: ir.Model) -> "set | None":
        return (set(self.close) if self.only else below(model, self.close)) if self.close else None

    def pose(self, entity: ir.Entity, clip: "ir.Clip | None") -> "ir.Clip | None":
        return looking(clip, entity.look, *self.look) if self.look else clip

    def draw(self, entity: ir.Entity, yaw: float, pitch: float, size: int, clip=None, t: float = 0.0, moments=None) -> Image.Image:
        """moments: other (clip, time) moments that the same camera has to hold."""
        m, focus, clip = entity.model, self.focus(entity.model), self.pose(entity, clip)
        moments = [(self.pose(entity, c), at) for c, at in moments] if moments else [(clip, t)]
        camera = fit(m, yaw, pitch, moments, bones=focus)
        if self.outline:
            return _shadow(m, camera, size, clip, t, focus)
        image = render(m, camera, (size, size), clip, t, ground=pitch > 0, flags=self.flags, plain=self.plain, focus=focus)
        if self.overlap:
            image = dots(image, camera, to_world(buried(entity, clip, [t], focus if self.only else None)[0]))
        return skeleton(image, m, camera, clip, t, focus) if self.bones else image


def _shadow(m: ir.Model, camera: Camera, size: int, clip, t: float, focus) -> Image.Image:
    """The shape alone, black on white, and in the corner once more at a sixth of the size, as from a distance."""
    from .render import layers
    if focus is not None:
        m = replace(m, bones=[b if b.name in focus else replace(b, cubes=[]) for b in m.bones])
    _, near = layers(m, camera, (size * 2, size * 2), clip, t, ground=False)
    image = Image.fromarray(np.where(near > 0, 24, 240).astype(np.uint8)).resize((size, size), Image.Resampling.BOX)
    image.paste(image.resize((size // 6, size // 6), Image.Resampling.BOX), (size - size // 6 - 4, size - size // 6 - 4))
    return image.convert("RGB")


def below(model: ir.Model, names) -> set[str]:
    """These bones and everything that hangs on them."""
    out = set(names)
    for b in model.bones:                              # parents come first
        if b.parent in out:
            out.add(b.name)
    return out


def preview(entity: ir.Entity, root: Path, clip: str | None = None, times=None, frames: int = 8, shot: Shot = Shot()) -> list[Path]:
    """Write the scene export, a sheet with every side, and a contact sheet per clip. With options in `shot` and no clip: only the sides."""
    out, scene = root / ".mcfa" / "preview", root / ".mcfa" / "scene"
    out.mkdir(parents=True, exist_ok=True)
    scene.mkdir(parents=True, exist_ok=True)
    (scene / f"{entity.name}.png").write_bytes(png_bytes(entity.model.texture))
    if entity.model.glow is not None:
        (scene / f"{entity.name}_glow.png").write_bytes(png_bytes(entity.model.glow))
    (scene / f"{entity.name}.json").write_bytes(json_bytes(ir.scene_dict(entity, f"{entity.name}.png", f"{entity.name}_glow.png"), compact=False))
    m, written = entity.model, []
    if clip is None and times is None:
        if shot.overlap and not (shot.close or shot.view):
            path = overlap_sheet(entity, out / f"{entity.name}{shot.name}.png", shot)
            return [path] if path else []

        def sides(shot, label=""):
            if shot.view:
                return shot.draw(entity, *shot.view, 720)
            size = 480 if shot.bones else 360
            return sheet([shot.draw(entity, yaw, pitch, size) for _, yaw, pitch in SIDES], [s[0] + label for s in SIDES], 3)
        written.append(_save(sides(shot), out / f"{entity.name}{shot.name or '_sides'}.png"))
        for flag in m.flags if not shot.name else []:
            written.append(_save(sides(replace(shot, flags={flag}), f" ({flag})"), out / f"{entity.name}_{flag}.png"))
        if shot.name:
            return written
    base, view = m.clips.get(entity.default_clip), shot.view or (145, 18)
    for c in [m.clips[clip]] if clip else m.clips.values():
        c = on_base(c, base)
        c = c if shot.overlap else shown(entity, c)
        at = list(times) if times else [c.length * i / frames for i in range(frames)]
        # One camera that holds the whole clip, so movement between frames is real movement
        moments = [(c, float(t)) for t in (*at, *np.linspace(0, c.length, 9))]
        size = 720 if len(at) == 1 else 480 if shot.bones or len(at) <= 4 else 300                # few moments are asked for to see them well
        images = [shot.draw(entity, *view, size, c, t, moments) for t in at]
        written.append(_save(sheet(images, [f"{c.name} {t:.2f}s" for t in at], min(4, len(at))), out / f"{entity.name}_{c.name}{shot.name}.png"))
    return written


CORNERS = [(145, 18), (-35, 18), (-145, 18), (35, 18)]     # front left, back right, front right, back left
STRAIGHT = [(90, 8), (-90, 8), (180, 8), (0, 8)]           # its left, its right, front and back


def overlap_sheet(entity: ir.Entity, path: Path, shot: Shot = Shot()) -> "Path | None":
    """Every pair of parts that goes through each other, at its worst moment, with that place in red."""
    images, labels = worst_moments(entity, replace(shot, overlap=True))
    return _save(sheet(images, labels, min(4, len(images))), path) if images else None


def trail_sheet(entity: ir.Entity, clip: str, names, root: Path, shot: Shot = Shot()) -> Path:
    """The paths of bones or locators through a clip in one picture, from its left side and from in front. A bone is followed in the middle of its boxes."""
    m = entity.model
    c = shown(entity, on_base(m.clips[clip], m.clips.get(entity.default_clip)))
    times = np.linspace(0, c.length, min(60, max(2, round(c.length * 20))) + 1)
    places = [_place(m, n) for n in names]
    mats = [bone_matrices(m, shot.pose(entity, c), float(t)) for t in times]
    paths = [to_world(np.array([(mat[bone] @ np.append(p, 1.0))[:3] for mat in mats])) for bone, p in places]
    images, moments = [], [(c, float(t)) for t in np.linspace(0, c.length, 9)]
    for view in [shot.view] if shot.view else [(90, 8), (180, 8)]:
        focus = shot.focus(m)
        camera = fit(m, *view, [(shot.pose(entity, k), t) for k, t in moments], bones=focus)
        image = render(m, camera, (640, 640), shot.pose(entity, c), 0.0, ground=view[1] > 0, plain=shot.plain, focus=focus)
        for i, (name, path) in enumerate(zip(names, paths)):
            trail(image, camera, path, times, TRAILS[i % len(TRAILS)], name if len(names) > 1 else "")
        images.append(image)
    out = root / ".mcfa" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    labels = [f"{', '.join(names)} in {clip}, a dot every {times[1]:.2f}s"] + ["front"] * (len(images) - 1)
    return _save(sheet(images, labels, 2), out / f"{entity.name}_{clip}_trail{shot.name}.png")


def _place(m: ir.Model, name: str):
    """(bone, point at rest) of a bone or a locator."""
    for b in m.bones:
        if name in b.locators:
            return b.name, b.locators[name]
        if b.name == name:
            solids = Solids([b])
            if not len(solids):
                return name, b.pivot
            corners = solids.corners().reshape(-1, 3)
            return name, (corners.min(0) + corners.max(0)) / 2
    raise McfaError(f"model {m.name!r}", f"it has no bone or locator {name!r}",
                    f"use one of: {', '.join([b.name for b in m.bones] + [n for b in m.bones for n in b.locators])}")


def worst_moments(entity: ir.Entity, shot: Shot, most: int = 12):
    images, labels = [], []
    clips = {(name, head): clip for clip, name, head in moments(entity)}
    for h in find(entity)[:most]:
        clip, bones = clips[h.clip, h.look], (h.bone, h.into, *h.also)
        middle = buried(entity, clip, [h.time], bones)[0].mean(0)
        whole = Surface(entity.model).points(clip, h.time).reshape(-1, 3)
        away = to_world((middle - (whole.min(0) + whole.max(0)) / 2)[None])[0]          # look at it from the side where it is
        view = max((*CORNERS, *STRAIGHT, (145, -25), (-35, -25)), key=lambda v: -float(away @ Camera((0, 0, 0), *v).axes()[2]))
        images.append(replace(shot, close=bones, only=True).draw(entity, *view, 360, clip, h.time))
        labels.append(f"{h.clip} {h.time:.2f}s{' head turned' if h.look else ''}: {h.bone} in {h.into}")
    return images, labels


def review_sheet(entity: ir.Entity, root: Path) -> Path:
    """Shape and surface from two corners, and every part of the model from where most of it shows, and the worst places where parts
    go through each other."""
    m, plain, painted = entity.model, Shot(plain=True), Shot()
    images = [s.draw(entity, *CORNERS[k], 360) for s in (plain, painted) for k in (0, 1)]
    labels = ["shape, front", "shape, back", "front", "back"]
    images += [Shot(outline=True).draw(entity, *STRAIGHT[k], 360) for k in (0, 2)]
    labels += ["outline, left side", "outline, front"]
    for v in entity.variants:
        images.append(painted.draw(replace(entity, model=replace(v.model, clips=m.clips)), *CORNERS[0], 360))
        labels.append(f"variant {v.name}")
    # A corner shows more of a shape than a side; a side only wins when something is in the way of the corners
    views = [(v, w, visible_bones(m, fit(m, *v), (160, 160))) for v, w in [*((c, 1.6) for c in CORNERS), *((s, 1.0) for s in STRAIGHT)]]
    for part in one_side(branches(m)):
        view = max(views, key=lambda v: v[1] * sum(v[2][b] for b in part.bones))[0]
        images.append(Shot(close=tuple(part.bones), only=True).draw(entity, *view, 360))
        labels.append(part.name + (f" and {part.twin}" if part.twin else ""))
    for image, label in zip(*worst_moments(entity, Shot(overlap=True), 4)):
        images.append(image)
        labels.append(label)
    out = root / ".mcfa" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    return _save(sheet(images, labels, 4), out / f"{entity.name}_review.png")


def preview_effect(name: str, effect, root: Path, times=None, moving: float = 0.0, carried: "bool | None" = None) -> "Path | None":
    """A sheet of an effect over time, by day and by night, by a camera that sees where its particles go. A blast is seen from in front, anything
    else from its side. moving: blocks per second that it goes itself, to the left in the picture and upwards a little. carried: it comes out
    of a creature and goes the way that this looks; what the server plays in a place goes up (default: a jet is carried)."""
    import math
    from ..fx.effect import at
    from ..fx.parts import Blast, Shake
    from .effects import Swarm, frames
    out = root / ".mcfa" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    if effect.parts and not effect.emitters:                           # such as the lightning of the game itself, or a camera: nothing to draw
        return None
    last, blow = effect.lasts(), bool(effect.of(Blast) or effect.of(Shake))
    front = bool(blow or any(e.facing == "forward" for e in effect.emitters))
    times = sorted(times) if times else [0.05, 0.1, 0.2, 0.4, last * 0.35, last * 0.7] if blow else [last * k / 6 for k in (0.4, 1, 2, 3, 4.5, 5.6)]
    if carried is None:
        carried = any(e.rate and e.spread < 30 and e.speed[1] > 2 for e in effect.emitters) or any(e.facing == "forward" for e in effect.emitters)
    forward = (0.0, 1.0, 0.0) if blow or not carried else (0.0, 0.0, -1.0) if front else (0.0, 0.0, 1.0)
    way = (0.0, moving * 0.25, moving)
    swarm, points = Swarm(effect, forward, floor=None, moving=way), [np.zeros((1, 3))]
    for t in times:
        while swarm.time < t - 1e-6:
            swarm.step()
        for p in swarm.live:
            shown = p["emitter"].color
            if at(shown, p["age"] / p["life"])[3] > 0.08:
                half = at(p["emitter"].size, p["age"] / p["life"]) * p.get("size", 1.0) * p.get("large", 1.0) / 2 * 0.7
                points.append(np.array([p["at"] - half, p["at"] + half]))
    points = np.concatenate(points)
    low, high = np.percentile(points, 3, axis=0), np.percentile(points, 97, axis=0)
    low, high = np.minimum(low, -0.3), np.maximum(high, 0.3)
    origin = np.array([0.0, min(3.0, max(0.05, -low[1])) if forward[1] == 0 else 0.5, 0.0])
    target, size = (low + high) / 2 + origin, high - low
    fov, wide = 50.0, 360 / 250
    across, deep = (size[0], size[2]) if front else (size[2], size[0])
    dist = max(1.6, max(size[1], across / wide) / 2 / math.tan(math.radians(fov / 2)) * 1.12 + deep / 2)
    eye = target + ((0.0, dist * 0.16, -dist) if front else (dist, dist * 0.16, 0.0))
    eye[1] = max(0.3, eye[1])
    delta = target - eye
    yaw = math.degrees(math.atan2(-delta[0], delta[2]))
    pitch = math.degrees(-math.atan2(delta[1], math.hypot(delta[0], delta[2])))
    view = Camera(tuple(float(v) for v in eye), yaw, pitch, fov)
    images = [i for day in (1.0, 0.12) for i in frames(effect, times, view, (360, 250), world_light=day, origin=tuple(origin), forward=forward, mark_origin=True, moving=way)]
    return _save(sheet(images, [f"{name} {t:.2f}s{night}" for night in ("", " at night") for t in times], 3), out / f"effect_{name}.png")


def _save(image, path: Path) -> Path:
    image.save(path)
    return path
