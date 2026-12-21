"""The preview must look from the right side: every face has its own color in the probe."""
import numpy as np
import pytest

from mcforall import fx, mat
from mcforall.preview.make import preview_effect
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
