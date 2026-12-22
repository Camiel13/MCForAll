"""Items to carry: their picture, what they do, and how each version of the game wants them written down."""
import json

import numpy as np
import pytest

from mcforall import item, paths
from mcforall.check.checks import check
from mcforall.errors import McfaError
from mcforall.export.bedrock import pack_files
from mcforall.export.items import stack
from mcforall.export.java import definition, java_files

HEAD = """from mcforall import behavior as b, fx, item, sound
def model(name):
    m = Model(name)
    m.bone('body', pivot=(0, 8, 0)).box((4, 16, 4), STONE, center=(0, 8, 0))
    return m
ART = item.draw('RR', 'RB', R='#c04020', B='#2040c0')
"""


def issues(project) -> str:
    return " | ".join(i.cause for i in check(project))


def test_an_item_with_everything(make):
    project = make(HEAD + """
mod.entity('ball', model('ball'), behavior=[b.body()])
mod.entity('dog', model('dog'), drops=['wand', b.drop('bone')], behavior=[b.tame('wand'), b.on('used', item=['wand', 'stick'], drop='wand')])
mod.item('wand', model('wand'), title={'en_us': 'Wand', 'nl_nl': 'Staf'}, tool=True, lore='Old', glint=True, lasts=20, damage=7, swings=1.6, food=(4, 2),
    recipe=item.recipe(' E', 'S ', E='ender_pearl', S='#planks', count=2),
    does=[item.on('used', to='aim', effect=fx.burst(), sound=sound.tone(), damage=4, inflict=('poison', 3), throw='ball', summon='dog', cooldown=2),
          item.on('hit', push=5), item.on('eaten', heal=2), item.on('used', throw='snowball')])
""")
    assert check(project) == []
    files = java_files(project)
    d = json.loads(files["mcforall/items/wand.json"])
    first = d["does"][0]
    assert first["throw"] == "made:ball" and first["summon"] == "made:dog" and first["sound"][0] == "made:wand_sound_0" and first["effect"] == "made:wand_effect_0"
    assert first["inflict"] == [["minecraft:poison", 3, 1]] and d["does"][1]["to"] == "aim" and d["does"][3]["throw"] == "minecraft:snowball"
    assert d["most"] == 1 and d["lasts"] == 20 and d["food"] == [4, 2, False]
    dog = definition(project, project.entities["dog"])
    assert [x[0] for x in dog["life"]["drops"]] == ["made:wand", "minecraft:bone"] and dog["behavior"][0]["item"] == ["made:wand"]
    assert dog["behavior"][1]["item"] == ["made:wand", "minecraft:stick"] and dog["behavior"][1]["drop"][0] == "made:wand"
    r = json.loads(files["data/made/recipe/wand.json"])
    assert r["pattern"] == [" E", "S "] and r["key"] == {"E": "minecraft:ender_pearl", "S": "#minecraft:planks"} and r["result"]["count"] == 2
    assert json.loads(files["assets/made/lang/nl_nl.json"])["item.made.wand"] == "Staf" and b"handheld" in files["assets/made/models/item/wand.json"]
    pack = pack_files(project)
    assert pack["textures/items/made/wand.png"] == files["assets/made/textures/item/wand.png"] and "made.wand" in json.loads(pack["textures/item_texture.json"])["texture_data"]


def test_effects_come_out_where_they_belong():
    where = lambda *a, **k: item.on(*a, effect="x", **k).params["at"]
    assert [where("used"), where("held"), where("eaten"), where("used", radius=4)] == ["hand", "feet", "feet", "feet"]
    assert [where("used", to="aim"), where("used", to="aim", radius=4), where("hit"), where("hit", radius=4), where("hit", radius=4, at="hand")] == ["spot", "spot", "spot", "feet", "hand"]


def test_every_version_gets_its_own_words(make):
    project = make(HEAD + "mod.item('wand', ART, damage=7, lore='Old')\nmod.item('bread', ART, food=(5, 6))\nmod.item('slow', ART, does=item.on('used', heal=1, cooldown=2))\n")
    wand, bread, slow = project.items.values()
    try:
        paths.use("1.21.1")
        old = stack(project, wand)["components"]
        assert isinstance(old["minecraft:item_name"], str) and old["minecraft:attribute_modifiers"]["modifiers"][0]["type"] == "minecraft:generic.attack_damage"
        assert "minecraft:item_model" not in old and "!minecraft:consumable" not in old and "minecraft:use_cooldown" not in stack(project, slow)["components"]
        paths.use("1.21.4")
        assert isinstance(stack(project, wand)["components"]["minecraft:lore"][0], str)
        paths.use("1.21.5")
        new = stack(project, wand)["components"]
        assert new["minecraft:item_name"]["fallback"] == "Wand" and new["minecraft:attribute_modifiers"][0] == {
            "type": "minecraft:attack_damage", "id": "minecraft:base_attack_damage", "amount": 6, "operation": "add_value", "slot": "mainhand"}
        assert "minecraft:consumable" in stack(project, bread)["components"] and stack(project, slow)["components"]["minecraft:use_cooldown"]["cooldown_group"] == "made:slow"
    finally:
        paths.use(project.minecraft)


def test_a_drawing_has_light_and_an_outline():
    rows = ["..RRRR..", ".RRRRRR.", "RRRRRRRR", "RRRRRRRR", "RRRRRRRR", "RRRRRRRR", ".RRRRRR.", "..RRRR.."]
    art = item.draw(*rows, R="#808080", grain=0).art.astype(int)
    assert art.shape == (8, 8, 4) and art[0, 0, 3] == 0 and art[2, 0, 0] > 128 > art[5, 7, 0] and art[4, 4, 0] == 128
    plain = item.draw(*rows, R="#808080", light=0, edge=0, grain=0).art
    assert set(np.unique(plain[..., 0])) == {0, 128}
    assert item.draw(*(["R" * 10] * 10), R="#808080").art.shape == (16, 16, 4)


def test_a_tool_leans_and_fills_its_picture(make):
    straight, leaning = make(HEAD + "mod.item('a', model('a'))\nmod.item('b', model('b'), tool=True)\n").items.values()
    there = leaning.picture[..., 3] > 0
    half = len(there) // 2
    assert there[:half, half:].sum() > 3 * there[:half, :half].sum() and there[half:, :half].sum() > 3 * there[half:, half:].sum()
    assert np.ptp(np.where(there)[0]) >= 28 and np.ptp(np.where(straight.picture[..., 3] > 0)[1]) < 14


def test_a_part_of_a_model_is_a_picture(make):
    """What a creature holds can be what it drops, with what hangs on it and nothing else."""
    a, b = make("""m = Model('m')
body = m.bone('body', (0, 12, 0)).box((12, 20, 12), mat.color('#ff0000'))
staff = body.bone('staff', (12, 12, 0)).box((1, 20, 1), mat.color('#00ff00'))
staff.bone('gem', (12, 24, 0)).box(4, mat.color('#0000ff'))
mod.entity('m', m)
mod.item('staff', staff)
mod.item('leaning', staff, tool=True)
""").items.values()
    there = a.picture[a.picture[..., 3] > 0][:, :3].astype(int)
    assert there[:, 1].max() > 120 and there[:, 2].max() > 120 and there[:, 0].max() < 60
    assert not np.array_equal(a.picture, b.picture)
    with pytest.raises(McfaError):
        make("m = Model('m')\nx = m.bone('x', (0, 0, 0))\nm.bone('y', (0, 0, 0)).box(4, STONE)\nmod.item('x', x)")


@pytest.mark.parametrize("bad", [
    lambda: item.on("dropped", heal=1), lambda: item.on("used"), lambda: item.on("used", "self", damage=4), lambda: item.on("used", "self", teleport=True), lambda: item.on("used", "self", ray="boom"), lambda: item.on("used", heal=1, at="head"), lambda: item.on("used", heal=1, to="you"),
    lambda: item.on("used", heal=-1), lambda: item.recipe(), lambda: item.recipe("ABCD", A="stick", B="stick", C="stick", D="stick"), lambda: item.recipe("AB", A="stick"),
    lambda: item.draw("RB", R="#ffffff"), lambda: item.draw(),
])
def test_wrong_words_get_an_answer(bad):
    with pytest.raises(McfaError):
        bad()


@pytest.mark.parametrize("bad, says", [
    ("mod.item('x', 'none.png')", "does not exist"), ("mod.item('x', 4)", "not a picture"), ("mod.item('x', ART, does=[b.wander()])", "not for an item"),
    ("mod.item('x', ART, does=[item.on('eaten', heal=1)])", "never happens"), ("mod.item('x', ART, stack=0)", "not possible"), ("mod.item('x', ART)\nmod.entity('x', model('x'))", "exists twice"),
])
def test_an_item_says_what_it_cannot_be(make, bad, says):
    with pytest.raises(McfaError, match=says):
        make(HEAD + bad)


@pytest.mark.parametrize("bad, says", [
    ("does=[item.on('used', effect='boom')]", "no effect 'boom'"), ("does=[item.on('used', to='aim', ray='boom')]", "ray: there is no effect"),
    ("does=[item.on('used', to='aim', ray=fx.burst(count=60))]", "particles at once"), ("does=[item.on('used', sound='boom')]", "no sound 'boom'"), ("does=[item.on('used', summon='made:cat')]", "not a creature"),
])
def test_mistakes_that_the_check_finds(make, bad, says):
    assert says in issues(make(HEAD + f"mod.item('x', ART, {bad})"))


def test_an_item_finds_out_by_itself_who_it_is_for():
    from mcforall import fx, item
    puff = fx.burst("spark", "#9fd8ff", 6)
    for made, to in ((item.on("used", puff), "self"), (item.on("used", puff, damage=3), "aim"), (item.on("used", puff, ray=puff), "aim"), (item.on("used", puff, at="spot"), "aim"),
                     (item.on("used", puff, damage=3, radius=4), "self"), (item.on("used", heal=2), "self"), (item.on("hit", puff), "aim"), (item.on("used", "self", puff), "self")):
        assert made.params["to"] == to and made.params["effect"] in (puff, None)


def test_an_error_stays_short_whatever_was_given():
    from mcforall import fx, item, sound
    with pytest.raises(McfaError) as e:
        item.on("used", puff := fx.lightning(), sound=sound.snap(), at=puff)
    assert len(str(e.value)) < 300 and "effect of" in str(e.value)
    assert len(str(McfaError("a", "b" * 9000, "c"))) < 1300
