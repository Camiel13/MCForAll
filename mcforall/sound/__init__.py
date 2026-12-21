"""Sounds made from numbers: tones, noise, grains, things that are hit and throats, mixed with + and changed with what every sound can do, a few that
are ready, or your own .ogg file. `mcfa preview --sound <name>` draws one."""
from .files import Sound, from_file
from .parts import grains, hit, noise, step, tone, tune, voice, whoosh
from .synth import explosion, fire, roar, snap, thud, wing_beat

__all__ = ["Sound", "explosion", "fire", "from_file", "grains", "hit", "noise", "roar", "snap", "step", "thud", "tone", "tune", "voice", "whoosh", "wing_beat"]
