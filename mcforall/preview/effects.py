"""Plays effects without the game, by the same rules, and draws them."""
import math

import numpy as np
from PIL import Image

from ..fx.effect import Effect, at
from ..fx.sprites import Sheet
from .render import BACKGROUND, Camera, _ground

TICK = 0.05


class Swarm:
    """The particles of one effect that was started in the origin. It looks at +Z when forward is (0, 0, 1)."""

    def __init__(self, effect: Effect, forward=(0.0, 0.0, 1.0), scale: float = 1.0, seed: int = 1, floor: "float | None" = 0.0,
                 moving=(0.0, 0.0, 0.0)):
        self.effect, self.scale, self.floor = effect, scale, floor
        self.forward = np.array(forward, float) / np.linalg.norm(forward)
        self.random = np.random.default_rng(seed)
        self.sheet = Sheet([(e.sprite, e.light) for e in effect.emitters])
        self.time, self.live, self.left = 0.0, [], [0.0] * len(effect.emitters)
        self.fired = [False] * len(effect.emitters)
        self.variant = seed
        self.moving, self.place = np.array(moving, float), np.zeros(3)     # blocks per second that it goes itself, and where it is

    def step(self):
        for p in self.live:
            p["age"] += TICK
            e = p["emitter"]
            p["roll"] += p["spin"] * TICK
            if e.attach:
                p["middle"], p["at"] = p["middle"] + self.moving * TICK, p["at"] + self.moving * TICK
            if e.orbit:
                was = p["at"]
                p["at"] = self._around(p)
                p["v"] = (p["at"] - was) / TICK
                continue
            p["v"] = p["v"] * math.exp(-e.drag * TICK) - np.array([0, e.gravity * TICK, 0])
            p["at"] = p["at"] + p["v"] * TICK
            if e.collide and self.floor is not None and p["at"][1] < self.floor:
                p["at"][1] = self.floor
                p["v"] = p["v"] * (0.7, 0, 0.7)
        self.live = [p for p in self.live if p["age"] < p["life"]]
        for i, e in enumerate(self.effect.emitters):
            if e.paths:
                if not self.fired[i] and self.time + 1e-6 >= e.start:
                    self.fired[i] = True
                    for piece in e.paths[self.variant % len(e.paths)]:
                        self._piece(e, piece)
            elif e.burst:
                if not self.fired[i] and self.time + 1e-6 >= e.start:
                    self.fired[i] = True
                    for _ in range(e.burst):
                        self._spawn(e, 0.0)
            elif e.start <= self.time + 1e-6 < e.start + (self.effect.length if e.length is None else e.length):
                self.left[i] += e.rate * TICK
                while self.left[i] >= 1:
                    self.left[i] -= 1
                    self._spawn(e, self.random.random() * TICK)
        self.time += TICK
        self.place = self.place + self.moving * TICK

    def _spawn(self, e, late):
        r = self.random
        if e.flat:
            a = r.random() * math.tau
            way = np.array([math.cos(a), 0.06, math.sin(a)])
        else:
            side, up = self._sides()
            turn = r.random() * math.tau
            cos = 1 - r.random() * (1 - math.cos(math.radians(e.spread)))
            sin = math.sqrt(max(0.0, 1 - cos * cos))
            way = self.forward * cos + (side * math.cos(turn) + up * math.sin(turn)) * sin
        start = (np.array([0, 1.0, 0]) if e.facing == "ground" else self.forward) * e.ahead * self.scale + self.place - (0 if e.attach else self.moving * late)
        if e.height is not None:
            start = start + (r.random(3) * (2, 1, 2) - (1, 0, 1)) * (e.area, e.height, e.area) * self.scale
        elif e.area:
            d = r.normal(size=3)
            start = start + d / np.linalg.norm(d) * e.area * self.scale * r.random() ** (1 / 3)
        axes = None
        if e.orbit:
            side, up = self._sides()
            axes = ((1, 0, 0), (0, 0, 1), (0, 1, 0)) if e.orbit.around == "up" else (side, up, self.forward) if e.orbit.around == "forward" else _any(r)
        first = r.integers(e.orbit.arms) * 360 / e.orbit.arms + e.orbit.sweep * (self.time - late) if e.orbit and e.orbit.arms else r.random() * 360
        v = way * (e.speed[0] + (e.speed[1] - e.speed[0]) * r.random()) * self.scale + self.moving * e.inherit
        self.live.append({"emitter": e, "v": v, "at": start + v * late, "age": late, "life": e.life[0] + (e.life[1] - e.life[0]) * r.random(),
                          "roll": e.angle if e.angle is not None else r.random() * 360 if e.spin else 0.0,
                          "spin": e.spin if e.angle is not None else (r.random() * 2 - 1) * e.spin, "middle": start, "axes": axes, "first": first,
                          "frame": int(r.random() * self.sheet.place[e.sprite, e.light][4])})
        if axes:
            p = self.live[-1]
            p["at"], p["v"] = self._around(p), (self._around({**p, "age": late + TICK}) - self._around(p)) / TICK

    def _sides(self):
        """Left and up, as somebody who looks along the effect has them."""
        side = np.cross([0, 1, 0], self.forward)
        side = side / np.linalg.norm(side) if np.linalg.norm(side) > 1e-3 else np.array([1.0, 0, 0])
        return side, np.cross(self.forward, side)

    def _around(self, p):
        orbit = p["emitter"].orbit
        return p["middle"] + np.array(orbit.place(p["axes"], p["first"] + orbit.turn * p["age"], p["age"] / p["life"])) * self.scale

    def _piece(self, e, piece):
        x, y, z, wx, wy, wz, size = piece
        self.live.append({"emitter": e, "v": np.zeros(3), "way": np.array([wx, wy, wz]), "at": np.array([x, y, z]) * self.scale, "age": 0.0,
                          "life": e.life[0] + (e.life[1] - e.life[0]) * self.random.random(), "roll": 0.0, "spin": 0.0, "frame": 0, "size": size})


def _any(random):
    """Three axes that point any way."""
    a, b = random.random() * math.tau, math.acos(1 - 2 * random.random())
    axis = (math.cos(a) * math.sin(b), math.cos(b), math.sin(a) * math.sin(b))
    side = (-math.sin(a), 0.0, math.cos(a))
    return side, tuple(np.cross(axis, side)), axis


def draw(swarm: Swarm, camera: Camera, size=(360, 300), background=BACKGROUND, origin=(0.0, 1.0, 0.0),
         world_light: float = 1.0, mark_origin: bool = False) -> Image.Image:
    """Draw a swarm as it is now, with its origin at a place in blocks."""
    w, h = size
    right, up, forward = camera.axes()
    eye = np.array(camera.position, float)
    k = math.tan(math.radians(camera.fov) / 2)
    sx, sy = ((np.arange(w) + 0.5) / w * 2 - 1) * k * w / h, (1 - (np.arange(h) + 0.5) / h * 2) * k
    image = np.empty((h, w, 3), np.float32)
    image[:] = np.array(background) * (0.25 + 0.75 * world_light)
    near = np.zeros((h, w))
    _ground(image, near, eye, right, up, forward, sx, sy)
    if world_light < 1:
        image[near > 0] *= world_light
    sheet = swarm.sheet.java.astype(np.float32) / 255
    for p in swarm.live:                               # in the order in which they began, as the game draws them
        e = p["emitter"]
        u = p["age"] / p["life"]
        half, color = at(e.size, u) * p.get("size", 1.0) * swarm.scale / 2, at(e.color, u)
        center = p["at"] + np.array(origin) - eye
        c, s = math.cos(math.radians(p["roll"])), math.sin(math.radians(p["roll"]))
        if e.facing in ("ground", "forward"):
            left, top = swarm._sides() if e.facing == "forward" else (np.array([-1.0, 0, 0]), np.array([0, 0, -1.0]))
            a, b = -left * c + top * s, top * c + left * s
        elif e.facing == "speed":
            b = p.get("way", p["v"])
            b = b / max(np.linalg.norm(b), 1e-6)
            a = np.cross(b, center)
            a = a / max(np.linalg.norm(a), 1e-6)
        else:
            a, b = right * c + up * s, up * c - right * s
        corners = np.array([center + a * i * half + b * j * half for i in (-1, 1) for j in (-1, 1)])
        z = corners @ forward
        if half <= 0 or (z < 0.05).any():
            continue
        px = (corners @ right / z / (k * w / h) + 1) / 2 * w
        py = (1 - corners @ up / z / k) / 2 * h
        x0, x1, y0, y1 = max(0, int(px.min())), min(w, int(px.max()) + 2), max(0, int(py.min())), min(h, int(py.max()) + 2)
        if x0 >= x1 or y0 >= y1:
            continue
        m = np.linalg.pinv(np.column_stack([a * half, b * half, center]))
        gx, gy = np.meshgrid(sx[x0:x1], sy[y0:y1])
        q = [m[i] @ right * gx + m[i] @ up * gy + m[i] @ forward for i in range(3)]
        with np.errstate(divide="ignore", invalid="ignore"):
            tu, tv = (q[0] / q[2] + 1) / 2, (1 - q[1] / q[2]) / 2
        soft = 1.0
        if e.soft:                                     # fades where the ground is close behind it, as effect.fsh does
            with np.errstate(divide="ignore", invalid="ignore"):
                room = np.where(near[y0:y1, x0:x1] > 1e-6, 1 / near[y0:y1, x0:x1] - 1 / q[2], np.inf)
            soft = np.clip(room / (e.soft * half * 2), 0, 1)
            soft = soft * soft * (3 - 2 * soft)
        hit = (tu >= 0) & (tu < 1) & (tv >= 0) & (tv < 1) & (q[2] > near[y0:y1, x0:x1] - 1e-4)
        x, y, side, step, _ = swarm.sheet.place[e.sprite, e.light]
        texel = sheet[y + np.minimum((tv[hit] * side).astype(int), side - 1), x + p["frame"] * step + np.minimum((tu[hit] * side).astype(int), side - 1)]
        lit = 1.0 if e.light else world_light
        if e.soft:
            texel = texel * soft[hit][:, None]
        part = image[y0:y1, x0:x1]
        part[hit] = part[hit] * (1 - texel[:, 3:] * color[3]) + texel[:, :3] * np.array(color[:3]) * color[3] * 255 * lit
    if mark_origin:
        _mark_origin(image, np.array(origin) - eye, right, up, forward, k, w, h)
    return Image.fromarray(image.clip(0, 255).astype(np.uint8), "RGB")


def _mark_origin(image, center, right, up, forward, k, w, h):
    """Draw a subtle crosshair at the effect origin for scale and placement."""
    z = float(center @ forward)
    if z < 0.05:
        return
    cx = int(round((float(center @ right) / z / (k * w / h) + 1) / 2 * w))
    cy = int(round((1 - float(center @ up) / z / k) / 2 * h))
    color = np.array([220, 230, 240], np.float32)
    for dx in range(-6, 7):
        if abs(dx) >= 2 and 0 <= cx + dx < w and 0 <= cy < h:
            image[cy, cx + dx] = image[cy, cx + dx] * 0.45 + color * 0.55
    for dy in range(-6, 7):
        if abs(dy) >= 2 and 0 <= cx < w and 0 <= cy + dy < h:
            image[cy + dy, cx] = image[cy + dy, cx] * 0.45 + color * 0.55


def frames(effect: Effect, times, camera: Camera, size=(360, 300), forward=(0.0, 0.0, 1.0), origin=(0.0, 1.0, 0.0), moving=(0.0, 0.0, 0.0), **kw):
    """Pictures of an effect at these seconds."""
    swarm, out = Swarm(effect, forward, floor=-origin[1], moving=moving), []
    for t in sorted(times):
        while swarm.time < t - 1e-6:
            swarm.step()
        out.append(draw(swarm, camera, size, origin=origin, **kw))
    return out
