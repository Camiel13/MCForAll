"""How a head follows somebody, for Bedrock: the formulas of `Look` and `Spring` in `rig/Animator.java`, in Molang. A test keeps the two equal."""
from ..model import ir
from .geometry import number

FIRST = "v.look = 1; v.l_o = 1; v.l_ov = 0; v.l_x = 0; v.l_xv = 0; v.l_y = 0; v.l_yv = 0;"
BEHIND, GIVES_UP = 110, 50                             # degrees: from there it follows less and less, and so many further not at all


def looking(e: ir.Entity) -> str:
    """For `pre_animation`: v.l_x and v.l_y are how far it turned its head up and aside, and v.l_o how much of that the clip of this moment lets through."""
    quick, up, side = number(ir.looks(e)), number(e.look.pitch), number(e.look.yaw)
    spring = "".join(f" t.o = v.l_{k} - {to}; t.m = (v.l_{k}v + {quick} * t.o) * t.dt; v.l_{k}v = (v.l_{k}v - {quick} * t.m) * t.e; v.l_{k} = {to} + (t.o + t.m) * t.e;"
                     for k, to in (("o", "v.look"), ("x", "t.lx"), ("y", "t.ly")))
    return (f"t.dt = math.min(q.delta_time, 0.5); t.e = math.exp(-{quick} * t.dt); t.lx = math.clamp(q.target_x_rotation, -{up}, {up}); "
            f"t.ly = math.clamp(q.target_y_rotation, -{side}, {side}) * math.clamp(({BEHIND + GIVES_UP} - math.abs(q.target_y_rotation)) / {GIVES_UP}, 0, 1);" + spring)
