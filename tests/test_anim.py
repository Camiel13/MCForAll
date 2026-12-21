"""Building blocks for clips: planted feet, trailing chains, wings and attacks."""
import numpy as np
import pytest

from mcforall import attack, chains, gait, mat, motion, rig, wings
from mcforall.check.motion import FOOT_SLIP, sinks, slips
from mcforall.anim.solve import euler
from mcforall.errors import McfaError
from mcforall.model.builder import Model
from mcforall.model.pose import Surface, on_base, rotation_matrix, sample


@pytest.fixture
def beast():
    """A simple creature on four legs with a tail and wings."""
    skin = mat.color("#806040")
    m = Model("beast")
    body = m.bone("body", (0, 20, 0))
    body.box((10, 10, 30), skin, center=(0, 22, 0))
    legs = []
    for z, name in ((-10, "front"), (10, "back")):
        left = rig.leg(body, f"left_{name}", [(5, 20, z), (5, 11, z + (2 if z < 0 else -2)), (5, 2, z)])
        left.bones[0].beam(*left.part(0), (4, 4), skin)
        left.bones[1].beam(*left.part(1), (3, 3), skin)
        left.foot.box((4, 2, 5), skin, center=(5, 1, z - 1))
        legs += [left, left]
    tail = rig.chain(body, "tail", rig.curve((0, 24, 15), (0, 22, 30), (0, 20, 50), count=4))
    for i, bone in enumerate(tail):
        bone.beam(*tail.part(i), (3, 3), skin)
    wing = rig.wing(body, "left_wing", (5, 27, 0), 12, 14, (24, 22, 18), (5, 45, 90), skin, skin)
    m.legs = [legs[0], legs[0].mirrored(), legs[2], legs[2].mirrored()]
    m.tail, m.wings, m.body = tail, [wing, wing.mirrored()], body
    return m


def test_angles_survive_a_round_trip():
    for angles in ((10, 20, 30), (-70, 40, 5), (100, -60, -120), (0, 0, 0)):
        m = rotation_matrix(*angles)
        assert np.allclose(rotation_matrix(*euler(m)), m, atol=1e-6)


def test_feet_stand_still_while_the_body_walks_over_them(beast):
    c = beast.clip("walk", 1.0, loop=True, speed=1.5)
    gait.body(c, beast.body, lower=1.5)
    gait.walk(c, beast.legs, lift=3)
    built = beast.bake()
    found = list(slips(built.clips["walk"], Surface(built)))
    assert found and all(error < FOOT_SLIP and low > -1 for _, _, error, low in found)


def test_walking_needs_a_speed(beast):
    with pytest.raises(McfaError, match="speed"):
        gait.walk(beast.clip("walk", 1.0, loop=True), beast.legs)


def test_a_tail_follows_late_and_loops(beast):
    c = beast.clip("sway", 2.0, loop=True)
    c.add(beast.body, rotate=lambda t: (0, 20 * motion.wave(2.0)(t), 0))
    chains.follow(c, beast.tail)
    tracks = beast.bake().clips["sway"].tracks
    last = tracks[beast.tail.bones[-1].name]["rotation"]
    assert np.allclose(last[0][1], last[-1][1], atol=0.5)
    assert max(abs(v[1]) for _, v in last) > 2


def test_a_tail_lies_on_the_ground(beast):
    beast.clip("idle", 1.0, loop=True).rotate("body", {0: (0, 0, 0)})
    for name, rest in (("fall", False), ("lie", True)):
        c = beast.clip(name, 1.0, loop="hold")
        c.add(beast.body, move={0: (0, 0, 0), 1: (0, -16, 0)}, rotate={0: (0, 0, 0), 1: (-14, 0, 0)})
        gait.stand(c, beast.legs)
        if rest:
            chains.rest_on_ground(c, beast.tail)
    built = beast.bake()
    surface = Surface(built)
    deep = {n: [b for b, _, _ in sinks(built.clips[n], built.clips["idle"], surface) if b.startswith("tail")] for n in ("fall", "lie")}
    assert deep["fall"] and not deep["lie"]


def test_wings_mirror_and_fold_small(beast):
    c = beast.clip("fold", 1.0, loop="hold")
    wings.fold(c, beast.wings, motion.step(0, 1))
    built = beast.bake()
    clip = built.clips["fold"]
    for name in ("arm", "forearm", "finger1"):
        left, right = (sample(clip.tracks[f"{side}_wing_{name}"]["rotation"], 1.0) for side in ("left", "right"))
        assert np.allclose(left, (right[0], -right[1], -right[2]), atol=0.01)
    surface = Surface(built)
    mine = np.array([built.bones[k].name.startswith("left_wing") for k in surface.bone])
    spread, folded = (np.ptp(surface.points(clip, t)[mine][..., 0]) for t in (0.0, 1.0))
    assert folded < spread * 0.45


def test_a_strike_pulls_back_hits_and_recovers(beast):
    c = beast.clip("bite", 1.0)
    strike = attack.Strike(c, windup=0.4, hit=0.5, hold=0.1)
    curve = strike(-10, 30)
    assert curve(0) == 0 and curve(0.4) == pytest.approx(-10) and curve(0.5) == pytest.approx(30) and abs(curve(1.0)) < 1e-6
    assert beast.bake().clips["bite"].marks == {"hit": 0.5}
    with pytest.raises(McfaError, match="order"):
        attack.Strike(c, windup=0.6, hit=0.5)


def test_moments_have_to_be_inside_the_clip(beast):
    with pytest.raises(McfaError, match="outside"):
        beast.clip("a", 1.0).mark("hit", 1.5)


def test_flow_passes_through_its_keys_without_overshoot():
    line = motion.curve({0: 0, 1: 10, 2: 10, 3: 4})
    assert [round(line(t), 6) for t in (0, 1, 2, 3)] == [0, 10, 10, 4]
    assert max(line(t / 50) for t in range(151)) <= 10 + 1e-9


def test_an_action_keeps_the_base_for_other_bones(beast):
    beast.clip("idle", 1.0, loop=True).rotate("body", {0: (5, 0, 0)})
    beast.clip("wag", 2.0).rotate(beast.tail.bones[0], {0: (0, 9, 0)})
    built = beast.bake()
    shown = on_base(built.clips["wag"], built.clips["idle"])
    assert sample(shown.tracks["body"]["rotation"], 1.7) == (5, 0, 0) and beast.tail.bones[0].name in shown.tracks


@pytest.mark.parametrize("count", [6, 8])
def test_legs_that_stand_out_sideways_walk_on_planted_feet(count):
    """A spider or a crab: the feet stand still on the ground and the knees stay up."""
    from mcforall import gait
    from mcforall.check.motion import slips
    from mcforall.model.pose import Surface, bone_matrices
    m = Model("spider")
    body = m.bone("body", (0, 5, 0))
    legs = []
    for i in range(count // 2):
        z = i * 6 - 9
        leg = rig.leg(body, f"left_{i}", [(4, 4, z / 2), (8, 8, z * 0.8), (12, 0.7, z)])
        leg.foot.box((1.5, 0.7, 1.5), mat.color("#888888"), center=(12, 0.35, z))
        legs += [leg, leg.mirrored()]
    walk = m.clip("walk", 0.4, loop=True, speed=1.7)
    gait.body(walk, body, bob=0.3)
    gait.walk(walk, legs, lift=2, toes=0)
    baked = m.bake()
    found = list(slips(baked.clips["walk"], Surface(baked)))
    assert len(found) == count and max(slip for _, _, slip, _ in found) < 1 and min(low for *_, low in found) > -0.1
    for t in (0, 0.1, 0.2, 0.3):
        at = bone_matrices(baked, baked.clips["walk"], t)
        for leg in legs:
            knee, foot = ((at[b.name] @ (*b.pivot, 1))[1] for b in leg.bones[1:])
            assert knee > foot + 2
