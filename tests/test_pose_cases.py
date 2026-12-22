"""Python draws the preview and Java poses the game. Both must get the same numbers: this writes cases with answers
from Python, and PoseTest.java calculates them again."""
import json

import numpy as np

from mcforall import paths
from mcforall.export.java import rig
from mcforall.fx.parts import EASES, eased
from mcforall.model.pose import bone_matrices, light_strength
from mcforall.project import Mod

CASES = paths.TOOL_ROOT / "runtime" / "src" / "test" / "resources"
SOURCE = """
m = Model('m')
a = m.bone('a', (1, 12, -2), rotation=(10, -20, 5), light='heart')
a.box((4, 4, 4), STONE)
b = a.bone('b', (5, 14, 0))
b.box((2, 2, 2), STONE).locator('tip', (9, 14, -3))
m.clip('c', 2, loop=True).rotate('a', {0: (0, 0, 0), 0.7: (30, 50, -20), 2: (0, 0, 0)}).scale('b', {0: (1, 1, 1), 1: (1, 2, 0.5), 2: (1, 1, 1)}) \\
    .move('b', {0: (0, 0, 0), 1.2: (3, -2, 5), 2: (0, 0, 0)}).rotate('b', lambda t: (40 * t * (2 - t), 0, 25 * t * (2 - t))) \\
    .light('heart', {0: 1, 1: 0.2, 2: 1}, ease='linear')
mod.entity('m', m)
"""


def test_java_gets_the_current_cases(make):
    model = make(SOURCE).entities["m"].model
    clip, cases = model.clips["c"], []
    for t in (0.0, 0.33, 0.7, 1.1, 1.95, 2.6):
        p = (bone_matrices(model, clip, t)["b"] @ np.array([9, 14, -3, 1]))[:3]
        cases.append({"t": t, "tip": [round(float(v) / 16, 5) for v in p * (1, 1, -1)], "light": round(light_strength(clip, "heart", t), 4)})
    _write("pose_cases.json", {"rig": rig(Mod("test", "Test", "0.1.0"), model), "cases": cases})


def test_java_moves_a_camera_with_the_same_curves():
    assert all(abs(eased(e, 0)) < 1e-9 and abs(eased(e, 1) - 1) < 1e-9 for e in EASES)
    _write("ease_cases.json", {e: [round(eased(e, u / 8), 4) for u in range(9)] for e in EASES})


def _write(name: str, cases: dict):
    text, path = json.dumps(cases, indent=1) + "\n", CASES / name
    if not path.exists() or path.read_text() != text:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        raise AssertionError(f"{name} was out of date and has been rewritten: run the Java tests again")
