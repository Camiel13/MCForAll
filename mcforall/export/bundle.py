"""The other mods that a mod needs, to put inside its files: one file for a player, one for a server, and nothing else to install."""
import json
import zipfile
from pathlib import Path

from .. import download, paths
from ..errors import McfaError
from .files import zip_bytes

ABOUT = "included-mods.txt"
SOURCES = {"geyser-fabric": "https://github.com/GeyserMC/Geyser", "floodgate": "https://github.com/GeyserMC/Floodgate"}     # they do not say it themselves


def mods(side: str) -> list[Path]:
    """Fabric API for everybody. For a server also what Bedrock players need, on the versions of the game where they can join:
    Geyser, Floodgate (so that they need no Java account), and what translates for a Geyser of another version."""
    v = paths.VERSIONS
    try:
        found = [download.modrinth(v["fabric_api_modrinth"])]
        if side == "server" and "geyser" in v:
            geyser, others = download.geyser(), v.get("geyser_with", [])
            found += [_for_this_game(geyser) if others else geyser, download.modrinth(v["floodgate_modrinth"]), *(download.helper(m) for m in others)]
    except McfaError as e:
        raise McfaError(e.where, e.cause, f"{e.fix}. Or build without the other mods: `mcfa build --no-bundle`") from None
    return found


def _for_this_game(geyser: Path) -> Path:
    """The same Geyser, that says it fits this version of the game. Without this a server needs a settings file for the loader."""
    out = geyser.with_name(f"{geyser.stem}-for-{paths.VERSIONS['minecraft']}.jar")
    if not out.is_file():
        with zipfile.ZipFile(geyser) as z:
            files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        about = json.loads(files["fabric.mod.json"])
        about["depends"]["minecraft"] = paths.fits(paths.VERSIONS["minecraft"])
        files["fabric.mod.json"] = json.dumps(about, indent=1).encode()
        tmp = out.with_suffix(".part")
        tmp.write_bytes(zip_bytes(files))
        tmp.replace(out)
    return out


def notices(jars: list[Path]) -> dict[str, bytes]:
    """Whose work is inside, under which license, and where its source is. Their licenses ask for this."""
    lines = ["This file holds these other mods, each under its own license:", ""]
    for jar in jars:
        with zipfile.ZipFile(jar) as z:
            m = json.loads(z.read("fabric.mod.json"), strict=False)
        contact = m.get("contact", {})
        license = m.get("license", "see its source")
        changed = " (changed: the version of Minecraft that it asks for)" if "-for-" in jar.name else ""
        lines += [f"{m.get('name', m['id'])} {m['version']}{changed}", f"  license: {license if isinstance(license, str) else ', '.join(license)}",
                  f"  source:  {contact.get('sources') or SOURCES.get(m['id']) or contact.get('homepage') or 'see its own file'}", ""]
    text = "\n".join(lines)
    gpl = {"GPL-3.0.txt": Path(__file__).with_name("GPL-3.0.txt").read_bytes()} if "GPL-3.0" in text else {}     # wants its text to go along
    return {ABOUT: text.encode(), **gpl}
