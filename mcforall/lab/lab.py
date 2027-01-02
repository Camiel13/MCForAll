"""The test lab: a test world on its own server with Geyser, and a game client on a hidden display.

It uses its own ports, display, game folder and offline player, and only ever stops processes it started itself.
"""
import contextlib
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import threading
import time
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path

from .. import download, paths
from ..errors import McfaError
from . import live, screen
from .rcon import rcon

def _which() -> int:
    """More labs can run next to each other on one computer, each with its own number in MCFA_LAB."""
    n = os.environ.get("MCFA_LAB") or "1"
    if n not in "123456789":
        raise McfaError("MCFA_LAB", f"{n!r} is not possible", "use a number from 1 to 9; without it you get lab 1")
    return int(n)


LAB = _which()
JAVA_PORT, RCON_PORT, BEDROCK_PORT = (port + 10 * (LAB - 1) for port in (25610, 25611, 19142))
DISPLAY, VIEWER = f":{87 + LAB}", "Viewer"
SIZE = (960, 720)
FAR = 2.5                                              # seconds in which the client gets and draws the land at another place
WATCHED = 8                                            # seconds that the client keeps drawing at full speed after the last look
# The lab shares one computer with everything else: small heaps that shrink again, and few threads
JAVA = ["-Xmn48M", "-XX:+UseSerialGC", "-XX:+UseCompactObjectHeaders", "-XX:TieredStopAtLevel=1", "-XX:MinHeapFreeRatio=10", "-XX:MaxHeapFreeRatio=25",
        "-XX:SweeperThreshold=100",                    # or cleaning compiled code can stop the whole game for a third of a second while it warms up
        "-Xss512k", "-XX:MaxMetaspaceSize=320M", "--enable-native-access=ALL-UNNAMED", "--sun-misc-unsafe-memory-access=allow"]
NEWER = {"-XX:+UseCompactObjectHeaders": 25, "--sun-misc-unsafe-memory-access=allow": 23}   # the first Java that knows them
NEED = {"server": 900, "client": 1100, "bedrock": 1800}  # MB that must be free before a start
GROUND = -60                                           # feet height on the flat world
TICKS = 20
RATE = 1.0                                             # how many times as fast as usual the game runs, for who waits; with a guest time only goes on while somebody waits

DEEP = 64                                              # layers of stone below it, so that a cellar, a mine or a hole fits
FLAT = {"layers": [{"block": f"minecraft:{b}", "height": h} for b, h in (("bedrock", 1), ("stone", DEEP), ("dirt", 2), ("grass_block", 1))],
        "biome": "minecraft:plains"}
VOID = {"layers": [{"block": "minecraft:air", "height": 1}], "biome": "minecraft:plains"}
HIGH = 104                                             # the same in a world to give away, which begins where every world does: with grass above 40, or slimes come
FLAT_WORLD, HALL, PLAY = "flat", "hall", "play"        # endless grass for trials, nothing but a corridor with platforms to show things: hall.py, and one to give away: handout.py
WORLDS = {FLAT_WORLD: ("world", FLAT, "game.txt"), HALL: ("hall", VOID, "game-hall.txt"), PLAY: ("play", {**FLAT, "layers": [{**x, "height": HIGH} if x["block"] == "minecraft:stone" else x for x in FLAT["layers"]]}, "game-play.txt")}      # folder, ground, and the file that says for which game it is
PROPERTIES = {
    "server-ip": "127.0.0.1", "server-port": JAVA_PORT, "enable-rcon": "true", "rcon.port": RCON_PORT, "broadcast-rcon-to-ops": "false",
    "online-mode": "false", "white-list": "false", "enforce-whitelist": "false", "enforce-secure-profile": "false", "level-type": "minecraft\\:flat", "generate-structures": "false", "function-permission-level": 3,
    "gamemode": "creative", "difficulty": "normal", "spawn-protection": 0, "view-distance": 6, "simulation-distance": 5,
    "max-players": 8, "pause-when-empty-seconds": -1, "allow-flight": "false", "motd": "MCForAll lab",
    "max-tick-time": -1,                                                         # a server whose clock waits does not hang
    "sync-chunk-writes": "false", "network-compression-threshold": -1,           # everything is on one computer, and the world is only for now
}
# Gamerules had other names before 1.21.11
OLD_RULES = {"advance_time": "doDaylightCycle", "advance_weather": "doWeatherCycle", "spawn_mobs": "doMobSpawning", "mob_griefing": "mobGriefing",
             "immediate_respawn": "doImmediateRespawn", "respawn_radius": "spawnRadius"}
RULES = ["gamerule advance_time false", "gamerule advance_weather false", "gamerule spawn_mobs false", "time set noon", "weather clear"]
# Without "custom" the game sets everything back that belongs to its usual preset, such as how far it draws
OPTIONS = """graphicsPreset:"custom"
fov:0.0
fovEffectScale:0.0
entityShadows:false
gamma:0.5
guiScale:2
maxFps:30
renderDistance:6
simulationDistance:5
enableVsync:false
fullscreen:false
renderClouds:"false"
preferredGraphicsBackend:"opengl"
particles:0
mipmapLevels:0
menuBackgroundBlurriness:0
inactivityFpsLimit:"minimized"
pauseOnLostFocus:false
onboardAccessibility:false
skipMultiplayerWarning:true
joinedFirstServer:true
tutorialStep:none
narrator:0
bobView:false
chatVisibility:1
realmsNotifications:false
"""


def home() -> Path:
    return paths.cache_dir() / ("lab" if LAB == 1 else f"lab-{LAB}")


def _eula() -> Path:
    return paths.cache_dir() / "lab" / "eula-accepted"           # accepted once, for every lab of this computer


SERVER, CLIENT, BEDROCK = "server", "client", "bedrock"
LOGS = {SERVER: "server/out.log", CLIENT: "client/out.log", BEDROCK: "bedrock/out.log"}


# ---- processes ----

def _state() -> dict:
    f = home() / "state.json"
    return json.loads(f.read_text()) if f.is_file() else {}


def _save(state: dict) -> None:
    home().mkdir(parents=True, exist_ok=True)
    (home() / "state.json").write_text(json.dumps(state, indent=1))


def remember(options: dict) -> None:
    """How the lab was started, for `mcfa lab restart`."""
    home().mkdir(parents=True, exist_ok=True)
    (home() / "last.json").write_text(json.dumps(options, indent=1))


def remembered() -> "dict | None":
    f = home() / "last.json"
    return json.loads(f.read_text()) if f.is_file() else None


def _born(pid: int) -> str | None:
    """Start time of a process; together with the pid this is unique, so a reused pid is never ours."""
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return None if fields[0] == "Z" else fields[19]
    except OSError:
        return None


def alive(name: str) -> int | None:
    p = _state().get(name)
    return p["pid"] if p and _born(p["pid"]) == p["born"] else None


def hitch(seconds: float) -> None:
    """The viewer's computer halts for a moment, and then has everything that happened to catch up with."""
    if pid := alive(CLIENT):
        os.kill(pid, signal.SIGSTOP)
        try:
            time.sleep(seconds)
        finally:
            os.kill(pid, signal.SIGCONT)


def _spawn(name: str, command: list[str], cwd: Path, log: Path, env=None) -> subprocess.Popen:
    def first_to_go():  # when memory runs out, Linux stops the lab and nothing else
        Path("/proc/self/oom_score_adj").write_text("1000")
    with log.open("wb") as out:
        p = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                             start_new_session=True, preexec_fn=first_to_go)
    _save({**_state(), name: {"pid": p.pid, "born": _born(p.pid)}})
    return p


def _end(name: str, patience: float) -> None:
    pid = alive(name)
    for sig, wait in ((signal.SIGTERM, patience), (signal.SIGKILL, 10)):
        if not pid:
            break
        with contextlib.suppress(ProcessLookupError):      # it went just now
            os.kill(pid, sig)
        pid = None if _until(lambda: not alive(name), wait) else pid
    state = _state()
    state.pop(name, None)
    _save(state)
    if name == CLIENT:
        _cleanup_state_audio_sink()


# ---- virtual audio sink (PulseAudio / PipeWire) ----

def audio_available() -> bool:
    """Return True when ``pactl`` is installed and can reach a PulseAudio or PipeWire daemon."""
    if not shutil.which("pactl"):
        return False
    try:
        return subprocess.run(["pactl", "info"], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def has_ffmpeg_pulse() -> bool:
    """Return True when ``ffmpeg`` is installed and supports PulseAudio input capture."""
    if not shutil.which("ffmpeg"):
        return False
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-devices"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(re.search(r"^\s*D[E ]\s+pulse\b", out, re.M))


def create_audio_sink(name: str | None = None) -> dict:
    """Create a silent virtual null sink without changing the user's default audio device.

    Returns ``{"name": sink_name, "module": module_id}`` so the caller can pass ``PULSE_SINK``
    to the client process, record ``<sink_name>.monitor``, and unload only this module afterward.
    """
    if not shutil.which("pactl"):
        raise McfaError(
            "lab audio",
            "pactl is not installed, so a silent virtual audio sink cannot be created",
            "install pulseaudio-utils (or pipewire-pulse), or record with --no-audio",
        )
    if not audio_available():
        raise McfaError(
            "lab audio",
            "no PulseAudio or PipeWire audio server answered `pactl info`",
            "start PipeWire/PulseAudio in this session, or record with --no-audio",
        )
    sink_name = name or f"mcfa_lab_{os.getpid()}_{secrets.token_hex(3)}"
    proc = subprocess.run(
        [
            "pactl", "load-module", "module-null-sink",
            f"sink_name={sink_name}",
            f"sink_properties=device.description=MCForAll_{sink_name}",
        ],
        capture_output=True, text=True, timeout=10,
    )
    if proc.returncode != 0 or not proc.stdout.strip().isdigit():
        detail = (proc.stderr or proc.stdout).strip()
        raise McfaError(
            "lab audio",
            f"could not create virtual audio sink {sink_name!r}: {detail or 'unknown pactl error'}",
            "check `pactl info` or record with --no-audio",
        )
    return {"name": sink_name, "module": int(proc.stdout.strip())}


def remove_audio_sink(sink: dict | None) -> bool:
    """Unload a virtual audio sink only if its module id still matches its sink name."""
    if not sink or not shutil.which("pactl"):
        return False
    module_id = str(sink.get("module", ""))
    sink_name = sink.get("name", "")
    if not module_id.isdigit() or not sink_name:
        return False
    try:
        listed = subprocess.run(["pactl", "list", "short", "modules"], capture_output=True, text=True, timeout=5)
        if listed.returncode != 0:
            return False
        owned = any(
            line.split("\t", 2)[0] == module_id and f"sink_name={sink_name}" in line
            for line in listed.stdout.splitlines()
        )
        if not owned:
            return False
        unloaded = subprocess.run(["pactl", "unload-module", module_id], capture_output=True, timeout=5)
        return unloaded.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@contextmanager
def audio_sink(name: str | None = None):
    """Context manager that creates a silent virtual sink and always tears it down."""
    sink = create_audio_sink(name)
    try:
        yield sink
    finally:
        remove_audio_sink(sink)


def current_audio_sink() -> dict | None:
    """Return the active lab client's virtual audio sink metadata, or None."""
    return _state().get("audio_sink")


def parse_sink_inputs(output: str, pid: int) -> list[int]:
    """Return PulseAudio/PipeWire sink-input IDs owned by ``pid`` from ``pactl list sink-inputs``."""
    target = str(pid)
    current_id: int | None = None
    matched: list[int] = []
    for line in output.splitlines():
        header = re.match(r"^Sink Input #(\d+)\b", line)
        if header:
            current_id = int(header[1])
            continue
        if current_id is None:
            continue
        prop = re.search(r'application\.process\.id\s*=\s*"(\d+)"', line)
        if prop and prop[1] == target:
            matched.append(current_id)
            current_id = None
    return matched


def move_client_audio(pid: int, sink_name: str) -> int:
    """Move all PulseAudio/PipeWire sink inputs belonging strictly to ``pid`` onto ``sink_name``.

    WirePlumber's stream-restore database can override ``PULSE_SINK`` for ``java`` streams and
    route OpenAL back to the user's speakers. Explicitly moving only our client PID's sink input(s)
    isolates lab audio without changing the system default sink or touching any other app.
    """
    if not pid or not sink_name or not shutil.which("pactl"):
        return 0
    try:
        listed = subprocess.run(["pactl", "list", "sink-inputs"], capture_output=True, text=True, timeout=5)
        if listed.returncode != 0:
            return 0
        moved = 0
        for input_id in parse_sink_inputs(listed.stdout, pid):
            proc = subprocess.run(["pactl", "move-sink-input", str(input_id), sink_name], capture_output=True, timeout=5)
            if proc.returncode == 0:
                moved += 1
        return moved
    except (OSError, subprocess.SubprocessError):
        return 0


def _cleanup_state_audio_sink() -> None:
    state = _state()
    sink = state.pop("audio_sink", None)
    if sink is not None:
        remove_audio_sink(sink)
        _save(state)


def _until(test, seconds: float, step: float = 0.1, game: bool = False):
    """What test() gives as soon as that is something. game: it waits for the game, which goes on no further than that when there is a guest."""
    if game and guest():
        left, each = math.ceil(seconds * RATE * 20), max(1, round(step * RATE * 20))
        while not (result := test()):
            if left <= 0:
                return None
            run_ticks(min(each, left))
            left -= each
        return result
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = test()
        if result:
            return result
        time.sleep(step)
    return None


def free_memory() -> int:
    """MB that programs can still use."""
    return int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) // 1024


def _gradle_runs() -> bool:
    return any(b"GradleWrapperMain" in c or b"GradleDaemon" in c for c in map(_read, Path("/proc").glob("[0-9]*/cmdline")))


def _room_for(what: str) -> None:
    if not _until(lambda: not _gradle_runs(), 12, 0.5):  # what just finished needs some seconds to go
        raise McfaError(f"lab {what}", "Gradle is running, and both together can fill the memory", "wait until the build is done")
    if free_memory() < NEED[what]:
        raise McfaError(f"lab {what}", f"only {free_memory()} MB memory is free and it needs {NEED[what]} MB", "close other programs and try again")


def _read(p: Path) -> bytes:
    try:
        return p.read_bytes()
    except OSError:
        return b""


def _java() -> tuple[str, int]:
    home_dir = os.environ.get("JAVA_HOME")
    java = str(Path(home_dir) / "bin" / "java") if home_dir else shutil.which("java")
    try:
        version = int(re.search(r'version "(\d+)', subprocess.run([java, "-version"], capture_output=True, text=True).stderr)[1])
    except (OSError, TypeError):
        version = 0
    if version < paths.VERSIONS["java"]:
        raise McfaError("java", f"Java {paths.VERSIONS['java']} or newer is needed, found {version or 'none'}", "install it or set JAVA_HOME")
    return java, version


FEW_ARENAS = {"MALLOC_ARENA_MAX": "2"}                 # glibc otherwise keeps memory apart for every thread


def _flags(java: int) -> list[str]:
    """Options for this version of Java, for server and client. MCFA_LAB_JAVA replaces them, to try others."""
    own = os.environ.get("MCFA_LAB_JAVA")
    return [f for f in JAVA if java >= NEWER.get(f, 0)] if own is None else own.split()


def _tidy(name: str) -> None:
    """Starting leaves a lot of rubbish. Give that memory back, when Java brought the program for it."""
    jcmd = Path(_java()[0]).resolve().with_name("jcmd")
    if jcmd.is_file():
        subprocess.run([str(jcmd), str(alive(name)), "GC.run"], capture_output=True, timeout=30)


def _log(name: str) -> str:
    return _read(home() / LOGS[name]).decode(errors="replace")


def _failed(name: str, why: str) -> McfaError:
    return McfaError(f"lab {name}", why + "\n" + "\n".join(_log(name).splitlines()[-15:]), f"read the whole log with `mcfa lab log {name}`")


# ---- start and stop ----

def accept_eula() -> None:
    _eula().parent.mkdir(parents=True, exist_ok=True)
    _eula().write_text("https://aka.ms/MinecraftEULA\n")


def _geyser_config(phone_host: str | None, raknet: bool) -> dict:
    """Only what differs from Geyser's defaults. No contact with outside services to find a public address."""
    bedrock = {"port": BEDROCK_PORT, "signaling": {"stun-discovery": False, "advertise-addresses": [phone_host] if phone_host else []}}
    if raknet:
        bedrock |= {"transport": "both", "webrtc-port": BEDROCK_PORT + 1}
    return {"bedrock": bedrock, "java": {"auth-type": "offline"}, "motd": {"primary-motd": "MCForAll lab", "secondary-motd": "test world"},
            "enable-metrics": False, "notify-on-new-bedrock-update": False,
            "advanced": {"bedrock": {"validate-bedrock-login": not raknet}}, "config-version": 8}


def _ready(log: str, bedrock: bool) -> bool:
    """It says that it is done a moment before it listens to commands."""
    return "RCON running on" in log and ("Run /geyser help" if bedrock else 'For help, type "help"') in log


def start_server(jars: list[Path], fresh: bool = False, phone_host: str | None = None, raknet: bool = False, bedrock: bool = False,
                 shipped: bool = False, world: str = FLAT_WORLD, land: str = "flat", seed: str = "", mode: str = "creative", prepare=None, idle: int = 0) -> float:
    """Start the server with these server jars; returns the seconds it took.

    bedrock: with Geyser, which takes more memory. phone_host and raknet need it, so they switch it on.
    phone_host: the address a phone uses to reach this computer. raknet: also accept the older Bedrock connection,
    without a login check, for test programs. shipped: the jars hold every other mod they need, so nothing is added.
    world: "flat" or "hall". Each keeps what is in it while the other one runs; fresh begins this one again.
    For PLAY: land "flat" or "normal", its seed, how players begin, and what else to do with the folder of a new world.
    idle: seconds without a question after which it stops by itself, and sooner when this computer runs out of memory.
    """
    if alive(SERVER):
        raise McfaError("lab server", "it is already running", "run `mcfa lab stop` first")
    bedrock = bedrock or raknet or bool(phone_host)
    if shipped:
        bedrock = "geyser" in paths.VERSIONS
    elif bedrock and "geyser" not in paths.VERSIONS:
        raise McfaError("lab server", f"Bedrock players cannot join Minecraft {paths.VERSIONS['minecraft']} here", "see `mcfa versions`, or start without them")
    if not _eula().is_file():
        raise McfaError("lab server", "the Minecraft EULA is not accepted yet", "read https://aka.ms/MinecraftEULA and, if you agree, add --accept-eula once")
    for kind, port in ((socket.SOCK_STREAM, JAVA_PORT), (socket.SOCK_STREAM, RCON_PORT), *([(socket.SOCK_DGRAM, BEDROCK_PORT)] if bedrock else [])):
        with socket.socket(socket.AF_INET, kind) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("0.0.0.0", port))
            except OSError:
                raise McfaError("lab server", f"port {port} is in use by another program", "stop that program") from None
    (java, version), folder, game = _java(), home() / "server", paths.VERSIONS["game"]
    launcher = download.server_launcher()
    mods = [*jars] if shipped else [download.modrinth(paths.VERSIONS["fabric_api_modrinth"]), *jars]
    if bedrock and not shipped:
        mods.append(download.geyser())
    _room_for(SERVER)
    level, ground, about = WORLDS[world]
    marked = game if world == HALL else f"{game}, {DEEP} deep"
    if fresh or _read(folder / about).decode() != marked:     # a world does not go back to an older game
        shutil.rmtree(folder / level, ignore_errors=True)
    new_world = not (folder / level).is_dir()
    if new_world and prepare:
        prepare(folder / level)
    if new_world and world == FLAT_WORLD:              # not in one to give away: the game asks whoever opens it whether they know what they are doing
        _deeper(folder / level / "datapacks" / "deep", game)
    _mods(folder, mods)
    (folder / "eula.txt").write_text("eula=true\n")
    password = secrets.token_hex(16)
    (folder / "server.properties").write_text("".join(f"{k}={v}\n" for k, v in {**PROPERTIES, **(_own(seed, mode) if world == PLAY else {}), "level-name": level, "generator-settings": json.dumps(ground) if land == "flat" else "{}",
                                                                                         **({} if land == "flat" else {"level-type": "minecraft\\:normal", "generate-structures": "true"}), "rcon.password": password}.items()))
    config = folder / "config"
    (config / "Geyser-Fabric").mkdir(parents=True, exist_ok=True)
    (config / "Geyser-Fabric" / "config.yml").write_text(json.dumps(_geyser_config(phone_host, raknet), indent=1))  # JSON is YAML too
    began = time.monotonic()
    _save({**_state(), "rcon": password, "minecraft": game, "world": world})
    live.begin(mods)
    (folder / about).write_text(marked)
    shutil.rmtree(folder / "tmp", ignore_errors=True)  # Geyser unpacks a library there at every start and leaves it; /tmp is often memory
    (folder / "tmp").mkdir()
    p = _spawn(SERVER, [java, "-Xmx900M", *_flags(version), f"-Djava.io.tmpdir={folder / 'tmp'}", f"-Dmcforall.live={live.folder()}", *([f"-Dmcforall.idle={idle}"] if idle else []), "-jar", str(launcher), "nogui"], folder, home() / LOGS[SERVER], {**os.environ, **FEW_ARENAS})
    if not _until(lambda: _ready(_log(SERVER), bedrock) or p.poll() is not None, 240, 0.25) or p.poll() is not None:
        _end(SERVER, 5)
        raise _failed(SERVER, "the server did not start")
    refused = re.search(r"signaling will not start! (.*)", _log(SERVER))
    if refused:
        _end(SERVER, 20)
        raise McfaError("lab server", f"phones cannot connect: {refused[1]}", "give this computer's own Wi-Fi address to --phone-host")
    if new_world and world != PLAY:
        command(*RULES)
        if world == HALL:
            from . import hall
            hall.begin()
    _tidy(SERVER)
    return time.monotonic() - began


def _own(seed: str, mode: str) -> dict:
    """What a world has that is not for trials."""
    return {"level-seed": seed, "gamemode": mode, "spawn-protection": 16}


def server_log() -> str:
    return _log(SERVER)


def _deeper(pack: Path, game: str) -> None:
    """The world begins so much lower than usual, and the ground stays at the height where it always was."""
    with zipfile.ZipFile(download.client_jar(game)) as z:
        land = json.loads(z.read("data/minecraft/dimension_type/overworld.json"))
    for name, more in (("min_y", -DEEP), ("height", DEEP), ("logical_height", DEEP)):
        land[name] += more
    file = pack / "data/minecraft/dimension_type/overworld.json"
    file.parent.mkdir(parents=True)
    file.write_text(json.dumps(land))
    (pack / "pack.mcmeta").write_text(json.dumps({"pack": {"description": "Deep ground", "pack_format": 48, "supported_formats": [48, 9999], "min_format": 48, "max_format": 9999}}))


def world() -> str:
    """Which world the lab runs: "flat" or "hall"."""
    return _state().get("world", FLAT_WORLD)


def world_folder(name: "str | None" = None) -> Path:
    return home() / "server" / WORLDS[name or world()][0]


def middle(name: "str | None" = None) -> tuple[int, int]:
    """x and z of the place for portraits: far from the hall, because everything around it is taken away first."""
    return (0, -160) if (name or world()) == HALL else (0, 0)


def needs_flat(what: str) -> None:
    """Trials walk, dig and fly around 0, 0, and need ground everywhere."""
    if alive(SERVER) and world() != FLAT_WORLD:
        raise McfaError(what, "it needs ground everywhere, and the lab runs with another world", "run `mcfa lab restart --world flat`")


def _mods(folder: Path, jars: list[Path]) -> None:
    shutil.rmtree(folder / "mods", ignore_errors=True)
    (folder / "mods").mkdir(parents=True)
    for jar in jars:
        shutil.copy(jar, folder / "mods")


def other_mods(files) -> dict:
    """Which of these files the server and the client need, from what a mod says of itself; a zip is a shader pack."""
    out: dict = {"server": [], "client": [], "shaders": None}
    for f in map(Path, files):
        try:
            with zipfile.ZipFile(f) as z:
                if "fabric.mod.json" in z.namelist():
                    side = json.loads(z.read("fabric.mod.json"), strict=False).get("environment", "*")
                elif any(n.startswith("shaders/") for n in z.namelist()):
                    out["shaders"] = f
                    continue
                else:
                    raise McfaError(f"--with {f}", "it is no Fabric mod and no shader pack", "give jars for Fabric, and a zip with a folder `shaders` in it")
        except (OSError, zipfile.BadZipFile, json.JSONDecodeError):
            raise McfaError(f"--with {f}", "this file cannot be read", "give the path of a .jar or .zip") from None
        for k in ("server", "client"):
            if side in ("*", k):
                out[k].append(f)
    return out


def offline_id(name: str) -> str:
    h = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode()).digest())
    h[6], h[8] = h[6] & 0x0F | 0x30, h[8] & 0x3F | 0x80
    return uuid.UUID(bytes=bytes(h)).hex


def op(names: list[str]) -> list[str]:
    """Make players operator; returns the names for which that is not possible yet. The lab is offline, and `op NAME` takes the id of an online account:
    so by file before the server starts, and afterwards only who is there."""
    if alive(SERVER):
        return [name for name, answer in zip(names, command(*(f'op @a[name="{name}"]' for name in names))) if "No player" in answer]
    file = home() / "server" / "ops.json"
    ops = {p["uuid"]: p for p in json.loads(_read(file) or "[]")}
    for name in names:
        own = str(uuid.UUID(offline_id(name)))
        ops[own] = {"uuid": own, "name": name, "level": 4, "bypassesPlayerLimit": False}
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps([*ops.values()], indent=1))
    return []


def _options(jar: Path) -> str:
    """Without the version of the game in it, the game takes the file for a very old one and sets some options back."""
    with zipfile.ZipFile(jar) as z:
        return f"version:{json.loads(z.read('version.json'))['world_version']}\n{OPTIONS}"


def _refusals() -> list[str]:
    """Why the server sent the viewer away, from its log."""
    return re.findall(rf"Disconnecting {VIEWER}\b.*?: (.*)", _log(SERVER))


def start_client(jars: list[Path], *, audio: bool = False, shipped: bool = False, shaders: "Path | None" = None) -> float:
    """Start the hidden game client with these client jars and join the lab server; returns the seconds it took.

    It makes no sound at all. With audio=True its sound goes to a virtual output that nobody hears, for films with sound. shaders: a pack for Iris, which has to be one of the jars.
    """
    if alive(CLIENT):
        raise McfaError("lab client", "it is already running", "run `mcfa lab stop` first")
    if alive(BEDROCK):
        raise McfaError(
            "lab client",
            "the Bedrock lab client is running, and running both clients can exhaust memory",
            "stop it first with `mcfa lab bedrock stop`",
        )
    if not shutil.which("Xvfb"):
        raise McfaError("lab client", "Xvfb is not installed", "install it, on Debian with `sudo apt install xvfb`")
    part()
    (java, version), folder = _java(), home() / "client"
    game = download.client()
    others = [] if shipped else [download.modrinth(paths.VERSIONS["fabric_api_modrinth"])]
    _room_for(CLIENT)
    _mods(folder, [*others, *jars])
    shutil.rmtree(folder / "shaderpacks", ignore_errors=True)
    if shaders:
        for name in ("shaderpacks", "config"):
            (folder / name).mkdir(exist_ok=True)
        shutil.copy(shaders, folder / "shaderpacks")
        (folder / "config" / "iris.properties").write_text(f"enableShaders=true\nshaderPack={shaders.name}\n")
    (folder / "options.txt").write_text(_options(download.client_jar()) + live.options())
    _cleanup_state_audio_sink()
    sink = create_audio_sink(f"mcfa_lab_{os.getpid()}") if audio else None
    alsoft_cfg = "[general]\ndrivers = pulse\n\n[pulse]\nallow-moves = true\n" if sink else "[general]\ndrivers = null\n"
    (folder / "alsoft.conf").write_text(alsoft_cfg)
    report().unlink(missing_ok=True)
    if not alive("display"):
        if Path(f"/tmp/.X11-unix/X{DISPLAY[1:]}").exists():
            remove_audio_sink(sink)
            raise McfaError("lab client", f"display {DISPLAY} is in use by another program", "stop that program")
        _spawn("display", ["Xvfb", DISPLAY, "-screen", "0", f"{SIZE[0]}x{SIZE[1]}x24", "-fbdir", str(folder), "+extension", "GLX", "-nolisten", "tcp"],
               folder, folder / "display.log")
        if not _until(lambda: Path(f"/tmp/.X11-unix/X{DISPLAY[1:]}").exists(), 10):
            _end("display", 5)
            remove_audio_sink(sink)
            raise McfaError("lab client", "the hidden display did not start", f"see {folder / 'display.log'}")
    env = {k: v for k, v in os.environ.items() if not k.startswith("WAYLAND_DISPLAY")}
    env |= FEW_ARENAS | {"DISPLAY": DISPLAY, "XDG_SESSION_TYPE": "x11", "LIBGL_ALWAYS_SOFTWARE": "1", "GALLIUM_DRIVER": "llvmpipe",
            "LP_NUM_THREADS": str(max(2, (os.cpu_count() or 4) // 2)), "ALSOFT_CONF": str(folder / "alsoft.conf"), "ALSOFT_DRIVERS": "null"}
    if sink:
        env["PULSE_SINK"] = sink["name"]
        env["PIPEWIRE_NODE"] = sink["name"]
        env["ALSOFT_DRIVERS"] = "pulse"
        # WirePlumber remembers per program where its sound went, and would bring it back to the speakers
        env["PULSE_PROP"] = "application.name=mcfa-lab-client state.restore-target=false state.restore-props=false"
        _save({**_state(), "audio_sink": sink})
    began = time.monotonic()
    p = _spawn(CLIENT, [java, "-Xmx1000M", *_flags(version), f"-Dmcforall.lab={report()}", f"-Dmcforall.live={live.folder()}", f"-Dorg.lwjgl.system.SharedLibraryExtractPath={folder / 'natives'}",
                        f"-Dio.netty.native.workdir={folder}", f"-Djna.tmpdir={folder}", "-DFabricMcEmu= net.minecraft.client.main.Main ",
                        "-cp", ":".join(game["classpath"]), game["main"],
                        "--username", VIEWER, "--uuid", offline_id(VIEWER), "--accessToken", "0", "--version", paths.VERSIONS["game"],
                        "--versionType", "release", "--gameDir", str(folder), "--assetsDir", str(game["assets"]), "--assetIndex", game["index"],
                        "--width", str(SIZE[0]), "--height", str(SIZE[1]), "--quickPlayMultiplayer", f"127.0.0.1:{JAVA_PORT}"],
               folder, home() / LOGS[CLIENT], env)
    refused = len(_refusals())
    _until(lambda: report().is_file() or p.poll() is not None or "Client disconnected" in _log(CLIENT) or len(_refusals()) > refused, 240, 0.25)
    if not report().is_file():
        _end(CLIENT, 5)
        _end("display", 5)
        if len(_refusals()) > refused:
            raise McfaError("lab client", f"the server refused it: {_refusals()[-1]}", "see `mcfa lab log server`")
        raise _failed(CLIENT, "the client did not get into the world")
    _tidy(CLIENT)
    if sink:
        if not _until(lambda: move_client_audio(p.pid, sink["name"]) > 0, 15, 0.1):
            stop()                                     # better no client than one that everybody hears
            raise McfaError("lab audio", "the sound of the client cannot be kept away from the speakers", "start without --audio")
    return time.monotonic() - began


def stop(save: bool = True) -> dict:
    """Stop client, server and display, and tell what is left (should be nothing). save: whether this world has to be there next time; without it, it takes seconds
    less, and the next start makes a new one."""
    if _state().get(BEDROCK):
        from . import bedrock
        bedrock.stop()
    ours = [n for n in (CLIENT, SERVER, "display") if alive(n)]
    pids = [_state()[n] for n in ours]
    if save and alive(SERVER):                         # it saves its world while the client goes
        try:
            command("stop")
        except McfaError:
            pass
    _end(CLIENT, 1)                                    # it has nothing to save, and mostly does not listen
    _cleanup_state_audio_sink()
    if save:
        _until(lambda: not alive(SERVER), 60)
    if not save and alive(SERVER):
        (home() / "server" / WORLDS[world()][2]).unlink(missing_ok=True)      # what says for which game the world is: without it that starts again
    _end(SERVER, 20 if save else 0)
    _end("display", 10)
    (home() / "state.json").unlink(missing_ok=True)
    return {"stopped": ours, "left": [p["pid"] for p in pids if _born(p["pid"]) == p["born"]]}


def status() -> dict:
    out = {"free_memory_mb": free_memory(), "java_port": JAVA_PORT, "bedrock_port": BEDROCK_PORT}
    for name in (SERVER, CLIENT, "display"):
        pid = alive(name)
        out[name] = {"pid": pid, "memory_mb": int(re.search(r"VmRSS:\s+(\d+)", Path(f"/proc/{pid}/status").read_text())[1]) // 1024} if pid else None
    sink = current_audio_sink()
    out["audio_sink"] = sink["name"] if sink else None
    out["world"] = world() if out[SERVER] else None
    out["mods"] = sorted(p.name for p in (home() / "server" / "mods").glob("*.jar"))
    return out


# ---- using it ----

def command(*commands: str) -> list[str]:
    """Run console commands (without /) and return their answers."""
    if not alive(SERVER):
        raise McfaError("lab", "the server is not running", "run `mcfa lab start`")
    try:
        return rcon(RCON_PORT, _state()["rcon"], *[dialect(c.removeprefix("/"), _state()["minecraft"]) for c in commands])
    except OSError as e:
        raise McfaError("lab", f"the server does not answer ({e})", "see `mcfa lab log server`") from None


def dialect(command: str, minecraft: str) -> str:
    """The same command for the game that runs: the lab is written for the newest one."""
    game = tuple(map(int, minecraft.split(".")))
    if game < (1, 21, 11):
        command = re.sub(r"\bgamerule (\w+)", lambda m: f"gamerule {OLD_RULES.get(m[1], m[1])}", command)
    if game < (1, 21, 2):
        command = re.sub(r"\b(attribute \S+ (?:minecraft:)?)(?=(?:max_health|movement_speed|attack_|armor|gravity|scale|knockback|follow_|jump_|safe_fall))", r"\1generic.", command)
        command = re.sub(r"\b(attribute \S+ (?:minecraft:)?)(?=(?:block_|entity_)\w+)", r"\1player.", command)
    return command


# ---- a player without a game of their own, and time that waits ----

_gone = 0                                              # ticks that went by for a guest


def guest() -> bool:
    """Whether the player of the lab is one without a client: see Guest.java. It can do what hands can do, and hears what the server tells it, but nobody sees anything."""
    return bool(_state().get("guest")) and alive(SERVER) is not None


def invite() -> None:
    """Put that player in the world. From then on time in the game waits until somebody lets it go on, and goes as fast as this computer can."""
    said = command(f"mcfa guest join {VIEWER}", "mcfa clock hold")
    if said[0] != "Done":
        raise McfaError("lab", f"no player without a client can join: {said[0]}", "start the lab again after an update of MCForAll")
    _save({**_state(), "guest": True})
    run_ticks(5)


def part() -> None:
    """Take it away again, and let time go on by itself."""
    if guest():
        command("mcfa guest leave", "mcfa clock go")
    _save({k: v for k, v in _state().items() if k != "guest"})


def run_ticks(n: int) -> None:
    """Let the game of a guest go on for so many ticks."""
    global _gone
    if n <= 0:
        return
    _gone += n
    left = command(f"mcfa clock run {n}", "mcfa clock left")[1]
    while left != "Left: 0":
        left = command("mcfa clock left")[0]


def now() -> float:
    """A clock in seconds that stands still while the game of a guest waits."""
    return _gone / 20 / RATE if guest() else time.monotonic()


def sleep(seconds: float) -> None:
    """Let the game go on for so long."""
    if guest():
        run_ticks(round(seconds * RATE * 20))
    else:
        time.sleep(seconds)


def report() -> Path:
    return home() / "client" / "report.json"


def wake(seconds: float = WATCHED, fps: int = 15) -> None:
    """Let the client draw for so long; otherwise it nearly stands still. Everything here that looks or touches does it by itself."""
    if guest():
        return
    f, now = report().with_name("report.json.awake"), time.time()
    until = f.stat().st_mtime if f.is_file() else 0
    asleep = until < now
    if asleep or until < now + seconds:
        if not asleep:
            fps = max(fps, int(f.read_text()))         # somebody is filming
        tmp = f.with_name(f"awake.{os.getpid()}.{threading.get_ident()}.tmp")       # another command may do the same right now
        tmp.write_text(str(fps))
        os.utime(tmp, (now + seconds,) * 2)
        tmp.replace(f)
    if asleep:
        time.sleep(0.5)                                # its next frame may take a third of a second


def client_view() -> dict:
    """What the Java client itself knows: every entity near it, with its class, place, hitbox and vehicle. Of a guest what the server tells it."""
    if guest():
        said = command("mcfa guest view")[0]
        if said != "Done":
            raise McfaError("lab", f"the guest does not answer: {said}", "see `mcfa lab log server`")
        return json.loads((live.folder() / "guest.json").read_text())
    if not alive(CLIENT):
        raise McfaError("lab", "the client is not running", "run `mcfa lab start`")
    wake()
    if not report().is_file():
        raise McfaError("lab", "the client is still starting", "wait until `mcfa lab start` says that it is ready")
    return json.loads(report().read_text())


def frames(kind: str, seconds: float, rate: float = 5) -> list[list]:
    """Every picture that the Java client draws of this kind of creature in so many seconds: [id, tick, part of the tick, x, y, z, yaw, then the end of each limb as [x, y, z] beside its body].
    The game goes slowly meanwhile, so that there are several pictures in a tick, as on a fast computer."""
    ask = report().with_name("report.json.frames")
    out = ask.with_name(ask.name + ".jsonl")
    out.unlink(missing_ok=True)
    wake(seconds + 5, 60)
    was = re.search(r"rate: ([\d.]+)", " ".join(command("tick query")))
    command(f"tick rate {rate:g}")
    try:
        ask.write_text(kind)
        time.sleep(seconds)
    finally:
        ask.unlink(missing_ok=True)
        command(f"tick rate {was[1] if was else 20}")
    _until(out.is_file, 2, 0.05)
    time.sleep(0.3)
    return [json.loads(line) for line in out.read_text().splitlines()] if out.is_file() else []


def wait_for_view(test, what: str, seconds: float = 15) -> dict:
    """Wait until the client's view passes a test."""
    view = _until(lambda: (lambda v: v if test(v) else None)(client_view()), seconds, 0.05, game=True)
    if view is None:
        raise McfaError("lab client", f"it never saw this: {what}", "see `mcfa lab log client`")
    return view


def place_viewer(x: float, y: float, z: float, yaw: float, pitch: float) -> None:
    """Use the viewer as a camera. In spectator mode, or it would fall when there is nothing under it."""
    was = client_view()["player"]
    command(f"gamemode spectator {VIEWER}", f"tp {VIEWER} {x} {y} {z} {yaw} {pitch}")
    wait_for_view(lambda v: all(abs(v["player"][k] - p) < 0.05 for k, p in (("x", x), ("y", y), ("z", z))), "the viewer at its place")
    if math.dist((was["x"], was["z"]), (x, z)) > 40:
        wake(FAR + WATCHED)
        time.sleep(FAR)


def clear(radius: int = 48, seconds: float = 20) -> None:
    """Remove every entity near the middle of the test world, also what they drop, until the client sees none."""
    mx, mz = middle()
    if not any("minecraft:overworld" in line for line in command(f"data get entity {VIEWER} Dimension")):          # it was left in the End, say: it would see what lives there
        command(f"tp {VIEWER} {mx} {GROUND} {mz}")
        sleep(1.5)

    def empty():
        command(f"execute positioned {mx} {GROUND} {mz} run mcfa watch clear {math.ceil(radius * 1.5) + 384}")
        return all(abs(e["x"] - mx) > radius or abs(e["z"] - mz) > radius for e in client_view()["entities"])
    sleep(0.3)  # a client that just joined or moved gets its entities a moment later
    if not _until(empty, seconds, 0.1, game=True):
        raise McfaError("lab", f"the entities near {mx}, {mz} do not go away", "see `mcfa lab view`")


def click(button: int = 1) -> None:
    """A real mouse click in the client: 1 hits, 3 uses."""
    if guest():
        command(f"mcfa guest click {button}")
        return
    if not shutil.which("xdotool"):
        raise McfaError("lab click", "xdotool is not installed", "install it, on Debian with `sudo apt install xdotool`")
    wake()
    subprocess.run(["xdotool", "click", str(button)], env={**os.environ, "DISPLAY": DISPLAY}, check=True, capture_output=True)


def hold(key: str, seconds: float) -> None:
    """Hold a key in the client, such as "w", "space" or "shift". A guest only knows "shift" and "Escape"."""
    if guest():
        if key == "Escape":
            command("mcfa guest shut")
        elif key != "shift":
            raise McfaError("lab key", f"a player without a client has no key {key!r}", "start the lab with its client: `mcfa lab start`")
        command(f"mcfa guest sneak {str(key == 'shift').lower()}")
        sleep(seconds)
        command("mcfa guest sneak false")
        return
    if not shutil.which("xdotool"):
        raise McfaError("lab key", "xdotool is not installed", "install it, on Debian with `sudo apt install xdotool`")
    env = {**os.environ, "DISPLAY": DISPLAY}
    names = {"shift": "shift", "space": "space", "ctrl": "ctrl"}
    wake(seconds + WATCHED)
    subprocess.run(["xdotool", "keydown", names.get(key, key)], env=env, check=True, capture_output=True)
    try:
        time.sleep(seconds)
    finally:
        subprocess.run(["xdotool", "keyup", names.get(key, key)], env=env, check=True, capture_output=True)


def frame():
    if not alive("display"):
        raise McfaError("lab", "the client is not running", "run `mcfa lab start`")
    wake()
    return screen.grab(home() / "client" / "Xvfb_screen0")


def still_frame(seconds: float = 15):
    """A picture of a scene that does not move: waits until five pictures in a row are as the one before them. Clouds that drift by do not count."""
    first, now, same = frame(), None, 0

    def steady():
        nonlocal first, now, same
        now = frame()
        same = same + 1 if alike(first, now) else 0
        first = first if same else now
        return same >= 5
    _until(steady, seconds, 0.12)
    return now


def alike(one, two, few: int = 60) -> bool:
    """Whether two pictures show the same, but for a few pixels, such as the edge of a cloud."""
    return int((abs(one.astype("int16") - two).max(-1) > 8).sum()) <= few


OFFLINE = re.compile(r"authlib|MinecraftClientHttpException|Failed to fetch user properties|[Rr]ealms|SignedJWT|profile key pair|Services public key|java\.net\.\w*Timeout|UnknownHostException: \S*(mojang|minecraftservices)\.com"
                     r"|XBOX AUTHENTICATION IS DISABLED|using Bedrock edition proxies|disable-xbox-auth"
                     r"|#+ GL ERROR #+$|\]: @ \w[\w ]*$|Standard cursor shape unavailable")        # the viewer and the bot have no account, there may be no network, and a hidden display has one mouse pointer. A real error of the graphics has a line of its own that says which
ERRORS = re.compile(r"/(ERROR|FATAL)\]|^(?!\s+at ).*Exception|^\s+at (knot//)?mcforall\.|Caused by")     # Java's own steps can have Exception in their name


def log(name: str, errors: bool = False) -> list[str]:
    lines = _log(name).splitlines()
    return [x for x in lines if ERRORS.search(x) and not OFFLINE.search(x)] if errors else lines
