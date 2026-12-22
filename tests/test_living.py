"""How creatures take part in the world: voice, drops, appearing by themselves, moods, and the item that places them."""
import io
import json

import numpy as np
import pytest
from PIL import Image

from conftest import each
from mcforall import behavior as b
from mcforall.check.checks import check
from mcforall.errors import McfaError
from mcforall.export.bedrock import pack_files
from mcforall.export.java import definition, java_files

BODY = """from mcforall import behavior as b, fx, sound
GLOW = mat.metal('#e8b13a')
def model(name, size=8, color=STONE):
    m = Model(name)
    m.bone('body', pivot=(0, 8, 0)).box((size, 8, 12), color, center=(0, 8, 0))
    m.bone('collar', visible_when='tame', pivot=(0, 8, 0)).box((9, 2, 2), GLOW, center=(0, 12, -7))
    m.clip('idle', 2, loop=True)
    m.clip('sit', 2, loop=True).rotate('body', {0: (-20, 0, 0)})
    m.clip('bite', 1).mark('hit', at=0.5)
    return m
"""


def life(project, name="cub") -> dict:
    return definition(project, project.entities[name])["life"]


def issues(project) -> str:
    return " | ".join(i.cause for i in check(project))


def test_a_creature_with_everything(make):
    project = make(BODY + """
mod.entity('cub', model('cub'), title={'en_us': 'Moss cub', 'nl_nl': 'Mosjong'}, xp=4, attributes={'armor': 6}, takes={'fire': 0, 'minecraft:cactus': 2},
    voice=b.voice(ambient=sound.roar(), hurt='entity.fox.hurt', step=False, every=5, pitch=1.4),
    drops=['bone', b.drop('minecraft:moss_block', (0, 2), chance=0.5, looting=1)],
    wild=b.wild(['plains', '#is_forest'], group=(2, 4)),
    behavior=[b.wander(when='!sitting'), b.lure('#flowers'), b.tame('bone', sit='sit'), b.flee(of=['players', 'wolf', 'bear'], when='!tame'),
              b.melee('bite', inflict=('poison', 4), when='tame'),
              b.on('used', item='honeycomb', use='consume', heal=4, effect=fx.explosion()), b.on('every', every=900, become='bear')])
mod.entity('bear', model('bear', 14), behavior=[b.hunt(also=['cub', '#undead']), b.melee('bite'), b.boss(parts=6, when='angry'),
    b.on('low', flag='angry', sound='entity.polar_bear.warning', summon='cub', count=2)])
""")
    assert check(project) == []
    cub, bear = (definition(project, e) for e in project.entities.values())
    assert cub["life"]["title"] == "Moss cub" and cub["life"]["xp"] == 4 and cub["life"]["attributes"] == {"armor": 6}
    assert cub["life"]["takes"] == {"#minecraft:is_fire": 0, "minecraft:cactus": 2}
    assert cub["life"]["drops"] == [["minecraft:bone", 1, 1, 1, 0], ["minecraft:moss_block", 0, 2, 0.5, 1]]
    assert cub["life"]["voice"] == {"ambient": ["made:cub_ambient", 32], "hurt": ["minecraft:entity.fox.hurt", 0], "death": None, "step": None, "quiet": True,
                                    "every": 100, "volume": 1, "pitch": 1.4}
    assert cub["life"]["wild"] == {"biomes": ["minecraft:plains", "#minecraft:is_forest"], "weight": 10, "least": 2, "most": 4, "monster": False,
                                   "light": "bright", "water": False, "low": -64, "high": 320, "chunks": 0, "cave": False}
    does = {x["type"]: x for x in cub["behavior"]}
    assert does["mcforall:lure"]["item"] == ["#minecraft:flowers"]
    assert does["mcforall:flee"]["of"] == ["players", "minecraft:wolf", "made:bear"]          # its own bear, and the wolf of the game
    assert does["mcforall:melee"]["inflict"] == [["minecraft:poison", 4, 1]]
    assert cub["behavior"][-1]["become"] == "made:bear"
    assert cub["flags"] == ["tame"] and cub["life"]["states"] == ["sitting"]                 # only the collar shows
    assert bear["behavior"][0]["also"] == ["made:cub", "#minecraft:undead"]
    assert bear["behavior"][-1]["sound"] == ["minecraft:entity.polar_bear.warning", 0] and bear["life"]["states"] == ["angry"]


def test_names_and_pictures_reach_both_platforms(make):
    project = make(BODY + "mod.entity('cub', model('cub'), title={'nl_nl': 'Mosjong'})\nmod.entity('old_bear', model('bear', 14))\n")
    java, bedrock = java_files(project), pack_files(project)
    assert json.loads(java["assets/made/lang/en_us.json"]) == {"entity.made.cub": "Cub", "entity.made.old_bear": "Old bear"}
    assert json.loads(java["assets/made/lang/nl_nl.json"]) == {"entity.made.cub": "Mosjong"}
    assert json.loads(bedrock["texts/languages.json"]) == ["en_US", "nl_NL"]
    assert bedrock["texts/nl_NL.lang"].decode() == "entity.made:cub.name=Mosjong\n"
    assert json.loads(java["assets/made/items/cub.json"])["model"]["model"] == "made:item/cub"
    assert json.loads(java["assets/made/models/item/cub.json"])["textures"]["layer0"] == "made:item/cub"
    icon = java["assets/made/textures/item/cub.png"]
    assert icon == bedrock["textures/items/made/cub.png"]
    assert json.loads(bedrock["textures/item_texture.json"])["texture_data"]["made.cub"] == {"textures": "textures/items/made/cub"}
    seen = np.asarray(Image.open(io.BytesIO(icon)))
    solid = seen[..., 3] > 0
    assert seen.shape == (32, 32, 4) and set(np.unique(seen[..., 3])) == {0, 255} and 0.25 < solid.mean() < 0.95
    assert max(solid.any(0).sum(), solid.any(1).sum()) >= 25                            # as large as it fits


def test_the_picture_shows_what_a_bone_shows_at_the_start(make):
    from mcforall.export.icon import picture
    source = "GLOW = mat.metal('#e8b13a')\nm = Model('m')\nm.bone('a', pivot=(0, 8, 0)).box((8, 8, 8), STONE, center=(0, 8, 0))\n%smod.entity('m', m)\n"
    hat = "m.bone('hat', visible_when='hat', pivot=(0, 8, 0)).box((8, 8, 8), GLOW, center=(0, 16, 0))\n"
    with_hat, without = (picture(make(source % x).entities["m"]) for x in (hat, ""))
    lit = lambda p: (p[..., 3] > 0) & (p[..., 0].astype(int) - p[..., 2] > 60)
    assert not lit(with_hat).any() and not lit(without).any()


def test_scenery_can_be_used(make):
    project = make("""from mcforall import behavior as b, fx
m = Model('m')
b0 = m.bone('body')
b0.box((8, 8, 8), STONE, center=(0, 4, 0))
b0.locator('top', (0, 8, 0))
mod.scenery('lamp', m, solid=True, effects=[fx.light('top', when='lit')], behavior=[b.on('used', toggle='lit', sound='block.lever.click')])
""")
    assert check(project) == []
    d = definition(project, project.entities["lamp"])
    assert d["scenery"] and d["flags"] == ["lit"] and d["behavior"][0]["toggle"] == "lit"
    with pytest.raises(McfaError, match="not for scenery"):
        make("from mcforall import behavior as b\nm = Model('m')\nm.bone('a').box((4, 4, 4), STONE, center=(0, 2, 0))\nmod.scenery('x', m, behavior=[b.wander()])\n")


@each("bad, says", [
    ("behavior=[b.wander(when='angry')]", "nothing here turns that on"),
    ("behavior=[b.flee(), b.melee('bite')]", "hardly ever uses its attacks"),
    ("behavior=[b.tame('bone', sit='bite')]", "does not loop"),
    ("behavior=[b.on('hurt', become='wolf')]", "not in this mod"),
    ("behavior=[b.on('hurt', sound='growl')]", "no sound 'growl'"),
    ("behavior=[b.on('hurt', clip='wave')]", "clip 'wave'"),
    ("voice=b.voice(hurt='growl')", "no sound 'growl'"),
    ("wild=b.wild('plains'), behavior=[b.body()]", "instead of a will"),
])
def test_mistakes_that_the_check_finds(make, bad, says):
    assert says in issues(make(BODY + f"mod.entity('cub', model('cub'), {bad})\n"))


@each("bad", [
    "title={'dutch': 'Beer'}", "title=''", "drops=[4]", "attributes={'health': 4}", "attributes={'armour': 4}", "takes={'water': 2}", "takes={'fire': -1}",
    "wild='plains'", "voice='growl'", "voice=b.voice(hurt=4)",
])
def test_an_entity_says_what_it_cannot_do(make, bad):
    with pytest.raises(McfaError) as e:
        make(BODY + f"mod.entity('cub', model('cub'), {bad})\n")
    assert "not possible" in e.value.cause or "is not a" in e.value.cause or "to drop" in e.value.cause


@each("bad", [
    lambda: b.on("jump", clip="x"), lambda: b.on("hurt"), lambda: b.on("used", clip="x", use="eat"), lambda: b.on("hurt", drop=4), lambda: b.wander(when="so angry"),
    lambda: b.drop("bone", (3, 1)), lambda: b.drop("bone", chance=0), lambda: b.drop("Bone"), lambda: b.wild("plains", kind="fish"), lambda: b.wild("plains", light="dim"),
    lambda: b.wild("plains", group=(0, 2)), lambda: b.wild("plains", height=(10, 0)), lambda: b.voice(pitch=4), lambda: b.boss("black"), lambda: b.boss(parts=3),
    lambda: b.melee("bite", inflict=("poison",)), lambda: b.melee("bite", inflict=("poison", 5, 0)), lambda: b.lure(["a b"]),
])
def test_wrong_words_get_an_answer(bad):
    with pytest.raises(McfaError):
        bad()


def test_at_rest_it_does_not_walk(make):
    mod = make("""from mcforall import Model, mat, mod
m = Model("m")
m.bone("body").box((8, 8, 8), mat.color("#777777"), center=(0, 4, 0))
m.clip("walk", 1, loop=True)
m.clip("idle", 1, loop=True)
mod.entity("m", m)""")
    assert mod.entities["m"].default_clip == "idle"


def test_one_that_swims(make):
    project = make(BODY + """
def fish(name, **more):
    m = model(name)
    m.clip('swim', 1, loop=True)
    mod.entity(name, m, **more)
fish('carp', behavior=[b.swim(3, land='gasp'), b.wander(swim=0.9)], wild=b.wild('#is_ocean', place='water'))
""")
    assert check(project) == []
    d = definition(project, project.entities["carp"])
    assert d["moves"]["swim"] == "swim" and d["behavior"][0] == {"type": "mcforall:swim", "speed": 3, "turn": 180, "surface": False, "sink": 0.4, "land": "gasp"}
    assert d["life"]["wild"]["water"] and d["life"]["wild"]["light"] == "any" and d["behavior"][1]["swim"] == 0.9


@each("behavior, more, says", [("b.swim(land='gasp')", "", "no looping clip swim"), ("b.wander()", ", wild=b.wild('#is_ocean', place='water')", "cannot swim")])
def test_mistakes_about_water(make, behavior, more, says):
    assert says in issues(make(BODY + f"mod.entity('cub', model('cub'), behavior=[{behavior}]{more})"))


FINDS = """
def rock(name):
    m = Model(name)
    m.bone('a').box((8, 8, 8), STONE, center=(0, 4, 0))
    return m
mod.item('shard', item.draw('BB', 'BB', B='#40c0c0'))
"""


def test_scenery_in_the_wild(make):
    project = make("from mcforall import behavior as b, item\n" + FINDS + """
mod.scenery('gem', rock('gem'), wild=b.scatter('plains', chunks=5, group=(1, 3), place='cave', height=(-40, 20)), behavior=[b.on('used', drop='shard', become='stump')])
mod.scenery('stump', rock('stump'), behavior=[b.on('every', every=60, become='gem'), b.on('used', item='shard', use='consume', cost=3, gone=True)])
""")
    assert check(project) == []
    gem, stump = (definition(project, project.entities[n]) for n in ("gem", "stump"))
    assert gem["life"]["wild"] == {"biomes": ["minecraft:plains"], "weight": 1, "least": 1, "most": 3, "monster": False, "light": "any", "water": False, "low": -40, "high": 20,
                                   "chunks": 5, "cave": True}
    assert gem["behavior"][0]["drop"][0] == "made:shard" and gem["behavior"][0]["become"] == "made:stump"
    assert stump["behavior"][1]["cost"] == 3 and stump["behavior"][1]["gone"] is True and stump["life"]["wild"] is None


@each("bad, says", [
    ("mod.scenery('x', rock('x'), wild=b.wild('plains'))", "behavior.scatter"), ("mod.entity('x', rock('x'), wild=b.scatter('plains'))", "behavior.wild"),
    ("b.scatter('plains', place='sky')", "place='sky'"), ("b.scatter('plains', chunks=0)", "chunks=0"), ("b.on('used', use='consume', cost=0, gone=True)", "cost=0"),
])
def test_scenery_in_the_wild_says_what_is_wrong(make, bad, says):
    with pytest.raises(McfaError, match=says):
        make("from mcforall import behavior as b, item\n" + FINDS + bad)


def test_a_thing_becomes_anything_of_this_mod(make):
    project = make("from mcforall import behavior as b, item\n" + FINDS + "mod.entity('cat', rock('cat'))\nmod.scenery('x', rock('x'), behavior=[b.on('used', become='cat'), b.on('near', become='dog')])")
    assert [i.cause for i in check(project)] == ["it becomes 'dog', which is not in this mod"]


def test_how_far_it_sees_its_enemy(make):
    project = make("from mcforall import behavior as b, item\n" + FINDS + """
mod.entity('near', rock('near'), behavior=[b.hunt(within=12), b.hunt(also=['sheep'], within=20)])
mod.entity('own', rock('own'), behavior=[b.hunt(within=12)], attributes={'follow_range': 40})
mod.entity('plain', rock('plain'), behavior=[b.hunt()])
""")
    assert [e.attributes for e in project.entities.values()] == [{"follow_range": 20}, {"follow_range": 40}, {}]
    with pytest.raises(McfaError, match="within=0"):
        b.hunt(within=0)


def test_a_bone_may_stand_where_its_name_is_asked(make):
    e = make("""from mcforall import behavior as b, fx
m = Model('m')
body = m.bone('body', (0, 8, 0)).box(8, STONE)
head = body.bone('head', (0, 14, -4)).box(5, STONE)
c = m.clip('bite', 1).mark('hit', 0.4).effect(fx.burst('spark', '#ffffff'), head, 0.4)
mod.entity('m', m, seats=body, effects=[fx.light(head), fx.loop(fx.mist('#ffffff'), head), fx.aura('#ffd98a')],
           behavior=[b.hunt(), b.melee('bite', at=head), b.attack('bite', b.at('hit', ray=fx.burst('spark', '#ffffff'), at=head), at=head)])
""").entities["m"]
    assert e.seats == ["body"] and [a.at for a in e.attached] == ["head", "head", "body"]
    assert [b.params["at"] for b in e.behavior[1:]] == ["head", "head"] and e.behavior[2].params["steps"][0].params["from"] == "head"
    assert e.model.clips["bite"].effects[0][3] == "head"


def test_a_price_can_be_said_in_short():
    from mcforall import behavior as b
    long, short = b.on("used", item="shard", use="consume", cost=4, drop="bone"), b.on("used", cost=("shard", 4), drop="bone")
    assert long == short and b.on("used", cost="shard", gone=True).params["cost"] == 1
    for wrong in ({"cost": "shard", "item": "bone"}, {"cost": ("shard", 0)}, {"cost": ("shard", 1, 2)}):
        with pytest.raises(McfaError):
            b.on("used", gone=True, **wrong)


@each("more, alive, health", [
    ("", False, None), ("health=6", False, 6), ("alive=True", True, 20), ("behavior=[b.wander()]", True, 20), ("behavior=[b.body()]", False, None), ("voice=b.voice(hurt='entity.pig.hurt')", True, 20),
    ("behavior=[b.ride(item=None)]", False, None), ("behavior=[b.swim(), b.ride(item=None)], alive=False", False, None), ("behavior=[b.swim()]", True, 20)])
def test_what_lives_and_what_is_a_thing(make, more, alive, health):
    project = make(BODY + f"mod.entity('cub', model('cub'), {more})\n")
    e, d = project.entities["cub"], definition(project, project.entities["cub"])
    assert (e.alive, e.health) == (alive, health)
    assert (d["alive"], d["breaks"], d["health"]) == (alive, health is not None, health or 20)


def test_a_model_that_walks_or_dies_is_a_creature(make):
    project = make(BODY + "x = model('x')\nx.clip('walk', 1, loop=True, speed=1.5)\ny = model('y')\ny.clip('death', 1)\nmod.entity('x', x)\nmod.entity('y', y)\nmod.scenery('z', y)\n")
    assert [project.entities[n].alive for n in "xyz"] == [True, True, False]


def test_a_thing_has_no_will_and_breaks_only_with_health(make):
    with pytest.raises(McfaError) as e:
        make(BODY + "mod.entity('cub', model('cub'), alive=False, behavior=[b.hunt()])\n")
    assert "hunt" in str(e.value) and "a thing" in str(e.value)
    assert "nothing can break this thing" in issues(make(BODY + "mod.entity('cub', model('cub'), drops=['bone'])\n"))
    assert "nothing can break" in issues(make(BODY + "mod.entity('cub', model('cub'), behavior=[b.on('low', below=0.5, flag='tame')])\n"))
    assert "nothing can break" not in issues(make(BODY + "mod.entity('cub', model('cub'), drops=['bone'], health=3)\n"))
