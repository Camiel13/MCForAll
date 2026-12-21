"""What anybody can read in the repository."""
import re
import subprocess

import pytest

from mcforall import paths


def test_no_personal_paths():
    files = [p for d in ("mcforall", "docs", "template", "tests", "runtime/src") for p in (paths.TOOL_ROOT / d).rglob("*")
             if p.suffix in (".py", ".md", ".java", ".json", ".js", ".toml", ".txt") and not {".mcfa", "dist"} & set(p.parts)]
    assert len(files) > 40
    assert [p for p in files if re.search(r"/home/\w|[\w.]+@(gmail|outlook|hotmail|icloud)\.", p.read_text())] == []


def test_no_output_in_git():
    """Photos, films, logs and builds belong to one computer."""
    done = subprocess.run(["git", "ls-files"], cwd=paths.TOOL_ROOT, capture_output=True, text=True)
    if done.returncode or not done.stdout:
        pytest.skip("not a git checkout")
    kinds = (".py", ".java", ".json", ".js", ".toml", ".md", ".gradle", ".properties", ".fsh", ".vsh", ".txt", ".accesswidener")
    names = (".gitignore", "LICENSE", "VERSION", "gradlew", "gradle-wrapper.jar")
    assert [f for f in done.stdout.splitlines() if not f.endswith(kinds) and f.rsplit("/", 1)[-1] not in names] == []
