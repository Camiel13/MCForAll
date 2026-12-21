"""Sounds made from numbers: roars, wings, fire and blasts, or your own .ogg file."""
from .files import Sound, from_file
from .synth import explosion, fire, roar, snap, thud, wing_beat

__all__ = ["Sound", "explosion", "fire", "from_file", "roar", "snap", "thud", "wing_beat"]
