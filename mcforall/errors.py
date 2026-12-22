"""The one error type users see: where it went wrong, why, and how to fix it."""


MOST = 1200        # characters of a cause or a fix: what somebody gave can be anything, also a whole picture


def _short(text: str) -> str:
    return text if len(text) <= MOST else f"{text[:MOST * 2 // 3]} ... {text[-MOST // 6:]}"


class McfaError(Exception):
    """An error in a project or its environment, with the place, the cause and the fix."""

    def __init__(self, where: str, cause: str, fix: str):
        where, cause, fix = map(_short, (where, cause, fix))
        super().__init__(f"{where}: {cause}\n  fix: {fix}")
        self.where, self.cause, self.fix = where, cause, fix

    def to_dict(self) -> dict:
        return {"where": self.where, "cause": self.cause, "fix": self.fix}
