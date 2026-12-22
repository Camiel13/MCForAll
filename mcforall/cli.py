"""The `mcfa` command."""
import argparse
import json
import re
import sys
from pathlib import Path

from . import events, paths
from .errors import McfaError


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result, text, ok = args.run(args)
    except McfaError as e:
        if getattr(args, "root", None):
            events.emit(args.root, args.command, "error", **e.to_dict())
        print(json.dumps({"ok": False, "error": e.to_dict()}) if args.json else f"error: {e}", file=sys.stdout if args.json else sys.stderr)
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
    add("check", _check, "find mistakes in the project", project)
    s = add("preview", _preview, "draw models, clips, items, effects and sounds as PNG, without Minecraft", project)
    s.add_argument("entity", nargs="?", help="or the name of an item")
    s.add_argument("--clip")
    s.add_argument("--effect", help="draw an effect, by day and by night")
    s.add_argument("--moving", type=float, default=0.0, metavar="SPEED", help="with --effect: it goes along at so many blocks per second, to see what it leaves behind")
    s.add_argument("--sound", help="draw a sound: how loud it is over time and which tones it has; also writes a file to listen to")
    s.add_argument("--times", type=float, nargs="+", help="seconds in the clip or effect (needs --clip or --effect)")
    s.add_argument("--close", metavar="BONE", action="append", default=[], help="only this bone and everything below it; may be given more than once")
    s.add_argument("--view", type=float, nargs=2, metavar=("YAW", "PITCH"), help="one direction instead of every side: 180 0 looks at its front, 90 0 at its left side, 0 40 at its back from above")
    s.add_argument("--plain", action="store_true", help="in grey, so that only shape and light are left")
    s.add_argument("--bones", action="store_true", help="with the pivots and names of the bones on top")
    s.add_argument("--look", type=float, nargs=2, metavar=("YAW", "PITCH"), help="with the head turned: degrees to its right and down (needs look=... in mod.entity)")
    s.add_argument("--flag", action="append", default=[], help="with this flag on, such as 'angry'; may be given more than once")
    s.add_argument("--overlap", action="store_true", help="red where parts go through each other: the worst moment of every pair, or with --clip that clip")
    s.add_argument("--trail", metavar="BONE", action="append", default=[],
                   help="with --clip: the path of this bone or locator through the clip, in one picture; may be given more than once")
    add("review", _review, "what deserves a look: a sheet with the shape and every part up close, and numbers about it", project).add_argument("entity", nargs="?")
    add("build", _build, "write the client jar, the server jar and the Bedrock pack to dist/, for every version of the game in mcfa.toml", project).add_argument(
        "--no-bundle", action="store_true", help="leave Fabric API, Geyser and other mods out, for who installs those separately")
    add("link", _link, "put this project inside another mod, one with Java of its own that only wants some effects, creatures or items from here", project).add_argument(
        "folder", type=Path, help="the folder of that mod, with its build.gradle")
    add("versions", _versions, "show the versions of Minecraft that mods can be made for", common)
    add("list", _list, "show the API", common)
    add("describe", _describe, "explain parts of the API", common).add_argument("names", nargs="+", metavar="name")
    add("docs", _docs, "show the pages that explain a subject with examples, or read them", common).add_argument("pages", nargs="*", metavar="page")
    from .lab.commands import add_parser
    add_parser(sub, project)
    return p


def open_project(args):
    """Load the project of a command and remember its root for the event log."""
    from . import project
    args.root = project.find_root(args.project.resolve())
    events.emit(args.root, args.command, "start")
    return project.load(args.root, args.detail, args.minecraft)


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
    return {"path": target, "id": id}, f"created {target}\nnext: cd {args.name} && mcfa preview && mcfa build", True


def _issues(mod, args):
    from .check.checks import check
    issues = check(mod)
    errors = [i for i in issues if i.level == "error"]
    events.emit(args.root, "check", "error" if errors else "warn" if issues else "ok", issues=[i.to_dict() for i in issues])
    return issues, errors


def _issue_lines(issues):
    return [f"{i.level}: {i.where}: {i.cause}\n  fix: {i.fix}" for i in issues]


def _check(args):
    from .check.checks import budget
    mod = open_project(args)
    issues, errors = _issues(mod, args)
    counts = {e.name: {"boxes": e.model.cube_count, "budget": budget(e.model)[0], "bones": len(e.model.bones),
                       "clips": list(e.model.clips), "texture": list(e.model.texture.shape[1::-1])} for e in mod.entities.values()}
    lines = _issue_lines(issues) + [f"{n}: {c['boxes']}/{c['budget']} boxes, {c['bones']} bones, {len(c['clips'])} clips, "
                                    f"texture {c['texture'][0]}x{c['texture'][1]}" for n, c in counts.items()]
    lines.append(f"check: {len(errors)} errors, {len(issues) - len(errors)} warnings ({mod.detail.name.lower()})")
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


def _preview(args):
    from .preview.make import Shot, preview
    mod = open_project(args)
    shot = Shot(tuple(args.close), tuple(args.view) if args.view else None, args.plain, args.bones, tuple(args.look) if args.look else None, args.overlap,
                set(args.flag) or None)
    if args.times and not (args.clip or args.effect):
        raise McfaError("preview", "--times needs a clip or an effect", "add --clip <name> or --effect <name>")
    if args.trail:
        from .preview.make import trail_sheet
        if not args.clip:
            raise McfaError("preview", "--trail needs a clip", "add --clip <name>")
        e = pick_entity(mod, args.entity)
        pick_clip(e, args.clip)
        written = [trail_sheet(e, args.clip, args.trail, args.root, shot)]
        events.emit(args.root, "preview", "ok", images=written)
        return {"images": written}, str(written[0]), True
    if args.entity in mod.items or mod.items and not (args.entity or args.clip or args.effect or args.sound or shot.name):
        from .preview.items import preview_items
        items = [preview_items(mod, [args.entity] if args.entity else list(mod.items), args.root)]
        if args.entity:
            events.emit(args.root, "preview", "ok", images=items)
            return {"images": items}, str(items[0]), True
    else:
        items = []
    if args.effect and args.effect not in mod.effects:
        raise McfaError("preview", f"there is no effect {args.effect!r}", f"use one of: {', '.join(mod.effects) or 'none yet'}")
    if args.sound and args.sound not in mod.sounds:
        raise McfaError("preview", f"there is no sound {args.sound!r}", f"use one of: {', '.join(mod.sounds) or 'none yet'}")
    written = items
    if args.sound or not (args.entity or args.clip or args.effect or shot.name):
        from .preview.sounds import preview_sound
        written += [w for n, s in mod.heard().items() if args.sound in ("", None, n, n.removesuffix("_far")) for w in preview_sound(n, s, args.root, mod.cache("sounds"))]
    if not (args.entity or args.clip or args.sound or shot.name):
        from .preview.make import preview_effect
        carried = {e for m in mod.entities.values() for e in [*(a.effect for a in m.attached), *(c[2] for clip in m.model.clips.values() for c in clip.effects)]}
        written += [w for n in ([args.effect] if args.effect else mod.effects) if (w := preview_effect(n, mod.effects[n], args.root, args.times, args.moving, n in carried or None))]
    for e in [] if args.effect or args.sound else [pick_entity(mod, args.entity)] if args.entity or args.clip or args.close or args.look or args.flag else mod.entities.values():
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


def _review(args):
    from .check.review import lines, review
    from .preview.make import review_sheet
    mod = open_project(args)
    found = []
    for e in [pick_entity(mod, args.entity)] if args.entity else mod.entities.values():
        found.append({**review(e), "sheet": review_sheet(e, args.root)})
    events.emit(args.root, "review", "ok", images=[r["sheet"] for r in found])
    return {"entities": found}, "\n".join(x for r in found for x in (*lines(r), f"  open {r['sheet']}")) or "this project has no entities", True


def _build(args):
    from .export.build import build
    mod = open_project(args)
    issues, errors = _issues(mod, args)
    if errors:
        return {"issues": [i.to_dict() for i in issues]}, "\n".join(_issue_lines(issues) + ["build: stopped, fix the errors first"]), False
    from .project import load, versions
    wanted, lines = [mod.minecraft] if args.minecraft else versions(args.root), _issue_lines(issues)
    for v in wanted[1:]:
        paths.use(v)                                   # refuses an unknown one before anything is written
    whole = mod.bundle and not args.no_bundle
    games = {v: build(mod if v == mod.minecraft else load(args.root, args.detail, v), whole=whole) for v in wanted}
    for v, out in games.items():
        lines += [f"Minecraft {v}", f"  Java players:  {out['client']}", f"  server:        {out['server']}"]
    out = games[mod.minecraft]
    lines.append(f"Bedrock pack:  {out['mcpack']} (version {'.'.join(map(str, out['pack_version']))}, also inside the server file)")
    lines.append("Everything is inside: only Fabric Loader has to be installed. The list is in included-mods.txt in each file" if whole
                 else "Fabric API must be installed too, and on a server for Bedrock players also Geyser")
    result = {**out, "bundle": whole, "minecraft": {v: {"client": o["client"], "server": o["server"]} for v, o in games.items()}}
    events.emit(args.root, "build", "ok", **result)
    return {**result, "issues": [i.to_dict() for i in issues]}, "\n".join(lines), True


def _link(args):
    from .export.link import class_name, example, game_of, link, target
    from .project import load, versions
    folder = args.folder.resolve()
    target(folder)
    game = args.minecraft or game_of(folder)           # that mod decides, whatever is in mcfa.toml
    args.minecraft = game
    mod = open_project(args)
    issues, errors = _issues(mod, args)
    if errors:
        return {"issues": [i.to_dict() for i in issues]}, "\n".join(_issue_lines(issues) + ["link: stopped, fix the errors first"]), False
    games = {v: mod if v == mod.minecraft else load(args.root, args.detail, v) for v in ([game] if game else versions(args.root))}
    out = link(games, folder)
    events.emit(args.root, "link", "ok", **out)
    lines = [*_issue_lines(issues), f"{mod.name} is in {out['folder']}, for Minecraft {', '.join(games)}",
             f"added to {out['build_file'].name}: {out['added']}" if out["added"] else f"{out['build_file'].name} reads it already",
             "in your Java, with `import mcforall.api.Mcfa;` and" + f" `import mcfa.{class_name(mod.id)};`:", *(f"  {x}" for x in example(mod).splitlines()),
             f"more in {out['about']}"]
    return {**out, "minecraft": list(games), "issues": [i.to_dict() for i in issues]}, "\n".join(lines), True


def _versions(args):
    items = {v: {"java": x["java"], "bedrock": "geyser" in x, "default": v == paths.PINNED["default"]} for v, x in paths.PINNED["minecraft"].items()}
    lines = [f"{v:8} Java {x['java']}, " + ("Java and Bedrock players" if x["bedrock"] else "Java players only") + (" (default)" if x["default"] else "")
             for v, x in items.items()]
    return {"versions": items}, "\n".join([*lines, 'choose with minecraft = "..." in mcfa.toml, or for one command with --minecraft']), True


def _list(args):
    from .describe import catalog, summary
    items = {k: summary(v) for k, v in catalog().items()}
    return {"items": items}, "\n".join(f"{k} - {v}" for k, v in items.items()), True


def _describe(args):
    from .describe import describe
    text = ("\n\n" + "-" * 60 + "\n\n").join(describe(n) for n in args.names)
    return {"text": text}, text, True


def _docs(args):
    from .describe import page, pages
    if not args.pages:
        found = pages()
        return {"pages": found}, "\n".join([*(f"{k:10} {v}" for k, v in found.items()), "read one with `mcfa docs <page>`"]), True
    text = "\n\n".join(page(n) for n in args.pages)
    return {"text": text}, text, True


if __name__ == "__main__":
    sys.exit(main())
