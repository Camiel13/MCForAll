"""Parts that go through each other in a clip are found; joints, bowls and what is meant to be so are not."""
import numpy as np
from conftest import each

from mcforall.check import overlap
from mcforall.check.checks import check
from mcforall.cli import main
from mcforall.model.pose import bone_matrices, bone_poses

ARM = """
m = Model("m")
body = m.bone("body", (0, 8, 0))
body.box((8, 12, 6), STONE, center=(0, 10, 0))
arm = body.bone("left_arm", (6.5, 15, 0))
arm.box((3, 10, 3), STONE, center=(6.6, 11, 0))
{}
c = m.clip("wave", 1, loop=True)
c.rotate("left_arm", {{0: (0, 0, 0), .5: (0, 0, {}), 1: (0, 0, 0)}}, ease="smooth")
mod.entity("m", m)
"""


def test_an_arm_that_swings_into_the_body_is_found_at_its_worst_moment(make):
    e = make(ARM.format("", 40)).entities["m"]
    [h] = overlap.find(e)
    assert {h.bone, h.into} == {"left_arm", "body"} and h.clip == "wave" and 0.35 <= h.time <= 0.65
    assert 2 < h.depth <= 3 and h.area > 20                              # the body is 6 pixels deep, so 3 is the most
    [issue] = check(make(ARM.format("", 40)))
    assert issue.level == "warn" and "clip 'wave' at 0." in issue.where and "square pixels" in issue.cause and "stays free" in issue.fix
    share = overlap.free_share(e, h)
    assert overlap.find(make(ARM.format("", 40 * share)).entities["m"]) == [] and 0 < share < 0.8


@each("more, angle", [
    ("", -90),                                                             # away from the body
    ("arm.touches(body)", 40),                                             # said to be meant
    ("arm.bone('left_hand', (6.6, 6, 0)).touches('body')\narm.touches('body')", 40),
])
def test_silent_when_it_is_right(make, more, angle):
    assert check(make(ARM.format(more, angle))) == []


def test_what_is_below_a_bone_that_touches_is_meant_too(make):
    source = ARM.format("hand = arm.bone('left_hand', (6.6, 6, 0))\nhand.box((3, 3, 3), STONE, center=(6.6, 4, 0))\nMORE", 40)
    assert check(make(source.replace("MORE", "")))
    assert check(make(source.replace("MORE", "arm.touches('body')"))) == []


def test_mirror_swaps_the_sides_of_what_it_touches(make):
    e = make("""
m = Model("m")
for side, x in (("left", 4), ("right", -4)):
    m.bone(side + "_pad", (x, 0, 0)).box((3, 3, 3), STONE, center=(x, 1.5, 0))
arm = m.bone("left_arm", (4, 9, 0))
arm.box((2, 5, 2), STONE, center=(4, 7, 0)).touches("left_pad", "right_arm")
m.mirror(arm)
mod.entity("m", m)""").entities["m"]
    assert e.model.bone("right_arm").touches == ["right_pad", "left_arm"]


NECK = """
from mcforall import rig, chains
m = Model("m")
neck = rig.chain(m.bone("body", (0, 0, 0)), "neck", [(0, 6 * i, 0) for i in range(5)])
for i, b in enumerate(neck):
    b.beam(*neck.part(i), (7, 7), STONE, axis="y", extend=0.5 + 0.02 * i, inflate=-0.03 * i)
c = m.clip("bow", 1, loop=True)
chains.bend(c, neck, {{0: (0, 0, 0), .5: ({}, 0, 0), 1: (0, 0, 0)}})
mod.entity("m", m)
"""


def test_a_bent_joint_is_no_mistake_but_curling_up_is(make):
    assert overlap.find(make(NECK.format(100)).entities["m"]) == []
    assert overlap.find(make(NECK.format(330)).entities["m"])


BOWL = """
m = Model("m")
FACES = [f for f in ("north", "south", "east", "west", "up", "down") if f not in {}]
m.bone("bowl", (0, 0, 0)).box((10, 8, 10), {{f: STONE for f in FACES}}, center=(0, 4, 0)){}
m.bone("ball", (0, 16, 0)).box((4, 4, 4), STONE, center=(0, 16, 0))
m.clip("drop", 1, loop=True).move("ball", {{0: (0, 0, 0), .5: (0, -11, 0), 1: (0, 0, 0)}})
mod.entity("m", m)
"""


def test_an_open_box_is_not_solid_unless_its_opening_is_covered(make):
    assert overlap.find(make(BOWL.format("('up',)", "")).entities["m"]) == []
    assert overlap.find(make(BOWL.format("()", "")).entities["m"])
    # The top of the box is missing from the texture because the lid hides it, not because it is open
    assert overlap.find(make(BOWL.format("()", ".box((10.2, 2, 10.2), STONE, center=(0, 8.5, 0))")).entities["m"])


@each("first, second, found", [("'open'", "'!open'", False), ("'open'", "'other'", True), ("None", "'open'", True)])
def test_bones_that_never_show_together_cannot_meet(make, first, second, found):
    e = make(f"""
m = Model("m")
m.bone("a", (0, 0, 0), visible_when={first}).box((8, 8, 8), STONE, center=(0, 4, 0))
m.bone("b", (0, 20, 0), visible_when={second}).box((4, 4, 4), STONE, center=(0, 20, 0))
m.clip("c", 1, loop=True).move("b", {{0: (0, 0, 0), .5: (0, -15, 0), 1: (0, 0, 0)}})
mod.entity("m", m)""").entities["m"]
    assert bool(overlap.find(e)) == found


def test_what_is_cut_out_of_a_skin_does_not_count(make):
    source = """
m = Model("m")
m.bone("post", (0, 0, 0)).box((4, 20, 4), STONE, center=(0, 10, 0))
flag = m.bone("flag", (0, 10, 9))
flag.box((16, 0, 8), {{"up": mat.cut(STONE, lambda p: abs(p.x) > {})}}, center=(0, 10, 9))
m.clip("c", 1, loop=True).move("flag", {{0: (0, 0, 0), .5: (0, 0, -9), 1: (0, 0, 0)}})
mod.entity("m", m)"""
    assert overlap.find(make(source.format(0)).entities["m"]) and overlap.find(make(source.format(3)).entities["m"]) == []


def test_falling_apart_may_end_in_a_heap(make):
    e = make("""
from mcforall import physics
m = Model("m")
for i in range(3):
    m.bone(f"part{i}", (0, 4 + 8 * i, 0)).box((9, 7.9, 9), STONE, center=(0, 4 + 8 * i, 0))
physics.collapse(m.clip("death", 2), ["part0", "part1", "part2"], burst=0.2)
mod.entity("m", m)""").entities["m"]
    assert e.model.clips["death"].loose == ["part0", "part1", "part2"] and overlap.find(e) == []
    e.model._overlap, e.model.clips["death"].loose = None, []
    assert overlap.find(e)


LOOKS = """
m = Model("m")
body = m.bone("body", (0, 8, 0))
body.box((14, 10, 8), STONE, center=(0, 8, 0))
head = body.bone("head", (0, 14, -2))
head.box((6, 6, 6), STONE, center=(0, 17, -3)).box((2, 2, 10), STONE, center=(0, 16, -11))
for x in (-9, 9):
    body.box((3, 14, 3), STONE, center=(x, 14, -6))
m.clip("idle", 1, loop=True{}).rotate("body", {{0: (0, 0, 0)}})
mod.entity("m", m, look=head)
"""


def test_the_head_is_turned_as_far_as_it_goes(make):
    [h] = overlap.find(make(LOOKS.format("")).entities["m"])
    assert h.look and abs(h.look[0]) == 70 and h.clip == "idle"
    [issue] = check(make(LOOKS.format("")))
    assert "head turned" in issue.where and "look=0." in issue.fix
    assert check(make(LOOKS.format(", look=" + issue.fix.split("look=")[1][:3]))) == []
    [issue] = check(make(LOOKS.replace("(-9, 9)", "(-7, 7)").format(", look=0.7")))
    assert float(issue.fix.split("look=")[1].split(";")[0]) < 0.7           # less than it has now


def test_findings_are_joined_and_the_rest_is_counted(make):
    legs = "\n".join(f"""
for side, x in (("left", 1), ("right", -1)):
    b = body.bone(f"{{side}}_{name}", (8.5 * x, 12, {z}))
    b.box((3, 9, 3), STONE, center=(8.7 * x, 8, {z}))
    for c in (one, two): c.rotate(b, {{0: (0, 0, 0), .5: (0, 0, 35 * x), 1: (0, 0, 0)}})""" for name, z in
        zip(("ant", "bee", "cow", "dog", "elk", "fox", "gnu"), range(-24, 25, 8)))
    source = f"""
m = Model("m")
body = m.bone("body", (0, 8, 0))
body.box((14, 10, 60), STONE, center=(0, 8, 0))
one, two = m.clip("one", 1, loop=True), m.clip("two", 1, loop=True)
{legs}
mod.entity("m", m)"""
    e = make(source, "lite").entities["m"]
    assert len(overlap.find(e)) == 7 and all(h.both and h.clips for h in overlap.find(e))
    issues = check(make(source, "lite"))
    assert len(issues) == 6 and "2 more pairs" in issues[-1].cause and "the other side too; also in two" in issues[0].cause


def test_many_poses_at_once_are_the_same(probe):
    m = probe.entities["probe"].model
    clip, times = m.clips["turn"], [0, 0.4, 1.7, 3.3, 5.9, 7.5]
    want = [[bone_matrices(m, clip, t)[b.name] for b in m.bones] for t in times]
    assert np.allclose(bone_poses(m, clip, times), want, atol=1e-9)
    assert np.allclose(bone_poses(m, None, [0]), [[bone_matrices(m)[b.name] for b in m.bones]])


def test_the_picture_shows_it_in_red(make, tmp_path, capsys):
    from PIL import Image
    make(ARM.format("", 40))
    assert main(["preview", "--overlap", "--project", str(tmp_path / "made")]) == 0
    image = np.asarray(Image.open(tmp_path / "made" / ".mcfa" / "preview" / "m_overlap.png")).astype(int)
    assert ((image[..., 0] > 150) & (image[..., 1] < 90)).sum() > 200
    make(ARM.format("", -90))
    capsys.readouterr()
    assert main(["preview", "--overlap", "--project", str(tmp_path / "made")]) == 0
    assert "no parts go through each other" in capsys.readouterr().out


def test_the_advice_for_a_leg_depends_on_whether_it_stands(make):
    """keep_clear on a leg that walks makes its foot slide: the advice was worse than the mistake."""
    source = """
from mcforall import gait, rig
m = Model("m")
body = m.bone("body", (0, 12, 0)).box((8, 6, 16), STONE, center=(0, 12, 0))
leg = rig.leg(body, "left_leg", [(5.4, 12, 0), (5.4, 6, 1), (5.4, 1, 0)]).dress([(2, 4), 2], STONE)
leg.foot.box((2, 2, 4), STONE, center=(5.4, 1, -1))
c = m.clip("move", 1, loop=True, speed=SPEED)
MOVE
mod.entity("m", m)"""
    def advice(move, speed=0):
        found = [i.fix for i in check(make(source.replace("MOVE", move).replace("SPEED", str(speed)))) if "goes" in i.cause and "ground" not in i.cause]
        assert found, move
        return found[0]
    lean = "c.add(leg.bones[0], rotate={0: (0, 0, 0), .5: (0, 0, Z), 1: (0, 0, 0)})"
    assert "keep_clear" in advice(lean.replace("Z", "85") + "; c.add(body, move=lambda t: (0, 20, 0))")
    assert "a leg that stands" in advice(lean.replace("Z", "85"), 0.5)
    assert "a leg that stands" in advice("c.add(body, move={0: (0, 0, 0), .5: (10, -6, 0), 1: (0, 0, 0)}); gait.stand(c, [leg])")
