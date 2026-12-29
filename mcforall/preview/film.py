"""What a camera of an effect sees, as a storyboard: `mcfa preview --effect <name>` for an effect with fx.camera or fx.scene."""
import functools
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..fx.parts import Camera as Film, Fade, Flash, Title, eased, rgba
from ..model import ir
from ..model.lively import shown as alive
from ..model.pose import bone_matrices, on_base
from .effects import Swarm, draw
from .render import Camera, layers, sheet, to_world

SIZE, FINER = (384, 216), 2
AWAY, EYES = 7.0, 1.62     # where the player stands who watches: so many blocks in front of what happens, and how high their eyes are
MOST = 24                  # pictures


# ---- where the camera is: the same as CameraPath.java, which a test compares with this. Only walls are not here

@dataclass
class Pose:
    """A place and a way to look, in degrees as in /tp. far: blocks to what it looks at; 0 is a player's own eyes."""
    at: np.ndarray
    yaw: float
    pitch: float
    far: float = 0.0

    @staticmethod
    def toward(at, look) -> "Pose":
        d = np.asarray(look, float) - at
        return Pose(np.asarray(at, float), math.degrees(math.atan2(-d[0], d[2])), math.degrees(-math.atan2(d[1], math.hypot(d[0], d[2]))), float(np.linalg.norm(d)))

    def ahead(self, far: float) -> np.ndarray:
        return self.at + _way(self.yaw, self.pitch) * far

    def _seen(self, other: "Pose") -> "Pose":
        return self if self.far > 0 or other.far == 0 else Pose(self.at, self.yaw, self.pitch, float(np.linalg.norm(self.at - other.ahead(other.far))))

    def to(self, other: "Pose", u: float) -> "Pose":
        """Between two that look at the same it goes around that; between two in the same place it only turns."""
        a, b = self._seen(other), other._seen(self)
        look, after, straight = a.ahead(a.far), b.ahead(b.far), self.at + (other.at - self.at) * u
        yaw, pitch = self.yaw + ((other.yaw - self.yaw + 180) % 360 - 180) * u, self.pitch + (other.pitch - self.pitch) * u
        moved, turned = float(np.linalg.norm(self.at - other.at)), float(np.linalg.norm(look - after))
        around, far = 0.0 if moved < 1e-6 else moved / (moved + turned), a.far + (b.far - a.far) * u
        bent = look + (after - look) * u - _way(yaw, pitch) * far
        return Pose(straight + (bent - straight) * around, yaw, pitch, far)


def _english(text) -> str:
    return text["en_us"] if isinstance(text, dict) else text


def _way(yaw: float, pitch: float) -> np.ndarray:
    y, p = math.radians(yaw), math.radians(pitch)
    return np.array([-math.sin(y) * math.cos(p), -math.sin(p), math.cos(y) * math.cos(p)])


def _shot(s, origin, yaw: float) -> Pose:
    ahead = _way(yaw, 0)
    right = np.array([-ahead[2], 0, ahead[0]])
    at, look = (origin + ahead * p[0] + np.array([0, p[1], 0]) + right * p[2] for p in (s.at, s.look))
    return Pose.toward(at, look)


def pose(film: Film, t: float, origin, yaw: float, eyes: Pose) -> "Pose | None":
    """Where the camera is `t` seconds after it began, or None when it is over."""
    last = eyes
    for s in film.shots:
        now = _shot(s, origin, yaw)
        if t < s.seconds + s.hold:
            return now if t >= s.seconds else last.to(now, eased(s.ease, t / s.seconds))
        t, last = t - s.seconds - s.hold, now
    return None if t >= film.back else last.to(eyes, eased("in_out_sine", t / film.back))


# ---- the pictures

@functools.cache
def _player() -> ir.Model:
    """A grey figure, as large as a player: it says how large everything else is."""
    from ..model import mat
    from ..model.builder import Model
    m = Model("player", detail=ir.Detail.LITE)
    body = m.bone("body", (0, 12, 0))
    body.box((8, 12, 4), mat.color("#8a8f98"), center=(0, 18, 0))
    body.box((8, 8, 8), mat.color("#a9aeb6"), center=(0, 28, 0))
    for x in (-6, 6):
        body.box((4, 12, 4), mat.color("#7a7f88"), center=(x, 18, 0))
    for x in (-2, 2):
        body.box((3.9, 12, 4), mat.color("#666b74"), center=(x, 6, 0))
    return m.bake()


def users(mod, name: str) -> list:
    """The clips that play an effect, as (entity, clip, second, locator)."""
    return [(e, c, start, at) for e in mod.entities.values() for c in e.model.clips.values() for start, _, effect, at in c.effects if effect == name]


def moments(effect) -> list[tuple[float, str]]:
    """When to look, and what that is: about every second of a movement, where the camera stands still, and halfway the way back.
    Shots that go on into each other without standing still, as those of fx.circling, are one movement."""
    out = []
    for film in effect.of(Film):
        t, n, begun = film.start, 1, None
        for i, s in enumerate(film.shots):
            begun = t if begun is None else begun
            t += s.seconds
            if s.hold or s is film.shots[-1] or film.shots[i + 1].seconds == 0:
                parts = max(1, round(t - begun)) if t - begun >= 0.8 else 0
                out += [(begun + (t - begun) * (k + 0.5) / parts, f"to shot {n}") for k in range(parts)]
                out.append((t + s.hold / 2 + (0 if s.hold else -1e-3 if s.seconds else 1e-3), f"shot {n}"))
                n, begun = n + 1, None
            t += s.hold
        if film.back >= 0.4:
            out.append((t + film.back / 2, "back"))
    return out if len(out) <= MOST else [out[round(i * (len(out) - 1) / (MOST - 1))] for i in range(MOST)]


def storyboard(mod, name: str, times=None) -> "Path | None":
    """A sheet of what the players see. In the picture is the creature that has the effect in one of its clips, at the right moment of that clip, or else a grey player."""
    effect = mod.effects[name]
    films = sorted(effect.of(Film), key=lambda f: f.start)
    if not films:
        return None
    entity, clip, begins, locator = next(iter(users(mod, name)), (None, None, 0.0, None))
    around = films[0].around == "viewer"
    if entity and not around:
        model, base = entity.model, entity.model.clips.get(entity.default_clip)
        played = alive(entity, on_base(clip, base))
        bone = next(b for b in model.bones if locator in b.locators or b.name == locator)
        spot = np.array(bone.locators.get(locator, bone.pivot), float)

        def place(t):
            m = bone_matrices(model, played, begins + t)[bone.name]
            at, before = to_world(np.array([(m @ np.append(p, 1.0))[:3] for p in (spot, spot + (0, 0, -16))]))
            return at, before - at
    else:
        model = played = None

        def place(t):
            return np.zeros(3), np.array([0, 1.0, 0])
    way = place(0)[1]
    yaw = math.degrees(math.atan2(-way[0], way[2])) if math.hypot(way[0], way[2]) >= 0.3 else 0.0
    eyes = Pose(np.array([0, EYES, 0.0]), 0.0, 0.0) if around else Pose.toward(np.array([0, EYES, AWAY]), np.array([0, min(EYES, place(0)[0][1] + 0.5), 0]))
    looks = [(float(t), "") for t in times] if times else moments(effect)
    swarm = Swarm(effect, way / np.linalg.norm(way), floor=None) if effect.emitters else None
    images, labels = [], []
    for t, what in sorted(looks):
        film = next((f for f in reversed(films) if f.start <= t), None)
        view = pose(film, t - film.start, place(t - film.start if film.follow else film.start)[0], yaw, eyes) if film else None
        camera = Camera(tuple(float(v) for v in (view or eyes).at), (view or eyes).yaw, (view or eyes).pitch)
        size = tuple(v * FINER for v in SIZE)
        shown, at = (model, begins + t) if model else (_player(), 0.0)
        clip_now = (played if played.loop != "once" or at < played.length else base) if model else None
        image, near = layers(shown, camera, size, clip_now, at, ground=True)
        if swarm:
            while swarm.time < t - 1e-6:
                swarm.step()
            picture = draw(swarm, camera, size, origin=tuple(place(t)[0]), under=(image, near))
        else:
            picture = Image.fromarray(image.clip(0, 255).astype(np.uint8), "RGB")
        images.append(_over(picture.resize(SIZE, Image.Resampling.BOX), effect, t))
        labels.append(f"{name} {t:.2f}s {what if view else 'their own eyes'}")
    out = mod.root / ".mcfa" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"camera_{name}.png"
    sheet(images, labels, 3).save(path)
    return path


def _over(image: Image.Image, effect, t: float) -> Image.Image:
    """What lies over the view at that moment: a flash, a fade, and words."""
    for p in effect.parts:
        u = t - p.start
        if isinstance(p, Fade) and 0 <= u < p.lasts():
            much = u / p.into if u < p.into else 1.0 if u <= p.into + p.hold else 1 - (u - p.into - p.hold) / p.out
        elif isinstance(p, Flash) and 0 <= u < p.seconds:
            much = p.strength * (1 - u / p.seconds) ** 2
        else:
            continue
        image = Image.blend(image, Image.new("RGB", image.size, tuple(round(v * 255) for v in rgba("", p.color)[:3])), min(1.0, much))
    pen = ImageDraw.Draw(image)
    for p in effect.of(Title):
        if not 0 <= t - p.start < p.lasts():
            continue
        w, h = image.size
        for text, at, big, color in ((_english(p.text), 0.42, 26, p.color), (_english(p.under), 0.55, 13, p.color), (_english(p.bar), 0.86, 11, p.color)):
            if text:
                font = ImageFont.load_default(big)
                pen.text(((w - pen.textlength(text, font=font)) / 2, h * at - big / 2), text, fill=tuple(round(v * 255) for v in rgba("", color)[:3]), font=font, stroke_width=1, stroke_fill=(30, 30, 30))
    return image
