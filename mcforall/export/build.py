"""Puts the files of a mod together in dist/: one for Java players, one for the server, and the Bedrock pack."""
from pathlib import Path

from .. import paths
from ..errors import McfaError
from ..project import Mod
from . import bundle
from .bedrock import bedrock_files
from .files import json_bytes, zip_bytes
from .java import java_files, mod_json

NESTED = "META-INF/jars/"
DIST, LAB = "dist", ".mcfa/lab"          # for people, and for the lab, which adds the other mods itself


def _same_hitboxes(mod: Mod) -> None:
    """Hitboxes are part of the game, not of the picture: every level gets those of standard, which differ a little."""
    from ..model.ir import Detail
    from ..project import load
    if mod.detail == Detail.STANDARD or not any(e.parts for e in mod.entities.values()) or not (mod.root / "mcfa.toml").is_file():
        return
    reference = load(mod.root, "standard", mod.minecraft)
    for name, e in mod.entities.items():
        e.parts = reference.entities[name].parts


def build(mod: Mod, folder: str = DIST, whole: bool = False) -> dict:
    """Write three files to a folder of the project and return their paths.

    client: content and runtime, for Java players. server: content, runtime and the Bedrock pack.
    mcpack: that same pack on its own; it is the same for every version of Minecraft.
    whole: with every other mod that they need inside, see bundle.py.
    """
    dist = mod.root / folder
    dist.mkdir(parents=True, exist_ok=True)
    _same_hitboxes(mod)
    paths.use(mod.minecraft)
    runtime = _runtime()
    pack, pack_version = bedrock_files(mod)
    mcpack, content = zip_bytes(pack), java_files(mod)

    def jar(side: str, more: dict[str, bytes]) -> bytes:
        others = bundle.mods(side) if whole else []
        inside = _nested(runtime, *others)
        if others:
            more = {**more, **bundle.notices(others)}
        return zip_bytes({**content, **more, **inside, "fabric.mod.json": json_bytes(mod_json(mod, side, inside))})
    data = {"client": jar("client", {}), "server": jar("server", {f"mcforall/bedrock/{mod.id}.mcpack": mcpack}), "mcpack": mcpack}
    out = files(mod, folder)
    for old in dist.glob(f"{mod.id}-*"):
        if old.suffix in (".jar", ".mcpack") and old not in out.values() and not old.name.startswith(f"{mod.id}-{mod.version}+"):
            old.unlink()
    for key, path in out.items():
        _replace(path, data[key])
    return {**out, "pack_version": pack_version}


def files(mod: Mod, folder: str = DIST) -> dict[str, Path]:
    """Where the three files of a mod are, built or not."""
    name, game = mod.root / folder / f"{mod.id}-{mod.version}", f"+{mod.minecraft}"
    return {"client": Path(f"{name}{game}-client.jar"), "server": Path(f"{name}{game}-server.jar"), "mcpack": Path(f"{name}.mcpack")}


def _runtime() -> Path:
    jar = paths.runtime_jar()
    if not jar.is_file():
        raise McfaError("runtime", f"{jar} is missing", f"build it once: cd {paths.RUNTIME} && ./gradlew build -Pminecraft={paths.VERSIONS['minecraft']}")
    return jar


def _nested(*jars: Path) -> dict[str, bytes]:
    return {NESTED + j.name: j.read_bytes() for j in jars}


def _replace(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
