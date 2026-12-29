"""`behavior.mind`: a function in Python becomes a program that the runtime runs in the game.

It reads the source of the function, and turns the part of Python that is needed for a mind into steps for a small stack machine: `runtime/src/main/java/mcforall/runtime/behavior/Script.java`.
What it does not know it refuses, with the line. A stack machine and not a tree, so that `yield` can wait anywhere.
"""
from __future__ import annotations

import ast
import inspect
import linecache
import math
import random
import re
from pathlib import Path

from ..errors import McfaError
from .me import Me, Someone

PLACE = ("x", "y", "z", "length", "flat", "level", "unit")
MATH = {"sin": 1, "cos": 1, "tan": 1, "asin": 1, "acos": 1, "atan": 1, "atan2": 2, "sqrt": 1, "hypot": 2, "floor": 1, "ceil": 1, "degrees": 1, "radians": 1, "exp": 1, "dist": 2, "copysign": 2}
WORDS = ("players", "own", "monsters", "animals", "any")   # kinds of creatures that are no name of the game
BINARY = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.In: "in", ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not"}
MOST = 20_000                                          # steps of a program
SENSES = {n for n, v in vars(Someone).items() if isinstance(v, property)}
MINE = SENSES | {n for n, v in vars(Me).items() if isinstance(v, property)}
METHODS = {n: v for n, v in vars(Me).items() if inspect.isfunction(v)}
INSTEAD = {ast.Try: "ask first whether it is there: `if foe:`", ast.With: "leave it out", ast.Import: "import at the top of the file; of modules only math works in a mind", ast.ImportFrom: "import at the top of the file; of modules only math works in a mind",
           ast.Dict: "use names that it remembers, or a list", ast.Set: "use a list", ast.FunctionDef: "write it beside this one, not inside it", ast.ClassDef: "use functions and names that it remembers",
           ast.Lambda: "a lambda only works as key= of min, max and sorted; else write a function", ast.Global: "let it remember that: behavior.mind(think, count=0), and me.count += 1", ast.Await: "use yield to wait",
           ast.Delete: "give it the value None", ast.Raise: "leave it out", ast.Assert: "use if", ast.NamedExpr: "give it its value on a line of its own", ast.Slice: "make a new list: [x for x in all if ...]"}


def constant(v, deep: int = 0) -> bool:
    """Whether a program can hold this as it is."""
    return v is None or isinstance(v, (bool, str)) or isinstance(v, (int, float)) and math.isfinite(v) or isinstance(v, (list, tuple)) and deep < 4 and all(constant(x, deep + 1) for x in v)


class Program:
    """All functions of one mind, and what they name of the mod."""

    def __init__(self, memory: dict):
        self.memory = memory
        self.functions: list[dict] = []
        self.known: dict = {}                          # (function, which of its parameters are the creature) -> number
        self.acts, self.attacks, self.kinds, self.blocks, self.flags, self.numbers = [], [], [], [], [], []
        self.does: set[str] = set()                    # methods that it uses
        self.texts: set[str] = set()                   # every text in it: a name of an attack that is only known in the game is one of these
        self.loose = False                             # whether there is such a name

    def add(self, f, mine: tuple, call: "tuple | None" = None) -> int:
        """The number of this function, which is made when it is new. mine: which parameters are the creature. call: (where, line) for a mistake."""
        key = (f.__code__, mine)
        if key not in self.known:
            self.known[key] = len(self.functions)
            self.functions.append({})
            one = _Function(self, f, mine)
            self.functions[self.known[key]] = one.make()
            if sum(len(x.get("code", ())) for x in self.functions) > MOST:
                raise McfaError("behavior.mind", f"{f.__name__} is too long: more than {MOST} steps", "make it simpler, or put repeated work in a function or a loop")
        return self.known[key]


def _source(f):
    """(name of the file, its def), of a function in a content file."""
    file, line = f.__code__.co_filename, f.__code__.co_firstlineno
    linecache.checkcache(file)
    lines = linecache.getlines(file, f.__globals__)
    short = "/".join(Path(file).parts[-2:])
    if f.__name__ == "<lambda>":
        raise McfaError(f"behavior.mind, {short} line {line}", "a lambda is too short for a mind", "write a function: def think(me): ...")
    try:
        tree = ast.parse("".join(lines))
    except SyntaxError:
        tree = None
    for n in ast.walk(tree) if tree else ():
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == f.__name__ and line in (n.lineno, *(d.lineno for d in n.decorator_list)):
            return short, n
    raise McfaError("behavior.mind", f"the source of {f.__name__} cannot be read", "write the function in a file of the project")


class _Function:
    def __init__(self, program: Program, f, mine: tuple):
        self.program, self.f = program, f
        self.file, self.node = _source(f)
        self.where = self.node
        a = self.node.args
        if a.vararg or a.kwarg or a.kwonlyargs or isinstance(self.node, ast.AsyncFunctionDef):
            self.no("a function of a mind takes plain parameters", "write def name(me, a, b=1)")
        self.params = [x.arg for x in (*a.posonlyargs, *a.args)]
        self.mine = {self.params[i] for i in mine}
        self.waits = _waits(self.node)
        self.slots: dict[str, int] = {}
        self.names: dict[str, str] = {}                # a name of a comprehension -> the one that it goes by here
        self.assigned = set(self.params) | {n.id for n in _own(self.node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        self.code, self.lines, self.loops = [], [], []
        for p in self.params:
            self.slot(p)
        cells = dict(zip(f.__code__.co_freevars, f.__closure__ or ()))
        self.closed = {k: c.cell_contents for k, c in cells.items() if _filled_cell(c)}

    def make(self) -> dict:
        for n in ast.walk(self.node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id in self.mine:
                self.where = n
                self.no(f"{n.id!r} is the creature itself, and cannot become something else", "use another name")
        self.body(self.node.body)
        self.emit("const", None)
        self.emit("return")
        return {"name": self.f.__name__, "file": self.file, "params": len(self.params), "slots": len(self.slots), "code": self.code, "lines": self.lines}

    # ---- helpers ----

    def no(self, cause: str, fix: str, node=None):
        raise McfaError(f"behavior.mind, {self.file} line {getattr(node or self.where, 'lineno', self.node.lineno)}", cause, fix)

    def emit(self, *op) -> int:
        if op[0] == "const":
            self.program.texts.update(t for t in (op[1] if isinstance(op[1], (list, tuple)) else [op[1]]) if isinstance(t, str))
        self.code.append(list(op))
        self.lines.append(getattr(self.where, "lineno", self.node.lineno))
        return len(self.code) - 1

    def land(self, *jumps) -> None:
        """Those jumps come here."""
        for j in jumps:
            self.code[j][-1] = len(self.code)

    def slot(self, name: str) -> int:
        return self.slots.setdefault(name, len(self.slots))

    def temp(self) -> int:
        return self.slot(f".{len(self.slots)}")

    def is_me(self, n) -> bool:
        return isinstance(n, ast.Name) and n.id in self.mine and n.id not in self.names

    def outside(self, n):
        """(True, what it is) when an expression is about something outside of the function, such as SPEED or settings.SPEED."""
        if isinstance(n, ast.Name):
            if n.id in self.names or n.id in self.assigned:
                return False, None
            for all_ in (self.closed, self.f.__globals__, vars(__import__("builtins"))):
                if n.id in all_:
                    return True, all_[n.id]
            known = [*dict.fromkeys([*self.params, *self.assigned, *(k for k, v in self.f.__globals__.items() if constant(v) or inspect.isfunction(v)), "min", "max", "abs", "len", "range"])]
            self.no(f"there is no {n.id!r}", f"use one of: {', '.join(k for k in known if not k.startswith('_'))}", n)
        if isinstance(n, ast.Attribute):
            yes, of = self.outside(n.value) if isinstance(n.value, (ast.Name, ast.Attribute)) and not self.is_me(n.value) else (False, None)
            if yes and hasattr(of, n.attr):
                return True, getattr(of, n.attr)
            if yes:
                self.no(f"{ast.unparse(n.value)} has no {n.attr!r}", "look at its name", n)
        return False, None

    def fixed(self, n, what: str):
        """The value of something that has to be known beforehand: a text, a number, or a list of those."""
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, (ast.Tuple, ast.List)):
            return [self.fixed(x, what) for x in n.elts]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -self.fixed(n.operand, what)
        if isinstance(n, ast.Dict):
            return {self.fixed(k, what): self.fixed(v, what) for k, v in zip(n.keys, n.values)}
        yes, v = self.outside(n)
        if yes:
            return v
        if isinstance(n, ast.Call):                    # fx.wave(3), sound.boom(): made while the mod is built
            of, f = self.outside(n.func)
            if of and callable(f):
                return f(*[self.fixed(x, what) for x in n.args], **{k.arg: self.fixed(k.value, what) for k in n.keywords})
        self.no(f"{what} has to be known while the mod is built, and {ast.unparse(n)} is only known in the game", "write it out, and choose with if", n)

    # ---- statements ----

    def body(self, all_) -> None:
        for n in all_:
            self.where = n
            self.statement(n)

    def statement(self, n) -> None:
        match n:
            case ast.Expr(value=ast.Constant()) | ast.Pass():
                pass
            case ast.Expr(value=ast.Yield(value=v)):
                self.expr(v) if v is not None else self.emit("const", 0)
                self.emit("wait")
            case ast.Expr(value=v):
                self.expr(v)
                self.emit("pop")
            case ast.Assign(targets=targets, value=v):
                self.expr(v)
                for i, t in enumerate(targets):
                    if i < len(targets) - 1:
                        self.emit("dup")
                    self.store(t)
            case ast.AnnAssign(target=t, value=v):
                if v is not None:
                    self.expr(v)
                    self.store(t)
            case ast.AugAssign(target=ast.Name() | ast.Attribute() as t, op=op, value=v) if type(op) in BINARY:
                self.expr(ast.copy_location(ast.Name(t.id, ast.Load()) if isinstance(t, ast.Name) else ast.Attribute(t.value, t.attr, ast.Load()), t))
                self.expr(v)
                self.emit("binary", BINARY[type(op)])
                self.store(t)
            case ast.If(test=test, body=body, orelse=other):
                self.expr(test)
                skip = self.emit("unless", 0)
                self.body(body)
                if other:
                    end = self.emit("jump", 0)
                    self.land(skip)
                    self.body(other)
                    self.land(end)
                else:
                    self.land(skip)
            case ast.While(test=test, body=body, orelse=[]):
                top = len(self.code)
                self.expr(test)
                out = self.emit("unless", 0)
                self.loop(body, top, False)
                self.land(out, *self.loops.pop()["breaks"])
            case ast.For(target=t, iter=it, body=body, orelse=[]):
                self.expr(it)
                self.emit("iter")
                top = self.emit("next", 0)
                self.store(t)
                self.loop(body, top, True)
                self.land(top, *self.loops.pop()["breaks"])
            case ast.Break() | ast.Continue():
                if isinstance(n, ast.Break):
                    if self.loops[-1]["list"]:
                        self.emit("pop")
                    self.loops[-1]["breaks"].append(self.emit("jump", 0))
                else:
                    self.emit("jump", self.loops[-1]["top"])
            case ast.Return(value=v):
                self.expr(v) if v is not None else self.emit("const", None)
                self.emit("return")
            case _:
                self.unknown(n)

    def loop(self, body, top: int, is_list: bool) -> None:
        self.loops.append({"top": top, "list": is_list, "breaks": []})
        self.body(body)
        self.emit("jump", top)

    def store(self, t) -> None:
        if isinstance(t, ast.Name):
            self.emit("store", self.slot(self.names.get(t.id, t.id)))
        elif isinstance(t, (ast.Tuple, ast.List)) and not any(isinstance(x, ast.Starred) for x in t.elts):
            self.emit("unpack", len(t.elts))
            for x in t.elts:
                self.store(x)
        elif isinstance(t, ast.Attribute) and self.is_me(t.value):
            if t.attr in self.program.memory:
                self.emit("keep", t.attr)
            elif t.attr == "enemy":
                self.program.does.add("enemy")
                self.emit("enemy")
            elif t.attr in MINE or t.attr in METHODS:
                self.no(f"me.{t.attr} cannot be changed", "only me.enemy and what it remembers can; to move it use me.go, me.push or me.teleport", t)
            else:
                self.no(f"it does not remember {t.attr!r}", f"say with what it begins: behavior.mind({self.program.first}, {t.attr}=...)", t)
        else:
            self.no(f"{ast.unparse(t)} cannot get a value", "give a value to a name, or to something that it remembers: me.count = 1", t)

    # ---- expressions ----

    def unknown(self, n) -> None:
        fix = next((v for k, v in INSTEAD.items() if isinstance(n, k)), "use if, for, while, yield, return, numbers, texts, lists and functions")
        if isinstance(n, (ast.For, ast.While)):
            fix = "leave out the else of the loop"
        self.no(f"{type(n).__name__.lower()} does not work in a mind", fix, n)

    def expr(self, n) -> None:
        match n:
            case ast.Constant(value=v):
                if not constant(v):
                    self.no(f"{v!r} does not work in a mind", "use numbers, texts, True, False and None", n)
                self.emit("const", v)
            case ast.Name(id=name) if self.is_me(n):
                self.emit("me")
            case ast.Name(id=name) if name in self.names or name in self.assigned:
                self.emit("load", self.slot(self.names.get(name, name)))
            case ast.Attribute(value=v, attr=name) if self.is_me(v):
                if name in self.program.memory:
                    self.emit("recall", name)
                elif name in MINE:
                    self.emit("me")
                    self.emit("get", name)
                elif name in METHODS:
                    self.no(f"me.{name} is something to do", f"write me.{name}(...)", n)
                else:
                    known = [*self.program.memory, *sorted(MINE), *METHODS]
                    self.no(f"it has no {name!r}, and does not remember that", f"use one of: {', '.join(known)}. Or let it remember: behavior.mind({self.program.first}, {name}=...)", n)
            case ast.Name() | ast.Attribute() if (found := self.outside(n))[0]:
                if not constant(found[1]):
                    self.no(f"{ast.unparse(n)} does not work in a mind", "from outside the function use numbers, texts, lists, other functions and math", n)
                self.emit("const", found[1])
            case ast.Attribute(value=v, attr=name):
                if name not in SENSES and name not in PLACE:
                    self.no(f"only the creature itself has {name!r}" if name in MINE or name in METHODS else f"nothing has {name!r}", f"use one of: {', '.join([*sorted(SENSES), *PLACE])}", n)
                if isinstance(v, ast.Attribute) and v.attr in ("x", "y", "z", "length", "flat"):
                    self.no(f".{v.attr} is a number already, and has no .{name}", "for a way without its height use .level, such as (foe.place - me.place).level.unit" if v.attr == "flat" else f"leave out .{name}", n)
                self.expr(v)
                self.emit("get", name)
            case ast.BinOp(left=a, op=op, right=b) if type(op) in BINARY:
                self.expr(a)
                self.expr(b)
                self.emit("binary", BINARY[type(op)])
            case ast.UnaryOp(op=ast.Not() | ast.USub() as op, operand=v):
                self.expr(v)
                self.emit("not" if isinstance(op, ast.Not) else "minus")
            case ast.BoolOp(op=op, values=values):
                jumps = []
                for i, v in enumerate(values):
                    self.expr(v)
                    if i < len(values) - 1:
                        jumps.append(self.emit("and" if isinstance(op, ast.And) else "or", 0))
                self.land(*jumps)
            case ast.Compare(left=a, ops=ops, comparators=others):
                self.compare(a, ops, others)
            case ast.IfExp(test=test, body=a, orelse=b):
                self.expr(test)
                skip = self.emit("unless", 0)
                self.expr(a)
                end = self.emit("jump", 0)
                self.land(skip)
                self.expr(b)
                self.land(end)
            case ast.List(elts=all_) | ast.Tuple(elts=all_):
                self.emit("list", 0)
                for x in all_:
                    self.expr(x.value if isinstance(x, ast.Starred) else x)
                    self.emit("extend" if isinstance(x, ast.Starred) else "append", 1)
            case ast.ListComp(elt=elt, generators=all_) | ast.GeneratorExp(elt=elt, generators=all_):
                self.every(elt, all_)
            case ast.Subscript(value=v, slice=i) if not isinstance(i, ast.Slice):
                self.expr(v)
                self.expr(i)
                self.emit("item")
            case ast.JoinedStr(values=parts):
                for p in parts:
                    if isinstance(p, ast.FormattedValue):
                        if p.format_spec or p.conversion != -1:
                            self.no("a text with a format does not work in a mind", 'round it first: f"{round(me.health, 2)}"', n)
                        self.expr(p.value)
                    else:
                        self.expr(p)
                self.emit("text", len(parts))
            case ast.YieldFrom(value=ast.Call() as c):
                self.call(c, True)
            case ast.Yield():
                self.no("yield gives nothing back", "write it on a line of its own: yield 0.5", n)
            case ast.Call():
                self.call(n, False)
            case ast.Slice() | ast.Subscript():
                self.no("a part of a list does not work in a mind", INSTEAD[ast.Slice], n)
            case _:
                self.unknown(n)

    def compare(self, a, ops, others) -> None:
        self.expr(a)
        jumps, tmp = [], None
        for i, (op, b) in enumerate(zip(ops, others)):
            self.expr(b)
            if i < len(ops) - 1:                       # a < b < c looks at b once
                tmp = self.temp()
                self.emit("dup")
                self.emit("store", tmp)
            self.emit("compare", COMPARE[type(op)])
            if i < len(ops) - 1:
                jumps.append(self.emit("and", 0))
                self.emit("load", tmp)
        self.land(*jumps)

    def every(self, elt, generators, deep: int = 0) -> None:
        """A list of elt for all that a comprehension goes through."""
        if deep == 0:
            self.emit("list", 0)
        g, before = generators[deep], dict(self.names)
        self.expr(g.iter)
        self.emit("iter")
        top = self.emit("next", 0)
        for t in ast.walk(g.target):
            if isinstance(t, ast.Name):
                self.names[t.id] = f"{t.id}.{len(self.slots)}"
                self.slot(self.names[t.id])
        self.store(g.target)
        for test in g.ifs:
            self.expr(test)
            self.emit("unless", top)
        if deep + 1 < len(generators):
            self.every(elt, generators, deep + 1)
        else:
            self.expr(elt)
            self.emit("append", deep + 2)
        self.emit("jump", top)
        self.land(top)
        self.names = before

    # ---- calls ----

    def call(self, n: ast.Call, from_: bool) -> None:
        f = n.func
        if any(isinstance(a, ast.Starred) for a in n.args) or any(k.arg is None for k in n.keywords):
            self.no("* and ** do not work in a call of a mind", "write every value", n)
        if isinstance(f, ast.Attribute) and self.is_me(f.value):
            if from_:
                self.no(f"me.{f.attr} does not wait", f"write me.{f.attr}(...) and then yield", n)
            return self.method(f.attr, n)
        if isinstance(f, ast.Name) and (f.id in self.assigned or f.id in self.names) or isinstance(f, ast.Attribute) and not self.outside(f)[0]:
            self.no(f"{ast.unparse(f)}(...) does not work in a mind", "call a function of this file, me.something(...), min, max, len and the like, or something of math; add to a list with all + [x]", n)
        what = self.outside(f)[1]
        if inspect.isfunction(what) and what.__name__ in MATH and what.__module__ == "math" or getattr(math, getattr(what, "__name__", ""), None) is what:
            if what.__name__ not in MATH:
                self.no(f"math.{what.__name__} does not work in a mind", f"use one of: {', '.join(MATH)}", n)
            return self.plain(what.__name__, n, MATH[what.__name__], MATH[what.__name__])
        if isinstance(getattr(what, "__self__", None), random.Random) or what is random:
            self.no("random does not work in a mind", "use me.random(), me.chance(0.3) or me.pick(list)", n)
        if inspect.isbuiltin(what) or inspect.isclass(what):
            return self.builtin(what.__name__, n)
        if not inspect.isfunction(what):
            self.no(f"{ast.unparse(f)} is no function", "call a function of this project", n)
        if what.__code__.co_filename.startswith(str(Path(__file__).parents[1])):
            self.no(f"{ast.unparse(f)} makes something while the mod is built", "in a mind use what me can do, such as me.do(effect=...)", n)
        self.own(what, n, from_)

    def own(self, f, n: ast.Call, from_: bool) -> None:
        """A function of the project."""
        try:
            given = inspect.signature(f).bind(*n.args, **{k.arg: k.value for k in n.keywords})
        except TypeError as e:
            self.no(f"{f.__name__}: {e}", f"it is {f.__name__}{inspect.signature(f)}", n)
        params = list(inspect.signature(f).parameters.values())
        mine = tuple(i for i, p in enumerate(params) if p.name in given.arguments and self.is_me(given.arguments[p.name]))
        waits = _waits(_source(f)[1])
        if waits != from_:
            self.no(f"{f.__name__} waits, with yield" if waits else f"{f.__name__} has no yield, so it does not wait", f"write yield from {ast.unparse(n)}" if waits else f"write {ast.unparse(n)} without yield from", n)
        if waits and not _waits(self.node):
            self.no("a function that waits can only be used by one that waits", "use yield there too", n)
        for p in params:
            if p.name in given.arguments:
                self.expr(given.arguments[p.name])
            elif constant(p.default):
                self.emit("const", p.default)
            else:
                self.no(f"{f.__name__}: {p.name}={p.default!r} does not work in a mind", "use a number, a text or None", n)
        self.emit("call", self.program.add(f, mine), len(params))

    def plain(self, name: str, n: ast.Call, least: int, most: int) -> None:
        if n.keywords or not least <= len(n.args) <= most:
            self.no(f"{name} takes {least if least == most else f'{least} to {most}'} values here", "leave out the others", n)
        for a in n.args:
            self.expr(a)
        self.emit("plain", name, len(n.args))

    def builtin(self, name: str, n: ast.Call) -> None:
        kw = {k.arg: k.value for k in n.keywords}
        if name in ("min", "max", "sorted") and n.args:
            if set(kw) - ({"key", "reverse"} if name == "sorted" else {"key", "default"}) or name == "sorted" and len(n.args) != 1:
                self.no(f"{name} does not know {', '.join(kw)}", "use key= and " + ("reverse=" if name == "sorted" else "default="), n)
            if len(n.args) > 1:
                self.expr(ast.copy_location(ast.List(list(n.args), ast.Load()), n))
            else:
                self.expr(n.args[0])
            tmp = self.temp()
            self.emit("plain", "list", 1)
            self.emit("store", tmp)
            self.emit("load", tmp)
            if "key" in kw:
                key = kw["key"]
                if isinstance(key, ast.Lambda) and len(key.args.args) == 1:
                    before, arg = dict(self.names), key.args.args[0].arg
                    self.names[arg] = f"{arg}.{len(self.slots)}"
                    self.emit("list", 0)
                    self.emit("load", tmp)
                    self.emit("iter")
                    top = self.emit("next", 0)
                    self.emit("store", self.slot(self.names[arg]))
                    self.expr(key.body)
                    self.emit("append", 2)
                    self.emit("jump", top)
                    self.land(top)
                    self.names = before
                else:
                    self.no("key= takes a lambda with one name here", "write key=lambda one: one.health", n)
            else:
                self.emit("load", tmp)
            if name == "sorted":
                self.expr(kw["reverse"]) if "reverse" in kw else self.emit("const", False)
            else:
                self.emit("const", "default" in kw)
                self.expr(kw["default"]) if "default" in kw else self.emit("const", None)
            self.emit("plain", name, 3 if name == "sorted" else 4)
            return
        many = {"abs": (1, 1), "round": (1, 2), "len": (1, 1), "int": (1, 1), "float": (1, 1), "bool": (1, 1), "str": (1, 1), "list": (1, 1), "tuple": (1, 1), "sum": (1, 1), "any": (1, 1), "all": (1, 1),
                "range": (1, 3), "reversed": (1, 1), "enumerate": (1, 1), "zip": (2, 2)}
        if name not in many:
            self.no(f"{name} does not work in a mind", f"use one of: {', '.join([*many, 'min', 'max', 'sorted'])}", n)
        self.plain(name, n, *many[name])

    def method(self, name: str, n: ast.Call) -> None:
        if name not in METHODS:
            if name in MINE or name in self.program.memory:
                self.no(f"me.{name} is something to know, not to do", f"write me.{name} without brackets", n)
            self.no(f"there is no me.{name}(...)", f"use one of: {', '.join(METHODS)}", n)
        signature = inspect.signature(METHODS[name])
        try:
            given = signature.bind(None, *n.args, **{k.arg: k.value for k in n.keywords}).arguments
        except TypeError as e:
            self.no(f"me.{name}: {e}", f"it is me.{name}{str(signature).replace('(self, ', '(').replace('(self)', '()')}", n)
        self.program.does.add(name)
        if name == "do":
            return self.act(n, given)
        count = 0
        for p in list(signature.parameters.values())[1:]:
            v = given.get(p.name)
            if (name, p.name) in (("ready", "attack"), ("can", "attack"), ("attack", "name")):
                self.attack(v, f"the attack of me.{name}")
            elif name in ("near", "nearest") and p.name == "kinds":
                self.emit("const", self.whom(p.default if v is None else self.fixed(v, f"kinds= of me.{name}"), n))
            elif name == "find" and p.name == "block":
                all_ = self.fixed(v, "the block of me.find")
                self.emit("const", [self.noted(self.program.blocks, b) for b in _full([all_] if isinstance(all_, str) else all_, lambda c, f: self.no(c, f, n))])
            elif name in ("flag", "number"):
                self.emit("const", self.noted(self.program.flags if name == "flag" else self.program.numbers, self.text(v, f"the name of me.{name}")))
            elif v is None:
                self.emit("const", p.default)
            else:
                self.expr(v)
            count += 1
        self.emit("do", name, count)

    def attack(self, n, what: str) -> None:
        """The name of an attack: written out, a choice between written ones, or something that the game knows, such as a parameter."""
        if isinstance(n, ast.IfExp):
            self.expr(n.test)
            other = self.emit("unless", 0)
            self.attack(n.body, what)
            end = self.emit("jump", 0)
            self.land(other)
            self.attack(n.orelse, what)
            self.land(end)
        elif self.in_game(n):
            for one in self.written(n.args[0]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "pick" and n.args else ():
                self.noted(self.program.attacks, one)
            self.program.loose = True
            self.expr(n)
        else:
            self.emit("const", self.noted(self.program.attacks, self.text(n, what)))

    def in_game(self, n) -> bool:
        """Whether this can be a text that is only known in the game: a parameter, something that it remembers, or the answer of a function."""
        if isinstance(n, ast.Attribute) and self.is_me(n.value):
            return isinstance(self.program.memory.get(n.attr), str)
        return isinstance(n, ast.Subscript) or isinstance(n, (ast.Name, ast.Attribute)) and not self.outside(n)[0] \
            or isinstance(n, ast.Call) and (self.is_mine(n) or not self.outside(n.func)[0])

    def is_mine(self, n: ast.Call) -> bool:
        """Whether a function gets the creature, so that its answer is only known in the game."""
        return any(self.is_me(a) for a in n.args)

    @classmethod
    def written(cls, n) -> list[str]:
        """The texts in a list that is written out, also when it is a choice between two."""
        if isinstance(n, ast.IfExp):
            return [*cls.written(n.body), *cls.written(n.orelse)]
        return [x.value for x in n.elts if isinstance(x, ast.Constant) and isinstance(x.value, str)] if isinstance(n, (ast.List, ast.Tuple)) else []

    def text(self, n, what: str) -> str:
        v = self.fixed(n, what)
        if not isinstance(v, str) or not re.fullmatch(r"[a-z][a-z0-9_.]*", v):
            self.no(f"{what} is {v!r}, and that is no name", 'use a name such as "bite"', n)
        return v

    @staticmethod
    def noted(all_: list, one) -> str:
        if one not in all_:
            all_.append(one)
        return one

    def whom(self, given, n) -> list:
        """Words as they are, and names as their number in the list of kinds."""
        out = []
        for k in [given] if isinstance(given, str) else list(given):
            if k in ("player", "monster", "animal"):
                k += "s"
            if k in WORDS:
                out.append(k)
                continue
            from . import _names
            try:
                k = _names("behavior.mind", k, own=True)[0]
            except McfaError as e:
                self.no(e.cause, e.fix, n)
            self.noted(self.program.kinds, k)
            out.append(self.program.kinds.index(k))
        return out

    def act(self, n: ast.Call, given: dict) -> None:
        """me.do(...): what behavior.on does, made while the mod is built."""
        from . import _act
        who = given.pop("who", None)
        given.pop("self", None)
        try:
            one = _act({k: self.fixed(v, f"{k}= of me.do") for k, v in given.items()}, who is not None)
        except McfaError as e:
            self.no(e.cause, e.fix, n)
        self.expr(who) if who is not None else self.emit("const", None)
        self.emit("act", len(self.program.acts))
        self.program.acts.append(one)


def _filled_cell(c) -> bool:
    try:
        c.cell_contents
        return True
    except ValueError:
        return False


def _own(node):
    """What is in a function, without what is in functions and comprehensions inside it."""
    todo = list(ast.iter_child_nodes(node))
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.Lambda, ast.ListComp, ast.GeneratorExp)):
            todo += ast.iter_child_nodes(n)


def _waits(node) -> bool:
    return any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in _own(node))


def _full(names, no) -> list[str]:
    out = []
    for b in names:
        if not isinstance(b, str) or not re.fullmatch(r"#?([a-z0-9_.-]+:)?[a-z0-9_./-]+", b):
            no(f"{b!r} is not a block", 'use a name such as "campfire", or a tag such as "#logs"')
        out.append(f"#minecraft:{b[1:]}" if b[0] == "#" and ":" not in b else b)
    return out


def program(think, memory: dict) -> tuple[Program, bool]:
    """The program of a function, and whether it waits."""
    p = Program(memory)
    p.first = think.__name__
    if len(inspect.signature(think).parameters) != 1:
        raise McfaError("behavior.mind", f"{think.__name__}{inspect.signature(think)} has to take the creature and nothing else", "write def think(me): ... and let it remember the rest: behavior.mind(think, count=0)")
    p.add(think, (0,))
    return p, _waits(_source(think)[1])
