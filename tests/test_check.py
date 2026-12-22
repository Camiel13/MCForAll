import json
import shutil
import subprocess

import numpy as np
import pytest

from mcforall import McfaError, Model, mat, sound
from mcforall.check.checks import Issue, check
from mcforall.cli import main
from mcforall.project import Mod, activate
from mcforall.sound import loudness

BOX = "m = Model('m')\na = m.bone('a')\na.box((4, 4, 4), STONE)\n"


@pytest.mark.parametrize("source, level, text", [
    ("", "error", "defines nothing"),
    (BOX + "mod.entity('m', m, width=0)", "error", "hitbox"),
    (BOX + "mod.entity('m', m, health=0)", "error", "health"),
    (BOX + "mod.entity('m', m, default_clip='run')", "error", "default clip 'run'"),
    (BOX + "mod.entity('m', m, seats='back')", "error", "seat 'back'"),
    (BOX + "m.clip('c', 1).rotate('b', {0: (0, 0, 0)})\nmod.entity('m', m)", "error", "bone does not exist"),
    (BOX + "m.clip('c', 1, loop=True).rotate('a', {0: (0, 0, 0), 1: (20, 0, 0)})\nmod.entity('m', m)", "warn", "jumps when the loop"),
    (BOX + "m.clip('c', 1).rotate('a', {0: (0, 0, 0), 0.05: (90, 0, 0)})\nmod.entity('m', m)", "warn", "snaps"),
    (BOX + "m.clip('c', 1, loop=True).rotate('a', lambda t: (40 * (round(t * 20) % 2), 0, 0))\nmod.entity('m', m)", "warn", "it trembles"),
    (BOX + "m.clip('c', 1).scale('a', {0: (0, 1, 1)})\nmod.entity('m', m)", "warn", "scale reaches 0"),
    (BOX + "for i in range(60): a.box((1, 1, 1), STONE, center=(9 + 1.5 * (i % 8), 1.5 * (i // 8), 9))\nmod.entity('m', m)", "warn", "budget of 60"),
    (BOX + "m.bone('left_leg', pivot=(-3, 0, 0)).box((2, 4, 2), STONE)\nmod.entity('m', m)", "warn", "bone 'left_leg' is on its right side"),
    ("m = Model('m')\nf = m.bone('f', foot=True)\nf.box((4, 2, 4), STONE, center=(0, 1, 0))\nm.clip('c', 1, loop=True, speed=1).move('f', {0: (0, 0, 0), .5: (0, 0, 8), 1: (0, 0, 0)})\nmod.entity('m', m)",
     "warn", "slides"),
    ("m = Model('m')\nf = m.bone('f', foot=True)\nf.box((4, 2, 4), STONE, center=(0, 1, 0))\nm.clip('c', 1, loop=True).move('f', {0: (0, -3, 0)})\nmod.entity('m', m)",
     "warn", "into the ground"),
])
def test_finds(make, source, level, text):
    issues = check(make(source, "lite"))
    assert [i.level for i in issues if text in i.cause] == [level], issues
    assert all(i.where and i.fix for i in issues)


def test_trembling_is_told_once_instead_of_as_jumps(make):
    issues = check(make(BOX + "m.clip('c', 1.05, loop=True).rotate('a', lambda t: (90 * (round(t * 20) % 2), 0, 0))\nmod.entity('m', m)"))
    assert len(issues) == 1 and "trembles" in issues[0].cause and "90 degrees" in issues[0].cause
    assert check(make(BOX + "m.clip('c', 1, loop=True).rotate('a', lambda t: (5 * (round(t * 20) % 2), 0, 0))\nmod.entity('m', m)")) == []


def test_a_full_turn_is_a_closed_loop(make):
    assert check(make(BOX + "m.clip('c', 2, loop=True).rotate('a', {0: (0, 0, 0), 2: (0, 360, 0)})\nmod.entity('m', m)")) == []


def test_probe_is_clean(probe):
    assert check(probe) == []


def test_large_creatures_have_twice_the_budget(make):
    boxes = "for i in range(90): a.box((1, 1, 1), STONE, center=(9 + 1.5 * (i % 8), 1.5 * (i // 8), 9))\nmod.entity('m', m)"
    assert "budget" in check(make(BOX + boxes, "lite"))[0].cause
    assert check(make(BOX + "a.box((4, 4, 4), STONE, center=(80, 0, 9))\n" + boxes, "lite")) == []


def test_a_planted_foot_that_moves_with_the_ground_is_fine(make):
    """One block per second is 16 pixels per second backwards while it stands, and it swings forward in the air."""
    assert check(make("""
m = Model("m")
m.bone("f", foot=True).box((4, 2, 4), STONE, center=(0, 1, 0))
m.clip("walk", 1, loop=True, speed=1).move("f", {0: (0, 0, -4), .5: (0, 0, 4), .75: (0, 3, 0), 1: (0, 0, -4)})
mod.entity("m", m)""")) == []


SCUTTLE = """
from mcforall import behavior as b
m = Model("m")
m.bone("f", foot=True).box((4, 2, 4), STONE, center=(0, 1, 0))
m.clip("walk", 1, loop=True, speed=1).move("f", {{0: (0, 0, -4), .5: (0, 0, 4), .75: (0, 3, 0), 1: (0, 0, -4)}})
mod.entity("m", m, speed={}, behavior=[b.wander()])"""


def test_a_creature_that_outruns_its_walk_clip_slides(make):
    issues = check(make(SCUTTLE.format(0.28)))
    assert len(issues) == 1 and "its feet slide: speed=0.28 walks 3.4 blocks per second" in issues[0].cause
    assert check(make(SCUTTLE.format(0.2))) == []


@pytest.mark.parametrize("second, says", [
    ("a.box((2, 4, 2), STONE)", "boxes 1 (4x4x4 at 0,0,0) and 2 (2x4x2 at 0,0,0) of bone 'a' share a plane (up side) and will flicker"),
    ("m.bone('b').box((2, 4, 2), STONE, center=(0, 0, 1))", "box 1 (4x4x4 at 0,0,0) of bone 'a' and box 1 (2x4x2 at 0,0,1) of bone 'b' share"),
    ("b = m.bone('b')\nb.box((2, 4, 2), STONE, center=(0, 9, 0))\nm.clip('c', 1, loop=True).move('b', {0: (0, -9, 0)})", "box 1 (2x4x2 at 0,9,0) of bone 'b' share a plane"),
    ("a.box((4, 4, 4), STONE)\na.box((4, 4, 4), STONE)", "share a plane"),
])
def test_boxes_in_one_plane_come_apart_by_themselves(make, second, says):
    project = make(BOX + second + "\nmod.entity('m', m)")
    assert not [i for i in check(project) if "plane" in i.cause]
    cubes = [c for b in project.entities["m"].model.bones for c in b.cubes]
    assert cubes[0].inflate == 0 and 0 < cubes[1].inflate < 0.1          # the small one, or the last one, lies in front
    for c in cubes:
        c.inflate = 0.0
    assert [i.level for i in check(project) if says in i.cause]          # and what cannot come apart is still told


def test_bones_that_never_show_together_stay_as_they_are(make):
    source = "m = Model('m')\nfor when in ({}):\n    m.bone('b' + str(len(m._bones)), visible_when=when).box((4, 4, 4), STONE)\nmod.entity('m', m)"
    sizes = [[b.cubes[0].inflate for b in make(source.format(flags)).entities["m"].model.bones] for flags in ("'open', '!open'", "'open', 'closed'")]
    assert sizes == [[0, 0], [0, 0.03]]


def _tone(amplitude: float, seconds: float = 0.25, hz: float = 440.0) -> np.ndarray:
    t = np.arange(int(seconds * loudness.RATE)) / loudness.RATE
    return amplitude * np.sin(2 * np.pi * hz * t)


def _sound_mod(tmp_path, name: str, *variants) -> Mod:
    m = Mod("snd", "Sound Test", "0.1.0", root=tmp_path)
    with activate(m):
        model = Model("m")
        model.bone("a").box((4, 4, 4), mat.color("#888888"))
        m.entity("m", model)
        m.sound(name, *variants)
    return m


def _encode_pcm(samples: np.ndarray, channels: int = 1) -> bytes:
    tool = shutil.which("ffmpeg")
    if not tool:
        pytest.skip("ffmpeg not installed")
    pcm = np.clip(np.round(samples * 32767), -32768, 32767).astype("<i2").tobytes()
    run = subprocess.run(
        [tool, "-v", "error", "-f", "s16le", "-ar", str(loudness.RATE), "-ac", str(channels), "-i", "-",
         "-c:a", "libvorbis", "-q:a", "3", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact",
         "-f", "ogg", "-"],
        input=pcm, capture_output=True, check=True,
    )
    return run.stdout


@pytest.mark.parametrize("samples, level, text", [
    (_tone(0.0), "warn", "silent"),
    (_tone(0.05), "warn", "too quiet"),
    (_tone(0.8), "warn", "very loud"),
    (_tone(1.2), "warn", "clips"),
    (np.array([], dtype=np.float64), "error", "no audio samples"),
    (np.array([0.0, np.nan, 0.1]), "error", "NaN or infinite"),
])
def test_sound_loudness_checks(tmp_path, samples, level, text):
    issues = check(_sound_mod(tmp_path, "beep", sound.Sound(samples)))
    matched = [i for i in issues if i.where == "sound 'beep'" and text in i.cause]
    assert [i.level for i in matched] == [level], issues
    assert all(i.fix for i in matched)


def test_a_bang_with_a_long_tail_is_not_quiet(tmp_path):
    bang = np.concatenate([_tone(0.5, 0.1), np.zeros(loudness.RATE * 6)])
    assert check(_sound_mod(tmp_path, "bang", sound.Sound(bang))) == []


def test_clean_sound_has_no_issues(tmp_path):
    assert check(_sound_mod(tmp_path, "beep", sound.Sound(_tone(0.5)))) == []


def test_vorbis_overshoot_is_flagged(tmp_path):
    """A sound that is clean in raw samples but clips after Ogg Vorbis encoding reports it."""
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    base = sound.roar(2.4, 1.0, seed=1).samples
    hot = base / float(np.abs(base).max()) * 0.92
    assert float(np.abs(hot).max()) < 1.0
    issues = check(_sound_mod(tmp_path, "roar", sound.Sound(hot), sound.roar(2.1, 0.92, seed=7)))
    assert len(issues) == 1, issues
    assert issues[0].level == "warn"
    assert issues[0].where == "sound 'roar' variant 0"
    assert "clips" in issues[0].cause and "after Ogg Vorbis encoding" in issues[0].cause
    assert "dBFS" in issues[0].cause and "dBFS" in issues[0].fix


def test_stereo_and_corrupt_ogg_files(tmp_path):
    mono = _tone(0.5)
    stereo = np.column_stack([mono, mono * 0.5]).ravel()
    ogg_path = tmp_path / "stereo.ogg"
    ogg_path.write_bytes(_encode_pcm(stereo, channels=2))
    issues = check(_sound_mod(tmp_path, "wide", sound.from_file(ogg_path)))
    assert any(i.level == "warn" and "2 channels (expected mono)" in i.cause for i in issues), issues

    bad_path = tmp_path / "corrupt.ogg"
    bad_path.write_bytes(b"OggS" + b"\x00" * 10 + b"\x01vorbis" + b"\xff" * 64)
    bad_issues = check(_sound_mod(tmp_path, "bad", sound.from_file(bad_path)))
    assert [i.level for i in bad_issues] == ["error"] and "could not decode" in bad_issues[0].cause


def test_measure_is_deterministic_and_handles_missing_ffmpeg(tmp_path, monkeypatch):
    s = sound.Sound(_tone(0.5))
    first = loudness.measure(s, encoded=False)
    second = loudness.measure(s, encoded=False)
    assert first == second and first.source == "samples" and first.to_dict()["channels"] == 1
    assert -6.2 < first.peak_dbfs < -5.8 and -9.2 < first.rms_dbfs < -8.8

    ogg = _encode_pcm(_tone(0.5, hz=330.0))
    monkeypatch.setattr(loudness, "_OGG_CACHE", {})
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert loudness.measure(sound.Sound(_tone(0.5)), encoded=True).source == "samples"
    issues = check(_sound_mod(tmp_path, "clip", sound.Sound(ogg=ogg)))
    assert [i.level for i in issues] == ["warn"] and "ffmpeg" in issues[0].cause and "not installed" in issues[0].cause


def test_check_json_includes_sound_warnings(tmp_path, capsys):
    (tmp_path / "content").mkdir()
    (tmp_path / "mcfa.toml").write_text('[project]\nid = "quiet"\nname = "Quiet"\nversion = "0.1.0"\n')
    (tmp_path / "content" / "main.py").write_text(
        "import numpy as np\nfrom mcforall import Model, mat, mod, sound\n"
        "m = Model('m')\nm.bone('a').box((4, 4, 4), mat.color('#888888'))\n"
        "mod.sound('whisper', sound.Sound(np.full(4410, 0.02)))\n"
        "mod.entity('m', m)\n"
    )
    code = main(["check", "--project", str(tmp_path), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0 and payload["ok"] is True
    assert len(payload["issues"]) == 1
    assert payload["issues"][0]["level"] == "warn"
    assert payload["issues"][0]["where"] == "sound 'whisper'"
    assert "too quiet" in payload["issues"][0]["cause"]


@pytest.mark.parametrize("turn, mark, warns", [(85, None, True), (85, 0.55, False), (85, 0.2, True), (140, 0.55, True)])
def test_a_blow_may_be_fast(make, turn, mark, warns):
    project = make(f"""
m = Model('m')
m.bone('arm', (0, 8, 0)).box((2, 8, 2), STONE, center=(0, 5, 0))
c = m.clip('hit', 1).rotate('arm', {{0: (0, 0, 0), 0.5: (0, 0, 0), 0.55: ({turn}, 0, 0), 1: (0, 0, 0)}}, ease='linear')
{f"c.mark('hit', {mark})" if mark else ''}
mod.entity('m', m)
""")
    assert any("snaps" in i.cause for i in check(project)) == warns


@pytest.mark.parametrize("speed, slide, said", [(2.4, 14, False), (2.4, 20, True), (0.5, 14, True)])
def test_how_far_a_foot_may_slide_grows_with_the_speed(make, speed, slide, said):
    """Who walks fast lands and leaves fast, and nobody sees that."""
    found = check(make(f"""
m = Model('m')
leg = rig.leg(m.bone('body', (0, 12, 0)).box((6, 4, 6), STONE), 'left_leg', [(0, 10, 0), (0, 5, -0.5), (0, 1, 0)]).dress([2, 2], STONE)
leg.foot.box((3, 2, 3), STONE, center=(0, 1, 0))
back = {speed * 16 - slide}
c = m.clip('walk', 1, loop=True, speed={speed})
c.move(leg.foot, lambda t: (0, 0, back * (t - .25)) if t <= .5 else (0, 4 * (1 - abs(4 * t - 3)), back * (.75 - t)))
mod.entity('m', m)
""".replace("m = Model", "from mcforall import rig\nm = Model", 1)))
    assert any("slides" in i.cause for i in found) == said, found


@pytest.mark.parametrize("cause, fix, said", [
    ("unknown sprite 'snowflake'", "use one of: glow, flake, drop, or draw one", "did you mean 'flake'? Use one of: glow, flake"),
    ("unknown sprite 'electricity_spark'", "use one of: glow, spark", "did you mean 'spark'?"), ("unknown side 'fornt'", "use front, back, left", "did you mean 'front'? Use front"), ("clip 'bite' does not exist", "use one of: idle, walk", "use one of: idle, walk"),
    ("it becomes 'x'", "use x, y or z", "use x, y or z"), ("size='abc' is wrong", "give a number", "give a number")])
def test_a_name_that_is_nearly_right_is_guessed(cause, fix, said):
    assert McfaError("here", cause, fix).fix.startswith(said) and Issue("warn", "here", cause, fix).fix.startswith(said)
