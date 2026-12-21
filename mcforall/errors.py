"""The one error type users see: where it went wrong, why, and how to fix it."""


class McfaError(Exception):
    """An error in a project or its environment, with the place, the cause and the fix."""

    def __init__(self, where: str, cause: str, fix: str):
        super().__init__(f"{where}: {cause}\n  fix: {fix}")
        self.where, self.cause, self.fix = where, cause, fix

    def to_dict(self) -> dict:
        return {"where": self.where, "cause": self.cause, "fix": self.fix}
