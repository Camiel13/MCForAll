"""The hall: a world with nothing in it but a corridor, with a platform at its side for everything that has to be seen.

`mcfa lab start --world hall` makes it. A stand has a name, and whoever works with it needs no coordinates: `mcfa lab stand wolves --of wolf`, `mcfa lab shot wolves --stand wolves`.
The corridor runs along z, between x = -6 and 6. Side 1 is at positive x. Everything here that returns commands can be used without a game.
"""
import json
import math
import re
import shutil
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from .. import paths
from ..errors import McfaError
from . import lab

G = lab.GROUND
EDGE = 6                                               # the last block of the corridor, with a railing on it where no platform is
START, FIRST, SHORTEST = -34, 6, 40                    # where the corridor begins, the first place for a stand, and how far an empty hall goes
LARGEST = 32                                           # blocks from the middle of a platform to its side
HIGHEST = 64
WIDE = EDGE + 2 * LARGEST + 4                          # how far from the middle of the corridor anything stands
WALL = 5                                               # how high the invisible walls are at least
TOOLS = "mcfa_tools"                                   # the data pack behind the signs at the entrance
STUDIO = 24                                            # the platform for portraits, at lab.middle()
VOLUME = 32768                                         # blocks that the game fills with one command
NAME = "mcfa_name"                                     # tag of the names in the air
BAD = ("Unknown", "Incorrect", "Expected", "Invalid", "Could not", "No such", "<--")
MISSING = ("There is no", "No MCForAll", "Nothing here")          # what `/mcfa` says of something that is not there


@dataclass
class Stand:
    """A platform next to the corridor. begin and length: the piece of the corridor that it takes. room: blocks from its middle to every side."""
    name: str
    side: int
    begin: int
    length: int
    room: int
    height: float = 4

    @property
    def z(self) -> int:
        return self.begin + self.length // 2

    @property
    def x(self) -> int:
        return self.side * (EDGE + 1 + self.room)

    @property
    def middle(self) -> tuple:
        return self.x + 0.5, G, self.z + 0.5

    @property
    def yaw(self) -> int:
        """Which way something on it looks at the corridor."""
        return 90 * self.side

    def run(self, command: str) -> str:
        """The command as seen from the middle of the stand: ~ ~ ~ is there on the ground, and ^ ^ ^1 goes to the corridor."""
        x, y, z = self.middle
        return f"execute positioned {x} {y} {z} rotated {self.yaw} 0 run {command.removeprefix('/')}"

    def camera(self, yaw: "float | None" = None, pitch: "float | None" = None) -> tuple:
        """Where the viewer has to be to see all of it: x y z yaw pitch. Without a direction: from the corridor, a little from above."""
        yaw, pitch = -self.yaw if yaw is None else yaw, 14 if pitch is None else pitch
        high = self.height + 1
        far = max(self.room + 1.5, high / 2 / math.tan(math.radians(35)) + 1.5)
        a, b = math.radians(yaw), math.radians(pitch)
        x, y, z = self.middle
        return (round(x + math.sin(a) * math.cos(b) * far, 3), round(y + high / 2 + math.sin(b) * far - 1.62, 3),
                round(z - math.cos(a) * math.cos(b) * far, 3), yaw, pitch)


# ---- commands that build ----

def text(value: str, **more) -> str:
    """A text in the data of a sign or a display, as this version of the game wants it."""
    if tuple(map(int, paths.VERSIONS["minecraft"].split("."))) >= (1, 21, 5):
        return json.dumps({"text": value, **more})
    if click := more.pop("click_event", None):
        more["clickEvent"] = {"action": click["action"], "value": click["command"]}
    return "'" + json.dumps({"text": value, **more}).replace("\\", "\\\\").replace("'", "\\'") + "'"


def title(x, y, z, value: str, scale: float = 2.5) -> str:
    """A name that hangs in the air and turns to whoever looks. Bedrock players do not see it."""
    return (f'summon minecraft:text_display {x} {y} {z} {{Tags:["{NAME}"],billboard:"vertical",alignment:"center",text:{text(value, bold=True, color="gold")},transformation:'
            f'{{translation:[0f,0f,0f],scale:[{scale}f,{scale}f,{scale}f],left_rotation:[0f,0f,0f,1f],right_rotation:[0f,0f,0f,1f]}}}}')


def fill(x1, y1, z1, x2, y2, z2, block: str) -> str:
    """y is counted from the ground."""
    return f"fill {x1} {G + y1} {z1} {x2} {G + y2} {z2} minecraft:{block}"


def empty(x1: int, z1: int, x2: int, z2: int, top: int) -> list[str]:
    """Nothing in this piece of the world, from its bottom to `top` blocks above the ground."""
    out, step = [], 32
    for x in range(x1, x2 + 1, step):
        for z in range(z1, z2 + 1, step):
            a, b = min(x + step - 1, x2), min(z + step - 1, z2)
            out += [fill(x, y, z, a, min(y + VOLUME // step ** 2 - 1, top), b, "air") for y in range(-4, top + 1, VOLUME // step ** 2)]
    return out


def load(z1: int, z2: int) -> list[str]:
    """Keep this piece loaded, or commands do nothing there while nobody is near."""
    return [f"forceload add {-WIDE} {z} {WIDE} {min(z + 31, z2)}" for z in range(z1, z2 + 1, 32)]


def corridor(z1: int, z2: int) -> list[str]:
    """This piece of the corridor, with a railing on both sides and an invisible wall behind it."""
    out = [*load(z1, z2), fill(-EDGE, -2, z1, EDGE, -2, z2, "deepslate_bricks"), fill(-EDGE, -1, z1, EDGE, -1, z2, "polished_deepslate"),
           fill(-4, -1, z1, 4, -1, z2, "polished_andesite"), fill(-1, -1, z1, 1, -1, z2, "smooth_stone")]
    out += [fill(x, 0, z1, x, 0, z2, "polished_deepslate_wall") for x in (-EDGE, EDGE)]
    out += [fill(x, 0, z1, x, WALL - 1, z2, "barrier") for x in (-EDGE - 1, EDGE + 1)]
    return out + [fill(x, -1, z, x, -1, z, "sea_lantern") for z in range(z1, z2 + 1) if z % 8 == 4 for x in (-5, 5)]


def across(z: int, block: str = "barrier") -> str:
    """The invisible wall at an end of the corridor; with "air" it goes away."""
    return fill(-EDGE - 1, 0, z, EDGE + 1, WALL - 1, z, block)


def platform(s: Stand) -> list[str]:
    """The floor of a stand with a light on its corners, a way in, two columns beside it and its name. Invisible walls keep everything on it."""
    r, x, z, near = s.room, s.x, s.z, s.side * EDGE
    out = [fill(x - r, -2, z - r, x + r, -2, z + r, "deepslate_bricks"), fill(x - r, -1, z - r, x + r, -1, z + r, "polished_deepslate"),
           fill(x - r + 1, -1, z - r + 1, x + r - 1, -1, z + r - 1, "smooth_stone"), fill(near, 0, z - r, near + s.side, WALL - 1, z + r, "air")]
    first, last, high = s.side * (EDGE + 1), s.side * (EDGE + 2 * r + 2), max(WALL, math.ceil(s.height) + 2) - 1
    out += [fill(first, 0, at, last, high, at, "barrier") for at in (z - r - 1, z + r + 1)] + [fill(last, 0, z - r - 1, last, high, z + r + 1, "barrier")]
    out += [fill(x + a, -1, z + b, x + a, -1, z + b, "sea_lantern") for a in (-r, r) for b in (-r, r)]
    for at in (s.begin, s.begin + s.length):
        out += [fill(near, 0, at, near, 3, at, "polished_deepslate"), fill(near, 4, at, near, 4, at, "lantern")]
    lines = [""]
    for w in s.name.replace("_", " ").split():         # for Bedrock players, who do not see the name in the air
        if lines[-1] and len(lines[-1]) + len(w) > 12:
            lines.append("")
        lines[-1] = f"{lines[-1]} {w}".strip()
    words = ",".join(text(line, bold=True, color="white") for line in (["", *lines] if len(lines) < 4 else lines + [""] * 4)[:4] + [""] * (3 - len(lines)))
    out.append(f"setblock {s.side * (EDGE - 1)} {G + 2} {s.begin} minecraft:spruce_wall_sign[facing={'west' if s.side > 0 else 'east'}]"
               f"{{is_waxed:1b,front_text:{{has_glowing_text:1b,messages:[{words}]}}}}")
    return [*out, title(s.x + 0.5, G + s.height + 1.2, s.z + 0.5, s.name)]


def away(s: Stand) -> list[str]:
    """Take a stand away, with everything on it. The railing comes back."""
    top, a, b = math.ceil(s.height) + 12, s.z - s.room - 1, s.z + s.room + 1
    x1, x2 = sorted((s.side * (EDGE + 1), s.side * (EDGE + 2 * s.room + 2)))
    end, near = s.begin + s.length, s.side * EDGE
    return [f"kill @e[type=!minecraft:player,x={x1},y={G - 4},z={a},dx={x2 - x1},dy={top + 4},dz={b - a}]", *empty(x1, a, x2, b, top),
            fill(s.side * 4, 0, s.begin, near, 4, end, "air"), fill(near, 0, s.begin, near, 0, end, "polished_deepslate_wall"),
            fill(near + s.side, 0, s.begin, near + s.side, WALL - 1, end, "barrier")]


def gate(name: str) -> list[str]:
    """Where a visitor begins."""
    out = [fill(-EDGE, 0, START, EDGE, 0, START, "polished_deepslate_wall"), across(START - 1)]
    for x in (-EDGE, EDGE):
        out += [fill(x, 0, 4, x, 6, 4, "polished_deepslate"), fill(x, 7, 4, x, 7, 4, "lantern")]
    return [*out, fill(-EDGE, 6, 4, EDGE, 6, 4, "polished_deepslate"), fill(-3, 5, 4, -3, 5, 4, "lantern[hanging=true]"), fill(3, 5, 4, 3, 5, 4, "lantern[hanging=true]"),
            title(0.5, G + 7.5, 4.5, name, 4)]


def sign(side: int, z: int, label: str, function: str, x: int = 4) -> str:
    """A sign next to the path that runs a function when somebody clicks on it. side: 1 is on the left when you walk, -1 right."""
    words, lines = label.replace("_", " ").split(), [""]
    for w in words:                                    # a line of a sign holds about 13 letters
        if lines[-1] and len(lines[-1]) + len(w) > 12:
            lines.append("")
        lines[-1] = f"{lines[-1]} {w}".strip()
    click = {"action": "run_command", "command": f"function {function}"}
    body = [text("▶", color="green", click_event=click), *(text(line, bold=True, color="white") for line in (lines + ["", "", ""])[:3])]
    return (f"setblock {x * side} {G} {z} minecraft:spruce_sign[rotation={4 if side > 0 else 12}]"
            f"{{is_waxed:1b,front_text:{{has_glowing_text:1b,messages:[{','.join(body)}]}}}}")


def _magic(**levels: int) -> str:
    """Enchantments of an item in a command, as this version of the game wants them."""
    new = tuple(map(int, paths.VERSIONS["minecraft"].split("."))) >= (1, 21, 5)
    each = ",".join(f'"minecraft:{k}":{v}' for k, v in levels.items())
    return f"[unbreakable={{}},enchantments={{{each}}}]" if new else f"[unbreakable={{}},enchantments={{levels:{{{each}}}}}]"


def tools() -> list[tuple]:
    """What the signs at the entrance do: (side, group, [(label, commands)]). @s is who clicks."""
    armor = [f"item replace entity @s armor.{where} with minecraft:netherite_{what}{_magic(protection=4, **more)}" for where, what, more in (
        ("head", "helmet", {"respiration": 3}), ("chest", "chestplate", {}), ("legs", "leggings", {}), ("feet", "boots", {"feather_falling": 4}))]
    foe = '{Tags:["mcfa_foe"],PersistenceRequired:1b}'
    return [
        (1, "Time and weather", [("Day", ["time set noon"]), ("Evening", ["time set 12600"]), ("Night", ["time set midnight"]), ("Dry", ["weather clear"]), ("Rain", ["weather rain"]),
                                 ("Thunder", ["weather thunder"])]),
        (1, "World", [("Slow motion", ["tick unfreeze", "tick rate 5"]), ("Freeze", ["tick freeze"]), ("Normal speed", ["tick unfreeze", "tick rate 20"]),
                      ("Blocks can break", ["gamerule mob_griefing true"]), ("Blocks stay whole", ["gamerule mob_griefing false"]),
                      ("Take drops away", ["kill @e[type=minecraft:item]", "kill @e[type=minecraft:experience_orb]"])]),
        (1, "Fight", [("Dummy", ['execute at @s run summon minecraft:husk ^ ^ ^3 {Tags:["mcfa_foe"],NoAI:1b,Silent:1b,PersistenceRequired:1b}']),
                      ("Four enemies", [f"execute at @s run summon minecraft:husk {at} {foe}" for at in ("~2 ~ ~4", "~-2 ~ ~4", "~2 ~ ~-4", "~-2 ~ ~-4")]),
                      ("Enemies away", ["kill @e[tag=mcfa_foe]"])]),
        (-1, "Gear", [("Netherite set", [*armor, f"give @s minecraft:netherite_sword{_magic(sharpness=5, sweeping_edge=3)}", "item replace entity @s weapon.offhand with minecraft:shield[unbreakable={}]"]),
                      ("More weapons", [f"give @s minecraft:bow{_magic(power=5, infinity=1)}", f"give @s minecraft:crossbow{_magic(quick_charge=3)}", f"give @s minecraft:trident{_magic(loyalty=3)}",
                                        f"give @s minecraft:mace{_magic(density=5, wind_burst=1)}", "give @s minecraft:arrow 64", "give @s minecraft:wind_charge 64"]),
                      ("Food and totems", ["give @s minecraft:cooked_beef 64", "give @s minecraft:golden_apple 16", "give @s minecraft:enchanted_golden_apple 4", *["give @s minecraft:totem_of_undying"] * 3]),
                      ("Buckets", [f"give @s minecraft:{b}_bucket" for b in ("water", "lava", "powder_snow", "milk")]),
                      ("Tools", [f"give @s minecraft:netherite_pickaxe{_magic(efficiency=5)}", f"give @s minecraft:netherite_axe{_magic(efficiency=5)}", f"give @s minecraft:netherite_shovel{_magic(efficiency=5)}",
                                 "give @s minecraft:ender_pearl 16", "give @s minecraft:spyglass", "give @s minecraft:lead 4", "give @s minecraft:debug_stick"]),
                      ("Blocks", [f"give @s minecraft:{b} 64" for b in ("stone", "oak_planks", "glass", "torch", "tnt", "barrier")] + ["give @s minecraft:flint_and_steel"]),
                      ("Empty my bag", ["clear @s"])]),
        (-1, "You", [("Survival", ["gamemode survival @s"]), ("Creative", ["gamemode creative @s"]),
                     ("Heal", ["effect give @s minecraft:instant_health 1 10 true", "effect give @s minecraft:saturation 1 20 true"]),
                     ("Strong", ["effect give @s minecraft:strength 600 2", "effect give @s minecraft:resistance 600 2", "effect give @s minecraft:regeneration 600 1"]),
                     ("Night vision", ["effect give @s minecraft:night_vision 3600 0 true"]), ("Water breathing", ["effect give @s minecraft:water_breathing 3600 0 true"]),
                     ("No effects", ["effect clear @s"])]),
    ]


def entrance() -> tuple[dict, list[str]]:
    """The place behind the gate: signs with what helps while testing, and water to swim in. Returns the functions of the signs and the commands that build it."""
    functions, build, at = {}, [], {1: 2, -1: 2}
    for side, group, signs in tools():
        first = at[side]
        for label, commands in signs:
            name = re.sub(r"[^a-z]+", "_", label.lower())
            functions[name] = commands
            build.append(sign(side, at[side], label, f"{TOOLS}:{name}"))
            at[side] -= 1
        build.append(title(side * 5 + 0.5, G + 2, (first + at[side] + 1) / 2 + 0.5, group, 1.2))
        at[side] -= 1
    a, b = START + 2, START + 10
    build += [fill(-4, -4, a, 4, -1, b, "polished_deepslate"), fill(-3, -3, a + 1, 3, -1, b - 1, "water"), fill(-1, -4, a + 4, 1, -4, a + 4, "sea_lantern")]
    return functions, build


def write_pack(name: str, functions: dict) -> Path:
    """A data pack of functions in the world that runs. `reload` makes the game read it."""
    from .showcase import pack_format
    pack = lab.world_folder() / "datapacks" / name
    shutil.rmtree(pack, ignore_errors=True)
    folder = pack / "data" / name / "function"
    folder.mkdir(parents=True)
    (pack / "pack.mcmeta").write_text(json.dumps({"pack": {"description": "MCForAll lab", **pack_format()}}))
    for n, commands in functions.items():
        (folder / f"{n}.mcfunction").write_text("\n".join(lab.dialect(c, paths.VERSIONS["minecraft"]) for c in commands) + "\n")
    return pack


def studio() -> list[str]:
    """A platform far from the hall for `shot --of` and `compare`, which first take away everything around them."""
    x, z = lab.middle(lab.HALL)
    return [f"forceload add {x - STUDIO} {z - STUDIO} {x + STUDIO} {z + STUDIO}", fill(x - STUDIO, -1, z - STUDIO, x + STUDIO, -1, z + STUDIO, "smooth_stone")]


def spot(stands: list[Stand], length: int, first: int = FIRST) -> tuple[int, int]:
    """The side and the place nearest to the start where so much of the corridor is free."""
    best = []
    for side in (1, -1):
        at = first
        for s in sorted((s for s in stands if s.side == side), key=lambda s: s.begin):
            if at + length < s.begin:
                break
            at = max(at, s.begin + s.length + 1)
        best.append((at, -side))
    at, side = min(best)
    return -side, at


# ---- the hall of the running lab ----

def _file() -> Path:
    return lab.world_folder(lab.HALL) / "hall.json"


def _read() -> dict:
    f = _file()
    return json.loads(f.read_text()) if f.is_file() else {"end": SHORTEST, "first": FIRST, "stands": []}


def write(stands: list[Stand], end: int, first: int = FIRST) -> None:
    """Remember what stands there. first: where the next one can come."""
    _file().write_text(json.dumps({"end": end, "first": first, "stands": [asdict(s) for s in stands]}, indent=1))


def stands() -> list[Stand]:
    """What stands in the hall of the lab that runs."""
    if not lab.alive(lab.SERVER) or lab.world() != lab.HALL:
        raise McfaError("lab stand", "the lab does not run with the hall", "run `mcfa lab start --world hall`, or `mcfa lab restart --world hall` when it is on")
    return [Stand(**s) for s in _read()["stands"]]


def end() -> int:
    return _read()["end"]


def begin() -> None:
    """Build an empty hall in a new world."""
    functions, build = entrance()
    write_pack(TOOLS, functions)
    lab.command("reload", *corridor(START, SHORTEST), across(SHORTEST + 1), *gate("MCForAll"), *build, *studio(), f"setworldspawn 0 {G} 0", "gamerule respawn_radius 0", "gamerule immediate_respawn true")
    write([], SHORTEST)


def find(name: str) -> Stand:
    """The stand with this name."""
    there = stands()
    plain = name.lower().replace(" ", "_")
    for s in there:
        if s.name.lower().replace(" ", "_") == plain:
            return s
    raise McfaError("lab stand", f"there is no stand {name!r}", f"use one of: {', '.join(s.name for s in there)}" if there else f"make it with `mcfa lab stand {name}`")


def add(name: str, room: int = 5, height: float = 4) -> Stand:
    """Put a platform at the first free place. room: blocks from its middle to every side, 2 to 32. height: how high it has to be free, and what a photo shows."""
    if not re.fullmatch(r"[a-z0-9_]+", name):
        raise McfaError("lab stand", f"the name {name!r} is not possible", "use only small letters, digits and _")
    if not 2 <= room <= LARGEST:
        raise McfaError("lab stand", f"room {room} is not possible", f"use 2 to {LARGEST} blocks from the middle to every side")
    if not 1 <= height <= HIGHEST:
        raise McfaError("lab stand", f"height {height:g} is not possible", f"use 1 to {HIGHEST} blocks")
    there, about = stands(), _read()
    length = room * 2 + 3
    side, at = spot(there, length, about["first"])
    s = Stand(name, side, at, length, room, height)
    longer = [across(about["end"] + 1, "air"), *corridor(about["end"] + 1, at + length + 8), across(at + length + 9)] if at + length + 2 > about["end"] else []
    _done([*longer, *platform(s)])
    write([*there, s], max(about["end"], at + length + 8) if longer else about["end"], about["first"])
    return s


def remove(s: Stand) -> None:
    """Take a stand away. Its place is free for another."""
    _done(away(s))
    about = _read()
    write([x for x in stands() if x != s], about["end"], about["first"])


def clear(s: Stand) -> None:
    """Make a stand as new: only the empty platform."""
    _done([*away(s), *platform(s)])


@contextmanager
def no_names():
    """While this lasts, no name hangs in the air: it would be in the middle of a picture."""
    who = f"execute as @e[type=minecraft:text_display,tag={NAME}] run data modify entity @s view_range set value"
    lab.command(f"{who} 0f")
    try:
        yield
    finally:
        lab.command(f"{who} 1f")


def refused(answers: list[str]) -> list[str]:
    """The answers that say that the game did not take a command."""
    return [a for a in answers if any(b in a for b in BAD) and "No entity" not in a]


def _done(commands: list[str]) -> None:
    wrong = refused(lab.command(*commands))
    if wrong:
        raise McfaError("lab stand", f"the game did not build it: {wrong[0][:200]}", "see `mcfa lab log server`")
