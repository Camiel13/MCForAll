"""Branches of the skeleton as a person would name them: neck, head, left front leg, tail."""
import re
from dataclasses import dataclass, field

from .builder import swap_side


@dataclass
class Branch:
    """bones: names, from the root of the branch outwards. boxes: how many they have together. twin: the same on the other side."""
    name: str
    bones: list[str] = field(default_factory=list)
    boxes: int = 0
    twin: "str | None" = None


def _words(name: str) -> list[str]:
    """left_wing_finger2_tip -> wing, finger, tip."""
    words = [re.sub(r"\d+$", "", w) for w in name.split("_")]
    return [w for w in words if w and w not in ("left", "right")]


def _title(names: list[str]) -> str:
    """What the names have in common: left_front_upper and left_front_foot -> left_front."""
    rows = [n.split("_") for n in names]
    same = []
    for words in zip(*rows):
        if len(set(words)) > 1:
            if len({re.sub(r"\d+$", "", w) for w in words}) == 1:
                same.append(re.sub(r"\d+$", "", words[0]))
            break
        same.append(words[0])
    return "_".join(same) if set(same) - {"left", "right"} else names[0]


def branches(model) -> list[Branch]:
    """The parts of a model: every limb of the trunk, and what hangs on a limb when it has another name and three boxes or
    more, such as the head on a neck. Parts without boxes are left out."""
    children: dict = {}
    for b in model.bones:
        children.setdefault(b.parent, []).append(b)

    def boxes(bone):
        return len(bone.cubes) + sum(boxes(c) for c in children.get(bone.name, []))
    found: list[list] = []

    def walk(bone, mine, trunk):
        """mine: the branch of its parent. trunk: whether that is the body itself, of which every limb counts."""
        if mine is None or not any(b.cubes for b in mine):
            mine, trunk = [], True
            found.append(mine)
        elif boxes(bone) >= (1 if trunk else 3) and not any(set(_words(bone.name)) & set(_words(b.name)) for b in mine):
            mine, trunk = [], False
            found.append(mine)
        mine.append(bone)
        for c in children.get(bone.name, []):
            walk(c, mine, trunk)
    for root in children.get(None, []):
        walk(root, None, True)
    out, names = [], set()
    for bones in found:
        count = sum(len(b.cubes) for b in bones)
        if count:
            title = _title([b.name for b in bones])
            title = title if title not in names else bones[0].name
            names.add(title)
            out.append(Branch(title, [b.name for b in bones], count))
    first = {b.bones[0]: b for b in out}
    for b in out:
        other = first.get(swap_side(b.bones[0]))
        b.twin = other.name if other is not None and other is not b else None
    return out


def one_side(found: list[Branch]) -> list[Branch]:
    """Of every left and right pair only the first."""
    seen, out = set(), []
    for b in found:
        if b.name not in seen:
            out.append(b)
        seen |= {b.name, b.twin}
    return out
