"""Harness adapters normalize harness events into core.model.ToolCall values and encode Decisions for their harness.

The structural `HarnessAdapter` contract and temporary `AgentAdapter` alias live in
`sdlc_engine.core.contracts`. This package intentionally does not import them: guard hooks must not load `typing`.
`blocking_capable()` is the stdlib-only enforcement check adapters use before claiming synchronous blocking. Claude
Code's adapter is `claude_code.py`.
"""


def blocking_capable(capabilities, event):
    """Return true only for an explicitly declared native synchronous blocking event.

    Missing, malformed, unknown, sandboxed, and passive declarations all return false.
    """
    try:
        return capabilities.get(event) == "blocking"
    except Exception:  # noqa: BLE001 - malformed capability data fails closed
        return False
