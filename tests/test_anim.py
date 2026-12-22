"""Building blocks for clips: planted feet, trailing chains, wings and attacks."""
from types import SimpleNamespace

import numpy as np
import pytest

from mcforall import arms, attack, chains, gait, mat, motion, rig, wings
from mcforall.check.checks import check
from mcforall.check.overlap import find
from mcforall.check.motion import FOOT_SLIP, sinks, slips
from mcforall.anim.solve import euler
from mcforall.errors import McfaError
from mcforall.model.builder import Model
from mcforall.model.pose import Surface, bone_poses, on_base, rotation_matrix, sample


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


def test_a_leg_without_a_knee_stays_on_the_ground_and_under_the_body():
    m = Model("pig")
    skin = mat.color("#c08080")
    body = m.bone("body", (0, 8, 0))
    body.box((8, 7, 14), skin, center=(0, 9.5, 0))
    legs = []
    for z in (-5, 5):
        leg = rig.leg(body, f"left_{z + 5}", [(2.5, 7, z), (2.5, 1, z)]).dress(3, skin)
        leg.foot.box((3, 1, 3), skin, center=(2.5, 0.5, z))
        legs += [leg, leg.mirrored()]
    c = m.clip("walk", 0.6, loop=True, speed=1)
    gait.body(c, body, bob=0.4)
    gait.walk(c, legs, lift=1.5)
    built = m.bake()
    found = list(slips(built.clips["walk"], Surface(built)))
    assert len(found) == 4 and all(error < FOOT_SLIP and low > -0.3 for _, _, error, low in found) and not built.clips["walk"].short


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


def _steps(model, clip, bones):
    """The largest turn in one sample, in degrees, per bone."""
    c = model.clips[clip]
    times = np.arange(0, c.length + 1e-6, 0.05)
    return [np.abs(np.diff([sample(c.tracks[b.name]["rotation"], t) for t in times], axis=0)).max() for b in bones]


@pytest.mark.parametrize("out", [0, 3], ids=["straight legs", "knees outward"])
def test_legs_that_are_pulled_up_do_not_tremble(out):
    """The hips move a little with the body. The foot comes to its place, or as near as it can, without jumping between two answers."""
    m = Model("m")
    body = m.bone("body", (0, 20, 0))
    body.box((10, 10, 20), mat.color("#888"), center=(0, 22, 0))
    legs = []
    for z, name in ((-10, "front"), (11, "back")):
        leg = rig.leg(body, f"left_{name}", [(6, 19, z), (6 + out, 11, z + 3), (6 + out, 2, z - 1)])
        leg.foot.box((6, 2, 8), mat.color("#888"), center=(6 + out, 1, z - 3))
        legs += [leg, leg.mirrored()]
    fly = m.clip("fly", 1, loop=True)
    fly.add(body, rotate=lambda t: (3 * np.sin(6.2832 * t), 0, 2 * np.cos(6.2832 * t)), move=lambda t: (0, 3 * np.sin(6.2832 * t), 0))
    gait.tuck(fly, legs)
    start = m.clip("start", 1, loop="hold")
    gait.tuck(start, legs, amount=motion.step(0, 1))
    built = m.bake()
    assert max(_steps(built, "fly", [b for leg in legs for b in leg.bones])) < 1
    assert max(_steps(built, "start", [b for leg in legs for b in leg.bones[:-1]])) < 20
    assert all(miss < 1.5 for miss, _ in built.clips["fly"].short.values())


def test_a_foot_out_of_reach_is_told(beast):
    from mcforall.check.checks import _clip
    c = beast.clip("jump", 1.0)
    c.add(beast.body, move={0: (0, 0, 0), 0.5: (0, 14, 0), 1: (0, 0, 0)})
    gait.stand(c, beast.legs)
    built = beast.bake()
    miss, when = built.clips["jump"].short["left_front_foot"]
    assert 10 < miss < 14.5 and when == pytest.approx(0.5)
    issues = [i for i in _clip("m", built, built.clips["jump"]) if "away from its place" in i.cause]
    assert len(issues) == 2 and "the other side too" in issues[0].cause and "0.50s" in issues[0].where


def test_a_leg_takes_the_same_pose_for_the_same_place():
    """Whatever it did before: that is what keeps a loop closed. A hock and legs that stand out sideways too."""
    from mcforall.anim.solve import limb
    for joints in ([(4, 18, 8), (5, 11, 4), (5, 6, 9), (5, 2, 7)], [(4, 4, 0), (8, 8, 2), (12, 0.7, 3)], [(5, 20, 0), (5, 11, 2), (5, 2, 0)]):
        bend, end = limb(joints), np.array(joints[-1], float)
        for shift in ((0, 1, 2), (1, 2, -3), (-1, 0.5, 1)):
            turns, whole, miss = bend(end + shift)
            again, _, _ = bend(end + shift, 0.0, [(100.0, 0.0, 0.0)] * 4)
            assert miss < 1e-6 and np.allclose(turns, again)
        turns, whole, miss = bend(end)
        assert miss < 1e-6 and np.allclose(whole, np.eye(3), atol=1e-6)


def _walker(length: float):
    m = Model("m")
    hips = m.bone("hips", (0, 14, 0))
    hips.box((8, 4, 5), "#808080", center=(0, 15, 0))
    leg = rig.leg(hips, "left_leg", [(2.4, 13.5, 0), (2.5, 7.5, -0.6), (2.5, 2, 0)]).dress(3, "#606060")
    leg.foot.box((3.8, 2, 6), "#606060", center=(2.5, 1, -1))
    gait.walk(m.clip("walk", length, loop=True, speed=2), [leg, leg.mirrored()])
    return m.bake().clips["walk"]


def test_a_body_comes_down_for_long_steps():
    short, middle, long, far = (_walker(x) for x in (0.2, 0.3, 0.6, 1.2))
    assert "hips" not in short.tracks and not short.fits                    # nothing to do for small steps
    down = [v[1] for _, v in long.tracks["hips"]["position"]]
    assert -2.5 < min(down) < middle.tracks["hips"]["position"][0][1][1] < 0 and not long.fits and not long.short
    assert set(far.fits) == {"left_leg_foot", "right_leg_foot"} and 0.5 < far.fits["left_leg_foot"] < 0.9
    assert not _walker(far.fits["left_leg_foot"] - 0.02).fits                # and the length that it names is really possible


def _snake():
    m = Model("m")
    body = m.bone("body", (0, 4, 0))
    neck = rig.chain(body, "neck", rig.curve((0, 4, 0), (0, 4, -12), (0, 12, -20), (0, 20, -20), count=5)).dress([(8, 7), (6, 6)], "#808080")
    tail = rig.chain(body, "tail", [(0, 4 - 0.2 * i, 7 * i) for i in range(11)]).dress([(8, 7), (8, 7), (2, 2)], "#808080")
    return m, body, neck, tail


def _track(m, clip, bones):
    """Where every joint of these bones is, per moment, on the ground and not in the model."""
    built = m.bake()
    c, times = built.clips[clip], np.linspace(0, built.clips[clip].length, 13)
    at = {b.name: k for k, b in enumerate(built.bones)}
    poses = bone_poses(built, c, times)
    return np.array([[(p[at[b.name]] @ np.append(b.pivot, 1))[:3] - (0, 0, c.speed * 16 * t) for b in bones] for t, p in zip(times, poses)])


@pytest.mark.parametrize("way, k", [("side", 0), ("up", 1)])
def test_who_slithers_follows_its_own_track(way, k):
    m, body, neck, tail = _snake()
    chains.slither(m.clip("go", 1.6, loop=True, speed=2.2), tail, wide=6, way=way)
    path = _track(m, "go", list(tail)[4:]).reshape(-1, 3)                      # where the swing is not growing any more
    passed = 1.6 * 2.2 * 16
    turn = 2 * np.pi * path[:, 2] / (passed / round(passed * 1.2 / 70))
    waves = np.column_stack([np.sin(turn), np.cos(turn), np.ones(len(turn)), path[:, 2] * 0 + 1])
    fit, *_ = np.linalg.lstsq(waves, path[:, k], rcond=None)
    assert np.abs(waves @ fit - path[:, k]).max() < 0.7 and 5.9 < np.hypot(*fit[:2]) < 6.4
    still = m.clip("rest", 3, loop=True)
    chains.slither(still, tail, wide=6, way=way)
    place = _track(m, "rest", tail)
    assert np.allclose(place, place[0]) and np.ptp(place[0, :, k]) > 6          # without speed it lies still, in its bends
    with pytest.raises(McfaError, match="three bones"):
        chains.slither(still, list(tail)[:2])


def test_a_chain_that_lies_low_stays_low():
    m, body, neck, tail = _snake()
    c = m.clip("idle", 2, loop=True)
    chains.wave(c, tail, pitch=2)
    chains.rest_on_ground(c, tail)
    assert _track(m, "idle", tail)[..., 1].max() < 8


def test_two_chains_on_one_point_are_a_joint():
    m, body, neck, tail = _snake()
    m.clip("rear", 1).rotate(neck[0], {0: (0, 0, 0), 0.5: (-40, 0, 0), 1: (0, 0, 0)})
    assert not find(SimpleNamespace(model=m.bake(), default_clip=None, look=None))


def test_hopping_lands_softly_and_stands_still(beast):
    c = beast.clip("hop", 0.8, loop=True, speed=2.5)
    gait.hop(c, beast.body, beast.legs, high=9, step="block.grass.step")
    m = Model("m")
    jelly = m.bone("jelly", (0, 6, 0)).box((12, 12, 12), "#60c040")
    gait.hop(m.clip("hop", 0.9, loop=True, speed=2), jelly, high=9)
    for model, clip in ((beast, "hop"), (m, "hop")):
        built = model.bake()
        surface = Surface(built)
        slid = [(b, round(e, 1), round(low, 1)) for b, _, e, low in slips(built.clips[clip], surface) if e > 8 or low < -0.5]
        height = [surface.points(built.clips[clip], t)[..., 1].min() for t in np.linspace(0, built.clips[clip].length, 33)]
        assert not slid and max(height) > 7 and sum(h < 0.5 for h in height) > 10
        ys = np.array([v[1] for _, v in built.clips[clip].tracks["jelly" if model is m else "body"]["position"]])
        assert np.abs(np.diff(ys, 2)).max() < 2.5                             # no jerk when it lands or leaves
    assert len(beast.bake().clips["hop"].sounds) == 1


def test_wheels_roll_over_the_ground():
    m = Model("m")
    big = m.bone("big", (5, 8, 0)).box((2, 16, 16), "#808080")
    one = 2 * np.pi * 8 / 32                                                  # seconds of one turn
    gait.roll(m.clip("go", one, loop=True, speed=2), big)
    built = m.bake()
    assert built.clips["go"].tracks["big"]["rotation"][-1][1][0] == pytest.approx(360, abs=0.01)
    under = bone_poses(built, built.clips["go"], [0.02])[0][0] @ (5, 0, 0, 1)
    assert under[2] == pytest.approx(2 * 16 * 0.02, abs=0.05)                  # its lowest point goes along with the ground
    with pytest.raises(McfaError, match="seconds long"):
        gait.roll(m.clip("wrong", one * 1.4, loop=True, speed=2), big)


@pytest.mark.parametrize("joints", [((4, 8, 0), (4, 2, 0)), ((4, 8, 0), (4, 5, 1), (4, 2, 0)), ((4, 8, 0), (9, 9, 0), (12, 1, 0))])
def test_legs_that_hang_on_nothing_walk_as_well(joints):
    m = Model("m")
    legs = [rig.leg(m, "left_leg", joints).dress([2] * (len(joints) - 1), "#808080")]
    legs[0].bones[-1].box((3, 1.5, 4), "#808080", center=(joints[-1][0], 0.75, 0))
    legs.append(legs[0].mirrored())
    gait.walk(m.clip("walk", 1, loop=True, speed=1), legs, lift=1)
    gait.stand(m.clip("idle", 1, loop=True), legs)
    turned = m.bake().clips["walk"].tracks["left_leg_foot" if len(joints) > 2 else legs[0].bones[0].name]
    assert turned


FEATHERS = """from mcforall import gait, rig, wings
m = Model('m')
body = m.bone('body', (0, 12, 0)).box((8, 8, 16), STONE, center=(0, 12, 0))
left = rig.feathered(body, 'left_wing', (3.6, 15, -4), 9, 10, 22, STONE, mat.feather('#554433', '#221100'))
both = [left, left.mirrored()]
wings.fold(m.clip('idle', 2, loop=True), both)
wings.beat(m.clip('fly', 1, loop=True), both, body=body)
half = m.clip('open', 1)
wings.fold(half, both, lambda t: 1 - t)
mod.entity('m', m, width=0.6, height=1)
"""


@pytest.mark.parametrize("detail", ["lite", "standard", "epic"])
def test_a_wing_with_feathers_folds_beside_the_body(make, detail):
    project = make(FEATHERS, detail=detail)
    assert [i for i in check(project) if "box" not in i.cause] == []
    model = project.entities["m"].model
    n = {b.name: k for k, b in enumerate(model.bones)}
    at = lambda clip, t: Surface(model).points(model.clips[clip], t)
    flat, away = at("fly", 0.25), at("idle", 0)
    assert np.abs(flat[..., 0]).max() > 34 and np.abs(away[..., 0]).max() < 16          # spread, and closed
    assert away[..., 2].max() > 14 and away[..., 1].min() > 2                           # to the back, and off the ground
    places = away.reshape(-1, 3)
    assert np.abs(places[places[:, 2] > 16, 0]).max() < np.abs(places[:, 0]).max() - 3   # closing in on the tail
    for clip, t in (("idle", 0), ("fly", 0.3), ("open", 0.5)):                          # and both sides are the same
        places = at(clip, t).reshape(-1, 3)
        assert np.allclose(sorted(np.round(places[:, 0], 2)), sorted(np.round(-places[:, 0], 2)), atol=0.05)
    assert sum(name.startswith("left_wing") for name in n) == 19                        # the skeleton is the same on every level
    assert sum(len(b.cubes) for b in model.bones if b.name.startswith("left_wing")) == (19 if detail == "lite" else 35)


def test_a_wave_in_three_directions_comes_back_to_where_it_began():
    round_ = motion.wave(4, x=2, z=3)
    assert round_(0) == pytest.approx((0, 0, 3)) and round_(1) == pytest.approx((2, 0, 0), abs=1e-9) and round_(4) == pytest.approx(round_(0))
    assert motion.wave(4)(1) == pytest.approx(1)


def test_zero_is_the_rest_pose_and_one_number_a_size():
    m = Model("m")
    m.bone("a", (0, 0, 0)).box(4, "#808080")
    c = m.clip("c", 1).rotate("a", {0: 0, 0.5: (10, 0, 0), 1: 0}).scale("a", {0: 1, 1: 2}).build()
    assert sample(c.tracks["a"]["rotation"], 1) == (0, 0, 0) and sample(c.tracks["a"]["scale"], 1) == (2, 2, 2)
    still = m.clip("still", 1).rotate("a", (0, 40, 0)).scale("a", 0.5).build().tracks["a"]
    assert sample(still["rotation"], 0.7) == (0, 40, 0) and sample(still["scale"], 0.7) == (0.5, 0.5, 0.5)
    for wrong in ({0: 5}, 5, (1, 2)):
        with pytest.raises(McfaError):
            m.clip("d", 1).rotate("a", wrong)


def test_a_wing_opens_without_a_jump(make):
    model = make(FEATHERS).entities["m"].model
    tips = np.array([Surface(model).points(model.clips["open"], t).reshape(-1, 3) for t in np.arange(0, 1.001, 0.05)])
    assert np.linalg.norm(np.diff(tips, axis=0), axis=2).max() < 7


def test_a_wing_with_feathers_says_what_is_wrong():
    body = Model("m").bone("body", (0, 12, 0)).box(8, "#808080")
    for wrong in ({"count": (1, 2, 3)}, {"count": (4, 4)}, {"length": 0}):
        with pytest.raises(McfaError):
            rig.feathered(body, "left_wing", (4, 14, 0), **({"arm": 5, "forearm": 6, "length": 9, "bone": "#808080", "feather": "#808080"} | wrong))


def held(way=None, amount=1.0, turned=(0, 0, 0), points=(0, 1, 0)):
    """Where a staff points while the arm goes up and the body bows, per moment."""
    m = Model("m")
    body = m.bone("body", (0, 12, 0)).box((6, 12, 4), "#808080", center=(0, 18, 0))
    arm = rig.arm(body, "left_arm", [(4, 23, 0), (5, 18, 0.5), (5, 13, -1)]).dress([2, 2], "#808080")
    staff = arm.hand.bone("staff", (5, 12, -1.5), rotation=turned).box((1, 24, 1), "#808080", center=(5, 14, -1.5))
    c = m.clip("cast", 1).rotate(body, {0: 0, 0.5: (20, 30, 0), 1: 0})
    arms.reach(c, arm, (6, 26, -8), amount=motion.bump(0, 0.4, 1))
    arms.hold(c, staff, way, points, amount)
    model = m.bake()
    k = [b.name for b in model.bones].index("staff")
    return np.array([p[k][:3, :3] @ points for p in bone_poses(model, model.clips["cast"], np.arange(0, 1.001, 0.05))]), model


@pytest.mark.parametrize("turned", [(0, 0, 0), (10, 40, -20)])
def test_what_is_held_stays_as_it_was_or_points_where_you_say(turned):
    up = rotation_matrix(*turned) @ (0, 1, 0)
    assert np.allclose(held(turned=turned)[0], up, atol=0.01)
    assert np.allclose(held((0, 0.5, -1), turned=turned)[0], np.array([0, 0.5, -1]) / np.hypot(0.5, 1), atol=0.01)
    ways = held({0: (0, 1, 0), 1: (0, 0, -1)}, turned=turned)[0]
    assert ways[0] == pytest.approx((0, 1, 0), abs=0.01) and ways[-1] == pytest.approx((0, 0, -1), abs=0.01)


def test_holding_can_come_and_go():
    free, half = held(amount=0)[0], held((0, 0, -1), amount=motion.bump(0, 0.4, 1))[0]
    assert free[10] @ (0, 1, 0) < 0.6                                                    # the arm takes it along
    assert np.allclose(half[[0, -1]], (0, 1, 0), atol=0.01) and half[8] == pytest.approx((0, 0, -1), abs=0.01)
    assert np.degrees(np.arccos(np.clip((half[1:] * half[:-1]).sum(1), -1, 1))).max() < 40      # without a jump
    for wrong in ((0, 0, 0), {0: (0, 0, 0)}):
        with pytest.raises(McfaError):
            held(wrong)
