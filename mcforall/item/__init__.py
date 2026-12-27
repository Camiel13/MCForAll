"""Items of your own: a wand, a horn, a sword, a bomb, a snack, a key. `mod.item(...)` makes one, with a picture from item.draw, a model or a .png.

What an item does is a list of `item.on(...)`: when something happens with it (used, hit, eaten, held), then an effect, a sound, damage, healing, a push, a
throw, a call for a creature, or all of those. A few together make a weapon or a spell of your own. Bedrock players get the same: the server does it.
"""
import math
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from PIL import Image

from ..behavior import Behavior, _deed, _names, _say, _shared, _something, _within
from ..errors import McfaError
from ..model.ir import Press, Wear

EVENTS = ("used", "hit", "eaten", "held", "worn", "struck", "pressed", "charged", "released", "blocked", "landed")
POSES = ("bow", "block", "spear", "horn", "spyglass", "brush", "drink", "none")
SLOTS = ("head", "chest", "legs", "feet")
PLACES = ("hand", "spot", "feet")
SIZES = (8, 64)
STATIONS = ("furnace", "blast_furnace", "smoker", "campfire")


@dataclass
class Recipe:
    """How players make it: rows of letters and what they stand for, or without rows the things to put together. how: "craft", "cook" (at each of `at`, `seconds` in a furnace), "cut" or "smith"."""
    rows: list
    what: dict
    count: int = 1
    how: str = "craft"
    at: tuple = ()
    seconds: float = 10
    xp: float = 0


@dataclass
class Picture:
    """A picture that is ready, square. art: (size, size, 4) uint8."""
    art: np.ndarray = field(repr=False)


def on(event: str, to: "str | None" = None, effect=None, at: "str | None" = None, ray=None, sound=None, damage: float = 0, heal: float = 0, burn: float = 0, inflict=(), push: float = 0, lift: float = 0,
       throw: "str | None" = None, speed: float = 24, summon: "str | None" = None, count: int = 1, most: int = 8, teleport: bool = False, run: "str | None" = None,
       reach: float = 24, radius: float = 0, spread: float = 0, cooldown: float = 0, every: float = 1, chance: float = 1.0, cost: "int | None" = None, when: "str | None" = None, add=None, set=None, say=None, earn: "str | None" = None, opens: "str | None" = None,
       after: float = 0, take=None, sneak: "bool | None" = None, against: "str | None" = None, fails=None) -> Behavior:
    """When something happens with the item, do something. Put as many of these in `does=[...]` as you like.

    event: "used" (right click, or a tap on Bedrock), "hit" (a blow with it hurts a creature), "eaten" (needs food=...), "held" (every `every` seconds in a hand);
    and with wear=...: "worn" (every `every` seconds on the body), "struck" (somebody hurts who wears it; "aim" is that one).
    With press=item.press(...): "pressed" (at once and then every `every` seconds, for as long as the button is held: a beam), "charged" (once, when it is full), "released" (the button is let go) and "blocked" (it held
    a blow back; "aim" is who gave it). after: seconds that the button has to be held before "pressed" or "released" counts. What "released" does is weaker when it was not full yet: damage, heal, burn, push, lift, speed
    and radius go along with how far it was, so an arrow from a bow that is half drawn flies half as fast; with `after` as long as `full` it is all or nothing.
    With throw=... or arrow=True: "landed" (what it threw, or shot, hits a creature or a block; "aim" is that creature or place, and radius= everyone around it).
    sneak: True only while the player sneaks, False only when not. against, for "used": only on a "block", a "creature" or in the "air", within reach of a hand. So one item can do several things.
    to: who it is for: "self", the player, or "aim": what the player looks at within `reach` blocks, a creature or a place, and after a hit whom it hit; without
    something there, nothing happens. Default: "aim" for "hit", for "struck" when it does not heal, and for what needs a target (ray, teleport, at="spot", damage or burn without radius), and "self" for the rest; the
    effect may come in its place, `on("used", fx.burst())`. radius: everyone else within so many blocks around that place instead.

    What it does, all that you give: effect: a name or `fx...`. at: where that comes out: the "hand", and it goes where the player looks; the "spot" that is
    aimed at, or the middle of whom it is for; or the "feet" of whom it is for, on the ground. Default: the hand when it is used, the spot when it aims, and the feet
    for "held", "worn", "eaten" and everything with a radius around the player or a blow. ray, for "aim": an effect that comes in a row from the hand to that place: a small
    `fx.burst(...)` becomes a beam. sound: a name or `sound...`.
    damage, heal: points, two for a heart. burn: seconds on fire. inflict: `("slowness", 5, 2)`, as in behavior.melee. push: blocks per second away from the player; for
    "self" where the player looks: a dash, and below 0 a jump back. lift: the same, straight up. throw: `count` of an entity from the hand, at `speed` blocks per
    second and up to `spread` degrees aside, and with "aim" in an arc that ends there: one of this mod, such as a bomb with behavior.body(), or "snowball", "arrow", "small_fireball", or "itself": the item flies away, with cost=1 to have one less (Bedrock players see a snowball). summon: `count`
    creatures at that place, while fewer than `most` are within 32 blocks; one that can be tamed or ridden is the player's. teleport: the player goes there.
    run: a command, as the player at that place, without output. When it is all that happens and it did nothing, as `execute unless ... run summon ...` can, it costs nothing and has no cooldown. With fails= that
    goes for all of this reaction: the command comes first, and when it does nothing the player reads this line and the rest does not happen: `on("used", run="execute unless ... run summon ...", cost=1, effect="flash",
    fails="Something is here already")`. fails: that line, also per language, or "" to say nothing. A function of the game counts as done, unless it says `return fail`.

    chance and cooldown (seconds) decide whether it goes on. cost: how much of the item it takes: one of the stack, or one use of something that `lasts`
    (default: 1 when it lasts, else 0). when, add, set: a condition on numbers of the player, their team or the server, and what changes in those: `on("used", add="score.casts")`,
    `on("used", summon="golem", when="world.bosses>=2")`. say: a line in the chat of the player. earn: an advancement for them. opens: a screen of `mod.menu`. take: another item that it uses up, `"arrow"` or `("arrow", 2)`; without it nothing happens. Nobody hurts their own tamed creatures with it.
    """
    where = "item.on"
    if event not in EVENTS:
        raise McfaError(where, f"there is no event {event!r}", f"use {', '.join(EVENTS)}")
    if effect is None and to is not None and not isinstance(to, str):          # on("used", fx.burst())
        to, effect = None, to
    to = to or ("aim" if event in ("hit", "landed") or event in ("struck", "blocked") and not heal or teleport or ray is not None or at == "spot" or (damage or burn) and not radius else "self")
    if to not in ("self", "aim"):
        raise McfaError(where, f"to={to!r} is not known", 'use "self" or "aim"')
    _something(where, f"on {event!r}", effect, ray, sound, damage, heal, burn, inflict, push, lift, throw, summon, teleport, run, add, set, say, earn, opens, ways="effect, ray, sound, damage, heal, burn, inflict, push, lift, throw, summon, teleport, run, add, set, say, earn or opens")
    round_it = radius and (to == "self" or event in ("hit", "struck", "blocked"))
    at = at or ("spot" if event == "landed" else "feet" if round_it or event in ("held", "eaten", "worn") and to == "self" else "spot" if to == "aim" else "hand")
    if at not in PLACES:
        raise McfaError(where, f"at={at!r} is not known", f"use {', '.join(PLACES)}")
    for name, value, low, high in (("reach", reach, 1, 128), ("cooldown", cooldown, 0, 3600), ("after", after, 0, 60), ("every", every, 0.05, 3600), ("chance", chance, 0, 1), ("cost", cost or 0, 0, 64)):
        _within(where, name, value, low, high)
    if after and event not in ("pressed", "released"):
        raise McfaError(where, f"after={after!r} says nothing for {event!r}", 'use it with "pressed" or "released"')
    if against not in (None, "block", "creature", "air") or against and event != "used":
        raise McfaError(where, f"against={against!r} is not possible for {event!r}", 'use "block", "creature" or "air", with "used"')
    if take is not None:
        name, n = (take, 1) if isinstance(take, str) else take if isinstance(take, (tuple, list)) and len(take) == 2 else (None, 0)
        if not isinstance(name, str) or name[:1] == "#" or not isinstance(n, int) or not 1 <= n <= 64:
            raise McfaError(where, f"take={take!r} is not possible", 'use the name of an item, or a name and how many: ("arrow", 2)')
        take = [_names(where, name, own=True)[0], n]
    if damage and to == "self" and not radius:
        raise McfaError(where, "damage with to='self' would hurt the player who holds it", 'use to="aim", or a radius for everyone around the player')
    if (teleport or ray is not None) and to != "aim":
        raise McfaError(where, f"{'teleport' if teleport else 'ray'} needs a place to go to", 'use to="aim"')
    throw = "mcforall:itself" if throw == "itself" else throw
    if fails is not None and not run:
        raise McfaError(where, "fails is for when the command does nothing, and there is no run=", "give the command as well, or leave out fails")
    return _deed(where, "mcforall:item", {"event": event, "to": to, "reach": reach, "cooldown": cooldown, "every": every, "chance": chance, "cost": cost, "after": after, "take": take, "sneak": sneak, "against": against, **({} if fails is None else {"fails": fails and _say(where, fails)}), **_shared(where, when, add, set, True, say, earn, opens)},
                effect, at, ray, sound, damage, heal, burn, inflict, push, lift, throw, speed, spread, summon, count, most, teleport, run, radius)


def press(pose: str = "bow", full: float = 1.0, guard: float = 0, looks=()) -> Press:
    """For an item whose button is held down, `mod.item(press=item.press("bow", full=1.2))`: a bow that is drawn, a staff that charges, a shield, a beam that goes on. What happens then says
    `item.on` with "pressed", "charged", "released" and "blocked". Meanwhile the player walks slowly, as with a bow of the game.

    pose: how they hold it: "bow", "block" (a shield), "spear" (over the shoulder), "horn" (at the mouth), "spyglass" (at the eye, which sees far), "brush", "drink" or "none". full: seconds until it is charged.
    guard: how much of a blow from the front it takes away while the button is held, 0 to 1; 1 is all, as a shield of the game. looks: pictures that it has one after the other while it charges, as those of the item:
    `looks=[drawn_a_little, drawn_half, drawn]`; Java players see them from 1.21.4. Bedrock players see the pose and always the first picture."""
    where = "item.press"
    if pose not in POSES:
        raise McfaError(where, f"pose={pose!r} is not known", f"use one of {', '.join(POSES)}")
    if not isinstance(looks, (list, tuple)):
        looks = [looks]
    return Press(pose, _within(where, "full", full, 0.05, 60), _within(where, "guard", guard, 0, 1), list(looks))


def wear(slot: str, look=None, armor: float = 0, tough: float = 0, steady: float = 0, speed: float = 0, health: float = 0, cover: "float | None" = None, face: bool = False) -> Wear:
    """What somebody puts on, for `mod.item(wear=...)`: armor, a hat, boots, a mask. Players use it, and so do creatures of the game that wear things, such as a zombie.

    slot: "head", "chest", "legs" or "feet". look: a material for what goes around the body, `mat.metal("#8a93a0")`, or {"body": ..., "arms": ...} for the chest and
    {"belt": ..., "legs": ...} for the legs. Without it, and only for the head, the item itself is on the head, with the shape of the Model that is its picture: a hat, horns, a crown.
    Build that around the head: (0, 0, 0) is the middle of the neck, the head is 8 pixels wide, high and deep, and looks to -Z.
    armor: points (iron: head 2, chest 6, legs 5, feet 2), tough: against hard blows (diamond has 2 each). steady: share of a push that it takes away, 0 to 1.
    speed: how much faster somebody walks, 0.1 is a tenth, and below 0 slower. health: points more. cover: how much of the arms, legs or feet it covers, 0 to 1.
    face: a helmet of a material also covers the face. With `lasts` blows wear it down. On 1.21.1 only what is on the head is seen; the rest does protect.
    """
    where = "item.wear"
    if slot not in SLOTS:
        raise McfaError(where, f"there is no place {slot!r} on a body", f"use {', '.join(SLOTS)}")
    for name, value, low, high in (("armor", armor, 0, 30), ("tough", tough, 0, 20), ("steady", steady, 0, 1), ("speed", speed, -0.9, 5), ("health", health, -19, 1000), ("cover", cover or 0, 0, 1)):
        _within(where, name, value, low, high)
    if look is None and slot != "head":
        raise McfaError(where, f"nobody sees what it is on the {slot}", 'give a material: item.wear("chest", mat.metal("#8a93a0"))')
    return Wear(slot, armor, tough, steady, speed, health, None if look is None else _skin(where, slot, look, cover, face))


# Per slot: name in `look`, part of a body, and how much of its length it takes, from the top or from below
WORN = {"head": (("head", "head", 8, True),), "chest": (("body", "body", 12, True), ("arms", "arm", 6, True)), "legs": (("belt", "body", 4, False), ("legs", "leg", 9, True)),
        "feet": (("feet", "leg", 5, False),)}


def _skin(where: str, slot: str, look, cover: "float | None", face: bool) -> np.ndarray:
    """What is worn, painted on the parts of a body, with the same light as on a model."""
    from ..export.held import PLACES, skin
    from ..model.builder import Model
    names = [n for n, *_ in WORN[slot]]
    if not isinstance(look, dict):
        look = dict.fromkeys(names, look)
    if wrong := set(look) - set(names) or not look:
        raise McfaError(where, f"look={wrong or look!r} does not fit on the {slot}", f"give a material, or one for {' and '.join(names)}")
    out = {}
    density = 1
    for name, part, tall, top in WORN[slot]:
        if name not in look:
            continue
        w, whole, d = PLACES[part][1]
        if cover is not None and name not in ("body", "belt", "head"):
            tall = max(1, round(cover * whole))
        m = Model(f"worn {name}")
        density = min(4, max(1, round(m.density)))
        m.density = density
        m.bone(name, (0, 0, 0)).box((w, tall, d), look[name], center=(0, tall / 2, 0))
        made = m.bake()
        arts = {}
        for side, (u, v, tw, th) in made.bones[0].cubes[0].uv.items():
            art = made.texture[v:v + th, min(u, u + tw):max(u, u + tw)]
            arts[side] = (art if tw > 0 else art[:, ::-1]).copy()
        if part == "head" and not face:                # the face stays free
            n = density
            arts["north"][3 * n:, n:-n] = 0
        if tall < whole:                               # nothing where it is open
            arts.pop("down" if top else "up", None)
        out[part] = (0 if top else whole - tall, arts)
    return skin(out, density)


def recipe(*rows, count: int = 1, **what) -> Recipe:
    """How players make it at a crafting table, for `mod.item(recipe=...)`. Rows of letters, a space is empty: `item.recipe(" E", "S ", E="ender_pearl", S="stick")`,
    or without letters just what goes together: `item.recipe("honey_bottle", "blaze_powder")`. Names of the game, of other items of this mod (`"gem"`), or tags such as "#planks". count: how many come out.
    rows: one to three rows of characters, a space for an empty place."""
    where = "item.recipe"
    if not rows or not all(isinstance(r, str) and r for r in rows) or not 1 <= count <= 64:
        raise McfaError(where, f"{rows!r}, count={count!r} is not a recipe", 'write for example item.recipe(" E", "S ", E="ender_pearl", S="stick")')
    if not what:
        if len(rows) > 9:
            raise McfaError(where, f"{len(rows)} things do not fit on a crafting table", "use 9 at most")
        return Recipe([], {str(i): _names(where, r, own=True)[0] for i, r in enumerate(rows)}, count)
    width = max(map(len, rows))
    if len(rows) > 3 or width > 3:
        raise McfaError(where, "it is larger than a crafting table", "use 3 rows of 3 letters at most")
    used = {c for r in rows for c in r} - {" "}
    if used != set(what):
        raise McfaError(where, f"the letters in the rows are {', '.join(sorted(used))}, and {', '.join(sorted(what))} have a meaning", "give every letter in the rows a meaning, and no others")
    return Recipe([r.ljust(width) for r in rows], {k: _names(where, v, own=True)[0] for k, v in sorted(what.items())}, count)


def cooked(what: str, at="furnace", seconds: float = 10, xp: float = 0.35) -> Recipe:
    """A recipe with fire, for `mod.item(recipe=...)` and `mod.recipe`: `item.cooked("raw_ham", at=["furnace", "smoker", "campfire"])`. For Bedrock players too.

    what: goes in, one thing at a time: an item of the game or of this mod, or a tag such as "#logs". at: one or more of "furnace", "blast_furnace", "smoker" and "campfire"; the game has ores in the first two and food in all but the
    second. seconds: in a furnace; a blast furnace and a smoker take half of it, a campfire three times as long. xp: experience for each."""
    where, places = "item.cooked", (at,) if isinstance(at, str) else tuple(at)
    if not places or set(places) - set(STATIONS) or len(set(places)) != len(places):
        raise McfaError(where, f"at={at!r} is not possible", f"use one or more of {', '.join(STATIONS)}")
    return Recipe([], {"0": _one(where, what)}, how="cook", at=places, seconds=_within(where, "seconds", seconds, 0.1, 1600), xp=_within(where, "xp", xp, 0, 100))


def cut(what: str, count: int = 1) -> Recipe:
    """A recipe for the stonecutter: `mod.block("marble_tile", ..., recipe=item.cut("marble", count=2))`. what: goes in, one at a time: a name or a tag. count: how many come out.

    Bedrock players can cut what is of the game, but nothing that is of this mod: their game is told that it is another item. Give those an `item.recipe` beside it."""
    if not isinstance(count, int) or not 1 <= count <= 64:
        raise McfaError("item.cut", f"count={count!r} is not possible", "use 1 to 64")
    return Recipe([], {"0": _one("item.cut", what)}, count, "cut")


def smithed(what: str, add: str, template: str = "netherite_upgrade_smithing_template") -> Recipe:
    """A recipe for the smithing table, which makes something better and keeps its enchantments and its name: `item.smithed("ember_sword", "netherite_ingot")`.

    what: becomes the new item. add: goes with it. template: lies in the first place and is used up. All three are a name of the game or of this mod, or a tag.

    Bedrock players cannot do this: their game never hears of the recipe. Give them an `item.recipe` beside it, which does not keep enchantments."""
    where = "item.smithed"
    return Recipe([], {"template": _one(where, template), "base": _one(where, what), "addition": _one(where, add)}, how="smith")


def _one(where: str, name) -> str:
    if not isinstance(name, str):
        raise McfaError(where, f"{name!r} is not one item", "give one name, or a tag such as \"#logs\"; for something else write another recipe")
    return _names(where, name, own=True)[0]


def _recipes(where: str, given) -> list:
    """What recipe= was given: one or more."""
    all_ = [] if given is None else [given] if isinstance(given, Recipe) else list(given) if isinstance(given, (list, tuple)) else [given]
    if wrong := next((x for x in all_ if not isinstance(x, Recipe)), None):
        raise McfaError(where, f"recipe={wrong!r} is not a recipe", 'use item.recipe(" E", "S ", E="ender_pearl", S="stick"), item.cooked(...), item.cut(...) or item.smithed(...), or a list of them')
    return all_


def draw(*rows, light: float = 0.35, edge: float = 0.4, grain: float = 0.08, size: "int | None" = None, **colors) -> Picture:
    """A picture from rows of characters, with the light, the outline and the few colors of the pictures of the game: `item.draw("..RR", ".RR.", "S...", S="#8a6038", R="#d03018")`.

    "." and a space are empty; every other character has its color in `colors`. A tool goes from its handle at the bottom left to its top at the top right. Pictures of the game are 16 by 16, and
    so is this: 16 rows are taken as they are, and 8 or fewer get twice as many pixels, with round corners. For shapes instead of letters, with real materials, see `art`.
    light: how much the upper left is brighter, and the lower right darker. edge: how dark the outline is. grain: small differences between pixels. 0 for all three leaves the colors as they are.
    size: 8, 16, 32 or 64 pixels, when it should be another than follows from the rows.
    """
    from ..model.mat import rgb
    from .art import _relief
    where = "item.draw"
    if len(rows) == 1 and isinstance(rows[0], (list, tuple)):
        rows = tuple(rows[0])
    side = max([len(rows), *map(len, rows)], default=0)
    if not rows or side > SIZES[1] or not all(isinstance(r, str) for r in rows):
        raise McfaError(where, "that is not a picture", f"give 1 to {SIZES[1]} rows of characters")
    letters = sorted({c for r in rows for c in r} - {".", " "})
    if missing := sorted(set(letters) - set(colors)):
        raise McfaError(where, f"{', '.join(missing)} has no color", f'add {missing[0]}="#c04020"')
    whole = size or next((n for n in (16, 32, 64) if n >= side), 64)
    if whole not in (8, 16, 32, 64) or whole < side:
        raise McfaError(where, f"size={size!r} is not possible", f"use one of 8, 16, 32 or 64, and at least {side} for these rows")
    grid = np.full((side, side), -1)
    top, left = (side - len(rows)) // 2, (side - max(map(len, rows))) // 2
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            grid[y + top, x + left] = letters.index(c) if c in letters else -1
    plain = not (light or edge or grain)
    while len(grid) * 2 <= whole:
        grid = np.repeat(np.repeat(grid, 2, 0), 2, 1) if plain else _finer(grid)
    art, at = np.full((whole, whole), -1), (whole - len(grid)) // 2
    art[at:at + len(grid), at:at + len(grid)] = grid
    paint = np.array([rgb(colors[c]) for c in letters]).reshape(-1, 3)
    if plain:
        return Picture(np.dstack([np.where((art >= 0)[..., None], paint[art], 0), np.where(art >= 0, 255, 0)]).astype(np.uint8))
    return Picture(_relief(art, paint, light / 0.35, edge / 0.4, grain / 0.08))


def _finer(grid: np.ndarray) -> np.ndarray:
    """Twice as many pixels, in which slanting lines are no stairs: a corner takes the color of its two neighbors when those are the same (Scale2x)."""
    p = np.pad(grid, 1, mode="constant", constant_values=-1)
    up, down, left, right, here = p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:], grid
    out = np.repeat(np.repeat(grid, 2, 0), 2, 1)
    apart = (up != down) & (left != right)
    lone = (up != here) & (down != here) & (left != here) & (right != here)      # a dot stays a dot
    for (j, i), (a, b) in {(0, 0): (left, up), (0, 1): (up, right), (1, 0): (left, down), (1, 1): (down, right)}.items():
        out[j::2, i::2] = np.where(apart & (a == b) & ~lone, a, here)
    return out


def _drawn(picture):
    """Shapes of `art` as the picture that they make; everything else as it is."""
    return picture.picture() if hasattr(picture, "layers") else picture


def _picture(where: str, picture, tool: bool, root: "Path | None") -> tuple:
    """(size, size, 4) uint8 of whatever was given as the picture of an item, and its model or None."""
    from ..model.builder import Model
    picture = _drawn(picture)
    if isinstance(picture, Picture):
        return picture.art, None
    if isinstance(picture, Model):
        from ..export.icon import still
        whole = picture.bake()
        return still(whole, roll=45 if tool else 0), whole
    if hasattr(picture, "pivot"):                      # a bone: that part of its model, with what hangs on it
        from ..export.icon import still
        whole, part = picture.model.bake(), {picture.name}
        for bone in whole.bones:
            part |= {bone.name} if bone.parent in part else set()
        if not any(bone.cubes for bone in whole.bones if bone.name in part):
            raise McfaError(where, f"bone {picture.name!r} has no boxes, so there is nothing to see", "give a bone with boxes on it or below it")
        whole = replace(whole, bones=[bone if bone.name in part else replace(bone, cubes=[]) for bone in whole.bones])
        return still(whole, roll=45 if tool else 0), whole
    if isinstance(picture, (str, Path)):
        path = Path(root or ".") / picture
        if not path.is_file():
            raise McfaError(where, f"picture {str(picture)!r} does not exist", "give the path of a .png from the folder of the project, item.draw(...) or a model")
        with Image.open(path) as image:
            if image.width != image.height or not SIZES[0] <= image.width <= SIZES[1] or not math.log2(image.width).is_integer():
                raise McfaError(where, f"picture {str(picture)!r} is {image.width}x{image.height} pixels", "make it square: 16, 32 or 64 pixels")
            return np.asarray(image.convert("RGBA")), None
    raise McfaError(where, f"{picture!r} is not a picture", "use shapes of art, item.draw(...), a Model, or the path of a .png")


__all__ = ["Picture", "Recipe", "cooked", "cut", "draw", "on", "press", "recipe", "smithed", "wear"]
