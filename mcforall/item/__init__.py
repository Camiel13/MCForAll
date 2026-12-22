"""Items of your own: a wand, a horn, a sword, a bomb, a snack, a key. `mod.item(...)` makes one, with a picture from item.draw, a model or a .png.

What an item does is a list of `item.on(...)`: when something happens with it (used, hit, eaten, held), then an effect, a sound, damage, healing, a push, a
throw, a call for a creature, or all of those. A few together make a weapon or a spell of your own. Bedrock players get the same: the server does it.
"""
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from ..behavior import Behavior, _inflict, _names
from ..errors import McfaError

EVENTS = ("used", "hit", "eaten", "held")
PLACES = ("hand", "spot", "feet")
SIZES = (8, 64)


@dataclass
class Recipe:
    """How players make it: rows of letters and what they stand for, or without rows the things to put together."""
    rows: list
    what: dict
    count: int = 1


@dataclass
class Picture:
    """A picture that is ready, square. art: (size, size, 4) uint8."""
    art: np.ndarray = field(repr=False)


def on(event: str, to: "str | None" = None, effect=None, at: "str | None" = None, ray=None, sound=None, damage: float = 0, heal: float = 0, burn: float = 0, inflict=(), push: float = 0, lift: float = 0,
       throw: "str | None" = None, speed: float = 24, summon: "str | None" = None, count: int = 1, most: int = 8, teleport: bool = False, run: "str | None" = None,
       reach: float = 24, radius: float = 0, spread: float = 0, cooldown: float = 0, every: float = 1, chance: float = 1.0, cost: "int | None" = None) -> Behavior:
    """When something happens with the item, do something. Put as many of these in `does=[...]` as you like.

    event: "used" (right click, or a tap on Bedrock), "hit" (a blow with it hurts a creature), "eaten" (needs food=...), "held" (every `every` seconds in a hand).
    to: who it is for: "self", the player, or "aim": what the player looks at within `reach` blocks, a creature or a place, and after a hit whom it hit; without
    something there, nothing happens. Default: "aim" for "hit" and for what needs a target (ray, teleport, at="spot", damage or burn without radius), and "self" for the rest; the
    effect may come in its place, `on("used", fx.burst())`. radius: everyone else within so many blocks around that place instead.

    What it does, all that you give: effect: a name or `fx...`. at: where that comes out: the "hand", and it goes where the player looks; the "spot" that is
    aimed at, or the middle of whom it is for; or the "feet" of whom it is for, on the ground. Default: the hand when it is used, the spot when it aims, and the feet
    for "held", "eaten" and everything with a radius around the player or a blow. ray, for "aim": an effect that comes in a row from the hand to that place: a small
    `fx.burst(...)` becomes a beam. sound: a name or `sound...`.
    damage, heal: points, two for a heart. burn: seconds on fire. inflict: `("slowness", 5, 2)`, as in behavior.melee. push: blocks per second away from the player; for
    "self" where the player looks: a dash, and below 0 a jump back. lift: the same, straight up. throw: `count` of an entity from the hand, at `speed` blocks per
    second and up to `spread` degrees aside: one of this mod, such as a bomb with behavior.body(), or "snowball", "arrow", "small_fireball". summon: `count`
    creatures at that place, while fewer than `most` are within 32 blocks; one that can be tamed or ridden is the player's. teleport: the player goes there.
    run: a command, as the player at that place, without output.

    chance and cooldown (seconds) decide whether it goes on. cost: how much of the item it takes: one of the stack, or one use of something that `lasts`
    (default: 1 when it lasts, else 0). Nobody hurts their own tamed creatures with it.
    """
    where = "item.on"
    if event not in EVENTS:
        raise McfaError(where, f"there is no event {event!r}", f"use {', '.join(EVENTS)}")
    if effect is None and to is not None and not isinstance(to, str):          # on("used", fx.burst())
        to, effect = None, to
    to = to or ("aim" if event == "hit" or teleport or ray is not None or at == "spot" or (damage or burn) and not radius else "self")
    if to not in ("self", "aim"):
        raise McfaError(where, f"to={to!r} is not known", 'use "self" or "aim"')
    if not (effect is not None or ray is not None or sound is not None or damage or heal or burn or inflict or push or lift or throw or summon or teleport or run):
        raise McfaError(where, f"nothing happens on {event!r}", "give effect, ray, sound, damage, heal, burn, inflict, push, lift, throw, summon, teleport or run")
    round_it = radius and (to == "self" or event == "hit")
    at = at or ("feet" if round_it or event in ("held", "eaten") and to == "self" else "spot" if to == "aim" else "hand")
    if at not in PLACES:
        raise McfaError(where, f"at={at!r} is not known", f"use {', '.join(PLACES)}")
    for name, value, low, high in (("damage", damage, 0, 1000), ("heal", heal, 0, 1000), ("burn", burn, 0, 600), ("push", push, -100, 100), ("lift", lift, -100, 100),
                                   ("speed", speed, 0, 200), ("reach", reach, 1, 128), ("radius", radius, 0, 32), ("spread", spread, 0, 90), ("cooldown", cooldown, 0, 3600),
                                   ("every", every, 0.05, 3600), ("chance", chance, 0, 1), ("count", count, 1, 32), ("most", most, 1, 64), ("cost", cost or 0, 0, 64)):
        if not isinstance(value, (int, float)) or not low <= value <= high:
            raise McfaError(where, f"{name}={value!r} is not possible", f"use a number from {low} to {high}")
    if damage and to == "self" and not radius:
        raise McfaError(where, "damage with to='self' would hurt the player who holds it", 'use to="aim", or a radius for everyone around the player')
    if (teleport or ray is not None) and to != "aim":
        raise McfaError(where, f"{'teleport' if teleport else 'ray'} needs a place to go to", 'use to="aim"')
    return Behavior("mcforall:item", {
        "event": event, "to": to, "effect": effect, "at": at, "ray": ray, "sound": sound, "damage": damage, "heal": heal, "burn": burn, "inflict": _inflict(where, inflict),
        "push": push, "lift": lift, "throw": throw and _names(where, throw, own=True)[0], "speed": speed, "summon": summon and _names(where, summon, own=True)[0],
        "count": count, "most": most, "teleport": bool(teleport), "run": run and run.lstrip("/"), "reach": reach, "radius": radius, "spread": spread,
        "cooldown": cooldown, "every": every, "chance": chance, "cost": cost}, effects=("effect", "ray"), sounds=("sound",), kinds=("throw", "summon"))


def recipe(*rows, count: int = 1, **what) -> Recipe:
    """How players make it at a crafting table, for `mod.item(recipe=...)`. Rows of letters, a space is empty: `item.recipe(" E", "S ", E="ender_pearl", S="stick")`,
    or without letters just what goes together: `item.recipe("honey_bottle", "blaze_powder")`. Names of the game, or tags such as "#planks". count: how many come out."""
    where = "item.recipe"
    if not rows or not all(isinstance(r, str) and r for r in rows) or not 1 <= count <= 64:
        raise McfaError(where, f"{rows!r}, count={count!r} is not a recipe", 'write for example item.recipe(" E", "S ", E="ender_pearl", S="stick")')
    if not what:
        if len(rows) > 9:
            raise McfaError(where, f"{len(rows)} things do not fit on a crafting table", "use 9 at most")
        return Recipe([], {str(i): _names(where, r)[0] for i, r in enumerate(rows)}, count)
    width = max(map(len, rows))
    if len(rows) > 3 or width > 3:
        raise McfaError(where, "it is larger than a crafting table", "use 3 rows of 3 letters at most")
    used = {c for r in rows for c in r} - {" "}
    if used != set(what):
        raise McfaError(where, f"the letters in the rows are {', '.join(sorted(used))}, and {', '.join(sorted(what))} have a meaning", "give every letter in the rows a meaning, and no others")
    return Recipe([r.ljust(width) for r in rows], {k: _names(where, v)[0] for k, v in sorted(what.items())}, count)


def draw(*rows, light: float = 0.35, edge: float = 0.4, grain: float = 0.08, **colors) -> Picture:
    """A picture from rows of characters, with the light of the pictures of the game: `item.draw("..RR", ".RR.", "S...", S="#8a6038", R="#d03018")`.

    "." and a space are empty; every other character has its color in `colors`. Eight to 16 rows look like the game, up to 64 is possible. A tool goes from its handle at the
    bottom left to its top at the top right. light: how much brighter the upper left side of every patch of color is, and darker the lower right. edge: how much
    darker the outline is. grain: small differences between texels. 0 for all three leaves the colors as they are.
    """
    from ..model.mat import rgb
    where = "item.draw"
    if len(rows) == 1 and isinstance(rows[0], (list, tuple)):
        rows = tuple(rows[0])
    size = max([len(rows), *map(len, rows)], default=0)
    if not rows or size > SIZES[1] or not all(isinstance(r, str) for r in rows):
        raise McfaError(where, "that is not a picture", f"give 1 to {SIZES[1]} rows of characters")
    letters = {c for r in rows for c in r} - {".", " "}
    if missing := sorted(letters - set(colors)):
        raise McfaError(where, f"{', '.join(missing)} has no color", f'add {missing[0]}="#c04020"')
    grid = np.full((size + 2, size + 2), " ")
    top, left = (size - len(rows)) // 2, (size - max(map(len, rows))) // 2
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            grid[y + top + 1, x + left + 1] = " " if c == "." else c
    here, out = grid[1:-1, 1:-1], np.zeros((size, size, 4), np.uint8)
    there = here != " "
    up, down = [(grid[1 + dy:size + 1 + dy, 1 + dx:size + 1 + dx] != here).astype(float) for dy, dx in ((-1, 0), (1, 0))]
    before, after = [(grid[1 + dy:size + 1 + dy, 1 + dx:size + 1 + dx] != here).astype(float) for dy, dx in ((0, -1), (0, 1))]
    outside = np.minimum(1, sum((grid[1 + dy:size + 1 + dy, 1 + dx:size + 1 + dx] == " ").astype(float) for dy, dx in ((1, 0), (0, 1))))
    shade = 1 + light * 0.5 * (up + before - down - after) - edge * outside * 0.6
    rng = np.random.default_rng(size * 1000 + int(there.sum()))
    shade = shade * (1 + grain * (rng.random((size, size)) * 2 - 1))
    for letter in sorted(letters):
        mask = here == letter
        out[mask, :3] = np.clip(np.array(rgb(colors[letter]))[None] * np.clip(shade[mask], 0.25, 1.6)[:, None], 0, 255)
        out[mask, 3] = 255
    return Picture(_square(where, out))


def _square(where: str, art: np.ndarray) -> np.ndarray:
    """At least 8 and a whole number of texels per pixel of the game when that is possible: a small drawing gets an empty rim."""
    size = max(len(art), SIZES[0])
    size = next((n for n in (8, 16, 32, 64) if n >= size), size)
    out, at = np.zeros((size, size, 4), np.uint8), (size - len(art)) // 2
    out[at:at + len(art), at:at + len(art)] = art
    return out


def _picture(where: str, picture, tool: bool, root: "Path | None") -> np.ndarray:
    """(size, size, 4) uint8 of whatever was given as the picture of an item."""
    from ..model.builder import Model
    if isinstance(picture, Picture):
        return picture.art
    if isinstance(picture, Model):
        from ..export.icon import still
        return still(picture.bake(), roll=45 if tool else 0)
    if isinstance(picture, (str, Path)):
        path = Path(root or ".") / picture
        if not path.is_file():
            raise McfaError(where, f"picture {str(picture)!r} does not exist", "give the path of a .png from the folder of the project, item.draw(...) or a model")
        with Image.open(path) as image:
            if image.width != image.height or not SIZES[0] <= image.width <= SIZES[1] or not math.log2(image.width).is_integer():
                raise McfaError(where, f"picture {str(picture)!r} is {image.width}x{image.height} pixels", "make it square: 16, 32 or 64 pixels")
            return np.asarray(image.convert("RGBA"))
    raise McfaError(where, f"{picture!r} is not a picture", "use item.draw(...), a Model, or the path of a .png")


__all__ = ["Picture", "Recipe", "draw", "on", "recipe"]
