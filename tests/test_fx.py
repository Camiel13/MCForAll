"""Effects and sounds, up to the files that the game reads."""
import json

import numpy as np
import pytest

from mcforall import Model, fx, mat, sound
from mcforall.check.checks import check
from mcforall.errors import McfaError
from mcforall.export.bedrock import pack_files
from mcforall.export.java import java_files
from mcforall.fx.effect import at
from mcforall.fx.sprites import SPRITES, Sheet
from mcforall.preview.effects import Swarm
from mcforall.project import Mod, activate


@pytest.fixture
def loud(tmp_path):
    """A mod with a creature that breathes fire with a sound."""
    m = Mod("test", "Test", "0.1.0", root=tmp_path)
    with activate(m):
        m.sound("puff", sound.fire(0.3), distance=20)
        m.effect("flames", fx.fire_breath(length=6, sound="puff"))
        m.effect("boom", fx.explosion(size=2, palette="frost", sound="puff"))
        toad = Model("toad")
        body = toad.bone("body", (0, 4, 0))
        body.box((6, 5, 6), mat.color("#557733"), center=(0, 3, 0))
        body.locator("mouth", (0, 4, -3))
        toad.clip("spit", 1.0).rotate(body, {0: (0, 0, 0), 1: (0, 0, 0)}).effect("flames", "mouth", 0.2, 0.8).sound("entity.frog.eat", at=0.1)
        m.entity("toad", toad)
    return m


def test_both_platforms_get_every_effect_and_sound(loud):
    java, bedrock = java_files(loud), pack_files(loud)
    flames = json.loads(java["mcforall/effects/flames.json"])
    n = len(flames["emitters"])
    assert flames["sounds"] == [[0, "test:puff", 1.6, 1, 20]] and n >= 4
    assert [f"particles/flames_{i}.particle.json" in bedrock for i in range(n)] == [True] * n
    assert java["assets/test/sounds/puff_0.ogg"] == bedrock["sounds/test/puff_0.ogg"] and java["assets/test/sounds/puff_0.ogg"][:4] == b"OggS"
    assert "test:puff" in json.loads(bedrock["sounds/sound_definitions.json"])["sound_definitions"]
    clip = json.loads(java["mcforall/entities/toad.json"])["rig"]["clips"][0]
    assert clip["effects"] == [[0.2, 0.8, "test:flames", "mouth"]] and clip["sounds"] == [[0.1, "minecraft:entity.frog.eat", 1, 1, 0]]
    animation = json.loads(bedrock["animations/toad.animation.json"])["animations"]["animation.test.toad.spit"]
    assert sum(len(v) for v in animation["particle_effects"].values()) == n
    entity = json.loads(bedrock["entity/toad.entity.json"])["minecraft:client_entity"]["description"]
    assert entity["particle_effects"]["flames_0"] == "test:flames_0"


def test_the_same_mod_gives_the_same_files(loud):
    assert pack_files(loud) == pack_files(loud)


def test_check_finds_names_that_do_not_exist(loud):
    c = loud.entities["toad"].model.clips["spit"]
    c.effects.append((0.0, 1.0, "nothing", "elbow"))
    c.sounds.append((0.0, "squeak", 1.0, 1.0))
    causes = " ".join(i.cause for i in check(loud) if i.level == "error")
    assert "no effect 'nothing'" in causes and "'elbow'" in causes and "no sound 'squeak'" in causes


def test_a_blast_changes_no_blocks_unless_asked():
    assert fx.explosion().blast.blocks is False and fx.explosion(blocks=True).blast.blocks is True
    assert fx.explosion(strength=0).blast is None


def test_mistakes_are_explained():
    for wrong, word in ((lambda: fx.particles("fog", rate=1), "sprite"), (lambda: fx.particles("smoke"), "burst"),
                        (lambda: fx.particles("smoke", rate=1, color="red"), "color"), (lambda: fx.explosion(palette="mud"), "palette")):
        with pytest.raises(McfaError, match=word):
            wrong()


def test_fire_reaches_about_as_far_as_asked():
    swarm = Swarm(fx.fire_breath(length=10), floor=None)
    far = 0.0
    for _ in range(40):
        swarm.step()
        far = max([far] + [p["at"][2] for p in swarm.live if p["emitter"].sprite == "flame" and at(p["emitter"].color, p["age"] / p["life"])[3] > 0.2])
    assert 7 < far < 13


def test_light_adds_and_smoke_covers():
    sheet = Sheet([(n, n not in ("smoke", "chunk")) for n in SPRITES])
    x, y, size, _, _ = sheet.place["glow", True]
    glow = sheet.java[y:y + size, x:x + size]
    x, y, size, _, _ = sheet.place["smoke", False]
    smoke = sheet.java[y:y + size, x:x + size]
    assert glow[..., 3].max() == 0 and glow[..., 0].max() > 200
    assert smoke[..., 3].max() > 150 and (smoke[..., 0] <= smoke[..., 3]).all()


def test_sounds_are_clean():
    for s in (sound.roar(0.5), sound.wing_beat(), sound.fire(0.6), sound.explosion(2), sound.snap(), sound.thud()):
        x = s.samples
        assert 0.5 < np.abs(x).max() <= 1 and abs(x[0]) < 0.01 and abs(x[-1]) < 0.01 and np.sqrt((x ** 2).mean()) > 0.05
