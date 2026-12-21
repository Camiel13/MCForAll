"""Examples in the README and the docs must work, links must lead somewhere."""
import re

import pytest

from mcforall import paths
from mcforall.check.checks import check
from mcforall.export.build import build

PAGES = [p for p in (*sorted((paths.TOOL_ROOT / "docs").glob("*.md")), *(paths.TOOL_ROOT / n for n in ("README.md", "AGENTS.md", "CLAUDE.md", "NOTICE.md"))) if p.is_file()]
local = pytest.mark.skipif(not (paths.TOOL_ROOT / "docs").is_dir(), reason="the docs are not part of the repository")
EXAMPLES = [(p.name, code) for p in PAGES for code in re.findall(r"```python\n(.*?)```", p.read_text(), re.S)]


@pytest.mark.parametrize("page, code", EXAMPLES, ids=[p for p, _ in EXAMPLES])
@pytest.mark.parametrize("detail", ["lite", "epic"])
def test_example(make, page, code, detail):
    m = make(code, detail)
    assert check(m) == []
    assert build(m)["server"].is_file()


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_links(page):
    for link in re.findall(r"\]\(([^)#]+)\)", page.read_text()):
        assert link.startswith("http") or (page.parent / link).exists(), link


def test_readme_names_the_versions():
    text = (paths.TOOL_ROOT / "README.md").read_text()
    named = re.search(r"## Versions\n(.*?)\n## ", text, re.S)[1]
    assert set(re.findall(r"^\| (\d[\d.]+) ", named, re.M)) == set(paths.PINNED["minecraft"])
    assert f"made for {paths.PINNED['default']} unless" in named


@local
def test_agents_is_short():
    """It is read in every session."""
    assert len((paths.TOOL_ROOT / "AGENTS.md").read_text().split()) < 1100


@local
@pytest.mark.parametrize("page", ["AGENTS.md", "docs/extending.md", "docs/decisions.md", "docs/limits.md"])
def test_named_files_exist(page):
    """Instructions that point to files that moved are worse than none."""
    for name in re.findall(r"`((?:mcforall|runtime|tests|template|docs)/[\w./]*)`", (paths.TOOL_ROOT / page).read_text()):
        assert (paths.TOOL_ROOT / name).exists(), name
