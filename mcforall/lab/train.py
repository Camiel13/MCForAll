"""`mcfa lab train`: the numbers that a mind remembers get better by trying. It fights again and again, much faster than usual, and keeps what works.

No network is trained: a mind stays code that somebody can read, and only its numbers change. That needs some dozens of fights and not millions. What comes out is tried on land and against a player that it was not
trained with, next to the numbers that it had, because it may only have learned those few fights by heart.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass

from ..errors import McfaError
from . import behave

FIGHTS = (("flat", 1), ("rough", 2))                   # (land, seed) that it learns with
UNSEEN = (("flat", 11), ("rough", 12))
WHERE = "lab train"


@dataclass
class Range:
    """A number that may change."""
    name: str
    least: float
    most: float
    whole: bool

    def fit(self, v: float) -> float:
        v = min(self.most, max(self.least, v))
        return round(v) if self.whole else float(f"{v:.3g}")


@dataclass
class Goal:
    """What is better: more of it, less of it, or as near as possible to a value."""
    name: str
    way: int = 1
    value: "float | None" = None

    def score(self, m: dict, first: dict) -> float:
        v = float(m.get(self.name) or 0)
        if self.value is not None:
            return -abs(v - self.value) / max(1, abs(self.value))
        return self.way * v / max(1, abs(float(first.get(self.name) or 0)))


def ranges(texts, remembers: dict) -> list[Range]:
    """`keep=2..8` for each. Those that begin with whole numbers and have whole borders stay whole."""
    out, numbers = [], [k for k, v in remembers.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    for t in texts:
        m = re.fullmatch(r"(\w+)=(-?[\d.]+)\.\.(-?[\d.]+)", t)
        if not m:
            raise McfaError(WHERE, f"{t!r} does not say between which numbers", "write a name with the least and the most, such as patience=0.5..3")
        if m[1] not in numbers:
            raise McfaError(WHERE, f"its mind remembers no number {m[1]!r}", f"use one of: {', '.join(numbers)}" if numbers else "let it remember one: behavior.mind(think, patience=1.5), and use me.patience")
        try:
            a, b = float(m[2]), float(m[3])
        except ValueError:
            raise McfaError(WHERE, f"{t!r} has no numbers", "write patience=0.5..3") from None
        if a >= b:
            raise McfaError(WHERE, f"{t!r}: the first has to be the least", f"write {m[1]}={m[3]}..{m[2]}")
        out.append(Range(m[1], a, b, isinstance(remembers[m[1]], int) and "." not in m[2] + m[3]))
    if not out:
        raise McfaError(WHERE, "it does not say what may change", f"name numbers that its mind remembers with their borders: {' '.join(f'{n}=1..5' for n in numbers) or 'patience=0.5..3'}")
    return out


def goals(text: str, known) -> list[Goal]:
    """"hits", "-spin", "hits=10", or some of those with commas."""
    out = []
    for t in text.split(","):
        m = re.fullmatch(r"\s*(-?)(\w+)(?:=([\d.]+))?\s*", t)
        if not m or m[2] not in known:
            raise McfaError(WHERE, f"--goal: {t.strip()!r} is nothing that is measured", f"use one of: {', '.join(known)}; -spin for as little as possible, hits=10 for as near as possible to 10")
        out.append(Goal(m[2], -1 if m[1] else 1, float(m[3]) if m[3] else None))
    return out


def mean(all_: list[dict]) -> dict:
    """One set of numbers for some fights, and how many things are worth a look."""
    names = [k for k, v in all_[0].items() if isinstance(v, (int, float)) or v is None]
    out = {k: sum(float(m[k] or 0) for m in all_) / len(all_) for k in names if all(k in m for m in all_)}
    return {**out, "wrong": sum(len(behave.wrong(m)) for m in all_) / len(all_)}


def better(start: dict, may: list[Range], want: list[Goal], tries: int, fight, seed: int = 1, tell=lambda i, v, s, new: None) -> tuple[dict, list]:
    """Tries other numbers, near the best ones or anywhere, and returns the best with all that was tried: (numbers, score, what was measured). fight(numbers) measures."""
    dice = random.Random(seed)
    first = fight(start)
    judge = lambda m: sum(g.score(m, first) for g in want) - 0.5 * max(0, m["wrong"] - first["wrong"])          # noqa: E731
    best, top = dict(start), judge(first)
    tried = [(best, top, first)]
    tell(0, best, top, True)
    for i in range(1, tries + 1):
        width = 0.3 * (1 - i / (tries + 1)) + 0.05     # it looks further away at first
        now = dict(best)
        for r in may:
            now[r.name] = r.fit(dice.uniform(r.least, r.most) if i <= max(2, tries // 4) or dice.random() < 0.1 else best[r.name] + dice.gauss(0, 1) * width * (r.most - r.least))
        if any(now == t for t, _, _ in tried):
            continue
        m = fight(now)
        s = judge(m)
        tried.append((now, s, m))
        if new := s > top:
            best, top = now, s
        tell(i, now, s, new)
    return best, tried
