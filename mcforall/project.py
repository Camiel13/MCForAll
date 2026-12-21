"""A project on disk: mcfa.toml plus content/*.py, loaded into a Mod."""
import re
import sys
import tomllib
import types
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

from . import paths
from .errors import McfaError
from .model.ir import Detail, Entity, Look

MOVES = ("idle", "walk", "fly", "hover")

_active: list["Mod"] = []


@dataclass
class SoundEntry:
    """Variants of one sound, of which the game picks one each time. distance: how far it carries, in blocks."""
    variants: list
    distance: int
    volume: float


@dataclass
class Fog:
    """How the air looks inside a zone. start, end: blocks from the eye where the fog begins and where it hides all."""
    color: str
    start: float
    end: float
    blend: float
    mist: "str | None"


class Mod:
    """Everything one mod contains. Content files use the ready-made `mod` object."""

    def __init__(self, id: str, name: str, version: str, detail: Detail = Detail.STANDARD, root: Path | None = None):
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", id):
            raise McfaError("mcfa.toml", f"id {id!r} is not allowed", "use 2 to 64 lowercase letters, digits and _, starting with a letter")
        if id in ("minecraft", "mcforall"):
            raise McfaError("mcfa.toml", f"id {id!r} is taken", "choose another id")
        if not re.fullmatch(r"\d+\.\d+\.\d+([-+][0-9A-Za-z.+-]+)?", version):
            raise McfaError("mcfa.toml", f"version {version!r} is not allowed", 'use three numbers, for example "0.1.0"')
        self.id, self.name, self.version, self.detail, self.root = id, name, version, detail, root
        self.minecraft = paths.PINNED["default"]
        self.bundle = True                             # `mcfa build` puts Fabric API, Geyser and so on inside
        self.entities: dict[str, Entity] = {}
        self.effects: dict = {}
        self.sounds: dict[str, SoundEntry] = {}
        self.fogs: dict[str, Fog] = {}
        self.inner: set[str] = set()                   # effects that belong to something else, such as the halo of a light

    def cache(self, name: str) -> "Path | None":
        """A folder for results that are slow to make again."""
        return self.root / ".mcfa" / name if self.root else None

    def sound(self, name: str, *variants, distance: int = 32, volume: float = 1.0) -> str:
        """Add a sound, made with `sound.roar(...)` and others or read with `sound.from_file`. With more variants the game
        picks one each time. distance: how far it carries in blocks. Returns the name, to use in clips and effects."""
        from .sound import Sound
        where = f"sound {name!r}"
        self._name(where, name, self.sounds)
        if not variants or not all(isinstance(v, Sound) for v in variants):
            raise McfaError(where, "it needs at least one sound", 'write for example mod.sound("roar", sound.roar())')
        self.sounds[name] = SoundEntry(list(variants), int(distance), float(volume))
        return name

    def effect(self, name: str, effect) -> str:
        """Add an effect, such as `fx.explosion(...)` or your own `fx.Effect([...])`. Plays with `/mcfa effect <mod id>:<name>`,
        from a clip with `clip.effect(name, locator)`, or from Java with `Effects.play`. Returns the name."""
        from .fx import Effect
        where = f"effect {name!r}"
        self._name(where, name, self.effects)
        if not isinstance(effect, Effect):
            raise McfaError(where, f"{effect!r} is not an effect", "use fx.explosion(...), fx.fire_breath(...) or fx.Effect([...])")
        self.effects[name] = effect
        return name

    def fog(self, name: str, color: str = "#aab4bb", start: float = 0.0, end: float = 24.0, blend: float = 1.5, mist=None) -> str:
        """Add a kind of fog for zones. Put it in the world with `/mcfa fog place <zone name> <mod id>:<name> <from> <to>`, or
        around a creature with `effects=[fx.fog_around(name, radius=12)]`. Whoever is inside sees it.

        color: of the air and the sky. start, end: blocks from the eye where the fog begins, and where you see nothing else.
        blend: seconds to change when you walk in or out. mist: an effect such as `fx.mist()` that drifts over the floor of
        the zone. Returns the name.
        """
        from .fx.effect import _rgba
        where = f"fog {name!r}"
        self._name(where, name, self.fogs)
        _rgba(where, color)
        if not 0 <= start < end:
            raise McfaError(where, f"start {start} and end {end} are not possible", "start has to be 0 or more, and end further away")
        if not 0 <= blend <= 20:
            raise McfaError(where, f"blend {blend} is not possible", "use 0 to 20 seconds")
        if mist is not None and not isinstance(mist, str):
            mist = self._inner_effect(f"{name}_mist", mist)
        self.fogs[name] = Fog(color, float(start), float(end), float(blend), mist)
        return name

    @staticmethod
    def _name(where, name, taken):
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
            raise McfaError(where, "the name is not allowed", "use lowercase letters, digits and _")
        if name in taken:
            raise McfaError(where, "it exists twice", "give every one its own name")

    def entity(self, name: str, model, width: float = 0.9, height: float = 0.9, health: float = 20, speed: float = 0.25,
               default_clip: str | None = None, seats=(), moves: dict | None = None, look=None, behavior=(), hitboxes=(),
               on_death=None, effects=()) -> Entity:
        """Add a living entity that players can summon as `<mod id>:<name>`.

        width, height: hitbox in blocks. speed: walking speed (0.25 is a pig). default_clip: plays when nothing else does
        (default: the first looping clip). seats: names of locators where passengers sit. moves: clips for "idle", "walk",
        "fly" and "hover" (default: the looping clips with those names). look: bones that turn the head towards a target,
        from neck to head, such as `[*neck, head]`. behavior: list from mcforall.behavior, such as `[wander(), melee("bite")]`
        (default: walking around). hitboxes: `behavior.hitbox(...)` for parts such as the head. on_death: an effect (a name
        or fx.explosion(...)) when it is gone. effects: lights, effects and fog that it always has, such as
        `[fx.light("lantern"), fx.loop("steam", "vent"), fx.fog_around("smoke")]`. Clips called "hurt" and "death" play by themselves.
        """
        from .fx.attached import Around, Attached
        where = f"entity {name!r}"
        self._name(where, name, self.entities)
        baked = model.bake()
        if default_clip is None:
            default_clip = next((c.name for c in baked.clips.values() if c.loop == "loop"), None)
        if on_death is not None and not isinstance(on_death, str):
            on_death = self._inner_effect(f"{name}_death", on_death)
        attached, fogs = [], []
        for i, a in enumerate(effects):
            if isinstance(a, Around):
                fogs.append(a)
            elif isinstance(a, Attached):
                inline = a.effect is not None and not isinstance(a.effect, str)
                attached.append(replace(a, effect=self._inner_effect(f"{name}_{a.at}_{i}", a.effect)) if inline else a)
            else:
                raise McfaError(where, f"effects: {a!r} is not something it can carry", "use fx.light(...), fx.loop(...) or fx.fog_around(...)")
        behavior = [self._behavior(name, i, b) for i, b in enumerate(behavior)]
        self.entities[name] = Entity(name, baked, float(width), float(height), float(health), float(speed), default_clip,
                                     [seats] if isinstance(seats, str) else list(seats),
                                     self._moves(where, baked, moves), _look(where, baked, look), list(behavior),
                                     _parts(where, baked, hitboxes), on_death,
                                     "hurt" if "hurt" in baked.clips else None, "death" if "death" in baked.clips else None, attached, fogs)
        return self.entities[name]

    def scenery(self, name: str, model, width: float = 1.0, height: float = 1.0, solid=False, default_clip: "str | None" = None, effects=()) -> Entity:
        """Add something that only stands there: a furnace, a lamp, a statue, a floating rune. It has clips, flags, lights,
        effects and fog like an entity, but nobody can hit it, push it, aim at it or set it on fire; it has no health and does
        not move. Put it in the world with `/mcfa place <mod id>:<name>`, and take it away with `/mcfa remove`.

        width, height: of the picture, in blocks. solid: False to walk through it, True to fill the blocks of width x height
        with invisible barriers, or (wide, high, deep) in blocks; wide is from left to right as you look at its front.
        default_clip, effects: as in mod.entity.
        """
        where = f"scenery {name!r}"
        if solid is True:
            solid = (max(1, round(width)), max(1, round(height)), max(1, round(width)))
        if solid and (len(solid) != 3 or not all(isinstance(v, int) and 1 <= v <= 8 for v in solid)):
            raise McfaError(where, f"solid={solid!r} is not possible", "use True, False or (wide, high, deep) in whole blocks, 1 to 8 each")
        e = self.entity(name, model, width, height, health=1, speed=0, default_clip=default_clip, effects=effects)
        e.scenery, e.solid, e.hurt_clip, e.death_clip = True, tuple(solid) if solid else None, None, None
        return e

    def _inner_effect(self, name: str, effect) -> str:
        self.inner.add(name)
        return self.effect(name, effect)

    def _behavior(self, entity: str, i: int, b):
        """Effects that a behavior was given get a name, and names of this mod get its id."""
        params = dict(getattr(b, "params", {}))
        for key in getattr(b, "effects", ()):
            if params.get(key) is not None and not isinstance(params[key], str):
                params[key] = self._inner_effect(f"{entity}_{key}_{i}", params[key])
        for key in (*getattr(b, "effects", ()), *getattr(b, "entities", ())):
            if params.get(key) and ":" not in params[key]:
                params[key] = f"{self.id}:{params[key]}"
        return replace(b, params=params) if params else b

    @staticmethod
    def _moves(where, model, moves):
        out = {n: n for n in MOVES if n in model.clips and model.clips[n].loop == "loop"} | dict(moves or {})
        for name, clip in out.items():
            if name not in MOVES:
                raise McfaError(where, f"there is no way of moving called {name!r}", f"use {', '.join(MOVES)}")
            if clip not in model.clips or model.clips[clip].loop != "loop":
                raise McfaError(where, f"{clip!r} for {name!r} is not a looping clip of the model", "make it with loop=True")
        return out


def _look(where, model, look) -> Look | None:
    if look is None:
        return None
    if isinstance(look, Look):
        return look
    names = [getattr(b, "name", b) for b in ([look] if isinstance(look, str) or hasattr(look, "cubes") else look)]
    known = {b.name for b in model.bones}
    for n in names:
        if n not in known:
            raise McfaError(where, f"look: there is no bone {n!r}", "use bones of this model, from neck to head")
    # The head turns more than the bones before it
    share = [1.0] * (len(names) - 1) + [2.0]
    return Look([(n, round(w / sum(share), 4)) for n, w in zip(names, share)])


def _parts(where, model, hitboxes) -> list:
    """Each hitbox bone with the boxes below it that no other hitbox has, measured at rest."""
    from .model.ir import Part
    known = {b.name: b for b in model.bones}
    taken = {n for h in hitboxes for n in h.bones}
    children = {}
    for b in model.bones:
        children.setdefault(b.parent, []).append(b.name)
    out = []
    for h in hitboxes:
        for start in h.bones:
            if start not in known:
                raise McfaError(where, f"hitbox {h.name!r}: there is no bone {start!r}", "use bones of this model")
            corners, todo = [], [start]
            while todo:
                b = known[todo.pop()]
                for c in b.cubes:
                    corners += [[o - c.inflate for o in c.origin], [o + s + c.inflate for o, s in zip(c.origin, c.size)]]
                todo += [n for n in children.get(b.name, []) if n not in taken]
            if not corners and not h.size:
                raise McfaError(where, f"hitbox {h.name!r}: bone {start!r} has no boxes", "give size=(width, height)")
            xs, ys, zs = zip(*corners) if corners else ((0,), (0,), (0,))
            center = tuple(round((min(v) + max(v)) / 2, 2) for v in (xs, ys, zs)) if corners else known[start].pivot
            width, height = h.size or (max(max(xs) - min(xs), max(zs) - min(zs)) / 16, (max(ys) - min(ys)) / 16)
            out.append(Part(h.name, start, center, round(max(0.25, width) * 4) / 4, round(max(0.25, height) * 4) / 4, h.damage))
    return out


class _ActiveMod:
    """The mod that is being loaded. Only usable inside content files."""

    def __getattr__(self, name):
        if not _active:
            raise McfaError("mcforall.mod", "there is no project being loaded", "run your content through a command such as `mcfa build`")
        return getattr(_active[-1], name)


mod = _ActiveMod()


def active_detail() -> Detail:
    return _active[-1].detail if _active else Detail.STANDARD


@contextmanager
def activate(m: Mod):
    _active.append(m)
    try:
        yield m
    finally:
        _active.pop()


def find_root(start: Path) -> Path:
    for d in (start, *start.parents):
        if (d / "mcfa.toml").is_file():
            return d
    raise McfaError(str(start), "this is not an MCForAll project (no mcfa.toml here or above)", "run `mcfa new <name>`, or use --project <dir>")


def parse_detail(value: str) -> Detail:
    try:
        return Detail[value.upper()]
    except KeyError:
        raise McfaError("detail level", f"unknown level {value!r}", "use lite, standard or epic") from None


def versions(root: Path) -> list[str]:
    """The versions of Minecraft that a project is for; the first one is the one to work with."""
    data = tomllib.loads((Path(root) / "mcfa.toml").read_text(encoding="utf-8")).get("project", {})
    wanted = data.get("minecraft") or [paths.PINNED["default"]]
    return [wanted] if isinstance(wanted, str) else list(wanted)


def load(root: Path, detail: str | None = None, minecraft: str | None = None) -> Mod:
    """Read mcfa.toml and run content/*.py in alphabetical order, every file once. They may import each other.

    minecraft: another version than the first one of mcfa.toml."""
    root = Path(root).resolve()
    try:
        data = tomllib.loads((root / "mcfa.toml").read_text(encoding="utf-8"))["project"]
        m = Mod(data["id"], data.get("name", data["id"]), data.get("version", "0.1.0"),
                parse_detail(detail or data.get("detail", "standard")), root)
        m.minecraft = paths.use(minecraft or versions(root)[0])
        m.bundle = bool(data.get("bundle", True))
    except tomllib.TOMLDecodeError as e:
        raise McfaError("mcfa.toml", str(e), "correct the file") from None
    except KeyError as e:
        raise McfaError("mcfa.toml", f"{e} is missing", 'it needs [project] with at least id = "my_mod"') from None
    files = sorted((root / "content").glob("*.py"))
    if not files:
        raise McfaError(str(root / "content"), "there are no content files", "add a .py file that calls mod.entity(...)")
    sys.path.insert(0, str(root / "content"))
    before, bytecode = set(sys.modules), sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        with activate(m):
            for f in files:
                if getattr(sys.modules.get(f.stem), "__file__", None) == str(f):
                    continue                       # an earlier file imported it, so it has run already
                module = types.ModuleType(f.stem)
                module.__file__ = str(f)
                if f.stem not in sys.modules:      # a file named like a library stays out of the way of that library
                    sys.modules[f.stem] = module
                try:
                    exec(compile(f.read_text(encoding="utf-8"), str(f), "exec"), module.__dict__)
                except McfaError as e:
                    raise McfaError(f"{_place(e, f, root)}: {e.where}", e.cause, e.fix) from e
                except Exception as e:
                    raise McfaError(_place(e, f, root), f"{type(e).__name__}: {e}", "correct this line") from e
    finally:
        sys.dont_write_bytecode = bytecode
        sys.path.remove(str(root / "content"))
        for name in set(sys.modules) - before:  # content files may import each other; forget them for the next load
            if str(getattr(sys.modules[name], "__file__", "") or "").startswith(str(root / "content")):
                del sys.modules[name]
    return m


def _place(error: BaseException, file: Path, root: Path) -> str:
    line, tb = getattr(error, "lineno", None), error.__traceback__
    where = file
    while tb:
        name = tb.tb_frame.f_code.co_filename
        if name.startswith(str(root / "content")):
            where, line = Path(name), tb.tb_lineno
        tb = tb.tb_next
    return f"{where.relative_to(root)}:{line or 1}"
