"""Examples in the docs must work, links must lead somewhere."""
import re

import pytest

from mcforall import paths
from mcforall.check.checks import check
from mcforall.export.build import build

if not (paths.TOOL_ROOT / "docs").is_dir():
    pytest.skip("the docs are not part of the repository", allow_module_level=True)

PAGES = [*sorted((paths.TOOL_ROOT / "docs").glob("*.md")), *(paths.TOOL_ROOT / n for n in ("AGENTS.md", "CLAUDE.md", "NOTICE.md"))]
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


def test_agents_is_short():
    """It is read in every session."""
    assert len((paths.TOOL_ROOT / "AGENTS.md").read_text().split()) < 1100


@pytest.mark.parametrize("page", ["AGENTS.md", "docs/extending.md", "docs/decisions.md", "docs/limits.md"])
def test_named_files_exist(page):
    """Instructions that point to files that moved are worse than none."""
    for name in re.findall(r"`((?:mcforall|runtime|tests|template|docs)/[\w./]*)`", (paths.TOOL_ROOT / page).read_text()):
        assert (paths.TOOL_ROOT / name).exists(), name
