"""Attacks with a wind-up, a hit and a recovery, so that a player can see them coming."""
from ..errors import McfaError
from .motion import step


class Strike:
    """Timing of one attack, in seconds: pull back until `windup`, strike until `hit`, stay for `hold`, recover until `end`.

    Call it as a curve: strike(back, forward) is a function of the time that goes from 0 to back, through forward at the
    hit, and to 0 again. Values are numbers or (x, y, z).
    """

    def __init__(self, clip, windup: float, hit: float, hold: float = 0.1, end: "float | None" = None):
        end = clip.length if end is None else end
        if not 0 < windup < hit <= hit + hold < end <= clip.length + 1e-9:
            raise McfaError(f"clip {clip.name!r}", "the moments of the attack are not in order", "use 0 < windup < hit < hit + hold < end")
        self.windup, self.hit, self.hold, self.end = windup, hit, hold, end
        clip.mark("hit", hit)

    def __call__(self, back, forward, late: float = 0.0, settle: float = 0.0):
        """late: seconds later than the hit, for parts that follow. settle: part of `back` that it swings to after the hit."""
        flat = not isinstance(back, (tuple, list))
        a, b = ((back,), (forward,)) if flat else (back, forward)
        pull, go = step(late, self.windup + late), _fast(self.windup + late, self.hit + late)
        rest = step(self.hit + self.hold + late, self.end)

        def at(t):
            p, g, r = pull(t), go(t), rest(t)
            out = tuple((x * p * (1 - g) + y * g) * (1 - r) + x * settle * g * 4 * r * (1 - r) for x, y in zip(a, b))
            return out[0] if flat else out
        return at


def _fast(start, end):
    """Speeds up until the moment it lands."""
    return lambda t: min(1.0, max(0.0, (t - start) / max(end - start, 1e-9))) ** 2.2
