"""Remembers what took long to work out, in .mcfa/kept of the project, so that a small change does not do everything again.

Every answer is kept under a mark of all that went into it: numbers, pictures, functions with what they hold and call, and the source of the tool itself. Whatever changes, changes the mark, so an old
answer cannot come back. What cannot be read well enough to be sure, such as an open file, gets no mark and is worked out every time. Throwing the folder away is always safe.
"""
import builtins
import enum
import functools
import hashlib
import itertools
import marshal
import multiprocessing
import os
import pickle
import re
import sys
import sysconfig
import threading
import time
import types
import zlib
from pathlib import Path

import numpy as np

from . import paths

MOST = 400_000_000                 # bytes in the folder of a project; what was not used for the longest time goes first
FEW = 4                            # so many things to work out are worth helpers
ROOM = 400_000_000                 # bytes of free memory for each of them
QUICK = 0.01                       # seconds: what takes less is not worth a file
PLAIN = {type(None), bool, int, float, str, bytes}
UNSURE = {"open", "input", "eval", "exec", "globals", "locals", "getattr", "vars", "__import__"}      # who uses these can depend on something that we do not see
_folder: "Path | None" = None
_jobs = None                       # what the helpers work on: they are copies of this process and find it here
_since = MOST                      # bytes written since the folder was tidied, so that the first one does it
_LIBRARY = tuple({str(Path(p).resolve()) + os.sep for p in (sysconfig.get_path("stdlib"), sysconfig.get_path("purelib"), sysconfig.get_path("platlib"))})


def use(folder: "Path | None") -> None:
    """Where everything after this is kept; None keeps nothing."""
    global _folder
    _folder = folder


class Unsure(Exception):
    """Something of which we cannot tell whether it stays the same."""


# What no answer depends on, and what those of a model and its clips do not either: a change there keeps them. test_kept.py sees to it that nothing of it runs while they are worked out
NEVER = ("lab", "cli.py", "events.py", "words.py", "describe.py")
SHAPES = ("clip", "light", "texture", "apart", "planes")
BESIDE = ("behavior", "check", "export", "preview")


@functools.cache
def _tool(without: tuple) -> bytes:
    """Another version of the tool can have other answers."""
    out = hashlib.sha256(f"{sys.version} {np.__version__}".encode())
    for p in sorted(p for p in paths.PACKAGE.rglob("*.py") if p.relative_to(paths.PACKAGE).parts[0] not in without):
        out.update(p.relative_to(paths.PACKAGE).as_posix().encode() + b"\0" + hashlib.sha256(p.read_bytes()).digest())
    return out.digest()


def _ours(file: "str | None") -> bool:
    """Code of the tool, of Python or of a library: that is in the mark of the tool already."""
    file = os.path.realpath(file) if file else ""
    return file.startswith((str(paths.PACKAGE) + os.sep, *_LIBRARY)) or file.startswith("<frozen") or "<frozen" in file


@functools.cache
def _names(code: types.CodeType) -> frozenset:
    return frozenset(code.co_names).union(*(_names(c) for c in code.co_consts if isinstance(c, types.CodeType)))


def _code(code: types.CodeType) -> list:
    """What it does, without the place where it is written."""
    return [code.co_name, code.co_code, code.co_names, code.co_varnames, code.co_freevars, code.co_cellvars, code.co_argcount, code.co_kwonlyargcount, code.co_flags, code.co_exceptiontable,
            [_code(c) if isinstance(c, types.CodeType) else sorted(map(repr, c)) if isinstance(c, frozenset) else [type(c).__name__, repr(c)] for c in code.co_consts]]


UNKNOWN = object()                 # the mark of what we cannot be sure of; whatever holds it is unknown too


def mark(*things, known: "dict[int, str] | None" = None, without: tuple = NEVER + BESIDE):
    """A name for exactly these things, or UNKNOWN. known: id -> what to call it, for what has a mark of its own elsewhere. without: parts of the tool that have nothing to do with it."""
    try:
        return _read(things, known or {}, without)
    except Unsure:
        return UNKNOWN


def _plain(x) -> bool:
    """Numbers and words in lists and tuples, however deep: the keys of a clip are a hundred thousand of those."""
    while True:
        kinds = {*map(type, x)} - PLAIN
        if not kinds:
            return True
        if not kinds <= {tuple, list}:
            return False
        x = list(itertools.chain.from_iterable(y for y in x if type(y) in (tuple, list)))


def _read(things, known, without) -> str:
    out = hashlib.sha256(_tool(without) + str(paths.VERSIONS.get("minecraft")).encode())
    seen, alive = {}, []                               # alive: an id is only of one thing while that thing exists
    todo = [things]

    def tell(*what):
        out.update(marshal.dumps(what, 2))
    while todo:
        x = todo.pop()
        kind = type(x)
        if kind in PLAIN:
            tell(x)
            continue
        if id(x) in known:
            tell("known", known[id(x)])
            continue
        if kind in (tuple, list) and _plain(x):
            tell(kind.__name__, x)
            continue
        if id(x) in seen:
            tell("again", seen[id(x)])
            continue
        seen[id(x)] = len(seen)
        alive.append(x)
        if kind in (tuple, list):
            tell(kind.__name__, len(x))
            todo += reversed(x)
        elif kind is dict:
            tell("dict", len(x))
            todo += [y for pair in reversed(x.items()) for y in reversed(pair)]
        elif kind in (set, frozenset):
            if not {*map(type, x)} <= PLAIN:
                raise Unsure(kind)
            tell("set", *sorted(map(repr, x)))
        elif isinstance(x, np.ndarray):
            if x.dtype.hasobject:
                raise Unsure("array of objects")
            tell("array", x.dtype.str, x.shape, x.tobytes())
        elif isinstance(x, np.generic):
            tell("number", x.dtype.str, x.tobytes())
        elif isinstance(x, enum.Enum):
            tell("enum", kind.__qualname__, x.name)
        elif isinstance(x, (range, slice, complex, np.dtype)):
            tell("repr", repr(x))
        elif isinstance(x, types.CellType):
            try:
                todo.append(x.cell_contents)
            except ValueError:
                tell("empty")
        elif isinstance(x, types.FunctionType):
            _function(x, tell, todo)
        elif isinstance(x, types.MethodType):
            tell("method")
            todo += [x.__self__, x.__func__]
        elif isinstance(x, functools.partial):
            tell("partial")
            todo += [x.func, x.args, x.keywords]
        elif isinstance(x, functools._lru_cache_wrapper):
            tell("cache")
            todo.append(x.__wrapped__)
        elif isinstance(x, (staticmethod, classmethod)):
            tell(kind.__name__)
            todo.append(x.__func__)
        elif isinstance(x, property):
            tell("property")
            todo += [x.fget, x.fset]
        elif isinstance(x, (types.BuiltinFunctionType, np.ufunc)):
            tell("builtin", getattr(x, "__module__", None), getattr(x, "__qualname__", x.__name__))
            if x.__name__ in UNSURE:
                raise Unsure(x.__name__)
            owner = getattr(x, "__self__", None)
            if owner is not None and not isinstance(owner, types.ModuleType):
                todo.append(owner)
        elif isinstance(x, type):
            _class(x, tell, todo)
        elif isinstance(x, types.ModuleType):
            if not (x.__name__ in sys.builtin_module_names or _ours(getattr(x, "__file__", None))):
                raise Unsure(x)                        # which of its names are used is known to who asks for it, see _function
            tell("module", x.__name__)
        elif isinstance(x, (types.MethodDescriptorType, types.WrapperDescriptorType, types.MethodWrapperType, types.ClassMethodDescriptorType)) or callable(x) and str(getattr(kind, "__module__", "")).partition(".")[0] == "numpy":
            tell("builtin", kind.__name__, getattr(x, "__module__", None), getattr(x, "__qualname__", x.__name__))
        else:
            _thing(x, tell, todo)
    return out.hexdigest()


def _function(f, tell, todo) -> None:
    tell("function", f.__module__, f.__qualname__)
    todo += [f.__defaults__, f.__kwdefaults__, f.__closure__, _code(f.__code__), {k: v for k, v in f.__dict__.items() if k != "__wrapped__"}]
    if _ours(f.__code__.co_filename):
        return
    names = _names(f.__code__)
    if names & UNSURE:
        raise Unsure(names & UNSURE)
    for name in sorted(names & f.__globals__.keys()):
        value = f.__globals__[name]
        tell("global", name)
        if isinstance(value, types.ModuleType) and not (value.__name__ in sys.builtin_module_names or _ours(getattr(value, "__file__", None))):
            for part in sorted(names & vars(value).keys()):        # another file of the project: what it takes out of it
                tell("of", value.__name__, part)
                todo.append(vars(value)[part])
        else:
            todo.append(value)


def _class(c, tell, todo) -> None:
    tell("class", c.__module__, c.__qualname__)
    if c.__module__ == "builtins" or _ours(getattr(sys.modules.get(c.__module__), "__file__", None)):
        return
    if hasattr(builtins, c.__module__):
        raise Unsure(c)
    todo += [list(c.__bases__), {k: v for k, v in vars(c).items() if k not in ("__dict__", "__weakref__", "__doc__", "__module__", "__annotations__", "__firstlineno__", "__static_attributes__", "__annotate_func__", "__annotations_cache__")
                                 and not isinstance(v, (types.GetSetDescriptorType, types.MemberDescriptorType))}]


def _thing(x, tell, todo) -> None:
    kind = type(x)
    if kind.__name__ == "Mod" and kind.__module__ == "mcforall.project":
        tell("mod", x.id, int(x.detail), x.minecraft)  # a model or a clip that is being made can only ask these of it
        return
    if (of := getattr(x, "_made_from", None)) is not None:        # it follows from this, and may have worked out more in the meantime
        tell("made from")
        todo += [kind, of]
        return
    slots = []
    for c in kind.__mro__:
        own = vars(c).get("__slots__", ())
        slots += [s for s in ([own] if isinstance(own, str) else own) if s not in ("__dict__", "__weakref__")]
    held = getattr(x, "__dict__", None)
    if held is None and not slots or isinstance(x, (types.GeneratorType, os.PathLike)):
        raise Unsure(kind)
    tell("thing", len(slots))
    todo += [kind, dict(held or {}), [(s, getattr(x, s, None)) for s in slots]]


def _without(kind: str) -> tuple:
    return NEVER + BESIDE if kind in SHAPES else NEVER


def kept(kind: str, things, make, known: "dict[int, str] | None" = None):
    """make(), or what it gave the last time that all these things were the same. It has to depend on nothing else, and change none of them: when it does, nothing is kept.
    kind: a word for the name of the file. The answer has to be something that pickle can write."""
    if _folder is None:
        return make()
    name = mark(kind, *things, known=known, without=_without(kind))
    if name is UNKNOWN:
        return make()
    path = _folder / f"{kind}_{name[:32]}"
    try:
        out = pickle.loads(zlib.decompress(path.read_bytes()))
        os.utime(path)
        return out
    except FileNotFoundError:
        pass
    except Exception:                                  # half a file, or from another version of a library
        path.unlink(missing_ok=True)
    start = time.perf_counter()
    out = make()
    if time.perf_counter() - start >= QUICK and mark(kind, *things, known=known, without=_without(kind)) == name:
        _put(path, zlib.compress(pickle.dumps(out), 1))
    return out


def kept_all(kind: str, jobs: list, first=None) -> list:
    """The answers of kept(kind, things, make) for every (things, make), in the same order. What has to be worked out is spread over the cores of the computer when that is worth it.
    first: called before that, for what all of them share."""
    global _jobs
    new = [i for i, (things, _) in enumerate(jobs) if _folder is None or (name := mark(kind, *things, without=_without(kind))) is UNKNOWN or not (_folder / f"{kind}_{name[:32]}").exists()]
    hands = min(_hands(), len(new))
    if len(new) < FEW or hands < 2:
        return [kept(kind, *job) for job in jobs]
    if first is not None:
        first()
    _jobs = (kind, jobs)
    try:
        with multiprocessing.get_context("fork").Pool(hands, _helper) as pool:
            done = {i: out[0] for i, out in zip(new, pool.map(_one, new, 1)) if out}
    except OSError:                                    # a computer that allows no helpers can do without
        done = {}
    finally:
        _jobs = None
    return [done[i] if i in done else kept(kind, *job) for i, job in enumerate(jobs)]


def _hands() -> int:
    """How many can work at once: this has to leave a core and memory for others. Only Linux can go on in a copy of itself safely."""
    if sys.platform != "linux" or multiprocessing.current_process().daemon or threading.active_count() > 1:
        return 1
    try:
        free = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) * 1024
    except (OSError, TypeError):
        return 1
    return max(1, min(8, len(os.sched_getaffinity(0)) - 1, free // ROOM))


def _helper() -> None:
    global _since
    _since = 0                                         # the folder is tidied by the one that asked


def _one(i: int) -> tuple:
    """The answer, or nothing after a mistake: that is told by who asked, because not every mistake can travel."""
    kind, jobs = _jobs
    try:
        return (kept(kind, *jobs[i]),)
    except Exception:
        return ()


def _put(path: Path, data: bytes) -> None:
    global _since
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
        _since += len(data)
        if _since < MOST / 20:
            return
        _since = 0
        there = sorted(((s := p.stat()).st_mtime, s.st_size, p) for p in path.parent.iterdir())
        size = sum(s for _, s, _ in there)
        for _, own, p in there:
            if size <= MOST:
                break
            p.unlink(missing_ok=True)
            size -= own
    except OSError:                                    # a full disk, or a folder that cannot be written: then it is only slower
        pass
