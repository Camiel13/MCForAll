"""Putting a project inside another mod: `mcfa link`."""
import json
import re
import zipfile

import pytest

from mcforall import paths, project
from mcforall.cli import main
from mcforall.errors import McfaError
from mcforall.export import link

SOURCE = """from mcforall import behavior as b, fx, item, sound
m = Model('m')
m.bone('body', (0, 0, 0)).box(8, STONE).locator('top', (0, 8, 0))
m.clip('open', 1).mark('loot', 0.5)
mod.effect('kill', fx.Effect(fx.particles('star', burst=4)))
mod.sound('ding', sound.hit())
mod.entity('m', m, effects=[fx.loop(fx.aura(), 'top')], behavior=[b.on('used', flag='angry', sound=sound.hit())])
mod.item('2nd_medal' if False else 'medal', item.draw('R', R='#ff0000'))
"""


@pytest.fixture
def host(tmp_path, monkeypatch):
    """The folder of another mod. The runtime inside is only a few bytes, so that this needs no Gradle."""
    folder, jar = tmp_path / "host", tmp_path / "runtime.jar"
    folder.mkdir()
    jar.write_bytes(b"runtime")
    (folder / "build.gradle").write_text("plugins {}\n")
    monkeypatch.setattr(link, "_runtime", lambda: jar)
    yield folder
    paths.use()


def jars(host) -> dict:
    return {p.parent.parent.name: p for p in (host / "mcfa" / "libs").rglob("*.jar")}


def test_everything_that_the_other_mod_needs_is_in_one_folder(make, host):
    mod = make(SOURCE)
    first = link.link({mod.minecraft: mod}, host)
    assert first["added"] and (host / "build.gradle").read_text().count("mcfa/mcfa.gradle") == 1
    with zipfile.ZipFile(jars(host)["made"]) as z:
        about = json.loads(z.read("fabric.mod.json"))
        assert about["environment"] == "*" and about["depends"]["mcforall"] and {"mcforall/effects/kill.json", "mcforall/entities/m.json", "mcforall/bedrock/made.mcpack"} <= set(z.namelist())
    before = {p.relative_to(host): p.read_bytes() for p in host.rglob("*") if p.is_file()}
    assert not link.link({mod.minecraft: mod}, host)["added"]
    assert before == {p.relative_to(host): p.read_bytes() for p in host.rglob("*") if p.is_file()}


def test_a_change_gets_a_name_of_its_own(make, host):
    """Gradle and Loom keep what they saw under a name, so an old kill effect would stay."""
    mod = make(SOURCE)
    link.link({mod.minecraft: mod}, host)
    old = jars(host)
    changed = make(SOURCE.replace("burst=4", "burst=5"))
    link.link({changed.minecraft: changed}, host)
    new = jars(host)
    assert new["made"] != old["made"] and new["mcforall"] == old["mcforall"] and not old["made"].exists()
    assert len(list((host / "mcfa" / "libs").rglob("*.jar"))) == 2


def test_two_projects_in_one_mod(make, host):
    a = make(SOURCE)
    link.link({a.minecraft: a}, host)
    b = make(SOURCE)
    b.id = "other"
    link.link({b.minecraft: b}, host)
    assert set(jars(host)) == {"made", "other", "mcforall"} and (host / "build.gradle").read_text().count("mcfa.gradle") == 1
    assert {p.name for p in (host / "mcfa" / "java" / "mcfa").iterdir()} == {"Made.java", "Other.java"} and {p.name for p in (host / "mcfa").glob("*.md")} == {"made.md", "other.md"}


def test_the_names_are_those_of_the_project(make):
    text = link.names(make(SOURCE))
    found = dict(re.findall(r'String (\w+) = "(.*?)";', text))
    assert found == {"KILL": "made:kill", "M": "made:m", "MEDAL": "made:medal", "DING": "made:ding", "OPEN": "open", "LOOT": "loot", "ANGRY": "angry", "TOP": "top"}
    assert "class Made {" in text and link.class_name("my_2nd_fx") == "My2ndFx" and link.constant("2nd") == "_2ND"


def test_the_version_of_the_other_mod_decides(tmp_path, host):
    (host / "gradle.properties").write_text("loader_version=1\nminecraft_version = 1.21.4\n")
    assert link.game_of(host) == "1.21.4"
    (host / "gradle.properties").write_text("minecraft_version=26.2.1\n")
    assert link.game_of(host) == "26.2" and link.game_of(tmp_path) is None
    (host / "gradle.properties").write_text("minecraft_version=1.21.4\n")
    root = tmp_path / "fx"
    (root / "content").mkdir(parents=True)
    (root / "mcfa.toml").write_text('[project]\nid = "made"\nname = "Made"\nversion = "1.0.0"\nminecraft = "26.2"\n')
    (root / "content" / "a.py").write_text("from mcforall import fx, mod\nmod.effect('kill', fx.aura())\n")
    assert main(["link", str(host), "--project", str(root)]) == 0
    assert jars(host)["made"].name.endswith("+1.21.4.jar")
    (host / "gradle.properties").write_text("minecraft_version=1.12.2\n")
    assert main(["link", str(host), "--project", str(root)]) == 1


def test_a_build_file_in_kotlin(make, host):
    (host / "build.gradle").rename(host / "build.gradle.kts")
    mod = make(SOURCE)
    assert link.link({mod.minecraft: mod}, host)["added"] == 'apply(from = "mcfa/mcfa.gradle")'
    (host / "build.gradle.kts").unlink()
    with pytest.raises(McfaError, match="no build.gradle"):
        link.link({mod.minecraft: mod}, host)


def test_what_the_page_says_is_there(make):
    """The calls that the page of `mcfa link` names are in the Java class, and its example only has what this project has."""
    java = (paths.RUNTIME / "src/main/java/mcforall/api/Mcfa.java").read_text()
    calls = {*re.findall(r"Mcfa\.(\w+)", link.README), *re.findall(r"`\.(\w+)\(", link.README), "removeAmbient", "removeFog"}
    assert len(calls) > 12 and all(re.search(rf"\b{c}(\(| = )", java) for c in calls), calls
    assert "Fog" not in link.example(make(SOURCE)) and "Made.Effect.KILL" in link.example(make(SOURCE))
