"""`mcfa look`: one round of improving in one command. Mistakes, what deserves a look, and the pictures to open, of what changed since the last time."""
import hashlib
import json
import re
from dataclasses import fields, is_dataclass
from pathlib import Path

import numpy as np

from .. import __version__
from ..model import ir
from ..project import Mod
from ..sound import Sound
from ..structure import Plan
from . import brief, weak
from .checks import check, verdict
from .review import lines, review

KINDS = ("entity", "item", "block", "structure", "effect", "sound", "status", "enchantment", "music")
STATE = Path(".mcfa") / "look.json"


def digest(*things) -> str:
    """The same text for the same content, also in another run."""
    h = hashlib.sha256()

    def feed(x):
        if isinstance(x, np.ndarray):
            h.update(f"{x.dtype}{x.shape}".encode() + x.tobytes())
        elif isinstance(x, Sound):
            h.update(repr(x.key).encode() + (x.ogg or b""))
        elif isinstance(x, (ir.Clip, ir.Cube)):        # only numbers and names, and many of them
            h.update(repr(x).encode())
        elif isinstance(x, Plan):
            feed([sorted(x.blocks.items()), sorted(x.chests.items()), x.entities])
        elif is_dataclass(x):
            h.update(type(x).__name__.encode())
            for f in fields(x):
                feed(getattr(x, f.name))
        elif isinstance(x, dict):
            for k, v in x.items():
                h.update(f"{k}:".encode())
                feed(v)
        elif isinstance(x, (list, tuple)):
            h.update(f"[{len(x)}".encode())
            for v in x:
                feed(v)
        else:
            h.update(f"{x!r};".encode())
    feed(things)
    return h.hexdigest()[:16]


RULES = "rules of the mod"


def contents(mod: Mod) -> dict[str, dict]:
    """Everything that can be looked at: "entity dragon" -> its parts, each with a digest."""
    out, base = {}, (__version__, mod.detail.name)
    for e in mod.entities.values():
        m = e.model
        rest = [getattr(e, f.name) for f in fields(e) if f.name != "model"]
        out[f"entity {e.name}"] = {"model": digest(base, m.bones, m.texture, m.glow), "settings": digest(base, rest)} | {f"clip {c.name}": digest(base, c) for c in m.clips.values()}
    for kind, all_ in (("item", {n: i for n, i in mod.items.items() if not i.block}), ("block", mod.blocks), ("structure", mod.structures), ("effect", mod.effects), ("sound", mod.sounds), ("status", mod.statuses), ("enchantment", mod.enchantments), ("menu", mod.menus), ("music", mod.pieces)):
        for name, thing in all_.items():
            out[f"{kind} {name}"] = {"": digest(base, thing, mod.items[name]) if kind == "block" else digest(base, thing)}
    if mod.all_rules or mod.boards or mod.advancements or mod.found or mod.stalls or mod.recipes:
        out[RULES] = {"": digest(base, mod.all_rules, mod.boards, mod.advancements, mod.found, mod.stalls, mod.recipes)}
    return out


def _owner(where: str) -> str:
    named = re.match(r"(entity|item|block|structure|effect|sound|status|enchantment|menu|music) '([^']+)'", where)
    return f"{named[1]} {named[2]}" if named else RULES if re.match(r"rule \d|the rules|advancement|loot \d|trades \d|recipe \d", where) else ""


def _same(issue) -> str:
    """An issue without its numbers: 3 pixels too deep is the same thing as 2 pixels too deep."""
    return re.sub(r"-?\d+(\.\d+)?", "#", f"{issue.level} {issue.where}: {issue.cause}")


def pictures(mod: Mod, kind: str, name: str, changed: set, root: Path) -> list[Path]:
    from ..preview.blocks import preview_blocks
    from ..preview.items import preview_items
    from ..preview.menus import preview_menu
    from ..preview.make import preview, preview_effect, review_sheet
    from ..preview.sounds import preview_music, preview_sound
    from ..preview.structures import preview_structure
    if kind in ("rules", "enchantment"):
        return []
    if kind == "item":
        return [preview_items(mod, [name], root)]
    if kind == "status":
        return [preview_items(mod, [name], root, mod.statuses, "status")]
    if kind == "menu":
        return [preview_menu(mod, name, root)]
    if kind == "block":
        return [preview_blocks(mod, [name], root)]
    if kind == "structure":
        return [preview_structure(mod, name, root)]
    if kind == "effect":
        return [p for p in [preview_effect(name, mod.effects[name], root)] if p]
    if kind == "music":
        return preview_music(mod.pieces[name], root, mod.cache("sounds"))[:1]
    if kind == "sound":
        return preview_sound(name, mod.sounds[name], root, mod.cache("sounds"))[:1]
    e, out = mod.entities[name], []
    if "model" in changed:
        out.append(review_sheet(e, root))
        for c in e.model.clips.values():               # what the last look drew would show the old model
            drawn = preview(e, root, c.name)
            out += drawn if f"clip {c.name}" in changed else []
        return out
    return [p for c in e.model.clips.values() if f"clip {c.name}" in changed for p in preview(e, root, c.name)]


def words(mod: Mod, kind: str, name: str) -> list[str]:
    """What `mcfa review` says about one thing."""
    if kind == "entity":
        e = mod.entities[name]
        return [*(x.removeprefix("  ") for x in lines(review(e))[1:]), *weak.behavior(mod, e), *weak.commands(mod, kind, name)]
    if kind == "rules":
        return weak.commands(mod, "rule", "")
    return [*{"item": lambda: weak.item(mod, mod.items[name]), "block": lambda: weak.block(mod, mod.blocks[name]), "structure": lambda: weak.structure(mod, mod.structures[name]), "effect": lambda: weak.effect(mod, name), "sound": lambda: weak.sound(mod, name), "status": lambda: weak.status(mod, mod.statuses[name]), "enchantment": lambda: weak.enchantment(mod, mod.enchantments[name]), "menu": lambda: [], "music": lambda: []}[kind](), *weak.commands(mod, kind, name)]


def look(mod: Mod, root: Path, names=(), everything: bool = False) -> dict:
    """changed: for each thing what changed, its issues, what deserves a look, and its pictures. elsewhere: issues of all the rest.
    solved, fresh: how many issues went and came since the last time, or None the first time."""
    path, now = root / STATE, contents(mod)
    try:
        before = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        before = {"things": {}, "issues": None}
    issues, out = check(mod), []
    for key, parts in now.items():
        kind, name = key.split(" ", 1)
        old = before["things"].get(key, {})
        asked = everything or name in names
        changed = set(parts) if asked or not old else {p for p in parts if old.get(p) != parts[p]}
        if names and name not in names or not changed and set(old) == set(parts):
            continue
        out.append({"kind": kind, "name": name, "new": not old, "changed": sorted(p for p in changed if p), "issues": [i for i in issues if _owner(i.where) == key],
                    "review": words(mod, kind, name), "images": pictures(mod, kind, name, changed, root)})
    shown = {f"{r['kind']} {r['name']}" for r in out}
    said, last = {_same(i) for i in issues}, None if before["issues"] is None else set(before["issues"])
    # What was not shown because of `names` stays something that changed
    kept = {k: v if not names or k in shown or before["things"].get(k) == v else before["things"].get(k, {}) for k, v in now.items()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"things": {k: v for k, v in kept.items() if v}, "issues": sorted(said)}, indent=1), encoding="utf-8")
    return {"things": out, "same": [k for k in now if k not in shown], "elsewhere": [i for i in issues if _owner(i.where) not in shown],
            "solved": None if last is None else len(last - said), "fresh": None if last is None else len(said - last), "issues": issues}


def text(r: dict, root: Path) -> list[str]:
    out = []
    for t in r["things"]:
        what = "new" if t["new"] else ", ".join(t["changed"]) or "changed"
        out.append(f"{t['kind']} {t['name']} ({what if len(what) < 90 else str(len(t['changed'])) + ' parts changed'})")
        out += [f"  {x}" for x in "\n".join(brief.lines(t["issues"], place=lambda i: i.where.partition(", ")[2] or i.where)).splitlines()]
        out += [f"  {line}" for line in t["review"]]
        out += [f"  open {p.relative_to(root)}" for p in t["images"]]
    if r["elsewhere"]:
        out.append("in what did not change:")
        out += [f"  {x}" for x in brief.lines(r["elsewhere"], fixes=False)]
    out.append(f"{len(r['things'])} changed, {len(r['same'])} the same" + (" (--all shows everything)" if r["same"] else ""))
    return out + verdict(r["issues"], "look", f"; since the last time {r['solved']} solved and {r['fresh']} new" if r["solved"] is not None else "")
