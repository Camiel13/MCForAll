"""Software renderer for previews: the same pose maths, texture layout and light as the game, without the game."""
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from ..model import ir
from ..model.pose import Surface, light_strength

# Minecraft's two entity lights and how strongly they count
LIGHTS = [np.array(v) / np.linalg.norm(v) for v in ((0.2, 1.0, -0.7), (-0.2, 1.0, 0.7))]
BACKGROUND = (120, 144, 176)
GROUND = ((104, 124, 92), (96, 115, 85))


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


def to_world(points: np.ndarray) -> np.ndarray:
    """Model pixels to blocks around the entity (files are mirrored, so only Z flips)."""
    return points * np.array([1, 1, -1]) / 16


def faces(model: ir.Model, clip: ir.Clip | None, t: float, flags=None):
    """Every face as (corner, edge u, edge v, normal, uv rectangle, bone), in blocks."""
    surface = Surface(model)
    corners, normals = surface.at(clip, t)
    corners, normals = to_world(corners), normals * np.array([1, 1, -1])
    for (p0, p1, p2), normal, uv, i in zip(corners, normals, surface.uv.tolist(), surface.bone):
        bone = model.bones[i]
        if not ir.is_visible(bone.visible_when, flags):
            continue
        yield p0, p1 - p0, p2 - p0, normal, uv, bone


def render(model: ir.Model, camera: Camera, size=(480, 480), clip: ir.Clip | None = None, t: float = 0.0,
           ground: bool = True, background=BACKGROUND, smooth: int = 2, flags=None) -> Image.Image:
    """Draw the model from a camera. smooth: samples per pixel side."""
    w, h = size[0] * smooth, size[1] * smooth
    right, up, forward = camera.axes()
    eye = np.array(camera.position, float)
    k = math.tan(math.radians(camera.fov) / 2)
    sx = ((np.arange(w) + 0.5) / w * 2 - 1) * k * w / h
    sy = (1 - (np.arange(h) + 0.5) / h * 2) * k
    image = np.empty((h, w, 3), np.float32)
    image[:] = background
    near = np.zeros((h, w))                            # 1 / distance along the view direction; 0 is infinitely far
    if ground:
        _ground(image, near, eye, right, up, forward, sx, sy)
    texture = model.texture.astype(np.float32)
    glowing = []
    for p0, eu, ev, normal, (u0, v0, tw, th), bone in faces(model, clip, t, flags=flags):
        # A ray through (x, y) hits the face where x*right + y*up + forward = (p0 - eye + u*eu + v*ev) / depth.
        m = np.column_stack([eu, ev, p0 - eye])
        if abs(np.linalg.det(m)) < 1e-12:
            continue
        inv = np.linalg.inv(m)
        cols, rows = _window(np.array([p0, p0 + eu, p0 + ev, p0 + eu + ev]) - eye, right, up, forward, k, w, h)
        if cols.start >= cols.stop or rows.start >= rows.stop:
            continue
        x, y = np.meshgrid(sx[cols], sy[rows])
        a, b, c = (inv[i] @ right * x + inv[i] @ up * y + inv[i] @ forward for i in range(3))
        with np.errstate(divide="ignore", invalid="ignore"):
            u, v = a / c, b / c
        hit = (c > near[rows, cols] + 1e-7) & (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
        if not hit.any():
            continue
        ty = v0 + np.minimum((v[hit] * th).astype(int), th - 1)
        tx = np.minimum((u[hit] * abs(tw)).astype(int), abs(tw) - 1)
        tx = u0 + tx if tw > 0 else u0 - 1 - tx
        texels = texture[ty, tx]
        solid = texels[:, 3] >= 26                     # the game's cutout limit is alpha 0.1
        rr, cc = np.nonzero(hit)
        rr, cc, depth = rr[solid] + rows.start, cc[solid] + cols.start, c[hit][solid]
        light = min(1.0, sum(max(0.0, float(l @ normal)) for l in LIGHTS) * 0.6 + 0.4)
        near[rr, cc] = depth
        image[rr, cc] = texels[solid, :3] * light
        if model.glow is not None:
            added = model.glow[ty, tx][solid]
            on = added.any(1)
            if on.any():
                glowing.append((rr[on], cc[on], depth[on], added[on] * light_strength(clip, bone.light, t)))
    for rr, cc, depth, added in glowing:               # light goes on top of whatever is in front
        front = depth >= near[rr, cc] - 1e-9
        image[rr[front], cc[front]] += added[front]
    img = Image.fromarray(image.clip(0, 255).astype(np.uint8), "RGB")
    return img.resize(size, Image.Resampling.BOX) if smooth > 1 else img


def _window(points, right, up, forward, k, w, h):
    """Pixel range that a face can cover."""
    z = points @ forward
    if (z <= 0.01).any():
        return slice(0, w), slice(0, h)
    x = (points @ right / z / (k * w / h) + 1) / 2 * w
    y = (1 - points @ up / z / k) / 2 * h
    return (slice(max(0, int(x.min()) - 1), min(w, int(x.max()) + 2)), slice(max(0, int(y.min()) - 1), min(h, int(y.max()) + 2)))


def _ground(image, near, eye, right, up, forward, sx, sy):
    x, y = np.meshgrid(sx, sy)
    down = right[1] * x + up[1] * y + forward[1]
    with np.errstate(divide="ignore", invalid="ignore"):
        depth = -(eye[1] + 1e-4) / down
        gx, gz = (eye[a] + depth * (right[a] * x + up[a] * y + forward[a]) for a in (0, 2))
        hit = (depth > 0) & (depth < 60) & (np.abs(gx) < 8) & (np.abs(gz) < 8)
        tile = (np.floor(gx + 0.5) + np.floor(gz + 0.5)) % 2 > 0
    for value, shade in ((False, GROUND[0]), (True, GROUND[1])):
        image[hit & (tile == value)] = shade
    near[hit] = 1 / depth[hit]


def fit(model: ir.Model, yaw: float, pitch: float, moments=((None, 0.0),), fov: float = 30.0) -> Camera:
    """A camera in this direction that keeps the model in view at all given (clip, time) moments."""
    surface = Surface(model)
    points = np.concatenate([to_world(surface.points(clip, t)).reshape(-1, 3) for clip, t in moments])
    center = (points.min(0) + points.max(0)) / 2
    radius = float(np.linalg.norm(points - center, axis=1).max())
    forward = Camera((0, 0, 0), yaw, pitch).axes()[2]
    return Camera(tuple(center - forward * radius / math.sin(math.radians(fov / 2)) * 1.04), yaw, pitch, fov)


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
