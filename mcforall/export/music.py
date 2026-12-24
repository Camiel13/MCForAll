"""Music: the files, the names of the game for them, what the runtime reads, and records."""
from ..project import Mod
from .files import json_bytes
from .geometry import number
from .items import _since

NEAR = 16                                              # as records of the game: a jukebox plays four times as loud, and that carries 64 blocks


def events(mod: Mod) -> dict[str, tuple]:
    """Name of each sound event -> (its file, the track, volume, whether it comes from a jukebox)."""
    out, records = {}, {i.disc for i in mod.items.values() if i.disc}
    for m in mod.pieces.values():
        for i, t in enumerate(m.tracks):
            out[f"music.{m.name}.{i}"] = (f"music/{m.name}_{i}", t, m.volume, False)
        if m.name in records and m.tracks:
            out[f"record.{m.name}"] = (f"music/{m.name}_0", m.tracks[0], min(1.0, m.volume * 1.4), True)
    return out


def disc_id(mod: Mod, name: str) -> str:
    return name if ":" in name else f"{mod.id}:{name}" if name in mod.pieces else f"minecraft:{name}"


def disc(mod: Mod, name: str):
    """The component of an item that a jukebox takes."""
    song = disc_id(mod, name)
    return song if _since("1.21.5") else {"song": song}


def java_music(mod: Mod) -> tuple[dict[str, bytes], dict]:
    """The files, and what goes in sounds.json."""
    files, entries = {}, {}
    if not mod.pieces:
        return files, entries
    for name, (file, track, volume, record) in events(mod).items():
        entries[name] = {"sounds": [{"name": f"{mod.id}:{file}", "stream": True, "volume": number(volume), "attenuation_distance": NEAR if record else 256}]}
        files[f"assets/{mod.id}/sounds/{file}.ogg"] = track.encoded(mod.cache("sounds"))
    for i, m in enumerate(mod.pieces.values()):
        if f"record.{m.name}" in entries:
            files[f"data/{mod.id}/jukebox_song/{m.name}.json"] = json_bytes({"sound_event": {"sound_id": f"{mod.id}:record.{m.name}"}, "description": {"translate": f"music.{mod.id}.{m.name}", "fallback": m.title["en_us"]},
                                                                             "length_in_seconds": number(max(0.1, m.tracks[0].length)), "comparator_output": 1 + i % 15})
    from .java import condition, structure_id
    files["mcforall/music.json"] = json_bytes([{"id": f"{mod.id}:{m.name}", "tracks": [[f"{mod.id}:music.{m.name}.{i}", number(t.length)] for i, t in enumerate(m.tracks)], "fade": number(m.fade), "pause": number(m.pause),
                                                "time": m.time, "always": m.always, "plays": m.by_itself, "when": condition(mod, m.when), **m.places, "structure": [structure_id(mod, n) for n in m.places["structure"]]} for m in mod.pieces.values()], compact=True)
    return files, entries


def bedrock_music(mod: Mod) -> tuple[dict[str, bytes], dict]:
    """The files, and what goes in sound_definitions.json. Music does not come from a place."""
    files, entries = {}, {}
    for name, (file, track, volume, record) in events(mod).items():
        one = {"name": f"sounds/{mod.id}/{file}", "stream": True, "load_on_low_memory": True, "volume": number(volume)}
        entries[f"{mod.id}:{name}"] = {"category": "record", "max_distance": 64, "sounds": [one]} if record else {"category": "music", "max_distance": 512, "min_distance": 256, "sounds": [{**one, "is3D": False}]}
        files[f"sounds/{mod.id}/{file}.ogg"] = track.encoded(mod.cache("sounds"))
    return files, entries
