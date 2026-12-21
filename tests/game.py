"""Tries the tool in the real game, with every example of the docs as a mod: `.venv/bin/python tests/game.py`.

Give names of docs pages to try only those, which is much faster: `tests/game.py physics riding`. With `--minecraft 1.21.4` it
does so in another version of the game, or with `--minecraft all` in every version, one after the other. It shows only what is wrong;
all of it is in .cache/game.log. It starts the lab by itself and always stops it.

After that it tries the files that people get, with every other mod inside, two mods together. `--shipped` does only that.
"""
import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from mcforall import paths
from mcforall.lab import lab

LOG = paths.cache_dir() / "game.log"


def write(folder: Path, pages=()) -> list[Path]:
    """One project per example, named after its page."""
    shutil.rmtree(folder, ignore_errors=True)
    out = []
    for page in sorted((paths.TOOL_ROOT / "docs").glob("*.md")):
        for i, code in enumerate(re.findall(r"```python\n(.*?)```", page.read_text(), re.S)):
            if (pages and page.stem not in pages) or "from mcforall import" not in code or not re.search(r"mod\.(entity|scenery|effect|fog)\(", code):
                continue
            root = folder / f"doc_{page.stem}_{i + 1}"
            (root / "content").mkdir(parents=True)
            (root / "mcfa.toml").write_text(f'[project]\nid = "{root.name}"\nname = "{page.stem} {i + 1}"\nversion = "0.1.0"\ndetail = "standard"\n')
            (root / "content" / "main.py").write_text(code)
            out.append(root)
    return out


def mcfa(roots: list[Path], version: str, *words: str) -> bool:
    """Run a command of the lab on these projects, and show what went wrong."""
    also = ["--also", *map(str, roots[1:])] if len(roots) > 1 and words[0] != "stop" else []
    began = time.monotonic()
    done = subprocess.run([sys.executable, "-m", "mcforall", "lab", *words, *also, "--project", str(roots[0]), "--minecraft", version], capture_output=True, text=True)
    text = done.stdout + done.stderr
    with LOG.open("a") as f:
        f.write(f"== {version}: {' '.join(words)}\n{text}\n")
    where = ""
    for line in text.splitlines():
        if line.startswith("--"):
            where = line
        elif line.startswith(("FAIL", "error", "  fix")):
            print(f"{where}\n  {line}" if where else line)
            where = ""
    print(f"{'ok  ' if done.returncode == 0 else 'FAIL'} {words[0]} ({time.monotonic() - began:.0f}s)", flush=True)
    return done.returncode == 0


def shipped(roots: list[Path], version: str) -> bool:
    """The finished files, and nothing else in the mods folders."""
    roots, bedrock = roots[:2], _bedrock(version)
    print("the files of `mcfa build`, with everything inside", flush=True)
    try:
        ok = mcfa(roots, version, "start", "--fresh", "--shipped", *(["--raknet"] if bedrock else []))
        ok = ok and all([mcfa(roots, version, "test"), *([mcfa(roots, version, "bot")] if bedrock else [])])
    finally:
        stopped = mcfa(roots, version, "stop")
    return ok and stopped


def _bedrock(version: str) -> bool:
    return "geyser" in paths.PINNED["minecraft"][version] and bool(shutil.which("node"))


def play(roots: list[Path], version: str) -> bool:
    """Every trial in one version of the game."""
    bedrock = _bedrock(version)
    try:
        ok = mcfa(roots, version, "start", "--fresh", *(["--raknet"] if bedrock else []))
        if ok:
            ok = all([mcfa(roots, version, "test"), *([mcfa(roots, version, "bot")] if bedrock else [])])
            for r in (r for r in roots if "b.ride(" in (r / "content" / "main.py").read_text()):
                ok = mcfa([r, *(x for x in roots if x != r)], version, "stress") and ok
    finally:
        stopped = mcfa(roots, version, "stop")
    if not bedrock:
        print("not checked: what a Bedrock player receives" + ("" if shutil.which("node") else ", which needs Node.js"))
    return ok and stopped


def main(pages: list[str], version: str, only_shipped: bool = False) -> int:
    if not (paths.TOOL_ROOT / "docs").is_dir():
        print("error: there is no docs folder, and its examples are the mods to try")
        return 1
    roots = write(paths.cache_dir() / "docs_mods", pages)
    if not roots:
        print(f"error: no examples with something for the game on: {', '.join(pages)}")
        return 1
    if lab.alive(lab.SERVER) or lab.alive(lab.CLIENT):
        print("error: the lab is in use\n  fix: `mcfa lab stop`, when nobody needs it any more")
        return 1
    LOG.unlink(missing_ok=True)
    wrong = []
    for v in paths.PINNED["minecraft"] if version == "all" else [version]:
        print(f"Minecraft {v}", flush=True)
        if not all([only_shipped or play(roots, v), shipped(roots, v)]):
            wrong.append(v)
    print(f"FAILED: {', '.join(wrong)}, see {LOG}" if wrong else "all passed")
    return 1 if wrong else 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("pages", nargs="*")
    p.add_argument("--minecraft", default=paths.PINNED["default"], choices=[*paths.PINNED["minecraft"], "all"], metavar="VERSION")
    p.add_argument("--shipped", action="store_true", help="only the finished files, with every other mod inside")
    a = p.parse_args()
    sys.exit(main(a.pages, a.minecraft, a.shipped))
