"""What moves by itself on a creature, for Bedrock: the formulas of `rig/Lively.java` and `model/lively.py`, in Molang. A test keeps them equal."""
from ..model import ir
from ..model.lively import BRIGHTER, FALLS, FURTHEST, MOST, RISES, SLOW, STEPS, at_rest, glows, shapes
from .geometry import number

NEVER = 1e-4


def first(e: ir.Entity) -> list[str]:
    """For `initialize`. Each begins somewhere else, so that two beside each other do not move as one."""
    out = []
    for i, s in enumerate(shapes(e)):
        v = f"v.l{i}"
        swings = " ".join(f"{v}e{k} = 0; {v}s{k} = 0;" for k in range(6)) if s["lag"] else ""
        out.append(f"{v}m = 1; {v}c = math.random(0, 20); {v}a = {'math.random(0, 360)' if s['turn'] else 0}; {v}g = 1; {swings}".strip())
    return out + ["v.l_yaw = q.body_y_rotation;"] if out else out


def _sum(parts) -> str:
    """a * x + b * y, without what is nothing."""
    said = [f"{x}" if abs(a - 1) < NEVER else f"{number(a)} * {x}" for a, x in parts if abs(a) > NEVER]
    return " + ".join(said) or "0"


def living(e: ir.Entity, mod_id: str) -> list[str]:
    """For `pre_animation`."""
    all_ = shapes(e)
    if not all_:
        return []
    flag = lambda n: f"{'!' if n[0] == '!' else ''}q.property('{mod_id}:{n.lstrip('!')}')"
    size = f" / q.property('{mod_id}:size')" if e.sized() else ""
    out = ["t.ld = math.min(q.delta_time, 0.1); t.lo = q.body_y_rotation - v.l_yaw; t.lo = t.lo - 360 * math.round(t.lo / 360); v.l_yaw = q.body_y_rotation;",
           "t.ly = q.delta_time > 0 ? math.clamp(t.lo / q.delta_time, -720, 720) / 57.29578 : 0; "
           f"t.lz = q.ground_speed > 40 ? 0 : -16 * q.ground_speed{size}; t.lu = 16 * math.clamp(q.vertical_speed, -40, 40){size};"]
    happens = {"hurt": "q.hurt_time > 0", "attack": f"q.property('{mod_id}:action') >= 0"}
    for i, s in enumerate(all_):
        v = f"v.l{i}"
        more = [f" + {number(f - 1)} * " + (f"math.clamp(q.ground_speed / {number(s['brisk'])}, 0, 1)" if n == "speed" else f"({happens.get(n) or flag(n)} ? 1 : 0)") for n, f in s["stirs"].items() if f != 1]
        wants = "math.max(0, 1" + "".join(more).replace("+ -", "- ") + ")" if more else "1"
        on = "q.is_alive" + (f" && {flag(s['when'])}" if s["when"] else "")
        say = [f"t.w = {on} ? {wants} : 0; {v}m = {v}m + (t.w - {v}m) * math.min(1, t.ld * (t.w > {v}m ? {number(RISES)} : {number(FALLS)}));",
               f"{v}c = {v}c + t.ld * {v}m;"]
        if s["turn"]:
            say.append(f"{v}a = math.mod({v}a + t.ld * {v}m * {number(s['turn'])}, 360);")
        if s["lights"]:
            beats = f"(1 + {number(glows(s))} * math.sin({v}c * {number(360 / s['pulse'][1])}))" if s["pulse"][0] else "1"
            say.append(f"{v}g = math.clamp({beats} * (1 + {number(BRIGHTER)} * ({v}m - 1)), 0, {number(MOST)});")
        if s["lag"]:
            frame, (x, _, z) = at_rest(e, s)           # it swings in the space of what carries it, so how fast that goes is seen from there
            goes = {0: [(z, "t.ly")], 1: [(1, "t.lu")], 2: [(1, "t.lz"), (-x, "t.ly")]}
            speeds = [_sum([(frame[j, k] * a, n) for j in range(3) for a, n in goes[j]]) for k in range(3)] + [_sum([(frame[1, k], "t.ly")]) for k in range(3)]
            pull = 1 / s["lag"]
            swing = " ".join(f"{v}s{k} = {v}s{k} - ({number(pull * pull)} * {v}e{k} + {number(pull)} * {v}s{k}) * t.lh; {v}e{k} = {v}e{k} + ({v}s{k} - ({speeds[k]})) * t.lh;" for k in range(6))
            say.append(f"t.lh = t.ld / {STEPS}; " + " ".join([swing] * STEPS))
        out.append(" ".join(say))
    return [" ".join(out)]


def animation(e: ir.Entity) -> dict:
    """The animation that uses them."""
    bones = {}
    for i, s in enumerate(shapes(e)):
        v, d = f"v.l{i}", {}
        away = [f"{v}e{k} / (1 + math.abs({v}e{k}) / {number(s['room'])})" if s["lag"] else "" for k in range(3)]
        sign = (-1, 1, -1)
        off = [f"{number(57.29578 * sign[k])} * {v}e{k + 3} / (1 + math.abs({v}e{k + 3}) * {number(57.29578 / FURTHEST)})" if s["lag"] else "" for k in range(3)]
        if s["bob"][0]:
            away[1] += (" + " if away[1] else "") + f"{number(s['bob'][0])} * math.sin({v}c * {number(360 / s['bob'][1])})"
        if s["wobble"][0]:
            a, b = [k for k in range(3) if k != s["axis"]]
            much, round_ = number(s["wobble"][0]), f"{v}c * {number(360 / s['wobble'][1])}"
            off[a] += (" + " if off[a] else "") + f"{much} * math.sin({round_})"
            off[b] += (" + " if off[b] else "") + f"{much} * math.sin({round_} * {number(SLOW)} + 57.29578)"
        if any(off):
            d["rotation"] = [x or 0 for x in off]
        if any(away):
            d["position"] = [x or 0 for x in away]
        if s["pulse"][0]:
            d["scale"] = f"1 + {number(s['pulse'][0])} * math.sin({v}c * {number(360 / s['pulse'][1])})"
        if d:
            bones[f"{s['bone']}_floats"] = d
        if s["turn"]:
            bones[f"{s['bone']}_turns"] = {"rotation": [f"{v}a" if k == s["axis"] else 0 for k in range(3)]}
    return {"loop": True, "bones": bones}


def lit(e: ir.Entity) -> dict:
    """Light -> the variable that it is as bright as."""
    return {n: f"v.l{i}g" for i, s in enumerate(shapes(e)) for n in s["lights"]}
