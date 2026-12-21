"""The parts of the lab that work without the game."""
import json
from pathlib import Path
import math
import os
import struct
import subprocess

import numpy as np
import pytest

from mcforall import McfaError, paths
from mcforall.lab import bench, film as film_mod, lab, screen, trial


def test_offline_id_is_the_one_minecraft_uses():
    assert lab.offline_id("Notch") == "b50ad385829d3141a2167e7d7539ba7f"


def test_only_our_own_process_counts():
    """A pid that was given to another program must never be stopped."""
    me = os.getpid()
    lab._save({"server": {"pid": me, "born": lab._born(me)}, "client": {"pid": me, "born": "1"}})
    assert lab.alive("server") == me and lab.alive("client") is None and lab.alive("display") is None


def test_stop_without_start():
    assert lab.stop() == {"stopped": [], "left": []}


def test_server_needs_the_eula():
    with pytest.raises(McfaError, match="EULA"):
        lab.start_server([])


def test_no_start_without_memory(monkeypatch):
    monkeypatch.setattr(lab, "_gradle_runs", lambda: False)
    monkeypatch.setattr(lab, "free_memory", lambda: 300)
    with pytest.raises(McfaError, match="300 MB"):
        lab._room_for("client")


def test_no_start_next_to_gradle(monkeypatch):
    monkeypatch.setattr(lab, "_gradle_runs", lambda: True)
    with pytest.raises(McfaError, match="Gradle is running"):
        lab._room_for("server")


def test_lab_stays_away_from_default_ports():
    assert (lab.JAVA_PORT, lab.BEDROCK_PORT, lab.DISPLAY) == (25610, 19142, ":88")
    assert lab.PROPERTIES["server-ip"] == "127.0.0.1"


def test_geyser_asks_no_outside_service():
    config = lab._geyser_config("192.0.2.7", False)
    assert config["bedrock"]["signaling"] == {"stun-discovery": False, "advertise-addresses": ["192.0.2.7"]}
    assert config["enable-metrics"] is False and config["advanced"]["bedrock"]["validate-bedrock-login"] is True


def test_reads_the_hidden_screen(tmp_path):
    image = np.arange(3 * 5 * 3, dtype=np.uint8).reshape(3, 5, 3)
    head = [0] * 25
    head[0], head[4], head[5], head[7], head[11], head[12], head[19] = 104, 5, 3, 0, 32, 5 * 4, 2
    pixels = np.dstack([image[..., ::-1], np.zeros((3, 5, 1), np.uint8)])
    (tmp_path / "fb").write_bytes(struct.pack(">25I", *head) + b"\0" * 4 + b"\0" * 24 + pixels.tobytes())
    assert (screen.grab(tmp_path / "fb") == image).all()


# ---- virtual audio sink & film audio ----

def test_create_audio_sink_requires_pactl(monkeypatch):
    monkeypatch.setattr(lab.shutil, "which", lambda cmd: None if cmd == "pactl" else "/usr/bin/" + cmd)
    with pytest.raises(McfaError, match="pactl is not installed"):
        lab.create_audio_sink("mcfa_test")


def test_create_audio_sink_requires_running_daemon(monkeypatch):
    monkeypatch.setattr(lab.shutil, "which", lambda cmd: "/usr/bin/" + cmd)
    monkeypatch.setattr(lab, "audio_available", lambda: False)
    with pytest.raises(McfaError, match="no PulseAudio or PipeWire"):
        lab.create_audio_sink("mcfa_test")


def test_audio_sink_lifecycle_verifies_ownership(monkeypatch):
    calls = []
    monkeypatch.setattr(lab.shutil, "which", lambda cmd: "/usr/bin/" + cmd)
    monkeypatch.setattr(lab, "audio_available", lambda: True)

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[:3] == ["pactl", "load-module", "module-null-sink"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="42\n", stderr="")
        if cmd == ["pactl", "list", "short", "modules"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="42\tmodule-null-sink\tsink_name=mcfa_test_sink\n", stderr="")
        if cmd == ["pactl", "unload-module", "42"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        raise AssertionError(cmd)

    monkeypatch.setattr(lab.subprocess, "run", fake_run)
    with lab.audio_sink("mcfa_test_sink") as sink:
        assert sink == {"name": "mcfa_test_sink", "module": 42}
    assert ["pactl", "unload-module", "42"] in calls

    # A reused module id belonging to a different sink must never be unloaded.
    calls.clear()
    assert not lab.remove_audio_sink({"name": "other_sink", "module": 42})
    assert all(c[:2] != ["pactl", "unload-module"] for c in calls)


def test_parse_and_move_only_matching_client_sink_input(monkeypatch):
    sample = (
        "Sink Input #40\n"
        "\tProperties:\n"
        '\t\tnode.name = "echo-cancel-playback"\n'
        "\n"
        "Sink Input #248\n"
        "\tProperties:\n"
        '\t\tapplication.process.id = "103979"\n'
        '\t\ttarget.object = "echo-cancel-sink"\n'
        "\n"
        "Sink Input #300\n"
        "\tProperties:\n"
        '\t\tapplication.process.id = "999999"\n'
    )
    assert lab.parse_sink_inputs(sample, 103979) == [248]
    assert lab.parse_sink_inputs(sample, 111111) == []

    calls = []
    monkeypatch.setattr(lab.shutil, "which", lambda cmd: "/usr/bin/" + cmd)

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd == ["pactl", "list", "sink-inputs"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=sample, stderr="")
        if cmd == ["pactl", "move-sink-input", "248", "mcfa_lab_1"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        raise AssertionError(cmd)

    monkeypatch.setattr(lab.subprocess, "run", fake_run)
    assert lab.move_client_audio(103979, "mcfa_lab_1") == 1
    assert ["pactl", "move-sink-input", "248", "mcfa_lab_1"] in calls


def test_atempo_filter():
    assert film_mod.atempo_filter(1.0) == "atempo=1"
    assert film_mod.atempo_filter(2.0) == "atempo=2"
    assert film_mod.atempo_filter(4.0) == "atempo=2,atempo=2"
    assert film_mod.atempo_filter(0.25) == "atempo=0.5,atempo=0.5"
    with pytest.raises(McfaError, match="slow must be positive"):
        film_mod.atempo_filter(0)


def test_build_ffmpeg_command_audio_and_slow(tmp_path):
    out = tmp_path / "out.mp4"
    video_only = film_mod.build_ffmpeg_command(out, 5, slow=2.0, size=(640, 480), display=":99")
    assert "pulse" not in video_only and "-af" not in video_only and "-c:a" not in video_only
    with_audio = film_mod.build_ffmpeg_command(
        out, 5, slow=2.0, size=(640, 480), display=":99", audio_source="mcfa_lab_1.monitor",
    )
    assert "pulse" in with_audio and "mcfa_lab_1.monitor" in with_audio
    assert "-af" in with_audio and "atempo=2" in with_audio
    assert "-c:a" in with_audio and "aac" in with_audio and "-shortest" in with_audio


def test_resolve_audio_source_modes(monkeypatch):
    monkeypatch.setattr(lab, "has_ffmpeg_pulse", lambda: True)
    monkeypatch.setattr(lab, "audio_available", lambda: True)
    monkeypatch.setattr(lab, "current_audio_sink", lambda: None)
    assert film_mod._resolve_audio_source(False) is None
    assert film_mod._resolve_audio_source("auto") is None
    with pytest.raises(McfaError, match="virtual audio sink"):
        film_mod._resolve_audio_source(True)

    monkeypatch.setattr(lab, "current_audio_sink", lambda: {"name": "mcfa_lab_99", "module": 7})
    assert film_mod._resolve_audio_source("auto") == "mcfa_lab_99.monitor"
    assert film_mod._resolve_audio_source(True) == "mcfa_lab_99.monitor"

    monkeypatch.setattr(lab, "has_ffmpeg_pulse", lambda: False)
    assert film_mod._resolve_audio_source("auto") is None
    with pytest.raises(McfaError, match="PulseAudio input"):
        film_mod._resolve_audio_source(True)


# ---- trial helpers ----

def test_trial_reporter(capsys):
    t = trial.Trial("demo")
    t.section("basics")
    assert t.check("passes", True, "detail") is True
    assert t.check("fails", False, "bad") is False
    assert (t.passed_count, t.failed_count, t.ok) == (1, 1, False)
    assert t.finish() == 1
    out = capsys.readouterr().out
    assert "-- basics" in out and "ok   passes: detail" in out and "FAIL fails: bad" in out
    assert "FAILED (1/2)" in out

    ok_trial = trial.Trial("ok")
    ok_trial.check("good", True)
    assert ok_trial.ok and ok_trial.finish() == 0


def test_trial_dimension_scoped_counts(monkeypatch):
    sent = []
    answers = {
        "overworld": "Test passed. Count: 3",
        "the_nether": "Test failed",
        "the_end": "Test passed",
    }

    def fake_cmd(*commands):
        sent.extend(commands)
        for dim, ans in answers.items():
            if f"minecraft:{dim}" in commands[0]:
                return [ans]
        return [""]

    monkeypatch.setattr(trial, "cmd", fake_cmd)
    assert trial.count_all_dimensions("zoo:wolf") == {"overworld": 3, "the_nether": 0, "the_end": 1}
    assert all("distance=..30000000" in c and "execute in minecraft:" in c for c in sent)


def test_trial_tp_and_block_center(monkeypatch):
    sent = []
    monkeypatch.setattr(trial, "cmd", lambda *commands: sent.extend(commands) or [""])
    trial.tp("Viewer", 1, -60, 2, 90, 10)
    trial.tp("Viewer", 1, -60, 2, block_center=True)
    assert sent[0] == "tp Viewer 1.0000 -60.0000 2.0000 90.00 10.00"
    assert sent[1] == "tp Viewer 1.5000 -60.0000 2.5000"


def test_trial_click_and_hold_wait_one_tick(monkeypatch):
    events = []
    tick = {"n": 10}

    def fake_view():
        return {"tick": tick["n"]}

    def fake_click(button):
        events.append(("click", button))
        tick["n"] += 1

    def fake_hold(key, seconds):
        events.append(("hold", key, seconds))
        tick["n"] += 1

    def fake_wait(test, what, seconds=15):
        if not test(fake_view()):
            tick["n"] += 1
        view = fake_view()
        assert test(view), f"expected {what} to pass at {view}"
        events.append(("waited", what))
        return view

    monkeypatch.setattr(lab, "client_view", fake_view)
    monkeypatch.setattr(lab, "click", fake_click)
    monkeypatch.setattr(lab, "hold", fake_hold)
    monkeypatch.setattr(lab, "wait_for_view", fake_wait)

    trial.click(3)
    trial.hold("w", 0.2)
    assert events == [("click", 3), ("waited", "click tick +1"), ("hold", "w", 0.2), ("waited", "1 client tick(s)")]


def test_trial_data_helpers(monkeypatch):
    responses = {
        "data get entity @e[tag=t,limit=1] Health": "Wolf has the following entity data: 185.5f",
        "data get entity @e[tag=t,limit=1] Pos": "Wolf has the following entity data: [1.5d, -60.0d, -2.25d]",
        "mcfa list": "zoo:wolf: idle, walk, bite\nprobe:probe: turn",
        "execute if block 0 -60 0 minecraft:air": "Test passed",
    }
    monkeypatch.setattr(trial, "cmd", lambda *commands: [responses[c] for c in commands])
    assert trial.number("@e[tag=t,limit=1]", "Health") == 185.5
    assert trial.place("@e[tag=t,limit=1]") == [1.5, -60.0, -2.25]
    assert trial.clip_index("zoo:wolf", "bite") == 2
    assert trial.passed("execute if block 0 -60 0 minecraft:air") is True


def test_trial_look_and_until(monkeypatch):
    sent = []
    monkeypatch.setattr(trial, "cmd", lambda *commands: sent.extend(commands) or [""])
    monkeypatch.setattr(lab, "client_view", lambda: {"tick": 5, "player": {"x": 1.0, "y": -59.0, "z": 0.0}})
    monkeypatch.setattr(lab, "wait_for_view", lambda test, what, seconds=15: {"tick": 14, "player": {"x": 1.0}})
    view = trial.look(1.0, -56.0, 0.0, (4.0, -56.0, 0.0))
    assert view["tick"] == 14
    assert any("minecraft:barrier" in c for c in sent)
    assert any(c.startswith("tp Viewer 1.0000") for c in sent)

    calls = {"n": 0}

    def eventually():
        calls["n"] += 1
        return "ready" if calls["n"] >= 2 else None

    assert trial.until(eventually, 1.0, step=0.01) == "ready"
    assert trial.until(lambda: False, 0.05, step=0.01) is None


# ---- bench ----

def test_parse_tick_query():
    sample = (
        "The game is running normally "
        "Target tick rate: 20.0 per second. "
        "Average time per tick: 2.35ms (Target: 50.0ms) "
        "Percentiles: P50: 2.1ms P95: 4.0ms P99: 6.2ms. Sample: 100"
    )
    parsed = bench.parse_tick_query(sample)
    assert parsed == {"avg_ms": 2.35, "p50_ms": 2.1, "p95_ms": 4.0, "p99_ms": 6.2, "sample": 100}
    assert math.isnan(bench.parse_tick_query("unexpected")["avg_ms"])


def test_measuring_covers_the_whole_time(monkeypatch):
    """The server only remembers 100 ticks, so one question at the end would miss everything before it."""
    answers = iter(f"Average time per tick: {ms}ms P50: 1.0ms P95: {ms + 1}ms P99: 9.0ms. Sample: 100" for ms in (2.0, 8.0, 2.0))
    waited = []
    monkeypatch.setattr(lab, "command", lambda *c: [next(answers)])
    monkeypatch.setattr(bench.time, "sleep", waited.append)
    r = bench.measure_mspt(15)
    assert r["avg_ms"] == 4.0 and r["p95_ms"] == 9.0 and r["sample"] == 300 and waited == [5.0, 5.0, 5.0]


def test_trial_reads_small_numbers(monkeypatch):
    monkeypatch.setattr(lab, "command", lambda *c: ["Viewer has the following entity data: 1.2E-5d"])
    assert trial.number("@s", "x") == 1.2e-5
    monkeypatch.setattr(lab, "command", lambda *c: ["Viewer has the following entity data: [1.2E-5d, -60.0d, 3.5d]"])
    assert trial.place("@s") == [1.2e-5, -60.0, 3.5]


def test_trial_takes_its_barriers_away(monkeypatch):
    sent = []
    monkeypatch.setattr(lab, "command", lambda *c: sent.extend(c) or [""] * len(c))
    monkeypatch.setattr(lab, "client_view", lambda: {"tick": 1, "player": {"x": 0}})
    monkeypatch.setattr(lab, "wait_for_view", lambda test, what, seconds=15: {})
    trial.look(0.5, -50, 0.5, (3, -50, 0))
    placed = next(c for c in sent if c.startswith("setblock"))
    sent.clear()
    trial.look(0.5, lab.GROUND + 1.62, 0.5, (3, -50, 0))
    x, y, z = placed.split()[1:4]
    assert sent[0] == f"fill {x} {y} {z} {x} {y} {z} minecraft:air replace minecraft:barrier"
    assert not any(c.startswith("setblock") for c in sent)


def test_spawn_grid_centers_and_offsets():
    pts = bench.spawn_grid(4, spread=6.0, y=-60, z_offset=6.0)
    assert len(pts) == 4
    assert pts == [(-2.5, -60.0, 3.5), (3.5, -60.0, 3.5), (-2.5, -60.0, 9.5), (3.5, -60.0, 9.5)]
    assert bench.spawn_grid(0) == []


def test_bench_entities_cleans_up_and_writes_json(tmp_path, monkeypatch):
    sent = []
    samples = iter([{"avg_ms": 1.2, "p95_ms": 2.0}, {"avg_ms": 3.7, "p95_ms": 5.0}])
    monkeypatch.setattr(lab, "alive", lambda name: False)
    alive = [2]
    monkeypatch.setattr(lab, "command", lambda *commands: sent.extend(commands) or [
        f"Test passed. Count: {alive[0]}" if c.startswith("execute if") and alive[0] else "Test failed" if c.startswith("execute if") else "" for c in commands])
    monkeypatch.setattr(bench, "measure_mspt", lambda seconds: next(samples))
    monkeypatch.setattr(bench.time, "sleep", lambda s: None)

    out = tmp_path / "bench.json"
    result = bench.bench_entities("zoo:wolf", count=2, seconds=1, fly=1, budget_ms=10.0, out=out)
    assert result["before_ms"] == 1.2 and result["after_ms"] == 3.7
    assert result["delta_ms"] == 2.5 and result["per_entity_ms"] == 1.25
    assert result["within_budget"] is True and result["fly"] == 1
    assert any(c.startswith("summon zoo:wolf") for c in sent)
    assert "mcfa fly @e[tag=mcfa_bench,limit=1] up" in sent
    assert sent[-1] == "kill @e[tag=mcfa_bench]"
    assert any("tp @e[tag=mcfa_bench" in c and "0 -200 0" in c for c in sent)
    assert json.loads(out.read_text())["after_ms"] == 3.7

    # A creature that never came into the world is not "within budget"
    alive[0], samples = 0, iter([{"avg_ms": 1.2}, {"avg_ms": 1.2}])
    with pytest.raises(McfaError, match="only 0 of 2 zoo:typo"):
        bench.bench_entities("zoo:typo", count=2, seconds=1)
    assert sent[-1] == "kill @e[tag=mcfa_bench]"

    # Invalid arguments raise McfaError clearly.
    with pytest.raises(McfaError, match="count cannot be negative"):
        bench.bench_entities("zoo:wolf", count=-1)
    with pytest.raises(McfaError, match="seconds must be positive"):
        bench.bench_entities("zoo:wolf", seconds=0)


# ---- optional bedrock-on-linux client ----

def test_bedrock_missing_binary_and_profile_validation(monkeypatch):
    from mcforall.lab import bedrock

    monkeypatch.setattr(bedrock.shutil, "which", lambda cmd: None)
    assert bedrock.available() is False
    with pytest.raises(McfaError, match="not installed"):
        bedrock.binary()

    assert bedrock.validate_profile("mcfa-lab") == "mcfa-lab"
    for bad in ("", "default", "Default", "bad profile!"):
        with pytest.raises(McfaError):
            bedrock.validate_profile(bad)


def test_bedrock_parse_instances_and_server_uri():
    from mcforall.lab import bedrock

    assert bedrock.parse_instances("No Minecraft instance is running.\n") == []
    sample = (
        "ID        PROFILE   GAME                    WINDOW  UP   PID\n"
        "abc12345  mcfa-lab  Minecraft 1.26.70.3     hidden  12s  9999\n"
        "def67890  Default   Minecraft 1.26.70.3     visible  5m   8888\n"
    )
    rows = bedrock.parse_instances(sample)
    assert len(rows) == 2 and rows[0]["id"] == "abc12345" and rows[0]["profile"] == "mcfa-lab" and rows[0]["window"] == "hidden"
    assert bedrock.add_server_uri() == "minecraft://?addExternalServer=MCForAll%20Lab|127.0.0.1:19142"


def test_bedrock_mutual_exclusion_and_safe_stop(monkeypatch):
    from mcforall.lab import bedrock

    monkeypatch.setattr(bedrock.shutil, "which", lambda cmd: "/usr/bin/" + cmd)
    monkeypatch.setattr(lab, "alive", lambda name: 1234 if name == lab.CLIENT else None)
    with pytest.raises(McfaError, match="Java lab client is running"):
        bedrock.start("mcfa-lab")

    # Java client must also refuse to start when Bedrock is running.
    monkeypatch.setattr(lab, "alive", lambda name: 5678 if name == lab.BEDROCK else None)
    with pytest.raises(McfaError, match="Bedrock lab client is running"):
        lab.start_client([])

    # Stop closes ONLY the matching recorded id + profile, never another profile's instance.
    closed = []
    lab._save({lab.BEDROCK: {"profile": "mcfa-lab", "instance_id": "abc12345"}})
    monkeypatch.setattr(lab, "alive", lambda name: None)
    monkeypatch.setattr(bedrock, "list_instances", lambda: [
        {"id": "def67890", "profile": "Default", "game": "MC", "window": "visible", "up": "5m", "pid": "8888"},
        {"id": "abc12345", "profile": "mcfa-lab", "game": "MC", "window": "hidden", "up": "1m", "pid": "9999"},
    ])
    monkeypatch.setattr(bedrock, "_run", lambda *args, **kwargs: (closed.append(args), subprocess.CompletedProcess(args, 0, "", ""))[1])
    res = bedrock.stop()
    assert res == {"closed": ["abc12345"], "stopped": True}
    assert closed == [("instances", "close", "abc12345")]
    assert lab.BEDROCK not in lab._state()


def test_bedrock_start_fails_immediately_when_process_exits(tmp_path, monkeypatch):
    from mcforall.lab import bedrock

    class DeadProc:
        returncode = 1

        def poll(self):
            return 1

    monkeypatch.setattr(bedrock.shutil, "which", lambda cmd: "/usr/bin/" + cmd)
    monkeypatch.setattr(lab, "alive", lambda name: None)
    monkeypatch.setattr(lab, "_room_for", lambda what: None)
    monkeypatch.setattr(lab, "_end", lambda name, patience: None)
    monkeypatch.setattr(lab, "home", lambda: tmp_path)
    monkeypatch.setattr(bedrock, "ensure_profile", lambda name: False)
    monkeypatch.setattr(bedrock, "find_instance", lambda name: None)

    def fake_spawn(name, args, cwd, log_path):
        log_path.write_text("error  No game — choose a Minecraft version first.\n")
        return DeadProc()

    monkeypatch.setattr(lab, "_spawn", fake_spawn)
    with pytest.raises(McfaError, match=r"(?s)exited early \(code 1\).*No game"):
        bedrock.start("mcfa-lab", timeout=30.0)


def test_console_commands_wait_for_each_other(monkeypatch):
    """Minecraft shares one answer between all console connections."""
    import threading
    import time

    from mcforall.lab import rcon
    busy, clash = [], []

    def slow(port, password, *commands, timeout):
        clash.extend(busy)
        busy.append(commands)
        time.sleep(0.02)
        busy.remove(commands)
        return list(commands)
    monkeypatch.setattr(rcon, "_rcon", slow)
    threads = [threading.Thread(target=rcon.rcon, args=(1, "", f"say {i}")) for i in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not clash


def test_the_bot_knows_what_should_arrive(make):
    from mcforall import paths
    from mcforall.lab import bot
    m = make("from mcforall import fx\nm = Model('m')\nm.bone('a').box((8, 8, 8), STONE, center=(0, 4, 0))\nm.clip('idle', 1, loop=True)\n"
             "mod.entity('cat', m, width=0.5, height=0.5)\nmod.scenery('post', m)\nmod.effect('puff', fx.phase('smoke'))\nmod.fog('haze', mist=fx.mist())\n")
    s = bot.spec([m], [paths.TOOL_ROOT / "a.mcpack"])
    assert [(e["id"], e["width"], e["clip"]) for e in s["entities"]] == [("made:cat", 0.5, "idle"), ("made:post", 0, "idle")]
    assert s["effects"] == ["made:puff"] and s["fogs"] == ["made:haze"] and Path(s["packs"][0]).is_absolute()


def test_install_warns_about_another_runtime(tmp_path):
    import zipfile

    from mcforall.lab import showcase

    def jar(name, runtime):
        with zipfile.ZipFile(tmp_path / name, "w") as z:
            z.writestr("META-INF/jars/mcforall-0.1.0.jar" if runtime else "other.txt", runtime or "x")
        return tmp_path / name
    folder = tmp_path / "mods"
    folder.mkdir()
    new = jar("new.jar", "runtime 2")
    for name, runtime in (("same.jar", "runtime 2"), ("old.jar", "runtime 1"), ("vanilla.jar", None)):
        jar(name, runtime).rename(folder / name)
    assert showcase.install([new], folder) == (["new.jar"], ["old.jar"]) and (folder / "new.jar").is_file()


def test_lab_test_needs_the_mod_in_the_lab(probe_root, capsys):
    from mcforall.cli import main
    assert main(["lab", "test", "--project", str(probe_root)]) == 1
    assert "mcfa lab start" in capsys.readouterr().err


def test_the_client_is_silent_unless_asked():
    import inspect
    assert inspect.signature(lab.start_client).parameters["audio"].default is False


def test_tells_why_the_server_refuses(monkeypatch):
    monkeypatch.setattr(lab, "_log", lambda name: "[14:57:37] [Server thread/INFO]: Disconnecting Viewer (/127.0.0.1:49624): You are not white-listed on this server!\n")
    assert lab._refusals() == ["You are not white-listed on this server!"]


def test_no_library_twice(monkeypatch, tmp_path):
    """The loader brings a newer ASM than the game, and refuses to start when it finds both."""
    from mcforall import download
    lib = {"name": "org.ow2.asm:asm:9.6", "downloads": {"artifact": {"url": "", "path": "asm-9.6.jar", "sha1": ""}}}
    monkeypatch.setattr(download, "_about", lambda mc: {"libraries": [lib], "assetIndex": {"url": "", "id": "1", "sha1": ""}})
    monkeypatch.setattr(download, "_json", lambda url, *_: {"libraries": [{"name": "org.ow2.asm:asm:9.9", "url": ""}], "mainClass": "x"} if "profile" in url else {"objects": {}})
    monkeypatch.setattr(download, "fetch", lambda *_: None)
    monkeypatch.setattr(download, "client_jar", lambda: tmp_path / "client.jar")
    assert [p.rsplit("/", 1)[-1] for p in download.client()["classpath"]] == ["asm-9.9.jar", "client.jar"]


def test_bot_sees_what_geyser_refused():
    from mcforall.lab import bot
    assert bot.missing(["[17:29:52] [Server thread/WARN]: [MCForAll] Geyser camera flash failed; Bedrock players go without it (x)", "[17:29:52] [Server thread/INFO]: fine"]) \
        == ["Geyser camera flash failed; Bedrock players go without it (x)"]


def test_bot_expects_only_flashes_that_reach_it():
    from mcforall import fx
    from mcforall.lab import bot
    assert bot._sees(fx.Flash("#ffffff", strength=0.6, radius=48))
    assert not bot._sees(fx.Flash("#ffffff", strength=0.35, radius=16)) and not bot._sees(fx.Flash("#ffffff", strength=1, radius=8))


def test_the_loader_takes_the_cloud_that_fits(monkeypatch):
    monkeypatch.setitem(paths.VERSIONS, "geyser_with", ["8NaOQVJH"])
    assert set(lab._geyser_fits()["overrides"]) == {"geyser-fabric", "cloud"}
    monkeypatch.setitem(paths.VERSIONS, "geyser_with", ["org.incendo:cloud-fabric:2.0.0-beta.16@a3"])
    assert set(lab._geyser_fits()["overrides"]) == {"geyser-fabric"}


def test_options_say_their_version(tmp_path):
    import zipfile
    with zipfile.ZipFile(tmp_path / "client.jar", "w") as z:
        z.writestr("version.json", '{"world_version": 5141}')
    text = lab._options(tmp_path / "client.jar")
    assert text.startswith("version:5141\n") and 'preferredGraphicsBackend:"opengl"' in text


@pytest.mark.parametrize("line, wrong", [
    ("\tat java.base/java.util.concurrent.CompletableFuture.wrapInCompletionException(CompletableFuture.java:323)", False),
    ("java.util.concurrent.CompletionException: MinecraftClientHttpException[type=HTTP_ERROR, status=401, response=null]", False),
    ("java.lang.IllegalStateException: no", True),
    ("\tat knot//mcforall.runtime.CarriedMob.tick(CarriedMob.java:377)", True),
    ("[16:10:29] [Render thread/ERROR]: Something broke", True),
])
def test_knows_errors_in_a_log(line, wrong):
    assert bool(lab.ERRORS.search(line) and not lab.OFFLINE.search(line)) is wrong


def test_mounting_waits_for_every_landing(monkeypatch):
    """It takes off after the first look, and must be on the ground again before the next click."""
    from mcforall.lab import stress
    flying, clicked_in_air, clicks = [0], [], []
    monkeypatch.setattr(stress, "_face", lambda kind: None)
    monkeypatch.setattr(stress, "is_gravity_restored", lambda tag: (True, ""))
    monkeypatch.setattr(stress, "is_riding", lambda kind, view: len(clicks) > 1)
    monkeypatch.setattr(stress.lab, "client_view", lambda: {"player": {}})
    monkeypatch.setattr(stress.trial, "number", lambda me, what: flying[0])
    monkeypatch.setattr(stress.trial, "cmd", lambda *c: flying.__setitem__(0, 0) if "down" in c[0] else None)
    monkeypatch.setattr(stress.trial, "wait_ticks", lambda n: None)
    monkeypatch.setattr(stress.trial, "wait_for_view", lambda *a: None)
    monkeypatch.setattr(stress.trial, "until", lambda f, *a: f())

    def click(button):
        clicked_in_air.append(flying[0])
        clicks.append(button)
        flying[0] = 1
    monkeypatch.setattr(stress.trial, "click", click)
    assert stress.mount("a:b", None)
    assert clicked_in_air == [0, 0]
