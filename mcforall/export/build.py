"""Puts the files of a mod together in dist/: one for Java players, one for the server, and the Bedrock pack."""
import os
import shutil
import subprocess
import sys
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

    client: content and runtime, for Java players. server: the Bedrock pack, the runtime, and the content without its pictures and sounds.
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

    def jar(side: str, content: dict[str, bytes], more: dict[str, bytes]) -> bytes:
        others = bundle.mods(side) if whole else []
        inside = _nested(runtime, *others)
        if others:
            more = {**more, **bundle.notices(others)}
        return zip_bytes({**content, **more, **inside, "fabric.mod.json": json_bytes(mod_json(mod, side, inside), compact=False)})
    data = {"client": jar("client", content, {}), "server": jar("server", {n: d for n, d in content.items() if _for_server(n)}, {f"mcforall/bedrock/{mod.id}.mcpack": mcpack}), "mcpack": mcpack}
    out = files(mod, folder)
    for old in dist.glob(f"{mod.id}-*"):
        if old.suffix in (".jar", ".mcpack") and old not in out.values() and not old.name.startswith(f"{mod.id}-{mod.version}+"):
            old.unlink()
    for key, path in out.items():
        _replace(path, data[key])
    return {**out, "pack_version": pack_version}


def _for_server(name: str) -> bool:
    """A server draws nothing and plays nothing. It does say names, in its log and to who asks: Fabric reads the words of every mod there."""
    return not name.startswith(("assets/", "mcforall/models/")) or "/lang/" in name


def files(mod: Mod, folder: str = DIST) -> dict[str, Path]:
    """Where the three files of a mod are, built or not."""
    name, game = mod.root / folder / f"{mod.id}-{mod.version}", f"+{mod.minecraft}"
    return {"client": Path(f"{name}{game}-client.jar"), "server": Path(f"{name}{game}-server.jar"), "mcpack": Path(f"{name}.mcpack")}


def _runtime() -> Path:
    jar = paths.runtime_jar()
    if not jar.is_file():
        _build_runtime(jar)
    elif paths.CHECKOUT:
        newer = [p.name for p in sorted((paths.RUNTIME / "src").rglob("*")) if p.is_file() and "test" not in p.relative_to(paths.RUNTIME / "src").parts[0] and p.stat().st_mtime > jar.stat().st_mtime]
        if newer:
            print(f"warning: the runtime for Minecraft {paths.VERSIONS['minecraft']} is older than its source ({', '.join(newer[:3])}{' and more' if len(newer) > 3 else ''}): "
                  f"build it with ./gradlew assemble -Pminecraft={paths.VERSIONS['minecraft']} in {paths.RUNTIME}", file=sys.stderr, flush=True)
    return jar


def _build_runtime(jar: Path) -> None:
    """A checkout has only the source of it. That is built once for each version of the game."""
    from ..lab import lab
    game = paths.VERSIONS["minecraft"]
    if not paths.CHECKOUT:
        raise McfaError("runtime", f"{jar} is missing", "install MCForAll again: the file was not complete")
    if shutil.which("java") is None and not os.environ.get("JAVA_HOME"):
        raise McfaError("runtime", f"the runtime for Minecraft {game} has to be built once, and there is no Java", "install Java 25, or use a release of MCForAll, which has it inside")
    if lab.alive(lab.SERVER) or lab.alive(lab.CLIENT):
        raise McfaError("runtime", f"the runtime for Minecraft {game} has to be built once, and with the lab that fills the memory", "`mcfa lab stop`, and again")
    print(f"building the runtime for Minecraft {game}, once: this downloads the game and takes a few minutes", file=sys.stderr, flush=True)
    wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
    done = subprocess.run([str(paths.RUNTIME / wrapper), "--no-daemon", "-q", "assemble", f"-Pminecraft={game}"], cwd=paths.RUNTIME, capture_output=True, text=True)
    if done.returncode or not jar.is_file():
        said = [line for line in (done.stdout + done.stderr).splitlines() if line.strip()][:12] or [f"{jar} is not there afterwards"]
        raise McfaError("runtime", "it could not be built:\n    " + "\n    ".join(said), f"see all of it: cd {paths.RUNTIME} && ./gradlew assemble -Pminecraft={game}")


def _nested(*jars: Path) -> dict[str, bytes]:
    return {NESTED + j.name: j.read_bytes() for j in jars}


def _replace(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
