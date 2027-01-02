"""The `mcfa` command."""
import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")     # before numpy: the matrices here are small, and more threads only make every command slower and larger

from . import events, paths
from .check import brief
from .errors import McfaError, Mistakes


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result, text, ok = args.run(args)
    except McfaError as e:
        if getattr(args, "root", None):
            events.emit(args.root, args.command, "error", **e.to_dict())
        several = isinstance(e, Mistakes)
        if args.json:
            more = {"errors": [x.to_dict() for x in e.errors], "issues": [i.to_dict() for i in e.issues]} if several else {}
            print(json.dumps({"ok": False, "error": e.to_dict(), **more}))
        else:
            lines = [f"error: {x}" for x in e.errors] + brief.lines(e.issues) if several else [f"error: {e}"]
            if several:
                lines.append(f"{args.command}: stopped, {len(e.errors)} mistake{'s' if len(e.errors) > 1 else ''}. What needs something that they would have made was left out of this")
            print("\n".join(lines), file=sys.stderr)
        return 1
    print(json.dumps({"ok": ok, **result}, default=str) if args.json else text)
    return 0 if ok else 1


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output")
    project = argparse.ArgumentParser(add_help=False, parents=[common])
    project.add_argument("--project", type=Path, default=Path.cwd(), help="project folder (default: here)")
    project.add_argument("--detail", help="lite, standard or epic instead of the level in mcfa.toml")
    project.add_argument("--minecraft", metavar="VERSION", help="another version of the game than the first one in mcfa.toml, see `mcfa versions`")
    p = argparse.ArgumentParser(prog="mcfa", description="Build Fabric mods for Java and Bedrock players from Python.")
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    def add(name, run, help, parent):
        s = sub.add_parser(name, help=help, description=help, parents=[parent])
        s.set_defaults(run=run)
        return s

    add("new", _new, "start a project in a new folder", common).add_argument("name", type=Path)
    add("check", _check, "find mistakes in the project", project).add_argument("--all", action="store_true", help="every one apart, also when many say the same")
    s = add("look", _look, "check, preview and review in one: mistakes, what deserves a look and pictures to open, of what changed since the last time", project)
    s.add_argument("names", nargs="*", metavar="name", help="only these entities, items, effects or sounds, changed or not")
    s.add_argument("--all", action="store_true", help="everything, changed or not")
    s = add("preview", _preview, "draw models, clips, items, effects and sounds as PNG, without Minecraft", project)
    s.add_argument("entity", nargs="?", help="or the name of an item, a block or a structure")
    s.add_argument("--clip")
    s.add_argument("--effect", help="draw an effect, by day and by night")
    s.add_argument("--moving", type=float, default=0.0, metavar="SPEED", help="with --effect: it goes along at so many blocks per second, to see what it leaves behind")
    s.add_argument("--sound", help="draw a sound: how loud it is over time and which tones it has; also writes a file to listen to")
    s.add_argument("--times", type=float, nargs="+", help="seconds in the clip or effect (needs --clip or --effect)")
    s.add_argument("--close", metavar="BONE", action="append", default=[], help="only this bone and everything below it; may be given more than once")
    s.add_argument("--view", type=float, nargs=2, metavar=("YAW", "PITCH"), help="one direction instead of every side: 180 0 looks at its front, 90 0 at its left side, 0 40 at its back from above")
    s.add_argument("--plain", action="store_true", help="in grey, so that only shape and light are left")
    s.add_argument("--outline", action="store_true", help="only its shadow, large and small: can you tell what it is?")
    s.add_argument("--bones", action="store_true", help="with the pivots and names of the bones on top")
    s.add_argument("--look", type=float, nargs=2, metavar=("YAW", "PITCH"), help="with the head turned: degrees to its right and down (needs look=... in mod.entity)")
    s.add_argument("--flag", action="append", default=[], help="with this flag on, such as 'angry'; may be given more than once")
    s.add_argument("--variant", metavar="NAME", help="how this variant looks")
    s.add_argument("--overlap", action="store_true", help="red where parts go through each other: the worst moment of every pair, or with --clip that clip")
    s.add_argument("--trail", metavar="BONE", action="append", default=[],
                   help="with --clip: the path of this bone or locator through the clip, in one picture; may be given more than once")
    add("review", _review, "what deserves a look: a sheet with the shape and every part up close, and numbers; of items, effects, sounds and fights what is easy to forget", project).add_argument(
        "name", nargs="?", help="one entity, item, effect or sound")
    add("logic", _logic, "what a creature can come to, without the game: how each reaction, answer and phase is reached, and what never happens", project).add_argument(
        "name", nargs="?", help="one entity")
    s = add("test", _test, "play your own tests in tests/*.py, as fast as they can go: in Python where that is enough, and else in a game without a screen that waits for the next time", project)
    s.add_argument("names", nargs="*", metavar="name", help="only the tests with these names, or a part of them, or all of these files")
    s.add_argument("--times", type=int, default=1, metavar="N", help="all of it so many times, for what happens by chance")
    s.add_argument("--show", metavar="TEST", help="play this one before a client, and film it")
    s.add_argument("--fresh", action="store_true", help="play every recording again, also when nothing changed")
    s.add_argument("--accept-eula", action="store_true", help="say once that you agree with https://aka.ms/MinecraftEULA")
    s.add_argument("--measure", metavar="CREATURE", help="no tests, but numbers: how often it attacks, what it breaks off, what a player loses by each attack, and where it jerks")
    s.add_argument("--minutes", type=float, default=3, help="with --measure: how long for each scene (default 3, which takes some seconds)")
    s.add_argument("--players", type=int, help="with --measure: against so many (default: one at three moments of its life, and then four)")
    s.add_argument("--armor", default="none", help="with --measure: what they wear, such as iron")
    s.add_argument("--health", type=float, help="with --measure: the share of its health that it begins with, 0 to 1")
    s.add_argument("--land", help="with --measure: flat, rough, narrow, water, lava, or island in the End")
    s.add_argument("--where", default="overworld", help="with --measure: overworld, the_nether or the_end")
    s.add_argument("--at", type=float, nargs=3, metavar=("X", "HEIGHT", "Z"), help="with --measure: where it begins, in blocks from the middle")
    add("build", _build, "write the jars and the Bedrock pack to dist/, for every version of the game in mcfa.toml", project).add_argument(
        "--no-bundle", action="store_true", help="one small jar for players and servers, without Fabric API, Geyser and other mods: for a website, or who installs those separately")
    add("link", _link, "put this project inside another mod, one with Java of its own that only wants some effects, creatures or items from here", project).add_argument(
        "folder", type=Path, help="the folder of that mod, with its build.gradle")
    s = add("names", _names, "find a name of the game: items, blocks, creatures, status effects, sounds, biomes and tags with this word in them", common)
    s.add_argument("words", nargs="+", metavar="word")
    s.add_argument("--minecraft", metavar="VERSION", help="in this version (default: the newest that mods are made for by default)")
    s = add("texture", _texture, "show a block of the game with the parts that have a color of their own, and what mat.recolor makes of it: `texture magma_block \"#3ab8ff\"`", project)
    s.add_argument("block", help="a block of the game, such as diamond_ore")
    s.add_argument("colors", nargs="*", metavar="color", help="one for what is colored in it, or one for each part, with - for a part that stays")
    add("versions", _versions, "show the versions of Minecraft that mods can be made for", common)
    s = add("list", _list, "show the API: the names of everything, or with a subject such as `mat` or `behavior` what each of its functions does", common)
    s.add_argument("subjects", nargs="*", metavar="subject", help="a part of the API, or any word: then everything that is about it")
    s.add_argument("--all", action="store_true", help="what every function does, of all subjects")
    add("describe", _describe, "explain parts of the API", common).add_argument("names", nargs="+", metavar="name")
    s = add("docs", _docs, "show the pages that explain a subject with examples, or read a page, or only the part about a word: `docs world talking`, `docs saddle`", common)
    s.add_argument("pages", nargs="*", metavar="page or word")
    s.add_argument("--all", action="store_true", help="the whole page, also when it is long")
    from .lab.commands import add_parser
    add_parser(sub, project)
    return p


def open_project(args):
    """Load the project of a command and remember its root for the event log."""
    from . import project
    args.root = project.find_root(args.project.resolve())
    events.emit(args.root, args.command, "start")
    try:
        return project.load(args.root, args.detail, args.minecraft)
    except McfaError as e:
        raise project.mistakes(args.root, args.detail, args.minecraft) or e from None


def _new(args):
    target: Path = args.name.resolve()
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise McfaError(str(target), "this folder already has files in it", "choose another name")
    if not paths.TEMPLATE.is_dir():
        raise McfaError("template", f"{paths.TEMPLATE} is missing", "run mcfa from a complete checkout of MCForAll")
    id = re.sub(r"[^a-z0-9_]+", "_", target.name.lower()).strip("_")
    from .project import Mod
    values = {"id": id, "name": re.sub(r"[_-]+", " ", target.name).strip().title(), "minecraft": paths.PINNED["default"]}
    Mod(id, values["name"], "0.1.0")  # refuses an id that Minecraft would refuse
    for source in sorted(paths.TEMPLATE.rglob("*")):
        if source.is_file() and "__pycache__" not in source.parts:
            text = source.read_text(encoding="utf-8")
            for key, value in values.items():
                text = text.replace("{{" + key + "}}", value)
            out = target / source.relative_to(paths.TEMPLATE)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
    events.emit(target, "new", "ok", id=id)
    return {"path": target, "id": id}, f"created {target}\nnext: cd {shlex.quote(str(args.name))} && mcfa look", True


def _issues(mod, args):
    from .check.checks import check
    issues = check(mod)
    errors = [i for i in issues if i.level == "error"]
    events.emit(args.root, "check", "error" if errors else "warn" if issues else "ok", issues=[i.to_dict() for i in issues])
    return issues, errors


def _check(args):
    from .check.checks import budget, verdict
    mod = open_project(args)
    issues, errors = _issues(mod, args)
    counts = {e.name: {"boxes": e.model.weight, "budget": budget(e.model)[0], "bones": len(e.model.bones),
                       "clips": list(e.model.clips), "texture": list(e.model.texture.shape[1::-1])} for e in mod.entities.values()}
    lines = brief.lines(issues, args.all) + [f"{n}: {c['boxes']}/{c['budget']} boxes, {c['bones']} bones, {len(c['clips'])} clips, "
                                    f"texture {c['texture'][0]}x{c['texture'][1]}" for n, c in counts.items()]
    lines += verdict(issues, "check", f" ({mod.detail.name.lower()})")
    return {"issues": [i.to_dict() for i in issues], "entities": counts}, "\n".join(lines), not errors


def pick_entity(mod, name: str | None):
    if name is None and len(mod.entities) == 1:
        return next(iter(mod.entities.values()))
    if name not in mod.entities:
        raise McfaError(f"entity {name!r}" if name else "entity", "not found" if name else "this project has more than one",
                        f"use one of: {', '.join(mod.entities) or 'none yet'}")
    return mod.entities[name]


def pick_clip(entity, name: str):
    if name not in entity.model.clips:
        raise McfaError(f"entity {entity.name!r}", f"clip {name!r} does not exist", f"use one of: {', '.join(entity.model.clips) or 'no clips yet'}")
    return entity.model.clips[name]


def _variant(e, name: "str | None"):
    """This creature with the looks of a variant."""
    if not name:
        return e
    one = next((v for v in e.variants if v.name == name), None)
    if one is None:
        raise McfaError(f"entity {e.name!r}", f"it has no variant {name!r}", f"use one of: {', '.join(v.name for v in e.variants) or 'none yet: variants=... of mod.entity makes them'}")
    from dataclasses import replace
    return replace(e, model=replace(one.model, clips=e.model.clips))


def _preview(args):
    from .preview.make import Shot, preview
    mod = open_project(args)
    shot = Shot(tuple(args.close), tuple(args.view) if args.view else None, args.plain, args.bones, tuple(args.look) if args.look else None, args.overlap,
                set(args.flag) or None, outline=args.outline, variant=args.variant or "")
    if args.times and not (args.clip or args.effect):
        raise McfaError("preview", "--times needs a clip or an effect", "add --clip <name> or --effect <name>")
    if args.trail:
        from .preview.make import trail_sheet
        if not args.clip:
            raise McfaError("preview", "--trail needs a clip", "add --clip <name>")
        e = _variant(pick_entity(mod, args.entity), args.variant)
        pick_clip(e, args.clip)
        written = [trail_sheet(e, args.clip, args.trail, args.root, shot)]
        events.emit(args.root, "preview", "ok", images=written)
        return {"images": written}, str(written[0]), True
    everything, items = not (args.entity or args.clip or args.effect or args.sound or shot.name), []
    if args.entity in mod.items or args.entity in mod.structures or args.entity in mod.statuses or args.entity in mod.menus or everything:
        from .preview.blocks import preview_blocks
        from .preview.items import preview_items
        from .preview.structures import preview_structure
        names = [args.entity] if args.entity else [*mod.items, *mod.structures]
        blocks, plain = [n for n in names if n in mod.blocks], [n for n in names if n in mod.items and n not in mod.blocks]
        items = [draw(mod, some, args.root) for draw, some in ((preview_items, plain), (preview_blocks, blocks)) if some] + [preview_structure(mod, n, args.root) for n in names if n in mod.structures]
        from .preview.menus import preview_menu
        items += [preview_menu(mod, n, args.root) for n in mod.menus if everything or n == args.entity]
        if some := [n for n in mod.statuses if everything or n == args.entity]:
            items.append(preview_items(mod, some, args.root, mod.statuses, "status"))
        if args.entity:
            events.emit(args.root, "preview", "ok", images=items)
            return {"images": items}, "\n".join(map(str, items)), True
    if args.effect and args.effect not in mod.effects:
        raise McfaError("preview", f"there is no effect {args.effect!r}", f"use one of: {', '.join(mod.effects) or 'none yet'}")
    if args.sound and args.sound not in mod.sounds and args.sound not in mod.pieces:
        raise McfaError("preview", f"there is no sound {args.sound!r}", f"use one of: {', '.join([*mod.sounds, *mod.pieces]) or 'none yet'}")
    written = items
    if args.sound or not (args.entity or args.clip or args.effect or shot.name):
        from .preview.sounds import preview_music, preview_sound
        written += [w for n, s in mod.heard().items() if args.sound in ("", None, n, n.removesuffix("_far")) for w in preview_sound(n, s, args.root, mod.cache("sounds"))]
        written += [w for n, m in mod.pieces.items() if args.sound in ("", None, n) for w in preview_music(m, args.root, mod.cache("sounds"))]
    if not (args.entity or args.clip or args.sound or shot.name):
        from .preview.make import preview_effect
        carried = {e for m in mod.entities.values() for e in [*(a.effect for a in m.attached), *(c[2] for clip in m.model.clips.values() for c in clip.effects)]}
        written += [w for n in ([args.effect] if args.effect else mod.effects) if (w := preview_effect(n, mod.effects[n], args.root, args.times, args.moving, n in carried or None))]
        from .preview.film import storyboard
        written += [w for n in ([args.effect] if args.effect else mod.effects) if (w := storyboard(mod, n, args.times))]
    for e in [] if args.effect or args.sound else [pick_entity(mod, args.entity)] if args.entity or args.clip or args.close or args.look or args.flag or args.variant else mod.entities.values():
        e = _variant(e, args.variant)
        if args.clip:
            pick_clip(e, args.clip)
        for bone in args.close:
            if bone not in {b.name for b in e.model.bones}:
                raise McfaError(f"entity {e.name!r}", f"it has no bone {bone!r}", f"use one of: {', '.join(b.name for b in e.model.bones)}")
        for flag in args.flag:
            if flag not in e.model.flags:
                raise McfaError(f"entity {e.name!r}", f"no bone shows or hides with a flag {flag!r}", f"use one of: {', '.join(e.model.flags) or 'none yet'}")
        if args.look and not e.look:
            raise McfaError(f"entity {e.name!r}", "it does not turn its head", "give look=[*neck, head] to mod.entity")
        written += preview(e, args.root, args.clip, args.times, shot=shot)
    events.emit(args.root, "preview", "ok", images=written)
    return {"images": written}, "\n".join(map(str, written)) or "nothing to draw: no parts go through each other", True


def _look(args):
    from .check.look import look, text
    mod = open_project(args)
    _known(mod, args.names)
    r = look(mod, args.root, args.names, args.all)
    ok = not any(i.level == "error" for i in r["issues"])
    plain = [i.to_dict() for i in r["issues"]]
    events.emit(args.root, "look", "ok" if ok else "error", images=[p for t in r["things"] for p in t["images"]], issues=plain, solved=r["solved"], fresh=r["fresh"])
    return {"things": [{**t, "issues": [i.to_dict() for i in t["issues"]]} for t in r["things"]], "same": r["same"], "issues": plain, "solved": r["solved"], "fresh": r["fresh"]}, "\n".join(text(r, args.root)), ok


def _logic(args):
    from .check import logic
    mod = open_project(args)
    if args.name and args.name not in mod.entities:
        raise McfaError("name", f"there is no entity {args.name!r}", f"use one of: {', '.join(mod.entities) or 'none yet'}")
    found = {n: logic.play(mod, mod.entities[n]) for n in ([args.name] if args.name else mod.entities)}
    return ({"entities": {n: {"known": f.known, "states": f.states, "ways": [{"what": what.strip(), "way": way} for what, way in f.ways],
                              "issues": [{"level": level, "cause": cause, "fix": fix, "never": never} for level, cause, fix, never in f.issues]} for n, f in found.items()}},
            "\n".join(line for n, f in found.items() for line in logic.text(mod, mod.entities[n], f)) or "this project has no entities", True)


def _known(mod, names) -> None:
    there = [*mod.entities, *mod.items, *mod.structures, *mod.effects, *mod.sounds]
    for name in names:
        if name not in there:
            raise McfaError("name", f"there is nothing called {name!r}", f"use one of: {', '.join(there) or 'none yet'}")


def _review(args):
    from .check import weak
    from .check.look import words
    from .check.review import lines, review
    from .preview.make import review_sheet
    mod = open_project(args)
    _known(mod, [args.name] if args.name else [])

    def asked(all_):
        return [n for n in all_ if args.name in (None, n)]
    entities = [{**review(mod.entities[n]), "sheet": review_sheet(mod.entities[n], args.root), "behavior": weak.behavior(mod, mod.entities[n]), "fight": weak.fight(mod, mod.entities[n])}
                for n in asked(mod.entities)]
    others = {kind: {n: words(mod, kind, n) for n in asked(all_) if args.name or n not in mod.inner | mod.inner_sounds}
              for kind, all_ in (("item", [n for n in mod.items if n not in mod.blocks]), ("block", mod.blocks), ("structure", mod.structures), ("effect", mod.effects), ("sound", mod.sounds))}
    events.emit(args.root, "review", "ok", images=[r["sheet"] for r in entities])
    out = [x for r in entities for x in (*lines(r), *(f"  {b}" for b in r["behavior"]), f"  open {r['sheet']}")]
    out += [x for kind, found in others.items() for n, said in found.items() for x in (f"{kind} {n}" + ("" if said else ": nothing to say"), *(f"  {line}" for line in said))]
    return {"entities": entities, "items": others["item"], "blocks": others["block"], "structures": others["structure"], "effects": others["effect"], "sounds": others["sound"]}, "\n".join(out) or "this project has nothing to look at", True


def _build(args):
    from .check.checks import verdict
    from .export.build import build
    mod = open_project(args)
    issues, errors = _issues(mod, args)
    if errors:
        return {"issues": [i.to_dict() for i in issues]}, "\n".join(brief.lines(issues) + ["build: stopped, fix the errors first"]), False
    from .project import load, versions
    wanted, lines = [mod.minecraft] if args.minecraft else versions(args.root), brief.lines(issues)
    for v in wanted[1:]:
        paths.use(v)                                   # refuses an unknown one before anything is written
    whole = mod.bundle and not args.no_bundle
    games = {v: build(mod if v == mod.minecraft else load(args.root, args.detail, v), whole=whole) for v in wanted}
    for v, out in games.items():
        lines += [f"Minecraft {v}", *([f"  Java players:  {out['client']}", f"  server:        {out['server']}"] if whole else [f"  players and servers: {out['client']}"])]
    out = games[mod.minecraft]
    lines.append(f"Bedrock pack:  {out['mcpack']} (version {'.'.join(map(str, out['pack_version']))}, also inside the {'server file' if whole else 'jar'})")
    lines.append("Everything is inside: only Fabric Loader has to be installed. The list is in included-mods.txt in each file" if whole
                 else "Fabric API must be installed too, and on a server for Bedrock players also the Geyser for that version of Minecraft")
    if issues:                                         # the last thing that somebody reads
        lines += verdict(issues, "build")
    result = {**out, "bundle": whole, "minecraft": {v: {"client": o["client"], "server": o["server"]} for v, o in games.items()}}
    events.emit(args.root, "build", "ok", **result)
    return {**result, "issues": [i.to_dict() for i in issues]}, "\n".join(lines), True


def _test(args):
    from .lab import lab, play, quick
    from .lab import record as recording
    from .project import load, versions
    if args.accept_eula:
        lab.accept_eula()
    everywhere = args.minecraft == "all"
    if everywhere:
        args.minecraft = None
    say = (lambda *a: print(*a, file=sys.stderr, flush=True)) if args.json else (lambda *a: print(*a, flush=True))
    mod = open_project(args)
    recording.KEEPS = not args.fresh
    args.names = play.meant(mod, args.names)
    if args.show:
        made = quick.show(mod, args.show, mod.root / ".mcfa" / "work" / f"{args.show}.mp4")
        text = made.pop("text")
        return made, f"{text}\n{made['film']}\n{made['sheet']}", made["ok"]
    if args.measure:
        r = quick.measure(mod, args.measure, args.minutes, args.players, args.armor, args.health, say, land=args.land, where=args.where, **({"at": args.at} if args.at else {}))
        events.emit(args.root, "test", "ok", measure=args.measure)
        return r, "what has a > deserves a look", True
    if not play.tests(mod):
        raise McfaError("test", "this project has no tests of its own", "write them in tests/*.py, see `mcfa docs testing`; `mcfa test --measure <creature>` needs none")
    if missing := [n for n in args.names if not play.chosen(mod, [n])]:
        raise McfaError("test", f"there is no test {missing[0]!r}", f"use one of: {', '.join(play.tests(mod))}")
    ok, results = True, []
    for v in versions(args.root) if everywhere else [mod.minecraft]:
        if everywhere:
            say(f"Minecraft {v}")
        checks = quick.run(mod if v == mod.minecraft else load(args.root, args.detail, v), args.names, say, max(1, args.times))
        ok, results = ok and checks.ok, [*results, *({**r, "minecraft": v} for r in checks.results)]
        text = checks.summary()
    if everywhere:
        quick.make_room()                              # the last one is an old version, which nobody asks for next
    events.emit(args.root, "test", "ok" if ok else "error", failed=[r["what"] for r in results if not r["ok"]])
    bad = sum(not r["ok"] for r in results)
    return {"checks": results}, text if not everywhere else f"FAILED: {bad} of {len(results)} checks" if bad else f"all passed ({len(results)} checks)", ok


def _link(args):
    from .check.checks import verdict
    from .export.link import class_name, example, game_of, link, target
    from .project import load, versions
    folder = args.folder.resolve()
    target(folder)
    game = args.minecraft or game_of(folder)           # that mod decides, whatever is in mcfa.toml
    args.minecraft = game
    mod = open_project(args)
    issues, errors = _issues(mod, args)
    if errors:
        return {"issues": [i.to_dict() for i in issues]}, "\n".join(brief.lines(issues) + ["link: stopped, fix the errors first"]), False
    games = {v: mod if v == mod.minecraft else load(args.root, args.detail, v) for v in ([game] if game else versions(args.root))}
    out = link(games, folder)
    events.emit(args.root, "link", "ok", **out)
    lines = [*brief.lines(issues), f"{mod.name} is in {out['folder']}, for Minecraft {', '.join(games)}",
             f"added to {out['build_file'].name}: {out['added']}" if out["added"] else f"{out['build_file'].name} reads it already",
             "in your Java, with `import mcforall.api.Mcfa;` and" + f" `import mcfa.{class_name(mod.id)};`:", *(f"  {x}" for x in example(mod).splitlines()),
             f"more in {out['about']}", *(verdict(issues, "link") if issues else [])]
    return {**out, "minecraft": list(games), "issues": [i.to_dict() for i in issues]}, "\n".join(lines), True


def _texture(args):
    from . import project
    from . import download
    from .model import recolor
    from .preview.blocks import preview_texture
    to = [None if c == "-" else c for c in args.colors]
    to = None if not to else to[0] if len(to) == 1 else to
    try:
        root = project.find_root(args.project.resolve())
    except McfaError:                                    # it is about the game, so it needs no project
        root = download.cache_dir()
    path, parts = preview_texture(args.block, to, root), recolor.parts(args.block)
    lines = [f"{args.block.removeprefix('minecraft:')}: " + ", ".join(f"{recolor.shown(at)} ({share:.0%})" for share, at in parts), f"mat.recolor({args.block!r}{'' if to is None else f', {to!r}'})", str(path)]
    return {"parts": [{"color": recolor.shown(at), "share": round(share, 3)} for share, at in parts], "picture": str(path)}, "\n".join(lines), True


def _versions(args):
    items = {v: {"java": x["java"], "bedrock": "geyser" in x, "default": v == paths.PINNED["default"], "also": paths.also(v)} for v, x in paths.PINNED["minecraft"].items()}
    lines = [f"{v:8} Java {x['java']}, " + ("Java and Bedrock players" if x["bedrock"] else "Java players only") + (" (default)" if x["default"] else "") + (f", also runs on {' and '.join(x['also'])}" if x["also"] else "")
             for v, x in items.items()]
    return {"versions": items}, "\n".join([*lines, 'choose with minecraft = "..." in mcfa.toml, or for one command with --minecraft']), True


def _names(args):
    from . import names
    version = paths.use(args.minecraft)
    found = {w: names.find(w, version) for w in args.words}
    lines = []
    for word, kinds in found.items():
        lines += [f"{names.WORDS[k.lstrip('#')]}{' tag' if k[0] == '#' else ''}: " + ", ".join((("#" if k[0] == "#" else "") + n) for n in some[:40]) + (f" and {len(some) - 40} more" if len(some) > 40 else "")
                  for k, some in kinds.items()] or [f"Minecraft {version} has nothing that looks like {word!r}"]
    return {"minecraft": version, "names": found}, "\n".join(lines), any(found.values())


def _list(args):
    from .describe import about, catalog, meant, overview, subject
    items = catalog()
    if args.subjects:
        whole = "_".join(args.subjects)                # "boss bar" is one thing
        items = {k: v for word in ([whole] if len(args.subjects) > 1 and meant(whole) else args.subjects) for k, v in subject(word, items).items()}
    elif not args.all and not args.json:
        return {}, "\n".join([*overview(items), "what they do: `mcfa list <subject or word> ...`; one of them in full: `mcfa describe <name>`; a subject with examples: `mcfa docs`"]), True
    items = {k: about(k, v) for k, v in items.items()}
    return {"items": items}, "\n".join(f"{k} - {v}" for k, v in items.items()), True


def _describe(args):
    from .describe import describe, described
    text = ("\n\n" + "-" * 60 + "\n\n").join(describe(n) for n in args.names)
    return {"names": {k: v for n in args.names for k, v in described(n).items()}} if args.json else {}, text, True


def _docs(args):
    from .describe import LONG, about_word, contents, missing, near, page, pages, parts
    titles = pages()
    if not args.pages:
        found = {k: {"title": v, "parts": [t for t in parts(k) if t != v]} for k, v in titles.items()}
        return {"pages": found}, "\n".join([*(f"{k:10} {v['title']}: {'; '.join(v['parts'])}".rstrip(": ") for k, v in found.items()),
                                            "read one with `mcfa docs <page>`, a part with `mcfa docs <page> <word>`, and `mcfa docs <word>` looks in all of them"]), True
    words, last, given, lines = [w.removesuffix(".md") for w in args.pages], None, [], []
    named = [w.lower() in titles for w in words]
    for i, word in enumerate(words):
        if named[i]:
            last = word.lower()
            if i + 1 < len(words) and not named[i + 1]:
                continue                                                          # only the parts that are asked for
            text = page(last)
            if len(text) > LONG and not args.all:
                first = next(iter(parts(last).items()))
                given.append({"page": last, "title": first[0], "text": first[1]})
                lines += [first[1], "", f"the parts of this page; read one with `mcfa docs {last} <word>`, everything with `mcfa docs {last} --all`:", *contents(last), ""]
            else:
                given.append({"page": last, "title": titles[last], "text": text})
                lines += [text]
            continue
        found = (about_word(word, last) if last else []) or about_word(word)
        if not found or not last and near(word, titles, 1) and word.lower() not in parts(found[0][0])[found[0][1]].lower():
            if near(word, titles, 1) and not last:
                page(word)                                                        # says which one was meant
            raise McfaError(f"docs {word!r}", missing(word) or f"nothing in {f'the page {last!r}' if last else 'the pages'} is about that",
                            f"the parts of {last!r} are: {'; '.join(parts(last))}" if last else "`mcfa docs` shows all pages and their parts, and `mcfa list <word>` searches the functions")
        (name, title), others = found[0], found[1:6]
        given.append({"page": name, "title": title, "text": parts(name)[title], "also": [{"page": p, "title": t} for p, t in others]})
        lines += [parts(name)[title], "", f"this is a part of `{name}`. More about {word!r}: " + ("; ".join(f"{p}: {t}" for p, t in others) or "nothing"),
                  f"the other parts of `{name}`: {'; '.join(t for t in parts(name) if t != title)}", ""]
    return {"parts": given}, "\n".join(lines).rstrip("\n"), True


if __name__ == "__main__":
    sys.exit(main())
