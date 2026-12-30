"""What an effect does besides its particles and sounds. Every part has a moment of its own, `start`, in seconds."""
import math
from dataclasses import dataclass, field, fields, replace
from typing import ClassVar

from ..errors import McfaError
from ..materials import material as _material

CURVES = ("sine", "quad", "cubic", "quart", "quint", "expo", "circ", "back", "elastic", "bounce")
EASES = ("linear", "spring", *(f"{way}_{curve}" for curve in CURVES for way in ("in", "out", "in_out")))
SHORT = {"smooth": "in_out_sine", "in": "in_quad", "out": "out_quad", "back": "out_back"}        # as in clips
HUD = ("hotbar", "health", "food", "armor", "air", "experience", "crosshair", "effects", "mount", "item_name", "tips", "touch", "paper_doll")
SENSES = ("darkness", "blindness", "nausea", "night_vision", "frost")
VIEWS = {"behind": "third_person", "front": "third_person_front", "eyes": "first_person"}


def rgba(where: str, value) -> tuple[float, float, float, float]:
    """"#rrggbb", "#rgb" or "#rrggbbaa", or (color, opacity)."""
    opacity = 1.0
    if isinstance(value, (tuple, list)) and len(value) == 2:
        value, opacity = value
    text = str(value).lstrip("#")
    text = "".join(2 * c for c in text) if len(text) in (3, 4) else text
    try:
        parts = [int(text[i:i + 2], 16) / 255 for i in range(0, len(text), 2)]
        if len(parts) not in (3, 4) or not 0 <= opacity <= 1:
            raise ValueError
    except ValueError:
        raise McfaError(where, f"{value!r} is not a color", 'use "#rrggbb", "#rrggbbaa" or ("#rrggbb", opacity)') from None
    return (*(round(p, 4) for p in parts[:3]), round((parts[3] if len(parts) == 4 else 1.0) * opacity, 4))


def between(v) -> tuple[float, float]:
    return (float(v), float(v)) if isinstance(v, (int, float)) else (float(v[0]), float(v[1]))


@dataclass
class Part:
    """The base of all. SCREEN: it is about the view of a player and not about the world."""
    kind: ClassVar[str] = ""
    SCREEN: ClassVar[bool] = False
    LIMITS: ClassVar[dict] = {}                        # field: (lowest, highest)

    start: float = field(default=0.0, kw_only=True)

    def __post_init__(self):
        for name, (low, high) in self.LIMITS.items():
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not low <= value <= high:
                raise McfaError(f"fx.{self.kind}", f"{name}={value!r} is not possible", f"use {low:g} to {high:g}")
        if self.start < 0:
            raise McfaError(f"fx.{self.kind}", f"start={self.start} is not possible", "use 0 or more seconds")

    def lasts(self) -> float:
        """Seconds until it is over."""
        return getattr(self, "seconds", 0.0) + sum(getattr(self, name, 0.0) for name in ("into", "hold", "out"))

    def larger(self, times: float) -> "Part":
        """The same, reaching so many times as far. What is on the screen of who is near stays as it is, but for a shake and a flash."""
        if self.SCREEN and self.kind not in ("shake", "flash"):
            return self
        most = lambda name: self.LIMITS.get(name, (0, math.inf))[1]          # noqa: E731
        more = {name: min(most(name), getattr(self, name) * times) for name in ("radius", "ahead") if hasattr(self, name)}
        return replace(self, **more)

    def data(self) -> dict:
        """As the runtime reads it."""
        out = {f.name: getattr(self, f.name) for f in fields(self)}
        if "color" in out:
            r, g, b, _ = rgba(f"fx.{self.kind}", self.color)
            out["color"] = round(r * 255) << 16 | round(g * 255) << 8 | round(b * 255)
        return {"kind": self.kind} | out


# ---- in the world

@dataclass
class Glow(Part):
    """Real light on the blocks around it. level: 1 to 15. ahead: blocks in front of the effect."""
    kind = "glow"
    LIMITS = {"level": (1, 15), "seconds": (0, 600)}
    level: int = 12
    seconds: float = 0.5
    ahead: float = 0.0


@dataclass
class Blast(Part):
    """What an effect does to the world. damage: in the middle; at the edge of the radius a fifth of that is left, and blocks give cover.
    even: the same damage everywhere within the radius, such as for a trap or a floor that burns.
    radius: in blocks. blocks: makes a crater (off by default): each block holds out as long as vanilla says, and nothing
    breaks while the game rule mobGriefing is off. fire: leaves fire behind, by the same rule.
    knockback: how hard it pushes away from the middle, less towards the edge. lift: how fast it throws everybody up who sees it, in blocks per second: 8 is about two blocks high. Who stands on the ground is
    held by it, so without lift a push gets them no further than a few blocks. With it the push itself goes level, also when the middle is over their heads."""
    kind = "blast"
    LIMITS = {"lift": (0, 60)}
    damage: float = 10.0
    radius: float = 4.0
    knockback: float = 1.0
    blocks: bool = False
    fire: bool = False
    even: bool = False
    lift: float = 0.0


@dataclass
class Rubble(Part):
    """Pieces of blocks that fly away: of what lies around the place, or of `block`. Where nothing lies within five blocks, high in the air, no pieces come. They tumble, bounce, lie still and
    shrink away; they never drop anything and are never put back.

    count: how many, up to 64. speed: blocks per second. life: seconds. block: such as "minecraft:glass". size: in blocks,
    one number or (smallest, largest). rough: 0 are cubes, 0.8 are splinters. spin: how fast they turn, in degrees per
    second. spread: degrees around the way of the effect, 180 is every way. material: how they bounce and slide, a name
    from physics.MATERIALS or physics.material(...). dust: some dust and a knock where one lands.
    """
    kind = "rubble"
    LIMITS = {"rough": (0, 0.9), "spread": (0, 180), "spin": (0, 2000), "speed": (0, 60), "life": (0, 60)}
    count: int = 8
    speed: float = 9.0
    life: float = 5.0
    block: "str | None" = None
    size: "float | tuple[float, float]" = (0.2, 0.5)
    rough: float = 0.35
    spin: float = 540.0
    spread: float = 70.0
    material: object = "stone"
    dust: bool = True

    def __post_init__(self):
        self.size, self.material = between(self.size), _material(self.material)
        if not 0 < self.count <= 64:
            raise McfaError("rubble", f"{self.count} pieces is not possible", "use 1 to 64: every piece is an entity")
        if not 0.05 <= self.size[0] <= self.size[1] <= 4:
            raise McfaError("rubble", f"size {self.size} is not possible", "use 0.05 to 4 blocks, the smallest first")
        super().__post_init__()

    def larger(self, times: float) -> "Rubble":
        return replace(self, size=tuple(min(4.0, max(0.05, v * times)) for v in self.size), speed=min(60.0, self.speed * math.sqrt(times)))        # as high as it is larger

    def data(self) -> dict:
        m = self.material
        return super().data() | {"block": self.block if self.block is None or ":" in self.block else f"minecraft:{self.block}",
                                 "material": {"bounce": m.bounce, "friction": m.friction, "density": m.density}}


@dataclass
class Force(Part):
    """Moves whatever is near, see fx.force."""
    kind = "force"
    LIMITS = {"speed": (0.1, 60), "radius": (0.5, 64), "seconds": (0, 600), "lift": (-60, 60)}
    way: str = "away"
    speed: float = 10.0
    radius: float = 5.0
    seconds: float = 0.0
    lift: float = 0.0
    what: tuple = ("players", "creatures", "items", "bodies")

    def __post_init__(self):
        super().__post_init__()
        _one_of("fx.force", "way", self.way, ("away", "towards", "around", "along"))
        self.what = (self.what,) if isinstance(self.what, str) else tuple(self.what)
        for w in self.what:
            _one_of("fx.force", "what", w, ("players", "creatures", "items", "bodies"))


@dataclass
class Land(Part):
    """Turns the surface into something else, see fx.land."""
    kind = "land"
    LIMITS = {"radius": (0.5, 48), "chance": (0.01, 1), "seconds": (0, 120), "high": (1, 32)}
    becomes: dict
    radius: float = 6.0
    chance: float = 1.0
    seconds: float = 0.0
    high: int = 8

    def __post_init__(self):
        super().__post_init__()
        good = isinstance(self.becomes, dict) and self.becomes and all(isinstance(k, str) and k and "[" not in k and isinstance(v, (str, list, tuple)) and v and all(isinstance(b, str) and b[:1] != "#" for b in v)
                                                                       for k, v in self.becomes.items())
        if not good:
            raise McfaError("fx.land", f"becomes={self.becomes!r} is not possible", 'say what every block becomes, or what one of: {"grass_block": "podzol", "#leaves": "air", "air": ["snow", "snow[layers=2]"]}')
        self.becomes = {k: [v] if isinstance(v, str) else list(v) for k, v in self.becomes.items()}

    def data(self) -> dict:
        return super().data() | {"becomes": [{"what": k, "into": v} for k, v in self.becomes.items()]}


@dataclass
class Bolt(Part):
    """The ordinary lightning of the game, only the picture."""
    kind = "bolt"


# ---- on the screen. radius: for whom, in blocks around the effect; 0 is only for the player whom it is about: who uses the item, who rides the creature

@dataclass
class Shake(Part):
    """The camera shakes. way: "turn", "move" or "both"."""
    kind = "shake"
    SCREEN = True
    LIMITS = {"strength": (0, 10), "seconds": (0, 60), "radius": (0, 512)}
    strength: float = 0.5
    seconds: float = 0.3
    radius: float = 16.0
    way: str = "both"

    def __post_init__(self):
        super().__post_init__()
        _one_of("fx.shake", "way", self.way, ("both", "turn", "move"))


@dataclass
class Flash(Part):
    """The whole view lights up for a moment. strength: 0 to 1, close by. radius: in blocks. Players who hide lightning
    flashes in their settings do not see it."""
    kind = "flash"
    SCREEN = True
    LIMITS = {"strength": (0.01, 1), "seconds": (0.05, 2), "radius": (0, 512)}
    color: str = "#ffffff"
    strength: float = 0.5
    seconds: float = 0.25
    radius: float = 24.0

    def __post_init__(self):
        super().__post_init__()
        rgba("fx.flash", self.color)


@dataclass
class Fade(Part):
    kind = "fade"
    SCREEN = True
    LIMITS = {"into": (0, 10), "hold": (0, 10), "out": (0, 10), "radius": (0, 512)}
    color: str = "#000000"
    into: float = 0.5
    hold: float = 0.5
    out: float = 0.5
    radius: float = 16.0

    def __post_init__(self):
        super().__post_init__()
        rgba("fx.fade", self.color)
        if self.into + self.hold + self.out < 0.5:
            raise McfaError("fx.fade", "it takes less than half a second, which Bedrock does not do", "make into, hold and out 0.5 together, or use fx.flash")


@dataclass
class Shot:
    """A place of the camera, see fx.shot."""
    at: tuple
    look: tuple
    seconds: float
    ease: str
    hold: float


@dataclass
class Camera(Part):
    kind = "camera"
    SCREEN = True
    LIMITS = {"back": (0, 30), "radius": (0, 512)}
    shots: list
    back: float = 0.6
    around: str = "effect"
    follow: bool = False
    radius: float = 32.0

    def __post_init__(self):
        super().__post_init__()
        _one_of("fx.camera", "around", self.around, ("effect", "viewer"))

    def data(self) -> dict:
        return super().data() | {"shots": [{"at": list(s.at), "look": list(s.look), "seconds": s.seconds, "ease": s.ease, "hold": s.hold} for s in self.shots]}

    def lasts(self) -> float:
        return sum(s.seconds + s.hold for s in self.shots) + self.back


@dataclass
class _Timed(Part):
    """Something that is so for some seconds, and then as it was."""
    SCREEN = True
    LIMITS = {"seconds": (0.1, 120), "radius": (0, 512)}
    seconds: float = 3.0
    radius: float = 0.0


@dataclass
class View(_Timed):
    kind = "view"
    of: str = "behind"

    def __post_init__(self):
        super().__post_init__()
        _one_of("fx.view", "of", self.of, VIEWS)

    def data(self) -> dict:
        return super().data() | {"of": VIEWS[self.of]}


@dataclass
class Lock(_Timed):
    kind = "lock"
    look: bool = True
    walk: bool = True


@dataclass
class Safe(_Timed):
    kind = "safe"


@dataclass
class Hide(_Timed):
    kind = "hide"
    what: tuple = ()

    def __post_init__(self):
        super().__post_init__()
        self.what = tuple(self.what) or tuple(h for h in HUD if h != "touch")       # without those, nobody can walk with a touch screen
        for h in self.what:
            _one_of("fx.hide", "part", h, HUD)


@dataclass
class Haze(_Timed):
    kind = "haze"
    fog: str = ""


@dataclass
class Sense(_Timed):
    kind = "sense"
    what: str = "darkness"
    strength: float = 1.0

    def __post_init__(self):
        super().__post_init__()
        _one_of("fx.sense", "what", self.what, SENSES)
        if not 0 < self.strength <= 1:
            raise McfaError("fx.sense", f"strength={self.strength} is not possible", "use a number above 0, up to 1")


@dataclass
class Title(Part):
    kind = "title"
    SCREEN = True
    LIMITS = {"into": (0, 60), "hold": (0, 60), "out": (0, 60), "radius": (0, 512)}
    text: "str | dict" = ""
    under: "str | dict" = ""
    bar: "str | dict" = ""
    color: str = "#ffffff"
    into: float = 0.5
    hold: float = 2.0
    out: float = 0.7
    radius: float = 32.0


@dataclass
class Toast(Part):
    kind = "toast"
    SCREEN = True
    LIMITS = {"radius": (0, 512)}
    title: "str | dict" = ""
    text: "str | dict" = ""
    radius: float = 0.0


def _one_of(where: str, name: str, value, known) -> None:
    if value not in known:
        raise McfaError(where, f"{name}={value!r} is not known", f"use {', '.join(known)}")


def ease(where: str, name: str) -> str:
    name = SHORT.get(name, name)
    if name not in EASES:
        raise McfaError(where, f"ease={name!r} is not known", f"use linear, smooth, spring, or in_, out_ or in_out_ with one of {', '.join(CURVES)}")
    return name


def eased(name: str, u: float) -> float:
    """How far it is at part u of the time. The runtime has the same in CameraPath, and Bedrock its own."""
    if u <= 0 or u >= 1:
        return min(max(u, 0.0), 1.0)
    if name == "linear":
        return u
    if name == "spring":
        return (math.sin(u * math.pi * (0.2 + 2.5 * u ** 3)) * (1 - u) ** 2.2 + u) * (1 + 1.2 * (1 - u))
    way, curve = name.rsplit("_", 1)
    if way == "out":
        return 1 - _begin(curve, 1 - u)
    if way == "in":
        return _begin(curve, u)
    return _begin(curve, 2 * u) / 2 if u < 0.5 else 1 - _begin(curve, 2 - 2 * u) / 2


def _begin(curve: str, u: float) -> float:
    if curve == "sine":
        return 1 - math.cos(u * math.pi / 2)
    if curve == "expo":
        return 0.0 if u <= 0 else 2 ** (10 * u - 10)
    if curve == "circ":
        return 1 - math.sqrt(max(0.0, 1 - u * u))
    if curve == "back":
        return 2.70158 * u ** 3 - 1.70158 * u * u
    if curve == "elastic":
        return u if u in (0, 1) else -(2 ** (10 * u - 10)) * math.sin((u * 10 - 10.75) * 2 * math.pi / 3)
    if curve == "bounce":
        v = 1 - u
        for edge, middle, low in ((1 / 2.75, 0, 0), (2 / 2.75, 1.5 / 2.75, 0.75), (2.5 / 2.75, 2.25 / 2.75, 0.9375), (9, 2.625 / 2.75, 0.984375)):
            if v < edge:
                return 1 - (7.5625 * (v - middle) ** 2 + low)
    return u ** {"quad": 2, "cubic": 3, "quart": 4, "quint": 5}[curve]
