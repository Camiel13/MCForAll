"""What a mod does to the world around it: light, fog, explosions in phases, and things with physics."""
import json
from dataclasses import replace

import numpy as np
import pytest

from conftest import each
from mcforall import Model, behavior as b, fx, mat, physics, rig
from mcforall.check.checks import check
from mcforall.errors import McfaError
from mcforall.export.bedrock import pack_files
from mcforall.export.effects import FOG_STEPS
from mcforall.export.java import java_files
from mcforall.fx.parts import Bolt
from mcforall.model.pose import Surface
from mcforall.project import Mod, activate

STONE = mat.color("#888888")


def box_model(name="m", clips=()):
    m = Model(name)
    m.bone("ball", (0, 4, 0)).box((8, 8, 8), STONE, center=(0, 4, 0)).locator("middle", (0, 4, 0))
    for clip in clips:
        m.clip(clip, 1, loop=True, speed=1.0 if clip == "walk" else 0).rotate("ball", {0: (0, 0, 0), 1: (360, 0, 0)})
    return m


@pytest.fixture
def mill():
    mod = Mod("mill", "Mill", "1.0.0")
    with activate(mod):
        mod.fog("haze", "#806040", start=2, end=20, mist=fx.mist())
        mod.effect("bang", fx.explosion(2, rubble=5))
        mod.entity("rock", box_model("rock", ["walk"]), default_clip="walk", behavior=[b.body(on_hit=fx.explosion(1), hit_speed=6)])
        lamp = box_model("lamp")
        clip = lamp.clip("throw", 1)
        clip.mark("throw", 0.5)
        mod.entity("lamp", lamp, behavior=[b.throw("throw", "rock", at="middle")],
                   effects=[fx.light("middle", 13, flicker=0.3, when="!cold"), fx.loop(fx.steam(), "middle"), fx.fog_around("haze", 12)])
    return mod


def read(files, end):
    return next(json.loads(data) for name, data in files.items() if name.endswith(end))


def test_the_same_things_reach_both_platforms(mill):
    assert not [i for i in check(mill) if i.level == "error"]
    java, bedrock = java_files(mill), pack_files(mill)
    lamp = read(java, "entities/lamp.json") if any(n.endswith("entities/lamp.json") for n in java) else next(
        d for n, d in ((n, json.loads(v)) for n, v in java.items() if n.endswith("lamp.json")) if "attached" in d)
    light, steam = lamp["attached"]
    assert (light["level"], light["when"], light["at"]) == (13, "!cold", "middle") and light["effect"].startswith("mill:")
    assert steam["level"] == 0 and lamp["fogs"][0]["fog"] == "mill:haze" and lamp["flags"] == ["cold"]
    assert sum("/fogs/" in n or n.startswith("fogs/") for n in bedrock) == FOG_STEPS
    assert read(java, "fogs/haze.json")["end"] == 20
    client = read(bedrock, "lamp.entity.json") if any(n.endswith("lamp.entity.json") for n in bedrock) else None
    text = json.dumps(client) if client else b"".join(v for n, v in bedrock.items() if n.endswith(".json")).decode()
    assert "particle_effects" in text


def test_fog_on_bedrock_comes_up_in_steps(mill):
    steps = [json.loads(v) for n, v in sorted(pack_files(mill).items()) if n.startswith("fogs/")]
    ends = [s["minecraft:fog_settings"]["distance"]["air"]["fog_end"] for s in steps]
    assert ends == sorted(ends, reverse=True) and ends[-1] == 20
    assert len({s["minecraft:fog_settings"]["description"]["identifier"] for s in steps}) == FOG_STEPS


@each("make, text", [
    (dict(effects=[fx.light("nose")]), "'nose' is not a locator"),
    (dict(effects=[fx.loop("smoke", "middle")]), "no effect 'smoke'"),
    (dict(effects=[fx.fog_around("haze")]), "no fog 'haze'"),
    (dict(effects=[fx.light("middle")] * 4), "carries 4 lights"),
    (dict(effects=[fx.light("middle", when="pose")]), "is taken"),
    (dict(behavior=[b.body(on_hit="boom")]), "boom"),
    (dict(behavior=[b.throw("walk", "nothing")]), "nothing"),
])
def test_finds(make, text):
    mod = Mod("mm", "M", "1.0.0")
    with activate(mod):
        mod.entity("thing", box_model("thing", ["walk"]), default_clip="walk", **make)
    assert any(text in f"{i.where} {i.cause}" for i in check(mod)), check(mod)


@each("make", [
    lambda: fx.explosion(phases=("flash", "banana")), lambda: fx.phase("banana"), lambda: fx.light("a", 16), lambda: fx.light("a", flicker=2),
    lambda: fx.fog_around("a", 0), lambda: b.body(material="cheese"), lambda: b.body(shape="cone"), lambda: fx.Rubble(size=(2, 1)),
    lambda: fx.Rubble(count=500), lambda: fx.rubble(rough=2), lambda: fx.particles("cloud", rate=1, soft=9), lambda: b.body(bounce=1.2), lambda: b.body(friction=-1),
    lambda: Mod("mm", "M", "1.0.0").fog("a", start=5, end=4), lambda: Mod("mm", "M", "1.0.0").fog("a", color="red-ish"),
])
def test_mistakes_say_what_to_do(make):
    with pytest.raises(McfaError) as e:
        make()
    assert e.value.fix


def test_phases_add_up_to_the_whole():
    parts = sum((len(fx.phase(p, 3).emitters) for p in fx.PHASES if p != "scorch"), 0)
    whole = fx.explosion(3)
    assert parts == len(whole.emitters) and whole.of(fx.Blast) and not whole.of(fx.Blast)[0].blocks
    assert not fx.phase("smoke").parts and len(fx.explosion(3, phases=("smoke",)).emitters) == len(fx.phase("smoke", 3).emitters)


def test_later_is_later_and_adding_keeps_both():
    one, two = fx.phase("sparks", 2), fx.phase("smoke", 2)
    both = one + two.after(0.5)
    assert len(both.emitters) == len(one.emitters) + len(two.emitters)
    assert both.lasts() == pytest.approx(max(one.lasts(), two.lasts() + 0.5))


def test_lightning_reaches_the_place_and_is_the_same_every_time():
    bolt, again = fx.lightning(12, seed=3), fx.lightning(12, seed=3)
    assert bolt == again and bolt != fx.lightning(12, seed=4)
    ends = [np.array(line)[:, 1] for e in bolt.emitters for line in e.paths]
    assert ends and all(10.5 < y.max() < 12.1 and y.min() < 1 for y in ends)     # the middles of the pieces
    assert fx.lightning(vanilla=True).of(Bolt)


def tower():
    m = Model("tower")
    root = m.bone("root")
    for i in range(5):
        root.bone(f"b{i}", (0, 8 * i + 4, 0)).box((12, 8, 10), STONE, center=(0, 8 * i + 4, 0))
    return m, [f"b{i}" for i in range(5)]


def test_collapse_ends_low_and_still_and_never_under_the_ground():
    m, bones = tower()
    clip = m.clip("fall", 2.5, loop="hold")
    physics.collapse(clip, bones, start=0.3)
    baked = m.bake()
    surface, c = Surface(baked), baked.clips["fall"]
    at = {t: surface.points(c, t)[..., 1] for t in np.linspace(0, 2.5, 26)}
    assert min(y.min() for y in at.values()) > -0.6 and at[2.5].max() < 26 < 39 < at[0.0].max()
    assert np.abs(at[2.5] - surface.points(c, 2.35)[..., 1]).max() < 0.7


def test_baking_is_the_same_every_time_and_makes_no_jumps():
    def bake():
        mod = Mod("mm", "M", "1.0.0")
        with activate(mod):
            m, bones = tower()
            physics.collapse(m.clip("fall", 2, loop="hold"), bones, start=0.2, spin=300, burst=3, seed=5)
            mod.entity("tower", m)
        return mod
    one, two = bake(), bake()
    assert java_files(one) == java_files(two)
    assert not [i for i in check(one) if "snaps" in i.cause or "into the ground" in i.cause]


def test_a_ragdoll_stays_together():
    m = Model("snake")
    body = m.bone("body", (0, 20, 0))
    body.box((6, 6, 10), STONE, center=(0, 20, 0))
    neck = body.bone("neck", (0, 20, -5))
    neck.box((4, 4, 8), STONE, center=(0, 20, -9))
    clip = m.clip("limp", 2, loop="hold")
    physics.ragdoll(clip, [body, neck], start=0.1, bend=40)
    tracks = m.bake().clips["limp"].tracks
    shift = np.array([v for _, v in tracks["neck"]["position"]]) if "position" in tracks["neck"] else np.zeros((1, 3))
    assert np.abs(shift).max() < 1.2                                           # the joint holds, within a pixel or so
    assert min(v[1] for _, v in tracks["body"]["position"]) < -10


def test_a_chain_hangs_down_and_its_loop_closes():
    m = Model("rope")
    post = m.bone("post", (0, 40, 0))
    links = rig.chain(post, "link", [(0, 38 - 6 * i, 0) for i in range(5)])
    for i, bone in enumerate(links):
        bone.box((2, 6, 1), STONE, center=(0, 35 - 6 * i, 0))
    clip = m.clip("swing", 2, loop=True)
    clip.rotate("post", lambda t: (0, 0, 15 * np.sin(np.pi * t)))
    physics.hang(clip, links, wind=(1, 0, 0))
    baked = m.bake()
    for name, tracks in baked.clips["swing"].tracks.items():
        keys = tracks["rotation"]
        assert np.allclose(keys[0][1], keys[-1][1], atol=0.05), name
    low = Surface(baked).points(baked.clips["swing"], 0.5)[..., 1].min()
    assert 13 < low < 20


@each("call, text", [
    (lambda c, n: physics.collapse(c, n), "loop"), (lambda c, n: physics.hang(c, ["nope"]), "nope"), (lambda c, n: physics.hang(c, []), "no bones"),
    (lambda c, n: physics.hang(c, n, damping=0), "damping"),
])
def test_physics_mistakes(call, text):
    m, bones = tower()
    with pytest.raises(McfaError) as e:
        call(m.clip("c", 1, loop=True), bones)
        m.bake()
    assert text in str(e.value)


def test_content_files_that_import_each_other_run_once(tmp_path):
    from mcforall import project
    (tmp_path / "content").mkdir()
    (tmp_path / "mcfa.toml").write_text('[project]\nid = "two"\n')
    (tmp_path / "content" / "a_art.py").write_text("from mcforall import fx, mod\nmod.effect('puff', fx.steam())\nBIG = 3\n")
    (tmp_path / "content" / "b_main.py").write_text("from a_art import BIG\nfrom z_last import NAME\n")
    (tmp_path / "content" / "z_last.py").write_text("from mcforall import fx, mod\nNAME = mod.effect('late', fx.steam())\n")
    for _ in range(2):
        assert list(project.load(tmp_path).effects) == ["puff", "late"]


def test_rubble_has_its_own_size_spin_and_material():
    mod = Mod("mm", "M", "1.0.0")
    with activate(mod):
        mod.effect("wall", fx.rubble(12, size=(0.1, 0.9), block="glass", material=physics.material("rubber", bounce=0.5), spin=90))
        mod.effect("bang", fx.explosion(4, rubble=fx.Rubble(5, size=0.7, material="wood")))
        mod.effect("plain", fx.explosion(4, rubble=6))
    files = java_files(mod)
    wall, bang, plain = (next(p for p in json.loads(files[f"mcforall/effects/{n}.json"])["parts"] if p["kind"] == "rubble") for n in ("wall", "bang", "plain"))
    assert wall["size"] == [0.1, 0.9] and wall["block"] == "minecraft:glass" and wall["material"]["bounce"] == 0.5 and wall["material"]["density"] == 1.1 and wall["spin"] == 90
    assert bang["size"] == [0.7, 0.7] and bang["material"]["density"] == 0.65
    assert plain["count"] == 6 and plain["size"][0] < plain["size"][1] and plain["spin"] > 0


def test_soft_clouds_and_hard_sparks():
    assert fx.mist().emitters[0].soft > 0 and fx.particles("spark", rate=1).soft == 0
    assert fx.particles("glow", burst=1, facing="ground").soft == 0 and fx.particles("spark", rate=1, soft=0.4).soft == 0.4
    mod = Mod("mm", "M", "1.0.0")
    with activate(mod):
        mod.effect("soft", fx.mist())
        mod.effect("hard", fx.Effect([replace(fx.mist().emitters[0], soft=0.0)]))
    low = {n: float(read(pack_files(mod), f"particles/{n}_0.particle.json")["particle_effect"]["components"]["minecraft:emitter_shape_box"]["offset"][1].split()[0])
           for n in ("soft", "hard")}
    assert low["soft"] > low["hard"] + 0.5           # Bedrock has no soft edge, so it starts higher


def test_scenery_is_nothing_to_hit():
    mod = Mod("mm", "M", "1.0.0")
    with activate(mod):
        mod.scenery("lamp", box_model("lamp"), width=1.2, height=2, solid=True, effects=[fx.light("middle")])
        mod.scenery("rune", box_model("rune"))
    assert not [i for i in check(mod) if i.level == "error"]
    lamp, rune = (json.loads(java_files(mod)[f"mcforall/entities/{n}.json"]) for n in ("lamp", "rune"))
    assert lamp["scenery"] and lamp["solid"] == [1, 2, 1] and rune["solid"] is None and not rune["behavior"]
    with activate(mod), pytest.raises(McfaError):
        mod.scenery("wall", box_model("wall"), solid=(0, 1, 1))


def test_free_physics_turn_the_whole_model_on_bedrock():
    mod = Mod("mm", "M", "1.0.0")
    with activate(mod):
        mod.entity("crate", box_model("crate"), width=0.5, height=0.5, behavior=[b.body(material="wood")])
        mod.entity("old", box_model("old", ["walk"]), width=0.5, height=0.5, behavior=[b.body(shape=None)])
        mod.entity("off", box_model("off"), width=0.5, height=2, behavior=[b.body()])
    files = pack_files(mod)
    bones = {x["name"]: x for x in read(files, "models/entity/crate.geo.json")["minecraft:geometry"][0]["bones"]}
    assert bones["mcfa_turn"]["pivot"] == [0, 4, 0] and all(x.get("parent") for n, x in bones.items() if n != "mcfa_turn")
    about = read(files, "entity/crate.entity.json")["minecraft:client_entity"]["description"]
    assert "turn" in about["scripts"]["animate"] and about["animations"]["turn"] in read(files, "animations/crate.animation.json")["animations"]
    assert "mcfa_turn" not in str(read(files, "models/entity/old.geo.json"))
    assert [i.where for i in check(mod) if "middle of its hitbox" in i.cause] == ["entity 'off'"]


def test_materials_differ_where_it_matters():
    m = physics.MATERIALS
    assert m["rubber"].bounce > 0.7 > 0.3 > m["stone"].bounce and m["ice"].friction < 0.1 and m["wood"].density < 1 < m["stone"].density
    assert b.body(material="stone", bounce=0.5).params["bounce"] == 0.5 and b.body(material="stone", bounce=0.5).params["friction"] == m["stone"].friction


def test_a_showcase_has_a_stand_for_everything(mill):
    from mcforall.lab import showcase
    with activate(mill):
        mill.scenery("stove", box_model("stove", ["burn"]), solid=True)
        mill.effect("hole", fx.explosion(3, blocks=True))
        mill.effect("bolt", fx.lightning())
    world = showcase.plan([mill])
    assert set(world.stands) == {"Rock", "Lamp", "Stove", "Mill: effects", "Mill: craters", "Mill: fog"}
    signs = "\n".join(c for commands in world.functions.values() for c in commands)
    for wanted in ("mcfa play @e[tag=show_mill_lamp] throw", "mcfa flag @e[tag=show_mill_lamp] cold true", "mcfa effect mill:bolt", "mcfa effect mill:hole",
                   "mcfa fog place show_mill mill:haze", "mcfa physics @e[tag=show_mill_rock] bounce 0.8", "summon mill:stove"):
        assert wanted in signs, wanted
    assert "haze_mist" not in signs and "on_hit" not in signs             # parts of other things have no sign
    placed = [c.split()[1:4] for c in world.setup if c.startswith("setblock")]
    assert len(placed) == len({tuple(p) for p in placed}) == len(world.functions) - 1


def test_a_project_adds_scenes_of_its_own(make):
    from mcforall.lab import showcase
    mod = make("""from mcforall import behavior as b, fx, item, sound
lamp = Model("lamp")
lamp.bone("lamp", (0, 32, 0)).box((4, 30, 4), STONE, center=(0, 17, 0)).locator("top", (0, 32, 0))
mod.entity("lamp", lamp, width=0.4, height=2, behavior=[b.body(hang="top", life=0)])
mod.sound("boom", sound.explosion(1), distance=64, far=200)
mod.effect("stars", fx.toast("Look", "up"))
mod.item("key", item.draw("XX", "X.", X="#d8b45a"))
""")
    file = mod.root / "showcase" / "old_bridge.mcfunction"
    file.parent.mkdir()
    file.write_text("# A bridge that falls\n# room 9\nfill ~-3 ~ ~ ~3 ~ ~ minecraft:stone\n\n#> Let it fall\nsay now\n# wait 1.5\n/say later\n# wait 1\nsay last\n")
    world = showcase.plan([mod])
    assert world.stands == ["Old bridge", "Lamp", "Made: items", "Made: screen", "Made: sounds"]
    go = world.functions["made_old_bridge_0"]
    assert go[0].startswith("execute positioned") and go[0].endswith("run say now") and [c.split()[-2] for c in go[1:]] == ["30t", "50t"]
    for c, said in zip(go[1:], ("later", "last")):
        assert world.functions[c.split()[2].split(":")[1]][0].endswith(f"run say {said}")
    assert any("fill ~-3" in c for c in world.reset)
    hung = next(c for c in world.reset if c.startswith("summon made:lamp"))
    assert float(hung.split()[3]) > showcase.G + 0.5                      # under its beam, not on the ground
    behind = [c for commands in world.functions.values() for c in commands]
    assert sum(c.startswith("mcfa sound made:boom") for c in behind) == 2 and any("as @p" in c and "made:stars" in c for c in behind)
    for text, wrong in (("# room 90\n", "not possible"), ("# wait long\n", "no number")):
        file.write_text(text)
        with pytest.raises(McfaError) as e:
            showcase.plan([mod])
        assert wrong in str(e.value) and e.value.fix


def test_signs_of_another_mod_go_away(mill, tmp_path, monkeypatch):
    from mcforall.lab import showcase
    pack = tmp_path / "pack"
    monkeypatch.setattr(showcase, "_pack", lambda: pack)
    showcase.forget([mill])                                                # there is none
    for about, stays in (('["mill"]', True), ('["mill", "other"]', False), (None, False)):
        pack.mkdir()
        if about:
            (pack / "about.json").write_text(about)
        showcase.forget([mill])
        assert pack.is_dir() == stays
        if stays:
            (pack / "about.json").unlink()
            pack.rmdir()


def test_showcase_of_nothing_says_so():
    from mcforall.lab import showcase
    with pytest.raises(McfaError):
        showcase.plan([Mod("mm", "M", "1.0.0")])
