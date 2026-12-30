"""The other mods that a mod needs, to put inside its files: one file for a player, one for a server, and nothing else to install."""
import json
import zipfile
from pathlib import Path

from .. import download, paths
from ..errors import McfaError

ABOUT = "included-mods.txt"
SOURCES = {"geyser-fabric": "https://github.com/GeyserMC/Geyser", "floodgate": "https://github.com/GeyserMC/Floodgate"}     # they do not say it themselves


def mods(side: str) -> list[Path]:
    """Fabric API for everybody. For a server also what Bedrock players need, on the versions of the game where they can join:
    Geyser, and Floodgate, so that they need no Java account."""
    v = paths.VERSIONS
    try:
        found = [download.modrinth(v["fabric_api_modrinth"])]
        if side == "server" and "geyser" in v:
            found += [download.geyser(), download.modrinth(v["floodgate_modrinth"])]
    except McfaError as e:
        raise McfaError(e.where, e.cause, f"{e.fix}. Or build without the other mods: `mcfa build --no-bundle`") from None
    return found


def notices(jars: list[Path]) -> dict[str, bytes]:
    """Whose work is inside, under which license, and where its source is. Their licenses ask for this."""
    lines = ["This file holds these other mods, each under its own license:", ""]
    for jar in jars:
        with zipfile.ZipFile(jar) as z:
            m = json.loads(z.read("fabric.mod.json"), strict=False)
        contact = m.get("contact", {})
        license = m.get("license", "see its source")
        lines += [f"{m.get('name', m['id'])} {m['version']}", f"  license: {license if isinstance(license, str) else ', '.join(license)}",
                  f"  source:  {contact.get('sources') or SOURCES.get(m['id']) or contact.get('homepage') or 'see its own file'}", ""]
    return {ABOUT: "\n".join(lines).encode()}
