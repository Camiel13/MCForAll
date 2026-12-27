"""What the commands print of all issues: what says the same becomes one, told by the worst of them, and what is rare comes first."""
import re

MANY = 3                           # so many that say the same become one
NAMES = 4                          # of each kind of thing are named
PLACE = re.compile(r"\b(entity|variant|item|block|structure|effect|sound|music|menu|status|enchantment|clip|bone) '([^']+)'")
PLURAL = {"entity": "entities", "music": "music", "status": "statuses"}


def _alike(i) -> tuple:
    """The same for issues that say the same about something else: without names, numbers, and what stands between brackets."""
    bare = re.sub(r"\([^()]*\)", "", re.sub(r"'[^']*'", "''", i.cause))
    return i.level, i.never, i.where.partition(" ")[0], " ".join(re.sub(r"[-+]?\d+(\.\d+)?(x\d+(\.\d+)?)*", "0", bare).split())


def groups(issues: list) -> list[list]:
    """What says the same together, the worst of it first. In order: errors, each by itself, for all of them have to go; what can never work; and of the rest the rarest first."""
    kinds: dict[tuple, list] = {}
    for i in issues:
        kinds.setdefault(_alike(i), []).append(i)
    kinds = sorted(kinds.values(), key=lambda same: (same[0].level != "error", not same[0].never, len(same) if same[0].level != "error" else 0))
    out = []
    for same in kinds:
        same = sorted(same, key=lambda i: -i.size)
        out += [same] if len(same) >= MANY and same[0].level != "error" else [[i] for i in same]
    return out


def _names(counts: dict[str, int]) -> str:
    """Names with how often each, the most first. Left and right, and those that only differ in their number, are one: *_leg_foot, shard*."""
    like: dict[str, list] = {}
    for name, n in counts.items():
        like.setdefault(re.sub(r"\d+", "*", re.sub(r"(?<![a-z])(left|right)(?![a-z])", "*", name)), []).append((name, n))
    rows = sorted(((sum(n for _, n in them), them[0][0] if len(them) == 1 else short) for short, them in like.items()), key=lambda r: -r[0])
    return ", ".join(name + (f" ({n})" if len(rows) > 1 and n > 1 else "") for n, name in rows[:NAMES]) + (f" and {len(rows) - NAMES} more" if len(rows) > NAMES else "")


def also(first, others: list) -> str:
    """Where the rest of a group is, in one line."""
    found: dict[str, dict[str, int]] = {}
    for i in others:
        places = PLACE.findall(i.where)
        if not any(kind == "bone" for kind, _ in places):
            places += [p for p in PLACE.findall(i.cause) if p[0] == "bone"][:1] or [("", a) for a, b in zip(re.findall(r"'([^']+)'", i.cause), re.findall(r"'([^']+)'", first.cause)) if a != b][:1]
        for kind, name in dict.fromkeys(places):
            found.setdefault(kind, {})[name] = found.get(kind, {}).get(name, 0) + 1
    return "; ".join(f"{kind if len(names) == 1 else PLURAL.get(kind, kind + 's')} {_names(names)}" if kind else f"about {_names(names)}" for kind, names in found.items())


def lines(issues: list, everything: bool = False, place=lambda i: i.where, fixes: bool = True) -> list[str]:
    """To print. everything: each one apart. place: how to call where it is."""
    out = []
    for first, *others in ([[i] for i in issues] if everything else groups(issues)):
        out.append(f"{first.level}{', never works' if first.never and first.level == 'warn' else ''}: {place(first)}: {first.cause}" + (f"\n  fix: {first.fix}" if fixes else ""))
        if others:
            out[-1] += f"\n  and {len(others)} more like it: {also(first, others)}"
    return out
