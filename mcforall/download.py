"""Gets the game, the loader and mods for the lab. Nothing from Mojang is shipped with MCForAll."""
import hashlib
import json
import os
import shutil
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .errors import McfaError
from .paths import TOOL_VERSION, VERSIONS, cache_dir

MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
FABRIC = "https://meta.fabricmc.net/v2/versions/loader"
RESOURCES = "https://resources.download.minecraft.net"


def launchers() -> list[Path]:
    """Launcher folders that may already have the files. They are only read."""
    found = os.environ.get("MCFA_LAUNCHERS")
    return [Path(p) for p in found.split(":")] if found else [p for p in (Path.home() / ".ATLauncher", Path.home() / ".minecraft") if p.is_dir()]


def _hash(path: Path, kind: str) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, kind).hexdigest()


def fetch(url: str, to: Path, sha1: str | None = None, sha256: str | None = None, local: str | None = None) -> Path:
    """Make sure a file is there. local: its path inside a launcher folder."""
    kind, want = ("sha1", sha1) if sha1 else ("sha256", sha256)
    if to.is_file() and (not want or _hash(to, kind) == want):
        return to
    to.parent.mkdir(parents=True, exist_ok=True)
    tmp = to.with_name(to.name + ".part")
    for folder in launchers() if local and want else []:
        have = folder / local
        if have.is_file() and _hash(have, kind) == want:
            shutil.copyfile(have, tmp)
            tmp.replace(to)
            return to
    try:
        request = urllib.request.Request(url, headers={"User-Agent": f"mcforall/{TOOL_VERSION}"})
        with urllib.request.urlopen(request, timeout=60) as r, tmp.open("wb") as f:
            shutil.copyfileobj(r, f)
    except OSError as e:
        raise McfaError(f"download {url}", str(e), "check the internet connection and try again") from None
    if want and _hash(tmp, kind) != want:
        tmp.unlink()
        raise McfaError(f"download {url}", "the file is not what it should be (wrong checksum)", "try again later")
    tmp.replace(to)
    return to


def _json(url: str, to: Path, sha1: str | None = None) -> dict:
    return json.loads(fetch(url, to, sha1).read_text())


def modrinth(version_id: str) -> Path:
    files = cache_dir() / "mods"
    info = _json(f"https://api.modrinth.com/v2/version/{version_id}", files / f"{version_id}.json")
    file = next(f for f in info["files"] if f["primary"])
    return fetch(file["url"], files / file["filename"], file["hashes"]["sha1"])


def helper(name: str) -> Path:
    """A mod that Geyser needs on this version of the game: an id of Modrinth, or group:name:version@sha1 of Maven Central."""
    if ":" not in name:
        return modrinth(name)
    (group, mod, version), sha1 = name.split("@")[0].split(":"), name.split("@")[1]
    jar = f"{mod}-{version}.jar"
    return fetch(f"https://repo1.maven.org/maven2/{group.replace('.', '/')}/{mod}/{version}/{jar}", cache_dir() / "mods" / jar, sha1)


def geyser() -> Path:
    v, b = VERSIONS["geyser"], VERSIONS["geyser_build"]
    project = "geyserpreview" if v.startswith("pr.") else "geyser"     # a preview, from before the release for a new version of the game
    base, files = f"https://download.geysermc.org/v2/projects/{project}/versions/{v}/builds/{b}", cache_dir() / "mods"
    info = _json(base, files / f"geyser-{v}-{b}.json")["downloads"]["fabric"]
    return fetch(f"{base}/downloads/fabric", files / f"Geyser-Fabric-{v}-b{b}.jar", sha256=info["sha256"])


def server_launcher() -> Path:
    v = VERSIONS
    name = f"fabric-server-{v['minecraft']}-{v['fabric_loader']}.jar"
    return fetch(f"{FABRIC}/{v['minecraft']}/{v['fabric_loader']}/{v['fabric_installer']}/server/jar", cache_dir() / "game" / name)


def _about(mc: str) -> dict:
    """What Mojang tells about a version. A list from before that version came out is fetched again."""
    game = cache_dir() / "game"
    for _ in range(2):
        entry = next((v for v in _json(MANIFEST, game / "manifest.json")["versions"] if v["id"] == mc), None)
        if entry:
            return _json(entry["url"], game / f"{mc}.json", entry["sha1"])
        (game / "manifest.json").unlink()
    raise McfaError("download", f"Mojang has no Minecraft {mc}", "see `mcfa versions`")


def client_jar(mc: "str | None" = None) -> Path:
    mc = mc or VERSIONS["minecraft"]
    jar, path = _about(mc)["downloads"]["client"], f"net/minecraft/client/{mc}/client-{mc}.jar"
    return fetch(jar["url"], cache_dir() / "game" / "libraries" / path, jar["sha1"], None, f"libraries/{path}")


def client() -> dict:
    """Everything to start the game: class path, main class, assets folder and index."""
    game, mc = cache_dir() / "game", VERSIONS["minecraft"]
    meta = _about(mc)
    loader = _json(f"{FABRIC}/{mc}/{VERSIONS['fabric_loader']}/profile/json", game / f"fabric-{mc}-{VERSIONS['fabric_loader']}.json")
    jobs, newer = [], {lib["name"].rpartition(":")[0] for lib in loader["libraries"]}      # the loader refuses to start with two of one
    for lib in meta["libraries"]:
        if lib["name"].rpartition(":")[0] in newer:
            continue
        rules = lib.get("rules")
        if rules and not any(r["action"] == "allow" and r.get("os", {}).get("name", "linux") == "linux" for r in rules):
            continue
        a = lib["downloads"]["artifact"]
        jobs.append((a["url"], game / "libraries" / a["path"], a["sha1"], None, f"libraries/{a['path']}"))
    for lib in loader["libraries"]:
        group, name, version = lib["name"].split(":")
        path = f"{group.replace('.', '/')}/{name}/{version}/{name}-{version}.jar"
        jobs.append((lib["url"] + path, game / "libraries" / path, lib.get("sha1"), None, f"libraries/{path}"))
    index = meta["assetIndex"]
    objects = _json(index["url"], game / "assets" / "indexes" / f"{index['id']}.json", index["sha1"])["objects"]
    assets = []
    for h in {o["hash"] for o in objects.values()}:
        place = f"objects/{h[:2]}/{h}"
        if not (game / "assets" / place).is_file():
            assets.append((f"{RESOURCES}/{h[:2]}/{h}", game / "assets" / place, h, None, f"assets/{place}"))
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda j: fetch(*j), jobs + assets))
    return {"classpath": [*(str(j[1]) for j in jobs), str(client_jar())], "main": loader["mainClass"], "assets": game / "assets", "index": index["id"]}
