"""Sounds from parts: what they are made of, what can be done with them, and what players get."""
import json

import numpy as np
import pytest

from conftest import each
from mcforall import fx, gait, mat, rig, sound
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
    "thunder": lambda: sound.thunder(1, 3), "far storm": lambda: sound.thunder(0, 3), "zap": sound.zap, "gate": lambda: sound.hum(2), "generator": lambda: sound.hum(2, 45, 0.9, 0),
    "sparkle": sound.sparkle, "rumble": sound.rumble, "pebble": lambda: sound.splash(0.3), "whale": lambda: sound.splash(4), "crowd": lambda: sound.voice(0.4).crowd(8), "far roar": lambda: sound.roar(1).far(120),
    "whoosh": sound.whoosh, "tune": lambda: sound.tune("c5 e5+g5 - c6"), "tune from a list": lambda: sound.tune(["c5", "e5+g5", "-", "c6"]),
    **{f"hit {m}": (lambda m=m: sound.hit(m)) for m in ("bone", "crystal", "drum", "earth", "glass", "metal", "stone", "wood")},
    **{f"step {g}": (lambda g=g: sound.step(g, claws=0.5)) for g in ("earth", "grass", "gravel", "metal", "mud", "snow", "stone", "wood")},
}


@each("name", PARTS)
def test_every_part_is_clean_and_as_loud_as_the_others(name):
    s, again = PARTS[name](), PARTS[name]()
    x, m = s.finished, measure(s, encoded=False)
    assert m.finite and m.clipped == 0 and MIN_RMS_DBFS < m.rms_dbfs < MAX_RMS_DBFS and m.peak > 0.2
    assert abs(x[0]) < 0.01 and abs(x[-1]) < 0.01 and abs(x.mean()) < 0.01
    assert s.key == again.key and np.array_equal(x, again.finished)


@each("made, hz", [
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


def test_what_changes_on_the_way():
    long = sound.tone(400, 1, "pure")
    up = long.pitch([(0, 1), (1, 3)])
    assert main_tone(up.samples[:4000]) < 520 and main_tone(up.samples[-4000:]) > 950 and 0.5 < up.length < 0.6
    swell = sound.noise(1, loud=1).volume([(0, 0), (1, 1)]).samples
    assert (swell[-9000:] ** 2).mean() > 20 * (swell[:9000] ** 2).mean()
    opens = sound.noise(1, 100, 9000, loud=1).only(high=[(0, 200), (1, 9000)]).samples
    assert main_tone(opens[:8000]) < 400 and (np.diff(opens[-8000:]) ** 2).mean() > 20 * (np.diff(opens[:8000]) ** 2).mean()


def test_from_far_away_it_is_dull_and_the_mod_ships_it(make):
    near = sound.explosion(3)
    high = [(lambda f: (f[len(f) // 8:] ** 2).sum() / (f ** 2).sum())(np.abs(np.fft.rfft(x.samples))) for x in (sound.hit("metal"), sound.hit("metal").far(40), sound.hit("metal").far(200))]
    assert high[0] > 2 * high[1] and high[1] > high[2] and near.far(100).length > near.length + 1
    mod = make("""from mcforall import mod, sound
mod.sound("boom", sound.explosion(2), distance=48, far=200, vary=0.1)
mod.sound("horn", sound.tone("a3", 1, "horn"), distance=48, far=96)
mod.sound("horn_far", sound.tone("a2", 1, "horn"))
mod.sound("tick", sound.hit("bone", 0.3))""")
    files = java_files(mod)
    sounds = json.loads(files["assets/made/sounds.json"])
    assert list(sounds) == ["boom", "boom_far", "horn", "horn_far", "tick"] and [sounds[n]["sounds"][0]["attenuation_distance"] for n in ("boom", "boom_far", "horn_far")] == [48, 200, 96]
    assert sounds["boom_far"]["subtitle"] == "subtitles.made.boom" and sounds["horn_far"]["subtitle"] == "subtitles.made.horn_far"
    assert json.loads(files["mcforall/sounds/boom.json"]) == {"id": "made:boom", "range": 48, "far": 200, "vary": 0.1} and "mcforall/sounds/boom_far.json" not in files
    assert files["assets/made/sounds/horn_far_0.ogg"] == mod.sounds["horn_far"].variants[0].encoded()
    with pytest.raises(McfaError, match="far is more than distance"):
        mod.sound("wrong", sound.snap(), distance=50, far=20)
    mod.sound("both", [sound.hit("wood"), sound.hit("stone")])
    assert len(mod.sounds["both"].variants) == 2


def test_a_hum_goes_on_without_a_seam():
    on = fx.hum(sound.noise(3, loud=1), 0.6)
    x, every = on.sounds[0][1].samples, int(on.length * RATE)
    assert on.length == pytest.approx(2.4, abs=0.01)
    twice = np.zeros(every + len(x))
    twice[:len(x)] += x
    twice[every:] += x
    loud = [float(np.sqrt((twice[i:i + 4410] ** 2).mean())) for i in range(RATE, len(twice) - RATE, 4410)]
    assert max(loud) < 1.6 * min(loud)
    with pytest.raises(McfaError, match="a sound itself"):
        fx.hum("wind")


def test_your_own_file_can_be_changed_too(tmp_path):
    path = tmp_path / "beep.ogg"
    path.write_bytes(sound.tone(500, 0.5, "pure").encoded())
    mine = sound.from_file(path)
    assert mine.encoded() == path.read_bytes()
    assert main_tone(mine.pitch(2).finished) == pytest.approx(1000, rel=0.02)


@each("wrong, text", [
    (lambda: sound.tone("h4").samples, "note"), (lambda: sound.tone(kind="tuba").samples, "bell"), (lambda: sound.noise(1, 900, 300).samples, "above low"),
    (lambda: sound.grains(kind="wet").samples, "drop"), (lambda: sound.hit("cheese").samples, "wood"), (lambda: sound.voice(mouth="x").samples, "letters"),
    (lambda: sound.voice(pitch="loud").samples, "note"), (lambda: sound.tone([(0, 200), 5]).samples, "keys"), (lambda: sound.step("lava"), "gravel"),
    (lambda: sound.tune(" - "), "spaces"), (lambda: sound.tone(length=99).samples, "30 seconds"), (lambda: sound.tone().echo(3), "0 to 1"),
    (lambda: sound.tone().cut(1, 0.5), "after start"), (lambda: sound.tone().only(900, 100), "below high"),
    (lambda: sound.tone().volume([(0, 1), (1, 30)]), "0 to 20"), (lambda: sound.tone().pitch("up"), "not a number"), (lambda: sound.tone().only([(0, 900), (1, 100)], 500), "do not cross"), (lambda: sound.tone().crowd(500), "1 to 60")])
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
