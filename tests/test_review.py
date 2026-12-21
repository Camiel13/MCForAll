"""`mcfa review`: numbers for what a picture hides."""
import json

from mcforall.check.review import lines, review
from mcforall.cli import main
from mcforall.model.parts import branches, one_side

SOURCE = """
from mcforall import rig
m = Model("beast")
body = m.bone("body", (0, 12, 0))
body.box((10, 9, 20), STONE, center=(0, 13, 0))
neck = rig.chain(body, "neck", [(0, 16, -9), (0, 20, -13), (0, 24, -16)])
for i, b in enumerate(neck):
    b.beam(*neck.part(i), (4, 4), STONE)
head = neck[-1].bone("head", (0, 24, -16))
head.box((12, 12, 7), STONE, center=(0, 26, -19)).box((3, 3, 4), STONE, center=(0, 25, -24)).box((1, 4, 1), STONE, center=(2, 30, -18))
head.bone("jaw", (0, 23, -18)).box((3, 1, 4), STONE, center=(0, 23, -24))
leg = rig.leg(body, "left_front", [(4, 11, -7), (5, 6, -6), (5, 1, -7)])
leg.bones[0].beam(*leg.part(0), (3, 3), STONE)
leg.bones[1].beam(*leg.part(1), (2, 2), STONE)
leg.foot.box((3, 1, 4), STONE, center=(5, 0.5, -8))
leg.mirrored()
body.box((2, 2, 2), STONE, center=(0, 30, 9)).box((2, 2, 2), STONE, center=(0, 31.9, 9))
mod.entity("beast", m)
"""


def test_parts_are_what_a_person_would_name(make):
    parts = branches(make(SOURCE).entities["beast"].model)
    assert [(p.name, p.boxes) for p in parts] == [("body", 3), ("neck", 2), ("head", 4), ("left_front", 3), ("right_front", 3)]
    assert [p.name for p in one_side(parts)] == ["body", "neck", "head", "left_front"] and parts[3].twin == "right_front"


def test_review_counts_bare_faces_and_loose_boxes(make):
    r = review(make(SOURCE).entities["beast"])
    assert (r["boxes"], r["budget"]) == (15, 180)
    bare = {(f["bone"], f["face"]): f["size"] for f in r["bare"]}
    assert bare["head", "south"] == [12, 12] and bare["body", "east"] == [20, 9]
    assert len(r["loose"]) == 1 and len(r["loose"][0]) == 2 and "of bone 'body'" in r["loose"][0][0]
    text = "\n".join(lines(r))
    assert "15 of 180 boxes" in text and "touches nothing: box 2 (2x2x2 at 0,30,9)" in text


def test_the_command_writes_a_sheet(probe_root, capsys):
    assert main(["review", "--project", str(probe_root), "--json"]) == 0
    [entity] = json.loads(capsys.readouterr().out)["entities"]
    assert entity["boxes"] == 2 and entity["sheet"].endswith("probe_review.png")
    assert main(["review", "--project", str(probe_root)]) == 0
    assert "2 of 180 boxes used" in capsys.readouterr().out


def test_preview_options_name_what_is_missing(probe_root, capsys):
    assert main(["preview", "--close", "tail", "--project", str(probe_root)]) == 1
    assert "use one of: body, arm" in capsys.readouterr().err
    assert main(["preview", "--look", "50", "0", "--project", str(probe_root)]) == 1
    assert "give look=" in capsys.readouterr().err
