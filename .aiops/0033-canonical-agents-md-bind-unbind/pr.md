<!-- PR description for intent 0033, generated in state 5. -->
## Canonical AGENTS.md & bind/unbind

**Intent:** `.aiops/0033-canonical-agents-md-bind-unbind/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** CHANGES_REQUESTED, 78/100 at `d835bafdfcb45c16ee46e6a4e34fe4f9c3284852`.

### Summary
- Adds packaged canonical guidance templates and profiles for `claude`, `codex`, `gemini`, and `opencode`; Claude, Codex, and OpenCode target `AGENTS.md`, while Gemini targets `GEMINI.md`.
- Adds idempotent `sdlc bind <harness> [--dry-run]` and reversible `sdlc unbind <harness>` with strict v1 managed-region validation, atomic writes, no-write dry-run, malformed-marker refusal, and symlink rejection.
- Keeps guidance resources Traversable-compatible for standalone installs and preserves `CLAUDE_PLUGIN_ROOT` overrides and caller cwd/Git-root discovery. Claude blocking is described only for installed/enabled native hooks; other harnesses are explicitly advisory.
- Review identified a byte-preservation issue: text reads normalize CRLF, so user-owned lines outside the managed region can change. AC-2 and AC-3 need a follow-up fix and CRLF regression tests.

### Verification
- `make check`: **1,057 tests passed**.
- `bin/sdlc validate --all --ci --base main`: **0 artifact errors**.
- 911-decision corpus parity passed; the fixture is unchanged. The Claude hook hot path does not import runtime `typing`.
- `scripts/cold-start.py --runs 20`: execution median **24.8 ms** (<25 ms, 0.2 ms headroom); review reruns measured 25.0 ms and 24.4 ms.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
