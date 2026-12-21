"""Append-only log of every step, for tools that watch a project live (.mcfa/events.jsonl)."""
import json
import time
from pathlib import Path


def emit(project_dir: Path, step: str, status: str, **data) -> None:
    """Add one line: {"time", "step", "status", ...data}. Status is start, ok, warn or error."""
    path = Path(project_dir) / ".mcfa" / "events.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {"time": round(time.time(), 3), "step": step, "status": status, **data}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
