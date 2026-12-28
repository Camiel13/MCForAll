"""Software renderer for previews: the same pose maths, texture layout and light as the game, without the game."""
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from ..model import ir
from ..model.pose import Surface, bone_matrices, light_strength, seen
from ..model.solid import blocks

# Minecraft's two entity lights and how strongly they count
LIGHTS = [np.array(v) / np.linalg.norm(v) for v in ((0.2, 1.0, -0.7), (-0.2, 1.0, 0.7))]
BACKGROUND = (120, 144, 176)
GROUND = ((104, 124, 92), (96, 115, 85))
STEP = ((84, 74, 60), (84, 74, 60))
GREY = (205, 205, 205)
ASIDE = 4 / 16     # blocks in front of the part in focus from where other parts are left out
MARGIN = 0.93      # part of the picture that a model may fill


@dataclass
class Camera:
    """A Minecraft camera. position: eye in blocks relative to the entity, which stands at 0,0,0 looking south (+Z).
    yaw and pitch as in /tp. fov: vertical, in degrees."""
    position: tuple[float, float, float]
    yaw: float
    pitch: float
    fov: float = 70.0

    def axes(self):
        y, p = math.radians(self.yaw), math.radians(self.pitch)
        forward = np.array([-math.sin(y) * math.cos(p), -math.sin(p), math.cos(y) * math.cos(p)])
        right = np.array([-math.cos(y), 0.0, -math.sin(y)])
        return right, np.cross(right, forward), forward

    def project(self, points, size) -> np.ndarray:
        """(n, 3): the pixel (x, y) where each point in blocks lands in a picture of this size, and its distance."""
        w, h = size
        right, up, forward = self.axes()
        d = np.asarray(points, float) - np.array(self.position)
        z, k = np.maximum(d @ forward, 1e-6), math.tan(math.radians(self.fov) / 2)
        return np.column_stack([(d @ right / z / (k * w / h) + 1) / 2 * w, (1 - d @ up / z / k) / 2 * h, z])


def to_world(points: np.ndarray) -> np.ndarray:
    """Model pixels to blocks around the entity (files are mirrored, so only Z flips)."""
    return points * np.array([1, 1, -1]) / 16


_known: list = []


def surface_of(model: ir.Model) -> tuple[Surface, np.ndarray]:
    """The surface of a finished model, and per face the number of its closed box, or -1. A sheet and a film draw the same few models again and again, so the last ones are kept."""
    boxes = [c for b in model.bones for c in b.cubes]
    for m, texture, had, *found in _known:
        if m is model and texture is model.texture and len(had) == len(boxes) and all(a is b for a, b in zip(had, boxes)):
            return found[0], found[1]
    surface, number = Surface(model), {box: i for i, box in enumerate(sorted(blocks(model)))}
    closed = np.array([number.get((i, j), -1) for i, j in zip(surface.bone.tolist(), surface.cube.tolist())], int)
    _known.insert(0, (model, model.texture, boxes, surface, closed))
    del _known[4:]
    return surface, closed


def hidden_backs(closed: np.ndarray, away: np.ndarray) -> np.ndarray:
    """Which faces are the back of a closed box that is seen from outside: its front is before them. away: how far the eye is behind each face."""
    outside = np.zeros(closed.max(initial=-1) + 2, bool)
    outside[closed[away < -1e-6]] = True
    outside[-1] = False                                # of all that belong to no closed box
    return outside[closed] & (away > 1e-6)


def render(model: ir.Model, camera: Camera, size=(480, 480), clip: ir.Clip | None = None, t: float = 0.0,
           ground: bool = True, background=BACKGROUND, smooth: int = 2, flags=None, plain: bool = False, focus=None) -> Image.Image:
    """Draw the model from a camera. smooth: samples per pixel side. plain: grey, so that only light and shape are left.
    focus: names of the bones that matter; what is in front of them and does not touch them is left out."""
    image, _ = raster(model, camera, (size[0] * smooth, size[1] * smooth), clip, t, ground, background, flags, plain, focus)
    img = Image.fromarray(image, "RGB")
    return img.resize(size, Image.Resampling.BOX) if smooth > 1 else img


def raster(model: ir.Model, camera: Camera, size, clip=None, t: float = 0.0, ground: bool = False, background=BACKGROUND, flags=None, plain: bool = False,
           focus=None) -> tuple[np.ndarray, np.ndarray]:
    """The picture of `render` as (height, width, 3) uint8, and per pixel whether there is something."""
    image, near = layers(model, camera, size, clip, t, ground, background, flags, plain, focus)
    return image.clip(0, 255).astype(np.uint8), near > 0


def layers(model: ir.Model, camera: Camera, size, clip=None, t: float = 0.0, ground: bool = False, background=BACKGROUND, flags=None, plain: bool = False,
           focus=None) -> tuple[np.ndarray, np.ndarray]:
    """The same, to draw more in it: the colors as numbers, and per pixel 1 / distance along the view; 0 is infinitely far."""
    w, h = size
    right, up, forward = camera.axes()
    eye = np.array(camera.position, float)
    k = math.tan(math.radians(camera.fov) / 2)
    sx = ((np.arange(w) + 0.5) / w * 2 - 1) * k * w / h
    sy = (1 - (np.arange(h) + 0.5) / h * 2) * k
    image = np.empty((h, w, 3), np.float32)
    image[:] = background
    near = np.zeros((h, w))                            # 1 / distance along the view direction; 0 is infinitely far
    if ground:
        _ground(image, near, eye, right, up, forward, sx, sy, clip.ground if clip else None)
    there = 1.0 if plain else seen(clip, t)
    behind = image.copy() if there < 1 else None
    texture = model.texture.astype(np.float32)
    if plain:
        texture[..., :3] = GREY
    surface, closed = surface_of(model)
    corners, normals = surface.at(clip, t)
    corners, normals = to_world(corners), normals * np.array([1, 1, -1])
    first, eu, ev = corners[:, 0] - eye, corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    # A ray through (x, y) hits a face where x*right + y*up + forward = (first + u*eu + v*ev) / depth.
    m = np.stack([eu, ev, first], -1)
    shown = np.array([ir.is_visible(b.visible_when, flags) for b in model.bones], bool)[surface.bone] & (np.abs(np.linalg.det(m)) >= 1e-12)
    if focus is None:                                  # or something before them may be left out
        shown &= ~hidden_backs(closed, (first * normals).sum(1))
    order, glowing, clear, floor = np.nonzero(shown)[0], [], None, near.copy() if ground and focus is not None else None
    if focus is not None:                              # first what matters, then the rest, unless that is in the way
        rest = np.array([b.name not in focus for b in model.bones], bool)[surface.bone]
        order = order[np.argsort(rest[order], kind="stable")]
    inverse = np.linalg.inv(m[order])
    rays = np.stack([inverse @ right, inverse @ up, inverse @ forward], -1).tolist()
    windows = _windows(np.stack([first, first + eu, first + ev, first + eu + ev], 1)[order], right, up, forward, k, w, h)
    lights = np.minimum(1.0, sum(np.maximum(0.0, normals[order] @ v) for v in LIGHTS) * 0.6 + 0.4).tolist()
    for i, ray, (left, end, top, bottom), light, (u0, v0, tw, th) in zip(order.tolist(), rays, windows, lights, surface.uv[order].tolist()):
        if focus is not None and clear is None and rest[i]:
            mine = near.copy()
            if ground:
                mine[mine <= floor] = 0
            clear = 1 / np.maximum(1 / np.where(mine > 0, mine, max(mine.max(), 1e-9)) - ASIDE, 1e-3)
        if left >= end or top >= bottom:
            continue
        x, y, before = sx[left:end], sy[top:bottom, None], near[top:bottom, left:end]
        a, b, c = (dx * x + (dy * y + d) for dx, dy, d in ray)
        hit = (c > before + 1e-7) & (a >= 0) & (a < c) & (b >= 0) & (b < c)
        if clear is not None:
            hit &= c < clear[top:bottom, left:end]
        rr, cc = np.nonzero(hit)
        if not len(rr):
            continue
        depth = c[rr, cc]
        ty = v0 + np.minimum((b[rr, cc] / depth * th).astype(int), th - 1)
        tx = np.minimum((a[rr, cc] / depth * abs(tw)).astype(int), abs(tw) - 1)
        tx = u0 + tx if tw > 0 else u0 - 1 - tx
        texels = texture[ty, tx]
        solid = texels[:, 3] >= 26                     # the game's cutout limit is alpha 0.1
        if not solid.all():
            rr, cc, depth, texels, tx, ty = rr[solid], cc[solid], depth[solid], texels[solid], tx[solid], ty[solid]
        rr, cc = rr + top, cc + left
        near[rr, cc] = depth
        image[rr, cc] = texels[:, :3] * light
        if model.glow is not None and not plain:
            added = model.glow[ty, tx]
            on = added.any(1)
            if on.any():
                glowing.append((rr[on], cc[on], depth[on], added[on] * light_strength(clip, model.bones[surface.bone[i]].light, t)))
    for rr, cc, depth, added in glowing:               # light goes on top of whatever is in front
        front = depth >= near[rr, cc] - 1e-9
        image[rr[front], cc[front]] += added[front]
    return image if behind is None else behind + (image - behind) * there, near


def _windows(points, right, up, forward, k, w, h) -> list[list[int]]:
    """Per face (n, 4 corners, 3) the pixels that it can cover: from and to in the width, and in the height."""
    z = points @ forward
    near = (z <= 0.01).any(1)
    z = np.where(near[:, None], 1.0, z)
    x = (points @ right / z / (k * w / h) + 1) / 2 * w
    y = (1 - points @ up / z / k) / 2 * h
    out = np.column_stack([np.maximum(0, x.min(1) - 1), np.minimum(w, x.max(1) + 2), np.maximum(0, y.min(1) - 1), np.minimum(h, y.max(1) + 2)]).clip(0, max(w, h)).astype(int)
    out[near] = 0, w, 0, h
    return out.tolist()


def _ground(image, near, eye, right, up, forward, sx, sy, sides=None):
    """Tiles of a block. sides: how high they are in front, behind, left and right of the middle one, in pixels, when a clip falls on something else than flat ground."""
    if not any(sides or ()) and not near.any():
        return _flat(image, near, eye, right, up, forward, sx, sy)
    x, y = np.meshgrid(sx, sy)
    way = [right[a] * x + up[a] * y + forward[a] for a in range(3)]
    front, back, left, beside = (v / 16 for v in sides or (0, 0, 0, 0))

    def draw(axis: int, at: float, inside, shades) -> None:
        with np.errstate(divide="ignore", invalid="ignore"):
            depth = (at - eye[axis]) / way[axis]
            gx, gy, gz = (eye[a] + depth * way[a] for a in range(3))
            hit = (depth > 0) & (depth < 60) & (np.abs(gx) < 8) & (np.abs(gz) < 8) & inside(gx, gy, gz)
            hit &= 1 / depth > near
            tile = (np.floor(gx + 0.5) + np.floor(gz + 0.5)) % 2 > 0
        for value, shade in zip((False, True), shades):
            image[hit & (tile == value)] = shade
        near[hit] = 1 / depth[hit]

    def high(gx, gz):
        outer = np.where(np.abs(gz) >= np.abs(gx), np.where(gz > 0, front, back), np.where(gx > 0, left, beside))
        return np.where(np.maximum(np.abs(gx), np.abs(gz)) <= 0.5, 0.0, outer)

    for level in sorted({0.0, front, back, left, beside}):
        draw(1, level - 1e-4, lambda gx, gy, gz: high(gx, gz) >= level, GROUND)
    for axis, at, level in ((2, 0.5, front), (2, -0.5, back), (0, 0.5, left), (0, -0.5, beside)):      # the sides of a step
        if level:
            draw(axis, at, lambda gx, gy, gz: (np.abs(gx if axis == 2 else gz) <= 0.5) & (gy >= min(level, 0)) & (gy <= max(level, 0)), STEP)


def _flat(image, near, eye, right, up, forward, sx, sy) -> None:
    """The same for flat ground under an empty picture: a whole row of the picture is equally far away."""
    with np.errstate(divide="ignore", invalid="ignore"):
        depth = (-1e-4 - eye[1]) / (up[1] * sy + forward[1])
        rows = np.nonzero((depth > 0) & (depth < 60) & (1 / depth > 0))[0]
    if not len(rows):
        return
    top, bottom = rows[0], rows[-1] + 1
    d, y = depth[top:bottom, None], sy[top:bottom, None]
    gx, gz = ((d * right[a]).astype(np.float32) * sx.astype(np.float32) + (eye[a] + d * (up[a] * y + forward[a])).astype(np.float32) for a in (0, 2))
    hit = (np.abs(gx) < 8) & (np.abs(gz) < 8)
    tile = (np.floor(gx + 0.5).astype(np.int32) + np.floor(gz + 0.5).astype(np.int32)) & 1
    np.copyto(image[top:bottom], np.array(GROUND, image.dtype)[tile], where=hit[..., None])
    np.copyto(near[top:bottom], 1 / d, where=hit)


def fit(model: ir.Model, yaw: float, pitch: float, moments=((None, 0.0),), fov: float = 30.0, bones=None, aspect: float = 1.0) -> Camera:
    """The nearest camera in this direction that keeps the model in view at all given (clip, time) moments, right in the middle.
    bones: only these have to be in view. aspect: width of the picture divided by its height."""
    surface, _ = surface_of(model)
    mine = np.array([bones is None or model.bones[k].name in bones for k in surface.bone], bool)
    if not mine.any():
        mine[:] = True
    points = np.concatenate([to_world(surface.points(clip, t)[mine]).reshape(-1, 3) for clip, t in moments])
    axes = Camera((0, 0, 0), yaw, pitch).axes()
    x, y, z = (points @ a for a in axes)
    k = math.tan(math.radians(fov / 2)) * MARGIN
    # In a picture, |x - camera| may be at most k * depth. That gives the furthest place on two sides, and so the camera
    sides = [((v - s * z).max(), (-v - s * z).max(), s) for v, s in ((x, k * aspect), (y, k))]
    back = min(-(a + b) / (2 * s) for a, b, s in sides)
    back = min(back, float(z.min()) - 0.1)
    across, high = ((a - b) / 2 for a, b, _ in sides)
    return Camera(tuple(float(v) for v in axes[0] * across + axes[1] * high + axes[2] * back), yaw, pitch, fov)


def skeleton(image: Image.Image, model: ir.Model, camera: Camera, clip: ir.Clip | None = None, t: float = 0.0, bones=None) -> Image.Image:
    """Draw pivots, lines to the parent and names over a picture."""
    mats = bone_matrices(model, clip, t)
    at = {b.name: camera.project(to_world((mats[b.name] @ np.append(b.pivot, 1.0))[None, :3]), image.size)[0, :2] for b in model.bones}
    draw, taken = ImageDraw.Draw(image), []
    shown = [b for b in model.bones if bones is None or b.name in bones]
    for b in shown:
        if b.parent:
            draw.line([*at[b.parent], *at[b.name]], fill=(255, 214, 64), width=2)
    for b in shown:
        x, y = at[b.name]
        draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(255, 80, 60), outline=(20, 20, 20))
    for b in shown:                                    # a name goes where there is room; without room it is left out
        x, y = at[b.name]
        for dx, dy in ((6, -6), (6, 6), (6, -18), (6, 18), (-6, -6), (-6, 6), (-6, -18), (-6, 18)):
            box = draw.textbbox((x + dx, y + dy - 5), b.name)
            box = [box[0] - (box[2] - box[0] if dx < 0 else 0), box[1], box[2] - (box[2] - box[0] if dx < 0 else 0), box[3]]
            if box[0] > 0 and box[2] < image.width and all(box[2] < o[0] or box[0] > o[2] or box[3] < o[1] or box[1] > o[3] for o in taken):
                taken.append(box)
                draw.text((box[0], y + dy - 5), b.name, fill=(255, 255, 255), stroke_width=1, stroke_fill=(20, 20, 20))
                break
    return image


TRAILS = ((255, 214, 64), (90, 220, 255), (255, 120, 200), (150, 255, 120))


def trail(image: Image.Image, camera: Camera, points, times, color=TRAILS[0], label: str = "") -> Image.Image:
    """The path of one point over a picture, dark at the start and bright at the end. A dot for every moment: the further they lie apart, the
    faster it goes there. points: in blocks, one for each of these times."""
    draw, at = ImageDraw.Draw(image), camera.project(points, image.size)[:, :2]
    n = len(at)

    def shade(i):
        return tuple(round(v * (0.35 + 0.65 * i / max(1, n - 1))) for v in color)
    for i in range(n - 1):
        draw.line([*at[i], *at[i + 1]], fill=shade(i), width=2)
    for i, (x, y) in enumerate(at):
        r = 4 if i in (0, n - 1) else 2.5
        draw.ellipse([x - r, y - r, x + r, y + r], fill=shade(i), outline=(20, 20, 20))
    every = max(1, round((n - 1) / 6))
    last = None
    for i in range(0, n, every):                       # times, where they do not lie over each other
        x, y = at[i]
        if last is None or abs(x - last[0]) + abs(y - last[1]) > 26:
            draw.text((x + 6, y - 12), f"{times[i]:.2f}" + (f" {label}" if i == 0 and label else ""), fill=(255, 255, 255), stroke_width=1, stroke_fill=(20, 20, 20))
            last = x, y
    return image


def dots(image: Image.Image, camera: Camera, points, color=(255, 30, 30)) -> Image.Image:
    """Mark places, in blocks, over a picture. What is in front of them does not hide them."""
    if len(points):
        layer = Image.new("L", image.size)
        draw = ImageDraw.Draw(layer)
        k = image.height / 2 / math.tan(math.radians(camera.fov) / 2) / 16       # pixels of the picture per model pixel at one block
        for x, y, z in camera.project(points, image.size):
            r = max(1.0, 0.45 * k / z)
            draw.ellipse([x - r, y - r, x + r, y + r], fill=200)
        image.paste(color, (0, 0), layer)
    return image


def visible_bones(model: ir.Model, camera: Camera, size) -> dict[str, int]:
    """How many pixels of every bone are in sight, roughly: far faces first, near ones over them."""
    color = {b.name: ((i + 1) & 255, (i + 1) >> 8, 0) for i, b in enumerate(model.bones)}
    painted, (surface, _) = Image.new("RGB", size), surface_of(model)
    p, p1, p2 = to_world(surface.at(None, 0.0)[0]).swapaxes(0, 1)
    corners = camera.project(np.stack([p, p1, p1 + (p2 - p), p2], 1).reshape(-1, 3), size).reshape(-1, 4, 3)
    shapes = [(-far, model.bones[i].name, [tuple(c) for c in at]) for far, i, at in zip(corners[..., 2].mean(1).tolist(), surface.bone.tolist(), corners[..., :2].tolist())
              if ir.is_visible(model.bones[i].visible_when, None)]
    draw = ImageDraw.Draw(painted)
    for _, name, shape in sorted(shapes):
        draw.polygon(shape, fill=color[name])
    seen = np.asarray(painted).astype(int)
    count = np.bincount((seen[..., 0] + seen[..., 1] * 256).ravel(), minlength=len(model.bones) + 1)
    return {b.name: int(count[i + 1]) for i, b in enumerate(model.bones)}


def sheet(images, labels, columns: int | None = None, gap: int = 6) -> Image.Image:
    """Put labelled images in a grid."""
    columns = columns or len(images)
    w, h = images[0].size
    rows = -(-len(images) // columns)
    out = Image.new("RGB", (columns * (w + gap) + gap, rows * (h + gap + 16) + gap), (28, 30, 36))
    draw = ImageDraw.Draw(out)
    for i, (img, label) in enumerate(zip(images, labels)):
        x, y = gap + i % columns * (w + gap), gap + i // columns * (h + gap + 16)
        draw.text((x + 2, y + 1), label, fill=(235, 235, 235))
        out.paste(img, (x, y + 16))
    return out
