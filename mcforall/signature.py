"""What a function takes, as data: `mcfa describe <name> --json`. Limits and choices come out of the checks in its own code, so they are what it really refuses."""
import ast
import inspect
import re
import textwrap
from functools import lru_cache

from .words import USUAL

UNITS = ("blocks per second", "degrees per second", "seconds", "minutes", "degrees", "pixels", "blocks", "health points", "chunks", "kg per m³")


def takes(thing) -> list[dict]:
    """Every parameter: name, kind, type and default as they are written, whether it is required, what it is about, its unit, and between which numbers or out of which words it has to be."""
    text, refused = _text(thing), limits(thing)
    out = []
    for p in inspect.signature(thing).parameters.values():
        if p.name == "self":
            continue
        about = _told(p.name, text) or _borrowed(p.name, thing, text) or _sentence(f"`{p.name}`", text) or USUAL.get(p.name) or _sentence(p.name, text)
        found = {"name": p.name, "required": p.default is p.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)}
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            found["many"] = "names" if p.kind == p.VAR_KEYWORD else "values"
        if p.annotation is not p.empty:
            found["type"] = p.annotation if isinstance(p.annotation, str) else getattr(p.annotation, "__name__", str(p.annotation))
        if p.default is not p.empty:
            found["default"] = p.default if isinstance(p.default, (str, int, float, bool, type(None))) else [*p.default] if isinstance(p.default, tuple) else repr(p.default)
        if about:
            found["about"] = about
            number = re.search("float|int", str(found.get("type"))) or isinstance(p.default, (int, float)) and not isinstance(p.default, bool)
            if number and (units := [u for u in UNITS if re.search(rf"\b{u.removesuffix('s') if ' ' not in u else u}", about)]):
                found["unit"] = units[0]
        out.append(found | refused.get(p.name, {}))
    return out


def _text(thing) -> str:
    return " ".join((inspect.getdoc(thing) or "").split())


def _told(name: str, text: str) -> "str | None":
    """What a docstring says of a parameter, written as "name: ..."."""
    found = re.search(rf"(?:^|(?<=[.;,] )|(?<=\())(?:\w+, )*{name}(?:, \w+)*(?: and \w+)?(?: [^:.]{{0,40}})?: .*?(?=\. |\.$|$)", text)
    return found and found[0].strip()


def _sentence(name: str, text: str) -> "str | None":
    """The first sentence that uses it."""
    return next((s for s in re.split(r"(?<=[.]) ", text) if re.search(rf"(?<![\w.]){re.escape(name)}(?![\w=])", s)), None)


def _borrowed(name: str, thing, text: str) -> "str | None":
    """What another function says of it, when the docstring points there: "as in behavior.melee", "More in Model.bone"."""
    from .describe import catalog
    items = catalog()
    own = next((k.rpartition(".")[0] for k, v in items.items() if v is thing), "")
    named = r"[A-Za-z_]+(?:\.[a-z_]+)?"
    for word in re.findall(rf"\b(?:in|as) ({named})\b", text) + re.findall(rf"\b{named}\b", text):
        other = items.get(word) or items.get(f"{own}.{word}")
        if callable(other) and other is not thing and not inspect.isclass(other) and name in inspect.signature(other).parameters and (said := _told(name, _text(other))):
            return said
    return None


@lru_cache(None)
def limits(thing, deep: int = 2) -> dict[str, dict]:
    """{parameter: {"least", "most"} or {"choices"}} as the function itself, or one that it hands the parameter to, refuses anything else. "others": it takes more than those choices, see what it is about."""
    fields = getattr(thing, "LIMITS", None)
    if isinstance(fields, dict):
        return {k: {"least": low, "most": high} for k, (low, high) in fields.items()}
    thing = inspect.unwrap(thing.__init__ if inspect.isclass(thing) else thing)
    try:
        tree, known = ast.parse(textwrap.dedent(inspect.getsource(thing))), {p for p in inspect.signature(thing).parameters if p != "self"}
    except (OSError, TypeError, ValueError, SyntaxError):
        return {}
    out: dict[str, dict] = {}
    around = getattr(thing, "__globals__", {})

    def value(node):
        try:
            return ast.literal_eval(node)
        except ValueError:
            return around.get(node.id) if isinstance(node, ast.Name) and node.id not in known else None

    def number(node):
        v = value(node)
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def give(name, **what):
        if name in known and None not in what.values():
            out.setdefault(name, what)

    def conditions(test):
        """The parts of "a or b or c", each of which is enough to refuse; "x is not None and ..." is about x alone."""
        for part in test.values if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or) else [test]:
            if isinstance(part, ast.BoolOp) and isinstance(part.op, ast.And):
                free = [v for v in part.values if not (isinstance(v, ast.Compare) and isinstance(v.ops[0], ast.IsNot))]
                if len(free) != 1:
                    continue
                part = free[0]
            yield part

    loose = {n.id for a in ast.walk(tree) if isinstance(a, ast.Assign) and not isinstance(a.value, ast.BoolOp) for t in a.targets for n in ast.walk(t) if isinstance(n, ast.Name)}      # it may be another word first
    texts = {n: {c.args[0].id for c in ast.walk(outer.test) if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "isinstance" and isinstance(c.args[0], ast.Name)}
             for outer in ast.walk(tree) if isinstance(outer, ast.If) for n in outer.body}                                              # only a text has to be one of these
    for node in ast.walk(tree):
        if isinstance(node, (ast.Call, ast.Tuple)):
            row = node.args if isinstance(node, ast.Call) else node.elts
            for a, b, c, d in zip(row, row[1:], row[2:], row[3:]):
                if isinstance(a, ast.Constant) and isinstance(a.value, str) and any(isinstance(n, ast.Name) and n.id == a.value for n in ast.walk(b)):
                    give(a.value, least=number(c), most=number(d))
        if isinstance(node, ast.If) and any(isinstance(n, ast.Raise) for n in node.body):
            for part in conditions(node.test):
                inner = part.operand if isinstance(part, ast.UnaryOp) and isinstance(part.op, ast.Not) else None
                for c in [x for x in (inner.values if isinstance(inner, ast.BoolOp) and isinstance(inner.op, ast.And) else [inner]) if isinstance(x, ast.Compare)]:
                    if len(c.ops) == 2 and isinstance(c.comparators[0], ast.Name) and all(isinstance(o, (ast.Lt, ast.LtE)) for o in c.ops):
                        low = {"above": number(c.left)} if isinstance(c.ops[0], ast.Lt) else {"least": number(c.left)}
                        give(c.comparators[0].id, **low, **({"below": number(c.comparators[1])} if isinstance(c.ops[1], ast.Lt) else {"most": number(c.comparators[1])}))
                if isinstance(part, ast.Compare) and isinstance(part.ops[0], ast.NotIn) and isinstance(part.left, ast.Name):
                    some = value(part.comparators[0])
                    if isinstance(some, (tuple, list, set, frozenset, dict)) and some and all(isinstance(v, (str, int, bool, type(None))) for v in some):
                        name = part.left.id
                        give(name, choices=sorted(some) if isinstance(some, (set, frozenset)) else [*some], **({"others": True} if name in loose or name in texts.get(node, ()) else {}))
        if deep and isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            other = around.get(node.func.id)
            if not (inspect.isfunction(other) or inspect.isclass(other)) or other is thing or not getattr(other, "__module__", "").startswith("mcforall"):
                continue
            below = limits(other, deep - 1)
            names = list(inspect.signature(other).parameters)
            for field, arg in [*zip(names, node.args), *((k.arg, k.value) for k in node.keywords)]:
                if isinstance(arg, ast.Name) and arg.id in known and field in below:
                    out.setdefault(arg.id, below[field])
    return out
