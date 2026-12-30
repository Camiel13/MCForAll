"""Puts the files of a mod together in dist/: one jar for players and servers, or one for each with every other mod inside, and the Bedrock pack."""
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
    """Write the files of a mod to a folder of the project and return their paths.

    client and server: the same jar for both, with the content, the runtime and the Bedrock pack.
    mcpack: that same pack on its own; it is the same for every version of Minecraft.
    whole: with every other mod that they need inside, see bundle.py. A server then needs much that a player does not, so each has a jar of its own:
    client without the Bedrock pack, server without pictures and sounds.
    """
    dist = mod.root / folder
    dist.mkdir(parents=True, exist_ok=True)
    _same_hitboxes(mod)
    paths.use(mod.minecraft)
    runtime = _runtime()
    pack, pack_version = bedrock_files(mod)
    mcpack, content = zip_bytes(pack), java_files(mod)
    for_bedrock = {f"mcforall/bedrock/{mod.id}.mcpack": mcpack}

    def jar(side: str, content: dict[str, bytes], more: dict[str, bytes]) -> bytes:
        others = bundle.mods(side) if whole else []
        inside = _nested(runtime, *others)
        if others:
            more = {**more, **bundle.notices(others)}
        return zip_bytes({**content, **more, **inside, "fabric.mod.json": json_bytes(mod_json(mod, side, inside), compact=False)})
    out = files(mod, folder, whole)
    if whole:
        data = {out["client"]: jar("client", content, {}), out["server"]: jar("server", {n: d for n, d in content.items() if _for_server(n)}, for_bedrock)}
    else:
        data = {out["client"]: jar("*", content, for_bedrock)}
    data[out["mcpack"]] = mcpack
    other_way = files(mod, folder, not whole).values()
    for old in dist.glob(f"{mod.id}-*"):
        if old.suffix in (".jar", ".mcpack") and old not in data and (old in other_way or not old.name.startswith(f"{mod.id}-{mod.version}+")):
            old.unlink()
    for path, made in data.items():
        _replace(path, made)
    return {**out, "pack_version": pack_version}


def _for_server(name: str) -> bool:
    """A server draws nothing and plays nothing. It does say names, in its log and to who asks: Fabric reads the words of every mod there."""
    return not name.startswith(("assets/", "mcforall/models/")) or "/lang/" in name


def files(mod: Mod, folder: str = DIST, whole: bool = False) -> dict[str, Path]:
    """Where the files of a mod are, built or not."""
    name = mod.root / folder / f"{mod.id}-{mod.version}"
    client, server = ("-client", "-server") if whole else ("", "")
    return {"client": Path(f"{name}+{mod.minecraft}{client}.jar"), "server": Path(f"{name}+{mod.minecraft}{server}.jar"), "mcpack": Path(f"{name}.mcpack")}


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
