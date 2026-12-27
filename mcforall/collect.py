"""Every mistake in the content at once. After the first one, `load` stops; this runs the files again, statement by statement, and goes on after a mistake.

What follows from an earlier mistake is no mistake of its own: a statement that needs something that was never made is left out, and so is an error that
quotes a name from a statement that failed.
"""
import ast
import importlib.machinery
import re
import sys
import types
from contextlib import contextmanager
from pathlib import Path

from .describe import advice
from .errors import McfaError

PLAIN = (int, float, complex, str, bytes, bool, tuple, type(None), type, types.ModuleType)


class Collector:
    """Runs content files and remembers what went wrong."""

    def __init__(self, mod, root: Path, place):
        self.mod, self.root, self.place = mod, root, place
        self.found: list[McfaError] = []
        self.said: set[str] = set()                    # names and texts in statements that did not run
        self.doubtful: list = []                       # models and lists that such a statement would have changed
        self.uncertain: set[tuple] = set()             # what the mod got from those: ("entity", name)
        self.lost: dict[str, set[str]] = {}            # per file the names that never got a value

    def run(self, module, file: Path) -> None:
        lost = self.lost.setdefault(module.__name__, set())
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"), str(file))
        except SyntaxError as e:
            self.found.append(McfaError(self.place(e, file, self.root), *advice(e)))
            lost.add("*")
            return
        for statement in tree.body:
            self._statement(statement, module.__dict__, lost, file)

    def _statement(self, statement, space: dict, lost: set, file: Path) -> None:
        reads = {n.id for n in ast.walk(statement) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
        makes = _made(statement)
        only_says = isinstance(statement, (ast.FunctionDef, ast.ClassDef))      # its body runs later
        if isinstance(statement, ast.ImportFrom) and (gone := self.lost.get(statement.module or "")):
            absent = [a for a in statement.names if a.name in gone or "*" in gone]                 # another content file could not make these
            lost |= {a.asname or a.name for a in absent}
            statement.names = [a for a in statement.names if a not in absent]
            if not statement.names:
                return
            makes = _made(statement)
        if reads & lost and not only_says:
            self._give_up(statement, reads, makes, space, lost)
            return
        before = self._contents()
        try:
            exec(compile(ast.Module([statement], []), str(file), "exec"), space)
        except Exception as e:
            unfinished = any(isinstance(n, ast.Name) and n.id == "mod" for n in ast.walk(statement)) and any(self._doubts(space.get(n)) for n in reads)
            if not self._follows(e) and not (unfinished and isinstance(e, McfaError)):             # the mod got a model that is not whole
                error = McfaError(f"{self.place(e, file, self.root)}: {e.where}", e.cause, e.fix) if isinstance(e, McfaError) else McfaError(self.place(e, file, self.root), *advice(e))
                if not any(str(error) == str(f) for f in self.found):
                    self.found.append(error)
            self._give_up(statement, reads, makes, space, lost)
        else:
            lost -= makes
            if any(self._doubts(space.get(n)) for n in reads):
                self.uncertain |= self._contents() - before
                self.doubtful += [space[n] for n in makes if n in space and _changes(space[n])]

    def _give_up(self, statement, reads, makes, space, lost) -> None:
        """Nothing that this statement would have made exists, and what it would have changed is not what it should be."""
        self.said |= {n.value for n in ast.walk(statement) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        for name in makes:
            space.pop(name, None)
        lost |= makes
        filled = {n.func.value.id for n in ast.walk(statement) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)}
        filled |= {n.value.id for n in ast.walk(statement) if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name)}
        for name in reads - makes:
            thing = space.get(name)
            if name in filled and isinstance(thing, (list, dict, set)):            # half filled, so it is of no use to anybody
                space.pop(name)
                lost.add(name)
            elif _changes(thing):
                self.doubtful.append(thing)
                model = getattr(thing, "model", None)
                if _changes(model):
                    self.doubtful.append(model)

    def _doubts(self, thing) -> bool:
        return any(thing is d or getattr(thing, "model", None) is d for d in self.doubtful)

    def _follows(self, e: Exception) -> bool:
        """Whether this only went wrong because something else did."""
        if isinstance(e, NameError) and any(e.name in names for names in self.lost.values()):
            return True
        if isinstance(e, AttributeError) and isinstance(e.obj, types.ModuleType) and {e.name, "*"} & self.lost.get(e.obj.__name__, set()):
            return True
        return isinstance(e, McfaError) and self.quotes(e.cause)

    def quotes(self, cause: str) -> bool:
        return bool(self.said & set(re.findall(r"'([^']+)'", cause)))

    def _contents(self) -> set[tuple]:
        m = self.mod
        return {(kind, name) for kind, all_ in (("entity", m.entities), ("item", m.items), ("effect", m.effects), ("fog", m.fogs), ("sound", m.sounds), ("block", m.blocks), ("structure", m.structures), ("status", m.statuses),
                                                     ("menu", m.menus), ("music", m.pieces), ("advancement", m.advancements), ("enchantment", m.enchantments)) for name in all_}

    def certain(self, where: str, cause: str) -> bool:
        """Whether a finding of the checker is about something that was made as it was meant."""
        named = re.match(r"(entity|item|effect|fog|sound|block|structure|status|menu|music|advancement|enchantment) '([^']+)'", where)
        return not self.quotes(cause) and (named is None or (named[1], named[2]) not in self.uncertain)

    def find_spec(self, name, path=None, target=None):
        """Content files that others import run the same way."""
        file = self.root / "content" / f"{name}.py"
        return importlib.machinery.ModuleSpec(name, self, origin=str(file)) if path is None and file.is_file() and name not in sys.stdlib_module_names else None

    def create_module(self, spec):
        module = types.ModuleType(spec.name)
        module.__file__ = spec.origin
        return module

    def exec_module(self, module):
        self.run(module, Path(module.__file__))

    @contextmanager
    def imports(self):
        sys.meta_path.insert(0, self)
        try:
            yield self
        finally:
            sys.meta_path.remove(self)


def _made(statement) -> set[str]:
    """The names that a statement gives a value, apart from those inside a function."""
    out, todo = set(), [statement]
    while todo:
        n = todo.pop()
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out.add(n.name)
            continue
        if isinstance(n, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            continue
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            out.add(n.id)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            out |= {(a.asname or a.name).split(".")[0] for a in n.names}
        todo += ast.iter_child_nodes(n)
    return out


def _changes(thing) -> bool:
    """Whether it is something that statements add to, such as a model, and not a number, a material or a module."""
    return not isinstance(thing, PLAIN) and not callable(thing) and type(thing).__name__ != "_ActiveMod"
