"""Behavior and hitboxes: what Python checks and what it writes for the runtime."""
import json
import math

import numpy as np
import pytest

from conftest import each
from mcforall import behavior as b, fx, mat
from mcforall.check.checks import check
from mcforall.errors import McfaError
from mcforall.export.java import definition as gecko_definition, java_files, params
from mcforall.model import ir
from mcforall.model.builder import Model
from mcforall.model.hull import hull
from mcforall.model.solid import Solids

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


@each("entity, level, text", [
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


ATTACK = """
from mcforall import behavior as b, fx, sound
m = Model('m')
m.bone('body', (0, 8, 0)).box((8, 8, 8), STONE, center=(0, 8, 0)).locator('fist', (0, 6, -6))
c = m.clip('slam', 1.4).rotate('body', {0: (0, 0, 0), 0.4: (-20, 0, 0), 0.9: (30, 0, 0), 1.4: (0, 0, 0)})
c.mark('up', 0.3).mark('down', 0.9)
"""


def test_an_attack_of_your_own(make):
    project = make(ATTACK + """
mod.entity('minion', m, behavior=[b.hunt()])
mod.entity('m', m, behavior=[b.hunt(), b.on('low', flag='angry'), b.attack('slam',
    b.at('up', leap=True, until='down', sound=sound.whoosh()),
    b.at('down', radius=4, damage=8, push=10, inflict=('slowness', 3), effect=fx.burst(), flag='tired'),
    b.at(['up', 'down'], to='spot', effect=fx.burst('spark')),
    b.at('down', at='fist', throw='snowball', summon='minion', count=2), when='angry', cooldown=5)])
""")
    assert not check(project)
    data = params(project, project.entities["m"].behavior[2])
    assert data["range"] == [0, 16] and data["clip"] == "slam" and data["cooldown"] == 5
    up, down, spot, throw = data["steps"]
    assert (up["to"], up["leap"], up["until"], up["marks"]) == ("target", True, "down", ["up"])
    assert (down["to"], down["at"], down["radius"], down["inflict"]) == ("self", "feet", 4, [["minecraft:slowness", 3, 1]])
    assert (spot["to"], spot["at"], spot["marks"]) == ("spot", "feet", ["up", "down"])
    assert (throw["to"], throw["at"], throw["from"], throw["throw"], throw["summon"]) == ("target", "hand", "fist", "minecraft:snowball", "made:minion")
    assert up["sound"] and down["effect"] != spot["effect"] and all(e.split(":")[1] in project.effects for e in (down["effect"], spot["effect"]))
    assert ir.states(project.entities["m"]) == ["angry", "tired"]


def test_how_far_an_attack_reaches():
    assert b.attack("a", b.at("hit", radius=5, damage=1)).params["range"] == [0, 4]
    assert b.attack("a", b.at("hit", damage=1)).params["range"] == [0, 16]
    assert b.attack("a", b.at("go", dash=9, radius=1, damage=3, until="stop")).params["range"] == [0, 16]
    assert b.attack("a", b.at("hit", heal=4), range=(3, 9)).params["range"] == [3, 9]


@each("step, cause", [
    ("b.at('hit', damage=3)", "no mark 'hit', so this never happens"),
    ("b.at('up', leap=True, until='land')", "no mark 'land', so this never ends"),
    ("b.at('down', leap=True, until='up')", "it goes on until 'up' at 0.3s, but 'down' is at 0.9s"),
    ("b.at('down', damage=1, at='claw')", "'claw', which is not a locator"),
    ("b.at('down', summon='made:ghost')", "summon: 'ghost' is not a creature of this mod"),
    ("b.at('down', sound='nothing')", "nothing"),
    ("b.at('down', effect='nothing')", "there is no effect 'nothing'"),
    ("b.at('down', ray=fx.burst(count=400))", "a ray of 16 blocks has about")])
def test_mistakes_in_an_attack(make, step, cause):
    assert any(cause in i.cause for i in check(make(ATTACK + f"mod.entity('m', m, behavior=[b.hunt(), b.attack('slam', {step})])"))), step


@each("call, cause", [
    ("b.attack('a')", "it has no steps"), ("b.attack('a', b.hunt())", "is not a step"), ("b.attack('a', b.at('hit', heal=1), range=(5, 2))", "range=(5, 2)"),
    ("b.at('hit')", "nothing happens at 'hit'"), ("b.at('hit', damage=1, to='self')", "would hurt itself"), ("b.at('up', leap=True)", "leap goes on for a while"),
    ("b.at('up', dash=4)", "dash goes on for a while"), ("b.at('up', damage=1, every=1)", "every goes on for a while"), ("b.at('up', leap=True, until='x', radius=3)", "does nothing else"),
    ("b.at('up', damage=1, to='me')", "to='me' is not known"), ("b.at('up', teleport=True, to='self')", "needs a place to go to"), ("b.at('up', damage=-1)", "damage=-1"),
    ("b.at([], damage=1)", "is not a mark"), ("b.at('up', dash=4, until='x', to='target')", "goes to the target by itself")])
def test_an_attack_that_cannot_be(call, cause):
    with pytest.raises(McfaError) as e:
        eval(call)
    assert cause in str(e.value)


THINGS = """from mcforall import Model, behavior as b, fx, mat, mod, sound
table = Model("table")
top = table.bone("top", (0, 6, 0)).locator("edge", (8, 12, -4))
top.box((16, 2, 12), mat.color("#777777"), center=(0, 11, 0))
for x in (-6, 6):
    for z in (-4, 4):
        top.box((2, 10, 2), mat.color("#777777"), center=(x, 5, z))
mod.entity("table", table, width=1, height=0.75, behavior=[b.body(shape="model", material="wood", life=0, hurt=3), b.on("hit", over=8, sound="entity.item.break")])
mod.entity("sign", table, width=1, height=0.75, behavior=[b.body(shape="model", hang="edge", axis=(0, 0, 1), spring=0.5, knock=sound.hit("wood"))])
mod.entity("plank", table, width=1, height=0.75, behavior=[b.body(shape=(1.5, 0.1, 0.4), material="glass", knock=False)])
mod.entity("crate", table, width=1, height=0.75, behavior=[b.body()])
mod.effect("hole", fx.gather() + fx.force("towards", 12, 8, 3, what="players") + fx.whirl(strength=9))"""


def test_the_shape_and_the_hook_of_a_body(make):
    mod = make(THINGS)
    files = java_files(mod)
    table, sign, plank, crate = (json.loads(files[f"mcforall/entities/{n}.json"])["behavior"][0] for n in ("table", "sign", "plank", "crate"))
    assert len(table["boxes"]) == 5 and table["hook"] is None and table["knock"] == ["minecraft:block.wood.place", 0] and table["hurt"] == 3
    # The middle of the hitbox is at 6 pixels, and an entity looks the other way than its model
    assert sorted(table["boxes"])[-1] == [0.375, -0.0625, 0.25, 0.0625, 0.3125, 0.0625] and [0, 0.3125, 0, 0.5, 0.0625, 0.375] in table["boxes"]
    assert sign["hook"] == [0.5, 0.375, 0.25] and sign["axis"] == [0, 0, -1] and sign["spring"] == 0.5 and sign["knock"][0].startswith("made:")
    assert plank["boxes"] == [[0, 0, 0, 0.75, 0.05, 0.2]] and plank["knock"] is None and crate["boxes"] is None and crate["shape"] == "box"
    parts = json.loads(files["mcforall/effects/hole.json"])["parts"]
    assert [(p["way"], p["speed"], p["seconds"], p["what"]) for p in parts if p["kind"] == "force"] == [
        ("towards", 12, 3, ["players"]), ("around", 9, 2, ["players", "creatures", "items", "bodies"]), ("towards", 7.2, 2, ["players", "creatures", "items", "bodies"])]


def test_a_hull_has_few_boxes_that_hold_everything():
    m = Model("m")
    bone = m.bone("b", (0, 0, 0))
    for i in range(40):
        bone.box((2, 2, 2), mat.color("#777777"), center=(6 * math.cos(i), i / 2, 6 * math.sin(i)))
    model = m.bake()
    boxes, all = hull(model), Solids(model.bones).corners().reshape(-1, 3)
    assert 1 <= len(boxes) <= 8
    assert all_in(boxes, all)
    assert len(hull(model, 1)) == 1 and np.array_equal(boxes, hull(model))


def all_in(boxes, points) -> bool:
    return bool(((points[:, None] > boxes[None, :, 0] - 1e-6) & (points[:, None] < boxes[None, :, 1] + 1e-6)).all(2).any(1).all())


@each("wrong, text", [
    (lambda: b.body(shape="cone"), "model"), (lambda: b.body(shape=(1, 2)), "width, height, depth"), (lambda: b.body(axis="x"), "hang="), (lambda: b.body(shape=None, hang="top"), "upright"),
    (lambda: b.body(hang="top", axis="up"), '"x", "y", "z"'), (lambda: b.body(hang="top", spring=50), "0 to 10"), (lambda: fx.force("up"), "towards"), (lambda: fx.force(speed=0), "0.1 to 60"),
    (lambda: fx.force(what="cows"), "creatures"), (lambda: b.body(knockback=-1), "0 to 20")])
def test_mistakes_with_physics(wrong, text):
    with pytest.raises(McfaError) as e:
        wrong()
    assert text in str(e.value)


def test_only_a_body_hits_things(make):
    issues = check(make(THINGS.replace('[b.body()]', '[b.on("hit", sound="entity.item.break")]')))
    assert [i.cause for i in issues if i.level == "error"] == ['on("hit", ...) never happens: only something with body() hits things']
