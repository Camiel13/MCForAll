"""Necks and tails: waves that run through them, and swinging after the body."""
import math

from .solve import lie, trail


def wave(clip, chain, yaw: float = 0.0, pitch: float = 0.0, cycles: int = 1, lag: float = 0.1, grow: float = 1.0, phase: float = 0.0):
    """A wave that runs from the first bone to the last. yaw, pitch: degrees per bone. cycles: per loop of the clip.
    lag: how much later every next bone moves, as part of a cycle. grow: factor per bone, above 1 swings more at the end."""
    for i, bone in enumerate(chain):
        size = grow ** i

        def turn(t, i=i, size=size):
            u = 2 * math.pi * (cycles * t / clip.length - lag * i + phase)
            return pitch * size * math.cos(u), yaw * size * math.sin(u), 0.0
        clip.add(bone, rotate=turn)
    return clip


def bend(clip, chain, keys, ease: str = "smooth", spread=None):
    """Bend the whole chain: keys {seconds: (x, y, z)} are the total turn, shared by its bones. spread: share per bone."""
    n = len(chain)
    spread = spread or [1 / n] * n
    for bone, share in zip(chain, spread):
        if callable(keys):
            clip.add(bone, rotate=lambda t, s=share: tuple(v * s for v in keys(t)))
        else:
            clip.add(bone, rotate={t: tuple(v * share for v in value) for t, value in dict(keys).items()}, ease=ease)
    return clip


def follow(clip, chain, stiffness: float = 1.6, damping: float = 0.55, weight: float = 0.6, sway: float = 0.5, pin: float = 0.0):
    """Let a tail or neck swing after whatever the body does in this clip. Call it after the movement of the body.

    stiffness: swings per second. damping: 1 does not swing back. weight: how much turns make it lag, sway: shifts.
    pin: 0..1, keeps the far end calm, for a neck with a head on it.
    """
    return clip.solve(trail(chain, stiffness, damping, weight, sway, pin))


def rest_on_ground(clip, bones, floor: float = 0.3, ease: float = 0.5):
    """Bend a tail or neck up wherever it would go through the ground. Call it after all other movement.
    floor: height at which the last bone lies, in pixels. ease: how much higher every earlier bone stays."""
    return clip.solve(lie(list(bones), floor, ease))
