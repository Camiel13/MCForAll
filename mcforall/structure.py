"""Things made of blocks that stand in the world by themselves: a ruin, a camp, a shrine, a dungeon with loot. `mod.structure` puts a Plan in new land.

A Plan is filled in with a few calls, one over the other: boxes, walls, balls, rows of letters. Positions are in blocks: x to the east, y up, z to the south, and the front of a building
looks north, as models do. The layer y=0 takes the place of the ground, and what has y=1 stands on it; y=-1 and below is under the ground. Blocks are names of the game, with their
state when that matters: "stone_bricks", "oak_stairs[facing=east]", "lantern[hanging=true]". None leaves what is there, "air" makes room.
"""
import copy
import math
import random
import re
from dataclasses import dataclass, field

from .errors import McfaError
from .model.ir import Drop

SIDES = ("north", "east", "south", "west")
MOST, WIDE = 112, 48                                                     # blocks: a piece may reach 7 chunks from where it begins, and a ball or a pillar of more than this is work for paste
WAYS = {**{s: SIDES[(i + 2) % 4] for i, s in enumerate(SIDES)}, "up": "down", "down": "up"}          # each side -> the one across from it
STEPS = {"north": (0, 0, -1), "east": (1, 0, 0), "south": (0, 0, 1), "west": (-1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0)}


@dataclass
class Chest:
    """A block with loot. rolls is part of the drops themselves: each has a chance."""
    block: str
    loot: list = field(default_factory=list)


@dataclass
class Door:
    """Where another room can stand against this one. leads: the rooms that come there, or None when it is only a way in. kind: only doors of the same kind fit."""
    facing: str
    leads: "str | None"
    kind: str
    block: str


def _block(where: str, block) -> "str | None":
    """The whole name of a block, with its state sorted, so that the same plan gives the same bytes."""
    if block is None:
        return None
    m = re.fullmatch(r"(?:([a-z0-9_.-]+):)?([a-z0-9_./-]+)(?:\[([a-z0-9_=, ]*)\])?", block) if isinstance(block, str) else None
    state = dict(p.strip().split("=", 1) for p in m[3].split(",") if "=" in p) if m and m[3] else {}
    if m is None or m[3] and len(state) != len([p for p in m[3].split(",") if p.strip()]):
        raise McfaError(where, f"{block!r} is not a block", 'use a name such as "stone_bricks" or "oak_stairs[facing=east]"')
    return f"{m[1] or 'minecraft'}:{m[2]}" + (f"[{','.join(f'{k}={v}' for k, v in sorted(state.items()))}]" if state else "")


def state(block: str) -> tuple[str, dict]:
    """("minecraft:oak_stairs", {"facing": "east"}) of a whole name."""
    name, _, rest = block.partition("[")
    return name, dict(p.split("=") for p in rest.rstrip("]").split(",") if p)


def _whole(name: str, own: dict) -> str:
    return name + (f"[{','.join(f'{k}={v}' for k, v in sorted(own.items()))}]" if own else "")


def _moved(block: str, where) -> str:
    """The same block after a turn or in a mirror. where: north, east, south, west -> the side that it becomes."""
    name, own = state(block)
    out = {where.get(k, k): where.get(v, v) for k, v in own.items()}
    if own.get("axis") in ("x", "z") and where["north"] in ("east", "west"):
        out["axis"] = "z" if own["axis"] == "x" else "x"
    if "rotation" in own:                                                # signs and banners count sixteen steps from the south
        n = int(own["rotation"])
        quarter = SIDES.index(where["north"])
        out["rotation"] = str((-n if where["east"] != SIDES[(quarter + 1) % 4] else n) + 4 * quarter & 15)
    if where["east"] != SIDES[(SIDES.index(where["north"]) + 1) % 4]:    # a mirror: what goes around a corner goes around the other one
        out |= {k: {"left": "right", "right": "left"}.get(v, v) for k, v in out.items() if k in ("hinge", "type")}
        if "shape" in own:
            out["shape"] = re.sub("left|right", lambda m: "right" if m[0] == "left" else "left", out["shape"])
    return _whole(name, out)


class Plan:
    """What a structure is made of. Every call returns the plan, so they can go on one line. Later calls go over earlier ones."""

    def __init__(self):
        self.blocks: dict[tuple, str] = {}
        self.chests: dict[tuple, Chest] = {}
        self.entities: list[tuple] = []                                  # (name, (x, y, z), yaw)
        self.effects: list[tuple] = []                                   # (effect, (x, y, z), on)
        self.doors: dict[tuple, Door] = {}
        self.land = False                                                # each column of it lies on the ground, as a street
        self.named: set[str] = set()                                     # blocks that were asked for and may be nowhere

    def __repr__(self) -> str:
        return f"Plan({' x '.join(map(str, self.size()))}, {len(self.blocks)} blocks)"

    def size(self) -> tuple[int, int, int]:
        """How many blocks it goes from west to east, up, and from north to south."""
        low, high = self._bounds()
        return tuple(b - a + 1 for a, b in zip(low, high)) if self.blocks else (0, 0, 0)

    def _bounds(self):
        return (tuple(min(p[i] for p in self.blocks) for i in range(3)), tuple(max(p[i] for p in self.blocks) for i in range(3))) if self.blocks else ((0, 0, 0), (0, 0, 0))

    def _put(self, at: tuple, block: "str | None"):
        if block is not None:
            self.blocks[at] = block
            self.chests.pop(at, None)
            self.doors.pop(at, None)

    def set(self, at, block) -> "Plan":
        """One block, or the same block in a list of places."""
        name = _block("structure.Plan.set", block)
        for p in [at] if len(at) and isinstance(at[0], (int, float)) else at:
            self._put(_place("structure.Plan.set", p), name)
        return self

    def box(self, a, b, block, inside=None) -> "Plan":
        """Everything between two corners. inside: another block for what is not on the outside, such as "air" for a room. a, b: two corners across from each other, (x, y, z) each."""
        where = "structure.Plan.box"
        a, b, name, core = _place(where, a), _place(where, b), _block(where, block), _block(where, inside)
        low, high = [min(p) for p in zip(a, b)], [max(p) for p in zip(a, b)]
        for p in _between(low, high):
            deep = all(lo < v < hi for v, lo, hi in zip(p, low, high))
            self._put(p, core if inside is not None and deep else name)
        return self

    def walls(self, a, b, block) -> "Plan":
        """Only the four sides between two corners, without a floor and a roof. a, b: two corners across from each other, (x, y, z) each."""
        where = "structure.Plan.walls"
        a, b, name = _place(where, a), _place(where, b), _block(where, block)
        low, high = [min(p) for p in zip(a, b)], [max(p) for p in zip(a, b)]
        for p in _between(low, high):
            if p[0] in (low[0], high[0]) or p[2] in (low[2], high[2]):
                self._put(p, name)
        return self

    def ball(self, center, radius, block, inside=None) -> "Plan":
        """A ball or an egg, with one radius or (x, y, z). inside: another block for what is not on the outside, such as "air" for a dome."""
        where = "structure.Plan.ball"
        rx, ry, rz = (radius,) * 3 if isinstance(radius, (int, float)) else radius
        if min(rx, ry, rz) <= 0 or max(rx, ry, rz) > WIDE:
            raise McfaError(where, f"radius={radius!r} is not possible", f"use more than 0, up to {WIDE}")
        cx, cy, cz = center
        name, core = _block(where, block), _block(where, inside)

        def within(x, y, z, less=0.0):
            return min(rx, ry, rz) > less and ((x - cx) / (rx - less)) ** 2 + ((y - cy) / (ry - less)) ** 2 + ((z - cz) / (rz - less)) ** 2 <= 1
        for p in _between([math.floor(c - r) for c, r in zip(center, (rx, ry, rz))], [math.ceil(c + r) for c, r in zip(center, (rx, ry, rz))]):
            if within(*p):
                self._put(p, core if inside is not None and within(*p, less=1.0) else name)
        return self

    def pillar(self, bottom, height: int, block, radius: float = 0, top: "float | None" = None) -> "Plan":
        """A round pillar that stands up, or a cone. radius: 0 is one block; top: the radius at the top (default: the same). bottom: its lowest block, (x, y, z)."""
        where = "structure.Plan.pillar"
        x, y, z = _place(where, bottom)
        name, top = _block(where, block), radius if top is None else top
        if not 1 <= height <= WIDE or not 0 <= radius <= WIDE / 2 or not 0 <= top <= WIDE / 2:
            raise McfaError(where, f"height={height!r}, radius={radius!r}, top={top!r} is not possible", f"use a height of 1 to {WIDE}, and radii up to {WIDE // 2}")
        for k in range(height):
            r = radius + (top - radius) * (k / (height - 1) if height > 1 else 0)
            for dx, dz in ((i, j) for i in range(-math.ceil(r), math.ceil(r) + 1) for j in range(-math.ceil(r), math.ceil(r) + 1)):
                if math.hypot(dx, dz) <= r + 0.3:
                    self._put((x + dx, y + k, z + dz), name)
        return self

    def rows(self, at, *layers, **blocks) -> "Plan":
        """Draw it with letters: each layer is a list of rows, from north to south, and the letters go from west to east. The first layer is at `at`, the next one above it.
        `plan.rows((0, 1, 0), ["#D#", "# #", "###"], ["###"] * 3, D="oak_door[half=lower]", **{"#": "bricks"})`. A space leaves what is there.
        layers: rows of characters, from the ground up."""
        where = "structure.Plan.rows"
        x, y, z = _place(where, at)
        names = {k: _block(where, v) for k, v in blocks.items()}
        for k, layer in enumerate(layers):
            for j, row in enumerate([layer] if isinstance(layer, str) else layer):
                for i, letter in enumerate(row):
                    if letter == " ":
                        continue
                    if letter not in names:
                        raise McfaError(where, f"there is no block for {letter!r}", f"add {letter}=... ; there are: {', '.join(sorted(names)) or 'none'}")
                    self._put((x + i, y + k, z + j), names[letter])
        return self

    def worn(self, seed: int = 0, **changes) -> "Plan":
        """Make it old: replace a share of a block by others. `plan.worn(stone_bricks={"mossy_stone_bricks": 0.3, "cracked_stone_bricks": 0.2, "air": 0.1})`. States stay when the new block is
        of the same sort, such as stairs. What stands on nothing afterwards stays in the air, so do not take too much away below.
        changes: what turns into what, `stone={"cobblestone": 0.3}`."""
        where, dice = "structure.Plan.worn", random.Random(seed)
        table = {_block(where, old): [(_block(where, new), share) for new, share in to.items()] for old, to in changes.items()}
        self.named |= {b for old, to in table.items() for b in (old, *(new for new, _ in to))}
        for old, to in table.items():
            if not all(s > 0 for _, s in to) or sum(s for _, s in to) > 1:
                raise McfaError(where, f"the shares of {old!r} are not possible", "use numbers above 0 that are 1 together at most")
        for p in sorted(self.blocks):
            name, own = state(self.blocks[p])
            if name not in table or p in self.chests:
                continue
            at = dice.random()
            for new, share in table[name]:
                at -= share
                if at < 0:
                    self.doors.pop(p, None)
                    self.blocks[p] = _whole(new, own) if new.split("_")[-1] == name.split("_")[-1] and "[" not in new else new
                    break
        return self

    def chest(self, at, loot, facing: str = "north", block: str = "chest") -> "Plan":
        """A chest with loot: a list of names or `behavior.drop("emerald", (1, 4), chance=0.5)`, of the game or of this mod. Every chest gets its own throw of the dice. block: also "barrel",
        "trapped_chest", or another one that holds things."""
        from .behavior import drop
        where = "structure.Plan.chest"
        what = [drop(d) if isinstance(d, str) else d for d in ([loot] if isinstance(loot, (str, Drop)) else loot)]
        if facing not in SIDES or not what or not all(isinstance(d, Drop) for d in what):
            raise McfaError(where, f"loot={loot!r}, facing={facing!r} is not possible", 'use names of items or behavior.drop("emerald", (1, 4)), and north, east, south or west')
        p, name = _place(where, at), _block(where, block)
        self._put(p, name if "[" in name or not name.endswith(("chest", "barrel")) else f"{name}[facing={facing}]")
        self.chests[p] = Chest(self.blocks[p], what)
        return self

    def entity(self, name: str, at, yaw: float = 0) -> "Plan":
        """Somebody or something that is there from the beginning: a creature or scenery of this mod, or one of the game. at: where its feet are, (2.5, 1, 3.5) is the middle of a block.
        yaw: 0 looks north, 90 east."""
        if not isinstance(name, str) or not re.fullmatch(r"([a-z0-9_.-]+:)?[a-z0-9_./-]+", name) or len(at) != 3:
            raise McfaError("structure.Plan.entity", f"{name!r} at {at!r} is not possible", 'use a name and a place: plan.entity("troll", (3.5, 1, 4.5))')
        self.entities.append((name, tuple(float(v) for v in at), float(yaw)))
        return self

    def effect(self, effect, at, on: "str | None" = None) -> "Plan":
        """An effect that goes on there for ever: smoke from a chimney, sparks above an anvil, mist over a pool. effect: a name from mod.effect, or `fx...`; damage in it does not repeat. at: where it comes
        out, (2.5, 6, 3.5) is on top of the block at y=5. on: "ground" lets it come out of the ground above or below that place, for what stands on hills. The picture of the structure shows it."""
        if len(at) != 3 or on not in (None, "ground"):
            raise McfaError("structure.Plan.effect", f"at={at!r}, on={on!r} is not possible", 'use a place, (2.5, 6, 3.5), and on="ground" or nothing')
        self.effects.append((effect, tuple(float(v) for v in at), on))
        return self

    def door(self, at, facing: str = "north", leads: "str | None" = None, kind: str = "door", block: str = "air") -> "Plan":
        """Where other rooms can stand against this one, for `mod.structure(..., rooms={...})`. The game puts two doors against each other that look at each other.

        at: a place at the edge of the plan, the lowest block in the middle of the opening; make the opening itself with set or box. facing: the side that it looks out to: north, east, south, west, up or down. leads: which of the rooms can come
        there, a name in rooms=; without it this is only a way in. kind: a word; only doors of the same kind come together, `kind="gate"` for wide ones. block: what is in that place."""
        where = "structure.Plan.door"
        p, name = _place(where, at), _block(where, block)
        if facing not in WAYS or name is None:
            raise McfaError(where, f"facing={facing!r}, block={block!r} is not possible", f"use {', '.join(WAYS)}, and a block such as \"air\"")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", kind) or leads is not None and not re.fullmatch(r"[a-z][a-z0-9_]*", leads):
            raise McfaError(where, f"kind={kind!r}, leads={leads!r} is not possible", "use small letters, digits and _")
        self._put(p, name)
        self.doors[p] = Door(facing, leads, kind, name)
        return self

    def on_land(self) -> "Plan":
        """Let every column of it lie on the ground, up and down hills, as a street of a village. The rooms at its doors stand on the ground there too. For what is one or two blocks high."""
        self.land = True
        return self

    def paste(self, other: "Plan", at=(0, 0, 0), turn: int = 0, mirror: bool = False) -> "Plan":
        """Put another plan in this one, with its (0, 0, 0) at `at`. turn: quarters of a turn clockwise, seen from above. mirror: west and east changed, before it turns."""
        x, y, z = _place("structure.Plan.paste", at)
        if other is self:
            other = copy.deepcopy(self)
        turn %= 4
        names = {s: (SIDES[(4 - i) % 4] if mirror else s) for i, s in enumerate(SIDES)}
        names = {s: SIDES[(SIDES.index(v) + turn) % 4] for s, v in names.items()}

        def moved(px, pz):
            px = -px if mirror else px
            for _ in range(turn):
                px, pz = -pz, px
            return px, pz
        for p, block in other.blocks.items():
            i, k = moved(p[0], p[2])
            q = (x + i, y + p[1], z + k)
            self._put(q, _moved(block, names))
            if p in other.chests:
                self.chests[q] = Chest(self.blocks[q], other.chests[p].loot)
            if p in other.doors:
                d = other.doors[p]
                self.doors[q] = Door(names.get(d.facing, d.facing), d.leads, d.kind, self.blocks[q])
        self.named |= other.named
        for name, (px, py, pz), yaw in other.entities:                   # a block goes from its corner, so what stands in it turns around the middle of block 0
            i, k = moved(px - 0.5, pz - 0.5)
            self.entities.append((name, (x + i + 0.5, y + py, z + k + 0.5), ((-yaw if mirror else yaw) + 90 * turn) % 360))
        for effect, (px, py, pz), on in other.effects:
            i, k = moved(px - 0.5, pz - 0.5)
            self.effects.append((effect, (x + i + 0.5, y + py, z + k + 0.5), on))
        return self


def _place(where: str, at) -> tuple[int, int, int]:
    if not isinstance(at, (tuple, list)) or len(at) != 3 or not all(isinstance(v, (int, float)) and v == int(v) for v in at):
        raise McfaError(where, f"{at!r} is not a place", "use (x, y, z) in whole blocks")
    return tuple(int(v) for v in at)


def _between(low, high):
    if any(b - a > 4 * WIDE for a, b in zip(low, high)):
        raise McfaError("structure.Plan", f"from {tuple(low)} to {tuple(high)} is too large", f"a structure is {MOST} blocks at most in each direction")
    return ((x, y, z) for y in range(low[1], high[1] + 1) for z in range(low[2], high[2] + 1) for x in range(low[0], high[0] + 1))


__all__ = ["Plan"]
