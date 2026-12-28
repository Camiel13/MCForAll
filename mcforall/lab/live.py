"""Shows a change in the running lab without starting anything again: `mcfa lab reload`.

The runtime reads a mod from its jar. With `-Dmcforall.live=<folder>`, which only the lab gives, it first looks in that folder, where this writes what would be in the jar now. Pictures, models and sounds go
to a resource pack of the client, and recipes, loot and plans of structures to a data pack of the world. What the game takes in only when it starts is told, and not half done.
"""
import json
import re
import shutil
import time
import zipfile
from pathlib import Path

from .. import download, paths
from ..errors import McfaError
from ..export.files import json_bytes

PACK = "mcfa_live"
LOOKS = "client.jars"                                          # what the client files of these mods held at the start: the server jar has no pictures or sounds
# of an entity, what the game asks once: whether it lives in the wild and how, and the barriers that it put down
ONCE = ("scenery", "solid")
CHANGING = ("does", "makes", "fuel")                           # of a block; all else of it is part of the game


def folder() -> Path:
    from . import lab
    return lab.home() / "live"


def _looks() -> Path:
    from . import lab
    return lab.home() / "client" / "resourcepacks" / PACK


def _data() -> list[Path]:
    from . import lab
    return [lab.home() / "server" / level / "datapacks" / PACK for level, _, _ in lab.WORLDS.values()]


def begin(jars: list[Path]) -> None:
    """The server starts with these jars: forget what changed since the last ones."""
    for old in (folder(), _looks(), *_data()):
        shutil.rmtree(old, ignore_errors=True)
    folder().mkdir(parents=True)
    _put(folder() / "jars.json", json_bytes([str(j) for j in jars]))
    (folder() / LOOKS).mkdir()
    for jar in jars:
        if jar.name.endswith("-server.jar") and (other := jar.with_name(f"{jar.name[:-11]}-client.jar")).is_file():
            shutil.copyfile(other, folder() / LOOKS / jar.name)


def options() -> str:
    """Lines for the options of the client: it always has our pack, which is empty until something changes. "fabric" are the pictures of all mods, which come on top until 1.21.10 when they are not named."""
    _pack(_looks(), "resource")
    return f"resourcePacks:{json.dumps(['vanilla', 'fabric', f'file/{PACK}'])}\n"


def _pack(where: Path, kind: str) -> None:
    if (where / "pack.mcmeta").is_file():
        return
    with zipfile.ZipFile(download.client_jar()) as z:
        v = json.loads(z.read("version.json"))["pack_version"]
    if f"{kind}_major" in v:
        n = [v[f"{kind}_major"], v[f"{kind}_minor"]]
        about = {"min_format": n, "max_format": n}
    else:
        about = {"pack_format": v[kind]}
    _put(where / "pack.mcmeta", json_bytes({"pack": {"description": "What changed since the lab started", **about}}))


def _put(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def newest(roots: list[Path]) -> float:
    """When somebody last changed a file of these projects that is in the game: tests are not."""
    files = (p for root in roots for p in root.rglob("*") if not {".mcfa", "dist", ".git", "__pycache__", "tests"} & set(p.relative_to(root).parts) and p.is_file() and p.name != "bedrock-pack.lock.json")
    return max((p.stat().st_mtime for p in files), default=0.0)


def bedrock_pack(mod) -> "Path | None":
    """The pack that Bedrock players get since the last reload, or None when there was none."""
    pack = folder() / mod.id / "mcforall" / "bedrock" / f"{mod.id}.mcpack"
    return pack if pack.is_file() else None


def _started_with(mod) -> dict[str, bytes]:
    """The files of this mod in the jars that the server and the client started with."""
    def content(jar: Path) -> dict[str, bytes]:
        with zipfile.ZipFile(jar) as z:
            return {n: z.read(n) for n in z.namelist() if n.startswith(("mcforall/", "assets/", "data/")) and not n.endswith("/")}
    for jar in json.loads((folder() / "jars.json").read_text()) if (folder() / "jars.json").is_file() else ():
        copy = folder().parent / "server" / "mods" / Path(jar).name
        if copy.is_file():
            with zipfile.ZipFile(copy) as z:
                ours = "fabric.mod.json" in z.namelist() and json.loads(z.read("fabric.mod.json"))["id"] == mod.id
            if ours:
                looks = folder() / LOOKS / copy.name
                return {**(content(looks) if looks.is_file() else {}), **content(copy)}
    raise McfaError("lab reload", f"the server does not run {mod.id}", "run `mcfa lab start`")


def _now_has(mod, started: dict[str, bytes]) -> dict[str, bytes]:
    """What the lab shows at the moment: the last reload, or else the jar."""
    root = folder() / mod.id
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()} if root.is_dir() else started


def _kind(path: str) -> tuple[str, str] | None:
    """For people: which thing of the mod a file belongs to, and what of it."""
    parts = path.split("/")
    name = parts[-1].partition(".")[0]
    if parts[0] == "mcforall":
        one = {"entities": ("entity", "behavior, numbers or clips"), "models": ("entity", "model"), "effects": ("effect", ""), "fogs": ("fog", ""), "sounds": ("sound", ""),
               "items": ("item", ""), "blocks": ("block", "")}.get(parts[1])
        return one and (f"{one[0]} {name}", one[1])
    if parts[0] == "assets" and len(parts) > 3:
        if parts[2] == "textures":
            kind = {"entity": "entity", "item": "item", "block": "block"}.get(parts[3])
            return (f"{kind} {name.removesuffix('_plain').removesuffix('_glow')}", "texture") if kind else ("effects", "pictures")
        return {"sounds": (f"sound {name.rstrip('0123456789').rstrip('_')}", ""), "lang": ("names", "")}.get(parts[2], (parts[2], "")) if parts[2] not in ("models", "blockstates", "items") else (f"model {name}", "")
    if parts[0] == "data" and len(parts) > 3:
        return f"{parts[2].replace('_', ' ')} {name}", ""
    return None


def restart_for(started: dict[str, bytes], now: dict[str, bytes], bedrock: bool = False) -> list[str]:
    """What changed since the server started and can only be seen after a restart. One line for each."""
    out = []
    for kind in ("entities", "blocks"):
        before, after = ({p.split("/")[-1].removesuffix(".json"): json.loads(d) for p, d in files.items() if p.startswith(f"mcforall/{kind}/")} for files in (started, now))
        word = "entity" if kind == "entities" else "block"
        out += [f"{word} {n}: it is new" for n in after if n not in before] + [f"{word} {n}: it is gone" for n in before if n not in after]
        for n in (n for n in after if n in before):
            differs = [k for k in _once(kind, before[n]) if _once(kind, before[n])[k] != _once(kind, after[n]).get(k)]
            out += [f"{word} {n}: {', '.join(k.replace('_', ' ') for k in differs)}"] if differs else []
            if bedrock and kind == "entities" and _for_bedrock(before[n]) != _for_bedrock(after[n]):
                out.append(f"entity {n}, for Bedrock players: how many clips, flags or variants there are, or the longest clip")
    if any(started.get(p) != now.get(p) for p in {*started, *now} if "/worldgen/" in p):
        out.append("what appears by itself in new land")
    out += sorted({f"enchantment {p.split('/')[-1].removesuffix('.json')}" for p in {*started, *now} if re.search(r"^data/[^/]+/enchantment/", p) and started.get(p) != now.get(p)})
    if any(started.get(p) != now.get(p) for p in {*started, *now} if "/jukebox_song/" in p):
        out.append("music on a disc")
    if bedrock:
        items = lambda files: {p: d for p, d in files.items() if p.startswith("mcforall/items/")}      # noqa: E731
        if items(started) != items(now):
            out.append("items, for Bedrock players")
    return out


def _once(kind: str, d: dict) -> dict:
    if kind == "blocks":
        events = {x["event"] for x in d["does"]}
        return {**{k: v for k, v in d.items() if k not in CHANGING}, "makes": bool(d["makes"]), "an event of power or of time": sorted({"powers" if "powered" in e else e for e in events & {"powered", "unpowered", "every"}})}
    return {**{k: d[k] for k in ONCE}, "wild": d["life"].get("wild")}


def _for_bedrock(d: dict) -> list:
    clips = d["rig"]["clips"]
    return [len(clips), max((c["length"] for c in clips), default=1), d["default_clip"], d["flags"], len(d["variants"]), d["sizes"] != [1, 1], any(b["type"] in ("mcforall:body", "mcforall:breed") for b in d["behavior"])]


def changes(before: dict[str, bytes], now: dict[str, bytes]) -> list[str]:
    """What is different, for people: "entity wolf (model, texture)"."""
    found: dict[str, dict] = {}
    for p in sorted({*before, *now}):
        if before.get(p) != now.get(p) and not p.startswith("mcforall/bedrock/") and (k := _kind(p)):
            found.setdefault(k[0], {})[k[1]] = True
    return [n + (f" ({', '.join(filter(None, parts))})" if any(parts) else "") for n, parts in sorted(found.items())]


def reload(mods: list) -> dict:
    """Bring the running lab up to date with these projects, checked before. Returns changed, restart, creatures and bedrock."""
    from ..export.bedrock import bedrock_files
    from ..export.build import _same_hitboxes
    from ..export.files import zip_bytes
    from ..export.java import java_files
    from . import lab
    if not lab.alive(lab.SERVER):
        raise McfaError("lab reload", "the server is not running", "run `mcfa lab start`")
    bedrock = "Run /geyser help" in lab._log(lab.SERVER)
    out, data, pictures = {"changed": [], "restart": [], "creatures": 0, "bedrock": bedrock}, False, False
    for mod in mods:
        _same_hitboxes(mod)
        started = _started_with(mod)
        before, now = _now_has(mod, started), java_files(mod)
        if bedrock:
            now[f"mcforall/bedrock/{mod.id}.mcpack"] = zip_bytes(bedrock_files(mod)[0])
        else:
            before = {p: d for p, d in before.items() if not p.startswith("mcforall/bedrock/")}
        out["restart"] += restart_for(started, now, bedrock)
        if before == now:
            continue
        out["changed"] += changes(before, now)
        root, new = folder() / mod.id, folder() / f"{mod.id}.new"
        shutil.rmtree(new, ignore_errors=True)
        for p, d in now.items():
            _put(new / p, d)
        shutil.rmtree(root, ignore_errors=True)
        new.rename(root)
        pictures |= _overlay(_looks(), "assets/", mod.id, started, now, _whole_sounds)
        for where in [f for f in _data() if f.parent.parent.name == lab.world_folder().name]:
            data |= before.get("mcforall/loot.json") != now.get("mcforall/loot.json")
            data |= _overlay(where, "data/", mod.id, started, {p: d for p, d in now.items() if "/worldgen/" not in p}, None)
    if not out["changed"]:
        return out
    for where in _data():
        if where.is_dir():
            _pack(where, "data")
    answer = lab.command("mcfa reload out")[0]
    if not answer.startswith("Out: "):
        raise McfaError("lab reload", f"the server cannot use it: {answer}", "run `mcfa lab restart`")
    try:
        if data:
            lab.command("reload")
        if lab.alive(lab.CLIENT):
            _tell_client()
    finally:
        out["creatures"] = int(lab.command("mcfa reload back")[0].rpartition(" ")[2])
    return out


def _whole_sounds(data: bytes) -> bytes:
    """The game adds up the sounds of all packs; ours have to come instead."""
    return json_bytes({k: {**v, "replace": True} for k, v in json.loads(data).items()})


def _overlay(pack: Path, top: str, mod_id: str, started: dict, now: dict, sounds) -> bool:
    """What is not as in the jar goes in the pack, and what is as in the jar again comes out of it. Returns whether anything changed."""
    changed = False
    there = {p.relative_to(pack).as_posix() for p in pack.rglob("*") if p.is_file() and p.relative_to(pack).as_posix().startswith((f"{top}{mod_id}/", f"{top}minecraft/"))} if pack.is_dir() else set()
    want = {p: sounds(d) if sounds and p.endswith("/sounds.json") else d for p, d in now.items() if p.startswith(top) and started.get(p) != d}
    for p in there - set(want):
        if p.startswith(f"{top}{mod_id}/"):
            (pack / p).unlink()
            changed = True
    for p, d in want.items():
        if p not in there or (pack / p).read_bytes() != d:
            _put(pack / p, d)
            changed = True
    return changed


def _tell_client(seconds: float = 60) -> None:
    from . import lab
    text = str(time.time_ns())
    (folder() / "client").unlink(missing_ok=True)
    tmp = folder() / "stamp.tmp"
    tmp.write_text(text)
    tmp.replace(folder() / "stamp")
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        lab.wake(4, 30)
        answer = folder() / "client"
        if answer.is_file():
            if (said := answer.read_text()) != text:
                raise McfaError("lab reload", f"the client cannot use it: {said.removeprefix('error ')}", "run `mcfa lab restart`")
            return
        if not lab.alive(lab.CLIENT):
            raise McfaError("lab reload", "the client stopped", "see `mcfa lab log client`")
        time.sleep(0.05)
    raise McfaError("lab reload", f"the client was not ready in {seconds:.0f} s", "see `mcfa lab log client`")
