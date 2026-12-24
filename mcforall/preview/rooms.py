"""A structure of rooms, put together about as the game does it, to look at it and to find rooms that can never come."""
import random

from ..structure import SIDES, STEPS, WAYS, Plan

FAR = 116


def fits(door, other) -> bool:
    """Whether two doors can stand against each other, after a turn when that helps."""
    return door.kind == other.kind and (other.facing == WAYS[door.facing] if door.facing in ("up", "down") else other.facing not in ("up", "down"))


def _box(plan) -> tuple:
    return plan._bounds()


def _free(box, boxes) -> bool:
    (a, b) = box
    return all(any(b[i] < c[i] or d[i] < a[i] for i in range(3)) for c, d in boxes) and all(abs(v) <= FAR for p in box for v in p)


def assemble(s, seed: int = 1) -> tuple[Plan, list[str]]:
    """(all of it as one plan, the names of the rooms that are in it)."""
    dice = random.Random(seed)

    def order(all_):
        """All of them, each at a moment that goes with how often it comes."""
        return sorted(all_, key=lambda pw: -dice.random() ** (1 / pw[1]))
    first = order(s.plans)[0][0]
    out, boxes, there, line = Plan().paste(first), [_box(first)], [], [(p, d, 1) for p, d in first.doors.items()]

    def put(at, door, all_) -> "Plan | None":
        spot = tuple(a + b for a, b in zip(at, STEPS[door.facing]))
        for plan, _ in order(all_):
            for p, d in dice.sample(sorted(plan.doors.items(), key=lambda x: x[0]), len(plan.doors)):
                if not fits(door, d):
                    continue
                turn = 0 if d.facing in ("up", "down") else (SIDES.index(WAYS[door.facing]) - SIDES.index(d.facing)) % 4
                x, y, z = p
                for _ in range(turn):
                    x, z = -z, x
                new = Plan().paste(plan, (spot[0] - x, spot[1] - y, spot[2] - z), turn)
                if _free(_box(new), boxes):
                    boxes.append(_box(new))
                    new.doors.pop(spot, None)
                    out.paste(new)
                    return new
        return None
    while line:
        at, door, deep = line.pop(0)
        if door.leads is None:
            continue
        new = put(at, door, s.rooms.get(door.leads, ())) if deep <= s.deep else None
        if new is not None:
            there.append(door.leads)
            line += [(p, d, deep + 1) for p, d in new.doors.items()]
        elif s.ends:
            put(at, door, s.ends)
    return out, there
