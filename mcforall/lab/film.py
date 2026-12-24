"""Films the hidden client (and its silent virtual audio sink) while console commands run at their time."""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image

from ..errors import McfaError
from ..preview.render import sheet
from . import lab

RATE = 24
AUDIO_RATE = 48000
SILENT = -60.0          # dB; a film with a peak below this has no sound that anyone can hear


def atempo_filter(slow: float) -> str:
    """Build an ffmpeg ``atempo`` filter chain that restores audio speed after slowed capture."""
    if slow <= 0:
        raise McfaError("lab film", f"slow must be positive, got {slow}", "pass a positive --slow value")
    factors: list[float] = []
    remaining = float(slow)
    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        factors.append(0.5)
        remaining /= 0.5
    factors.append(remaining)
    return ",".join(f"atempo={f:.6g}" for f in factors)


def _resolve_audio_source(audio: bool | str) -> str | None:
    """Resolve the PulseAudio/PipeWire monitor source for film capture, or None when video-only."""
    if audio is False:
        return None
    require = audio is True
    if not lab.has_ffmpeg_pulse():
        if require:
            raise McfaError(
                "lab film",
                "this ffmpeg build does not support PulseAudio input (`-f pulse`)",
                "install ffmpeg with PulseAudio support, or record with --no-audio",
            )
        return None
    if not lab.audio_available():
        if require:
            raise McfaError(
                "lab film",
                "pactl or a running PulseAudio/PipeWire server is unavailable",
                "install pulseaudio-utils and start PipeWire/PulseAudio, or record with --no-audio",
            )
        return None
    sink = lab.current_audio_sink()
    if not sink or not sink.get("name"):
        if require:
            raise McfaError(
                "lab film",
                "the lab client does not have an active virtual audio sink",
                "start the lab with `mcfa lab start --audio`, or record with --no-audio",
            )
        return None
    return f"{sink['name']}.monitor"


def build_ffmpeg_command(
    out: Path,
    seconds: float,
    slow: float = 1.0,
    *,
    size: tuple[int, int] | None = None,
    display: str | None = None,
    audio_source: str | None = None,
) -> list[str]:
    """Assemble the ffmpeg command line for recording the lab screen with optional audio."""
    width, height = size or lab.SIZE
    disp = display or lab.DISPLAY
    long = ["-t", f"{seconds * slow:g}"]                # of what comes in: behind the inputs it would be about the film, which is `slow` times shorter
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        *long, "-f", "x11grab", "-draw_mouse", "0", "-framerate", f"{RATE / slow:g}",
        "-video_size", f"{width}x{height}", "-i", disp,
    ]
    if audio_source:
        cmd += [*long, "-thread_queue_size", "512", "-f", "pulse", "-ac", "2", "-ar", str(AUDIO_RATE), "-i", audio_source]
    cmd += [
        "-vf", f"setpts=PTS/{slow:g}",
        "-r", str(RATE),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
    ]
    if audio_source:
        if slow != 1:
            cmd += ["-af", atempo_filter(slow)]
        cmd += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
    cmd += ["-movflags", "+faststart", str(out)]
    return cmd


def film(
    out: Path,
    seconds: float,
    steps: list[tuple[float, object]],
    slow: float = 1.0,
    pictures: int = 12,
    columns: int = 4,
    *,
    audio: bool | str = "auto",
) -> dict:
    """Record the client's screen (and virtual audio sink when available).

    steps: (second, console command or function).
    slow: run the game this many times slower and speed the film up again, which makes it smooth on a slow computer.
    audio: ``"auto"`` records sound when the lab client has a virtual audio sink; ``True`` requires sound
    (raising ``McfaError`` if audio tools or sink are missing); ``False`` records video only.
    Writes an ``.mp4`` and a contact sheet.
    """
    if not shutil.which("ffmpeg"):
        raise McfaError("lab film", "ffmpeg is not installed", "install it, on Debian with `sudo apt install ffmpeg`")
    lab.frame()                                        # complains when the client is off
    audio_source = _resolve_audio_source(audio)
    if audio_source:
        client_pid = lab.alive(lab.CLIENT)
        sink = lab.current_audio_sink()
        if client_pid and sink and sink.get("name"):
            lab.move_client_audio(client_pid, sink["name"])
    out.parent.mkdir(parents=True, exist_ok=True)
    if slow != 1:
        lab.command(f"tick rate {20 / slow:g}")
    ffmpeg_cmd = build_ffmpeg_command(out, seconds, slow, audio_source=audio_source)
    lab.wake(seconds * slow + lab.WATCHED, fps=30)
    p = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE)
    began, answers = time.monotonic(), []
    try:
        for at, step in sorted(steps, key=lambda s: s[0]):
            time.sleep(max(0.0, began + at * slow - time.monotonic()))
            answers.append(step() if callable(step) else lab.command(step)[0])
        _, problem = p.communicate(timeout=seconds * slow + 60)
    finally:
        if p.poll() is None:
            p.kill()
        if slow != 1:
            lab.command("tick rate 20")
    if p.returncode:
        raise McfaError("lab film", f"ffmpeg stopped: {problem.decode(errors='replace')[-300:]}", "see whether the client still runs with `mcfa lab status`")
    times = [seconds * (i + 0.5) / pictures for i in range(pictures)]
    picture = out.with_suffix(".jpg")
    stills(out, times, (384, 288), columns, picture)
    peak = loudest(out) if audio_source else None
    if audio is True and (peak is None or peak < SILENT):
        raise McfaError("lab film", f"the film has a sound track, but it is silent (peak {peak} dB)",
                        "let something make a sound with --do, and see `pactl list sink-inputs`: the client has to play on the sink of the lab")
    return {"film": out, "sheet": picture, "answers": answers, "audio": audio_source is not None, "audio_peak_db": peak}


def loudest(film: Path) -> "float | None":
    """Peak of the sound track in dB (0 is the loudest possible), or None without a sound track."""
    run = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(film), "-vn", "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
    found = re.search(r"max_volume: (-?[\d.]+|-inf) dB", run.stderr)
    return float(found[1]) if found else None


def stills(film: Path, times: list[float], size: tuple[int, int], columns: int, out: Path) -> None:
    """A contact sheet of a film."""
    images = []
    with tempfile.TemporaryDirectory() as folder:
        for i, t in enumerate(times):
            f = Path(folder) / f"{i}.png"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", str(film), "-frames:v", "1", str(f)], check=True)
            images.append(Image.open(f).convert("RGB").resize(size, Image.Resampling.LANCZOS) if f.is_file() else Image.new("RGB", size))
    sheet(images, [f"{t:.2f}s" for t in times], columns).save(out, quality=88)
