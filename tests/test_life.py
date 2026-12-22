"""Poses, small life, the path of a bone in the preview, and clips that look stiff."""
import copy

import numpy as np
import pytest

from conftest import each
from mcforall import McfaError, Model, life, mat, rig, shape
from mcforall.anim.clip import EASE
from mcforall.check.review import movement
from mcforall.cli import main
from mcforall.model.pose import bone_matrices, sample

STONE = mat.color("#888888")


@pytest.fixture
def cat():
    m = Model("cat")
    body = m.bone("body", (0, 8, 0)).box((5, 5, 12), STONE, center=(0, 9, 0))
    legs = []
    for end, z in (("front", -4), ("back", 4)):
        leg = rig.leg(body, f"left_{end}", [(2, 8, z), (2, 4.5, z + 1), (2, 1, z)]).dress([2, 1.6], STONE)
        legs += [leg, leg.mirrored()]
    neck = rig.chain(body, "neck", [(0, 11, -6), (0, 13, -8), (0, 15, -10)]).dress([3, 2.6], STONE)
    head = neck[-1].bone("head", (0, 15, -10)).box((5, 5, 5), STONE, center=(0, 16, -12.5))
    m.legs, m.neck, m.head, m.body_bone = legs, neck, head, body
    m.eyes = shape.eyes(head, (1.4, 1.2), mat.eye("#ffcc00"), STONE)
    return m


def test_a_pose_is_reached_at_its_moment_and_an_action_ends_at_rest(cat):
    cat.pose("up", {"neck": -40, "head": (10, 20, 0)}, move={"body": (0, -1, 0)})
    cat.clip("nod", 1.0).poses({0.4: "up"})
    model = cat.bake()
    tracks = model.clips["nod"].tracks
    assert np.allclose(sample(tracks["neck1"]["rotation"], 0.4), (-20, 0, 0)) and np.allclose(sample(tracks["neck2"]["rotation"], 0.4), (-20, 0, 0))
    assert np.allclose(sample(tracks["head"]["rotation"], 0.4), (10, 20, 0)) and np.allclose(sample(tracks["body"]["position"], 0.4), (0, -1, 0))
    assert all(np.allclose(sample(t["rotation"], at), 0) for t in tracks.values() if "rotation" in t for at in (0, 1.0))


def test_poses_mirror_scale_and_build_on_each_other(cat):
    up = cat.pose("left_up", {"left_front_upper": (10, 20, 30)}, move={"left_front_upper": (1, 2, 3)})
    other = up.mirrored()
    assert other.turns == {"right_front_upper": (10, -20, -30)} and other.moves == {"right_front_upper": (-1, 2, 3)}
    assert up.part(0.5).turns == {"left_front_upper": (5, 10, 15)}
    more = cat.pose("more", {"head": 5}, base="left_up")
    assert more.turns == {"left_front_upper": (10, 20, 30), "head": (5, 0, 0)} and "head" not in up.turns


def test_a_pose_and_its_mirror_image_look_mirrored(cat):
    up = cat.pose("lean", {"body": (5, 12, 8), "neck": (0, 30, 10), "left_front_upper": (0, 0, 25)}, move={"body": (1, 0, 0)})
    cat.clip("a", 1).poses({0: up, 1: up})
    cat.clip("b", 1).poses({0: up.mirrored(), 1: up.mirrored()})
    model = cat.bake()
    a, b = (bone_matrices(model, model.clips[c], 0.5) for c in "ab")
    for left, right in (("head", "head"), ("left_front_foot", "right_front_foot")):
        p = {bone.name: np.append(bone.pivot, 1.0) for bone in model.bones}
        assert np.allclose((a[left] @ p[left])[:3], (b[right] @ p[right])[:3] * (-1, 1, 1), atol=1e-6)


def test_with_lag_the_tips_arrive_on_time_and_the_body_leads(cat):
    keys = {0.4: {"body": 10, "neck": 40, "head": 20}}
    cat.clip("nod", 1.0).poses(keys, ease="linear", lag=0.05)

    tracks = cat.bake().clips["nod"].tracks

    def furthest(bone):
        t = np.linspace(0, 1, 201)
        return t[np.argmax([sample(tracks[bone]["rotation"], x)[0] for x in t])]
    at = [furthest(b) for b in ("body", "neck1", "neck2", "head")]
    assert at == sorted(at) and at[-1] == pytest.approx(0.4, abs=0.011) and at[0] < at[-1] - 0.1


def test_a_loop_of_poses_closes(cat):
    cat.clip("rock", 2.0, loop=True).poses({0.5: {"body": (0, 0, 8)}, 1.5: {"body": (0, 0, -8), "neck": 20}}, lag=0.05)
    for channels in cat.bake().clips["rock"].tracks.values():
        for keys in channels.values():
            assert np.allclose(sample(keys, 0.0), sample(keys, 2.0), atol=1e-6)


def test_back_goes_too_far_and_hold_waits():
    back, hold = EASE["back"], EASE["hold"]
    u = np.linspace(0, 1, 101)
    assert back(0) == pytest.approx(0, abs=1e-9) and back(1) == 1 and 1.05 < max(map(back, u)) < 1.15
    assert [hold(x) for x in (0, 0.5, 0.99, 1)] == [0, 0, 0, 1]


@each("call, words", [
    (lambda m: m.pose("rest", {}), "taken"),
    (lambda m: m.pose("up", {"nose": 3}), "no bone or chain 'nose'"),
    (lambda m: m.clip("a", 1).poses({0.4: "up"}), "there is no pose 'up'"),
    (lambda m: m.clip("a", 1).poses({1.4: "rest"}), "outside the clip"),
    (lambda m: m.clip("a", 1).poses({0.4: "rest"}, ease="bounce"), "bounce"),
    (lambda m: m.clip("a", 1).poses({0.4: "rest"}, ease={0.5: "in"}), "not possible"),
])
def test_mistakes_with_poses_are_told(cat, call, words):
    with pytest.raises(McfaError, match=words):
        call(copy.deepcopy(cat))


def test_breathing_starts_in_the_chest_and_comes_back(cat):
    clip = cat.clip("idle", 6.0, loop=True)
    life.breathe(clip, cat.body_bone, [*cat.neck, cat.head], every=3)
    model = cat.bake()
    y = [sample(model.clips["idle"].tracks["body"]["position"], t)[1] for t in np.linspace(0, 6, 121)]
    assert min(y) == pytest.approx(0, abs=1e-6) and max(y) > 0.2 and y[0] == pytest.approx(y[-1], abs=1e-6)
    assert sum(a < 0.1 <= b for a, b in zip(y, y[1:])) == 2          # two breaths of three seconds


def test_blinks_are_irregular_closed_and_the_same_every_time(cat):
    clip = cat.clip("idle", 24.0, loop=True)
    life.blink(clip, cat.eyes, every=3)
    keys = cat.bake().clips["idle"].tracks[cat.eyes.lids[0].name]["position"]
    t = np.arange(0, 24, 0.02)
    shut = np.array([np.linalg.norm(sample(keys, x)) for x in t]) > 0.95 * np.linalg.norm(cat.eyes.shut)
    starts = t[1:][shut[1:] & ~shut[:-1]]
    gaps = np.diff(starts)
    assert len(starts) >= 8 and np.ptp(gaps[gaps > 1]) > 0.5 and not shut[0]          # also apart from two in a row
    with pytest.raises(McfaError, match="no lids"):
        life.blink(clip, shape.Eyes([], (0, 0, 0)))


def test_a_creature_that_idles_moves_over_planted_feet(cat):
    clip = cat.clip("idle", 6, loop=True)
    life.idle(clip, cat.body_bone, cat.legs, neck=[*cat.neck, cat.head], eyes=cat.eyes)
    model = cat.bake()
    idle, pivot = model.clips["idle"], {b.name: np.append(b.pivot, 1.0) for b in model.bones}
    at = [bone_matrices(model, idle, float(t)) for t in np.linspace(0, 6, 25)]
    for leg in cat.legs:
        foot = np.array([m[leg.foot.name] @ pivot[leg.foot.name] for m in at])
        assert np.ptp(foot, axis=0).max() < 0.1
    head = np.array([m["head"] @ (pivot["head"] + (0, 0, -8, 0)) for m in at])
    assert np.ptp(head, axis=0).max() > 1.0


STIFF = """
from mcforall import gait, life, rig
m = Model("cat")
body = m.bone("body", (0, 8, 0)).box((5, 5, 12), STONE, center=(0, 9, 0))
neck = rig.chain(body, "neck", [(0, 11, -6), (0, 13, -8), (0, 15, -10)]).dress([3, 2.6], STONE)
head = neck[-1].bone("head", (0, 15, -10)).box((5, 5, 5), STONE, center=(0, 16, -12.5))
idle = m.clip("idle", 6, loop=True)
IDLE
nod = m.clip("nod", 1).poses({0.4: {"body": 8, "neck": 40, "head": -20}}, lag=LAG)
mod.entity("cat", m)
"""


def test_review_names_clips_that_look_stiff(make):
    stiff = movement(make(STIFF.replace("IDLE", "").replace("LAG", "0")).entities["cat"])
    assert len(stiff) == 2 and "'idle': the body and the head never move;" in stiff[0] and "life.idle" in stiff[0]
    assert "'nod': all 4 bones" in stiff[1] and "0.4" in stiff[1] and "lag=" in stiff[1]
    only = movement(make(STIFF.replace("IDLE", "idle.add(head, rotate={0: (0, 0, 0), 3: (0, 20, 0), 6: (0, 0, 0)})").replace("LAG", "0.04")).entities["cat"])
    assert len(only) == 1 and "the body never moves" in only[0]
    assert movement(make(STIFF.replace("IDLE", "life.idle(idle, body, neck=[*neck, head])").replace("LAG", "0.04")).entities["cat"]) == []


def test_a_machine_may_stand_still(make):
    m = make("""
m = Model("press")
m.bone("frame", (0, 0, 0)).box((10, 10, 10), STONE, center=(0, 5, 0))
m.clip("idle", 2, loop=True)
mod.entity("press", m)""")
    assert movement(m.entities["press"]) == []


def test_the_path_of_a_bone_is_drawn(probe_root, capsys):
    assert main(["preview", "--trail", "arm", "--project", str(probe_root)]) == 1
    assert "needs a clip" in capsys.readouterr().err
    from mcforall.project import load
    clip = next(iter(load(probe_root).entities["probe"].model.clips))
    assert main(["preview", "probe", "--clip", clip, "--trail", "nose", "--project", str(probe_root)]) == 1
    assert "no bone or locator 'nose'" in capsys.readouterr().err
    assert main(["preview", "probe", "--clip", clip, "--trail", "arm", "--project", str(probe_root)]) == 0
    assert (probe_root / ".mcfa" / "preview" / f"probe_{clip}_trail.png").is_file()


def test_a_trail_passes_through_the_bone():
    from PIL import Image

    from mcforall.preview.render import TRAILS, Camera, trail
    camera = Camera((0, 0, -4), 0, 0, 50)
    points = np.array([[x, 0.0, 0.0] for x in np.linspace(-1, 1, 11)])
    image = trail(Image.new("RGB", (200, 200)), camera, points, np.linspace(0, 1, 11))
    (x0, y0), (x1, y1) = camera.project(points[[0, -1]], image.size)[:, :2]
    first, last = (np.array(image.getpixel((round(x), round(y)))) for x, y in ((x0, y0), (x1, y1)))
    assert np.allclose(last, TRAILS[0], atol=2) and first.sum() < last.sum() / 2
