"""The one error type users see: where it went wrong, why, and how to fix it."""
import difflib
import re


MOST = 1200        # characters of a cause or a fix: what somebody gave can be anything, also a whole picture


def _short(text: str) -> str:
    return text if len(text) <= MOST else f"{text[:MOST * 2 // 3]} ... {text[-MOST // 6:]}"


def meant(cause: str, fix: str) -> str:
    """The fix, with first the name that somebody probably meant, when the cause quotes a wrong one and the fix sums up the right ones."""
    names = re.match(r"use (?:one of: )?((?:[\w:.-]+, )+[\w:.-]+)", fix)
    names, wrong = names[1].split(", ") if names else [], re.findall(r"'([\w:.-]{3,})'", cause)
    for word in wrong:
        near = [n for n in names if len(n) > 2 and (n in word or word in n)] or difflib.get_close_matches(word, names, 1, 0.6)
        if near and word not in names:
            return f"did you mean {max(near, key=len)!r}? {fix[0].upper()}{fix[1:]}"
    return fix


class McfaError(Exception):
    """An error in a project or its environment, with the place, the cause and the fix."""

    def __init__(self, where: str, cause: str, fix: str):
        where, cause, fix = map(_short, (where, cause, meant(cause, fix)))
        super().__init__(f"{where}: {cause}\n  fix: {fix}")
        self.where, self.cause, self.fix = where, cause, fix

    def to_dict(self) -> dict:
        return {"where": self.where, "cause": self.cause, "fix": self.fix}


class Mistakes(McfaError):
    """All mistakes in the content of a project. It says of itself what the first one says. issues: what the checker finds in the rest."""

    def __init__(self, errors: list[McfaError], issues=()):
        super().__init__(errors[0].where, errors[0].cause, errors[0].fix)
        self.errors, self.issues = errors, list(issues)
