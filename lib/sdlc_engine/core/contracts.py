"""The port contracts (0028 R-5): what an implementation must provide, written down for the later adapters.

Each is a `typing.Protocol`, checked structurally, so a module conforms as a class does and nothing subclasses them.
They describe what exists today and add no behavior; `core.port.decide(ToolCall) -> Decision` stays the core's only
entry point. **No hook path imports this module**: `typing` costs about 8 ms per process (tests/test_core.py
`Contracts.test_hook_path_imports`).

  AgentAdapter  a coding agent's hook protocol, turned into ToolCalls and back (`adapters/claude_code.py`).
  ForgeAdapter  what the CI audit reads from the forge (0029): the target branch's config and roles, a change's
                reviews and the changes a commit belongs to (`forges/github.py`, `forges/gitlab.py` since 0030).
  Review        one review of a change, as a ForgeAdapter returns it.
  AuditSink     where a decision record would go (no implementation yet).
"""

from typing import Any, Mapping, NamedTuple, Optional, Protocol, Sequence, Tuple, runtime_checkable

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
    """Where a decision record goes: one call per decided ToolCall. No implementation yet (contract only)."""

    def record(self, call: ToolCall, decision: Decision) -> None:
        """Record one decision; never decides or changes it."""
