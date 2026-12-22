"""What ends up in the jar and the Bedrock pack."""
import io
import json
import zipfile

import numpy as np
import pytest
from PIL import Image

from conftest import each
from mcforall import paths, project
from mcforall.errors import McfaError
from mcforall.export.bedrock import LOCK, pack_files
from mcforall.export.build import build
from mcforall.export.java import java_files

FILES = ("client", "server", "mcpack")


def opened(data: bytes) -> dict[str, bytes]:
    z = zipfile.ZipFile(io.BytesIO(data))
    assert z.testzip() is None
    return {n: z.read(n) for n in z.namelist()}


def test_building_twice_gives_the_same_bytes(probe_root):
    first = build(project.load(probe_root))
    data = [first[k].read_bytes() for k in FILES]
    for k in FILES:
        first[k].unlink()
    second = build(project.load(probe_root))
    assert [second[k].read_bytes() for k in FILES] == data
    assert first["pack_version"] == second["pack_version"] == [1, 0, 1]


def test_pack_version_goes_up_with_every_change(probe_root):
    content = probe_root / "content" / "probe.py"
    original = content.read_text()
    versions = [build(project.load(probe_root))["pack_version"]]
    for text in (original.replace("#d8443c", "#d8443d"), original, original):
        content.write_text(text)
        versions.append(build(project.load(probe_root))["pack_version"])
    assert versions == [[1, 0, 1], [1, 0, 2], [1, 0, 3], [1, 0, 3]]  # also up when a change is undone
    pack = opened(build(project.load(probe_root))["mcpack"].read_bytes())
    manifest = json.loads(pack["manifest.json"])
    assert manifest["header"]["version"] == manifest["modules"][0]["version"] == [1, 0, 3]
    assert json.loads((probe_root / LOCK).read_text())["version"] == [1, 0, 3]


def test_java_and_bedrock_get_the_same_model(probe):
    java, bedrock = java_files(probe), pack_files(probe)
    assert java["assets/probe/textures/entity/probe.png"] == bedrock["textures/entity/probe/probe.png"]
    rig = json.loads(java["mcforall/entities/probe.json"])["rig"]
    clip = json.loads(bedrock["animations/probe.animation.json"])["animations"]["animation.probe.probe.turn"]
    assert "q.property('probe:pose')" in clip["anim_time_update"]
    names = [b[0] for b in rig["bones"]]
    for bone, channel, flat in rig["clips"][0]["tracks"]:
        keys = clip["bones"][names[bone]][("rotation", "position", "scale")[channel]]
        assert {float(t): v for t, v in keys.items()} == {flat[i]: flat[i + 1:i + 4] for i in range(0, len(flat), 4)}


def test_java_draws_the_faces_of_the_model(probe):
    """The faces that the runtime draws are those of the geometry file that Bedrock draws, and look outward."""
    faces = json.loads(java_files(probe)["mcforall/models/probe.json"])["faces"]
    geometry = json.loads(pack_files(probe)["models/entity/probe.geo.json"])["minecraft:geometry"][0]
    w, h = (geometry["description"][k] for k in ("texture_width", "texture_height"))
    wanted = [(i, uv["uv"], uv["uv_size"]) for i, b in enumerate(geometry["bones"]) for c in b.get("cubes", []) for uv in c["uv"].values()]
    assert len(faces) == len(wanted)
    for (bone, _, *n), (i, (u, v), (du, dv)) in zip(faces, wanted):
        assert bone == i and n[15:] == pytest.approx([u / w, v / h, (u + du) / w, (v + dv) / h], abs=1e-5)
        a, below, _, right, normal = (np.array(n[k:k + 3]) * (1, 1, -1) for k in range(0, 15, 3))     # the game mirrors z
        assert np.dot(np.cross(below - a, right - a), normal) > 0


def test_client_and_server_files(probe_root):
    out = build(project.load(probe_root))
    client, server = (opened(out[k].read_bytes()) for k in ("client", "server"))
    about = {k: json.loads(jar["fabric.mod.json"]) for k, jar in (("client", client), ("server", server))}
    for side, jar in (("client", client), ("server", server)):
        assert about[side]["environment"] == side
        assert [n["file"] for n in about[side]["jars"]] == ["META-INF/jars/runtime.jar"]
        assert sorted(n for n in jar if n.endswith(".jar")) == ["META-INF/jars/runtime.jar"]
        assert about[side]["depends"]["mcforall"]
    assert server["mcforall/bedrock/probe.mcpack"] == out["mcpack"].read_bytes()
    assert not any(n.endswith(".mcpack") for n in client)
    assert client["mcforall/entities/probe.json"] == server["mcforall/entities/probe.json"]


def test_definition(probe):
    d = json.loads(java_files(probe)["mcforall/entities/probe.json"])
    assert (d["id"], d["width"], d["height"], d["default_clip"]) == ("probe:probe", 1, 1.25, "turn")
    assert d["seats"] == ["seat"] and d["rig"]["locators"]["seat"] == ["body", [0, 20, 0]]
    assert [(c["name"], c["length"], c["loop"]) for c in d["rig"]["clips"]] == [("turn", 6, "loop")]
    assert [b[:2] for b in d["rig"]["bones"]] == [["body", -1], ["arm", 0]]
    assert d["reach"] > 0.3 and d["glowing"] == [] and d["flags"] == [] and d["visible_when"] == {}


def test_visibility_flags_exported_to_java_and_bedrock(make):
    src = """
m = Model('m')
body = m.bone('body')
body.box((4, 4, 4), STONE)
saddle = body.bone('left_saddle', (2, 2, 0), visible_when='saddled')
saddle.box((1, 2, 2), mat.glow(STONE), center=(2, 2, 0))
saddle.bone('left_stirrup', (2, 1, 0)).box((1, 1, 1), STONE, center=(2, 1, 0))
m.mirror(saddle)
body.bone('mane', (0, 3, 0), visible_when='!saddled').box((2, 1, 2), STONE, center=(0, 3, 0))
mod.entity('m', m)
"""
    mod = make(src)
    d = json.loads(java_files(mod)["mcforall/entities/m.json"])
    assert d["flags"] == ["saddled"]
    assert d["visible_when"] == {
        "left_saddle": "saddled",
        "left_stirrup": "saddled",
        "right_saddle": "saddled",
        "right_stirrup": "saddled",
        "mane": "!saddled",
    }
    pack = pack_files(mod)
    rc = json.loads(pack["render_controllers/m.render_controllers.json"])["render_controllers"]
    assert rc["controller.render.made.m"]["part_visibility"] == [
        {"*": True},
        {"left_saddle": "q.property('made:saddled')"},
        {"left_stirrup": "q.property('made:saddled')"},
        {"right_saddle": "q.property('made:saddled')"},
        {"right_stirrup": "q.property('made:saddled')"},
        {"mane": "!q.property('made:saddled')"},
    ]
    assert rc["controller.render.made.m_glow_steady"]["part_visibility"] == [
        {"*": False},
        {"left_saddle": "q.property('made:saddled')"},
        {"right_saddle": "q.property('made:saddled')"},
    ]


CREATURE = """
m = Model('m')
a = m.bone('a', light='heart')
a.box((1, 1, 1), mat.glow(STONE))
b = a.bone('b', (0, 1, 0))
b.box((1, 1, 1), STONE, center=(0, 2, 0))
eye = m.bone('eye')
eye.box((1, 1, 1), mat.glow(STONE), center=(0, 4, 0))
m.clip('idle', 1, loop=True).rotate('a', {0: (0, 0, 0)}).light('heart', {0: 0.5, 0.5: 2, 1: 0.5})
m.clip('walk', 1, loop=True, speed=2).rotate('a', {0: (0, 0, 0)})
m.clip('hit', 1, look=0.2).rotate('a', {0: (0, 0, 0)})
mod.entity('m', m, look=[a, b])
mod.entity('still', Model('x').bone('a').box((1, 1, 1), STONE).model)
"""


def test_movement_look_and_light(make):
    d = json.loads(java_files(make(CREATURE))["mcforall/entities/m.json"])
    assert d["moves"] == {"idle": "idle", "walk": "walk"} and d["default_clip"] == "idle"
    assert d["look"]["bones"] == [["a", 0.3333], ["b", 0.6667]]
    assert d["glowing"] == ["a", "eye"]
    assert d["rig"]["clips"][0]["lights"]["heart"][:2] == [0, 0.5]
    assert [c["speed"] for c in d["rig"]["clips"]] == [0, 2, 0] and d["rig"]["clips"][2]["look"] == 0.2


def test_bedrock_references_exist(make):
    pack = pack_files(make(CREATURE))
    files = {n: json.loads(d) for n, d in pack.items() if n.endswith(".json")}
    for name in ("m", "still"):
        d = files[f"entity/{name}.entity.json"]["minecraft:client_entity"]["description"]
        assert d["identifier"] == f"made:{name}"
        assert d["geometry"]["default"] == files[f"models/entity/{name}.geo.json"]["minecraft:geometry"][0]["description"]["identifier"]
        made = files[f"render_controllers/{name}.render_controllers.json"]["render_controllers"]
        assert set(d["render_controllers"]) == set(made)
        for c in made.values():
            wanted = [t for a in c.get("arrays", {}).get("textures", {}).values() for t in a] or c["textures"]
            assert all(t.removeprefix("Texture.") in d["textures"] for t in wanted)
            assert all(m.removeprefix("Material.") in d["materials"] for row in c["materials"] for m in row.values())
        assert all(f"{t}.png" in pack for t in d["textures"].values())
    d = files["entity/m.entity.json"]["minecraft:client_entity"]["description"]
    assert len(d["render_controllers"]) == 3                    # the body, the changing light and the steady one
    controllers = files["animation_controllers/m.animation_controllers.json"]["animation_controllers"]
    assert set(d["animations"].values()) == {*files["animations/m.animation.json"]["animations"], *controllers}
    assert set(d["scripts"]["animate"]) <= set(d["animations"])
    for machine in controllers.values():
        for s in machine["states"].values():
            assert all(a in d["animations"] for a in s.get("animations", []))
            assert all(target in machine["states"] for t in s["transitions"] for target in t)
    still = files["entity/still.entity.json"]["minecraft:client_entity"]["description"]
    assert "animations" not in still and still["render_controllers"] == ["controller.render.made.still"]


def test_mirrored_faces_run_backwards(make):
    """A negative width in the geometry file reads the same texels from the other side."""
    m = make("m = Model('m')\nl = m.bone('left_a', (4, 0, 0))\nl.box((2, 3, 1), STONE, center=(5, 2, 0))\nm.mirror(l)\nmod.entity('m', m)")
    left, right = json.loads(pack_files(m)["models/entity/m.geo.json"])["minecraft:geometry"][0]["bones"]
    (u, v), (w, h) = left["cubes"][0]["uv"]["north"].values()
    assert right["cubes"][0]["uv"]["north"] == {"uv": [u + w, v], "uv_size": [-w, h]}


def test_build_needs_the_runtime(probe, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "runtime_jar", lambda: tmp_path / "none.jar")
    with pytest.raises(project.McfaError, match="gradlew build"):
        build(probe)


def test_old_versions_leave_dist(probe_root):
    build(project.load(probe_root))
    toml = probe_root / "mcfa.toml"
    toml.write_text(toml.read_text().replace("0.1.0", "0.2.0"))
    build(project.load(probe_root))
    assert sorted(p.name for p in (probe_root / "dist").iterdir()) == ["probe-0.2.0+26.2-client.jar", "probe-0.2.0+26.2-server.jar", "probe-0.2.0.mcpack"]


@each("old, new, text", [
    ('id = "probe"', 'id = "Pro be"', "is not allowed"),
    ('id = "probe"', "", "'id' is missing"),
    ('"standard"', '"huge"', "unknown level"),
    ("[project]", "[project", "mcfa.toml"),
])
def test_mistakes_in_the_project_file(probe_root, old, new, text):
    toml = probe_root / "mcfa.toml"
    toml.write_text((paths.TOOL_ROOT / "tests" / "probe" / "mcfa.toml").read_text().replace(old, new))
    with pytest.raises(project.McfaError, match=text.replace("[", r"\[")):
        project.load(probe_root)


def _mod_jar(path, id, minecraft, license="MIT"):
    about = {"schemaVersion": 1, "id": id, "version": "1.0.0", "name": id, "license": license, "depends": {"minecraft": minecraft},
             "contact": {"sources": f"https://example.org/{id}"}}
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("fabric.mod.json"), json.dumps(about))                # without the time of now: a download is the same file the next time
    return path


@pytest.fixture
def others(monkeypatch, tmp_path):
    """Stand-ins for the mods that are downloaded."""
    from mcforall import download
    names = {paths.VERSIONS["fabric_api_modrinth"]: "fabric-api", paths.VERSIONS["floodgate_modrinth"]: "floodgate", paths.VERSIONS["geyser_with"][0]: "viafabric"}

    def modrinth(id):
        name = names.get(id, "fabric-api")
        return _mod_jar(tmp_path / "mods" / f"{name}.jar", name, "*", "GPL-3.0" if name == "viafabric" else "MIT")
    monkeypatch.setattr(download, "modrinth", modrinth)
    monkeypatch.setattr(download, "helper", lambda i: _mod_jar(tmp_path / "mods" / "cloud.jar", "cloud", "*") if ":" in i else modrinth(i))
    monkeypatch.setattr(download, "geyser", lambda: _mod_jar(tmp_path / "mods" / "Geyser.jar", "geyser-fabric", "~26.3"))


def test_whole_files_need_nothing_else(probe, others):
    out = build(probe, whole=True)
    inside = {}
    for side in ("client", "server"):
        with zipfile.ZipFile(out[side]) as z:
            names = [j["file"] for j in json.loads(z.read("fabric.mod.json"))["jars"]]
            assert set(names) <= set(z.namelist())
            inside[side] = {n.rsplit("/", 1)[1] for n in names}
            text = z.read("included-mods.txt").decode()
            assert "fabric-api 1.0.0" in text and "https://example.org/fabric-api" in text
            assert ("GPL-3.0.txt" in z.namelist()) == (side == "server")
            if side == "server":
                with zipfile.ZipFile(io.BytesIO(z.read("META-INF/jars/Geyser-for-26.2.jar"))) as g:
                    assert json.loads(g.read("fabric.mod.json"))["depends"]["minecraft"] == "~26.2"
    assert inside == {"client": {"runtime.jar", "fabric-api.jar"},
                      "server": {"runtime.jar", "fabric-api.jar", "Geyser-for-26.2.jar", "floodgate.jar", "viafabric.jar", "cloud.jar"}}
    first = out["server"].read_bytes()
    assert build(probe, whole=True)["server"].read_bytes() == first


def test_old_versions_bring_no_geyser(probe_root, others):
    from mcforall.export import bundle
    project.load(probe_root, minecraft="1.21.4")
    try:
        assert [p.name for p in bundle.mods("server")] == ["fabric-api.jar"] == [p.name for p in bundle.mods("client")]
    finally:
        paths.use()


def test_the_lab_does_not_touch_dist(probe, others):
    from mcforall.export.build import LAB
    whole = build(probe, whole=True)["server"]
    before = whole.read_bytes()
    small = build(probe, LAB)["server"]
    assert small.parent == probe.root / ".mcfa" / "lab" and whole.read_bytes() == before and small.stat().st_size < whole.stat().st_size


def test_no_bundle_when_the_project_says_so(probe_root):
    toml = probe_root / "mcfa.toml"
    assert project.load(probe_root).bundle
    toml.write_text(toml.read_text() + "bundle = false\n")
    assert not project.load(probe_root).bundle


def test_a_skin_with_one_face_shows_from_both_sides(make):
    """The runtime leaves out a face marked with 1 when it looks away from the eye, because its other side is drawn there."""
    m = make("""
m = Model("m")
m.bone("one").box((8, 0, 8), {"up": STONE}, center=(0, 4, 0))
m.bone("two").box((8, 0, 8), STONE, center=(0, 8, 0))
m.bone("block").box((8, 2, 8), STONE, center=(0, 12, 0))
mod.entity("m", m)""")
    faces = json.loads(java_files(m)["mcforall/models/m.json"])["faces"]
    marked = {bone: [f[1] for f in faces if f[0] == bone] for bone in range(3)}
    assert marked == {0: [0], 1: [1, 1], 2: [0] * 6}


def test_a_mod_says_what_it_is(probe_root):
    """In the list of mods on Java, and of packs on Bedrock."""
    toml = probe_root / "mcfa.toml"
    plain = opened(build(project.load(probe_root))["client"].read_bytes())
    assert "authors" not in json.loads(plain["fabric.mod.json"]) and json.loads(plain["fabric.mod.json"])["icon"] in plain      # its first entity
    toml.write_text(toml.read_text() + 'description = "It walks"\nauthors = ["Somebody", "Else"]\nlicense = "MIT"\nsource = "https://example.org"\nicon = "my.png"\n')
    with pytest.raises(McfaError, match="my.png"):
        build(project.load(probe_root))
    Image.new("RGB", (64, 64), "#336699").save(probe_root / "my.png")
    made = build(project.load(probe_root))
    client, pack = (opened(made[k].read_bytes()) for k in ("client", "mcpack"))
    about = json.loads(client["fabric.mod.json"])
    assert (about["description"], about["authors"], about["license"], about["contact"]) == ("It walks", ["Somebody", "Else"], "MIT", {"sources": "https://example.org"})
    assert json.loads(pack["manifest.json"])["header"]["description"] == "It walks"
    assert client[about["icon"]] == pack["pack_icon.png"] and Image.open(io.BytesIO(pack["pack_icon.png"])).getpixel((5, 5)) == (0x33, 0x66, 0x99, 255)


@each("line, text", [('naem = "x"', "did you mean name"), ("description = 3", 'description = "..."'), ('icon = "nobody"', "nobody")])
def test_mistakes_in_mcfa_toml(probe_root, line, text):
    toml = probe_root / "mcfa.toml"
    toml.write_text((paths.TOOL_ROOT / "tests" / "probe" / "mcfa.toml").read_text() + line + "\n")
    with pytest.raises(McfaError) as e:
        build(project.load(probe_root))
    assert text in str(e.value)
