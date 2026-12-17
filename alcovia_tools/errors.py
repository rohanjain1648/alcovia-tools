"""The four error codes a tool may return, and the exception that carries them."""


class ToolError(Exception):
    """Raised anywhere inside a tool. The dispatcher turns it into {"ok": false, "error": {...}}."""

    CODES = ("forbidden", "not_found", "invalid_request", "needs_clarification")

    def __init__(self, code: str, message: str):
        if code not in self.CODES:
            raise ValueError(f"unknown error code {code!r}")
        super().__init__(message)
        self.code = code
        self.message = message


def forbidden(message: str) -> ToolError:
    """The caller may not see this or do this (not linked to the student, or a programme limit)."""
    return ToolError("forbidden", message)


def not_found(message: str) -> ToolError:
    """The thing asked about does not exist (unknown id, or no roadmap yet)."""
    return ToolError("not_found", message)


def invalid(message: str) -> ToolError:
    """The arguments are missing or malformed, or ask for something that cannot be done as asked."""
    return ToolError("invalid_request", message)


def clarify(message: str) -> ToolError:
    """Only the user can resolve this: the model should ask them, then call again."""
    return ToolError("needs_clarification", message)
