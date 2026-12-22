import json

import pytest

from mcforall.cli import main
from mcforall.errors import McfaError


def run(capsys, *args):
    code = main([str(a) for a in args])
    return code, capsys.readouterr()


@pytest.mark.parametrize("detail", ["lite", "standard", "epic"])
def test_a_new_project_builds_unchanged(tmp_path, capsys, detail):
    assert run(capsys, "new", tmp_path / "My Demo")[0] == 0
    project = ["--project", tmp_path / "My Demo", "--detail", detail, "--json"]
    code, out = run(capsys, "check", *project)
    assert code == 0 and json.loads(out.out)["issues"] == []
    code, out = run(capsys, "preview", *project)
    assert code == 0 and len(json.loads(out.out)["images"]) == 3
    code, out = run(capsys, "build", "--no-bundle", *project)
    assert code == 0 and json.loads(out.out)["client"].endswith("dist/my_demo-0.1.0+26.2-client.jar")
    steps = [json.loads(x) for x in (tmp_path / "My Demo" / ".mcfa" / "events.jsonl").read_text().splitlines()]
    assert {"check", "preview", "build"} <= {s["step"] for s in steps if s["status"] == "ok"}
    scene = json.loads((tmp_path / "My Demo" / ".mcfa" / "scene" / "lantern.json").read_text())
    assert scene["format"] == 1 and (tmp_path / "My Demo" / ".mcfa" / "scene" / scene["model"]["texture"]["file"]).is_file()
    assert "{{" not in "".join(p.read_text() for p in (tmp_path / "My Demo").glob("*.*") if p.is_file())


def test_new_never_overwrites(tmp_path, capsys):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "notes.txt").write_text("mine")
    code, out = run(capsys, "new", tmp_path / "x")
    assert code == 1 and "already has files" in out.err
    assert [p.name for p in (tmp_path / "x").iterdir()] == ["notes.txt"]


def test_an_error_names_the_line(probe_root, capsys):
    f = probe_root / "content" / "probe.py"
    f.write_text(f.read_text() + "\nprobe.bone('body')\n")
    line = len(f.read_text().splitlines())
    code, out = run(capsys, "check", "--project", probe_root, "--json")
    error = json.loads(out.out)["error"]
    assert code == 1 and f"content/probe.py:{line}" in error["where"] and error["cause"] and error["fix"]


def test_errors_stop_a_build(probe_root, capsys):
    f = probe_root / "content" / "probe.py"
    f.write_text(f.read_text().replace('seats="seat"', 'seats="chair"'))
    code, out = run(capsys, "build", "--project", probe_root)
    assert code == 1 and "seat 'chair'" in out.out and not (probe_root / "dist").exists()


def test_unknown_names_list_the_choices(probe_root, capsys):
    assert "use one of: turn" in run(capsys, "preview", "--clip", "run", "--project", probe_root)[1].err
    assert "use one of: probe" in run(capsys, "preview", "wolf", "--project", probe_root)[1].err


def test_docs_are_found_from_a_project(capsys):
    found = json.loads(run(capsys, "docs", "--json")[1].out)["pages"]
    assert {"models", "effects", "integrate"} <= set(found) and all(found.values())
    assert "# Effects" in run(capsys, "docs", "effects.md")[1].out
    code, said = run(capsys, "docs", "efects")
    assert code == 1 and "did you mean effects?" in said.err


def test_list_and_describe_cover_the_api(capsys):
    names = json.loads(run(capsys, "list", "--json")[1].out)["items"]
    assert {
        "Model.bone", "Bone.box", "ClipBuilder.rotate", "Mod.entity", "mat.color", "Detail",
        "attack.Strike",
        "trial", "trial.Trial", "trial.look", "trial.click", "trial.hold", "trial.count_entities",
        "bench", "bench.bench_entities",
    } <= set(names)
    assert all(names.values()), [n for n, text in names.items() if not text]
    halfway = [n for n, text in names.items() if text.count("(") != text.count(")") or text[-1] == "," or text.endswith((" a", " as", " its", " other", " the", " and"))]
    assert not halfway
    for name in names:
        assert run(capsys, "describe", name)[0] == 0
    assert "hitbox in blocks" in run(capsys, "describe", "mod.entity")[1].out
    assert "windup" in run(capsys, "describe", "attack.Strike")[1].out
    assert "dimensions" in run(capsys, "describe", "trial.count_entities")[1].out
    assert "tapering" in run(capsys, "describe", "rig.Chain.dress")[1].out and "rig.Limb.dress" in run(capsys, "list")[1].out
    assert run(capsys, "describe", "rig.Leg.dress")[1].out == run(capsys, "describe", "rig.Limb.dress")[1].out
    assert run(capsys, "describe", "nothing")[0] == 1
    two = run(capsys, "describe", "mat.fur", "fx.trail")[1].out
    assert "mat.fur(" in two and "fx.trail(" in two
    assert "fx.Orbit" in run(capsys, "describe", "tornado")[1].err and "mat.fur" in run(capsys, "describe", "furr")[1].err


@pytest.mark.parametrize("line, fix", [
    ("shape.trim(x, mat.wood(), centre=1)", "shape.trim takes: bone, material"), ("x.box()", "mcfa describe Bone.box"), ("mat.sand()", "mat has: rgb"), ("mat.stnoe()", "did you mean stone"),
    ("gait.walk(m)", "from mcforall import gait"), ("fx.fire()", "did you mean fire_breath"), ("from mcforall import Shape", "did you mean shape"), ("from mcforall import texture", "use one of"), ("mod.entty('a', m)", "did you mean entity"),
    ("m.loft(x)", "use shape.loft"), ("nothing_here", "above this line"), ("1 + 'a'", "correct this line"), ("shape.trim(3, mat.wood())", "shape.trim gets does not fit"),
    ("motion.swing(1.5, 6)", "motion.swing takes: low"), ("fx.aura(at='b')", "fx.loop(fx.aura(...), at)"), ("mod.entity('b', m, name='Bee')", "what players read is title="), ("sound.step(size='x')", "sound.step: size='x' is not a number"), ("fx.wave(radius='x')", "fx.wave: radius='x' is not a number"), ("shape.scatter(3, 4)", "that shape.scatter gets"), ("mat.bricks('#aa8866', '#554433')", "mat.bricks: wide='#554433' is not a number. It takes: base, wide")])
def test_a_wrong_name_gets_advice(tmp_path, line, fix):
    from mcforall.project import load
    (tmp_path / "content").mkdir()
    (tmp_path / "content" / "a.py").write_text(f"from mcforall import Model, fx, mat, mod, motion, shape, sound\nm = Model('a')\nx = m.bone('b')\n{line}\n")
    (tmp_path / "mcfa.toml").write_text('[project]\nid = "ab"\n')
    with pytest.raises(McfaError) as e:
        load(tmp_path)
    assert e.value.where.startswith("content/a.py:4") and fix in e.value.fix


def test_python_m_mcforall_runs_cli():
    import os
    import subprocess
    import sys
    from mcforall import paths

    env = {**os.environ, "PYTHONPATH": str(paths.TOOL_ROOT)}
    proc = subprocess.run([sys.executable, "-m", "mcforall", "list", "--json"], env=env, capture_output=True, text=True)
    assert proc.returncode == 0
    assert "attack.Strike" in json.loads(proc.stdout)["items"]


def test_lab_bench_command_json_and_budget(probe_root, capsys, monkeypatch):
    from mcforall.lab import bench as bench_mod

    fake_result = {
        "entity": "probe:probe",
        "count": 4,
        "seconds": 2.0,
        "fly": 0,
        "before_ms": 1.1,
        "after_ms": 2.7,
        "delta_ms": 1.6,
        "per_entity_ms": 0.4,
        "budget_ms": 50.0,
        "within_budget": True,
        "before": {"avg_ms": 1.1},
        "after": {"avg_ms": 2.7},
    }
    monkeypatch.setattr(bench_mod, "bench_entities", lambda entity, count, **kwargs: {**fake_result, "entity": entity, "count": count})
    code, out = run(capsys, "lab", "bench", "probe", "--count", "4", "--project", probe_root, "--json")
    data = json.loads(out.out)
    assert code == 0 and data["ok"] is True and data["entity"] == "probe:probe" and data["count"] == 4

    fake_result["within_budget"] = False
    code, out = run(capsys, "lab", "bench", "probe:probe", "--count", "4", "--project", probe_root, "--json")
    data = json.loads(out.out)
    assert code == 1 and data["ok"] is False and data["within_budget"] is False


def test_lab_film_audio_flags(probe_root, capsys, monkeypatch):
    from mcforall.lab import film as film_mod

    seen = []

    def fake_film(out_path, seconds, steps, slow, pictures, audio="auto"):
        seen.append(audio)
        return {"film": out_path, "sheet": out_path.with_suffix(".jpg"), "answers": [], "audio": audio is True, "audio_peak_db": -91.0 if audio is True else None}

    monkeypatch.setattr(film_mod, "film", fake_film)
    assert run(capsys, "lab", "film", "a", "--project", probe_root, "--no-audio", "--json")[0] == 0
    assert run(capsys, "lab", "film", "b", "--project", probe_root, "--audio", "--json")[0] == 0
    assert run(capsys, "lab", "film", "c", "--project", probe_root, "--json")[0] == 0
    assert seen == [False, True, "auto"]
    assert "peak -91 dB (silent)" in run(capsys, "lab", "film", "b", "--project", probe_root, "--audio")[1].out


def test_lab_bedrock_commands_json(probe_root, capsys, monkeypatch):
    from mcforall.lab import bedrock

    monkeypatch.setattr(bedrock, "status", lambda: {
        "available": True, "free_memory_mb": 4000, "instance": None, "profile": None, "recorded_id": None,
    })
    code, out = run(capsys, "lab", "bedrock", "status", "--project", probe_root, "--json")
    assert code == 0 and json.loads(out.out)["available"] is True

    monkeypatch.setattr(bedrock, "stop", lambda: {"closed": ["abc12345"], "stopped": True})
    code, out = run(capsys, "lab", "bedrock", "stop", "--project", probe_root, "--json")
    assert code == 0 and json.loads(out.out)["closed"] == ["abc12345"]


def test_an_option_that_is_given_twice_adds_up():
    from mcforall.cli import _parser
    for words, name in ((["lab", "start", "--also", "a", "b", "--also", "c"], "also"), (["lab", "film", "x", "--do", "1:a", "--do", "2:b", "3:c"], "do")):
        assert len(getattr(_parser().parse_args(words), name)) == 3
        assert getattr(_parser().parse_args(words[:3] if name == "do" else words[:2]), name) == []
