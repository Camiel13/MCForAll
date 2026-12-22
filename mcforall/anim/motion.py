"""Small curves for building clips by hand."""
import math


def wave(period: float, phase: float = 0.0, x: float = 0.0, y: float = 0.0, z: float = 0.0):
    """A sine that repeats every `period` seconds. phase: 0..1, how far it starts into its cycle.

    With x, y or z it gives three numbers, for clip.rotate and clip.move: so many degrees or pixels to both sides. Two of them go around instead of over one line, such as a
    treetop in the wind: `clip.rotate(crown, motion.wave(6, x=1, z=1.6))`."""
    def at(t, later=0.0):
        return math.sin(2 * math.pi * (t / period + phase + later))
    return (lambda t: (x * at(t), y * at(t, 0.125), z * at(t, 0.25))) if x or y or z else at


def swing(low: float, high: float, period: float, phase: float = 0.0, down: float = 0.5):
    """Up and down between two values. down: share of the cycle for going from high to low; it starts at high."""
    def at(t):
        u = (t / period + phase) % 1.0
        w = u / down * 0.5 if u < down else 0.5 + (u - down) / (1 - down) * 0.5
        return low + (high - low) * (0.5 + 0.5 * math.cos(2 * math.pi * w))
    return at


def step(start: float, end: float):
    """From 0 to 1 between two moments, with a soft start and end."""
    def at(t):
        u = min(1.0, max(0.0, (t - start) / max(end - start, 1e-9)))
        return u * u * (3 - 2 * u)
    return at


def bump(start: float, top: float, end: float, hold: float = 0.0):
    """From 0 up to 1 at `top`, stays `hold` seconds, and goes back to 0 at `end`."""
    up, down = step(start, top), step(top + hold, end)
    return lambda t: up(t) * (1 - down(t))


def flow(points):
    """A smooth line through [(time, values), ...] that does not stop at every key and never overshoots."""
    times = [t for t, _ in points]
    rows = [v for _, v in points]
    n, size = len(points), len(rows[0])
    slopes = [[0.0] * size for _ in range(n)]
    for k in range(size):
        d = [(rows[i + 1][k] - rows[i][k]) / max(times[i + 1] - times[i], 1e-9) for i in range(n - 1)]
        for i in range(1, n - 1):
            if d[i - 1] * d[i] > 0:
                a, b = times[i] - times[i - 1], times[i + 1] - times[i]
                w1, w2 = 2 * b + a, b + 2 * a
                slopes[i][k] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])

    def at(t):
        if t <= times[0]:
            return tuple(rows[0])
        if t >= times[-1]:
            return tuple(rows[-1])
        i = next(i for i in range(n - 1) if t <= times[i + 1])
        h = times[i + 1] - times[i]
        u = (t - times[i]) / h
        a, b, c, d = 2 * u ** 3 - 3 * u * u + 1, u ** 3 - 2 * u * u + u, 3 * u * u - 2 * u ** 3, u ** 3 - u * u
        return tuple(a * rows[i][k] + b * h * slopes[i][k] + c * rows[i + 1][k] + d * h * slopes[i + 1][k] for k in range(size))
    return at


def curve(keys):
    """A number that flows through {seconds: value}. Use it where a function of the time is asked."""
    line = flow([(float(t), (float(v),)) for t, v in sorted(dict(keys).items())])
    return lambda t: line(t)[0]
