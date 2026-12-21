"""Optional Bedrock client runner for the lab using ``bedrock-on-linux``.

This module NEVER reads or launches the user's default profile or Microsoft account. It enforces:

- An isolated profile (default ``mcfa-lab``); ``default`` is refused with :class:`McfaError`.
- Strict mutual exclusion with the Java lab client and Gradle, plus a free-memory check
  (``NEED["bedrock"]`` = 1800 MB) to stay inside 6.3 GiB RAM / 0 swap.
- Clean teardown strictly by the recorded instance ID and profile name.

Live verification notes (checked against ``bedrock-on-linux 3.0.1`` source):

- Offline mode supports single-player worlds and **LAN play** (the Servers tab requires Xbox sign-in).
- ``play --hidden`` hides the X11 window via ``WindowKeeper``; Wayland/gamescope windows cannot be hidden.
- Check live whether an unauthenticated ``mcfa-lab`` profile reaches the title screen cleanly and joins
  the lab Geyser server via LAN broadcast (UDP 19132) or ``--raknet`` (``validate-bedrock-login: false``).
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote

from ..errors import McfaError
from . import lab

BINARY = "bedrock-on-linux"
DEFAULT_PROFILE = "mcfa-lab"
RESERVED_PROFILES = {"default"}


def available() -> bool:
    """Return True when ``bedrock-on-linux`` is installed on ``PATH``."""
    return shutil.which(BINARY) is not None


def binary() -> str:
    """Return the path to ``bedrock-on-linux`` or raise a clear :class:`McfaError`."""
    found = shutil.which(BINARY)
    if not found:
        raise McfaError(
            "lab bedrock",
            f"{BINARY!r} is not installed on PATH",
            "install BedrockOnLinux to run a local Bedrock client, or check what arrives with `mcfa lab bot`",
        )
    return found


def validate_profile(profile: str) -> str:
    """Validate that ``profile`` is a safe, non-default isolated profile name."""
    name = profile.strip()
    if not name or name.lower() in RESERVED_PROFILES:
        raise McfaError(
            "lab bedrock",
            f"profile {profile!r} is not allowed because the lab must never touch the default account",
            f"use an isolated profile name such as {DEFAULT_PROFILE!r}",
        )
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", name):
        raise McfaError(
            "lab bedrock",
            f"profile name {profile!r} contains unsupported characters",
            "use only letters, digits, '-' or '_' (starting with a letter or digit)",
        )
    return name


def add_server_uri(host: str = "127.0.0.1", port: int = lab.BEDROCK_PORT, name: str = "MCForAll Lab") -> str:
    """Build a ``minecraft://?addExternalServer=...`` URI for the lab Geyser endpoint."""
    return f"minecraft://?addExternalServer={quote(name, safe='')}|{host}:{port}"


def parse_instances(output: str) -> list[dict[str, str]]:
    """Parse ``bedrock-on-linux instances list`` tabular output into row dicts."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if not lines or lines[0].lower().startswith("no minecraft instance"):
        return []
    rows: list[dict[str, str]] = []
    for line in lines:
        if line.startswith("ID ") or line.startswith("ID\t"):
            continue
        parts = re.split(r"\s{2,}", line)
        if len(parts) >= 6:
            rows.append({
                "id": parts[0],
                "profile": parts[1],
                "game": parts[2],
                "window": parts[3],
                "up": parts[4],
                "pid": parts[5],
            })
    return rows


def _run(*args: str, timeout: float = 30.0) -> subprocess.CompletedProcess[str]:
    exe = binary()
    try:
        return subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        raise McfaError("lab bedrock", f"running `{BINARY} {' '.join(args)}` failed ({e})", "check `bedrock-on-linux doctor`") from None


def list_instances() -> list[dict[str, str]]:
    """Return all currently running ``bedrock-on-linux`` instances."""
    proc = _run("instances", "list")
    if proc.returncode != 0:
        raise McfaError("lab bedrock", f"could not list instances: {(proc.stderr or proc.stdout).strip()}", "check `bedrock-on-linux instances list`")
    return parse_instances(proc.stdout)


def find_instance(profile: str) -> dict[str, str] | None:
    """Find a running instance matching ``profile`` (case-insensitive), or None."""
    target = profile.lower()
    for row in list_instances():
        if row["profile"].lower() == target:
            return row
    return None


def list_profiles() -> list[str]:
    """Return existing isolated profile names reported by ``bedrock-on-linux profiles list``."""
    proc = _run("profiles", "list")
    if proc.returncode != 0:
        raise McfaError("lab bedrock", f"could not list profiles: {(proc.stderr or proc.stdout).strip()}", "check `bedrock-on-linux profiles list`")
    profiles: list[str] = []
    for line in proc.stdout.splitlines():
        text = line.strip()
        if not text or text.lower().startswith("no ") or text.lower().startswith("profiles"):
            continue
        name = re.split(r"\s{2,}|\s+\(", text, maxsplit=1)[0].strip()
        if name:
            profiles.append(name)
    return profiles


def ensure_profile(profile: str = DEFAULT_PROFILE) -> bool:
    """Create the isolated profile if it does not exist yet; returns True when created."""
    name = validate_profile(profile)
    existing = {p.lower() for p in list_profiles()}
    if name.lower() in existing:
        return False
    proc = _run("profiles", "create", name, timeout=60.0)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise McfaError("lab bedrock", f"could not create profile {name!r}: {detail}", f"run `{BINARY} profiles create {name}` directly to inspect")
    return True


def import_pack(pack: Path, profile: str = DEFAULT_PROFILE) -> str:
    """Import an ``.mcpack`` or ``.mcaddon`` into the isolated Bedrock profile."""
    name = validate_profile(profile)
    if not pack.is_file():
        raise McfaError("lab bedrock", f"pack file {pack} does not exist", "run `mcfa build` first")
    ensure_profile(name)
    proc = _run("--profile", name, "import", str(pack), timeout=60.0)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise McfaError("lab bedrock", f"could not import {pack}: {detail}", "check the pack with `mcfa check`")
    return proc.stdout.strip()


def start(
    profile: str = DEFAULT_PROFILE,
    *,
    hidden: bool = True,
    pack: Path | None = None,
    timeout: float = 90.0,
) -> dict:
    """Launch an isolated Bedrock client profile (never touching the Java client or default account)."""
    exe = binary()
    name = validate_profile(profile)
    if lab.alive(lab.CLIENT):
        raise McfaError(
            "lab bedrock",
            "the Java lab client is running, and running both clients can exhaust memory",
            "stop the Java client first with `mcfa lab stop` (or `--only server`)",
        )
    recorded = lab._state().get(lab.BEDROCK)
    if recorded and find_instance(recorded.get("profile", name)):
        raise McfaError("lab bedrock", f"profile {recorded.get('profile', name)!r} is already running", "run `mcfa lab bedrock stop` first")
    lab._room_for(lab.BEDROCK)
    created = ensure_profile(name)
    if pack is not None:
        import_pack(pack, name)
    args = [exe, "--profile", name, "play"]
    if hidden:
        args.append("--hidden")
    folder = lab.home() / "bedrock"
    folder.mkdir(parents=True, exist_ok=True)
    log_path = folder / "out.log"
    proc = lab._spawn(lab.BEDROCK, args, folder, log_path)
    exited = object()
    instance = lab._until(
        lambda: find_instance(name) or (exited if proc.poll() is not None else None),
        timeout,
        1.0,
    )
    if not instance or instance is exited:
        lab._end(lab.BEDROCK, 5)
        tail = "\n".join(lab._read(log_path).decode(errors="replace").splitlines()[-15:])
        why = f"Bedrock client exited early (code {proc.returncode})" if instance is exited else "Bedrock client did not register an instance"
        raise McfaError("lab bedrock", f"{why}\n{tail}", f"inspect {log_path}")
    state = lab._state()
    state[lab.BEDROCK] = {
        **(state.get(lab.BEDROCK) or {}),
        "profile": name,
        "instance_id": instance["id"],
        "game_pid": instance["pid"],
        "hidden": hidden,
    }
    lab._save(state)
    return {
        "profile": name,
        "profile_created": created,
        "instance_id": instance["id"],
        "pid": instance["pid"],
        "hidden": hidden,
        "log": str(log_path),
    }


def status() -> dict:
    """Return status of the lab's isolated Bedrock client and available free memory."""
    recorded = lab._state().get(lab.BEDROCK)
    running = None
    if available() and recorded:
        target_id = recorded.get("instance_id")
        target_profile = recorded.get("profile", "")
        running = next(
            (row for row in list_instances() if row["id"] == target_id and row["profile"].lower() == target_profile.lower()),
            None,
        )
    return {
        "available": available(),
        "free_memory_mb": lab.free_memory(),
        "instance": running,
        "profile": recorded.get("profile") if recorded else None,
        "recorded_id": recorded.get("instance_id") if recorded else None,
    }


def stop() -> dict:
    """Close only the Bedrock instance recorded by this lab session."""
    state = lab._state()
    recorded = state.get(lab.BEDROCK)
    closed: list[str] = []
    if recorded and available() and recorded.get("instance_id"):
        instance_id = str(recorded["instance_id"])
        profile = str(recorded.get("profile", ""))
        active = next(
            (row for row in list_instances() if row["id"] == instance_id and row["profile"].lower() == profile.lower()),
            None,
        )
        if active:
            proc = _run("instances", "close", instance_id, timeout=30.0)
            if proc.returncode == 0:
                closed.append(instance_id)
    if lab.alive(lab.BEDROCK):
        lab._end(lab.BEDROCK, 10)
    state = lab._state()
    state.pop(lab.BEDROCK, None)
    lab._save(state)
    return {"closed": closed, "stopped": bool(closed)}


def capture(out: Path, *, display: str | None = None, size: tuple[int, int] = lab.SIZE) -> Path:
    """Capture a single PNG frame from an X11 display using ffmpeg."""
    if not shutil.which("ffmpeg"):
        raise McfaError("lab bedrock", "ffmpeg is not installed", "install it, on Debian with `sudo apt install ffmpeg`")
    disp = display or lab.DISPLAY
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "x11grab", "-draw_mouse", "0", "-video_size", f"{size[0]}x{size[1]}",
            "-i", disp, "-frames:v", "1", str(out),
        ],
        capture_output=True, text=True, timeout=15,
    )
    if proc.returncode != 0 or not out.is_file():
        raise McfaError("lab bedrock", f"could not capture display {disp}: {proc.stderr.strip()}", "check that the X11 display is running")
    return out


__all__ = [
    "BINARY",
    "DEFAULT_PROFILE",
    "add_server_uri",
    "available",
    "binary",
    "capture",
    "ensure_profile",
    "find_instance",
    "import_pack",
    "list_instances",
    "list_profiles",
    "parse_instances",
    "start",
    "status",
    "stop",
    "validate_profile",
]
