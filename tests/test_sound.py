"""Sounds from parts: what they are made of, what can be done with them, and what players get."""
import json

import numpy as np
import pytest

from mcforall import gait, mat, rig, sound
from mcforall.errors import McfaError
from mcforall.export.java import java_files
from mcforall.model.builder import Model
from mcforall.preview.sounds import main_tone, preview_sound, tones
from mcforall.sound.files import RATE
from mcforall.sound.loudness import MAX_RMS_DBFS, MIN_RMS_DBFS, measure

PARTS = {
    "bell": lambda: sound.tone("a4"), "horn": lambda: sound.tone("a3", 1, "horn"), "wind": lambda: sound.noise(1.5, 150, [(0, 500), (0.5, 1100), (1, 500)], gusts=0.8),
    "rattle": lambda: sound.grains(0.8, 45, 2500, 6000, 0.008), "bubbles": lambda: sound.grains(1, 12, 300, 900, 0.06, "drop"),
    "howl": lambda: sound.voice(1.4, [(0, 230), (0.2, 480), (1, 260)], "uou", 0.05), "growl": lambda: sound.voice(1, 75, "mo", 0.9, size=1.4),
    "whoosh": sound.whoosh, "tune": lambda: sound.tune("c5 e5+g5 - c6"), "tune from a list": lambda: sound.tune(["c5", "e5+g5", "-", "c6"]),
    **{f"hit {m}": (lambda m=m: sound.hit(m)) for m in ("bone", "crystal", "drum", "earth", "glass", "metal", "stone", "wood")},
    **{f"step {g}": (lambda g=g: sound.step(g, claws=0.5)) for g in ("earth", "grass", "gravel", "metal", "mud", "snow", "stone", "wood")},
}


@pytest.mark.parametrize("name", PARTS)
def test_every_part_is_clean_and_as_loud_as_the_others(name):
    s, again = PARTS[name](), PARTS[name]()
    x, m = s.finished, measure(s, encoded=False)
    assert m.finite and m.clipped == 0 and MIN_RMS_DBFS < m.rms_dbfs < MAX_RMS_DBFS and m.peak > 0.2
    assert abs(x[0]) < 0.01 and abs(x[-1]) < 0.01 and abs(x.mean()) < 0.01
    assert s.key == again.key and np.array_equal(x, again.finished)


@pytest.mark.parametrize("made, hz", [
    (lambda: sound.tone("a4", 1, "pure"), 440), (lambda: sound.tone("eb3", 1, "pure"), 155.6), (lambda: sound.tone("a4", 1, "pure").pitch(2), 880),
    (lambda: sound.hit("wood", 2), 120), (lambda: sound.hit("wood", 1), 240), (lambda: sound.voice(0.3, 3000, "i", 0, 0, size=0.2), 3000)])
def test_it_has_the_tone_that_was_asked(made, hz):
    assert main_tone(made().finished) == pytest.approx(hz, rel=0.04)


def test_a_mix_holds_both_and_volume_counts_only_there():
    low, high = sound.tone(200, 0.5, "pure"), sound.tone(3000, 0.5, "pure")
    both = low + high.volume(0.1).after(0.5)
    assert both.length == pytest.approx(1.0, abs=0.01)
    x = both.finished
    first, second = x[:RATE // 2], x[RATE // 2:]
    assert main_tone(first) == pytest.approx(200, rel=0.02) and main_tone(second) == pytest.approx(3000, rel=0.02)
    assert np.abs(second).max() < 0.2 * np.abs(first).max()
    assert np.abs(high.volume(0.1).finished).max() == pytest.approx(np.abs(high.volume(1).finished).max(), rel=0.05)
    assert both.key != (low + high).key


def test_what_every_sound_can_do():
    x = sound.hit("stone")
    long, n = sound.noise(1, loud=1), x.length
    assert x.pitch(0.5).length == pytest.approx(2 * n, rel=0.01) and x.after(0.3).length == pytest.approx(n + 0.3, abs=0.001)
    assert x.echo(0.5, 1).length == pytest.approx(n + 1, abs=0.001) and long.cut(0.2, 0.5).length == pytest.approx(0.3, abs=0.001)
    assert np.array_equal(x.reverse().samples[::-1], x.samples)
    assert 0.55 < x.repeat(4, 0.2, 0).length < 0.6 + n + 0.01
    assert np.abs(long.fade(0.5, 0.2).samples[:400]).max() < 0.02 and np.abs(long.fade(0.5, 0.2).samples[-400:]).max() < 0.05
    dull, thin = long.only(high=400).samples, long.only(low=3000).samples
    assert main_tone(dull) < 500 and main_tone(thin) > 1800
    loop = long.looped(0.2)
    assert loop.length == pytest.approx(0.8, abs=0.001)
    seam = abs(loop.samples[0] - loop.samples[-1])
    assert seam < 4 * np.abs(np.diff(loop.samples)).std() + 0.02
    assert (long.shake(10, 1).samples[::4410] ** 2).max() < 1 and (x.rough(1).finished ** 2).mean() > (x.finished ** 2).mean()


def test_your_own_file_can_be_changed_too(tmp_path):
    path = tmp_path / "beep.ogg"
    path.write_bytes(sound.tone(500, 0.5, "pure").encoded())
    mine = sound.from_file(path)
    assert mine.encoded() == path.read_bytes()
    assert main_tone(mine.pitch(2).finished) == pytest.approx(1000, rel=0.02)


@pytest.mark.parametrize("wrong, text", [
    (lambda: sound.tone("h4").samples, "note"), (lambda: sound.tone(kind="tuba").samples, "bell"), (lambda: sound.noise(1, 900, 300).samples, "above low"),
    (lambda: sound.grains(kind="wet").samples, "drop"), (lambda: sound.hit("cheese").samples, "wood"), (lambda: sound.voice(mouth="x").samples, "letters"),
    (lambda: sound.voice(pitch="loud").samples, "note"), (lambda: sound.tone([(0, 200), 5]).samples, "keys"), (lambda: sound.step("lava"), "gravel"),
    (lambda: sound.tune(" - "), "spaces"), (lambda: sound.tone(length=99).samples, "30 seconds"), (lambda: sound.tone().echo(3), "0 to 1"),
    (lambda: sound.tone().cut(1, 0.5), "after start"), (lambda: sound.tone().only(900, 100), "below high")])
def test_mistakes_say_what_to_write(wrong, text):
    with pytest.raises(McfaError) as e:
        wrong()
    assert text in str(e.value)


def test_subtitles_and_pictures(make, tmp_path):
    mod = make("""from mcforall import mod, sound
mod.sound("deep_gong", sound.hit("metal", 5), sound.hit("metal", 5, seed=2), subtitle={"en_us": "Gong sounds", "nl_nl": "Gong klinkt"})
mod.sound("tick", sound.hit("bone", 0.3))""")
    files = java_files(mod)
    words = {k: json.loads(files[f"assets/made/lang/{k}.json"]) for k in ("en_us", "nl_nl")}
    assert words["en_us"]["subtitles.made.deep_gong"] == "Gong sounds" and words["nl_nl"] == {"subtitles.made.deep_gong": "Gong klinkt"}
    assert words["en_us"]["subtitles.made.tick"] == "Tick"
    assert json.loads(files["assets/made/sounds.json"])["tick"]["subtitle"] == "subtitles.made.tick"
    written = preview_sound("deep_gong", mod.sounds["deep_gong"], tmp_path)
    assert [p.name for p in written] == ["sound_deep_gong.png", "sound_deep_gong_0.ogg", "sound_deep_gong_1.ogg"] and all(p.stat().st_size > 500 for p in written)
    db = tones(sound.tone(1000, 0.4, "pure").finished, 20, 60)
    assert 25 < int(db[:, 10].argmax()) < 32                       # 1000 Hz lies near the middle of the picture


def test_every_foot_sounds_when_it_lands():
    m = Model("m")
    body = m.bone("body", (0, 8, 0))
    body.box((8, 6, 12), mat.color("#777777"), center=(0, 9, 0))
    legs = []
    for z in (-4, 4):
        leg = rig.leg(body, f"left_{z + 4}", [(3, 7, z), (3, 1, z)]).dress(2, mat.color("#777777"))
        leg.foot.box((2, 1, 2), mat.color("#777777"), center=(3, 0.5, z))
        legs += [leg, leg.mirrored()]
    gait.walk(m.clip("walk", 0.8, loop=True, speed=1), legs, lift=1, step="block.moss.step", loud=0.3)
    cues = m.bake().clips["walk"].sounds
    assert [round(c[0], 2) for c in cues] == [0, 0.2, 0.4, 0.6] and {c[1] for c in cues} == {"block.moss.step"} and len({round(c[3], 3) for c in cues}) == 4


def test_a_wrong_value_is_told_where_the_sound_is_made():
    with pytest.raises(McfaError, match="length=.* is not a number") as e:
        sound.voice([(0, 90), (1, 60)], 1.5)
    assert e.value.where == "sound.voice" and "pitch" in e.value.fix
    with pytest.raises(TypeError, match=r"voice\(\) .*'wide'"):
        sound.voice(1, wide=3)
