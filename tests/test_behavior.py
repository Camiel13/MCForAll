"""Behavior and hitboxes: what Python checks and what it writes for the runtime."""
import json

import pytest

from mcforall import behavior as b
from mcforall.check.checks import check
from mcforall.errors import McfaError
from mcforall.export.gecko import definition as gecko_definition

BEAST = """from mcforall import behavior as b
m = Model('m')
body = m.bone('body', pivot=(0, 8, 0))
body.box((8, 8, 12), STONE, center=(0, 8, 0))
head = body.bone('head', pivot=(0, 10, -6))
head.box((6, 6, 6), STONE, center=(0, 10, -9))
head.locator('mouth', (0, 9, -12))
body.locator('saddle', (0, 12, 0))
tail = [body.bone('tail0', pivot=(0, 9, 6))]
tail[0].box((3, 3, 6), STONE, center=(0, 9, 9))
tail.append(tail[0].bone('tail1', pivot=(0, 9, 12)))
tail[1].box((2, 2, 6), STONE, center=(0, 9, 15))
m.clip('idle', 2, loop=True).rotate('head', {0: (0, 0, 0), 1: (3, 0, 0), 2: (0, 0, 0)}, ease='smooth')
m.clip('bite', 1).rotate('head', {0: (0, 0, 0), 0.5: (20, 0, 0), 1: (0, 0, 0)}, ease='smooth').mark('hit', at=0.5)
m.clip('hover', 1, loop=True).rotate('body', {0: (0, 0, 0), 0.5: (2, 0, 0), 1: (0, 0, 0)}, ease='smooth')
m.clip('up', 1).mark('lift', at=0.5)
m.clip('down', 1).mark('touch', at=0.5)
m.clip('death', 1).rotate('body', {0: (0, 0, 0), 1: (0, 0, 80)}, ease='smooth')
"""
FULL = BEAST + """mod.entity('m', m, seats='saddle', behavior=[b.wander(fly=0.2), b.hunt(), b.melee('bite', at='mouth'),
    b.fly(takeoff='up', land='down'), b.ride(walk=4, fly=10, attack='bite')],
    hitboxes=[b.hitbox('head', head, damage=2), b.hitbox('tail', tail, damage=0.5)])
"""


def definition(project) -> dict:
    return json.loads(json.dumps(gecko_definition(project, project.entities["m"])))


def test_a_full_beast_has_no_issues_and_reaches_the_runtime(make):
    project = make(FULL, "lite")
    assert check(project) == []
    d = definition(project)
    assert [x["type"] for x in d["behavior"]] == ["mcforall:wander", "mcforall:hunt", "mcforall:melee", "mcforall:fly", "mcforall:ride"]
    assert d["behavior"][2]["clip"] == "bite" and d["behavior"][2]["at"] == "mouth"
    assert [(p["name"], p["bone"], p["damage"]) for p in d["parts"]] == [("head", "head", 2), ("tail", "tail0", 0.5), ("tail", "tail1", 0.5)]
    assert d["death_clip"] == "death" and d["hurt_clip"] is None


def test_hitboxes_are_the_same_at_every_level(make):
    parts = {level: definition(make(FULL, level))["parts"] for level in ("lite", "standard", "epic")}
    assert parts["lite"] == parts["standard"] == parts["epic"]


def test_a_hitbox_takes_the_cubes_below_its_bone_that_no_other_one_takes(make):
    def body(hitboxes: str) -> dict:
        project = make(BEAST + f"mod.entity('m', m, hitboxes=[b.hitbox('body', body), {hitboxes}])\n", "lite")
        return next(p for p in definition(project)["parts"] if p["name"] == "body")
    alone, without_head = body(""), body("b.hitbox('head', head)")
    assert alone["width"] > without_head["width"]                     # the head sticks out in front
    assert without_head["center"][2] > alone["center"][2]             # so its centre moves back


@pytest.mark.parametrize("entity, level, text", [
    ("behavior=['run']", "error", "is not a behavior"),
    ("behavior=[b.melee('chomp')]", "error", "plays clip 'chomp'"),
    ("behavior=[b.melee('bite', at='nose')]", "error", "works from 'nose'"),
    ("behavior=[b.melee('idle')]", "error", "has no mark 'hit'"),
    ("behavior=[b.breath('bite')]", "warn", "has no mark 'fire'"),
    ("behavior=[b.fly(takeoff='bite', land='down')]", "warn", "clip 'bite' has no mark 'lift'"),
    ("behavior=[b.ride()]", "error", "has no seat"),
    ("behavior=[b.wander(fly=0.5)]", "error", "needs fly() as well"),
    ("on_death='boom'", "error", "no effect 'boom'"),
])
def test_finds(make, entity, level, text):
    issues = check(make(BEAST + f"mod.entity('m', m, {entity})\n", "lite"))
    assert [i.level for i in issues if text in i.cause] == [level], issues


def test_flying_needs_a_fly_or_hover_clip(make):
    source = BEAST.replace("m.clip('hover'", "m.clip('glide'") + "mod.entity('m', m, behavior=[b.fly(takeoff='up', land='down')])\n"
    assert [i.level for i in check(make(source, "lite")) if "no looping clip fly or hover" in i.cause] == ["error"]


def test_mistakes_in_python_say_what_to_do():
    with pytest.raises(McfaError, match="namespace"):
        b.java("dig")
    with pytest.raises(McfaError):
        b.hunt(players="sometimes")
