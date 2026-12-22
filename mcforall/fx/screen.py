"""Effects on the screen of a player: the camera, a fade, a flash, the controls, what is in view. Each is an effect like any other: add it with +, and let it come later with .after()."""
import math

from ..errors import McfaError
from .effect import Effect
from .parts import Camera, Fade, Haze, Hide, Lock, Sense, Shake, Shot, Title, Toast, View, ease as _ease


def _only(part, length: float) -> Effect:
    return Effect(parts=[part], length=max(0.05, length))


def shake(strength: float = 0.5, seconds: float = 0.3, radius: float = 16.0, way: str = "both") -> Effect:
    """The camera shakes, harder close by: a step of a giant, a blast, an engine. strength: 1 is a heavy blow. radius: in blocks; 0 is only for the player whom it is
    about. way: "turn", "move" or "both"."""
    return _only(Shake(float(strength), float(seconds), float(radius), way), seconds)


def fade(color: str = "#000000", into: float = 0.5, hold: float = 0.5, out: float = 0.5, radius: float = 16.0) -> Effect:
    """The whole view goes to one color and comes back: another place, another time, a dream, a death. into, hold, out: seconds, together 0.5 or more. What changes behind
    it happens in the middle: `fx.fade() + fx.camera(...).after(0.6)`."""
    return _only(Fade(color, float(into), float(hold), float(out), float(radius)), into + hold + out)


def shot(at=(-5, 2, 0), look=(0, 1, 0), seconds: float = 1.0, ease: str = "smooth", hold: float = 0.0) -> Shot:
    """A place for the camera in fx.camera. at, look: where it stands and what it looks at, as (ahead, up, right) in blocks from the effect: (-5, 2, 0) is behind it, and
    (4, 1, 0) looks it in the face. seconds: how long it takes to get there; 0 cuts. hold: how long it then stays. ease: linear, smooth, spring, or in_, out_
    or in_out_ with sine, quad, cubic, quart, quint, expo, circ, back, elastic or bounce."""
    try:
        at, look = (tuple(float(v) for v in p) for p in (at, look))
        if len(at) != 3 or len(look) != 3 or max(map(abs, (*at, *look))) > 256:
            raise ValueError
    except (TypeError, ValueError):
        raise McfaError("fx.shot", f"at={at!r}, look={look!r} is not possible", "give (ahead, up, right) in blocks, such as (-5, 2, 0)") from None
    if at == look:
        raise McfaError("fx.shot", "it stands on what it looks at", "give at and look different places")
    if not 0 <= seconds <= 60 or not 0 <= hold <= 120:
        raise McfaError("fx.shot", f"seconds={seconds}, hold={hold} is not possible", "use 0 to 60 seconds, and a hold of 0 to 120")
    return Shot(at, look, float(seconds), _ease("fx.shot", ease), float(hold))


def circling(radius: float = 6.0, height: float = 2.0, turn: float = 360.0, seconds: float = 6.0, begin: float = 180.0, look=(0, 1, 0), into: float = 0.0) -> list:
    """The shots of a camera that goes around something, for fx.camera. turn: how many degrees, below 0 the other way. begin: where, 0 is in front and 180 behind. into:
    seconds to get to where it begins; 0 cuts."""
    steps = max(1, math.ceil(abs(turn) / 15))
    places = [math.radians(begin + turn * i / steps) for i in range(steps + 1)]
    return [shot((radius * math.cos(a), height, radius * math.sin(a)), look, into if i == 0 else seconds / steps, "smooth" if i == 0 else "linear") for i, a in enumerate(places)]


def camera(*shots, back: float = 0.6, around: str = "effect", follow: bool = False, radius: float = 32.0) -> Effect:
    """Takes the camera out of the hands of the players near it and brings it along `shots`, made with fx.shot or fx.circling: the boss that wakes up, the door that opens
    far away, a last blow in slow turns. Then it goes back in `back` seconds.

    around: "effect", or "viewer": then every player sees their own body. follow: the camera goes along when that moves. radius: for whom, in blocks; 0 is only for
    the player whom it is about: who uses the item, who rides the creature. It never stands inside a wall: it comes closer. Who dies, or goes to
    another world, looks out of their own eyes again. The player can still walk: add fx.lock for a scene."""
    flat = [s for part in shots for s in (part if isinstance(part, (list, tuple)) else [part])]
    if not flat or not all(isinstance(s, Shot) for s in flat):
        raise McfaError("fx.camera", "it needs places to go to", "write fx.camera(fx.shot((-5, 2, 0)), fx.shot((4, 1, 0), hold=2))")
    part = Camera(flat, float(back), around, bool(follow), float(radius))
    return _only(part, part.lasts())


def view(of: str = "behind", seconds: float = 3.0, radius: float = 0.0) -> Effect:
    """The players look from "behind" themselves, at their own face ("front") or out of their "eyes" for some seconds: a somersault, a ride, a dance. Then as they had it."""
    return _only(View(float(seconds), float(radius), of), seconds)


def lock(seconds: float = 3.0, look: bool = True, walk: bool = True, radius: float = 0.0) -> Effect:
    """The players cannot look around or walk for some seconds: during a scene, a stun, a cast."""
    if not look and not walk:
        raise McfaError("fx.lock", "it locks nothing", "leave look or walk True")
    return _only(Lock(float(seconds), float(radius), bool(look), bool(walk)), seconds)


def hide(*what, seconds: float = 3.0, radius: float = 0.0) -> Effect:
    """Parts of the screen go away for some seconds; without names all of them. what: hotbar, health, food, armor, air, experience, crosshair, effects, mount, item_name, and on
    Bedrock also tips, paper_doll and touch (the buttons to walk with, which only go when you name them)."""
    return _only(Hide(float(seconds), float(radius), what), seconds)


def haze(fog: str, seconds: float = 4.0, radius: float = 16.0) -> Effect:
    """The players see a fog of `mod.fog(...)` for some seconds, wherever they go: gas, dust, a spell. It comes and goes in the `blend` of that fog. For a place or around a
    creature: a zone, or fx.fog_around."""
    return _only(Haze(float(seconds), float(radius), str(fog)), seconds)


def sense(what: str = "darkness", seconds: float = 4.0, strength: float = 1.0, radius: float = 0.0) -> Effect:
    """What the game itself does to a view: darkness (that breathes, as of the warden), blindness, nausea, night_vision or frost (ice along the edges, and slow feet). strength:
    only for frost, 0 to 1."""
    return _only(Sense(float(seconds), float(radius), what, float(strength)), seconds)


def title(text: str = "", under: str = "", bar: str = "", color: str = "#ffffff", into: float = 0.5, hold: float = 2.0, out: float = 0.7, radius: float = 32.0) -> Effect:
    """Large words in the middle of the screen, smaller ones under them, and a line above the hotbar (bar): the name of a boss, of a place, a warning."""
    if not (text or under or bar):
        raise McfaError("fx.title", "there are no words in it", 'write fx.title("The Hollow King")')
    return _only(Title(str(text), str(under), str(bar), color, float(into), float(hold), float(out), float(radius)), into + hold + out)


def toast(title: str, text: str = "", radius: float = 0.0) -> Effect:
    """A small message that slides in at the top: a discovery, a quest, a gift."""
    return _only(Toast(str(title), str(text), float(radius)), 1.0)
