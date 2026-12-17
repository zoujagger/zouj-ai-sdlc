<!-- PR description for intent 0033, generated in state 5. -->
## Canonical AGENTS.md & bind/unbind

**Intent:** `.aiops/0033-canonical-agents-md-bind-unbind/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 95/100 at `9ef79774e3c94906ac88966e1154d8c5c9ee2f74` (Round 2).

### Summary
- Adds packaged canonical guidance templates and profiles for `claude`, `codex`, `gemini`, and `opencode`; Claude, Codex, and OpenCode target `AGENTS.md`, while Gemini targets `GEMINI.md`.
- Adds idempotent `sdlc bind <harness> [--dry-run]` and reversible `sdlc unbind <harness>` with strict v1 managed-region validation, atomic writes, no-write dry-run, malformed-marker refusal, and symlink rejection.
- Keeps guidance resources Traversable-compatible for standalone installs and preserves `CLAUDE_PLUGIN_ROOT` overrides and caller cwd/Git-root discovery. Claude blocking is described only for installed/enabled native hooks; other harnesses are explicitly advisory.
- Uses `newline=""` for target reads so user-owned CRLF bytes survive bind/unbind; regression tests cover CRLF prefix/suffix preservation, read-only dry-run, and directory targets rejected by both commands.

### Verification
- `make check`: **1,060 tests passed**.
- `bin/sdlc validate --all --ci --base main`: **0 artifact errors**.
- 911-decision corpus parity passed; the fixture is unchanged. The Claude hook hot path does not import runtime `typing`.
- `scripts/cold-start.py --runs 20`: post-suite Claude adapter median **24.4 ms** (<25 ms, 0.6 ms headroom; a loaded-run sample measured 43.1 ms).

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
