"""How a body answers to the way that it really moves, for Bedrock: the formulas of `rig/Sway.java`, in Molang. A test keeps the two equal."""
from ..model import ir
from .geometry import number

FIRST = "v.s_yaw = q.body_y_rotation; v.s_turn = 0; v.s_slow = 0; v.s_fell = 0; v.s_roll = 0; v.s_rollv = 0; v.s_pitch = 0; v.s_pitchv = 0; v.s_calm = 1; v.sway = 1; v.aims = 0; v.s_keen = 0; v.s_p = 0; v.s_pv = 0; " \
    + " ".join(f"v.s_{k} = 0; v.s_{k}v = 0; v.s_{k}2 = 0;" for k in "xyz")
STEPS = 2                                              # parts of a picture in which the springs move, so that they stay calm at a low rate


def swaying(e: ir.Entity) -> list[str]:
    """For `pre_animation`: v.s_roll, v.s_pitch and v.s_p for the whole, and v.s_x, v.s_y and v.s_z with v.s_x2 ... for what hangs on it."""
    n = {k: number(v) if isinstance(v, (int, float)) else v for k, v in ir.sway(e).items()}
    spring = " ".join(f"v.s_{k}v = v.s_{k}v + ((t.{k} - v.s_{k}) * {n['spring']} - v.s_{k}v * {n['damp']}) * t.h; v.s_{k} = v.s_{k} + v.s_{k}v * t.h; "
                      f"v.s_{k}2 = v.s_{k}2 + (v.s_{k} - v.s_{k}2) * math.min(1, t.h * {n['late']});" for k in "xyz")
    press = f"v.s_pv = v.s_pv - (v.s_p * {n['press']} + v.s_pv * {n['press_damp']}) * t.h; v.s_p = v.s_p + v.s_pv * t.h;"
    return [" ".join((
        "t.dt = math.min(q.delta_time, 0.1); t.off = q.body_y_rotation - v.s_yaw; t.off = t.off - 360 * math.round(t.off / 360); v.s_yaw = q.body_y_rotation;",
        "t.turn = q.delta_time > 0 ? math.clamp(t.off / q.delta_time, -400, 400) : 0; v.s_turn = v.s_turn + (t.turn - v.s_turn) * math.min(1, t.dt * 10);",
        "t.fast = q.ground_speed > 40 ? 0 : q.ground_speed; t.up = math.clamp(q.vertical_speed, -30, 30); t.air = !q.is_on_ground; t.deep = t.air ? -20 : -8;",
        "v.s_slow = v.s_slow + (t.fast - v.s_slow) * math.min(1, t.dt * 4);",
        f"t.lean = t.air ? {n['bank']} : {n['lean']}; t.roll = math.clamp(v.s_turn * t.fast * 0.038, -t.lean, t.lean);",
        f"t.pitch = t.air && {n['climb']} > 0 ? math.clamp(math.atan2(t.up, t.fast + 4) * {n['climb']} * math.min(1, t.fast / 4), -35, 25)"
        f" : math.clamp((t.fast - v.s_slow) * 1.6, -{n['nod']}, {n['nod']});",
        *(("t.keen = v.aims && t.air ? 1 : 0; v.s_keen = v.s_keen + (t.keen - v.s_keen) * math.min(1, t.dt * 4);",
           "t.pitch = v.s_keen > 0.01 && t.air ? t.pitch + (math.clamp(math.atan2(t.up, math.max(t.fast, 0.1)), -88, 50) - t.pitch) * v.s_keen * math.clamp((math.sqrt(t.fast * t.fast + t.up * t.up) - 1) / 9, 0, 1) : t.pitch;") if n["aims"] else ()),
        *(f"t.q = {n['soft']} * {quick}; t.e = math.exp(-t.q * t.dt); t.o = v.s_{k} - t.{k}; t.m = (v.s_{k}v + t.q * t.o) * t.dt; v.s_{k}v = (v.s_{k}v - t.q * t.m) * t.e; v.s_{k} = t.{k} + (t.o + t.m) * t.e;"
          for k, quick in (("roll", "2"), ("pitch", "(2 + 1.4 * v.s_keen)" if n["aims"] else "2"))),
        f"v.s_pv = !t.air && v.s_fell < -1 ? v.s_pv + math.min(-v.s_fell, 14) * {n['kick']} : v.s_pv; v.s_fell = t.air ? t.up : 0;",
        "v.s_calm = v.s_calm + (v.sway - v.s_calm) * math.min(1, t.dt * 9);",
        "t.x = math.clamp(v.s_turn * -0.3, -45, 45); t.y = math.clamp(t.up * -4, t.deep, 30); t.z = math.clamp(t.fast * 3, 0, 40);",
        f"t.h = t.dt / {STEPS};", *([f"{spring} {press}"] * STEPS)))]


def animation(e: ir.Entity, bone: str) -> dict:
    """The animation that uses them. bone: the one around all others."""
    s, bones = ir.sway(e), {}
    much, high = "math.clamp(v.s_p, -0.04, 0.12)", number(s["middle"] * 16)
    bones[bone] = {"rotation": ["-v.s_pitch", 0, "-v.s_roll"], "position": [0, f"-{high} * {much}", 0], "scale": [f"1 + {much} / 2", f"1 - {much}", f"1 + {much} / 2"]}
    for name, late, x, y, z, *up in s["bones"]:
        a = {k: f"(v.s_{k} + (v.s_{k}2 - v.s_{k}) * {number(late)})" for k in "xyz"}
        if up:
            a["y"] = f"{a['y']} * {number(up[0])}"
        turn = [((-y, "z"), (z, "y")), ((z, "x"), (-x, "z")), ((-x, "y"), (-0.5 * y, "x"))]
        bones[name] = {"rotation": [f"({' + '.join(f'{a[k]} * {number(v)}' for v, k in axis if abs(v) > 1e-4)}) * v.s_calm" if any(abs(v) > 1e-4 for v, _ in axis) else 0 for axis in turn]}
    return {"loop": True, "bones": bones}
