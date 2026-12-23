"""The port contracts (0028 R-5): what an implementation must provide, written down for the later adapters.

Each is a `typing.Protocol`, checked structurally, so a module conforms as a class does and nothing subclasses them.
They describe what exists today and add no behavior; `core.port.decide(ToolCall) -> Decision` stays the core's only
entry point. **No hook path imports this module**: `typing` costs about 8 ms per process (tests/test_core.py
`Contracts.test_hook_path_imports`).

  HarnessAdapter  a coding harness's hook protocol, turned into ToolCalls and back (`adapters/claude_code.py`).
  AgentAdapter   temporary compatibility alias for HarnessAdapter (0031; removal needs a later intent).
  ForgeAdapter  what the CI audit reads from the forge (0029): the target branch's config and roles, a change's
                reviews and the changes a commit belongs to (`forges/github.py`, `forges/gitlab.py` since 0030).
  Review        one review of a change, as a ForgeAdapter returns it.
  AuditSink     where a decision record goes (`audit.py`'s FileAuditSink since 0048).
"""

from typing import Any, Literal, Mapping, NamedTuple, Optional, Protocol, Sequence, Tuple, runtime_checkable

from .model import Decision, ToolCall


@runtime_checkable
class HarnessAdapter(Protocol):
    """A coding harness's adapter: it normalizes a harness event into a ToolCall, asks the deterministic port, and
    encodes the Decision for that harness. Enforcement capability and wire behavior are harness-specific; this
    contract does not imply that every harness can block execution. Before promising required synchronous blocking,
    an adapter must use `adapters.blocking_capable(CAPABILITIES, event)`: absent, malformed, unknown, sandboxed or
    passive capability values return false and must fail closed."""

    HOOKS: Mapping[str, Any]  # harness event name → the guard it runs
    CAPABILITIES: Mapping[str, "EnforcementMode"]  # event name → declared enforcement mode

    def to_call(self, name: str, data: Mapping[str, Any], raw: str, env: Mapping[str, str]) -> ToolCall:
        """The normalized ToolCall for hook `name`, from the parsed payload, its raw text and the environment."""

    def main(self, argv: Sequence[str]) -> int:
        """The harness entry point: read/normalize an event, decide, encode the response; return its process status."""


# 0031 compatibility window: downstream users of the old name continue to refer to the same Protocol.
# Removal is deferred to a separately approved cleanup intent.
AgentAdapter = HarnessAdapter

# Declarative only: a value describes the harness's native event behavior; it cannot provide enforcement itself.
EnforcementMode = Literal["blocking", "sandboxed", "passive"]


class Review(NamedTuple):
    """One review of a change: the reviewer's forge login, its state (GitHub: APPROVED, CHANGES_REQUESTED,
    COMMENTED, DISMISSED, PENDING; GitLab, 0030: APPROVED, or AUTHOR and BOT, which the audit never counts) and the
    commit the change's head was at when it was made (GitLab: derived from the merge request's versions, "" when
    unknown)."""

    login: str
    state: str
    commit: str


@runtime_checkable
class ForgeAdapter(Protocol):
    """What the CI audit (`sdlc validate --ci --base`) reads from the forge under the team profile (0029 R-6): the
    target branch's config and roles, the reviews of the change being audited, and the changes a commit was merged
    through (push events). Every failure raises rather than reads as "no review", so the audit fails closed."""

    def trust(self, root: Any, base: Optional[str] = None, warnings: Optional[list] = None) -> Tuple[Any, Any]:
        """(config, roles): the config and its `team.roles`, from `base` when given: a change can't vouch for
        itself."""

    def reviews(self, change: Any) -> Sequence[Review]:
        """Every review of the change (a pull request number on GitHub, a merge request iid on GitLab)."""

    def pulls_for(self, sha: str) -> Sequence[Tuple[int, bool]]:
        """(change number, merged) for each change the forge associates with commit `sha`."""

    def change(self) -> Any:
        """The change being audited (a pull request number on GitHub, a merge request iid on GitLab), or None for
        a push: the audit then reads the changes `pulls_for` names as merged."""


@runtime_checkable
class AuditSink(Protocol):
    """Where a decision record goes: one call per decided ToolCall. `audit.FileAuditSink` conforms (0048)."""

    def record(self, call: ToolCall, decision: Decision) -> None:
        """Record one decision; never decides or changes it."""
