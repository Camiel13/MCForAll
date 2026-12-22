"""Holds the particles that we make for Bedrock against the schemas that Mojang publishes: `.venv/bin/python tests/schemas.py`.

Nobody can look at Bedrock here, but a field with a wrong name, a wrong kind of value or a missing part does show this way. It takes every example of the docs; the
schemas come from github.com/Mojang/bedrock-samples and stay in .cache/schemas.
"""
import json
import posixpath
import re
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import quote, unquote

sys.path.insert(0, str(Path(__file__).parent))
from game import write                                  # noqa: E402

from mcforall import paths                             # noqa: E402
from mcforall.export import effects                    # noqa: E402
from mcforall.project import load                      # noqa: E402

FROM = "https://raw.githubusercontent.com/Mojang/bedrock-samples/main/metadata/json_schemas/"
PARTICLE = "client/particles/1.26.70/Particle Effect Data.json"
KINDS = {"object": dict, "array": list, "string": str, "boolean": bool, "number": (int, float), "integer": int, "null": type(None)}
SEEN = {}


def schema(name: str) -> dict:
    if name not in SEEN:
        file = paths.cache_dir() / "schemas" / name
        if not file.is_file():
            file.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(FROM + quote(name), timeout=30) as r:
                file.write_bytes(r.read())
        SEEN[name] = json.loads(file.read_text())
    return SEEN[name]


def wrong(value, s: dict, here: str, at: str = "") -> list[str]:
    """What does not fit, with its place. Stricter than the schemas themselves: a field that they do not name is wrong too."""
    if "$ref" in s:
        name = posixpath.normpath(posixpath.join(posixpath.dirname(here), unquote(s["$ref"])))
        return wrong(value, schema(name), name, at)
    out, kind = [], s.get("type")
    if kind and not (isinstance(value, KINDS[kind]) and not (kind in ("number", "integer") and isinstance(value, bool))):
        return [f"{at}: {value!r:.60} is no {kind}"]
    if "enum" in s and value not in s["enum"]:
        out.append(f"{at}: {value!r} is none of {s['enum']}")
    if isinstance(value, (int, float)) and not s.get("minimum", value) <= value <= s.get("maximum", value):
        out.append(f"{at}: {value} is too small or too large")
    if isinstance(value, list):
        if not s.get("minItems", 0) <= len(value) <= s.get("maxItems", len(value)):
            out.append(f"{at}: {len(value)} values")
        for i, v in enumerate(value if "items" in s else []):
            out += wrong(v, s["items"], here, f"{at}[{i}]")
    if isinstance(value, dict):
        known, more = s.get("properties", {}), s.get("additionalProperties")
        out += [f"{at}: {k!r} is missing" for k in s.get("required", ()) if k not in value]
        for k, v in value.items():
            if k in known:
                out += wrong(v, known[k], here, f"{at}/{k}")
            elif isinstance(more, dict):
                out += wrong(v, more, here, f"{at}/{k}")
            elif known and more is not True and not s.get("patternProperties"):
                out.append(f"{at}: there is no field {k!r}")
    for one in (s.get("oneOf"), s.get("anyOf")):
        if one and all(tries := [wrong(value, x, here, at) for x in one]):
            out += min(tries, key=lambda t: (-max(p.count("/") + p.count("[") for p in t), len(t)))
    for x in s.get("allOf", ()):
        out += wrong(value, x, here, at)
    return out


def main() -> bool:
    bad = count = 0
    with tempfile.TemporaryDirectory(dir=paths.cache_dir()) as folder:
        for root in write(Path(folder) / "mods"):
            for name, data in effects.bedrock_effects(load(root)).items():
                if not re.fullmatch(r"particles/.*\.json", name):
                    continue
                count += 1
                for problem in wrong(json.loads(data)["particle_effect"], schema(PARTICLE), PARTICLE):
                    bad += 1
                    print(f"{root.name} {name}{problem}")
    print(f"{count} particles, {bad} mistakes")
    return not bad


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
