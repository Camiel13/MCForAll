"""Where the effects in a structure come out, for its picture and for the check."""
import math
from dataclasses import dataclass, replace

import numpy as np

from ..fx.effect import MARKS
from ..model.pose import bone_matrices

EMPTY = ("minecraft:air", "minecraft:cave_air", "minecraft:structure_void")
FAR = 16


@dataclass
class Source:
    """name: of the scenery or creature. effect: its name. at, way: in the plan. ground: it looks for the ground. rises: nobody said which way. bare: nothing of a model is there."""
    name: str
    effect: str
    at: tuple
    way: tuple
    ground: bool
    rises: bool
    bare: bool


def sources(mod, plan) -> list[Source]:
    """Every effect that goes on by itself in this plan. An effect with a flag counts when it is on from the start."""
    out = []
    for name, at, yaw in plan.entities:
        e = mod.entities.get(name.removeprefix(f"{mod.id}:"))
        for a in e.attached if e else ():
            if a.effect not in mod.effects or a.when and a.when[0] != "!":
                continue
            bone = next((b for b in e.model.bones if a.at in b.locators), None)
            if bone is None:
                continue
            m, turn = bone_matrices(e.model, None, 0)[bone.name], math.radians(yaw)

            def placed(v):                             # it looks north at 0, and its left is west then
                return -v[0] * math.cos(turn) - v[2] * math.sin(turn), v[1], -v[0] * math.sin(turn) + v[2] * math.cos(turn)
            spot = placed((m @ np.append(np.array(bone.locators[a.at], float), 1.0))[:3] / 16)
            way = placed(m[:3, :3] @ np.array(bone.looks.get(a.at, (0, 0, -1)), float))
            out.append(Source(name, a.effect, tuple(float(p + q) for p, q in zip(at, spot)), (0.0, 1.0, 0.0) if a.ground else tuple(float(v) for v in way), a.ground, a.rises,
                              all(max(c.size) < 0.5 for b in e.model.bones for c in b.cubes)))
    return out


def block(plan, at) -> str:
    """The name of the block at this place, without how it stands."""
    return plan.blocks.get(tuple(math.floor(v) for v in at), "minecraft:air").partition("[")[0]


def grounded(plan, at) -> "tuple | None":
    """The ground there: up out of a block, or down to one. Around the plan the ground is below y=1."""
    def full(y):
        return block(plan, (at[0], y, at[2])) not in EMPTY or y < 1 and (math.floor(at[0]), math.floor(y), math.floor(at[2])) not in plan.blocks
    y = math.floor(at[1])
    step = 1 if full(y) else -1
    for _ in range(FAR + 1):
        if full(y) and not full(y + 1):
            return at[0], float(y + 1), at[2]
        y += step
    return None


def standing(effect, rises: bool):
    """The effect as it is there: smoke goes up when nobody said which way, and marks on the ground are left to the game."""
    return replace(effect, emitters=[replace(x, up=x.up or rises and x.rises) for x in effect.emitters if x.facing not in MARKS])
