"""Authoring clips. Easing and functions are sampled here, so every platform plays the same straight lines."""
import math

from ..errors import McfaError
from ..kept import kept
from ..model.ir import FADE, MEANT, REST, Clip
from ..model.pose import sample
from .motion import flow

LATER = ("model", "_lights", "_marks", "_sounds", "_effects", "_meant", "_gate")            # what solvers do not look at
RATE = 20  # samples per second for eased keys and functions
TOLERANCE = {"rotation": 0.06, "position": 0.012, "scale": 0.002, "light": 0.01}  # keys this close to a straight line go
EASE = {
    "linear": None,
    "smooth": lambda u: u * u * (3 - 2 * u),
    "in": lambda u: u * u,
    "out": lambda u: u * (2 - u),
    "back": lambda u: 1 + 2.7 * (u - 1) ** 3 + 1.7 * (u - 1) ** 2,  # goes a tenth too far, and returns
    "hold": lambda u: 0.0 if u < 1 else 1.0,  # stays, and jumps at the key
    "flow": "flow",  # through all keys in one movement, without stopping at each
}


class ClipBuilder:
    """An animation. Each track moves one bone; values are added to the rest pose.

    A looping clip is a base: walking, standing, flying. Any other clip plays on top of the base and only takes over the
    bones that it moves, so a bite without leg tracks also works while walking.
    """

    def __init__(self, name: str, length: float, loop, speed: float = 0.0, look: float = 1.0, model=None, blend: "float | None" = None):
        if not length > 0:
            raise McfaError(f"clip {name!r}", f"length is {length}", "give a length in seconds above 0")
        if loop not in (True, False, "hold"):
            raise McfaError(f"clip {name!r}", f"loop is {loop!r}", 'use True, False or "hold"')
        if blend is not None and (not isinstance(blend, (int, float)) or not 0 <= blend <= 3):
            raise McfaError(f"clip {name!r}", f"blend is {blend!r}", "use 0 to 3 seconds")
        self.name, self.length, self.model, self.blend = name, float(length), model, None if blend is None else float(blend)
        self.loop = {True: "loop", False: "once", "hold": "hold"}[loop]
        self.speed, self.look = float(speed), float(look)
        self._tracks: dict[str, dict[str, list]] = {}
        self._layers: dict[tuple[str, str], list] = {}
        self._solvers: list = []
        self._lights: dict[str, list] = {}
        self._marks: dict[str, float] = {}
        self._sounds: list = []
        self._effects: list = []
        self._loose: list[str] = []                    # bones that physics lets fall
        self.aims = False                              # see wings.dive
        self._ground = None                            # what they fall on, when that is not flat
        self._gate = None                              # what it goes through
        self._meant: dict[str, list[str]] = {}         # what is so on purpose

    def _so_far(self) -> tuple:
        return (self.length, self.loop, self.speed, self.look, self.blend, self.aims, sum(map(len, self._tracks.values())), sum(map(len, self._layers.values())),
                *(len(x) for x in (self._solvers, self._lights, self._marks, self._sounds, self._effects, self._meant)))

    def rotate(self, bone: str, keys, ease: str = "linear") -> "ClipBuilder":
        """Turn a bone. keys: {seconds: (x, y, z)} in degrees, where 0 is the rest pose, a function seconds -> (x, y, z), or one (x, y, z) for the whole clip. ease: see poses."""
        return self._track(bone, "rotation", keys, ease)

    def move(self, bone: str, keys, ease: str = "linear") -> "ClipBuilder":
        """Shift a bone in pixels. Same keys as rotate."""
        return self._track(bone, "position", keys, ease)

    def scale(self, bone: str, keys, ease: str = "linear") -> "ClipBuilder":
        """Scale a bone and its children; (1, 1, 1) is normal, and one number goes for all three. Same keys as rotate."""
        return self._track(bone, "scale", keys, ease)

    def add(self, bone: str, rotate=None, move=None, scale=None, ease: str = "smooth") -> "ClipBuilder":
        """Put movement on top of what the bone already does in this clip. Same keys as rotate, as often as you like.
        Rotations and shifts add up, scales multiply. rotate, move, scale: what comes on top, each written as in rotate."""
        bone = getattr(bone, "name", bone)
        for channel, keys in (("rotation", rotate), ("position", move), ("scale", scale)):
            if keys is not None:
                track = self._keys(f"clip {self.name!r}, bone {bone!r} {channel}", keys, ease)
                self._layers.setdefault((bone, channel), []).append(track)
        return self

    def poses(self, keys, ease="smooth", lag: float = 0.0) -> "ClipBuilder":
        """Go from pose to pose: clip.poses({0.4: "crouch", 0.55: "leap"}, ease={0.55: "in"}, lag=0.03).

        keys: {seconds: pose}: the name of a model.pose, "rest", turns such as {"neck": -40, "jaw": 25}, or a pose itself such as
        crouch.mirrored() or crouch.part(0.5). It starts at rest unless there is a pose at 0. At the end a loop is back where it began, and an
        action at rest; give a pose for the last moment to change that.
        ease: the way to every pose, one of linear, smooth, in (speeds up, for a blow), out, back (goes too far and returns), hold (stays, then
        jumps) and flow (through all of them without stopping), or per moment: {0.55: "in", 1: "back"}, and smooth for the others.
        lag: seconds between a moving bone and the next one on it, so that a movement runs from the body outwards; 0.02 to 0.06 is lively.
        The tips, such as a jaw or a hand, are there exactly at the moment in keys and what they hang on is ahead: clip.mark("hit", 0.55)
        stays right. A blow looks heavier when it stays there a moment: {0.55: "leap", 0.65: "leap"}.
        It comes on top of everything else in the clip. Feet stay on the ground with gait.stand(clip, legs) after it.
        """
        from .poses import play
        play(self, keys, ease, lag)
        return self

    def light(self, name: str, keys, ease: str = "smooth") -> "ClipBuilder":
        """Change how strong a light glows. keys: {seconds: strength}, a function seconds -> strength, or one number for the whole clip.
        1 is as painted, 0 is off, 2 is twice as bright. A light belongs to bones: model.bone(..., light="throat")."""
        where = f"clip {self.name!r}, light {name!r}"
        if name in self._lights:
            raise McfaError(where, "this light is set twice", "put all keys in one call")
        if isinstance(keys, (int, float)):
            keys = {0: keys}
        keys = (lambda t, f=keys: (f(t),) * 3) if callable(keys) else {t: (v,) * 3 for t, v in dict(keys).items()}
        self._lights[name] = [(t, max(0.0, v[0])) for t, v in _reduced(self._keys(where, keys, ease), TOLERANCE["light"])]
        return self

    def fade(self, keys, ease: str = "smooth") -> "ClipBuilder":
        """Let the whole model become see-through, with what glows on it and its shadow. keys: {seconds: how much there is to see} or a function; 1 is solid, 0 is gone. For a ghost, somebody
        who appears or goes up in smoke: `fade({0: 1, 2: 0})` in a clip `death`, with `on_death=False` for no cloud. After the clip it is solid again, unless that ends with its last pose (`loop="hold"`)
        or the next clip fades too. Hitbox and name stay: for nobody to see it at all there is the effect of invisibility."""
        if FADE in self._lights:
            raise McfaError(f"clip {self.name!r}", "fade is called twice", "put all keys in one call")
        self.light(FADE, keys, ease)
        if any(v > 1 for _, v in self._lights[FADE]):
            raise McfaError(f"clip {self.name!r}, fade", "more than 1 is not possible: that is solid", "use 0 to 1")
        return self

    def gate(self, locator: str, start: float = 0.0, end: "float | None" = None, out: bool = False) -> "ClipBuilder":
        """Let it go through a gate, such as a rift or a mirror: what is past that plane is not drawn, so it goes in with its nose first and is gone when its tail is in.

        locator: where the gate is and which way it looks: a place ahead of its nose, on a bone that stays level. The gate stands still in the world from `start` on, and lets go at `end` (default: the
        end of the clip). An effect that comes out of the same locator from that moment on stays there too: `clip.effect("rift", "gate", 0.2)`. out: it comes out of the gate: only what is past it
        is drawn, so all of it has to be behind the locator at `start`. The clip moves nothing by itself: let the creature fly through with a dash or a leap, and end in time with fade to 0
        when it goes somewhere else after that. On Bedrock nothing can be cut off: there it fades while it goes through."""
        where = f"clip {self.name!r}, gate"
        if self._gate is not None:
            raise McfaError(where, "it has a gate already", "one for each clip: go in with one, and come out with the next")
        start, end = self._moment("gate", start), self._moment("gate", self.length if end is None else end)
        if end - start < 0.1:
            raise McfaError(where, f"it lets go at {end:g}s and begins at {start:g}s", "give it the time to go through: end after start")
        self._gate = (start, end, getattr(locator, "name", locator), bool(out))
        return self

    def mark(self, name: str, at: float) -> "ClipBuilder":
        """Name a moment, for example "hit": behaviors do their damage exactly then."""
        self._marks[name] = self._moment(f"mark {name!r}", at)
        return self

    def sound(self, sound, at: float = 0.0, volume: float = 1.0, pitch: float = 1.0) -> "ClipBuilder":
        """Play a sound at a moment in the clip: the name of one of your own (mod.sound), the sound itself such as `sound.roar()`, or a list of
        those to take one of each time, or a vanilla id such as "entity.wolf.growl"."""
        self._sounds.append((self._moment(f"sound {sound!r:.40}", at), sound, float(volume), float(pitch)))
        return self

    def effect(self, effect, locator: str, start: float = 0.0, end: "float | None" = None) -> "ClipBuilder":
        """Let an effect, a name (mod.effect) or `fx...` itself, come out of a locator or a bone, from start to end. It follows the locator while it moves."""
        start = self._moment(f"effect {effect!r:.40}", start)
        self._effects.append((start, self._moment(f"effect {effect!r:.40}", self.length if end is None else end), effect, getattr(locator, "name", locator)))
        return self

    def on_purpose(self, what: str, *bones) -> "ClipBuilder":
        """Say that something in this clip is meant to be so, and `mcfa check` is silent about it: `clip.on_purpose("ground", "shard*")` for pieces that fall away under the ground.

        what: "ground", "overlap", "slide", "reach", "snap", "shake", "jump", "wings", "patter", "air" or "swoop", as the warning itself says. bones: only these, or their names, with * for any text; without them the whole clip."""
        if what not in MEANT:
            raise McfaError(f"clip {self.name!r}, on_purpose", f"there is no warning {what!r}", f"use one of: {', '.join(MEANT)}")
        self._meant.setdefault(what, []).extend([getattr(b, "name", b) for b in bones] or ["*"])
        return self

    def _moment(self, what: str, at: float) -> float:
        if not 0 <= at <= self.length + 1e-9:
            raise McfaError(f"clip {self.name!r}, {what}", f"{at:g}s is outside the clip", f"use 0 to {self.length:g}")
        return round(float(at), 4)

    def solve(self, solver) -> "ClipBuilder":
        """Add movement that depends on the rest of the clip. solver: function Scene -> {(bone, channel): values per
        sample}, called when the clip is finished, in the order they were added. See anim/solve.py."""
        self._solvers.append(solver)
        return self

    def _track(self, bone, channel, keys, ease):
        bone = getattr(bone, "name", bone)
        where = f"clip {self.name!r}, bone {bone!r} {channel}"
        if channel in self._tracks.get(bone, {}):
            raise McfaError(where, "this track is set twice", "put all keys in one call, or use clip.add for movement on top")
        self._tracks.setdefault(bone, {})[channel] = self._keys(where, keys, ease)
        return self

    def _keys(self, where, keys, ease):
        if ease not in EASE:
            raise McfaError(where, f"unknown easing {ease!r}", f"use {', '.join(EASE)}")
        if isinstance(keys, (int, float)) or isinstance(keys, (tuple, list)) and keys and all(isinstance(v, (int, float)) for v in keys):
            keys = {0.0: keys}                         # one value: the whole clip
        if callable(keys):
            points = [(t, keys(t)) for t in self.times()]
        else:
            points = sorted((float(t), v) for t, v in dict(keys).items())
        if not points:
            raise McfaError(where, "it has no keys", "add at least one key, for example {0: (0, 0, 0)}")
        out = []
        for t, value in points:
            if isinstance(value, (int, float)) and (value == 0 or where.endswith("scale")):
                value = (value,) * 3                   # 0 is the rest pose, and a size goes in every direction
            try:
                x, y, z = (float(v) for v in value)
            except (TypeError, ValueError):
                raise McfaError(f"{where} at {t:g}s", f"expected three numbers, got {value!r}", "write it as (x, y, z)") from None
            if not 0 <= t <= self.length + 1e-9:
                raise McfaError(f"{where} at {t:g}s", f"the clip runs from 0 to {self.length:g}s", "move the key or make the clip longer")
            out.append((t, (x, y, z)))
        return _sampled(out, EASE[ease])

    def set(self, speed: "float | None" = None, look: "float | None" = None, blend: "float | None" = None, loop=None) -> "ClipBuilder":
        """Change what was said when the clip was made, for one that came from a file: `model.find_clip("walk").set(speed=1.4)`. speed, look, blend, loop: as in model.clip; None leaves it."""
        new = ClipBuilder(self.name, self.length, {"loop": True, "once": False, "hold": "hold"}[self.loop] if loop is None else loop, self.speed if speed is None else speed, self.look if look is None else look, self.model,
                          self.blend if blend is None else blend)
        self.loop, self.speed, self.look, self.blend = new.loop, new.speed, new.look, new.blend
        return self

    def times(self) -> list[float]:
        """The moments at which functions are sampled, from 0 up to and including the end."""
        n = max(1, math.ceil(self.length * RATE - 1e-6))
        return [self.length * i / n for i in range(n + 1)]

    def build(self) -> Clip:
        tracks, short, fits = self._solved() if not self._solvers or self.model is None else kept("clip", (self.model._skeleton(), {k: v for k, v in vars(self).items() if k not in LATER}), self._solved, self.model._known())
        return Clip(self.name, self.length, self.loop, tracks, self._lights, self.speed, self.look, self._marks,
                    sorted(self._sounds, key=lambda x: x[0]), sorted(self._effects, key=lambda x: x[:2]), list(self._loose), short, fits, self.blend, self.aims, self._ground, self._meant, self._gate)

    def _solved(self) -> tuple:
        """The keys of every bone when all solvers have had their turn, and which feet and hands do not reach their place."""
        tracks = {b: dict(channels) for b, channels in self._tracks.items()}
        times, missed, fits = self.times(), {}, {}

        def put(bone, channel, values):
            """Add values per sample to whatever the track already does."""
            old = tracks.setdefault(bone, {}).get(channel, [(0.0, REST[channel])])
            mix = (lambda a, b: a * b) if channel == "scale" else (lambda a, b: a + b)
            tracks[bone][channel] = [(round(t, 4), tuple(round(mix(a, b), 4) + 0.0 for a, b in zip(sample(old, t), v)))
                                     for t, v in zip(times, values)]
        for (bone, channel), layers in self._layers.items():
            for keys in layers:
                put(bone, channel, [sample(keys, t) for t in times])
        if self._solvers:
            from .solve import Scene
            own = {}                                   # per bone of a leg: what the clip does with it apart from standing, walking or flying
            for solver in self._solvers:
                before = {}
                for bone in getattr(solver, "whole", ()):          # the last one that says how a leg stands counts: two of them do not add up
                    if bone in own:
                        before[bone], tracks[bone] = tracks.get(bone, {}), dict(own[bone])
                    else:
                        own[bone] = dict(tracks.get(bone, {}))
                scene = Scene(self, tracks, times, missed)
                scene.before = before
                for (bone, channel), values in solver(scene).items():
                    put(bone, channel, values)
                fits |= scene.fits
        tracks = {b: {c: _reduced(keys, TOLERANCE[c]) for c, keys in channels.items()} for b, channels in tracks.items()}
        short = {b: (round(max(miss), 2), round(times[miss.index(max(miss))], 4)) for b, miss in missed.items() if max(miss) > 0.1}
        return tracks, short, fits


def _reduced(keys, tolerance: float):
    """Leave out keys that lie on the straight line between their neighbours."""
    keep, start = [keys[0]], 0
    while start < len(keys) - 1:
        end = start + 1
        while end + 1 < len(keys) and _straight(keys, start, end + 1, tolerance):
            end += 1
        keep.append(keys[end])
        start = end
    return keep


def _straight(keys, i: int, j: int, tolerance: float) -> bool:
    (t0, a), (t1, b) = keys[i], keys[j]
    for t, v in keys[i + 1:j]:
        u = (t - t0) / max(t1 - t0, 1e-9)
        if any(abs(p + (q - p) * u - x) > tolerance for p, q, x in zip(a, b, v)):
            return False
    return True


def _sampled(keys, curve):
    if curve == "flow":
        line = flow(keys)
        start, end = keys[0][0], keys[-1][0]
        n = max(1, math.ceil((end - start) * RATE)) if len(keys) > 1 else 0
        moments = sorted({start + (end - start) * i / n for i in range(n + 1)} | {t for t, _ in keys}) if n else [start]
        return [(round(t, 4), tuple(round(v, 4) + 0.0 for v in line(t))) for t in moments]
    out = []
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        n = 1 if curve is None or a == b else max(1, math.ceil((t1 - t0) * RATE))
        for i in range(n):
            u = i / n
            w = curve(u) if curve else u
            out.append((t0 + (t1 - t0) * u, tuple(p + (q - p) * w for p, q in zip(a, b))))
    out.append(keys[-1])
    return [(round(t, 4), tuple(round(v, 4) + 0.0 for v in value)) for t, value in out]
