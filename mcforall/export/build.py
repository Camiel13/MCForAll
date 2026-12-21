"""Puts the files of a mod together in dist/: one for Java players, one for the server, and the Bedrock pack."""
import zipfile
from pathlib import Path

from .. import download, paths
from ..errors import McfaError
from ..project import Mod
from .bedrock import bedrock_files
from .files import json_bytes, zip_bytes
from .gecko import java_files, mod_json

NESTED = "META-INF/jars/"


def _same_hitboxes(mod: Mod) -> None:
    """Hitboxes are part of the game, not of the picture: every level gets those of standard, which differ a little."""
    from ..model.ir import Detail
    from ..project import load
    if mod.detail == Detail.STANDARD or not any(e.parts for e in mod.entities.values()) or not (mod.root / "mcfa.toml").is_file():
        return
    reference = load(mod.root, "standard")
    for name, e in mod.entities.items():
        e.parts = reference.entities[name].parts


def build(mod: Mod) -> dict:
    """Write three files to dist/ and return their paths.

    client: content, runtime and GeckoLib, for Java players. server: content, runtime and the Bedrock pack.
    mcpack: that same pack on its own.
    """
    dist = mod.root / "dist"
    dist.mkdir(exist_ok=True)
    _same_hitboxes(mod)
    runtime, geckolib = _runtime(), download.modrinth(paths.VERSIONS["geckolib_modrinth"])
    pack, pack_version = bedrock_files(mod)
    mcpack, content = zip_bytes(pack), java_files(mod)
    data = {
        "client": zip_bytes({**content, **_nested(runtime, geckolib), "META-INF/licenses/geckolib.txt": _license(geckolib),
                             "fabric.mod.json": json_bytes(mod_json(mod, "client", _nested(runtime, geckolib)))}),
        "server": zip_bytes({**content, **_nested(runtime), f"mcforall/bedrock/{mod.id}.mcpack": mcpack,
                             "fabric.mod.json": json_bytes(mod_json(mod, "server", _nested(runtime)))}),
        "mcpack": mcpack,
    }
    name = f"{mod.id}-{mod.version}"
    out = {"client": dist / f"{name}-client.jar", "server": dist / f"{name}-server.jar", "mcpack": dist / f"{name}.mcpack"}
    for old in dist.glob(f"{mod.id}-*"):
        if old.suffix in (".jar", ".mcpack") and old not in out.values():
            old.unlink()
    for key, path in out.items():
        _replace(path, data[key])
    return {**out, "pack_version": pack_version}


def _runtime() -> Path:
    jar = paths.runtime_jar()
    if not jar.is_file():
        raise McfaError("runtime", f"{jar} is missing", f"build it once: cd {paths.RUNTIME} && ./gradlew build")
    return jar


def _nested(*jars: Path) -> dict[str, bytes]:
    return {NESTED + j.name: j.read_bytes() for j in jars}


def _license(jar: Path) -> bytes:
    with zipfile.ZipFile(jar) as z:
        return z.read("LICENSE.txt")


def _replace(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
