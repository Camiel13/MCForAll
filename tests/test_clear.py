"""Parts that are built and moved so that they stay out of each other: dressed chains and limbs, keep_clear, folded wings and arms."""
import numpy as np
import pytest

from mcforall import McfaError, Model, arms, chains, gait, mat, motion, rig, wings
from mcforall.check import overlap
from mcforall.check.planes import flicker
from mcforall.model.ir import Detail
from mcforall.model.pose import Surface, bone_matrices, sample

STONE = mat.color("#888")


def hits(make, model_source):
    return overlap.find(make(model_source + "\nmod.entity('m', m)").entities["m"])


def track(clip, bone, channel="rotation"):
    return np.array([sample(clip.tracks[bone][channel], t) for t in np.arange(0, clip.length + 1e-6, 0.05)])


# --- boxes with the right overlap ---

@pytest.mark.parametrize("size, turn", [(6, 30), (3, 60), (8, 45)])
def test_a_dressed_chain_stays_closed_when_it_bends(size, turn):
    """The outer edges of two beams at a joint: with less overlap there is a gap between them."""
    m = Model("m")
    c = rig.chain(m.bone("root", (0, 0, 0)), "tail", [(0, 0, 0), (0, 0, 20), (0, 0, 40)]).dress(size, STONE, bend=turn)
    first, second = (b.cubes[0] for b in c)
    r = size / 2
    end, start = first.origin[2] + first.size[2] - 20, 20 - second.origin[2]
    # The outside of the bend: the end of the first beam, and the start of the second turned back over the joint
    needed = r * np.tan(np.radians(turn) / 2)
    assert end == pytest.approx(needed, abs=0.06) and start == pytest.approx(needed, abs=0.06)


def test_dress_tapers_and_never_flickers():
    for detail in Detail:
        m = Model("m", detail=detail)
        body = m.bone("body", (0, 10, 0))
        tail = rig.chain(body, "tail", rig.curve((0, 10, 0), (0, 9, 10), (0, 4, 22), count=5)).dress([(7, 6), (5, 4), (2, 2)], STONE)
        neck = rig.chain(body, "neck", [(0, 10 + 4 * i, -4 * i) for i in range(4)]).dress(5, STONE, joints=True)
        leg = rig.leg(body, "left_leg", [(4, 9, 0), (6, 5, 2), (6, 1, 0)]).dress([(4, 5), 3], STONE)
        leg.foot.box((3.4, 1, 4), STONE, center=(6, 0.5, -1))
        leg.mirrored()
        built = m.bake()
        wide = [max(c.size[0] for c in built.bone(b.name).cubes) for b in tail]
        assert wide == sorted(wide, reverse=True) and wide[0] == pytest.approx(7, abs=0.2) and wide[-1] == pytest.approx(2, abs=0.8)
        assert len(neck[1].cubes) > 1 and list(flicker(built)) == []
    for wrong in (0, [3, -1], []):
        with pytest.raises(McfaError, match="sizes"):
            rig.chain(Model("m").bone("b"), "t", [(0, 0, 0), (0, 0, 5)]).dress(wrong, STONE)


# --- keep_clear ---

TAIL = """
from mcforall import chains, rig
m = Model("m")
body = m.bone("body", (0, 12, 0))
body.box((12, 10, 24), STONE, center=(0, 12, 0))
tail = rig.chain(body, "tail", [(0, 14, 12 + 5 * i) for i in range(8)]).dress([6, 2], STONE)
c = m.clip("swipe", 1.4, loop=True)
chains.bend(c, tail, {0: (0, 0, 0), .4: (20, 230, 0), .9: (20, -230, 0), 1.4: (0, 0, 0)}, spread=[.5, .25, .1, .05, .05, .03, .02])
"""
ARM = """
from mcforall import arms, chains, rig
m = Model("m")
body = m.bone("body", (0, 12, 0))
body.box((8, 12, 5), STONE, center=(0, 18, 0))
arm = rig.arm(body, "left_arm", [(5.6, 23, 0), (5.8, 18, .5), (6, 13, 0)]).dress([3, 2.4], STONE)
arm.hand.box((3, 3, 3), STONE, center=(6, 12, 0))
c = m.clip("hit", 1, loop=True)
c.add(arm.bones[0], rotate={0: (0, 0, 0), .5: (-30, 0, 35), 1: (0, 0, 0)}).add(arm.bones[1], rotate={0: (0, 0, 0), .5: (-60, 0, 40), 1: (0, 0, 0)})
"""


@pytest.mark.parametrize("source, part", [(TAIL, "tail"), (ARM, "arm")])
@pytest.mark.parametrize("around", ["", ", body", ", ['body']"])
def test_keep_clear_solves_what_the_checker_finds(make, source, part, around):
    assert hits(make, source)
    e = make(source + f"\nchains.keep_clear(c, {part}{around})\nmod.entity('m', m)").entities["m"]
    assert overlap.find(e) == []
    before = make(source + "\nmod.entity('m', m)").entities["m"].model.clips
    for name, clip in e.model.clips.items():
        for bone in clip.tracks:
            now, was = track(clip, bone), track(before[name], bone)
            assert np.abs(np.diff(now, axis=0)).max() < np.abs(np.diff(was, axis=0)).max() + 12      # no jumps
            assert np.abs(now - was).max() < 40 and np.allclose(now[0], now[-1], atol=0.01)           # a little, and a closed loop


def test_keep_clear_leaves_alone_what_is_free():
    m = Model("m")
    body = m.bone("body", (0, 12, 0))
    body.box((6, 6, 10), STONE, center=(0, 12, 0))
    tail = rig.chain(body, "tail", [(0, 12, 5 + 4 * i) for i in range(5)]).dress([4, 2], STONE)
    c = chains.wave(m.clip("idle", 2, loop=True), tail, yaw=5)
    before = m.bake().clips["idle"].tracks
    chains.keep_clear(c, tail)
    assert m.bake().clips["idle"].tracks == before


def test_keep_clear_without_any_room_does_not_jump(make):
    """A leg between two walls: it cannot be right, but it may not shake either. The checker still tells."""
    source = """
from mcforall import chains, rig
m = Model("m")
body = m.bone("body", (0, 20, 0))
body.box((8, 4, 8), STONE, center=(0, 20, 0))
leg = m.bone("left_leg", (0, 18, 0))
leg.box((4, 14, 4), STONE, center=(0, 11, 0))
for side, x in (("left", 9), ("right", -9)):
    m.bone(side + "_wall", (x, 0, 0)).box((4, 16, 12), STONE, center=(x, 8, 0))
c = m.clip("c", 1, loop=True)
c.move("left_wall", {0: (0, 0, 0), .5: (-7, 0, 0), 1: (0, 0, 0)}).move("right_wall", {0: (0, 0, 0), .5: (7, 0, 0), 1: (0, 0, 0)})
chains.keep_clear(c, leg)
mod.entity("m", m)"""
    e = make(source).entities["m"]
    assert overlap.find(e)
    turned = e.model.clips["c"].tracks.get("left_leg")
    assert turned is None or np.abs(np.diff(track(e.model.clips["c"], "left_leg"), axis=0)).max() < 15


def test_keep_clear_tells_about_a_wrong_name():
    m = Model("m")
    m.bone("body")
    with pytest.raises(McfaError, match="no bone 'bdy'"):
        chains.keep_clear(m.clip("c", 1), "body", "bdy")
    with pytest.raises(McfaError, match="not a part"):
        chains.keep_clear(m.clip("d", 1), 3)


# --- folded wings ---

@pytest.mark.parametrize("wide, high, shoulder", [(12, 12, (5, 26, -8)), (20, 10, (6, 25, -8)), (6, 16, (3, 27, -8)), (14, 13, (7, 21, -8))],
                         ids=["middle", "wide", "narrow", "low"])
@pytest.mark.parametrize("depth", [12, 30])
def test_a_folded_wing_lies_beside_the_body(make, wide, high, shoulder, depth):
    source = f"""
from mcforall import chains, rig, wings
m = Model("m")
body = m.bone("body", (0, 20, 0))
body.box(({wide}, {high}, 34), STONE, center=(0, 20, 0))
w = rig.wing(body, "left_wing", {shoulder}, 14, 18, [34, 32, 28], [15, 48, 82], STONE, mat.color("#a44"), depth={depth})
both = [w, w.mirrored()]
wings.fold(m.clip("idle", 1, loop=True), both)
close = wings.fold(m.clip("close", 1), both, amount=lambda t: t)
chains.keep_clear(close, both)
mod.entity("m", m)"""
    e = make(source).entities["m"]
    assert overlap.find(e) == []                       # folded without help, and on its way there with keep_clear
    left, right = (e.model.clips["idle"].tracks[f"{s}_wing_arm"] for s in ("left", "right"))
    assert np.allclose(left["rotation"][0][1], np.array(right["rotation"][0][1]) * (1, -1, -1))
    # Beside it, not somewhere far away: the arm still points back
    d = bone_matrices(e.model, e.model.clips["idle"], 0)["left_wing_arm"][:3, :3] @ (1, 0, 0)
    assert d[2] > 0.9


# --- arms ---

def figure(joints=((6, 23, 0), (6.4, 18, 0.5), (6.6, 13, 0))):
    m = Model("m")
    body = m.bone("body", (0, 12, 0))
    body.box((8, 12, 5), STONE, center=(0, 18, 0))
    return m, body, rig.arm(body, "left_arm" if joints[0][0] > 0 else "right_arm", joints)


def hand(built, clip, t, a):
    return (bone_matrices(built, built.clips[clip], t)[a.hand.name] @ np.append(a.joints[2], 1))[:3]


@pytest.mark.parametrize("joints", [((6, 23, 0), (6.4, 18, 0.5), (6.6, 13, 0)), ((6, 23, 0), (6, 18, 0), (6, 13, 0)), ((6, 23, 0), (11, 23, 0), (16, 23, 0)),
                                    ((-6, 23, 0), (-6.4, 18, 0.5), (-6.6, 13, 0))], ids=["hangs", "straight", "held out", "right"])
def test_a_hand_reaches_points_all_around(joints):
    m, body, a = figure(joints)
    side = 1 if joints[0][0] > 0 else -1
    points = [(6, 23, -8), (2, 20, -6), (7, 31, -1), (14, 24, 0), (9, 16, 4), (6, 14.5, 0), (10, 28, -5)]
    points = [(x * side, y, z) for x, y, z in points]
    for i, p in enumerate(points):
        c = m.clip(f"c{i}", 0.5).add(body, rotate={0: (4, 8, 3)}, move={0: (0.5, 0.5, 0.5)})
        arms.reach(c, a, p)
    built = m.bake()
    for i, p in enumerate(points):
        assert np.linalg.norm(hand(built, f"c{i}", 0.3, a) - p) < 0.05, p
        assert built.clips[f"c{i}"].short == {}


def test_a_path_in_front_and_overhead_is_smooth_between_samples_too():
    m, _, a = figure()
    c = m.clip("wave", 2, loop=True)
    arms.reach(c, a, lambda t: (6 + 4 * np.sin(np.pi * t), 24 + 7 * np.cos(np.pi * t), -4.5))
    built = m.bake()
    for t in np.arange(0.025, 2, 0.05):
        want = 6 + 4 * np.sin(np.pi * t), 24 + 7 * np.cos(np.pi * t), -4.5
        assert np.linalg.norm(hand(built, "wave", t, a) - want) < 0.15
    # The elbow hangs below or beside the line from shoulder to hand, not above it
    elbow = (bone_matrices(built, built.clips["wave"], 0.5)["left_arm_lower"] @ np.append(a.joints[1], 1))[:3]
    assert elbow[1] < 23.5


def test_reach_on_a_moving_bone_and_part_of_the_way():
    m, body, a = figure()
    head = body.bone("head", (0, 24, 0))
    c = m.clip("salute", 2).add(head, rotate={0: (0, 0, 0), 1: (10, 30, 0), 2: (0, 0, 0)})
    c.add(a.bones[0], rotate={0: (-12, 0, 0)})
    arms.reach(c, a, (5, 28, -4), on=head, amount=motion.bump(0, 0.8, 2, hold=0.4))
    built = m.bake()
    want = (bone_matrices(built, built.clips["salute"], 1)["head"] @ (5, 28, -4, 1))[:3]
    assert np.linalg.norm(hand(built, "salute", 1, a) - want) < 0.05
    for t in (0, 2):
        assert np.allclose(sample(built.clips["salute"].tracks["left_arm_upper"]["rotation"], t), (-12, 0, 0), atol=0.1)


def test_reach_too_far_is_told_and_wrong_calls_explain_themselves(make):
    from mcforall.check.checks import _clip
    m, _, a = figure()
    arms.reach(m.clip("far", 1), a, (6, 23, -20))
    built = m.bake()
    assert 9 < built.clips["far"].short["left_arm_hand"][0] < 11
    assert any("arms.reach" in i.fix for i in _clip("m", built, built.clips["far"]))
    leg = rig.leg(m.bone("hips"), "left_leg", [(2, 12, 0), (2, 6, -1), (2, 1, 0)])
    for k, (args, text) in enumerate((((leg.bones[0], (0, 0, 0)), "not an arm"), ((a, {0: (0, 0, 0)}, None, 1.0, "bounce"), "unknown easing"), ((a, (0, 0, 0), "had"), "no bone 'had'"))):
        with pytest.raises(McfaError, match=text):
            arms.reach(m.clip(f"x{k}", 1), *args)
    with pytest.raises(McfaError, match="joints"):
        rig.arm(m.bone("b"), "arm", [(0, 0, 0), (0, 1, 0)])


def test_arms_swing_against_the_legs():
    m, body, a = figure()
    leg = rig.leg(body, "left_leg", [(2, 12, 0), (2, 7, -0.5), (2, 1.5, 0)])
    leg.foot.box((3, 1.5, 5), STONE, center=(2, 0.8, -1))
    both = [a, a.mirrored()]
    walk = m.clip("walk", 1, loop=True, speed=1)
    gait.walk(walk, [leg, leg.mirrored()], lift=2)
    arms.swing(walk, both)
    built = m.bake()
    rows = []
    for t in np.arange(0, 1, 0.05):
        at = bone_matrices(built, built.clips["walk"], t)
        rows.append([(at[n] @ np.append(built.bone(n).pivot, 1))[2] for n in ("left_leg_foot", "left_arm_hand", "right_arm_hand")])
    foot, near, far = np.array(rows).T
    assert np.corrcoef(foot, near)[0, 1] < -0.85 and np.corrcoef(foot, far)[0, 1] > 0.85


def test_mirrored_arm_with_fingers():
    m = Model("m")
    a = rig.arm(m.bone("body"), "left_arm", [(6, 23, 0), (6.4, 18, 0.5), (6.6, 13, 0)], fingers=[[(6, 12, -1), (6, 10, -1), (6, 8, -1)], [(7, 12, -1), (7, 10, -1)]])
    a.dress([3, 2], STONE).fingers[0].dress([1, 0.6], STONE)
    b = a.mirrored()
    assert b.name == "right_arm" and [f.name for f in b.fingers] == ["right_arm_finger1_", "right_arm_finger2_"]
    assert b.joints[2] == (-6.6, 13, 0) and b.hand.name == "right_arm_hand" and len(b.fingers[0]) == 2 and b.fingers[0][1].cubes


def test_wings_that_beat_find_no_room_problem(make):
    """fold=0.3 on the way up uses the same place beside the body, so nothing jumps between the two."""
    m = Model("m")
    body = m.bone("body", (0, 20, 0))
    body.box((12, 12, 30), STONE, center=(0, 20, 0))
    w = rig.wing(body, "left_wing", (5, 26, -8), 14, 18, [34, 32, 28], [15, 48, 82], STONE, STONE)
    wings.beat(m.clip("fly", 1, loop=True), [w, w.mirrored()], body)
    turned = track(m.bake().clips["fly"], "left_wing_arm")
    assert np.abs(np.diff(turned, axis=0)).max() < 25 and np.allclose(turned[0], turned[-1], atol=0.01)


def test_a_folded_wing_has_no_skin_above_its_wrist(make):
    m = make("""
from mcforall import rig, wings
m = Model("m")
body = m.bone("body", (0, 20, 0)).box((10, 10, 20), STONE, center=(0, 20, 0))
w = rig.wing(body, "left_wing", (5, 24, -6), 18, 22, [44, 42, 36], [15, 48, 82], STONE, mat.membrane("#744"))
wings.fold(m.clip("idle", 1, loop=True), [w, w.mirrored()])
mod.entity("m", m, default_clip="idle")""")
    model = m.entities["m"].model
    surface, high = Surface(model), {}
    points = surface.points(model.clips["idle"], 0.5)
    for k, bone in enumerate(surface.bone):
        high[model.bones[bone].name] = max(high.get(model.bones[bone].name, 0), points[k, :, 1].max())
    assert high["left_wing_forearm_web"] < high["left_wing_forearm"] + 0.5 and high["right_wing_forearm_web"] < high["right_wing_forearm"] + 0.5
