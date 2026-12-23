"""How something turns on Bedrock. A turn arrives 20 times per second as three angles, and that game does not go from one to the next as it does with a place, so it would jerk. Angles
cannot be mixed: halfway between two of them it may lie quite differently. So the pack makes a quaternion of them, goes a part of the way to it in every frame, and makes angles again."""
from __future__ import annotations

QUICK = 18          # how quickly it follows: the part of the way that it goes per second, so about as far behind as the place of an entity
TURN_FIRST = "v.qx = 0; v.qy = 0; v.qz = 0; v.qw = 0; v.turn_x = 0; v.turn_y = 0; v.turn_z = 0;"


def turning(space: str) -> list[str]:
    """For `pre_animation`: from the properties turn_x, turn_y and turn_z of this namespace to v.turn_x, v.turn_y and v.turn_z. The signs and formulas are those of `Pose.angles` in Java."""
    half = {k: f"q.property('{space}:turn_{k}') * {sign}" for k, sign in (("x", -0.5), ("y", 0.5), ("z", -0.5))}
    return [" ".join((
        *(f"t.c{k} = math.cos({v}); t.s{k} = math.sin({v});" for k, v in half.items()),
        "t.w = t.cx * t.cy * t.cz + t.sx * t.sy * t.sz; t.x = t.sx * t.cy * t.cz - t.cx * t.sy * t.sz;",
        "t.y = t.cx * t.sy * t.cz + t.sx * t.cy * t.sz; t.z = t.cx * t.cy * t.sz - t.sx * t.sy * t.cz;",
        "t.near = (v.qx * t.x + v.qy * t.y + v.qz * t.z + v.qw * t.w < 0) ? -1 : 1;",                       # the two quaternions of one turn: take the nearest
        f"t.part = (v.qx * v.qx + v.qy * v.qy + v.qz * v.qz + v.qw * v.qw < 0.5) ? 1 : math.min(1, q.delta_time * {QUICK});",
        *(f"v.q{k} = v.q{k} + (t.{k} * t.near - v.q{k}) * t.part;" for k in "xyzw"),
        "t.long = math.sqrt(v.qx * v.qx + v.qy * v.qy + v.qz * v.qz + v.qw * v.qw);",
        *(f"v.q{k} = v.q{k} / t.long;" for k in "xyzw"),
        "t.side = math.clamp(-2 * (v.qx * v.qz - v.qw * v.qy), -1, 1);",
        "t.flat = math.abs(t.side) > 0.999999;",                                                           # a quarter to the side: x and z turn around the same line there
        "v.turn_x = t.flat ? -2 * math.atan2(v.qx, v.qw) : -math.atan2(v.qy * v.qz + v.qw * v.qx, 0.5 - v.qx * v.qx - v.qy * v.qy);",
        "v.turn_y = t.flat ? (t.side > 0 ? 90 : -90) : math.asin(t.side);",
        "v.turn_z = t.flat ? 0 : -math.atan2(v.qx * v.qy + v.qw * v.qz, 0.5 - v.qy * v.qy - v.qz * v.qz);"))]
