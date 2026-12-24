"""Makes the file that people install, with everything in it: `python tools/release.py`. It publishes nothing.

A wheel for Python with the runtime for every version of Minecraft, the docs and the template inside. Whoever installs it needs no Java, no Gradle and no copy of this repository to make a mod.
The same source gives the same bytes, and SHA256SUMS says which, so anybody can build it again and compare.

    python tools/release.py              builds what is missing, makes dist/release/, installs it in an empty place and makes a mod with it
    python tools/release.py --no-try     without that last step
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist" / "release"
VERSION = (ROOT / "mcforall" / "VERSION").read_text().strip()
GAMES = list(json.loads((ROOT / "mcforall" / "versions.json").read_text())["minecraft"])
WHEN = (1980, 1, 1, 0, 0, 0)


def runtime(game: str) -> Path:
    jar = ROOT / "runtime" / "build" / game / "libs" / f"mcforall-{VERSION}.jar"
    if os.environ.get("CI") or not jar.is_file():
        print(f"building the runtime for {game}", flush=True)
        wrapper = "gradlew.bat" if os.name == "nt" else "./gradlew"
        subprocess.run([wrapper, "-q", "-Dorg.gradle.daemon.idletimeout=5000", "assemble", f"-Pminecraft={game}"], cwd=ROOT / "runtime", check=True)
    return jar


def tracked(folder: str) -> list[Path]:
    """The files of a folder that belong to the repository, and not what happens to lie there."""
    return [ROOT / f for f in subprocess.run(["git", "ls-files", "-z", folder], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split("\0") if f]


def stage(to: Path) -> None:
    """The source as it is in git, with what a checkout has around the package inside it."""
    for f in [*tracked("mcforall"), *(ROOT / n for n in ("pyproject.toml", "README.md", "LICENSE", "NOTICE.md"))]:
        _copy(f, to / f.relative_to(ROOT))
    for f in (*tracked("docs"), *tracked("template")):
        _copy(f, to / "mcforall" / "with" / f.relative_to(ROOT))
    for game in GAMES:
        jar = runtime(game)
        _copy(jar, to / "mcforall" / "with" / "runtime" / game / jar.name)


def _copy(a: Path, b: Path) -> None:
    b.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(a, b)


def same_bytes(wheel: Path) -> None:
    """Write it again in a fixed order and without the time of today."""
    with zipfile.ZipFile(wheel) as z:
        files = {i.filename: z.read(i) for i in z.infolist()}
    with zipfile.ZipFile(wheel, "w") as z:                 # not packed any smaller: how small depends on the computer, and the jars in it are packed
        for name in sorted(files, key=lambda n: (".dist-info/" in n, n.endswith("/RECORD"), n)):
            info = zipfile.ZipInfo(name, WHEN)
            info.external_attr = 0o644 << 16
            z.writestr(info, files[name])


def attempt(wheel: Path) -> None:
    """As somebody who has only Python: install it, make a mod, build it."""
    with tempfile.TemporaryDirectory() as place:
        place, began = Path(place), time.monotonic()
        venv.create(place / "venv", with_pip=True)
        bin_ = place / "venv" / ("Scripts" if os.name == "nt" else "bin")
        env = {k: v for k, v in os.environ.items() if k not in ("JAVA_HOME", "PYTHONPATH", "MCFA_CACHE")} | {"HOME": str(place), "USERPROFILE": str(place), "PATH": str(bin_)}
        for words in ([str(bin_ / "python"), "-m", "pip", "install", "-q", "--disable-pip-version-check", str(wheel)], [str(bin_ / "mcfa"), "new", "first_mod"], [str(bin_ / "mcfa"), "build", "--project", "first_mod"]):
            done = subprocess.run(words, cwd=place, env=env, capture_output=True, text=True)
            print(f"{'ok  ' if done.returncode == 0 else 'FAIL'} {' '.join(Path(w).name for w in words)} ({time.monotonic() - began:.0f}s)", flush=True)
            if done.returncode:
                sys.exit(done.stdout + done.stderr)
        jars = sorted((place / "first_mod" / "dist").glob("*.jar"))
        print(f"a mod without Java or Gradle: {', '.join(f'{j.name} ({j.stat().st_size // 1024} kB)' for j in jars)}")


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ask.add_argument("--no-try", action="store_true", help="do not install it and make a mod with it")
    args = ask.parse_args()
    if changed := subprocess.run(["git", "status", "--porcelain", "--", "mcforall", "runtime", "docs", "template", "pyproject.toml"], cwd=ROOT, capture_output=True, text=True).stdout:
        print(f"note: not all of this is committed, so nobody else can build the same:\n{changed}", file=sys.stderr)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as place:
        stage(Path(place))
        subprocess.run([sys.executable, "-m", "pip", "wheel", "-q", "--disable-pip-version-check", "--no-deps", "-w", str(OUT), place], check=True)
    wheel = next(OUT.glob("*.whl"))
    same_bytes(wheel)
    line = f"{hashlib.sha256(wheel.read_bytes()).hexdigest()}  {wheel.name}\n"
    (OUT / "SHA256SUMS").write_text(line)
    print(f"{wheel.relative_to(ROOT)}: {wheel.stat().st_size / 1e6:.1f} MB\n{line}", end="", flush=True)
    if not args.no_try:
        attempt(wheel)


if __name__ == "__main__":
    main()
