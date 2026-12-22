"""Tries `mcfa link` in the real game: `.venv/bin/python tests/host.py [--minecraft 1.21.1]`.

It writes an ordinary Fabric mod with the Java of docs/integrate.md, links the project of that page into it, builds it with Gradle, and plays with only that one jar: once with
the mod in the client, and once with a client that has nothing. It starts the lab by itself and always stops it.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

from mcforall import paths
from mcforall.cli import main as mcfa
from mcforall.lab import lab, trial

FX, HOST = paths.cache_dir() / "host" / "event_fx", paths.cache_dir() / "host" / "event_mod"
SETTINGS = """pluginManagement { repositories { maven { url = 'https://maven.fabricmc.net/' }; mavenCentral(); gradlePluginPortal() } }
rootProject.name = 'event'
"""


def write(version: str) -> Path:
    """The project and the other mod, linked and built; returns the jar."""
    page = (paths.TOOL_ROOT / "docs" / "integrate.md").read_text()
    code, java = (re.search(rf"```{kind}\n(.*?)```", page, re.S)[1] for kind in ("python", "java"))
    v, named = paths.VERSIONS, not version.startswith("1.")
    shutil.rmtree(FX.parent, ignore_errors=True)
    files = {
        FX / "mcfa.toml": '[project]\nid = "event_fx"\nname = "Event effects"\nversion = "0.1.0"\ndetail = "standard"\n', FX / "content" / "main.py": code,
        HOST / "settings.gradle": SETTINGS, HOST / "gradle.properties": f"org.gradle.jvmargs=-Xmx1500M\nminecraft_version={version}\n",
        HOST / "build.gradle": f"""plugins {{ id 'net.fabricmc.fabric-loom{'' if named else '-remap'}' version '{v['loom']}' }}
version = '1.0.0'
dependencies {{
	minecraft "com.mojang:minecraft:$minecraft_version"
	{'' if named else 'mappings loom.officialMojangMappings()'}
	{'implementation' if named else 'modImplementation'} 'net.fabricmc:fabric-loader:{v['fabric_loader']}'
	{'implementation' if named else 'modImplementation'} 'net.fabricmc.fabric-api:fabric-api:{v['fabric_api']}'
}}
tasks.withType(JavaCompile).configureEach {{ options.release = {v['java']} }}
""",
        HOST / "src/main/java/event/EventMod.java": java,
        HOST / "src/main/resources/fabric.mod.json": json.dumps({"schemaVersion": 1, "id": "event", "version": "1.0.0", "name": "Event", "environment": "*",
                                                                 "entrypoints": {"main": ["event.EventMod"]}, "depends": {"fabric-api": "*"}})}
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    if mcfa(["link", str(HOST), "--project", str(FX)]):
        raise SystemExit("FAIL link")
    began = time.monotonic()
    done = subprocess.run([paths.RUNTIME / "gradlew", "--no-daemon", "-p", HOST, "build"], cwd=paths.RUNTIME, capture_output=True, text=True)
    print(f"{'FAIL' if done.returncode else 'ok  '} Gradle builds the other mod ({time.monotonic() - began:.0f}s)", flush=True)
    if done.returncode:
        raise SystemExit((done.stdout + done.stderr)[-3000:])
    return HOST / "build" / "libs" / "event-1.0.0.jar"


def with_the_mod(t: trial.Trial) -> None:
    t.section("a player with the mod")
    trial.clear()
    lab.place_viewer(0.5, lab.GROUND, 0.5, 0, 20)
    before = lab.client_view()["effects_started"]
    _kill()
    seen = trial.until(lambda: lab.client_view()["effects_started"] >= before + 2, 8)
    t.check("a kill shows the effect, and a streak on who did it", seen, lab.client_view()["effects_started"] - before)
    _photo("kill")
    going = trial.until(lambda: lab.client_view()["effects"] == 0, 10)
    t.check("the streak ends by itself", going)
    lab.command(f"mcfa place event_fx:crate 2.5 {lab.GROUND} 4.5")
    lab.command("mcfa play @e[type=event_fx:crate] open")
    loot = trial.until(lambda: trial.count_entities("minecraft:item") >= 2, 6)
    t.check("the Java of the other mod hears the mark, and gives its loot", loot, trial.count_entities("minecraft:item"))
    _photo("crate")
    t.check("no errors in the logs", not (wrong := [*lab.log("server", errors=True), *lab.log("client", errors=True)]), wrong[:3] or "")


def _kill() -> None:
    lab.command(f"summon pig 0.5 {lab.GROUND} 5.5 {{NoAI:1b}}", "damage @e[type=pig,limit=1] 100 minecraft:player_attack by @p")


def _photo(name: str) -> None:
    Image.fromarray(lab.frame()).save(FX.parent / f"{name}.png")


def without_it(t: trial.Trial) -> None:
    """A client with nothing cannot tell what it sees, so this looks at its screen."""
    t.section("a player without the mod")
    joined = len(re.findall(r"joined the game", "\n".join(lab.log("server"))))

    def tell() -> None:                                # the lab waits for a report that only our mod writes
        if trial.until(lambda: len(re.findall(r"joined the game", "\n".join(lab.log("server")))) > joined, 200, 0.5):
            lab.report().write_text("{}")
    threading.Thread(target=tell, daemon=True).start()
    lab.start_client([], shipped=True)                 # not even Fabric API
    lab.command("time set noon", "gamemode creative @p", "kill @e[type=!player]", f"tp @p 0.5 {lab.GROUND} 0.5 0 20")
    time.sleep(8)
    lab.command(f"mcfa place event_fx:crate 3.5 {lab.GROUND} 5.5")
    time.sleep(1)
    before = np.asarray(lab.frame(), int)
    lab.command(f"mcfa effect event_fx:kill 0.5 {lab.GROUND + 1.5} 5.5")                 # without a victim: that gives a cloud of its own
    frames, most = [], 0
    for _ in range(8):
        time.sleep(0.1)
        now = np.asarray(lab.frame(), int)
        frames.append(Image.fromarray(now.astype(np.uint8)).resize((480, 360)))
        yellow = (now[..., 0] - now[..., 2] > 50) & (now[..., 0] > 180)                   # as the stars of the example
        most = max(most, int((yellow & (np.abs(now - before).max(2) > 40))[40:400, 320:660].sum()))        # beside the messages of the game
    sheet = Image.new("RGB", (1920, 720))
    for k, f in enumerate(frames):
        sheet.paste(f, (k % 4 * 480, k // 4 * 360))
    sheet.save(FX.parent / "without.png")
    t.check("it joins, and sees particles of the game in the color of the effect", most > 100, f"{most} pixels")
    t.check("no errors on the server", not (wrong := lab.log("server", errors=True)), wrong[:3] or "")


def main(version: str, parts=("with", "without")) -> int:
    if lab.alive(lab.SERVER) or lab.alive(lab.CLIENT):
        print("error: the lab is in use\n  fix: `mcfa lab stop`, when nobody needs it any more")
        return 1
    paths.use(version)
    jar = write(version)
    trial.until(lambda: not lab._gradle_runs(), 30, 0.5)                    # it stops a moment after it is done
    paths.use(version)
    t = trial.Trial("host")
    try:
        lab.start_server([jar], fresh=True)
        if "with" in parts:
            lab.start_client([jar])
            with_the_mod(t)
            lab._end(lab.CLIENT, 15)
        if "without" in parts:
            without_it(t)
    finally:
        lab.stop()
    return t.finish()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--minecraft", default=paths.PINNED["default"], choices=list(paths.PINNED["minecraft"]), metavar="VERSION")
    p.add_argument("--only", choices=["with", "without"], help="with or without the mod in the client")
    a = p.parse_args()
    sys.exit(main(a.minecraft, [a.only] if a.only else ("with", "without")))
