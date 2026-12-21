"""One project for several versions of Minecraft."""
import json
import zipfile

import pytest

from mcforall import cli, paths, project
from mcforall.errors import McfaError
from mcforall.lab import lab

NEW, OLD = "26.2", "1.21.4"


@pytest.fixture(autouse=True)
def _back():
    yield
    paths.use()


def _wants(root, value):
    toml = root / "mcfa.toml"
    toml.write_text(toml.read_text() + f"minecraft = {json.dumps(value)}\n")


def test_builds_for_every_version(probe_root, capsys):
    _wants(probe_root, [NEW, OLD])
    assert cli.main(["build", "--json", "--project", str(probe_root)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert list(out["minecraft"]) == [NEW, OLD] and out["client"] == out["minecraft"][NEW]["client"]
    asks = {}
    for v, files in out["minecraft"].items():
        with zipfile.ZipFile(files["server"]) as z:
            asks[v] = json.loads(z.read("fabric.mod.json"))["depends"]["minecraft"]
    assert asks == {NEW: "~26.2", OLD: "1.21.4"}
    assert len(list((probe_root / "dist").iterdir())) == 5


def test_the_option_wins(probe_root):
    _wants(probe_root, OLD)
    assert project.load(probe_root).minecraft == OLD == paths.VERSIONS["minecraft"]
    assert project.load(probe_root, minecraft=NEW).minecraft == NEW == paths.VERSIONS["minecraft"]


def test_unknown_version(probe_root):
    _wants(probe_root, "1.8.9")
    with pytest.raises(McfaError, match="1.8.9 is not supported"):
        project.load(probe_root)


def test_every_version_is_complete():
    for v, x in paths.PINNED["minecraft"].items():
        assert {"java", "fabric_api", "fabric_api_modrinth"} <= set(x), v
        assert ("geyser" in x) == ("geyser_build" in x), v
        assert ("viafabric" in x) == ("viafabric_modrinth" in x) and ("geyser" in x or "viafabric" not in x), v


def test_commands_for_older_games():
    assert lab.dialect("gamerule spawn_mobs false", OLD) == "gamerule doMobSpawning false"
    assert lab.dialect("gamerule spawn_mobs false", NEW) == "gamerule spawn_mobs false"
    assert lab.dialect("attribute Viewer minecraft:attack_damage base set 1", "1.21.1") == "attribute Viewer minecraft:generic.attack_damage base set 1"
    assert lab.dialect("attribute Viewer minecraft:attack_damage base set 1", OLD) == "attribute Viewer minecraft:attack_damage base set 1"
