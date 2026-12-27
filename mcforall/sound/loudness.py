"""Loudness, peak and clipping analysis for mono and Ogg Vorbis sounds."""
import hashlib
import math
import shutil
import struct
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from ..errors import McfaError
from ..kept import UNKNOWN, kept
from .files import RATE, Sound

CLIP_LEVEL = 0.999      # amplitude at or above this counts as clipped (catches int16 max and Vorbis overshoot)
SILENT_PEAK = 1e-4      # -80.0 dBFS peak; below this counts as silent
MIN_PEAK_DBFS = -18.0   # below this peak the asset is too quiet / under-normalized
WINDOW = 0.4            # seconds: loudness is that of the loudest part this long, so a long tail does not make a bang "quiet"
MIN_RMS_DBFS = -30.0    # below this RMS the asset is too quiet
MAX_RMS_DBFS = -8.0     # above this RMS the asset is very loud / heavily compressed

_OGG_CACHE: dict[bytes, "SoundStats"] = {}
_CACHE_LIMIT = 256


@dataclass(frozen=True)
class SoundStats:
    """Measured loudness and peak statistics for one sound asset. rms: of its loudest 0.4 seconds."""
    duration: float
    peak: float
    peak_dbfs: float
    rms: float
    rms_dbfs: float
    clipped: int
    channels: int
    finite: bool = True
    source: str = "samples"
    overshoot: bool = False  # True when raw samples were clean but Ogg Vorbis encoding clipped

    def to_dict(self) -> dict:
        return asdict(self)


def dbfs(amplitude: float) -> float:
    """Convert linear amplitude (1.0 = full scale) to dBFS."""
    return -math.inf if amplitude <= 0.0 else 20.0 * math.log10(amplitude)


def _vorbis_info(data: bytes) -> tuple[int, int]:
    """Read (channels, sample_rate) from an Ogg Vorbis identification header."""
    at = data.find(b"\x01vorbis", 0, 256)
    if at < 0 or at + 16 > len(data):
        return 1, RATE
    channels = data[at + 11] or 1
    rate = struct.unpack_from("<I", data, at + 12)[0] or RATE
    return channels, rate


def _loudest_rms(x: np.ndarray, size: int) -> float:
    """RMS of the loudest stretch of this many samples; of everything when it is shorter."""
    power = np.concatenate([[0.0], np.cumsum(x * x)])
    size = min(max(size, 1), len(x))
    return float(np.sqrt(max((power[size:] - power[:-size]).max(), 0.0) / size))


def _stats_from_samples(samples: np.ndarray, sample_rate: int = RATE, channels: int = 1, source: str = "samples") -> SoundStats:
    x = np.asarray(samples, dtype=np.float64)
    if x.size == 0:
        return SoundStats(0.0, 0.0, -math.inf, 0.0, -math.inf, 0, channels, True, source)
    if not np.all(np.isfinite(x)):
        return SoundStats(x.size / (sample_rate * max(channels, 1)), math.inf, math.inf, math.inf, math.inf, 0, channels, False, source)
    peak = float(np.abs(x).max())
    rms = _loudest_rms(x, int(WINDOW * sample_rate) * max(channels, 1))
    clipped = int(np.sum(np.abs(x) >= CLIP_LEVEL))
    duration = x.size / (sample_rate * max(channels, 1))
    return SoundStats(duration, peak, dbfs(peak), rms, dbfs(rms), clipped, channels, True, source)


def decode_ogg(data: bytes) -> tuple[np.ndarray, int, int]:
    """Decode Ogg Vorbis bytes to float32 samples at native rate and channel count."""
    tool = shutil.which("ffmpeg")
    if not tool:
        raise McfaError("sound", "ffmpeg is needed to decode .ogg audio and is not installed",
                        "install it (Debian: sudo apt install ffmpeg)")
    channels, rate = _vorbis_info(data)
    run = subprocess.run(
        [tool, "-v", "error", "-i", "pipe:0", "-f", "f32le", "pipe:1"],
        input=data, capture_output=True,
    )
    if run.returncode != 0:
        detail = run.stderr.decode(errors="replace").strip().splitlines()
        msg = detail[0][:160] if detail else f"exit code {run.returncode}"
        raise McfaError("sound", f"could not decode .ogg audio ({msg})",
                        "check the file or re-export it as mono Ogg Vorbis")
    return np.frombuffer(run.stdout, dtype="<f4"), rate, channels


def measure_ogg(data: bytes) -> SoundStats:
    """Measure an Ogg Vorbis byte stream, cached in memory by SHA-256."""
    digest = hashlib.sha256(data).digest()
    if digest in _OGG_CACHE:
        return _OGG_CACHE[digest]
    samples, rate, channels = decode_ogg(data)
    stats = _stats_from_samples(samples, rate, channels, source="ogg")
    if len(_OGG_CACHE) >= _CACHE_LIMIT:
        _OGG_CACHE.clear()
    _OGG_CACHE[digest] = stats
    return stats


def measure(sound: Sound, cache: "Path | None" = None, encoded: bool = True) -> SoundStats:
    """Measure one Sound. When encoded=True and ffmpeg is available, measures the shipped .ogg output."""
    if sound.ogg is not None:
        return measure_ogg(sound.ogg)
    return kept("loudness", (sound.key or UNKNOWN, encoded, bool(shutil.which("ffmpeg"))), lambda: _measured(sound, cache, encoded))


def _measured(sound: Sound, cache: "Path | None", encoded: bool) -> SoundStats:
    raw = _stats_from_samples(sound.finished, RATE, 1, source="samples")
    if not raw.finite or raw.duration == 0.0 or not encoded or not shutil.which("ffmpeg"):
        return raw
    ogg_stats = measure_ogg(sound.encoded(cache))
    if ogg_stats.clipped > 0 or ogg_stats.peak >= 1.0:
        if raw.clipped == 0 and raw.peak < 1.0:
            return SoundStats(**{**ogg_stats.to_dict(), "overshoot": True})
        return ogg_stats
    if raw.clipped > 0 or raw.peak >= 1.0:
        return SoundStats(**{**ogg_stats.to_dict(), "peak": max(ogg_stats.peak, raw.peak),
                             "peak_dbfs": max(ogg_stats.peak_dbfs, raw.peak_dbfs), "clipped": raw.clipped})
    return ogg_stats
