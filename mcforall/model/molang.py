"""The small language of formulas in clips of Bedrock and Blockbench, such as `math.sin(query.anim_time * 360) * 5`. As far as a clip needs it: numbers that depend on the time."""
import math
import re

TOKEN = re.compile(r"\s*(?:(\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+)f?|([A-Za-z_][\w.]*)|(&&|\|\||\?\?|[<>=!]=|[-+*/()<>?:!,;]))")
TIMES = {"query.anim_time", "q.anim_time", "query.life_time", "q.life_time", "query.state_time", "time"}
CONSTANTS = {"math.pi": math.pi, "true": 1.0, "false": 0.0}


def _over(a, b):
    return a / b if b else 0.0


FUNCTIONS = {
    "sin": lambda a: math.sin(math.radians(a)), "cos": lambda a: math.cos(math.radians(a)), "asin": lambda a: math.degrees(math.asin(max(-1, min(1, a)))),
    "acos": lambda a: math.degrees(math.acos(max(-1, min(1, a)))), "atan": lambda a: math.degrees(math.atan(a)), "atan2": lambda a, b: math.degrees(math.atan2(a, b)),
    "abs": abs, "ceil": math.ceil, "floor": math.floor, "trunc": math.trunc, "round": lambda a: math.floor(a + 0.5), "exp": lambda a: math.exp(min(a, 60)), "ln": lambda a: math.log(a) if a > 0 else 0.0,
    "sqrt": lambda a: math.sqrt(max(a, 0)), "pow": lambda a, b: a ** b if a >= 0 or b == int(b) else 0.0, "mod": lambda a, b: math.fmod(a, b) if b else 0.0, "min": min, "max": max,
    "clamp": lambda a, low, high: max(low, min(high, a)), "lerp": lambda a, b, t: a + (b - a) * t, "hermite_blend": lambda t: 3 * t * t - 2 * t ** 3, "sign": lambda a: 1.0 if a >= 0 else -1.0,
}


class Formula:
    """One of them, read once. unknown: names in it that only the game knows; they count as 0."""

    def __init__(self, text: str, known: "dict | None" = None):
        self.unknown: set[str] = set()
        self._known = known or {}                      # name -> function of the time
        self._tokens, at, text = [], 0, text.strip().rstrip(";")
        while at < len(text):
            m = TOKEN.match(text, at)
            if m is None:
                raise ValueError(f"{text!r} at {text[at:at + 10]!r}")
            self._tokens.append((("number", float(m[1])) if m[1] else ("name", m[2].lower()) if m[2] else ("sign", m[3])))
            at = m.end()
            at += len(text[at:]) - len(text[at:].lstrip())
        self._at = 0
        self.at = self._choice() if self._tokens else (lambda t: 0.0)          # at(seconds) -> number
        if self._at < len(self._tokens):
            raise ValueError(f"{text!r} goes on after its end")

    def _next(self, *signs) -> "str | None":
        if self._at < len(self._tokens) and self._tokens[self._at][0] == "sign" and self._tokens[self._at][1] in signs:
            self._at += 1
            return self._tokens[self._at - 1][1]
        return None

    def _must(self, sign: str):
        if not self._next(sign):
            raise ValueError(f"{sign!r} is missing")

    def _choice(self):
        a = self._level(0)
        if not self._next("?"):
            return a
        b = self._choice()
        c = self._choice() if self._next(":") else (lambda t: 0.0)
        return lambda t: b(t) if a(t) else c(t)

    LEVELS = [{"??": lambda a, b: a}, {"||": lambda a, b: float(bool(a or b))}, {"&&": lambda a, b: float(bool(a and b))},
              {"==": lambda a, b: float(a == b), "!=": lambda a, b: float(a != b)}, {"<": lambda a, b: float(a < b), ">": lambda a, b: float(a > b), "<=": lambda a, b: float(a <= b), ">=": lambda a, b: float(a >= b)},
              {"+": lambda a, b: a + b, "-": lambda a, b: a - b}, {"*": lambda a, b: a * b, "/": _over}]

    def _level(self, n: int):
        if n == len(self.LEVELS):
            return self._one()
        out = self._level(n + 1)
        while sign := self._next(*self.LEVELS[n]):
            out = (lambda t, a=out, b=self._level(n + 1), do=self.LEVELS[n][sign]: do(a(t), b(t)))
        return out

    def _one(self):
        if sign := self._next("-", "+", "!"):
            a = self._one()
            return {"-": lambda t: -a(t), "+": a, "!": lambda t: float(not a(t))}[sign]
        if self._next("("):
            a = self._choice()
            self._must(")")
            return a
        kind, what = self._tokens[self._at] if self._at < len(self._tokens) else ("end", None)
        if kind not in ("number", "name"):
            raise ValueError("a number is missing")
        self._at += 1
        if kind == "number":
            return lambda t: what
        given = []
        if self._next("("):
            while not self._next(")"):
                given.append(self._choice())
                self._next(",")
        if what in self._known:
            return self._known[what]
        if what in TIMES:
            return lambda t: t
        if what in CONSTANTS:
            return lambda t: CONSTANTS[what]
        do = FUNCTIONS.get(what.removeprefix("math.")) if what.startswith("math.") else None
        if do is None:
            self.unknown.add(what)
            return lambda t: 0.0
        try:
            do(*[1.0] * len(given))
        except TypeError:
            raise ValueError(f"{what} with {len(given)} numbers") from None
        return lambda t: float(do(*[a(t) for a in given]))


def number(value, known: "dict | None" = None) -> "float | Formula":
    """What a file has for a number: a number, one as text, or a formula."""
    if isinstance(value, bool) or value is None:
        return float(value or 0)
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(value.strip() or 0)
    except ValueError:
        return Formula(value, known)
