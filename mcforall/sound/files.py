"""Sounds as samples, and as .ogg files for both platforms."""
import hashlib
import shutil
import subprocess
from pathlib import Path

import numpy as np

from ..errors import McfaError

RATE = 44100


class Sound:
    """One sound: mono samples from -1 to 1, or the bytes of an .ogg file. One channel, so that the game can place it.
    make: a function that returns the samples, called when they are needed. key: text that changes when the sound does."""

    def __init__(self, samples: "np.ndarray | None" = None, ogg: "bytes | None" = None, make=None, key: "str | None" = None):
        self.ogg, self.key = ogg, key
        self._samples, self._make = samples, make

    @property
    def samples(self) -> "np.ndarray | None":
        if self._samples is None and self._make:
            self._samples = self._make()
        return self._samples

    @property
    def length(self) -> float:
        return 0.0 if self.samples is None else len(self.samples) / RATE

    def encoded(self, cache: "Path | None" = None) -> bytes:
        """The .ogg file. cache: folder that remembers earlier results, because encoding is slow."""
        if self.ogg is not None:
            return self.ogg
        raw = None if self.key else self._raw()
        kept = cache / f"{hashlib.sha256(self.key.encode() if self.key else raw).hexdigest()[:24]}.ogg" if cache else None
        if kept and kept.is_file():
            return kept.read_bytes()
        raw = raw or self._raw()
        tool = shutil.which("ffmpeg")
        if not tool:
            raise McfaError("sound", "ffmpeg is needed to write .ogg files and is not installed",
                            "install it (Debian: sudo apt install ffmpeg), or use sound.from_file with an .ogg of your own")
        run = subprocess.run([tool, "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-c:a", "libvorbis", "-q:a", "3",
                              "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact", "-f", "ogg", "-"], input=raw, capture_output=True)
        if run.returncode or not run.stdout:
            raise McfaError("sound", f"ffmpeg failed: {run.stderr.decode(errors='replace').strip()[:200]}", "check that this ffmpeg has libvorbis")
        if kept:
            cache.mkdir(parents=True, exist_ok=True)
            kept.write_bytes(run.stdout)
        return run.stdout

    def _raw(self) -> bytes:
        return np.clip(np.round(self.samples * 32767), -32768, 32767).astype("<i2").tobytes()


def from_file(path) -> Sound:
    """An .ogg file (Vorbis, one channel) from your project. Use only sounds that you may share."""
    path = Path(path)
    data = path.read_bytes() if path.is_file() else b""
    if not data:
        raise McfaError(f"sound {path}", "the file does not exist or is empty", "give a path to an .ogg file")
    if data[:4] != b"OggS" or b"\x01vorbis" not in data[:128]:
        raise McfaError(f"sound {path}", "this is not an Ogg Vorbis file", "convert it, for example: ffmpeg -i in.wav -ac 1 -c:a libvorbis out.ogg")
    return Sound(ogg=data)
