"""What things with physics are made of: how much they bounce, slide and weigh."""
from dataclasses import dataclass

from .errors import McfaError


@dataclass(frozen=True)
class Material:
    """bounce: share of the speed that a bounce leaves, 0 to 0.95 (a hard blow loses a little more). friction: 0 slides on
    and on, 1 grips. density: water is 1, so anything below it floats, and a heavy thing moves less when it is hit. drag:
    how much the air slows it, per second; 3 falls like a leaf. sound: what is heard when it hits something."""
    bounce: float
    friction: float
    density: float
    drag: float = 0.05
    sound: str = "block.stone.place"


MATERIALS = {
    "stone": Material(0.18, 0.6, 2.5),
    "metal": Material(0.3, 0.45, 7.5, sound="block.metal.place"),
    "wood": Material(0.3, 0.5, 0.65, sound="block.wood.place"),
    "glass": Material(0.22, 0.3, 2.5, sound="block.glass.place"),
    "ice": Material(0.12, 0.03, 0.92, sound="block.glass.place"),
    "dirt": Material(0.05, 0.85, 1.6, sound="block.gravel.place"),
    "flesh": Material(0.1, 0.8, 1.0, sound="entity.generic.small_fall"),
    "rubber": Material(0.8, 0.9, 1.1, sound="block.wool.place"),
    "slime": Material(0.92, 0.7, 1.0, sound="block.slime_block.place"),
    "leaf": Material(0.05, 0.7, 0.3, 3.0, sound="block.grass.place"),
}


def material(name="stone", bounce: "float | None" = None, friction: "float | None" = None, density: "float | None" = None,
             drag: "float | None" = None) -> Material:
    """A material by name, with some of its numbers changed: material("stone", bounce=0.4). Names: see physics.MATERIALS."""
    if isinstance(name, Material):
        base = name
    elif name in MATERIALS:
        base = MATERIALS[name]
    else:
        raise McfaError("material", f"unknown material {name!r}", f"use {', '.join(MATERIALS)}, or physics.Material(bounce, friction, density)")
    given = {"bounce": bounce, "friction": friction, "density": density, "drag": drag}
    out = Material(**{k: float(getattr(base, k) if v is None else v) for k, v in given.items()}, sound=base.sound)
    for key, low, high in (("bounce", 0, 0.95), ("friction", 0, 1), ("density", 0.05, 20), ("drag", 0, 20)):
        if not low <= getattr(out, key) <= high:
            raise McfaError("material", f"{key} {getattr(out, key)} is not possible", f"use {low} to {high}")
    return out
