"""A world for somebody who plays: the mod in the `mods` folder of their game, and a world in `saves` where they can begin at once."""
import gzip
import json
import re
import shutil
import struct
import time
from pathlib import Path

from .. import paths
from ..check import command as commands
from ..errors import McfaError
from ..project import Mod
from . import lab, showcase

START, FILE = "mcforall_start", "play.mcfunction"      # the data pack in the world, and what somebody gets there: a file in the project
SETUP, PATIENCE = "world.mcfunction", 60               # what is in the world before anybody comes: a file in the project; seconds that land may take to be made
SETTLE = 8                                             # seconds before that land is let go: the game keeps black patches where it was still working out the light of a large building
# In adventure mode the game puts the first player at the bottom of the world, because the land is not there yet
UP = "execute positioned over motion_blocking_no_leaves run tp @s ~ ~ ~"
SLOTS = 36                                             # that a player has


def _lines(mod: Mod, name: str) -> "list[tuple[int, str]] | None":
    """The commands in a file of the project with their line numbers, or None when it is not there."""
    file = mod.root / name if mod.root else None
    if not file or not file.is_file():
        return None
    lines = [x.strip().removeprefix("/") for x in file.read_text().splitlines()]
    for i, line in enumerate(lines, 1):
        if line and not line.startswith(("#", "$")) and (what := commands.wrong(line, mod.minecraft, mod)):
            raise McfaError(f"{name}, line {i}", f"{line!r}: {what[0]}", what[1])
    return [(i, x) for i, x in enumerate(lines, 1) if x and not x.startswith("#")]


def prepare(mods: list[Mod]) -> None:
    """Do what the project wants in the new world, as the server. Land that is far away has to be made first, so a command that asks for it gets some time."""
    for i, line in ((i, x) for mod in mods for i, x in _lines(mod, SETUP) or ()):
        end = time.monotonic() + PATIENCE
        while "not loaded" in (said := lab.command(line)[0]) and time.monotonic() < end:
            time.sleep(0.5)
        if wrong := re.search(r"not loaded|<--\[HERE\]|^(Unknown|Incorrect|Invalid|No |There is no|Unable|Could not|An unexpected|Too many)[^\n]*|could not be put there", said):
            raise McfaError(f"{SETUP}, line {i}", f"{line!r}: {said.strip()[:200]}", "correct that command" if wrong[0] != "not loaded" else "put a `forceload add` of that place above it")
    if any("forceload" in x for mod in mods for _, x in _lines(mod, SETUP) or ()):
        time.sleep(SETTLE)
    lab.command("forceload remove all")


def begin(mods: list[Mod]) -> list[str]:
    """What happens to a player who comes into the world for the first time."""
    out = []
    for mod in mods:
        if (lines := _lines(mod, FILE)) is not None:
            out += [x for _, x in lines]
        else:
            things = dict.fromkeys([*mod.items, *(n for n, e in mod.entities.items() if not e.scenery), *mod.blocks])
            out += [f"mcfa give {mod.id}:{n} @s" for n in things]
    return out if any((m.root / FILE).is_file() for m in mods if m.root) else out[:SLOTS]


def write_start(world: Path, lines: list[str]) -> None:
    pack = world / "datapacks" / START
    files = {f"data/{START}/function/begin.mcfunction": "\n".join(["tag @s add " + START, UP, *(lab.dialect(x, paths.VERSIONS["minecraft"]) for x in lines)]) + "\n",
             f"data/{START}/function/look.mcfunction": f"execute as @a[tag=!{START}] at @s run function {START}:begin\n",
             "data/minecraft/tags/function/tick.json": json.dumps({"values": [f"{START}:look"]}),
             "pack.mcmeta": json.dumps({"pack": {"description": "What you begin with", **showcase.pack_format()}})}
    for name, text in files.items():
        (pack / name).parent.mkdir(parents=True, exist_ok=True)
        (pack / name).write_text(text)


def named(data: bytes, title: str) -> bytes:
    """level.dat of a server for a game of one's own: with this name, and with commands on."""
    raw = gzip.decompress(data)
    key = lambda kind, name: bytes([kind]) + struct.pack(">H", len(name)) + name.encode()
    on, name = key(1, "allowCommands"), key(8, "LevelName")
    if raw.count(on) != 1 or raw.count(name) != 1:
        raise McfaError("lab world", f"the world of Minecraft {paths.VERSIONS['minecraft']} is not as expected: no allowCommands or LevelName in level.dat", "report this: the tool has to learn this version")
    at = raw.index(on) + len(on)
    raw = raw[:at] + b"\1" + raw[at + 1:]
    at = raw.index(name) + len(name)
    text = title.encode()                              # the game has its own way to write what is beyond these characters, and `folder_name` leaves none of it
    raw = raw[:at] + struct.pack(">H", len(text)) + text + raw[at + 2 + struct.unpack(">H", raw[at:at + 2])[0]:]
    return gzip.compress(raw, mtime=0)


def folder_name(title: str) -> str:
    return re.sub(r"[^A-Za-z0-9 _-]+", "", title).strip() or "MCForAll"


def game_folder(folder: Path) -> Path:
    """The folder of a game: the one with `mods` in it."""
    folder = folder.expanduser().resolve()
    if folder.name in ("mods", "saves") and folder.is_dir():
        folder = folder.parent
    if not (folder / "mods").is_dir():
        raise McfaError("lab world", f"{folder} is not the folder of a game with Fabric: there is no `mods` in it", "give the folder that holds `mods` and `saves`; a launcher opens it for an instance")
    return folder


def install(mods: list[Mod], servers: list[Path], clients: list[Path], folder: Path, title: str, land: str, seed: str, mode: str) -> dict:
    """Put the client files and a new world in this game. A world that is there already stays as it is, and only gets the new files."""
    game = game_folder(folder)
    saved = game / "saves" / folder_name(title)
    lines = begin(mods)
    for mod in mods:
        _lines(mod, SETUP)                             # a wrong command is said before the world is made
    if not saved.exists():
        if lab.alive(lab.SERVER):
            raise McfaError("lab world", "the lab runs, and it makes the world", "run `mcfa lab stop` first")
        lab.start_server(servers, fresh=True, world=lab.PLAY, land=land, seed=seed, mode=mode, prepare=lambda world: write_start(world, lines))
        try:
            refused = re.search(rf"Failed to load function {START}:begin.*?(?:Exception: |Error: )([^\n]+)", lab.server_log(), re.S)
            if refused:
                line = re.search(r"on line (\d+): (.*)", refused[1])
                raise McfaError(FILE, f"the game does not take {lines[int(line[1]) - 3]!r}: {line[2][:200]}" if line else f"the game does not take it: {refused[1][:200]}", "correct that command")
            lab.command("time set day")
            prepare(mods)
        finally:
            lab.stop()
        made = lab.world_folder(lab.PLAY)
        saved.parent.mkdir(exist_ok=True)
        shutil.copytree(made, saved, ignore=shutil.ignore_patterns("session.lock", "level.dat_old", "players", "playerdata", "stats", "advancements"))
        (saved / "level.dat").write_bytes(named((made / "level.dat").read_bytes(), folder_name(title)))
        shutil.rmtree(made)
        fresh = True
    else:
        fresh = False
    files, old = showcase.install(clients, game / "mods")
    return {"world": str(saved), "new": fresh, "installed": files, "old": old, "begins_with": lines}
