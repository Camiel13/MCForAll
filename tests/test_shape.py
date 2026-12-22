"""Shapes made of boxes: on every level, on both sides, without a warning, and on the surface of what is there."""
from types import SimpleNamespace

import numpy as np
import pytest

from mcforall import McfaError, Model, chains, mat, rig, shape
from mcforall.check.checks import check
from mcforall.model.ir import Detail
from mcforall.model.solid import Solids

STONE = mat.color("#888")
LEVELS = ("lite", "standard", "epic")

# What every function makes on its own, on a bone of the middle and on a limb that is mirrored
CASES = {
    "round": "shape.round(b, (8, 7, 9), STONE, center=at(0, 0, 0)); shape.round(b, (4, 9, 9), STONE, center=at(0, 9, 0), axis='x', cut=2)",
    "loft": "shape.loft(b, [(at(0, 0, -9), 5, 4), (at(0, 1, -2), 9, 8), (at(0, 0, 6), 6, 6), (at(0, 0, 12), 2, 2)], STONE)",
    "loft up": "shape.loft(b, [(at(0, 0, 0), 5, 4), (at(1, 6, 2), 4, 4), (at(1, 14, 1), 6, 6)], STONE, round=0)",
    "row": "b.box((8, 6, 20), STONE, center=at(0, 0, 0)); shape.row(b, shape.spots(b, 'up', (0, .9), (0, -.9), 6), [(1, 3, 2), (2, 5, 3), (1, 2, 1)], STONE, lean=[0, 40], tip=True)",
    "row of planks": "shape.row(b, [at(-6, 0, 0), at(6, 0, 0)], (12, 1.5, 3), STONE, count=5)",
    "digits": "b.box((5, 3, 5), STONE, center=at(0, 1.5, 0)); shape.digits(b, 3, 3, 1.6, STONE, claw=STONE)",
    "fingers": "b.box((4, 4, 4), STONE, center=at(0, 0, 0)); shape.digits(b, 4, 3, 1, STONE, claw=STONE, side='down', v=0)",
    "edges": "b.box((9, 7, 8), STONE, center=at(0, 0, 0), rotation=(10, 20, 0)); shape.trim(b, STONE)",
    "bands": "b.box((9, 7, 8), STONE, center=at(0, 0, 0)); shape.trim(b, STONE, 'bands', axis='x', at=(0, .5, 1))",
    "wheel": "shape.ring(b, 8, (2, 1.6), STONE, center=at(0, 0, 0), spokes=6)",
    "ring": "shape.ring(b, 6, (3, 1), STONE, axis='y', center=at(0, 0, 0))",
    "gear": "shape.ring(b, 5, (1, 1), STONE, axis='z', center=at(0, 0, 0), count=8, spokes=3, teeth=1)",
    "belt": "shape.loft(b, [(at(0, 0, 0), 9, 8), (at(0, 8, 1), 6, 5), (at(0, 16, 0), 10, 7)], STONE); shape.trim(b, STONE, 'bands', width=1.6, at=(0, .5))",
    "tree": "shape.row(b, shape.grow(b, at(0, 0, 0), 26, (4, 1), STONE, forks=2, split=3)[::3], (5, 4, 5), STONE)",
    "fan": "shape.grow(b, at(0, 0, 0), 20, (3, 1), STONE, lead=0, flat='z', wild=0)",
    "antler": "shape.grow(b, at(0, 0, 0), 20, 2, [STONE, mat.horn()], way=(1, 1, 0), forks=4, lead=1, rise=10)",
    "strewn": "b.box((12, 9, 14), STONE, center=at(0, 0, 0)); shape.row(b, shape.scatter(b, 14), [(1, 1, 1), (3, 4, 3)], STONE, tip=True)",
    "frames": "b.box((9, 7, 8), STONE, center=at(0, 0, 0)); [shape.trim(b, STONE, 'frame', side=s, box=0) for s in ('front', 'back', 'up', 'left', 'right', 'down')]",
}
FACE = """
m = Model("m")
b = m.bone("head", (0, 20, 0))
shape.loft(b, [((0, 20, 3), 6, 6), ((0, 20, -2), 9, 8), ((0, 19, -7), 6, 5), ((0, 18.6, -13), 5, 3.6)], STONE)
eyes = shape.eyes(b, (2.4, 2), mat.eye(), STONE, side="left", u=.35, v=.5, socket=STONE, brow=20)
mouth = shape.mouth(b, (0, 17, -4), 4.4, 9, STONE, teeth=STONE)
c = m.clip("roar", 1, loop=True).rotate(mouth.jaw, {0: (0, 0, 0), .5: (35, 0, 0), 1: (0, 0, 0)})
c.move(eyes.lids[0], {0: (0, 0, 0), .5: eyes.shut, 1: (0, 0, 0)}).move(eyes.lids[1], {0: (0, 0, 0), .5: (-eyes.shut[0], *eyes.shut[1:]), 1: (0, 0, 0)})
mod.entity("m", m)
"""


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("name", CASES)
def test_every_shape_is_clean_on_every_level_and_mirrored(make, name, level):
    source = f"""
from mcforall import shape
m = Model("m")
b = m.bone("middle", (0, 20, 0))
at = lambda x, y, z: (x, y + 20, z)
{CASES[name]}
b = m.bone("left_side", (16, 20, 0))
at = lambda x, y, z: (x + 16, y + 20, z)
{CASES[name]}
m.mirror(b)
mod.entity("m", m)"""
    m = make(source, level)
    assert check(m) == []
    model = m.entities["m"].model
    assert [b.name for b in model.bones] == ["middle", "left_side", "right_side"]
    assert len(model.bone("left_side").cubes) == len(model.bone("right_side").cubes) >= 1
    assert all(len(c.uv) for b in model.bones for c in b.cubes)


@pytest.mark.parametrize("level", LEVELS)
def test_a_face_with_eyes_and_a_mouth(make, level):
    m = make("from mcforall import shape\n" + FACE, level)
    assert check(m) == []
    model = m.entities["m"].model
    assert [b.name for b in model.bones] == ["head", "left_eye_lid", "right_eye_lid", "jaw"]
    boxes = {n: len(model.bone(n).cubes) for n in ("left_eye_lid", "right_eye_lid", "jaw")}
    assert boxes == {"left_eye_lid": 1, "right_eye_lid": 1, "jaw": {"lite": 1}.get(level, 10)}


def test_lids_hide_behind_the_eye_and_cover_it_when_shut(make):
    m = Model("m", detail=Detail.STANDARD)
    head = m.bone("head", (0, 20, 0))
    head.box((8, 8, 8), STONE, center=(0, 20, 0))
    made = shape.eyes(head, (2, 2), mat.eye(), STONE, u=0.5, v=0.2)
    eye, lid = Solids([head]), Solids([made.lids[0]])
    front = (eye.center - eye.half)[1:, 2].min()                                  # the outer side of the eyes; box 0 is the head
    assert (lid.center - lid.half)[0, 2] > -4 > front                             # at rest behind the skin of the head
    assert (lid.center - lid.half)[0, 2] + made.shut[2] < front - 0.05
    assert lid.half[0, 0] >= 1 and lid.half[0, 1] >= 1
    # Both eyes, one on each side
    assert sorted(round(float(x), 2) for x in eye.center[1:, 0]) == [-2.0, 2.0]


@pytest.mark.parametrize("side, u, v, point, normal", [
    ("front", 0, 0, (0, 10, -5), (0, 0, -1)), ("front", 1, 1, (4, 13, -5), (0, 0, -1)), ("back", -1, 0, (-4, 10, 5), (0, 0, 1)),
    ("left", 1, -1, (4, 7, -5), (1, 0, 0)), ("right", 0, 0, (-4, 10, 0), (-1, 0, 0)), ("up", 0.5, 0.5, (2, 13, -2.5), (0, 1, 0)), ("down", 0, -1, (0, 7, 5), (0, -1, 0)),
])
def test_spot_is_on_the_surface(side, u, v, point, normal):
    b = Model("m").bone("b", (0, 10, 0)).box((8, 6, 10), STONE)
    found = shape.spot(b, side, u, v)
    assert found.point == pytest.approx(point, abs=1e-6) and found.normal == pytest.approx(normal, abs=1e-9)
    assert found.out(2) == pytest.approx(np.add(point, np.multiply(normal, 2)))


def test_spot_knows_the_slope_and_slides_back_when_there_is_nothing():
    b = Model("m").bone("b", (0, 10, 0)).box((8, 6, 10), STONE, rotation=(0, 0, 30))
    found = shape.spot(b, "up", 0, 0)
    assert np.degrees(np.arccos(found.normal[1])) == pytest.approx(30, abs=0.01) and found.normal[0] > 0      # clockwise: the left side is lower
    # Two boxes with a hole beside the small one: the corner of the outline is empty
    b = Model("m").bone("b").box((10, 2, 10), STONE, center=(0, 1, 0)).box((2, 8, 2), STONE, center=(0, 5, 0))
    high = shape.spot(b, "left", 0, 1)
    assert high.point[0] == pytest.approx(1) and shape.spot(b, "up", at=(4, 0, 4)).point == pytest.approx((4, 2, 4))


def test_ears_do_not_change_where_the_eyes_go():
    def head(ears, detail=Detail.STANDARD):
        b = Model("m", detail=detail).bone("b", (0, 10, 0))
        shape.loft(b, [((0, 10, 3), 6, 6), ((0, 10, -3), 9, 8), ((0, 9, -8), 4, 3), ((0, 9, -12), 2, 2)], STONE)
        if ears:
            b.box((2, 4, 1), STONE, center=(3, 16, 0)).box((2, 4, 1), STONE, center=(-3, 16, 0))
        return b
    for side, u, v in (("front", 0.5, 0.3), ("left", 0.4, 0.2)):
        assert shape.spot(head(True), side, u, v).point == pytest.approx(shape.spot(head(False), side, u, v).point)
    for level in Detail:                              # a snout in slices belongs to the head, however thin they are
        assert shape.spot(head(True, level), "left", 1, 0).point[2] < -11


def test_a_loft_follows_its_sections_and_bends_with_a_chain():
    m = Model("m", detail=Detail.EPIC)
    chain = rig.chain(m.bone("root", (0, 10, 0)), "body", [(0, 10, 0), (0, 10, 10), (0, 10, 20)])
    shape.loft(chain, [((0, 10, 0), 4, 4), ((0, 10, 8), 12, 10), ((0, 10, 20), 5, 5)], STONE, round=0)
    first, second = (Solids([b]) for b in chain)
    widest = max((2 * h[0], z) for s in (first, second) for h, (_, _, z) in zip(s.half, s.center))
    assert widest[0] == pytest.approx(12, abs=0.6) and abs(widest[1] - 8) < 2.5
    end, start = (first.center + first.half)[:, 2].max(), (second.center - second.half)[:, 2].min()
    assert end > 11 and start < 9                                                 # they overlap at the joint, enough to bend
    clip = chains.bend(m.clip("bend", 1, loop=True), chain, {0: (0, 0, 0), 0.5: (0, 60, 0), 1: (0, 0, 0)})
    assert clip and m.bake().cube_count == len(first) + len(second)


def test_lite_leaves_out_small_parts_and_keeps_large_ones():
    count = {}
    for level in Detail:
        m = Model("m", detail=level)
        b = m.bone("b").box((10, 6, 20), STONE, center=(0, 3, 0))
        shape.row(b, shape.spots(b, "up", (0, 0.9), (0, -0.9), 5), (0.8, 1, 0.8), STONE)
        small = len(b.cubes) - 1
        shape.row(b, shape.spots(b, "up", (0, 0.9), (0, -0.9), 5), (2, 5, 3), STONE)
        count[level.name] = small, len(b.cubes) - 1 - small
    assert count == {"LITE": (0, 5), "STANDARD": (5, 5), "EPIC": (5, 5)}


def test_a_tip_makes_a_point_and_lean_goes_along_the_row():
    b = Model("m", detail=Detail.STANDARD).bone("b").box((4, 2, 20), STONE, center=(0, 1, 0))
    shape.row(b, [(0, 2, -5), (0, 2, 5)], (2, 6, 2), STONE, lean=30, tip=True, sink=0)
    s = Solids([b])
    base, tip = 1, 2
    assert s.half[tip, 0] < 0.7 * s.half[base, 0] and s.center[tip, 1] > s.center[base, 1]
    assert s.center[tip, 2] > s.center[base, 2] + 0.5                             # it leans to the end, at z = 5


@pytest.mark.parametrize("call, text", [
    ("shape.spot(m.bone('x'), 'front')", "no boxes yet"),
    ("shape.spot(b, 'top')", "unknown side 'top'"),
    ("shape.loft(b, [((0, 0, 0), 3, 3)], STONE)", "fewer than two sections"),
    ("shape.loft(b, [((0, 0, 0), 3), ((0, 9, 0), 3)], STONE)", "not \\(point, width, height\\)"),
    ("shape.row(b, [], (1, 1, 1), STONE)", "no places"),
    ("shape.trim(b, STONE, 'ring')", "unknown kind 'ring'"),
    ("shape.trim(b, STONE, box=4)", "no box 4"),
    ("shape.eyes(b, (2, 2), STONE, STONE, u=-.5)", "not on the left side"),
])
def test_wrong_calls_explain_themselves(call, text):
    m = Model("m")
    b = m.bone("b").box((8, 8, 8), STONE)
    with pytest.raises(McfaError, match=text):
        eval(call, {"shape": shape, "m": m, "b": b, "STONE": STONE, "mat": mat})


def test_boxes_of_a_shape_move_out_of_the_plane_of_others():
    m = Model("m")
    m.bone("a").box((8, 8, 8), STONE, center=(0, 4, 0))
    b = shape.round(m.bone("b"), (8, 8, 4), STONE, center=(0, 4, 2), cut=0)       # the same sides as the block it is in
    size = b.cubes[0].size
    assert all(7.8 < v < 7.99 for v in size[:2])
    free = shape.round(m.bone("c"), (6, 6, 4), STONE, center=(0, 4, 30), cut=0)
    assert free.cubes[0].size == (6, 6, 4)


@pytest.mark.parametrize("call", [
    lambda b: shape.eyes(b, (1, 2, 3), mat.eye(), STONE), lambda b: shape.eyes(b, 0, mat.eye(), STONE), lambda b: shape.eyes(b, (1, 0), mat.eye(), STONE),
    lambda b: shape.mouth(b, (0, 3, 0), 4, 0, STONE), lambda b: shape.digits(b, 0, 2, 1, STONE), lambda b: shape.spots(b, "up", (0, 0), (0, 1), 0),
    lambda b: shape.round(b, (5, 5, 5), STONE, axis="w"), lambda b: shape.row(b, [], 3, STONE),
    lambda b: shape.loft(b, [((0, 0, 0), 5, 5), ((0, 0, 0), 6, 6)], STONE), lambda b: mat.palette(7), lambda b: mat.palette("brown"),
    lambda b: mat.stripes(STONE, STONE, axis="w"), lambda b: mat.fade(STONE, STONE, axis="w"), lambda b: mat.worn(7),
])
def test_a_wrong_call_says_what_to_write(call):
    with pytest.raises(McfaError) as told:
        call(Model("m").bone("head", (0, 5, 0)).box((8, 8, 8), STONE, center=(0, 5, 0)))
    assert len(told.value.fix) > 10


@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_a_ring_is_closed_and_as_large_as_asked(axis):
    b = Model("m").bone("b", (3, 10, 1))
    shape.ring(b, 8, (2, 1.5), STONE, axis=axis)
    solids, i = Solids([b]), "xyz".index(axis)
    away = np.delete(solids.corners().reshape(-1, 3) - (3, 10, 1), i, axis=1)
    assert 8 <= np.linalg.norm(away, axis=1).max() < 8.4 and np.ptp(solids.corners()[..., i]) == pytest.approx(2, abs=0.01)
    turn = np.radians(np.arange(0, 360, 1.5))
    points = np.insert(np.column_stack([np.cos(turn), np.sin(turn)]) * 7.3, i, 0, axis=1) + (3, 10, 1)
    assert solids.depth(points).max(1).min() > 0                 # no gap anywhere
    assert solids.depth(np.array([[3, 10, 1.0]])).max() < 0      # and nothing in the middle


def test_eyes_lie_flat_beside_a_snout():
    """On a head with a narrow snout that slopes, they came to lie on top of it, looking up."""
    head = Model("m").bone("head", (0, 14, -10))
    shape.loft(head, [((0, 14.6, -8.6), 4.6, 4.4), ((0, 14.6, -11.4), 6, 5), ((0, 13.8, -13.6), 3.4, 2.8), ((0, 13.4, -16.6), 1.6, 1.5)], STONE)
    before = len(head.cubes)
    shape.eyes(head, (1.5, 1.2), mat.eye(), STONE, u=0.55, v=0.15)
    eye = Solids([head]).turn[before][:, 2]                       # its own -Z looks out
    assert -eye @ (0, 0, -1) > np.cos(np.radians(35))
    # Where it already lies flat, it stays exactly where it was asked
    head = Model("m").bone("head", (0, 14, 0)).box((8, 8, 8), STONE)
    shape.eyes(head, (1.5, 1.2), mat.eye(), STONE, u=0.5, v=0.25)
    assert Solids([head]).center[1][:2] == pytest.approx((2, 15), abs=1e-6)


@pytest.mark.parametrize("at, out", [((2, 5, -4), (0, 0, -1)), ((4, 5, -1), (1, 0, 0)), ((2, 8, 1), (0, 1, 0))])
def test_eyes_look_out_of_the_side_that_their_point_is_on(at, out):
    m = Model("m")
    head = m.bone("head", (0, 4, 0)).box(8, STONE, center=(0, 4, 0))
    made = shape.eyes(head, (1.6, 1.4), mat.eye(), STONE, at=at)
    assert np.allclose(np.array(made.shut) / 0.7, out)


def test_a_belt_goes_around_the_waist_and_not_around_the_last_piece():
    m = Model("m")
    body = m.bone("body", (0, 0, 0))
    shape.loft(body, [((0, 0, 0), 12, 10), ((0, 10, 0), 7, 6), ((0, 20, 0), 14, 8)], STONE)
    before = len(body.cubes)
    shape.trim(body, mat.color("#d8b45a"), "bands", width=1.6, at=(0.5,))
    corners = Solids([SimpleNamespace(name="belt", cubes=body.cubes[before:], pivot=body.pivot, rotation=None)]).corners().reshape(-1, 3)
    low, high = corners.min(0), corners.max(0)
    assert np.allclose([low[1], high[1]], [9.2, 10.8], atol=0.1) and 7 < high[0] - low[0] < 8.6 and 6 < high[2] - low[2] < 7.6


@pytest.mark.parametrize("pivot", [(2, 0.8, 0), (2, 9, 0)])
def test_toes_on_a_foot_without_boxes(pivot):
    foot = Model("m").bone("foot", pivot)
    shape.digits(foot, 3, 3, 1.2, STONE, claw=STONE)
    low = min(c.origin[1] for c in foot.cubes)
    assert len(foot.cubes) >= 4 and (0 <= low < 0.1 if pivot[1] < 1 else 8 < low < 9)


def grown(**more):
    b = Model("m").bone("b", (0, 0, 0))
    return b, shape.grow(b, (0, 0, 0), **({"length": 20, "thickness": 2, "material": STONE, "wild": 0} | more))


def test_what_grows_splits_as_often_as_you_say():
    even, tips = grown(forks=3, split=2, lead=0)
    assert len(tips) == 8 and len({t.point for t in tips}) == 8
    stem, tines = grown(forks=4, split=2, lead=1, spread=50)
    assert len(tines) == 5                                                               # four side branches, and the end of the stem
    assert max(t.point[1] for t in tines) == pytest.approx(20, abs=0.01)                 # which went straight on
    away = [t for t in tines if abs(t.point[0]) + abs(t.point[2]) > 0.1]
    out = sorted(np.hypot(t.point[0], t.point[2]) for t in away)
    assert len(away) == 4 and out[0] > 1.2 and out[-1] > 6                               # and none of them is a stump
    assert grown(split=1, forks=5)[1][0].point == pytest.approx((0, 20, 0))


def test_what_grows_can_stay_flat_sag_and_come_in_pairs():
    b, tips = grown(forks=3, flat="z", wild=0.6)
    assert all(abs(t.point[2]) < 1e-6 for t in tips) and max(abs(t.point[0]) for t in tips) > 3
    up, down = (np.mean([t.point[1] for t in grown(forks=3, rise=r, way=(1, 0.2, 0))[1]]) for r in (25, -25))
    assert up > 5 and down < -3
    b, tips = grown(way=(1, 1, 0.3), both=True, wild=0.4)
    left, right = ({tuple(np.round((abs(t.point[0]), *t.point[1:]), 4)) for t in tips if t.point[0] * s > 0} for s in (1, -1))
    assert left == right and len(b.cubes) % 2 == 0


def test_growing_twice_gives_the_same_and_another_seed_something_else():
    a, b, c = (grown(seed=s, wild=0.5)[1] for s in (4, 4, 5))
    assert [t.point for t in a] == [t.point for t in b] != [t.point for t in c]


@pytest.mark.parametrize("wrong", [{"forks": 9}, {"split": 0}, {"lead": 2}, {"flat": "up"}, {"thickness": (1, 2, 3)}, {"length": 0}, {"forks": 7, "split": 4, "lead": 0},
                                   {"way": (0, 0, 1), "flat": "z"}])
def test_growing_says_what_is_wrong(wrong):
    with pytest.raises(McfaError):
        grown(**wrong)


def test_what_is_strewn_lies_on_the_surface_and_stays_off_small_parts():
    b = Model("m").bone("b", (0, 8, 0)).box((16, 10, 20), STONE, center=(0, 8, 0))
    b.box((3, 3, 3), STONE, center=(0, 14, 0))
    places = shape.scatter(b, 30, seed=1)
    assert len(places) == 30 and len({p.point for p in places}) == 30
    for p in places:
        assert max(abs(p.point[0]) / 8, abs(p.point[1] - 8) / 5, abs(p.point[2]) / 10) == pytest.approx(1)
    top = shape.scatter(b, 25, "up")
    assert all(p.point[1] == pytest.approx(13) and max(abs(p.point[0]), abs(p.point[2])) > 1.5 for p in top)      # not on the knob
    gaps = [np.linalg.norm(np.subtract(p.point, q.point)) for k, p in enumerate(top) for q in top[:k]]
    assert min(gaps) > 1.2
    assert shape.scatter(b, 30, seed=1) == places != shape.scatter(b, 30, seed=2)
    assert len(shape.row(b, top, [1, 2], STONE).cubes) == 27
    level = Model("m").bone("b", (0, 8, 0)).box((16, 10, 20), STONE, center=(0, 8, 0))
    shape.row(level, shape.scatter(level, 9, ("left", "front"), upright=True), (3, 2, 1), STONE)
    heights = [np.ptp(c[:, 1]) for c in Solids([level]).corners()[1:]]
    assert heights == pytest.approx([1] * 9)                                             # all level, as wide as you said


@pytest.mark.parametrize("way", ["x", "y", "z"])
def test_bands_go_around_a_body_in_the_way_that_it_is_made(way):
    def body(axis):
        b, one = Model("m").bone("b", (0, 0, 0)), np.eye(3)["xyz".index(way)]
        shape.loft(b, [(tuple(one * k * 8), 9, 8 - k) for k in range(4)], STONE)
        return Solids([shape.trim(b, STONE, "bands", axis=axis, at=(0.2, 0.7))]).corners()
    other = body("xyz"[("xyz".index(way) + 1) % 3])
    assert np.array_equal(body(None), body(way))
    assert other.shape != body(None).shape or not np.array_equal(body(None), other)
