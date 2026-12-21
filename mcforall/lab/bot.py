"""A Bedrock player without a screen, that checks what the server sends: `mcfa lab bot`."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .. import paths
from ..errors import McfaError
from . import lab


def _library() -> Path:
    """The folder with the program that speaks Bedrock's protocol, from npm. Downloaded once."""
    folder = paths.cache_dir() / "bot"
    if not shutil.which("node") or not shutil.which("npm"):
        raise McfaError("lab bot", "Node.js is not installed", "install node and npm, or leave this test out")
    if not (folder / "node_modules" / "bedrock-protocol").is_dir():
        folder.mkdir(parents=True, exist_ok=True)
        done = subprocess.run(["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund", f"bedrock-protocol@{paths.VERSIONS['bedrock_protocol']}"],
                              cwd=folder, capture_output=True, text=True)
        if done.returncode:
            raise McfaError("lab bot", f"npm failed: {done.stderr.strip()[-300:]}", "check the internet connection")
    return folder / "node_modules"


def spec(mods: list, packs: list[Path]) -> dict:
    """What the bot should see."""
    return {
        "packs": [str(p) for p in packs], "port": lab.BEDROCK_PORT, "version": paths.VERSIONS["bedrock_client"], "ground": lab.GROUND,
        "mcfa": [sys.executable, "-m", "mcforall"],
        # scenery has no hitbox there, so that nobody can aim at it
        "entities": [{"id": f"{m.id}:{e.name}", "width": 0 if e.scenery else e.width, "height": 0 if e.scenery else e.height, "clip": next(iter(e.model.clips), None)}
                     for m in mods for e in m.entities.values()],
        # lines such as a bolt go out as many small pieces, all the same as other particles
        "effects": [f"{m.id}:{n}" for m in mods for n, x in m.effects.items() if n not in m.inner and x.emitters],
        "fogs": [f"{m.id}:{n}" for m in mods for n in m.fogs],
    }


def run(mods: list, packs: list[Path]) -> tuple[bool, str]:
    """Let it join the running lab. Returns whether all went well, and what it saw."""
    if not lab.alive(lab.SERVER):
        raise McfaError("lab bot", "the server is not running", "run `mcfa lab start --only server --raknet`")
    modules = _library()
    if not lab._until(lambda: "BedrockBot" not in lab.command("list")[0], 20, 0.5):
        raise McfaError("lab bot", "the bot of an earlier run is still in the game", "wait a moment, and try again")
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(spec(mods, packs), f)
        f.flush()
        try:
            done = subprocess.run(["node", str(Path(__file__).with_name("bot.js")), f.name], env={**lab.os.environ, "NODE_PATH": str(modules)},
                                  capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            raise McfaError("lab bot", "it did not finish within ten minutes", "see `mcfa lab log server`") from None
    return done.returncode == 0, (done.stdout + done.stderr[-500:]).strip()
