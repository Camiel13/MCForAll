"""Puts what a project makes inside another mod, one with Java of its own that wants only a kill effect, a statue or a boss from here. `mcfa link <folder>` writes
everything to mcfa/ in the folder of that mod, which stays the only file to install and needs nothing of this tool to build.

    mcfa/libs/         the content and the runtime, as a small Maven repository
    mcfa/java/mcfa/    a class with the names of everything, so that javac finds a typing mistake
    mcfa/mcfa.gradle   what Gradle has to know; one line in build.gradle reads it
    mcfa/<id>.md       how the Java of that mod calls it
"""
import hashlib
import re
import shutil
from pathlib import Path

from .. import paths
from ..errors import McfaError
from ..project import Mod
from .bedrock import bedrock_files
from .build import _replace, _runtime, _same_hitboxes
from .files import json_bytes, zip_bytes
from .java import java_files, mod_json

FOLDER, GROUP, RUNTIME = "mcfa", "mcfa", "mcforall"
BUILDS = {"build.gradle": "apply from: 'mcfa/mcfa.gradle'", "build.gradle.kts": 'apply(from = "mcfa/mcfa.gradle")'}
GRADLE = """// Made by `mcfa link`, which writes it again: change nothing here.
// Adds what is in libs/ to this mod, inside its jar, and the names in java/ to its source.
def wanted = findProperty('minecraft_version')?.toString()
def mod = configurations.findByName('modImplementation') ? 'modImplementation' : 'implementation'
repositories {
	exclusiveContent {
		forRepository {
			maven {
				url = "$projectDir/mcfa/libs"
				metadataSources { artifact() }
			}
		}
		filter { includeGroup 'mcfa' }
	}
}
new File(projectDir, 'mcfa/libs/mcfa').listFiles().findAll { it.directory }.sort { it.name }.each { thing ->
	def made = thing.listFiles().findAll { it.directory }.collectEntries { [it.name.substring(it.name.lastIndexOf('+') + 1), it.name] }
	def game = !wanted && made.size() == 1 ? made.keySet().first() : made.keySet().find { it == wanted }
	game = game ?: made.keySet().find { it.count('.') == 1 && wanted?.startsWith(it + '.') }     // 26.2 is also for 26.2.1
	if (!game) throw new GradleException("$thing.name was linked for Minecraft ${made.keySet().sort().join(', ')}, and this mod is for ${wanted ?: 'a version that minecraft_version in gradle.properties does not say'}: run `mcfa link` again")
	dependencies.add(mod, "mcfa:$thing.name:${made[game]}")
	dependencies.add('include', "mcfa:$thing.name:${made[game]}")
}
sourceSets.main.java.srcDir "$projectDir/mcfa/java"
"""
README = """# {name}

Made with MCForAll, for this mod to use. `mcfa link` writes this folder: change nothing here, and keep it in git. After a change in {name}, run
`mcfa link <the folder of this mod>` again in that project.

Everything is inside the jar of this mod. `mcfa.{java}` holds the names, `mcforall.api.Mcfa` does the work, on the server:

```java
{example}
```

- `Mcfa.effect(name)`: then `.by(killer)`, `.scale(2)`, `.toward(way)`, `.only(player)`, and `.play(level, place)`, `.play(entity)` or `.follow(entity, seconds)`
- `Mcfa.spawn(name, level, place, yaw)`, `Mcfa.play(entity, clip)`, `Mcfa.flag(entity, flag, true)`, `Mcfa.locator(entity, name)`, `Mcfa.id(entity)`
- `Mcfa.item(name, count, level)`, `Mcfa.id(stack)`, `Mcfa.sound(name, level, place, volume, pitch)`
- `Mcfa.ambient(...)` and `Mcfa.fog(...)` stay at a place until `removeAmbient` and `removeFog`
- `Mcfa.MARK.register((entity, clip, mark) -> ...)`: when a clip comes to a mark

Java players with this mod see everything. Those without it see effects as particles of the game in about the same color; for creatures and scenery they need the mod.
Bedrock players get everything through Geyser on the server.
"""


def target(folder: Path) -> Path:
    """The build file of the other mod."""
    for name in BUILDS:
        if (folder / name).is_file():
            return folder / name
    raise McfaError("link", f"{folder} has no build.gradle", "give the folder of a Fabric mod that is built with Gradle. For a mod without Java of its own: `mcfa build`")


def game_of(folder: Path) -> "str | None":
    """The version of the game that the other mod is for, when its gradle.properties says so."""
    file = folder / "gradle.properties"
    found = re.search(r"^\s*minecraft_version\s*[=:]\s*(\S+)", file.read_text(encoding="utf-8"), re.M) if file.is_file() else None
    if not found:
        return None
    known = paths.PINNED["minecraft"]
    return found[1] if found[1] in known else next((v for v in known if v.count(".") == 1 and found[1].startswith(v + ".")), found[1])


def link(games: "dict[str, Mod]", folder: Path) -> dict:
    """Write the folder mcfa/ of the other mod: the content for every version in `games`, each with its runtime. Says what is new in its build file."""
    build, out = target(folder), folder / FOLDER
    libs, jars, mod = out / "libs" / GROUP, {}, next(iter(games.values()))
    for game, m in games.items():
        paths.use(game)
        runtime = _runtime().read_bytes()
        _same_hitboxes(m)
        paths.use(game)
        pack, _ = bedrock_files(m)
        content = {**java_files(m), f"mcforall/bedrock/{m.id}.mcpack": zip_bytes(pack), "fabric.mod.json": json_bytes(mod_json(m, "*", ()), compact=False)}
        jars[game] = {m.id: (m.version, zip_bytes(content)), RUNTIME: (paths.TOOL_VERSION, runtime)}
    written = []
    for name in (mod.id, RUNTIME):
        keep = {}
        for game, made in jars.items():
            version, data = made[name]
            # What is inside is part of the version: Gradle and Loom keep what they have seen under a name
            v = f"{version.partition('+')[0]}-{hashlib.sha256(data).hexdigest()[:8]}+{game}"
            keep[v] = data
        for old in (libs / name).glob("*+*"):
            if old.name not in keep and (name == mod.id or old.name.rpartition("+")[2] in jars):
                shutil.rmtree(old)
        for v, data in keep.items():
            file = libs / name / v / f"{name}-{v}.jar"
            file.parent.mkdir(parents=True, exist_ok=True)
            _replace(file, data)
            written.append(file)
    java = out / "java" / "mcfa" / f"{class_name(mod.id)}.java"
    java.parent.mkdir(parents=True, exist_ok=True)
    _replace(java, names(mod).encode())
    _replace(out / "mcfa.gradle", GRADLE.encode())
    about = out / f"{mod.id}.md"
    _replace(about, README.format(name=mod.name, java=class_name(mod.id), example=example(mod)).encode())
    line, text = BUILDS[build.name], build.read_text(encoding="utf-8")
    added = "mcfa/mcfa.gradle" not in text
    if added:
        build.write_text(text.rstrip("\n") + f"\n\n{line}\n", encoding="utf-8")
    return {"folder": out, "jars": written, "names": java, "about": about, "build_file": build, "added": line if added else None}


def class_name(id: str) -> str:
    return "".join(w[:1].upper() + w[1:] for w in id.split("_"))


def _groups(mod: Mod) -> dict[str, tuple[str, dict[str, str]]]:
    """Per kind: what it says in Java, and the names. What only belongs to a creature, such as an effect without a name of its own, stays out."""
    models, creatures = [e.model for e in mod.entities.values()], list(mod.entities.values())
    whole = {kind: {n: f"{mod.id}:{n}" for n in all if n not in inner} for kind, all, inner in
             (("Effect", mod.effects, mod.inner), ("Entity", mod.entities, ()), ("Item", mod.items, ()), ("Block", mod.blocks, ()), ("Sound", mod.sounds, mod.inner_sounds), ("Fog", mod.fogs, ()), ("Status", mod.statuses, ()), ("Enchantment", mod.enchantments, ()), ("Menu", mod.menus, ()), ("Music", mod.pieces, ()))}
    from ..model import ir
    parts = {"Clip": {c for m in models for c in m.clips}, "Mark": {n for m in models for c in m.clips.values() for n in c.marks},
             "Flag": {f for e in creatures for f in (*ir.flags(e), *ir.states(e))}, "Locator": {n for m in models for b in m.bones for n in b.locators}}
    return {**whole, **{kind: {n: n for n in sorted(found)} for kind, found in parts.items()}}


def names(mod: Mod) -> str:
    """The Java class with the names."""
    lines = ["package mcfa;", "", f"/** The names of what is in {mod.name.replace('*/', '')}. Made by `mcfa link`: change nothing here. */", f"public final class {class_name(mod.id)} {{",
             f"    private {class_name(mod.id)}() {{}}"]
    for kind, found in _groups(mod).items():
        if found:
            lines += ["", f"    public static final class {kind} {{", *(f'        public static final String {constant(n)} = "{value}";' for n, value in found.items()), "    }"]
    return "\n".join([*lines, "}", ""])


def constant(name: str) -> str:
    out = re.sub(r"\W", "_", name).upper()
    return f"_{out}" if out[0].isdigit() else out


def example(mod: Mod) -> str:
    """One line for each kind of thing that this project really has."""
    java, groups = class_name(mod.id), _groups(mod)
    say = {"Effect": "Mcfa.effect({}).by(killer).play(victim);", "Entity": "Mob it = Mcfa.spawn({}, level, place, 0);", "Item": "player.getInventory().add(Mcfa.item({}, 1, level));",
           "Block": "level.setBlockAndUpdate(place, Mcfa.block({}).defaultBlockState());",
           "Menu": "Mcfa.menu({}, player);",
           "Music": "Mcfa.music({}, player);",
           "Fog": 'Mcfa.fog({}, level, "zone", from, to);', "Sound": "Mcfa.sound({}, level, place, 1, 1);"}
    return "\n".join(text.format(f"{java}.{kind}.{constant(next(iter(groups[kind])))}") for kind, text in say.items() if groups[kind])
