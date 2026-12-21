"""Where things live: the tool itself, its download cache, and the pinned versions."""
import json
import os
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
TOOL_ROOT = PACKAGE.parent
RUNTIME = TOOL_ROOT / "runtime"
TEMPLATE = TOOL_ROOT / "template"
VERSIONS: dict = json.loads((PACKAGE / "versions.json").read_text())
TOOL_VERSION = (PACKAGE / "VERSION").read_text().strip()


def cache_dir() -> Path:
    """Downloads and the test lab. Override with MCFA_CACHE."""
    if os.environ.get("MCFA_CACHE"):
        return Path(os.environ["MCFA_CACHE"]).expanduser().resolve()
    if RUNTIME.is_dir():  # running from a checkout: keep everything inside it
        return TOOL_ROOT / ".cache"
    return Path.home() / ".cache" / "mcforall"


def runtime_jar() -> Path:
    return RUNTIME / "build" / "libs" / f"mcforall-{TOOL_VERSION}.jar"
