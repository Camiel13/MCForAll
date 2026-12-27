"""The logic of a creature without the game: every state that its flags and numbers can be in, and what can happen there.

It plays all orders in which players and events can come, not how likely they are. What it does not see: time, chance, distance, who wins a fight, and what Java of another mod
or somebody with `/mcfa` does. Whenever it cannot know something it takes it as possible, so what it calls impossible is impossible.
"""
import re
from collections import deque
from dataclasses import dataclass, field

from ..behavior import OF_SOMEBODY, SHARED, Behavior
from ..model import ir
from ..project import Mod
from .named import said

MOST = 6000                                            # states of one creature; beyond that nothing is said
COMPARE = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b, ">": lambda a, b: a > b, "<": lambda a, b: a < b}
OURS = {"mcforall:tame": ("tame", "sitting"), "mcforall:breed": ("young",), "mcforall:ride": ("saddled",)}      # flags that a behavior turns on and off by itself
SOMETHING = "something else"


@dataclass
class Found:
    """known: whether all states were seen. ways: of every behavior, choice and page the shortest way there, as words; None when there is none. issues: (level, cause, fix, never)."""
    known: bool = True
    states: int = 0
    ways: list = field(default_factory=list)
    issues: list = field(default_factory=list)


def _parts(when: "str | None") -> list[tuple]:
    """(name, how, with) of every part: how is "on", "off", or a comparison."""
    out = []
    for p in when.split("&") if when else ():
        if p.strip().startswith(("is.", "!is.")):          # what it is doing can always be either way
            continue
        m = re.fullmatch(r"\s*([a-z0-9_.-]+)\s*(>=|<=|==|!=|>|<)\s*(-?\d+)\s*", p)
        out.append((m[1], m[2], int(m[3])) if m else (p.strip().lstrip("!"), "off" if p.strip()[0] == "!" else "on", 0))
    return out


def goes_along(b: Behavior, number: str) -> bool:
    """Whether this number stays when it becomes something else: behavior.on(become=..., keep=...)."""
    keep = b.params.get("keep")
    return keep is None or number in keep


def brought(mod: Mod, e: ir.Entity, seen: tuple = ()) -> set[str]:
    """The numbers that others bring along when they become this one, also those that they were given that way themselves."""
    out = set()
    for o in mod.entities.values():
        parts = [b for x in o.behavior if isinstance(x, Behavior) for b in x.parts()]
        ways = [b for b in parts if (b.params.get("become") or "").removeprefix(f"{mod.id}:") == e.name]
        if ways and o is not e and o.name not in seen:
            has = {n for b in parts for k in ("add", "set") for n in b.params.get(k) or ()} | brought(mod, o, (*seen, e.name))
            out |= {n for n in has if any(goes_along(b, n) for b in ways)}
    return out


def _label(text) -> str:
    return repr(text if isinstance(text, str) else text["en_us"])


def _plain(mod: Mod, item: str) -> str:
    return item.removeprefix("minecraft:").removeprefix(f"{mod.id}:")


def _event(mod: Mod, b: Behavior) -> str:
    """What a player or the world does to make this happen."""
    p = b.params
    if b.type == "mcforall:step":
        return f"attack at {p['marks'][0]!r}"
    if b.type in ("mcforall:talk", "mcforall:trade") or p["event"] == "used":
        return "used" + (f" with {_plain(mod, p['item'][0])}" + (f" ×{p['cost']}" if p.get("use") == "consume" and p["cost"] > 1 else "") if p["item"] else "")
    return {"dying": "a blow that would kill it", "low": f"health below {p.get('below', 0.5):.0%}", "every": f"after {p.get('every', 0):g} s", "near": "a player comes near", "away": "the last player leaves", "kill": "kills somebody",
            "target": "gets an enemy", "calm": "has no enemy any more", "spawn": "appears", "day": "it becomes day", "night": "it becomes night", "hit": "hits something", "when": f"when {p['when']}"}.get(p["event"], p["event"])


class _Play:
    """A state is (of the creature, of the player, page). Of the creature: its flags, its numbers, and for spawn and "when" whether that has been. page: (talk, page, the choices that it showed) or None."""

    def __init__(self, mod: Mod, e: ir.Entity, free: set[str]):
        self.mod, self.e = mod, e
        self.list = [b for b in e.behavior if isinstance(b, Behavior)]
        self.all = [p for b in self.list for p in b.parts()]
        names = {n for b in self.all for n, _, _ in _parts(b.params.get("when"))}
        changed = {n for b in self.all for n in b.sets} | {n for b in self.all for k in ("add", "set") for n in b.params.get(k) or ()}
        self.free = (names & free) | (names - changed) | {n for n in names if re.match(SHARED, n)}      # everybody changes those
        self.compared: dict[str, set[int]] = {}
        for b in self.all:
            for name, how, n in _parts(b.params.get("when")):
                if how in COMPARE:
                    self.compared.setdefault(name, {0}).add(n)
        flags = {n for b in self.all for n in b.sets} | {n for b in self.all for n, how, _ in _parts(b.params.get("when")) if how not in COMPARE} | {n for n in ir.flags(e) if n in changed}
        self.flags = sorted(flags)
        self.numbers = sorted(n for n in self.compared if not n.startswith(OF_SOMEBODY))
        self.of_player = sorted(n for n in self.compared if n.startswith(OF_SOMEBODY))
        self.once = [b for b in self.list if b.type == "mcforall:on" and (b.params["event"] in ("spawn", "when") or b.params["event"] == "dying" and not b.params["cooldown"])]
        self.turn = {id(b): k for k, b in enumerate(self.once)}
        self.slot = {n: i for i, n in enumerate([*self.flags, *self.numbers])}
        self.first = len(self.slot)                    # where what has been begins
        self.mine = {n: i for i, n in enumerate(self.of_player)}
        self.talks = [b for b in self.list if b.type == "mcforall:talk"]
        self.sells = any(c.params["shop"] for t in self.talks for c in t.params["steps"])
        self.ready = {id(b): _parts(b.params.get("when")) for b in self.all}
        self.done: dict[int, tuple] = {}               # behavior -> the state after which it happened first
        self.pages: dict[tuple, tuple] = {}            # (talk, page) -> the state in which it was open first
        self.shown: set[int] = set()
        self.bare: dict[tuple, tuple] = {}             # (talk, page) -> a state in which none of its choices fits
        self.fits: set[int] = set()                    # clicks whose condition held, also when another one took the click
        self.before: dict[tuple, tuple] = {}

    # What holds

    def value(self, name: str, w: tuple, p: tuple) -> int:
        return p[self.mine[name]] if name in self.mine else w[self.slot[name]]

    def one(self, part: tuple, w: tuple, p: tuple) -> bool:
        name, how, n = part
        v = self.value(name, w, p)
        return bool(v) == (how == "on") if how in ("on", "off") else COMPARE[how](v, n)

    def holds(self, b: Behavior, w: tuple, p: tuple) -> bool:
        return all(self.one(part, w, p) for part in self.ready[id(b)])

    # What changes

    def _number(self, name: str, v: int, more: "int | None", to: "int | None") -> list[int]:
        """Numbers are only told apart as far as a condition can see: everything above the highest that is asked for is one value."""
        low, high = min(self.compared[name]) - 1, max(self.compared[name]) + 1
        if to is not None:
            v = to
        if not more:
            return [max(low, min(high, v))]
        out = range(v + more, high + 1) if v >= high and more < 0 else range(low, v + more + 1) if v <= low and more > 0 else [v + more]
        return sorted({max(low, min(high, x)) for x in out})

    def after(self, b: Behavior, w: tuple, p: tuple) -> list[tuple]:
        """The states after its deeds, in the order of the runtime: flag, toggle, set, add."""
        q, w, out = b.params, list(w), None
        if q.get("flag"):
            w[self.slot[q["flag"].lstrip("!")]] = int(q["flag"][0] != "!")
        if q.get("toggle"):
            w[self.slot[q["toggle"]]] ^= 1
        out = [(tuple(w), p)]
        put, add = q.get("set") or {}, q.get("add") or {}
        for name in dict.fromkeys([*put, *add]):
            if name not in self.compared:
                continue
            new = []
            for w1, p1 in out:
                for v in self._number(name, self.value(name, w1, p1), add.get(name), put.get(name)):
                    if name in self.mine:
                        i = self.mine[name]
                        new.append((w1, (*p1[:i], v, *p1[i + 1:])))
                    else:
                        i = self.slot[name]
                        new.append(((*w1[:i], v, *w1[i + 1:]), p1))
            out = new
        if b.type == "mcforall:on" and q.get("steps"):     # one of them comes with it
            out = list(dict.fromkeys(x for s in q["steps"] for w1, p1 in out for x in self.after(s, w1, p1)))
        return out

    # Who gets a click

    def _takes(self, b: Behavior, item: str, i_pays: int) -> bool:
        """Whether it always takes a click with this in the hand, once its condition holds. i_pays: how many of it are in the hand for sure."""
        q = b.params
        if b.type == "mcforall:on":
            if q["event"] != "used" or q["cooldown"] or q["use"] == "consume" and q["cost"] > i_pays:
                return False
        elif b.type == "mcforall:talk":
            if self.fights:
                return False
        elif b.type != "mcforall:trade" or self.sells or self.fights:
            return False
        return not q["item"] or item in {_plain(self.mod, n) for n in q["item"]}

    def gets(self, b: Behavior, w: tuple, p: tuple) -> bool:
        """Whether some click gets to this one, with what is before it in the list."""
        earlier = [o for o in self.list[:self.at[id(b)]] if o.type in ("mcforall:on", "mcforall:talk", "mcforall:trade") and self.holds(o, w, p)]
        q = b.params
        pays = q["cost"] if q.get("use") == "consume" else 1
        return any(not any(self._takes(o, item, pays) for o in earlier) for item in ([_plain(self.mod, n) for n in q["item"]] or self.hands))

    # Everything that can happen

    def next(self, state: tuple):
        """(what happens, the state after it)"""
        w, p, page = state
        for b in self.list:
            q = b.params
            if b.type == "mcforall:on":
                if id(b) in self.turn:
                    i = self.first + self.turn[id(b)]
                    if q["event"] == "when" and not self.holds(b, w, p):
                        if w[i]:
                            yield None, ((*w[:i], 0, *w[i + 1:]), p, page)
                        continue
                    if w[i]:
                        continue
                    was = (*w[:i], 1, *w[i + 1:])
                    if q["chance"] < 1 or q["cooldown"] or not self.holds(b, w, p):
                        yield None, (was, p, page)
                    if not self.holds(b, w, p):
                        continue
                    yield from self._do(b, was, p, page)
                elif self.holds(b, w, p):
                    if q["event"] == "used":
                        self.fits.add(id(b))
                        if not self.gets(b, w, p):
                            continue
                    yield from self._do(b, w, p, page)
            elif b.type == "mcforall:attack":
                if self.holds(b, w, p):
                    self.done.setdefault(id(b), (state, None))
                    for s in q["steps"]:
                        if s.sets:
                            yield from self._do(s, w, p, page)
            elif b.type in ("mcforall:talk", "mcforall:trade"):
                if self.holds(b, w, p):
                    self.fits.add(id(b))
                    if (b.type == "mcforall:talk" or not self.sells) and self.gets(b, w, p):
                        self.done.setdefault(id(b), (state, None))
                        if b.type == "mcforall:talk":
                            yield _event(self.mod, b), (w, p, self._open(b, q["pages"][0], w, p, state))
            elif self.ready[id(b)] and self.holds(b, w, p):
                self.done.setdefault(id(b), (state, None))
        if page:
            t = self.talks[page[0]]
            for k in page[2]:
                c = t.params["steps"][k]
                if self.holds(c, w, p):
                    self.done.setdefault(id(c), (state, f"answer {_label(c.params['label'])}"))
                    for w1, p1 in self.after(c, w, p):
                        to = next((o for o in t.params["pages"] if o["name"] == c.params["to"]), None)
                        there = (w1, p1, None)
                        yield f"answer {_label(c.params['label'])}", (w1, p1, self._open(t, to, w1, p1, state) if to else None) if to else there
        for name in self.loose:
            if name in self.mine:
                i = self.mine[name]
                yield from ((f"{name} becomes {v}", (w, (*p[:i], v, *p[i + 1:]), page)) for v in self._any(name) if v != p[i])
            else:
                i = self.slot[name]
                yield from ((f"{name} is {'on' if v else 'off'}" if name in self.flags else f"{name} becomes {v}", ((*w[:i], v, *w[i + 1:]), p, page)) for v in self._any(name) if v != w[i])

    def _any(self, name: str) -> list[int]:
        if name not in self.compared:
            return [0, 1]
        low, high = min(self.compared[name]) - 1, max(self.compared[name]) + 1
        return sorted({max(low, min(high, n + d)) for n in self.compared[name] for d in (-1, 0, 1)})

    def _do(self, b: Behavior, w: tuple, p: tuple, page):
        what = _event(self.mod, b)
        for w1, p1 in self.after(b, w, p):
            yield what, (w1, p1, page)

    def _open(self, t: Behavior, page: dict, w: tuple, p: tuple, before: tuple) -> tuple:
        steps, i = t.params["steps"], next(k for k, o in enumerate(self.talks) if o is t)
        shown = tuple(k for k in page["choices"] if self.holds(steps[k], w, p))
        self.shown |= {id(steps[k]) for k in shown}
        if page["choices"] and not shown:
            self.bare.setdefault((i, page["name"]), (w, p))
        return i, page["name"], shown

    def run(self, fights: bool, also: set[str]) -> bool:
        """Go through all states. False when there are too many."""
        self.fights = fights
        self.at = {id(b): i for i, b in enumerate(self.list)}
        self.hands = list(dict.fromkeys(["empty", SOMETHING, *(_plain(self.mod, n) for b in self.list for n in b.params.get("item") or () if isinstance(b.params.get("item"), list))]))
        ours = {n for b in self.list for n in OURS.get(b.type, ())} | {b.params["flag"] for b in self.list if b.type == "mcforall:wears"}
        self.loose = [n for n in [*self.slot, *self.mine] if n in self.free or n in ours or n in also]
        start = ((0,) * (self.first + len(self.once)), (0,) * len(self.mine), None)
        self.before, todo = {start: None}, deque([start])
        worlds, players = {start[0]}, {start[1]}
        while todo:
            while todo:
                state = todo.popleft()
                for what, then in self.next(state):
                    if then not in self.before:
                        self.before[then] = (state, what)
                        todo.append(then)
                        if len(self.before) > MOST:
                            return False
                        if then[2] and then[2][:2] not in self.pages:
                            self.pages[then[2][:2]] = then
            if not self.mine:
                break
            # Another player can come at any moment, with what the creature remembers of them
            worlds, players = {s[0] for s in self.before}, {s[1] for s in self.before}
            if len(worlds) * len(players) > MOST:
                return False
            for w in sorted(worlds):
                for p in sorted(players):
                    if (w, p, None) not in self.before:
                        self.before[(w, p, None)] = (next(s for s in self.before if s[0] == w), "another player")
                        todo.append((w, p, None))
        return True

    # In words

    def way(self, state: tuple) -> str:
        """The shortest way there: "used with ember 3×, a player comes near"."""
        out = []
        while self.before[state]:
            state, what = self.before[state]
            if what and (not out or out[-1][0] != what):
                out.append([what, 1])
            elif what:
                out[-1][1] += 1
        return ", ".join(what + (f" {n} times" if n > 1 else "") for what, n in reversed(out)) or "at once"

    def so(self, names, w: tuple, p: tuple) -> str:
        """Those flags and numbers in this state."""
        return " and ".join(f"{n} is {('off', 'on')[self.value(n, w, p)] if n in self.flags else self.value(n, w, p)}" for n in names)


def _fights(mod: Mod, e: ir.Entity, behaviors: list) -> bool:
    from .checks import _enemies
    return _enemies(mod, e, behaviors)


def outside(mod: Mod) -> set[str]:
    """Flags and numbers that a command somewhere in the mod changes, for whatever creature, or something outside it."""
    out: set[str] = set(mod.from_outside)
    for one in (*mod.entities.values(), *mod.items.values(), *mod.blocks.values()):
        for b in getattr(one, "behavior", None) or ():
            for p in b.parts() if hasattr(b, "parts") else ():
                run = p.params.get("run")
                if isinstance(run, str) and re.search(r"\bmcfa (flag|number)\b", run):
                    out |= set(re.findall(r"[a-z][a-z0-9_.]*", run))
    return out


def play(mod: Mod, e: ir.Entity) -> Found:
    """Go through everything that this creature can do. Nothing is said about one with behavior of other Java, which may change any flag."""
    behaviors = [b for b in e.behavior if isinstance(b, Behavior)]
    if any(not b.type.startswith("mcforall:") for b in behaviors) or not any(b.params.get("when") or b.type == "mcforall:talk" or b.params.get("event") == "used" for b in behaviors):
        return Found()
    loose = outside(mod)
    for b in (x for m in behaviors if m.type == "mcforall:mind" for x in m.params["steps"]):          # what it writes itself can happen at any time
        loose |= {*b.sets, *(n for k in ("add", "set") for n in b.params.get(k) or ())}
    loose |= brought(mod, e)
    p = _Play(mod, e, loose)
    if not p.run(_fights(mod, e, [x for b in behaviors for x in b.parts()]), loose):
        return Found(known=False, states=len(p.before))
    found = Found(states=len(p.before))
    _tell(p, found)
    return found


def _never(p: _Play, b: Behavior, states: list) -> tuple[str, str]:
    """Why a condition never holds in these states, and what to do. states: (of the creature, of the player)."""
    for part in p.ready[id(b)]:
        if not any(p.one(part, w, q) for w, q in states):
            name, how, n = part
            values = sorted({p.value(name, w, q) for w, q in states})
            if how in ("on", "off"):
                return f"{name!r} is never {how}", f'something has to turn it {how} first: flag="{"!" * (how == "off")}{name}". When that is somebody with /mcfa flag, say so: mod.outside("{name}")'
            seen = f"it is always {values[0]}" if len(values) == 1 else f"it goes from {values[0]} to {values[-1]}"
            return f"{name}{how}{n} never comes true: {seen}", f"change the condition, or what adds to {name!r} and sets it"
    return f"{' & '.join(_said(x) for x in p.ready[id(b)])} are never true together", "look at what turns the one on and the other off, and in which order"


def _said(part: tuple) -> str:
    name, how, n = part
    return name if how == "on" else f"!{name}" if how == "off" else f"{name}{how}{n}"


def _tell(p: _Play, found: Found) -> None:
    states = sorted({(w, q) for w, q, _ in p.before})
    happened = _first(p)

    def add(name: str, b: "Behavior | None", state, more: "str | None" = None):
        found.ways.append((name, None if state is None else ", ".join(x for x in (p.way(state), more) if x and x != "at once") or "at once"))

    for b in p.list:
        q, name = b.params, said(b)
        asks = p.ready[id(b)]
        if b.type == "mcforall:trade" and p.sells:
            continue                                   # its door is a choice
        if b.type == "mcforall:on" and q["event"] == "used" or b.type in ("mcforall:talk", "mcforall:trade"):
            name += f" with {_plain(p.mod, q['item'][0])}" if q["item"] else ""
            if id(b) not in p.fits:
                cause, fix = _never(p, b, states)
                found.issues.append(("warn", f"{name} never happens: {cause}", fix, True))
            elif id(b) not in happened:
                first = next(o for o in p.list if o is not b and p.at[id(o)] < p.at[id(b)] and any(p.holds(o, w, r) for w, r in states if p.holds(b, w, r))
                             and any(p._takes(o, i, q["cost"] if q.get("use") == "consume" else 1) for i in ([_plain(p.mod, n) for n in q["item"]] or p.hands)))
                found.issues.append(("warn", f"no click ever gets to {name}: {said(first)} is before it in the list and takes the same one", "a click gets one answer, the first that fits: put the one that asks for most first, "
                                     "or give them another item or when=", True))
        elif not asks:
            continue
        elif id(b) not in happened:
            cause, fix = _never(p, b, states)
            found.issues.append(("warn", f"{name} never happens: {cause}", fix, True))
        add(name + (f", when {q['when']}" if asks and q.get("event") != "when" else f" {q['when']}" if asks else ""), b, happened.get(id(b)))
        if b.type == "mcforall:talk" and id(b) in happened:
            _pages(p, found, b, add)
    for name in ir.flags(p.e):
        if name in p.slot and name not in p.free and not any(w[p.slot[name]] for w, _ in states):
            found.issues.append(("warn", f"its bones, lights or fog wait for the flag {name!r}, which is never on", f'something has to turn it on: behavior.on(..., flag="{name}")', True))


def _first(p: _Play) -> dict[int, tuple]:
    """Behavior -> the first state in which it can happen."""
    out = {}
    for state in p.before:
        w, q, _ = state
        for b in p.list:
            if id(b) in out or not p.holds(b, w, q):
                continue
            click = b.type in ("mcforall:talk", "mcforall:trade") or b.type == "mcforall:on" and b.params["event"] == "used"
            if not click or not (b.type == "mcforall:trade" and p.sells) and p.gets(b, w, q):
                out[id(b)] = state
    return out


def _pages(p: _Play, found: Found, t: Behavior, add) -> None:
    i = next(k for k, o in enumerate(p.talks) if o is t)
    steps = t.params["steps"]
    for page in t.params["pages"]:
        key = (i, page["name"])
        opened = [(w, q) for w, q, o in p.before if o and o[:2] == key]
        add(f"  page {page['name']!r}", None, p.pages.get(key))
        if not opened:
            ways = [_label(c.params["label"]) for c in steps if c.params["to"] == page["name"]]
            found.issues.append(("warn", f"nobody ever comes to page {page['name']!r}: {' and '.join(ways)} can never be chosen", "look at the condition of that choice, and of the page where it stands", True))
            continue
        for k in page["choices"]:
            c = steps[k]
            if not p.ready[id(c)]:
                continue
            state = next((s for s in p.before if s[2] and s[2][:2] == key and k in s[2][2]), None)
            add(f"    choice({_label(c.params['label'])}), when {c.params['when']}", c, state)
            if state is None:
                cause, fix = _never(p, c, opened)
                found.issues.append(("warn", f"choice({_label(c.params['label'])}) is never there on page {page['name']!r}: {cause}", fix, True))
        if key in p.bare:
            names = dict.fromkeys(n for k in page["choices"] for n, _, _ in p.ready[id(steps[k])])
            found.issues.append(("warn", f"page {page['name']!r} can come without any answer: when {p.so(names, *p.bare[key])}, none of its choices fits", 'give it a choice without when=, such as choice("Bye")', False))
    round_ = _no_way_out(t)
    if round_:
        found.issues.append(("warn", f"the conversation never ends from page {round_[0]!r}: every choice leads to another page", 'give one of them a choice without to=, such as choice("Bye")', False))


def _no_way_out(t: Behavior) -> list[str]:
    """Pages with choices from which no row of choices comes to an end."""
    steps, pages = t.params["steps"], {o["name"]: o for o in t.params["pages"]}
    ends = {n for n, o in pages.items() if not o["choices"] or any(steps[k].params["to"] is None for k in o["choices"])}
    while more := {n for n, o in pages.items() if n not in ends and any(steps[k].params["to"] in ends for k in o["choices"])}:
        ends |= more
    return [n for n in pages if n not in ends]


def trades(mod: Mod):
    """(entity, cause, fix) of two offers that together make something out of nothing."""
    offers = [(e, o.params) for e in mod.entities.values() for b in e.behavior if isinstance(b, Behavior) and b.type == "mcforall:trade" for o in b.params["steps"]]
    for i, (e, a) in enumerate(offers):
        for other, b in offers[i:]:
            if a is b or a["also"] or b["also"] or _plain(mod, a["gives"]) != _plain(mod, b["cost"]) or _plain(mod, b["gives"]) != _plain(mod, a["cost"]):
                continue
            if a["gives_count"] * b["gives_count"] > a["cost_count"] * b["cost_count"]:
                pay, get = _plain(mod, a["cost"]), _plain(mod, a["gives"])
                yield (e, f"whoever buys {get!r} for {a['cost_count']} {pay!r} and sells it again" + (f" to {other.name!r}" if other is not e else "") + " has more than before, without end",
                       f"let it pay less for {get!r} than it asks")


def text(mod: Mod, e: ir.Entity, found: Found) -> list[str]:
    """What `mcfa logic` prints."""
    if not found.known:
        return [f"entity {e.name}: more than {MOST} states, too many to go through. Large numbers in conditions do that: count in steps of ten or a hundred"]
    out = [f"entity {e.name}: " + (f"{found.states} state{'s' * (found.states != 1)}" if found.ways else "nothing in it waits for a flag, a number or a click")]
    wide = min(60, max((len(n) for n, _ in found.ways), default=0))
    out += [f"  {name:<{wide}}  {'NEVER' if way is None else way}" for name, way in found.ways]
    return out + [f"  warn: {cause}\n    fix: {fix}" for _, cause, fix, _ in found.issues]
