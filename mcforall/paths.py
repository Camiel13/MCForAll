"""Where things live: the tool itself, its download cache, and the pinned versions of everything it uses."""
import json
import os
from pathlib import Path

from .errors import McfaError

PACKAGE = Path(__file__).resolve().parent
CHECKOUT = (PACKAGE.parent / "runtime" / "build.gradle").is_file()             # or installed from a release, which has everything inside the package
TOOL_ROOT = PACKAGE.parent if CHECKOUT else PACKAGE / "with"
RUNTIME = TOOL_ROOT / "runtime"
TEMPLATE = TOOL_ROOT / "template"
PINNED: dict = json.loads((PACKAGE / "versions.json").read_text())
VERSIONS: dict = {}                                    # those that belong to one version of the game; `use` fills it
TOOL_VERSION = (PACKAGE / "VERSION").read_text().strip()


def cache_dir() -> Path:
    """Downloads and the test lab. Override with MCFA_CACHE."""
    if os.environ.get("MCFA_CACHE"):
        return Path(os.environ["MCFA_CACHE"]).expanduser().resolve()
    if CHECKOUT:          # running from a checkout: keep everything inside it
        return TOOL_ROOT / ".cache"
    return Path.home() / ".cache" / "mcforall"


def use(minecraft: str | None = None) -> str:
    """Choose the version of Minecraft that everything after this is for. Without one: the default."""
    minecraft = minecraft or PINNED["default"]
    if minecraft not in PINNED["minecraft"]:
        raise McfaError("minecraft", f"version {minecraft} is not supported", f"use one of: {', '.join(PINNED['minecraft'])}")
    VERSIONS.clear()
    VERSIONS.update(PINNED["tools"] | PINNED["minecraft"][minecraft], minecraft=minecraft)
    return minecraft


def fits(minecraft: str) -> str:
    """What a mod for this version asks of the game: 26.2 also runs on 26.2.1, but 1.21.4 is another game than 1.21.5."""
    return f"~{minecraft}" if minecraft.count(".") == 1 else minecraft


def runtime_jar() -> Path:
    """The Java mod that travels inside every jar, for the chosen version of the game."""
    built = RUNTIME / "build" / VERSIONS["minecraft"] / "libs" if CHECKOUT else RUNTIME / VERSIONS["minecraft"]
    return built / f"mcforall-{TOOL_VERSION}.jar"


use()
