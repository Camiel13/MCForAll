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
    """Choose the version of Minecraft that everything after this is for, and return the one that it is made as. Without one: the default.

    A version of `also` has no files of its own: it runs those of `runs`, a version right after it. Only the lab, which starts the game, sees the difference: "game"."""
    game = minecraft or PINNED["default"]
    other = PINNED["also"].get(game, {})
    minecraft = other.get("runs", game)
    if minecraft not in PINNED["minecraft"]:
        raise McfaError("minecraft", f"version {minecraft} is not supported", f"use one of: {', '.join(PINNED['minecraft'])}")
    VERSIONS.clear()
    VERSIONS.update(PINNED["tools"] | PINNED["minecraft"][minecraft] | other, minecraft=minecraft, game=game)
    return minecraft


def also(minecraft: str) -> list[str]:
    """The versions that run the files made for this one as well, the newest first."""
    return [v for v, x in PINNED["also"].items() if x["runs"] == minecraft]


def fits(minecraft: str, alone: bool = False) -> str:
    """What a mod for this version asks of the game: 26.2 also runs on 26.2.1, but 1.21.4 is another game than 1.21.5, and what has files of its own needs those. alone: not on those of `also`,
    for files with a Fabric API inside, which is for one version."""
    if others := [] if alone else also(minecraft):
        return f">={others[-1]} <={minecraft}"
    return f"~{minecraft}" if minecraft.count(".") == 1 and not any(v.startswith(f"{minecraft}.") for v in PINNED["minecraft"]) else minecraft


def fabric_api(minecraft: str) -> str:
    """The oldest Fabric API that a file for this version is tried with. An older one may lack what the runtime calls, and then the game stops with a message about Java instead of one that says what to install."""
    return min((x["fabric_api"].partition("+")[0] for x in (PINNED["minecraft"][minecraft], *(PINNED["also"][v] for v in also(minecraft)))), key=lambda v: [int(n) for n in v.split(".")])


def runtime_jar() -> Path:
    """The Java mod that travels inside every jar, for the chosen version of the game."""
    built = RUNTIME / "build" / VERSIONS["minecraft"] / "libs" if CHECKOUT else RUNTIME / VERSIONS["minecraft"]
    return built / f"mcforall-{TOOL_VERSION}.jar"


use()
