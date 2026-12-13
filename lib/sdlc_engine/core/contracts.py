"""The port contracts (0028 R-5): what an implementation must provide, written down for the later adapters.

Each is a `typing.Protocol`, checked structurally, so a module conforms as a class does and nothing subclasses them.
They describe what exists today and add no behavior; `core.port.decide(ToolCall) -> Decision` stays the core's only
entry point. **No hook path imports this module**: `typing` costs about 8 ms per process (tests/test_core.py
`Contracts.test_hook_path_imports`).

  AgentAdapter  a coding agent's hook protocol, turned into ToolCalls and back (`adapters/claude_code.py`).
  ForgeAdapter  the trust anchor the CI audit reads from the target branch (`approvals.py`, from git).
  AuditSink     where a decision record would go (no implementation yet).
"""

from typing import Any, Mapping, Optional, Protocol, Sequence, Tuple, runtime_checkable

from .model import Decision, ToolCall


@runtime_checkable
class AgentAdapter(Protocol):
    """A coding agent's adapter, run by its hook scripts: it turns the agent's payload into a ToolCall, asks the
    port, and turns the Decision into what the agent reads (for Claude Code, exit 0 or exit 2 and a message)."""

    HOOKS: Mapping[str, Any]  # the hook name, as the shell adapter passes it → the guard it runs

    def to_call(self, name: str, data: Mapping[str, Any], raw: str, env: Mapping[str, str]) -> ToolCall:
        """The normalized ToolCall for hook `name`, from the parsed payload, its raw text and the environment."""

    def main(self, argv: Sequence[str]) -> int:
        """The hook process: read the payload, decide, write the result; the exit status the agent reads."""


@runtime_checkable
class ForgeAdapter(Protocol):
    """What the CI audit (`sdlc validate --ci --base`) reads from the forge: the trust anchor of the target branch
    and the signature of an approval commit. Today both come from git (`approvals.py`); PR or MR metadata is for the
    intent that adds a second forge."""

    def trust(self, root: Any, base: Optional[str] = None, warnings: Optional[list] = None) -> Tuple[Any, Any, Any]:
        """(config, allowed-signers text, legacy approval shas), from `base` when given: a change can't vouch for
        itself."""

    def signature(self, root: Any, sha: str, signers: str) -> str:
        """git's `%G?` letter for commit `sha`, verified against the allowed-signers text (`G`: a good signature by an
        allow-listed key)."""


@runtime_checkable
class AuditSink(Protocol):
    """Where a decision record goes: one call per decided ToolCall. No implementation yet (contract only)."""

    def record(self, call: ToolCall, decision: Decision) -> None:
        """Record one decision; never decides or changes it."""
