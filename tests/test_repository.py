"""What anybody can read in the repository."""
import re

from mcforall import paths


def test_no_personal_paths():
    files = [p for d in ("mcforall", "docs", "template", "tests", "runtime/src") for p in (paths.TOOL_ROOT / d).rglob("*")
             if p.suffix in (".py", ".md", ".java", ".json", ".js", ".toml", ".txt") and not {".mcfa", "dist"} & set(p.parts)]
    assert len(files) > 40
    assert [p for p in files if re.search(r"/home/\w|[\w.]+@(gmail|outlook|hotmail|icloud)\.", p.read_text())] == []
