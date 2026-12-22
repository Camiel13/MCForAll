import inspect
import shutil
import zipfile
from pathlib import Path

import pytest

from mcforall import download, paths, project


def each(names: str, cases):
    """parametrize, as one test: for a row of small cases. It tries them all and tells which ones fail."""
    names = [n.strip() for n in names.split(",")]

    def around(test):
        def run(**fixtures):
            wrong = []
            for case in cases:
                values = case if len(names) > 1 else (case,)
                try:
                    test(**dict(zip(names, values, strict=True)), **fixtures)
                except (Exception, pytest.fail.Exception) as e:
                    wrong.append(f"{', '.join(map(str, values))}: {type(e).__name__} {e}")
            assert not wrong, "\n".join(wrong)
        takes = inspect.signature(test)
        run.__signature__ = takes.replace(parameters=[p for p in takes.parameters.values() if p.name not in names])
        run.__name__, run.__doc__ = test.__name__, test.__doc__
        return run
    return around


@pytest.fixture(autouse=True)
def _own_cache(monkeypatch, tmp_path):
    """Tests never touch the lab, download nothing, and do not need a built runtime."""
    monkeypatch.setenv("MCFA_CACHE", str(tmp_path / "cache"))
    with zipfile.ZipFile(tmp_path / "runtime.jar", "w") as z:
        z.writestr(zipfile.ZipInfo("LICENSE.txt"), "license of runtime")
    monkeypatch.setattr(paths, "runtime_jar", lambda: tmp_path / "runtime.jar")

    def offline(*_, **__):
        raise AssertionError("a test wants to download something")
    monkeypatch.setattr(download, "fetch", offline)


@pytest.fixture
def probe_root(tmp_path) -> Path:
    """A fresh copy of the probe: a cube with another letter and color on every face."""
    target = tmp_path / "probe"
    shutil.copytree(paths.TOOL_ROOT / "tests" / "probe", target, ignore=shutil.ignore_patterns(".mcfa", "dist", "__pycache__", "*.lock.json"))
    return target


@pytest.fixture
def probe(probe_root):
    return project.load(probe_root)


@pytest.fixture
def make(tmp_path):
    """make("python source") loads a project with that content."""
    def build(source: str, detail: str = "standard"):
        root = tmp_path / "made"
        shutil.rmtree(root, ignore_errors=True)
        (root / "content").mkdir(parents=True)
        (root / "mcfa.toml").write_text(f'[project]\nid = "made"\nname = "Made"\nversion = "1.0.0"\ndetail = "{detail}"\n')
        (root / "content" / "thing.py").write_text("from mcforall import Detail, Model, mat, mod\nSTONE = mat.color('#888888')\n" + source)
        return project.load(root)
    return build
