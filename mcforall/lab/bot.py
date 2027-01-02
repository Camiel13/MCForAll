"""A Bedrock player without a screen, that checks what the server sends: `mcfa lab bot`."""
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .. import paths
from ..errors import McfaError
from ..export.java import _takes, span
from ..fx.parts import Haze, Part, Rubble
from . import lab, trial


def _library() -> Path:
    """The folder with the program that speaks Bedrock's protocol, from npm. Downloaded once."""
    folder = paths.cache_dir() / "bot"
    if not shutil.which("node") or not shutil.which("npm"):
        raise McfaError("lab bot", "Node.js is not installed", "install node and npm, or leave this test out")
    if not (folder / "node_modules" / "bedrock-protocol").is_dir():
        folder.mkdir(parents=True, exist_ok=True)
        done = subprocess.run(["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund", f"bedrock-protocol@{paths.VERSIONS['bedrock_protocol']}"],
                              cwd=folder, capture_output=True, text=True)
        if done.returncode:
            raise McfaError("lab bot", f"npm failed: {done.stderr.strip()[-300:]}", "check the internet connection")
    return folder / "node_modules"


def _lasts(m, x) -> int:
    """Seconds until nothing of this effect is on a screen any more: a fog goes in the time in which it came."""
    fogs = [m.fogs[name].blend for p in x.of(Haze) if (name := p.fog.split(":")[-1]) in m.fogs]
    return math.ceil(x.over() + max(fogs, default=0))


def spec(mods: list, packs: list[Path]) -> dict:
    """What the bot should see."""
    return {
        "packs": [str(p) for p in packs], "port": lab.BEDROCK_PORT, "version": paths.VERSIONS["bedrock_client"], "ground": lab.GROUND, "viewer": lab.VIEWER,
        "mcfa": [sys.executable, "-m", "mcforall"], "chunks": min(12, max(4, lab.PROPERTIES["simulation-distance"])),
        "entities": [_entity(m, e) for m in mods for e in m.entities.values()],
        "blocks": [{"id": f"{m.id}:{n}", "looks": _looks(m, b)} for m in mods for n, b in m.blocks.items()],
        "items": [{"id": f"{m.id}:{n}", "press": _press(m, it)} for m in mods for n, it in m.items.items()],
        # lines such as a bolt go out as many small pieces, all the same as other particles
        "effects": [f"{m.id}:{n}" for m in mods for n, x in m.effects.items() if n not in m.inner and x.emitters],
        "rubble": [f"{m.id}:{n}" for m in mods for n, x in m.effects.items() if n not in m.inner and any(isinstance(p, Rubble) for p in x.parts)][:2],
        "marks": [f"{m.id}:{n}" for m in mods for n, x in m.effects.items() if n not in m.inner and any(e.lies() and not e.spots and not e.runs for e in x.emitters)],
        "stains": [f"{m.id}:{n}" for m in mods for n, x in m.effects.items() if n not in m.inner and (lie := [e for e in x.emitters if e.lies() and not e.spots]) and all(e.runs for e in lie)],
        "ahead": [{"id": f"{m.id}:{n}", "far": max(a for e in x.emitters for a, _ in e.spots)} for m in mods for n, x in m.effects.items() if n not in m.inner and any(e.spots for e in x.emitters)],
        "collides": [{"id": f"{m.id}:{n}", "speed": b.params["above"] + 10, "away": 1.2 + e.width / 2} for m in mods for n, e in m.entities.items() for b in e.behavior
                     if b.type == "mcforall:collide" and b.params["who"] != "creatures" and b.params["per"] and not b.params["when"] and not b.params["hitboxes"]],
        "large": [{"id": f"{m.id}:{n}", "size": e.sizes[0]} for m in mods for n, e in m.entities.items() if e.sizes[0] == e.sizes[1] and max(e.width + 2 * span(e), e.height) >= 2 and not any(b.type == "mcforall:body" for b in e.behavior)][:1],
        "rides": [{"id": f"{m.id}:{n}", "clips": list(e.model.clips), "flies": [c for k in ("fly", "glide", "hover", "narrow") if (c := e.moves.get(k))]}
                  for m in mods for n, e in m.entities.items() if e.seats and "fly" in e.moves and any(b.type == "mcforall:ride" for b in e.behavior)][:2],
        "holds": [{"id": f"{m.id}:{n}", "clip": b.params["clip"], "length": e.model.clips[b.params["clip"]].length} for m in mods for n, e in m.entities.items() for b in e.behavior
                  if b.type == "mcforall:attack" and any(s.params.get("hold") and s.params.get("sight") != 0 for s in b.params["steps"]) and not any(s.params["damage"] >= 20 for s in b.params["steps"])][:1],
        "screens": [{"id": f"{m.id}:{n}", "kinds": list(dict.fromkeys("frost" if getattr(p, "what", "") == "frost" else p.kind for p in x.of(Part) if p.SCREEN)), "lasts": _lasts(m, x)}
                    for m in mods for n, x in m.effects.items() if n not in m.inner and any(p.SCREEN for p in x.parts)],
        "fogs": [f"{m.id}:{n}" for m in mods for n in m.fogs],
        "music": [{"id": f"{m.id}:{n}", "sound": f"{m.id}:music.{n}.0", "returns": x.by_itself,
                   "wait": 8 + (math.ceil(sum(t.length + x.pause for t in x.tracks)) if x.by_itself else 0)}        # it may play already, and then only its next beginning is heard
                  for m in mods for n, x in m.pieces.items() if x.tracks],
        "menus": [x for m in mods for x in _menus(m)],
        "stalls": [x for m in mods for x in _stalls(m)],
        "rooms": [x for m in mods for s in m.structures.values() for x in _rooms(m, s)],
        "words": [w for m in mods for w in _words(m, mods)],
    }


def _press(m, it) -> "dict | None":
    """How long to hold its button, when it wears down of that without something to aim at."""
    from ..export.items import item_id
    for p in (b.params for b in it.does if b.params["event"] == "released" and it.press and it.lasts):
        if p["to"] == "self" and p["cost"] != 0 and p["chance"] == 1 and not p["when"] and not p["sneak"]:
            return {"seconds": max(it.press.full, p["after"]) + 0.5, "take": p["take"] and item_id(m, p["take"][0])}
    return None


def _menus(m) -> list[dict]:
    """Screens: which pictures of ours lie where when nothing has happened yet, and a button that changes a number."""
    from ..export.java import whole
    from ..export.menus import looks
    out = []
    for x in m.menus.values():
        there, button, taken = [], None, set()
        for p, own in zip(x.parts, looks(m, x)[0]):
            if p.kind == "slot" or taken & set(p.cells):
                continue
            taken |= set(p.cells)
            if p.when:
                continue
            there += [[c[1] * 9 + c[0], n if ":" in n else f"{m.id}:{n}"] for c, (n, *_) in zip(p.cells, own) if n and ":" not in n and p.value is None]
            add = next((d.params["add"] for d in p.does if d.params["add"] and not d.params["when"]), None)
            if button is None and p.kind == "button" and add:
                name = next(iter(add))
                button = {"slot": p.cells[0][1] * 9 + p.cells[0][0], "number": whole(m, name), "give": [f"{'mcfa give' if n.startswith(f'{m.id}:') or n in m.items else 'give'} {n if ':' in n else f'{m.id}:{n}'} {{}} {k}" for n, k in [p.costs or (None, 0)] if n]}
        out.append({"id": f"{m.id}:{x.name}", "title": x.title["en_us"], "there": there, "blank": f"{m.id}:menu.{x.name}.blank" if len({c for p in x.parts for c in p.cells}) < 9 * x.rows else None, "button": button})
    return out


def _stalls(m) -> list[dict]:
    """Villagers of the game that sell something of the mod: how to get one, and how many to ask before one has to have it."""
    out = []
    for s in m.stalls:
        who, gives = s.who[0], [f"{m.id}:{n}" for n in (o.params["gives"][0] if isinstance(o.params["gives"], (tuple, list)) else o.params["gives"] for o in s.offers) if n in m.items]
        if gives:
            data = "" if who.endswith("wandering_trader") else f',VillagerData:{{profession:"{who if ":" in who else "minecraft:" + who}",level:{s.level},type:"minecraft:plains"}}'
            out.append({"who": who, "kind": "minecraft:wandering_trader" if not data else "minecraft:villager", "data": data, "gives": gives, "tries": math.ceil(5 / s.chance)})
    return out[:3]


def _rooms(m, s) -> list[dict]:
    """A plan or a room of a structure that is small enough to stand in front of the bot, with how many blocks have to arrive."""
    from ..export.structures import pools
    out = [{"id": f"{m.id}:{file}", "blocks": sum(b.split("[")[0].removeprefix("minecraft:") != "air" for p, b in plan.blocks.items() if p not in (plan.doors if s.rooms else ()))}
           for all_ in pools(s).values() for file, plan, _ in all_ if max(plan.size()) <= 24]
    return out[:2]


def _words(m, mods) -> list[dict]:
    """The lists at the side and the bars, each with what makes it be there for the bot. Of several boards only the first, which nothing can hide:
    the numbers of the other mods go back to 0 too, or a list of theirs stays in its place."""
    from ..export.java import params, scores
    from ..export.status import letter
    out, boards = [], [b for b in m.boards if b.type == "mcforall:board"][:1]
    for b in (*boards, *(b for b in m.boards if b.type == "mcforall:bar")):
        p = params(m, b)
        for text, when in [(x["text"], x["when"]) for x in p["steps"]] if b in boards else [(p["text"], None)]:
            commands = trial.meet(None, "&".join(w for w in (p["when"], when) if w))
            out.append({"kind": "list" if b in boards else "bar", "text": trial.plain(text), "when": [c.replace(f"as {lab.VIEWER} ", "as @a[tag=bot_player] ") for c in commands],
                        "before": [f"execute as @a[tag=bot_player] run mcfa score {n} 0" for x in mods for n in scores(x)]})
    for s in [*m.statuses.values()][:3]:                  # a line above the hotbar, with its picture as a letter
        out.append({"kind": "status", "text": f"{letter(m, s.name)} {s.title['en_us']}", "before": [], "when": [f"mcfa inflict @a[tag=bot_player] {m.id}:{s.name} 5"]})
    from ..project import FITS
    for e in [e for e in m.enchantments.values() if any(n in FITS for n in e.fits)][:3]:                # its name among the lines below the item
        who, thing = "@a[tag=bot_player]", FITS[next(n for n in e.fits if n in FITS)][2]
        out.append({"kind": "enchantment", "text": e.title["en_us"], "before": [f"item replace entity {who} weapon.mainhand with minecraft:{thing}"], "when": [f"enchant {who} {m.id}:{e.name}"]})
    for a in [a for a in m.advancements.values() if not a.quiet and (a.parent or a.when)][:3]:          # each comes as a message at the top of the screen
        who, me = "@a[tag=bot_player]", f"{m.id}:{a.name}"
        out.append({"kind": "toast", "text": a.title if isinstance(a.title, str) else a.title["en_us"], "before": [f"advancement revoke {who} only {me}"], "when": [f"advancement grant {who} only {me}"]})
    return out


def _looks(m, b) -> list:
    """[state, its block on Bedrock]: each look, and of a block that joins others or has corners a few."""
    from ..export.blocks import SIDES, forms
    if b.joins:
        sides = ["north", "east", "south", "west"]
        return [[",".join(f"{s}={'true' if s in on else 'false'}" for s in sides), f"{m.id}:{b.name}.{''.join(s[0] for s in on) or '0'}"] for on in ([], ["north"], ["east", "south"], sides)]
    all_, states = forms(b)
    return [[",".join(f"{k}={v}" for k, v in when.items()), f"{m.id}:{all_[i].file}" + (f"_{SIDES[turn]}" if b.turns else "")] for when, i, turn in {i: (w, i, t) for w, i, t in reversed(states) if w.get("part", "0") == "0"}.values()]


def _entity(m, e) -> dict:
    """What it should look like, its sound when it is hurt when that is one of the mod, whether it is a thing, the flag for its bar, and whether it hangs and swings every way."""
    aim = not e.scenery or any(b.params.get("event") == "used" or b.type in ("mcforall:talk", "mcforall:trade") for b in e.behavior)          # nobody can aim at other scenery
    more = 0.1 if e.solid else 0
    bar = next((b for b in e.behavior if b.type == "mcforall:boss"), None)
    return {"id": f"{m.id}:{e.name}", "title": e.title["en_us"], "width": aim and e.width + more, "height": aim and e.height, "clip": next(iter(e.model.clips), None),
            "hurt": f"{m.id}:{e.voice.hurt}" if e.voice and e.voice.hurt in m.sounds else None, "thing": not e.alive and not e.scenery, "bar": bar is not None, "when": trial.meet("@e[tag=bot]", bar and bar.params["when"]),
            "dies": 0 if "plunge" in e.moves else min((e.model.clips[x["clip"]].length for x in _takes(e, e.death_clip)), default=0),
            "talk": _talk(e), "shop": any(b.type == "mcforall:trade" for b in e.behavior),
            "swings": any(b.type == "mcforall:body" and b.params["hang"] and b.params["axis"] is None and b.params["shape"] for b in e.behavior)}


def _talk(e) -> "dict | None":
    """The first page of its conversation as a new player sees it, and a choice that goes on to another page."""
    talk = next((b.params for b in e.behavior if b.type == "mcforall:talk"), None)
    if talk is None:
        return None
    pages, text = {p["name"]: p for p in talk["pages"]}, lambda x: x if isinstance(x, str) else x["en_us"]
    own = [talk["steps"][i].params for i in talk["pages"][0]["choices"]]
    way = next((c for c in own if c["to"] and not c["item"] and not c["become"] and not c["gone"]), None)
    return {"text": trial.plain(talk["pages"][0]["text"]), "choices": [text(c["label"]) for c in own if not c["when"]], "when": [c.replace(f"as {lab.VIEWER} ", "as @a[tag=bot_player] ") for c in trial.meet("@e[tag=bot]", talk["when"])],
            "press": way and text(way["label"]), "ready": way and [c.replace(f"as {lab.VIEWER} ", "as @a[tag=bot_player] ") for c in trial.meet("@e[tag=bot]", way["when"])],
            "then": way and trial.plain(pages[way["to"]]["text"])}


def run(mods: list, packs: list[Path]) -> tuple[bool, str]:
    """Let it join the running lab. Returns whether all went well, and what it saw."""
    if not lab.alive(lab.SERVER):
        raise McfaError("lab bot", "the server is not running", "run `mcfa lab start --only server --raknet`")
    modules = _library()
    if not lab._until(lambda: "BedrockBot" not in lab.command("list")[0], 20, 0.5):
        raise McfaError("lab bot", "the bot of an earlier run is still in the game", "wait a moment, and try again")
    with trial.no_craters(), tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(spec(mods, packs), f)
        f.flush()
        try:
            done = subprocess.run(["node", str(Path(__file__).with_name("bot.js")), f.name], env={**lab.os.environ, "NODE_PATH": str(modules)},
                                  capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            raise McfaError("lab bot", "it did not finish within ten minutes", "see `mcfa lab log server`") from None
    missed = missing(lab.log(lab.SERVER))
    lines = [(done.stdout + done.stderr[-500:]).strip(), *(f"FAIL Bedrock players miss something: {x}" for x in missed)]
    return done.returncode == 0 and not missed, "\n".join(lines)


def missing(log: list[str]) -> list[str]:
    """What the runtime could not send to Bedrock players, which it says once per start of the server before it goes on, and what Geyser could not read."""
    return [x.split("[MCForAll] ", 1)[1] for x in log if "[MCForAll]" in x and "Geyser" in x and ("go without it" in x or "falling back" in x or "does not let us" in x)] + \
        [x[x.index("Downstream packet error"):] for x in log if "Downstream packet error" in x]
