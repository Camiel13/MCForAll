"""`mcfa lab ...`"""
import contextlib
import json
import math
import multiprocessing
import os
import time
from pathlib import Path

from .. import events, paths
from ..errors import McfaError, Mistakes


def add_parser(sub, project) -> None:
    p = sub.add_parser("lab", help="test in the real game: server, Geyser and a hidden client")
    actions = p.add_subparsers(dest="action", required=True, metavar="action")

    def add(name, run, help):
        s = actions.add_parser(name, help=help, description=help, parents=[project])
        s.set_defaults(run=lambda args: _with_note(run(args), args) if name in SHOWS else run(args))
        return s

    s = add("start", _start, "build the project and start the server and the client")
    s.add_argument("--also", type=Path, nargs="+", action="extend", default=[], metavar="PROJECT", help="other projects to load with it")
    s.add_argument("--only", choices=["server", "client"])
    s.add_argument("--with", dest="others", type=Path, nargs="+", action="extend", default=[], metavar="FILE", help="jars of other mods, to see whether they go together, and a shader pack (.zip) for Iris")
    s.add_argument("--world", choices=["flat", "hall"], default="flat", help="flat: endless grass, for trials (default). hall: nothing but a corridor with platforms, to show things: see `lab stand`")
    s.add_argument("--fresh", action="store_true", help="begin with a new world")
    s.add_argument("--accept-eula", action="store_true", help="you accept the Minecraft EULA (needed once)")
    s.add_argument("--bedrock", action="store_true", help="with Geyser, so that Bedrock players can join; takes more memory")
    s.add_argument("--shipped", action="store_true", help="run the files of `mcfa build` on their own, with the other mods inside, as people will use them")
    s.add_argument("--audio", action="store_true", help="let the client make sound for `lab film`, on an output that nobody hears; without it the client is silent")
    s.add_argument("--phone-host", metavar="ADDRESS", help="address of this computer on your network, to join with a phone; also does --bedrock")
    s.add_argument("--raknet", action="store_true", help="also accept older Bedrock connections without login check, for `lab bot`; also does --bedrock")
    s = add("restart", _restart, "build again and start what was running again, with the same projects and options; the world stays")
    s.add_argument("--world", choices=["flat", "hall"], help="go to the other world; this one stays as it is")
    s = add("reload", _reload, "bring what is running up to date with the project in a second or two, without starting anything again; says what needs a restart")
    s.add_argument("--watch", action="store_true", help="go on, and do it again after every change of a file, until Ctrl+C")
    s = add("stand", _stand, "a platform in the hall with a name, to put things on without coordinates; without a name: what stands there")
    s.add_argument("name", nargs="?", help="a new one is made at the first free place; one that is there is used again")
    s.add_argument("--room", type=int, help="blocks from the middle to every side, 2 to 32 (default: what fits --of, or 5)")
    s.add_argument("--height", type=float, help="how high the things on it are, for the photo (default: what fits --of, or 4)")
    s.add_argument("--of", nargs="+", action="extend", default=[], metavar="ENTITY", help="put these entities of the project on it in a row, standing still, with the name of the stand as tag")
    s.add_argument("--do", nargs="+", action="extend", default=[], metavar="COMMAND", help='console commands as seen from the middle of the stand, such as "setblock ~2 ~ ~ stone"')
    s.add_argument("--clear", action="store_true", help="first take away everything on it")
    s.add_argument("--remove", action="store_true", help="take the stand away")
    s = add("showcase", _showcase, "a world to walk through, with signs to click for everything in a mod; starts the server when it is off")
    s.add_argument("--also", type=Path, nargs="+", action="extend", default=[], metavar="PROJECT", help="other projects to show with it")
    s.add_argument("--op", nargs="+", action="extend", default=[], metavar="PLAYER", help="players who become operator; who is not on the running server yet has to join first")
    s.add_argument("--world", choices=["flat", "hall"], help="where it starts the server: the hall (default), or on grass")
    s.add_argument("--install", type=Path, metavar="FOLDER", help="also copy the client jars to this mods folder")
    s.add_argument("--try", dest="try_all", action="store_true", help="first run what is behind every sign, and report what fails")
    s = add("world", _world, "put the mod and a world to play in into somebody's own game: they start it and begin")
    s.add_argument("folder", type=Path, help="the folder of that game, with `mods` and `saves` in it")
    s.add_argument("--name", help="of the world (default: the name of the mod). One that is there already stays as it is, and only gets the new files of the mod")
    s.add_argument("--land", choices=["flat", "normal"], default="flat", help="flat: open grass with 64 blocks of ground (default). normal: the world of the game, with its structures")
    s.add_argument("--seed", default="", help="for --land normal")
    s.add_argument("--mode", choices=["survival", "creative", "adventure"], default="survival", help="how a player begins (survival). Commands are on")
    s.add_argument("--also", type=Path, nargs="+", action="extend", default=[], metavar="PROJECT", help="other projects to put with it")
    s = add("test", _test, "try everything in the mod in the running lab: sizes, clips, flags, physics, flying, dying, effects, fog")
    s.add_argument("entities", nargs="*", help="only these entities, items, blocks and structures, `rules`, or these tests from tests/*.py of the project")
    s.add_argument("--eyes", action="store_true", help="only what takes a client, one of every kind: the screen, fog, light, music, and the real mouse and keys. Without a client the rest is tried, and faster")
    s.add_argument("--own", action="store_true", help="only the tests that the project brings itself, in tests/*.py")
    s.add_argument("--also", type=Path, nargs="+", action="extend", default=[], metavar="PROJECT", help="other projects that the lab was started with")
    s.add_argument("--speed", type=float, default=2, help="how many times as fast as usual the game runs meanwhile (2); 1 on a slow computer, or when a check only fails now and then")
    s = add("stress", _stress, "keys, commands, blows and logging out at random, at a creature that can be ridden")
    s.add_argument("entity", nargs="?")
    s.add_argument("--seconds", type=float, default=60)
    s.add_argument("--seed", type=int, default=1, help="the same seed gives the same steps")
    s.add_argument("--also", type=Path, nargs="+", action="extend", default=[], metavar="PROJECT", help="other projects that the lab was started with")
    s = add("bot", _bot, "join as a Bedrock player without a screen and check what arrives; needs Node.js and `lab start --raknet`")
    s.add_argument("--also", type=Path, nargs="+", action="extend", default=[], metavar="PROJECT", help="other projects that the lab was started with")
    add("stop", _stop, "stop everything the lab started").add_argument("--discard", action="store_true", help="without saving the world, which is quicker: the next start makes a new one")
    add("status", _status, "what runs, and how much memory is free")
    add("cmd", _cmd, "run console commands, each in quotes").add_argument("commands", nargs="+")
    s = add("press", _press, "hold a key in the client, such as w, space, shift or ctrl")
    s.add_argument("key")
    s.add_argument("--seconds", type=float, default=0.2)
    add("click", _click, "click in the client: left hits, right uses").add_argument("button", choices=["left", "right"])
    s = add("shot", _shot, "photo of the client's screen, or with --of a portrait of one entity")
    s.add_argument("name")
    s.add_argument("--of", metavar="ENTITY", help="put this one at 0, 0 (which clears the entities there) and aim the camera at it")
    s.add_argument("--clip", help="with --of: freeze this clip")
    s.add_argument("--times", type=float, nargs="+", default=[0.0], help="with --clip: at these seconds, side by side")
    s.add_argument("--from", dest="angle", type=float, nargs=2, metavar=("YAW", "PITCH"), help="with --of or --stand: where the camera looks")
    s.add_argument("--stand", metavar="NAME", help="put the viewer where it sees all of this stand in the hall")
    s.add_argument("--at", type=float, nargs=5, metavar=("X", "Y", "Z", "YAW", "PITCH"), help="first put the viewer here")
    s = add("film", _film, "film of the client's screen, with a contact sheet")
    s.add_argument("name")
    s.add_argument("--seconds", type=float, default=5)
    s.add_argument("--at", type=float, nargs=5, metavar=("X", "Y", "Z", "YAW", "PITCH"), help="first put the viewer here")
    s.add_argument("--stand", metavar="NAME", help="film this stand in the hall; the commands of --do are then seen from its middle")
    s.add_argument("--from", dest="angle", type=float, nargs=2, metavar=("YAW", "PITCH"), help="with --stand: where the camera looks")
    s.add_argument("--do", nargs="+", action="extend", default=[], metavar="SECOND:COMMAND", help='console commands at their time, such as "1.5:mcfa play @e fly"')
    s.add_argument("--slow", type=float, default=1, help="run the game this much slower and speed the film up again: smooth on a slow computer")
    s.add_argument("--pictures", type=int, default=12, help="how many pictures the contact sheet has")
    audio_group = s.add_mutually_exclusive_group()
    audio_group.add_argument("--audio", action="store_true", help="require sound capture from the lab's virtual audio sink")
    audio_group.add_argument("--no-audio", action="store_true", help="record video only, without audio")
    s = add("behave", _behave, "let a creature live or fight, and say in numbers what a player would notice: standing about, getting stuck, jerky turns, the same attack again")
    s.add_argument("entity", nargs="?", help="its name")
    s.add_argument("--land", choices=["flat", "rough", "narrow", "water", "lava", "both"], help="the ground: grass, hills with cliffs, trees and rocks, a hall with towers and walls close together, or a basin of water or lava (default: both flat and rough, or what it swims in when it cannot walk)")
    s.add_argument("--seconds", type=float, default=60, help="how long it lives there, in seconds of the game (default: 60)")
    s.add_argument("--seed", type=int, default=1, help="another number is another land, and a player who does something else")
    s.add_argument("--calm", action="store_true", help="without an enemy: how it wanders")
    s.add_argument("--armed", action="store_true", help="the player hits back when it is near, a twentieth of its health at a time, and never kills it")
    s.add_argument("--count", type=int, default=1, help="so many at the same time; the numbers are of the first")
    s.add_argument("--players", type=int, default=1, help="so many players to fight, from 1 to 16: what each of them gets is in the numbers")
    s.add_argument("--speed", type=float, default=8, help="how many times as fast the game runs meanwhile (default: 8)")
    s.add_argument("--film", action="store_true", help="also film it from behind, at the usual speed; needs the client")
    s = add("train", _train, "let the numbers of a mind get better by trying: it fights again and again and keeps what works")
    s.add_argument("entity", help="its name")
    s.add_argument("numbers", nargs="*", help="what may change and between what, such as patience=0.5..3 keep=3..9: names that its mind remembers")
    s.add_argument("--goal", default="hits", help="what is better: a number of `mcfa lab behave`, such as hits, -away for as little as possible, or hits=10 for as near as possible to 10; more with commas (default: hits)")
    s.add_argument("--tries", type=int, default=20, help="how many other numbers it tries; each takes some 10 seconds (default: 20)")
    s.add_argument("--seconds", type=float, default=30, help="how long a fight lasts, in seconds of the game (default: 30)")
    s.add_argument("--armed", action="store_true", help="the player hits back")
    s.add_argument("--speed", type=float, default=16, help="how many times as fast the game runs meanwhile (default: 16)")
    s = add("bench", _bench, "measure server tick time (mspt) with N spawned entities")
    s.add_argument("entity", nargs="?", help="its name, or its full id such as my_mod:wolf")
    s.add_argument("--count", type=int, default=5, help="number of entities to spawn (default: 5)")
    s.add_argument("--seconds", type=float, default=10.0, help="sampling window per measurement (default: 10)")
    s.add_argument("--fly", type=int, default=0, help="command this many spawned entities to fly up")
    s.add_argument("--spread", type=float, default=6.0, help="spacing between spawned entities in blocks (default: 6)")
    s.add_argument("--budget", type=float, default=50.0, help="mspt budget threshold (default: 50)")
    s.add_argument("--keep", action="store_true", help="keep spawned entities after benchmarking")
    s.add_argument("--no-pigs", dest="pigs", action="store_false", help="do not compare them with as many pigs of the game, which takes half of the time")
    s.add_argument("--out", type=Path, help="optional path to write JSON benchmark output")
    bp = actions.add_parser("bedrock", help="optional local Bedrock client via bedrock-on-linux (isolated profile)")
    bactions = bp.add_subparsers(dest="bedrock_action", required=True, metavar="action")
    bs = bactions.add_parser("start", help="start an isolated Bedrock client profile", parents=[project])
    bs.add_argument("--profile", default="mcfa-lab", help="isolated profile name (default: mcfa-lab; never 'default')")
    bs.add_argument("--visible", action="store_true", help="show the game window instead of hiding it")
    bs.add_argument("--pack", type=Path, help="optional .mcpack/.mcaddon file to import before starting")
    bs.set_defaults(run=_bedrock_start)
    for bname, brun, bhelp in (
        ("stop", _bedrock_stop, "stop the lab's Bedrock client instance"),
        ("status", _bedrock_status, "show status of the lab's Bedrock client"),
    ):
        bs = bactions.add_parser(bname, help=bhelp, parents=[project])
        bs.set_defaults(run=brun)
    s = add("log", _log, "last lines of a log")
    s.add_argument("which", nargs="?", choices=["server", "client"], default="server")
    s.add_argument("-n", type=int, default=30)
    s.add_argument("--errors", action="store_true", help="only errors")
    add("view", _view, "what the Java client knows about the entities around it")
    s = add("compare", _compare, "preview and game side by side, from the same camera (clears the entities around 0, 0)")
    s.add_argument("entity", nargs="?")
    s.add_argument("--clip")
    s.add_argument("--times", type=float, nargs="+", default=[0.0])
    s.add_argument("--from", dest="angle", type=float, nargs=2, default=(145, 18), metavar=("YAW", "PITCH"))
    s.add_argument("--out", type=Path)


def _checked(args) -> list:
    """The project and those of --also. Refuses them when there is a mistake in one."""
    from ..check.checks import check
    from ..cli import open_project
    from ..project import find_root, load
    mods = [open_project(args), *(load(find_root(p.resolve()), args.detail, paths.VERSIONS["minecraft"]) for p in args.also)]
    for errors in side_by_side(lambda mod: [(i.where, i.cause, i.fix) for i in check(mod) if i.level == "error"], mods):
        if errors:
            raise Mistakes([McfaError(*e) for e in errors])
    return mods


def side_by_side(do, things: list, each: int = 250) -> list:
    """What do gives for each of these, worked out by several processes when there are many. each: MB that one of them may need."""
    from . import lab
    many = min(4, (os.cpu_count() or 2) // 2, len(things) // 2, lab.free_memory() // each)
    if many < 2 or "fork" not in multiprocessing.get_all_start_methods():
        return [do(x) for x in things]
    global _doing
    _doing = do, things                                # the others are copies of this process, and have them too
    try:
        with multiprocessing.get_context("fork").Pool(many) as pool:
            out = pool.map(_one, range(len(things)), chunksize=1)
    finally:
        _doing = None
    for wrong, _ in out:
        if wrong:
            raise McfaError(*wrong)
    return [x for _, x in out]


_doing = None


def _one(i: int) -> tuple:
    do, things = _doing
    try:
        return None, do(things[i])
    except McfaError as e:                                 # which cannot travel between processes itself
        return (e.where, e.cause, e.fix), None


def _build(args) -> tuple[list, list]:
    """The project and those of --also, checked and built."""
    from ..export.build import DIST, LAB, build
    args.began = time.time()
    mods, shipped = _checked(args), getattr(args, "shipped", False)
    return mods, side_by_side(lambda mod: build(mod, DIST if shipped else LAB, whole=shipped), mods)


def _to_give(mods) -> list[Path]:
    """The client files for a game that is not of the lab, with everything inside that they need."""
    from ..export.build import DIST, build
    return [build(mod, DIST, whole=True)["client"] for mod in mods]


def _files(mod) -> dict:
    """The files that the lab runs."""
    from ..export.build import DIST, LAB, files
    from . import lab
    shipped = bool((lab.remembered() or {}).get("shipped"))
    return files(mod, DIST if shipped else LAB, whole=shipped)


def _remember(args, world: str) -> None:
    from . import lab
    more = {"built": getattr(args, "began", 0)} | {k: getattr(args, k, False) for k in ("bedrock", "raknet", "audio", "shipped")}
    lab.remember({"project": str(args.root), "detail": args.detail, "minecraft": args.minecraft, "also": [str(p.resolve()) for p in args.also], **more, "world": world,
                  "phone_host": getattr(args, "phone_host", None), "others": [str(p.resolve()) for p in getattr(args, "others", [])]})


def _stand(args):
    from ..cli import open_project, pick_entity
    from ..model import ir
    from . import hall, lab
    there = hall.stands()
    if not args.name:
        if args.of or args.do or args.clear or args.remove or args.room or args.height:
            raise McfaError("lab stand", "it has no name", "write for example `mcfa lab stand wolves --of wolf`")
        lines = [f"{s.name}: middle {' '.join(f'{k:g}' for k in s.middle)}, room {s.room}, height {s.height:g}" for s in there]
        return {"stands": [_about(s) for s in there]}, "\n".join(lines) or "the hall is empty: make a stand with `mcfa lab stand <name>`", True
    if args.remove:
        s = hall.find(args.name)
        hall.remove(s)
        return {"removed": s.name}, f"{s.name} is gone", True
    mod, shown = None, []
    if args.of:
        mod = open_project(args)
        shown: list[ir.Entity] = [pick_entity(mod, n) for n in args.of]
    wide = [max(1.0, e.width) * 1.5 for e in shown]
    room = args.room or (min(hall.LARGEST, max(3, math.ceil(sum(wide) / 2 + 0.5))) if shown else 5)
    height = args.height or max([2.0 if shown else 4.0, *(e.height for e in shown)])
    old = next((s for s in there if s.name.lower().replace(" ", "_") == args.name.lower().replace(" ", "_")), None)
    if old and ((args.room and args.room != old.room) or (args.height and args.height != old.height)):
        raise McfaError("lab stand", f"{old.name} is there already, with room {old.room} and height {old.height:g}", f"use another name, or first `mcfa lab stand {args.name} --remove`")
    if old and args.clear:
        hall.clear(old)
    s = old or hall.add(args.name, room, height)
    tag, at, commands = args.name.lower(), -sum(wide) / 2, []
    for e, w in zip(shown, wide):
        still = "" if e.scenery or any(b.type == "mcforall:body" for b in e.behavior) else "NoAI:1b,"
        commands.append(f'summon {mod.id}:{e.name} ~ ~ ~{at + w / 2:.2f} {{Tags:["{tag}"],{still}Rotation:[{s.yaw}f,0f]}}')
        at += w
    answers = lab.command(*(s.run(c) for c in [*commands, *args.do])) if commands or args.do else []
    wrong = hall.refused(answers) or [a for a in answers if a.startswith(hall.MISSING)]
    lines = [f"{s.name}: middle {' '.join(f'{k:g}' for k in s.middle)}, room {s.room}, height {s.height:g}; what looks at the corridor has Rotation:[{s.yaw}f,0f]",
             *(a for a in answers if a), *([] if wrong else [f"see it with `mcfa lab shot {args.name} --stand {args.name}`"])]
    return {**_about(s), "answers": answers}, "\n".join(lines), not wrong


def _about(s) -> dict:
    return {"name": s.name, "middle": s.middle, "room": s.room, "height": s.height, "yaw": s.yaw, "camera": s.camera()}


def _to_stand(args):
    """Put the viewer before the stand of --stand, if there is one."""
    from . import hall, lab
    if not args.stand:
        return None
    if args.at or getattr(args, "of", None):
        raise McfaError(f"lab {args.action}", "--stand goes without --at and --of", "choose one of them")
    s = hall.find(args.stand)
    lab.place_viewer(*s.camera(*(args.angle or ())))
    return s


def _showcase(args):
    from . import hall, lab, showcase
    mods, built = _build(args)
    lines, missing, started = [], [], not lab.alive(lab.SERVER)
    if not started:
        there = lab.status()["mods"]
        missing = [b["server"].name for b in built if b["server"].name not in there]
        if missing:
            raise McfaError("showcase", f"the server runs without {', '.join(missing)}", "run `mcfa lab stop` first, and then this again")
        if args.world and args.world != lab.world():
            raise McfaError("showcase", f"the server runs with the world {lab.world()!r}", f"run `mcfa lab restart --world {args.world}` first, or leave out --world")
        lines += _brought_up(args, mods)[1]
        if lab.world() == lab.HALL and (lost := [s.name for s in hall.stands() if s.name not in showcase.plan(mods, True).stands]):
            lines.append(f"taken away, because the showcase builds the hall again: {', '.join(lost)}. A scene in `showcase/` comes back every time")
    else:
        world = args.world or lab.HALL
        _remember(args, world)
        lab.op(args.op)
        lines.append(f"server ready in {lab.start_server([b['server'] for b in built], fresh=True, world=world):.0f}s")
    result = showcase.build(mods)
    if args.try_all:
        result["problems"] += showcase.try_all()
        result["problems"] += showcase.build(mods)["problems"]
    if args.op and not started:
        lines += [f"{name} is no operator yet: join first, and then run this again" for name in lab.op(args.op)]
    if args.install:
        result["installed"], result["old"] = showcase.install(_to_give(mods), args.install.expanduser())
        lines.append(f"copied to {args.install}: {', '.join(result['installed'])}")
        lines += [f"warning: {name} in that folder has another MCForAll runtime inside: build it again, or take it away" for name in result["old"]]
    lines += [f"{len(result['stands'])} stands with {result['signs']} signs: {', '.join(result['stands'])}", *result["problems"], f"join with Java at localhost:{lab.JAVA_PORT}"]
    events.emit(args.root, "showcase", "ok" if not result["problems"] else "error", stands=len(result["stands"]))
    return result, "\n".join(lines), not result["problems"]


def _world(args):
    from . import handout
    handout.game_folder(args.folder)                   # before a build that takes a while
    mods, built = _build(args)
    title = args.name or mods[0].name
    result = handout.install(mods, [b["server"] for b in built], _to_give(mods), args.folder, title, args.land, args.seed, args.mode)
    lines = [f"copied to {Path(result['world']).parent.parent / 'mods'}: {', '.join(result['installed'])}",
             f"a new world: {result['world']}" if result["new"] else f"the world {result['world']} was there already and stays as it is: another --name makes a new one"]
    lines += [f"warning: {name} in that folder has another MCForAll runtime inside: build it again, or take it away" for name in result["old"]]
    if result["new"]:
        lines.append(f"who comes in for the first time: {len(result['begins_with'])} commands, " + ("of play.mcfunction" if any((m.root / handout.FILE).is_file() for m in mods) else "one of everything in the mod; write them yourself in play.mcfunction"))
    lines.append(f"start that game with Fabric for Minecraft {paths.VERSIONS['minecraft']}, and choose Singleplayer, {handout.folder_name(title)}")
    events.emit(args.root, "world", "ok", new=result["new"])
    return result, "\n".join(lines), True


def _report(args, trial, run):
    """Run a trial. Its lines go to the screen as they come, and out of the way of --json."""
    import sys
    with contextlib.redirect_stdout(sys.stderr) if args.json else contextlib.nullcontext():
        try:
            t = run()
        except AssertionError as e:
            raise McfaError(f"lab {trial}", str(e), "take a photo with `mcfa lab shot`, or read `mcfa lab log server`") from e
    events.emit(args.root, trial, "ok" if t.ok else "error", failed=t.failed)
    return {"ok": t.ok, "checks": t.results}, t.summary(), t.ok


def _loaded(args) -> list:
    """The project and those of --also, which the lab must be running."""
    from ..cli import open_project
    from ..project import find_root, load
    from . import lab
    mods = [open_project(args), *(load(find_root(p.resolve()), args.detail, paths.VERSIONS["minecraft"]) for p in args.also)]
    there = lab.status()["mods"]
    for m in mods:
        if _files(m)["server"].name not in there or not lab.alive(lab.SERVER):
            raise McfaError("lab", f"the server does not run {m.id} {m.version} for Minecraft {m.minecraft}", "run `mcfa lab start`, with the same --also")
    lab.needs_flat(f"lab {args.action}")
    return mods


def _test(args):
    from . import gametest, lab, play
    mods = _loaded(args)
    names = [n for m in mods for n in (*m.entities, *m.items, *m.blocks, *m.structures, *m.statuses, *m.enchantments, *m.menus, *m.pieces, *(["rules"] if m.all_rules or m.boards or m.advancements or m.found or m.stalls or m.recipes else []))]
    own = [k for m in mods for k in play.tests(m)]
    if args.own and not own:
        raise McfaError("lab test", "this project has no tests of its own", "write them in tests/*.py, see `mcfa docs testing`")
    things, tests = [n for n in args.entities if n in names], [n for n in args.entities if any(n in (k, *k.split(".")) for k in own)]
    if unknown := [n for n in args.entities if n not in things and n not in tests]:
        raise McfaError("lab test", f"there is no entity, item, block, structure, status effect, enchantment, screen, music or test {unknown[0]!r}", f"use one of: {', '.join([*names, *(k.partition('.')[2] for k in own)])}")

    if args.eyes and not lab.alive(lab.CLIENT):
        raise McfaError("lab test", "--eyes is for what somebody sees, and there is no client", "run `mcfa lab start --only client`")
    if not lab.alive(lab.CLIENT) and not lab.guest():
        lab.invite()

    def run():
        t = gametest.run(mods, things, args.speed, args.eyes) if not args.own and (things or not tests) else None
        return play.run(mods, tests, min(args.speed, 2), t) if own and (tests or not things) and not args.eyes else t
    return _report(args, "test", run)


def _stress(args):
    from ..cli import pick_entity
    from . import stress
    mods = _loaded(args)
    mod = mods[0]
    mounts = [n for n, x in mod.entities.items() if any(b.type == "mcforall:ride" for b in x.behavior)]
    e = pick_entity(mod, args.entity or (mounts[0] if len(mounts) == 1 else None))
    ride = next((b for b in e.behavior if b.type == "mcforall:ride"), None)
    if not ride:
        raise McfaError("lab stress", f"{e.name} cannot be ridden", "choose an entity with behavior.ride(...), or use `mcfa lab test`")
    return _report(args, "stress", lambda: stress.run(f"{mod.id}:{e.name}", list(e.model.clips), [_files(m)["client"] for m in mods],
                                                          ride.params.get("item"), any(b.type == "mcforall:fly" for b in e.behavior), args.seconds, args.seed))


def _bot(args):
    from . import bot, lab, live
    mods = _loaded(args)
    lab.part()                                         # a player whose game waits would let this one wait too
    ok, text = bot.run(mods, [live.bedrock_pack(m) or _files(m)["mcpack"] for m in mods])
    events.emit(args.root, "bot", "ok" if ok else "error")
    checks = [{"what": what.strip(), "ok": mark == "ok", "detail": detail} for x in text.splitlines() if (mark := x[:4].strip()) in ("ok", "FAIL") for what, _, detail in [x[5:].partition(": ")]]
    return {"ok": ok, "checks": checks, "lines": text.splitlines()}, text, ok


def _start(args, made=None):
    from . import lab, quick, showcase
    others = lab.other_mods(args.others)
    if quick.warm():                                   # left by `mcfa test`, without pictures and for nobody else
        quick.make_room()
        args.only = None if args.only == "client" else args.only
    mods, built = made or _build(args)
    if lab.alive(lab.SERVER):
        args.world = lab.world()                       # only the client is new
        last = lab.remembered() or {}
        args.began = last.get("built", 0)
        for k in ("bedrock", "raknet", "phone_host"):      # and the server stays as it was started, also for the next restart
            setattr(args, k, getattr(args, k, None) or last.get(k))
    else:
        showcase.forget(mods, args.world)
    _remember(args, args.world)
    if args.accept_eula:
        lab.accept_eula()
    lines = []
    if args.minecraft:                                 # a version that runs the files of another: from here on that game
        paths.use(args.minecraft)
    for name, run in (("server", lambda: lab.start_server([*[b["server"] for b in built], *others["server"]], args.fresh, args.phone_host, args.raknet, args.bedrock, args.shipped, args.world)),
                      ("client", lambda: lab.start_client([*[b["client"] for b in built], *others["client"]], audio=args.audio, shipped=args.shipped, shaders=others["shaders"]))):
        if args.only in (None, name):
            seconds = run()
            events.emit(args.root, "lab", "ok", started=name, seconds=round(seconds, 1))
            lines.append(f"{name} ready in {seconds:.0f}s")
    bedrock = f"Bedrock: UDP {lab.BEDROCK_PORT}" if (args.shipped and "geyser" in paths.VERSIONS) or args.bedrock or args.raknet or args.phone_host else "no Bedrock (--bedrock)"
    if lab.world() == lab.HALL:
        lines.append("the hall: put things on a platform with `mcfa lab stand <name>`, and see them with `mcfa lab shot <file> --stand <name>`")
    lines.append(f"Minecraft {paths.VERSIONS['game']}, Java: localhost:{lab.JAVA_PORT}, {bedrock}, {lab.free_memory()} MB free")
    return lab.status(), "\n".join(lines), True


SHOWS = ("shot", "film", "compare", "stand", "test", "stress", "bench", "behave", "train", "bot", "showcase")      # they show or try what is running


def _with_note(result, args):
    """Tell when the project is newer than what is running."""
    from . import lab, live
    data, text, ok = result
    last = lab.remembered() or {}
    if "project" not in last or not lab.alive(lab.SERVER) or live.newest([Path(last["project"]), *map(Path, last["also"])]) <= last.get("built", float("inf")):
        return result
    return {**data, "outdated": True} if isinstance(data, dict) else data, f"{text}\nnote: the project changed since then, and this is the old one: `mcfa lab reload`", ok


def _reload(args):
    from . import lab
    last = lab.remembered()
    if not last or not lab.alive(lab.SERVER):
        raise McfaError("lab reload", "nothing is running", "run `mcfa lab start`")
    args.project, args.detail, args.also, args.minecraft = Path(last["project"]), last["detail"], [Path(p) for p in last["also"]], last.get("minecraft")
    if not args.watch:
        return _reload_once(args)
    from . import live
    print("waiting for changes; Ctrl+C ends it", flush=True)
    while lab.alive(lab.SERVER):
        if live.newest([args.project, *args.also]) > lab.remembered()["built"]:
            time.sleep(0.2)                            # an editor may still be writing
            try:
                print(_reload_once(args)[1], flush=True)
            except McfaError as e:
                print(e, flush=True)
                lab.remember({**lab.remembered(), "built": live.newest([args.project, *args.also])})
        time.sleep(0.3)
    return {}, "the server stopped", True


def _reload_once(args):
    began = time.monotonic()
    r, lines = _brought_up(args, _checked(args))
    seconds = round(time.monotonic() - began, 1)
    events.emit(args.root, "lab", "ok", reloaded=len(r["changed"]), seconds=seconds)
    return {**r, "seconds": seconds}, "\n".join([*(lines or ["nothing changed"]), f"in {seconds} s"]), True


def _brought_up(args, mods) -> tuple[dict, list[str]]:
    """What runs becomes these mods. Returns what happened, as data and as lines."""
    from . import lab, live
    built = live.newest([m.root for m in mods])
    r = live.reload(mods)
    lab.remember({**lab.remembered(), "built": built})
    lines = [f"changed: {'; '.join(r['changed'])}"] if r["changed"] else []
    if r["creatures"]:
        lines.append(f"{r['creatures']} of them in the world taken out and put back as they were; who rode one stands beside it")
    lines += [f"only after `mcfa lab restart`: {x}" for x in r["restart"]]
    if r["bedrock"] and r["changed"]:
        lines.append("a Bedrock player sees new looks and hears new sounds after joining again; what creatures do is new at once")
    return r, lines


def _restart(args):
    from . import lab
    last = lab.remembered()
    running = [n for n in (lab.SERVER, lab.CLIENT) if lab.alive(n)]
    if not last or not running:
        raise McfaError("lab restart", "nothing is running", "run `mcfa lab start`")
    args.project, args.detail, args.also = Path(last["project"]), last["detail"], [Path(p) for p in last["also"]]
    args.minecraft = args.minecraft or last.get("minecraft")
    args.shipped, args.world = last.get("shipped", False), args.world or last.get("world", lab.FLAT_WORLD)
    args.others = [Path(p) for p in last.get("others", [])]
    made = _build(args)                                # a mistake in the project must not stop a lab that works
    lab.stop()
    args.only = running[0] if len(running) == 1 else None
    args.fresh = args.accept_eula = False
    args.bedrock, args.phone_host, args.raknet, args.audio = last["bedrock"], last["phone_host"], last["raknet"], last.get("audio", False)
    return _start(args, made)


def _stop(args):
    from . import lab
    r = lab.stop(save=not args.discard)
    text = f"stopped: {', '.join(r['stopped']) or 'nothing was running'}" + (f"\nstill alive: {r['left']}" if r["left"] else "")
    return r, text, not r["left"]


def _status(args):
    from . import lab
    s = lab.status()
    lines = [f"{n}: " + (f"pid {s[n]['pid']}, {s[n]['memory_mb']} MB" if s[n] else "off") for n in ("server", "client", "display")]
    lines += [f"world: {s['world']}"] if s["world"] else []
    return s, "\n".join([*lines, f"free memory: {s['free_memory_mb']} MB", f"mods: {', '.join(s['mods'])}"]), True


def _cmd(args):
    from . import lab
    answers = lab.command(*args.commands)
    return {"answers": answers}, "\n".join(a or "(no answer)" for a in answers), True


def _root(args) -> Path:
    from ..project import find_root
    args.root = find_root(args.project.resolve())
    return args.root


def _press(args):
    from . import lab
    lab.hold(args.key, args.seconds)
    me = lab.client_view()["player"]
    return {"player": me}, f"the viewer is at {me['x']:.2f} {me['y']:.2f} {me['z']:.2f}", True


def _click(args):
    from . import lab
    lab.client_view()
    lab.click({"left": 1, "right": 3}[args.button])
    aims_at = lab.client_view()["aims_at"]
    return {"aims_at": aims_at}, f"clicked {args.button}, " + (f"aiming at entity {aims_at}" if aims_at else "not aiming at an entity"), True


def _shot(args):
    from PIL import Image

    from . import lab
    if args.of and not args.stand:
        from ..cli import open_project, pick_clip, pick_entity
        from .compare import portrait
        lab.needs_flat("lab shot --of")                # it clears the place and puts the creature on the grass
        mod = open_project(args)
        e = pick_entity(mod, args.of)
        image = portrait(mod.id, e, pick_clip(e, args.clip) if args.clip else None, args.times, *(args.angle or (145, 18)))
    else:
        from . import hall
        with hall.no_names() if _to_stand(args) else contextlib.nullcontext():
            if args.at:
                lab.place_viewer(*args.at)
            image = Image.fromarray(lab.still_frame(3))
    out = _root(args) / ".mcfa" / "shots" / f"{args.name}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    events.emit(args.root, "shot", "ok", image=out)
    return {"image": out}, str(out), True


def _film(args):
    from . import lab
    from .film import SILENT, film
    steps = []
    for text in args.do:
        second, colon, command = text.partition(":")
        try:
            steps.append((float(second), command))
        except ValueError:
            colon = ""
        if not colon:
            raise McfaError("lab film", f"{text!r} does not start with a second", 'write for example --do "1.5:mcfa play @e fly"')
    from . import hall
    s = _to_stand(args)
    if s:
        steps = [(second, s.run(command)) for second, command in steps]
    if args.at:
        lab.place_viewer(*args.at)
    audio_mode = True if args.audio else False if args.no_audio else "auto"
    with hall.no_names() if s else contextlib.nullcontext():
        r = film(_root(args) / ".mcfa" / "films" / f"{args.name}.mp4", args.seconds, steps, args.slow, args.pictures, audio=audio_mode)
    events.emit(args.root, "film", "ok", image=r["sheet"], audio=r["audio"])
    peak = r["audio_peak_db"]
    heard = "no sound track" if not r["audio"] else f"sound: peak {peak:g} dB" + (" (silent)" if peak < SILENT else "") if peak is not None else "sound: could not be measured"
    return r, "\n".join([str(r["film"]), str(r["sheet"]), heard, *(a for a in r["answers"] if a)]), True


def _behave(args):
    from . import behave, lab
    lab.needs_flat("lab behave")
    from ..behavior import ATTACKS
    from ..cli import open_project, pick_entity
    mod = open_project(args)
    e = pick_entity(mod, args.entity)
    if not 5 <= args.seconds <= 600 or not 1 <= args.count <= 60 or not 1 <= args.speed <= 20 or not 1 <= args.players <= 16:
        raise McfaError("lab behave", "that is not possible", "use --seconds from 5 to 600, --count from 1 to 60, --speed from 1 to 20 and --players from 1 to 16")
    has = [b for b in e.behavior if hasattr(b, "params")]
    clips = list(dict.fromkeys(b.params["clip"] for b in has if b.type in ATTACKS))
    fight = bool(clips) and not args.calm
    lands = [args.land] if args.land in behave.LANDS else ["flat", "rough"] if args.land else behave.lands(e)
    lines, all_, good = [], {}, True
    folder = args.root / ".mcfa" / "behave"
    try:
        for land in lands:
            name = f"{e.name}_{land}" + ("" if fight else "_calm")
            film = folder / f"{name}.mp4" if args.film else None
            folder.mkdir(parents=True, exist_ok=True)
            ticks = behave.watch(f"{mod.id}:{e.name}", land, args.seconds, args.seed, fight, args.speed, args.count, armed=args.armed, film=film, players=args.players)
            m = behave.measure(ticks, clips if fight else (), fight, behave.drifts(e))
            all_[land], good = m, good and not behave.wrong(m) and not m.get("never") and not m.get("mistakes")
            lines += [*behave.tell(f"{e.name}, {land}" + ("" if fight else ", calm"), m), f"  {behave.chart(ticks, m, folder / f'{name}.png', name)}", *([f"  {film}"] if film else [])]
    finally:
        behave.tidy()
    lines.append("nothing that a player would complain about" if good else "a line with > is worth a look: the map shows where, --film shows how")
    return all_, "\n".join(lines), True


def _train(args):
    import json
    from . import behave, lab, train
    from ..export.java import LAST
    lab.needs_flat("lab train")
    from ..behavior import ATTACKS
    from ..cli import open_project, pick_entity
    mod = open_project(args)
    e = pick_entity(mod, args.entity)
    minds = [(i, b) for i, b in enumerate(sorted(e.behavior, key=lambda b: b.type in LAST)) if b.type == "mcforall:mind"]
    if not minds:
        raise McfaError("lab train", f"{e.name} has no mind of its own", "give it behavior.mind(think, patience=1.5), whose numbers can be trained")
    if not 1 <= args.tries <= 500 or not 10 <= args.seconds <= 300 or not 1 <= args.speed <= 20:
        raise McfaError("lab train", "that is not possible", "use --tries from 1 to 500, --seconds from 10 to 300 and --speed from 1 to 20")
    may = train.ranges(args.numbers, {k: v for _, b in minds for k, v in b.params["remembers"].items()})
    clips = list(dict.fromkeys(b.params["clip"] for b in e.behavior if b.type in ATTACKS))
    want = train.goals(args.goal, [*behave.LIMITS, "hits", "per_minute", "apart", "in_air", "high", "speed", "gap", "gap_longest"])
    basin = next((x for x in behave.lands(e) if x in ("water", "lava")), None)

    def fight(numbers, fights=train.FIGHTS):
        nbt = "".join(f",mcforall_mind_{i}:'{json.dumps({k: v for k, v in numbers.items() if k in b.params['remembers']})}'" for i, b in minds)
        return train.mean([behave.measure(behave.watch(f"{mod.id}:{e.name}", basin or land, args.seconds, seed, True, args.speed, armed=args.armed, nbt=nbt), clips) for land, seed in fights])

    def show(numbers):
        return " ".join(f"{r.name}={numbers[r.name]:g}" for r in may)

    def tell(i, numbers, score, new):
        print(f"{'>' if new else ' '} {i:3d}  {show(numbers)}  {score:.2f}", flush=True)

    start = {r.name: next(b.params["remembers"][r.name] for _, b in minds if r.name in b.params["remembers"]) for r in may}
    try:
        best, tried = train.better(start, may, want, args.tries, fight, tell=tell if not args.json else lambda *a: None)
        same = best == start
        old = fight(start, train.UNSEEN)
        new = old if same else fight(best, train.UNSEEN)
    finally:
        behave.tidy()
    names = [g.name for g in want]
    said = lambda a, b: ", ".join(f"{n} {a[n]:.3g} -> {b[n]:.3g}" for n in names)          # noqa: E731
    lines = [f"tried {len(tried) - 1}; the best: {show(best)}" if not same else f"tried {len(tried) - 1}, and none was better than {show(start)}",
             f"  in the fights that it learned with: {said(tried[0][2], max(tried, key=lambda t: t[1])[2])}", f"  against a player that it did not know: {said(old, new)}"]
    better = sum(g.score(new, old) - g.score(old, old) for g in want)
    if not same:
        lines.append(f"write them down where it begins: behavior.mind(..., {show(best).replace(' ', ', ')})" if better > 0 else "  that is no better, so it only learned those fights by heart: more --seconds and --tries, or other numbers")
    return {"start": start, "best": best, "better": better > 0, "learned": [tried[0][2], max(tried, key=lambda t: t[1])[2]], "unseen": [old, new]}, "\n".join(lines), True


def _bench(args):
    from . import lab
    lab.needs_flat("lab bench")
    from ..cli import open_project, pick_entity
    from ..project import find_root
    from .bench import bench_entities

    if args.entity and ":" in args.entity:
        entity_type = args.entity
        try:
            args.root = find_root(args.project.resolve())
        except McfaError:
            args.root = None
        slug = entity_type.replace(":", "_")
        base_dir = args.root if args.root else args.project.resolve()
    else:
        mod = open_project(args)
        entity = pick_entity(mod, args.entity)
        entity_type = f"{mod.id}:{entity.name}"
        slug = f"{mod.id}_{entity.name}"
        base_dir = args.root

    out = args.out or (base_dir / ".mcfa" / "bench" / f"{slug}_{args.count}.json")
    r = bench_entities(
        entity_type,
        args.count,
        seconds=args.seconds,
        fly=args.fly,
        spread=args.spread,
        budget_ms=args.budget,
        keep=args.keep,
        out=out,
        pigs=args.pigs,
    )
    if args.root:
        events.emit(args.root, "bench", "ok" if r["within_budget"] else "warn", entity=entity_type, count=args.count, after_ms=r["after_ms"])
    before_txt = f"{r['before_ms']:.2f} ms" if r["before_ms"] is not None else "n/a"
    after_txt = f"{r['after_ms']:.2f} ms" if r["after_ms"] is not None else "n/a"
    delta_txt = f"{r['delta_ms']:+.2f} ms" if r["delta_ms"] is not None else "n/a"
    per_txt = f"{r['per_entity_ms']:.2f} ms/entity" if r["per_entity_ms"] is not None else "n/a"
    lines = [
        f"{entity_type} x{args.count} (fly {r['fly']}, {args.seconds:g}s window)",
        f"before: {before_txt}, after: {after_txt} ({delta_txt}, {per_txt})",
        *([f"one of them costs the server as much as {r['in_pigs']:g} pigs"] if r.get("in_pigs") is not None else [f"too few to compare them with pigs: try --count {max(30, args.count * 4)}"] if args.pigs and args.count else []),
        f"budget: {r['budget_ms']:g} ms — {'ok' if r['within_budget'] else 'OVER BUDGET'}",
        str(out),
    ]
    return r, "\n".join(lines), r["within_budget"]


def _bedrock_start(args):
    from . import bedrock
    r = bedrock.start(args.profile, hidden=not args.visible, pack=args.pack)
    try:
        root = _root(args)
    except McfaError:
        root = None
    if root:
        events.emit(root, "bedrock", "ok", profile=r["profile"], instance_id=r["instance_id"])
    return r, f"bedrock ready: profile {r['profile']}, instance {r['instance_id']} (pid {r['pid']})", True


def _bedrock_stop(args):
    from . import bedrock
    r = bedrock.stop()
    text = f"closed: {', '.join(r['closed']) or 'nothing was running'}"
    return r, text, True


def _bedrock_status(args):
    from . import bedrock
    s = bedrock.status()
    inst = s["instance"]
    line = f"bedrock: {inst['profile']} (id {inst['id']}, pid {inst['pid']}, {inst['window']})" if inst else "bedrock: off"
    return s, f"{line}\navailable: {s['available']}, free memory: {s['free_memory_mb']} MB", True


def _log(args):
    from . import lab
    lines = lab.log(args.which, args.errors)[-args.n:]
    return {"lines": lines}, "\n".join(x[:400] for x in lines) or ("no errors" if args.errors else "empty"), True


def _view(args):
    from . import lab
    v = lab.client_view()
    return v, json.dumps(v, indent=1), True


def _compare(args):
    from ..cli import open_project, pick_clip, pick_entity
    from .compare import compare
    mod = open_project(args)
    e = pick_entity(mod, args.entity)
    clip = pick_clip(e, args.clip) if args.clip else None
    out = args.out or args.root / ".mcfa" / "preview" / f"{e.name}_{args.clip or 'rest'}_compare.png"
    r = compare(mod.id, e, clip, args.times, out, *args.angle)
    events.emit(args.root, "compare", "ok", **r)
    return r, f"{out}\noverlap: {', '.join(f'{o:.1%}' for o in r['overlap'])}", True
