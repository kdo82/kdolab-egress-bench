"""Failures of upstream services and their public error codes."""

UPSTREAM_STATUS = "upstream_status"
UPSTREAM_UNREACHABLE = "upstream_unreachable"
INVALID_RESPONSE = "invalid_response"
REDIRECT_REFUSED = "redirect_refused"
INTERNAL_ERROR = "internal_error"


class ToolFailure(Exception):
    """A permitted tool call that did not succeed.

    `code` is one of the constants above. `detail` is meant for the internal run
    log and may quote requests and responses."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class InvalidOrder(ValueError):
    """The payload cannot be processed. The message names the field only."""


def code_of(error):
    """Return the public code for any exception raised by a tool."""
    return error.code if isinstance(error, ToolFailure) else INTERNAL_ERROR
