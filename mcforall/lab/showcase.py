"""A world to walk through: a path with a stand for everything in a mod, and signs to click for its clips, flags and effects.

It is made from what the mod contains, so it needs no work of its own: `mcfa lab showcase`.
"""
import json
import math
import re
import shutil
import zipfile
from pathlib import Path

from .. import download, paths
from ..behavior import ATTACKS
from ..errors import McfaError
from ..fx import Blast
from ..model import hull, ir
from ..project import Mod
from . import hall

G = -60             # the first free height of the lab's worlds
SCENES = "showcase"  # the folder of a project with scenes of its own
TREES = ("fancy_oak", "birch", "cherry", "oak", "azalea_tree")
FLOWERS = ("short_grass", "short_grass", "poppy", "short_grass", "oxeye_daisy", "cornflower", "short_grass", "azure_bluet", "allium")
PACK = "mcfa_showcase"
LARGEST = 16         # room of a scene in the flat world; the hall has more


class World:
    """Collects stands. `functions` are what the signs run, `setup` builds the world, `reset` puts the creatures in it.
    in_hall: stands are platforms beside the corridor of `hall.py`, and not round floors along a path in the grass."""

    def __init__(self, in_hall: bool = False):
        self.in_hall = in_hall
        self.places: list[hall.Stand] = []
        self.functions: dict[str, list[str]] = {}
        self.setup: list[str] = []
        self.reset: list[str] = []
        self.ends = {1: 6, -1: 6}                      # how far each side of the path is in use
        self.stands: list[str] = []
        self.later: list[str] = []                     # functions without a sign

    def text(self, value: str, **more) -> str:
        return hall.text(value, **more)

    def title(self, x, y, z, value: str, scale: float = 2.5):
        self.setup.append(hall.title(x, y, z, value, scale))

    def fill(self, x1, y1, z1, x2, y2, z2, block: str):
        self.setup.append(f"fill {x1} {G + y1} {z1} {x2} {G + y2} {z2} minecraft:{block}")

    def sign(self, side: int, z: int, label: str, commands: list[str], x: int = 4):
        """A sign next to the path that runs commands when somebody clicks on it. side: 1 is on the left when you walk, -1 right."""
        name = f"s{len(self.functions)}"
        self.functions[name] = commands
        words, lines = label.replace("_", " ").split(), [""]
        for w in words:                                # a line of a sign holds about 13 letters
            if lines[-1] and len(lines[-1]) + len(w) > 12:
                lines.append("")
            lines[-1] = f"{lines[-1]} {w}".strip()
        click = {"action": "run_command", "command": f"function {PACK}:{name}"}
        body = [self.text("▶", color="green", click_event=click), *(self.text(line, bold=True, color="white") for line in (lines + ["", "", ""])[:3])]
        self.setup.append(f"setblock {x * side} {G} {z} minecraft:spruce_sign[rotation={4 if side > 0 else 12}]"
                          f"{{is_waxed:1b,front_text:{{has_glowing_text:1b,messages:[{','.join(body)}]}}}}")

    def floor(self, x: int, z: int, r: int, edge: str = "polished_deepslate", inside: str = "deepslate_tiles"):
        """A round floor, with lanterns around it."""
        for size, block in ((r + 0.4, edge), (r - 0.6, inside)):
            for dz in range(-r, r + 1):
                if (wide := size * size - dz * dz) >= 0:
                    self.fill(x - int(wide ** 0.5), -1, z + dz, x + int(wide ** 0.5), -1, z + dz, block)
        for k in range(4 if r < 6 else 8):
            a = math.pi * (0.25 + k / (2 if r < 6 else 4))
            px, pz = x + round((r + 0.9) * math.cos(a)), z + round((r + 0.9) * math.sin(a))
            self.fill(px, 0, pz, px, 0, pz, "polished_deepslate_wall")
            self.fill(px, 1, pz, px, 1, pz, "lantern")

    def stand(self, name: str, room: float, signs: list, height: float = 3.0, build=None):
        """A stand on the side of the path with the most room: signs in a row and `room` blocks to every side behind them.
        signs: (label, commands) or a function that gets the middle of the stand and returns those. Returns the middle."""
        if self.in_hall:
            room = min(room, hall.LARGEST)
        side = 1 if self.ends[1] <= self.ends[-1] else -1
        count = signs if isinstance(signs, int) else len(signs)
        length = max(count, round(room * 2)) + 3
        first, middle = self.ends[side] + 2, self.ends[side] + 2 + length // 2
        self.ends[side] += length + 2
        x = side * (7 + round(room)) + 0.5
        self.stands.append(name)
        if self.in_hall:
            self.places.append(hall.Stand(name, side, first - 1, length, round(room), height))
            self.setup += hall.platform(self.places[-1])
        else:
            self.title(x, G + height + 1.2, middle + 0.5, name)
            self.floor(int(x - 0.5), middle, round(room))
        if build:
            signs = build(x, middle + 0.5, side)
        for k, (label, commands) in enumerate(signs):
            self.sign(side, first + (length - len(signs)) // 2 + k, label, commands)
        return x, middle + 0.5, side


def _title(mod: Mod, name: str) -> str:
    return mod.entities[name].title["en_us"]


def _tag(mod: Mod, name: str) -> str:
    return f"show_{mod.id}_{name}"


def _switches(entity: ir.Entity, who: str) -> list:
    """Signs for its clips and flags."""
    out = [(clip, [f"mcfa play {who} {clip}"]) for clip in entity.model.clips]
    for flag in ir.flags(entity):
        out += [(f"{flag} on", [f"mcfa flag {who} {flag} true"]), (f"{flag} off", [f"mcfa flag {who} {flag} false"])]
    return out


def _creature(world: World, mod: Mod, e: ir.Entity):
    tag, room = _tag(mod, e.name), max(3.0, e.width * 1.5)
    who, types = f"@e[tag={tag}]", {b.type for b in e.behavior}
    count = len(_switches(e, who)) + 2 + ("mcforall:ride" in types) + bool(types & {*ATTACKS})

    def build(x, z, side):
        look = 90 if side > 0 else -90
        call = [f"mcfa remove {who}", f'summon {mod.id}:{e.name} {x} {G} {z} {{Tags:["{tag}"],NoAI:1b,Rotation:[{look}f,0f]}}']
        world.reset += call
        signs = [("Stand still", call), *_switches(e, who)]
        free = [f"mcfa remove {who}", f'summon {mod.id}:{e.name} {x} {G} {z} {{Tags:["{tag}"],Rotation:[{look}f,0f]}}']
        signs.insert(1, ("Let it go", free))
        if "mcforall:ride" in types:
            item = next(b.params.get("item") for b in e.behavior if b.type == "mcforall:ride")
            signs.append(("Get a saddle", [f"give @s {item}" if item else "tellraw @s \"Click on it with an empty hand\""]))
        if bool(types & {*ATTACKS}):
            foe = f'summon minecraft:husk {x} {G} {z + room - 1} {{Tags:["{tag}_foe"],PersistenceRequired:1b,Health:20f}}'
            signs.append(("Fight", [f"kill @e[tag={tag}_foe]", *free, foe, foe, f"damage @e[tag={tag},limit=1] 1 minecraft:mob_attack by @e[tag={tag}_foe,limit=1]"]))
        return signs
    world.stand(_title(mod, e.name), room, count, e.height, build)


def _thing(world: World, mod: Mod, e: ir.Entity):
    """Something with physics: stairs to come down, and signs to drop some, to pile them up and to change how they behave. What hangs gets a beam."""
    tag = _tag(mod, e.name)
    who = f"@e[tag={tag}]"
    shape = next(b for b in e.behavior if b.type == "mcforall:body")
    hook = hull.body(e, shape)["hook"]
    push = [(label, [f"execute as {who} at @s run mcfa push @s {way}"]) for label, way in (("Push", "4 1 3"), ("Push hard", "9 3 7"))]
    clean = ("Clean up", [f"mcfa remove {who}"])
    if hook:
        beam = max(3, math.ceil(hook[1] + e.height / 2) + 1) if hook[1] > 0 else 0

        def hang(x, z, side):
            x0, z0 = int(x - 0.5), int(z - 0.5)
            if beam:
                for dz in (-3, 3):
                    world.fill(x0, 0, z0 + dz, x0, beam - 1, z0 + dz, "stripped_spruce_log")
                world.fill(x0, beam, z0 - 3, x0, beam, z0 + 3, "spruce_planks")
            y = G + (beam - hook[1] - e.height / 2 if beam else 0.05)
            again = [f"mcfa remove {who}", f'summon {mod.id}:{e.name} {x} {y:.2f} {z} {{Tags:["{tag}"],Rotation:[{90 if side > 0 else -90}f,0f]}}']
            world.reset += again
            return [("Again", again), *push]
        return world.stand(_title(mod, e.name), 5, 3, beam, hang)

    def build(x, z, side):
        x0, z0 = int(x - 0.5), int(z - 0.5)
        for k in range(5):                             # steps down to the path
            a, b = sorted((x0 + side * (k * 2 - 3), x0 + side * (k * 2 - 2)))
            world.fill(a, 0, z0 - 4, b, k, z0 + 4, "polished_tuff")
            for edge in (-5, 5):
                world.fill(a, 0, z0 + edge, b, k, z0 + edge, "deepslate_tiles")
        top = x0 + side * 5

        def drop(n):
            return [f'summon {mod.id}:{e.name} {top + 0.5 - side * (k % 2)} {G + 6 + k // 7 * 1.5} {z + (k % 7 - 3) * 1.1:.1f} '
                    f'{{Tags:["{tag}"],Motion:[{-side * (0.12 + 0.05 * (k % 4)):.2f},0.1,{0.03 * (k % 3 - 1):.2f}]}}' for k in range(n)]
        wide, high = e.width + 0.02, e.height + 0.01
        pile = [f'summon {mod.id}:{e.name} {x0 - side * 4.5:.2f} {G + 0.01 + row * high:.2f} {z + (k - (4 - row) / 2) * wide:.2f} {{Tags:["{tag}"]}}' for row in range(4) for k in range(5 - row)]
        return [("Drop one", drop(1)), ("Drop twelve", drop(12)), *([("Pile", pile)] if shape.params["shape"] in ("box", "model") else []),
                *((f"{setting} {value:g}", [f"mcfa physics {who} {setting} {value}"]) for setting, value in (("bounce", 0), ("bounce", 0.4), ("bounce", 0.8), ("friction", 0.05), ("friction", 0.9))),
                *push, clean]
    world.stand(_title(mod, e.name), 6, 11, 6, build)


def _scenery(world: World, mod: Mod, e: ir.Entity):
    tag = _tag(mod, e.name)
    who = f"@e[tag={tag}]"
    signs = _switches(e, who) if len(e.model.clips) > 1 or ir.flags(e) else []

    def build(x, z, side):
        wide, _, deep = e.solid or (1, 1, 1)           # turned towards the path, so its width goes along it
        px, pz = x + (0 if deep % 2 else 0.5), z + (0 if wide % 2 else 0.5)
        world.reset += [f"mcfa remove {who}", f'summon {mod.id}:{e.name} {px} {G} {pz} {{Tags:["{tag}"],Rotation:[{90 if side > 0 else -90}f,0f]}}']
        return signs
    world.stand(_title(mod, e.name), max(2.0, e.width), len(signs), e.height, build)


def _entity(world: World, mod: Mod, e: ir.Entity):
    (_scenery if e.scenery else _thing if any(b.type == "mcforall:body" for b in e.behavior) else _creature)(world, mod, e)


def _effects(world: World, mod: Mod, names: list[str], breaks: bool):
    size = max([3.0, *(b.radius for n in names for b in mod.effects[n].of(Blast))])
    room = min(12.0, max(5.0, size * 1.3))

    def build(x, z, side):
        up = 0.6
        signs = []
        if breaks:
            r, x0, z0 = round(room) - 1, int(x - 0.5), int(z - 0.5)
            hill = [f"fill {x0 - r} {G} {z0 - r} {x0 + r} {G + 3} {z0 + r} minecraft:stone", f"fill {x0 - r} {G + 4} {z0 - r} {x0 + r} {G + 4} {z0 + r} minecraft:grass_block"]
            world.reset.extend(hill)
            up, signs = 5.6, [("Repair", [*hill, "kill @e[type=minecraft:item]"]), ("mob_griefing off", ["gamerule mob_griefing false"]), ("mob_griefing on", ["gamerule mob_griefing true"])]
        play = [(n, [f"execute positioned {x} {G + up} {z} rotated 0 -90 run mcfa effect {mod.id}:{n} ~ ~ ~"]) for n in names]
        return [*play, *signs]
    world.stand(f"{mod.name}: {'craters' if breaks else 'effects'}", room, len(names) + 3 * breaks, 7, build)


def _items(world: World, mod: Mod, names: list[str]):
    """Somebody to try them on, and a sign to take each."""
    foe = f"show_{mod.id}_foe"

    def build(x, z, side):
        again = [f"kill @e[tag={foe}]", *(f'summon minecraft:husk {x + side * 2} {G} {z + dz} {{Tags:["{foe}"],NoAI:1b,Silent:1b,PersistenceRequired:1b,Rotation:[{90 if side > 0 else -90}f,0f]}}'
                                           for dz in (-2, 0, 2))]
        world.reset += again
        return [*((mod.items[n].title["en_us"], [f"mcfa give {mod.id}:{n} @p"]) for n in names), ("New dummies", again)]
    world.stand(f"{mod.name}: items", 4, len(names) + 1, 3, build)


def _screens(world: World, mod: Mod, names: list[str]):
    """What is only on a screen is for whoever clicks."""
    world.stand(f"{mod.name}: screen", 3, [(n, [f"execute as @p at @s run mcfa effect {mod.id}:{n} ~ ~ ~"]) for n in names], 3)


def _sounds(world: World, mod: Mod, names: list[str]):
    def build(x, z, side):
        return [s for n in names for s in ((n, [f"mcfa sound {mod.id}:{n} {x} {G + 1} {z}"]),
                                           *([(f"{n} from far", [f"mcfa sound {mod.id}:{n} {x + side * mod.sounds[n].far * 0.45:.0f} {G + 1} {z}"])] if mod.sounds[n].far else []))]
    world.stand(f"{mod.name}: sounds", 3, len(names) + sum(bool(mod.sounds[n].far) for n in names), 3, build)


def _scene(world: World, mod: Mod, file: Path):
    """A stand from a function file of the project: `# room 8` and `# height 6` say how large, the commands up to the first `#> Label` build it, and what comes after a label belongs to that
    sign. `# wait 1.5` lets the rest come later. A last sign builds it again. Places with ~ are seen from the middle of the stand."""
    where, size, parts = f"scene {file.name}", {"room": 6, "height": 6}, [["", []]]
    for line in file.read_text().splitlines():
        line = line.strip()
        words = line.lstrip("#> ").split()
        if line.startswith("#>"):
            parts.append([line[2:].strip(), []])
        elif line.startswith(("# wait", "# room", "# height")):
            try:
                number = float(words[1])
            except (IndexError, ValueError):
                raise McfaError(where, f"{line!r} has no number", "write `# room 8` or `# height 6` in blocks, or `# wait 1.5` in seconds") from None
            if words[0] in size:
                size[words[0]] = number
            else:
                parts[-1][1].append(number)
        elif line and not line.startswith("#"):
            parts[-1][1].append(line.lstrip("/"))
    largest = hall.LARGEST if world.in_hall else LARGEST
    room, height = size["room"], size["height"]
    if not 1 <= height <= hall.HIGHEST:
        raise McfaError(where, f"# height {height:g} is not possible", f"use 1 to {hall.HIGHEST} blocks")
    if not 2 <= room <= largest:
        raise McfaError(where, f"# room {room:g} is not possible", f"use 2 to {largest} blocks" + ("" if world.in_hall else f", or the hall, where it can be {hall.LARGEST}"))
    if not re.fullmatch(r"[a-z0-9_]+", file.stem):
        raise McfaError(where, "the game cannot use this name", "use only small letters, digits and _")
    key = f"{mod.id}_{file.stem}"

    def run(name, lines, x, z):
        """The commands of one sign. After every wait comes a function of its own."""
        at, out, late = f"execute positioned {x} {G} {z} run ", [], 0.0
        world.functions[name] = out
        for line in lines:
            if isinstance(line, float):
                late += line
                rest = f"{name}_{len(world.later)}"
                world.later.append(rest)
                world.functions[name].append(f"schedule function {PACK}:{rest} {max(1, round(late * 20))}t append")
                out = world.functions[rest] = []
            else:
                out.append(at + line)
        return world.functions[name]

    def build(x, z, side):
        world.later.append(f"{key}_begin")
        world.reset += run(f"{key}_begin", parts[0][1], x, z)
        signs = []
        for i, (label, lines) in enumerate(parts[1:]):
            world.later.append(f"{key}_{i}")
            run(f"{key}_{i}", lines, x, z)
            signs.append((label, [f"function {PACK}:{key}_{i}"]))
        return [*signs, ("Again", [f"function {PACK}:{key}_begin"])]
    world.stand(file.stem.replace("_", " ").capitalize(), room, len(parts), height, build)


def _fogs(world: World, mod: Mod):
    def build(x, z, side):
        x0, z0 = int(x - 0.5), int(z - 0.5)
        for dx, dz in ((-6, -5), (-1, 4), (4, -2), (7, 6)):
            world.fill(x0 + dx, 0, z0 + dz, x0 + dx, 3, z0 + dz, "mossy_stone_bricks")
            world.fill(x0 + dx, 4, z0 + dz, x0 + dx, 4, z0 + dz, "lantern")
        zone = f"{x0 - 11} {G - 1} {z0 - 11} {x0 + 11} {G + 9} {z0 + 11}"
        out = []
        for name in mod.fogs:
            out.append((name, [f"mcfa fog place show_{mod.id} {mod.id}:{name} {zone}"]))
        return [*out, ("No fog", [f"mcfa fog remove show_{mod.id}"])]
    world.stand(f"{mod.name}: fog", 11, len(mod.fogs) + 1, 6, build)


def plan(mods: list[Mod], in_hall: bool = False) -> World:
    """Everything in these mods as stands along a path. Effects that belong to something else, such as the halo of a light,
    have no sign of their own."""
    world = World(in_hall)
    for mod in mods:
        for file in sorted((mod.root / SCENES).glob("*.mcfunction")) if mod.root else ():
            _scene(world, mod, file)
        for e in sorted(mod.entities.values(), key=lambda e: any(b.type == "mcforall:body" for b in e.behavior)):          # what lives comes first
            if not e.fogs:
                _entity(world, mod, e)
        for i in range(0, len(mod.items), 12):
            _items(world, mod, list(mod.items)[i:i + 12])
        own = [n for n in mod.effects if n not in mod.inner]
        screens = [n for n in own if not mod.effects[n].emitters and mod.effects[n].parts and all(p.SCREEN for p in mod.effects[n].parts)]
        own = [n for n in own if n not in screens]
        heard = [n for n in mod.sounds if n not in mod.inner_sounds and n.removesuffix("_far") not in (m for m in mod.sounds if m != n)]
        for i in range(0, len(screens), 12):
            _screens(world, mod, screens[i:i + 12])
        for i in range(0, len(heard), 8):
            _sounds(world, mod, heard[i:i + 8])
        for breaks in (False, True):
            names = [n for n in own if any(b.blocks for b in mod.effects[n].of(Blast)) == breaks]
            for i in range(0, len(names), 12):
                _effects(world, mod, names[i:i + 12], breaks)
    for mod in mods:                                   # at the end, with room around them: fog reaches over what stands next to it
        for e in mod.entities.values():
            if e.fogs:
                around = round(max(f.radius for f in e.fogs)) + 2
                world.ends = dict.fromkeys(world.ends, max(world.ends.values()) + around)
                _entity(world, mod, e)
                world.ends = dict.fromkeys(world.ends, max(world.ends.values()) + around)
        if mod.fogs:
            world.ends = dict.fromkeys(world.ends, max(world.ends.values()) + 4)
            _fogs(world, mod)
    if not world.stands:
        raise McfaError("showcase", "these mods have nothing to show", "add something with mod.entity, mod.scenery, mod.effect or mod.fog")
    end = max(world.ends.values())
    (_hall if in_hall else _grass)(world, " + ".join(m.name for m in mods), end)
    world.reset += ["gamerule mob_griefing true"]
    world.functions["reset"] = world.reset
    for z, (label, commands) in enumerate((("Day", ["time set noon"]), ("Evening", ["time set 12600"]), ("Night", ["time set midnight"]), ("Everything again", [f"function {PACK}:reset"]))):
        world.sign(1, z, label, commands)
    return world


def _hall(world: World, name: str, end: int) -> None:
    """The corridor under the stands. What stood in the hall before goes away in build(), which knows how far it went."""
    world.end = max(hall.SHORTEST, end + 6)
    world.setup = [*hall.corridor(hall.START, world.end), *hall.gate(name), *world.setup]


def _grass(world: World, name: str, end: int) -> None:
    """A path through the flat world, with trees and flowers."""
    ground = []
    for z in range(-16, end + 16, 32):
        ground += [f"forceload add -48 {z} 47 {z + 31}"]
    for z in range(-8, end + 10, 24):                  # clear what an earlier one left behind
        for y in (0, 12):
            ground.append(f"fill -44 {G + y} {z} 44 {G + y + 11} {z + 23} minecraft:air")
        ground.append(f"fill -44 {G - 1} {z} 44 {G - 1} {z + 23} minecraft:grass_block")
    world.setup = [*ground, "kill @e[type=!minecraft:player]", f"fill -2 {G - 1} -4 2 {G - 1} {end} minecraft:polished_andesite",
                   f"fill -1 {G - 1} -4 1 {G - 1} {end} minecraft:smooth_stone", *world.setup]
    for i, z in enumerate(range(2, end + 8, 9)):      # trees along both sides, where nothing else stands
        for side in (1, -1):
            world.setup.append(f"place feature minecraft:{TREES[(i * 2 + (side > 0)) % len(TREES)]} {side * (40 + i * 5 % 4)} {G} {z + i * 3 % 5}")
            for k in range(9):                         # and flowers wherever there is still grass
                x, at = side * (5 + (i * 7 + k * 11) % 33), z + (i * 5 + k * 3) % 9
                world.setup.append(f"execute if block {x} {G - 1} {at} minecraft:grass_block run setblock {x} {G} {at} minecraft:{FLOWERS[(i + k) % len(FLOWERS)]} keep")
    world.title(0.5, G + 4, 7.5, name, 4)
    for z in range(6, end, 16):
        for x in (-3, 3):
            world.fill(x, 0, z, x, 1, z, "spruce_fence")
            world.fill(x, 2, z, x, 2, z, "soul_lantern")


def _pack(world: "str | None" = None) -> Path:
    from . import lab
    return lab.world_folder(world) / "datapacks" / PACK


def forget(mods: list[Mod], world: "str | None" = None) -> None:
    """Take away the signs of an earlier showcase, when it is about mods that do not run now: the game would report each of its commands as a mistake."""
    file = _pack(world) / "about.json"
    if file.parent.is_dir() and not set(json.loads(file.read_text()) if file.is_file() else ["?"]) <= {m.id for m in mods}:
        shutil.rmtree(file.parent)


def build(mods: list[Mod]) -> dict:
    """Build the showcase in the world of the running lab. Returns the stands, and commands that the game did not take."""
    from . import lab
    in_hall = lab.world() == lab.HALL
    world, pack = plan(mods, in_hall), _pack()
    shutil.rmtree(pack, ignore_errors=True)
    folder = pack / "data" / PACK / "function"
    folder.mkdir(parents=True)
    (pack / "pack.mcmeta").write_text(json.dumps({"pack": {"description": "MCForAll showcase", **_format()}}))
    (pack / "about.json").write_text(json.dumps(sorted(m.id for m in mods)))
    for name, commands in world.functions.items():
        (folder / f"{name}.mcfunction").write_text("\n".join(lab.dialect(c, paths.VERSIONS["minecraft"]) for c in commands) + "\n")
    lab.command("reload", *(f"schedule clear {PACK}:{name}" for name in world.later))         # what an earlier click still had to do
    problems = []
    if in_hall:
        far = max(hall.end(), world.end) + 8
        lab.command(*hall.load(hall.START, far), f"kill @e[type=!minecraft:player,x={-hall.WIDE},y=-64,z={hall.START},dx={2 * hall.WIDE},dy=384,dz={far - hall.START}]",
                    *hall.empty(-hall.WIDE, hall.START, hall.WIDE, far, hall.HIGHEST + 12))
        hall.write(world.places, world.end, max(world.ends.values()) + 2)
    answers = lab.command(*world.setup, f"function {PACK}:reset", f"setworldspawn 0 {G} 0", "gamerule respawn_radius 0", "time set noon")
    for command, answer in zip(world.setup, answers):
        if hall.refused([answer]):
            problems.append(f"{command[:100]}: {answer[:160]}")
    return {"stands": world.stands, "signs": len(world.functions) - 1 - len(world.later), "problems": problems}


def try_all() -> list[str]:
    """Run every command behind every sign, one by one, and return those that the game did not take. It takes a while, and
    leaves the world a mess: build it again afterwards."""
    from . import lab
    folder, wrong = _pack() / "data" / PACK / "function", []
    if not folder.is_dir():
        raise McfaError("showcase", "there is none in the lab's world", "make one with `mcfa lab showcase`")
    for f in sorted(folder.glob("*.mcfunction")):
        commands = [c for c in f.read_text().splitlines() if not c.startswith(("give", "kill", "tellraw"))]
        for command, answer in zip(commands, lab.command(*commands) if commands else []):
            harmless = "within" in answer or command.startswith(("mcfa remove", "mcfa fog remove", "damage"))
            if any(b in answer for b in (*hall.BAD, *hall.MISSING)) and not harmless:
                wrong.append(f"{f.stem}: {command[:100]}: {answer[:160]}")
    return wrong


def _format() -> dict:
    """The number of data packs in this version of the game, which its own files tell."""
    with zipfile.ZipFile(download.client_jar()) as z:
        v = json.loads(z.read("version.json"))["pack_version"]
    return {"min_format": [v["data_major"], 0], "max_format": [v["data_major"], v["data_minor"]]} if "data_major" in v else {"pack_format": v["data"]}


def _runtime(jar: Path) -> "bytes | None":
    """The MCForAll runtime inside a client jar."""
    try:
        with zipfile.ZipFile(jar) as z:
            name = next((n for n in z.namelist() if n.startswith("META-INF/jars/mcforall-")), None)
            return z.read(name) if name else None
    except zipfile.BadZipFile:
        return None


def install(jars: list[Path], folder: Path) -> tuple[list[str], list[str]]:
    """Copy client jars into the mods folder of somebody's own game, over earlier builds of the same version. Returns their
    names, and those of other mods there that carry another runtime: the game loads only one, and then either may break."""
    if not folder.is_dir():
        raise McfaError("showcase", f"{folder} is not a folder", "give the mods folder of a Fabric game")
    for jar in jars:
        shutil.copyfile(jar, folder / jar.name)
    names, ours = [j.name for j in jars], {_runtime(j) for j in jars}
    old = [f.name for f in sorted(folder.glob("*.jar")) if f.name not in names and (_runtime(f) or next(iter(ours))) not in ours]
    return names, old
