"""ToolArgError -- raised by a vet()-wrapped tool when args don't match schema."""

from __future__ import annotations

from typing import Any


class ToolArgError(Exception):
    """Raised by a vetted tool when validation fails BEFORE the tool runs.

    Carries enough structured info to send back to an LLM as a tool_result
    with ``is_error=True`` so the next-turn retry has the validation error
    as context.

    Attributes:
        tool: Name of the tool that rejected the args.
        validation_error: The validator's error string.
        attempted_args: The args that were rejected (renamed from args to avoid BaseException.args conflict).
    """

    def __init__(
        self, tool_name: str, validation_error: str, attempted_args: Any
    ) -> None:
        super().__init__(
            "agentvet: invalid args for tool '" + tool_name + "' -- " + validation_error
        )
        self.name = "ToolArgError"
        self.tool = tool_name
        self.validation_error = validation_error
        self.attempted_args = attempted_args

    def to_llm_feedback(self) -> str:
        """Return a string suitable for the LLM to read and retry with.

        Includes the tool name, the validation error, and an explicit
        "call again with corrected args" instruction so the next-turn
        behaviour is unambiguous.
        """
        return (
            "Tool '" + self.tool + "' rejected the arguments. "
            "Validation error: " + self.validation_error + ".\n\n"
            "Call '" + self.tool + "' again with corrected arguments that "
            "match the tool's input schema."
        )
