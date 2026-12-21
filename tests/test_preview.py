"""The preview must look from the right side: every face has its own color in the probe."""
import numpy as np
import pytest

from mcforall import fx, mat
from mcforall.preview.make import SIDES, Shot, preview, preview_effect
from mcforall.preview.render import fit, render

FACES = {"front": (180, 0, "#d8443c"), "back": (0, 0, "#3f7fd6"), "right side": (-90, 0, "#e0b52e"),
         "left side": (90, 0, "#48a84e"), "above": (180, 89, "#d9d4c8"), "below": (180, -89, "#8a4fc0")}


@pytest.mark.parametrize("side", FACES)
def test_each_side_shows_its_own_face(probe, side):
    yaw, pitch, color = FACES[side]
    m = probe.entities["probe"].model
    m.bones[1].cubes.clear()  # only the big cube
    image = np.asarray(render(m, fit(m, yaw, pitch), (80, 80), ground=False), float)[34:46, 34:46, :3]
    plate = image[image.sum(-1) > 90]  # without the black letter
    want = mat.rgb(color) / np.linalg.norm(mat.rgb(color))
    got = plate.mean(0) / np.linalg.norm(plate.mean(0))
    assert np.abs(got - want).max() < 0.06


def test_a_clip_moves_the_picture(probe):
    m = probe.entities["probe"].model
    clip, camera = m.clips["turn"], fit(m, 145, 18)
    a, b, again = (np.asarray(render(m, camera, (60, 60), clip, t)) for t in (0, 2, 6))
    assert (a != b).any() and (a == again).all()


def test_small_effect_preview_is_centered_and_visible(tmp_path):
    from PIL import Image

    burst = fx.Effect([
        fx.particles("glow", burst=12, speed=(0.8, 1.4), gravity=3.0, life=0.5, size=0.45, color="#4dff73"),
    ])
    empty = fx.Effect([])
    got = np.asarray(Image.open(preview_effect("tiny", burst, tmp_path)), float)
    ref = np.asarray(Image.open(preview_effect("empty", empty, tmp_path)), float)
    # The bright green burst should strongly differ from the empty crosshair-only preview by day and night
    diff = np.abs(got - ref).max(axis=-1)
    assert (diff > 40).sum() > 200


def _filled(image, background=(255, 0, 255)):
    """The part of the picture that the model takes, across and up."""
    shown = np.abs(np.asarray(image).astype(int) - background).sum(-1) > 30
    rows, columns = np.nonzero(shown)
    assert rows.min() > 0 and columns.min() > 0 and rows.max() < image.height - 1 and columns.max() < image.width - 1
    return (np.ptp(columns) + 1) / image.width, (np.ptp(rows) + 1) / image.height


@pytest.mark.parametrize("size", [(40, 3, 4), (3, 40, 4), (4, 4, 40), (9, 9, 9)])
def test_a_model_fills_the_picture_from_every_side(make, size):
    m = make(f"m = Model('m')\nm.bone('a').box({size}, STONE, center=(7, 30, -5))\nmod.entity('m', m)", "lite").entities["m"].model
    for _, yaw, pitch in SIDES:
        camera = fit(m, yaw, pitch)
        assert max(_filled(render(m, camera, (120, 120), ground=False, background=(255, 0, 255)))) >= 0.85, (yaw, pitch)


ROBOT = """
m = Model("robot")
body = m.bone("body", (0, 10, 0))
body.box((10, 10, 10), STONE, center=(0, 12, 0))
neck = body.bone("neck", (0, 17, 0))
neck.box((3, 6, 3), STONE, center=(0, 20, 0))
head = neck.bone("head", (0, 23, 0))
head.box((8, 6, 8), mat.color("#cc3333"), center=(0, 26, 0)).box((1, 1, 1), STONE, center=(2, 27, -4.3)).box((1, 1, 1), STONE, center=(-2, 27, -4.3))
arm = body.bone("left_arm", (5, 16, 0))
arm.box((3, 9, 3), STONE, center=(7, 12, 0))
m.mirror(arm)
{}
mod.entity("robot", m, look=[neck, head])
"""


def test_options_of_the_preview_combine(make, tmp_path):
    from PIL import Image
    e = make(ROBOT.format("m.clip('idle', 1, loop=True).rotate('body', {0: (0, 0, 0)})")).entities["robot"]
    [close] = preview(e, tmp_path, shot=Shot(close=("head",), view=(180, 0)))
    red = np.asarray(Image.open(close)).astype(int)
    assert close.name == "robot_head_view.png" and (red[..., 0] > red[..., 1] * 2).mean() > 0.4
    [plain] = preview(e, tmp_path, shot=Shot(close=("head",), view=(180, 0), plain=True))
    grey = np.asarray(Image.open(plain)).astype(int)
    assert not (grey[..., 0] > grey[..., 1] * 1.5).any()
    turned, straight, named = (np.asarray(s.draw(e, 180, 0, 90)) for s in (Shot(look=(70, 0)), Shot(), Shot(bones=True)))
    assert (turned != straight).any() and (named != straight).any()
    [sheet] = preview(e, tmp_path, "idle", [0, 0.5], shot=Shot(plain=True))
    assert sheet.name == "robot_idle_plain.png"


def test_what_is_in_front_of_the_part_in_focus_is_left_out(make):
    e = make("""
m = Model("m")
m.bone("inside").box((6, 6, 6), mat.color("#cc3333"), center=(0, 6, 0))
m.bone("wall").box((20, 20, 1), STONE, center=(0, 6, -12))
m.bone("hat").box((7, 2, 7), STONE, center=(0, 8, 0))
mod.entity("m", m)""").entities["m"]
    image = np.asarray(Shot(close=("inside",)).draw(e, 180, 0, 90)).astype(int)
    assert (image[45:80, 30:60, 0] > image[45:80, 30:60, 1] * 2).all()          # the wall is gone
    assert (image[14:18, 30:60, 0] < image[14:18, 30:60, 1] * 1.5).all()        # what touches it stays


def test_the_head_turns_as_in_the_game(make):
    """The signs of the runtime (Animator.turnHead) and the pack: yaw to its right, pitch down, and the head takes the larger share."""
    from mcforall.model.pose import bone_matrices, looking
    e = make(ROBOT.format("m.clip('idle', 1, loop=True, look=0.5).rotate('head', {0: (0, 10, 0)})")).entities["robot"]
    nose = [(bone_matrices(e.model, looking(clip, e.look, *turn), 0.0)["head"][:3, :3] @ (0, 0, -1)).round(3)
            for clip, turn in ((None, (60, 0)), (None, (0, 30)), (None, (400, 0)), (e.model.clips["idle"], (60, 0)))]
    side = [np.degrees(np.arctan2(-n[0], -n[2])) for n in nose]
    assert side[0] == pytest.approx(60, abs=0.1) and nose[1][1] == pytest.approx(-0.5, abs=0.01)
    assert side[2] == pytest.approx(e.look.yaw, abs=0.1) and side[3] == pytest.approx(40, abs=0.1)
    assert looking(None, e.look, 60, 0).tracks["head"]["rotation"][0][1][1] == pytest.approx(40, abs=0.01)
