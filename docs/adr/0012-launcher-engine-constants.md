# ADR 0012: Launcher engine constants and machine-local launchers

- Status: Proposed (intent 0053's spec, 2026-12-29)
- Date: 2026-12-29
- Deciders: zoujagger (intent 0053 spec gate)
- Builds on: [ADR 0010](0010-unified-distribution-model.md) (Contract 1 step 1, Contract 2's integration version),
  [ADR 0008](0008-projection-ledger-in-install-state.md) (the projection ledger),
  [ADR 0011](0011-user-level-engines-record.md) (the engines record)

## Context
ADR 0010 has every bound launcher run the absolute interpreter and engine directory recorded by `sdlc bind` or
`sdlc repair`, with the launcher's version, and has F3 compare that version at hook entry. F2b (intent 0053) writes
the first such launchers, for Codex and OpenCode, and F5's `sdlc bind claude` will write the next. Once written, a
launcher lives in users' repositories for releases, so its shape, the arguments it passes and where it is kept must
outlive any one follow-up. On 2026-12-29 the human decided that files holding a machine's absolute paths are never
committed.

## Decision
- **Constants block, format 1.** A launcher holds a marker line, `# sdlc-launcher: 1` (`// sdlc-launcher: 1` in
  JavaScript), then exactly three values before any other command: the interpreter (`sys.executable` of the engine
  that bound it, not resolved further), the engine directory (the real directory holding `sdlc_engine/`) and the
  engine's version. In sh they are single-quoted assignments `engine_py`, `engine_lib` and `engine_version`; in
  JavaScript they are a frozen `ENGINE` object rendered with JSON. A path holding `'`, `"`, `\`, a backquote, `$` or a
  control character is refused at `bind`, never escaped. A new format changes the marker.
- **Arguments.** Whatever starts a launcher passes `--engine <py> <lib> <version>` after the event: Codex's
  `.codex/hooks.json` command text, or the OpenCode plugin. The launcher blocks a guard call (`G-FAIL-04`) unless they
  equal its constants, so a re-point changes the file the harness reviews. The launcher passes
  `--launcher-version <version>` to the adapter, which accepts exactly that or nothing (a pre-F2 launcher).
- **Machine-local.** Every file holding the constants or the `--engine` text is git-ignored (root `.gitignore` lines
  that `bind` adds and `unbind` removes) and generated per machine. Such files are recorded in a second, git-ignored
  ledger, `.aiops/state/local-projections.json`, with ADR 0008's entry shape and rules. `install-state.json` keeps
  every machine-independent projection. A path is in one ledger only.

## Consequences
- F3 tells an F2b launcher from a pre-F2 one by the marker, without a hash list, and reads the version from the
  argument, with no file read.
- No account name enters a commit, and a teammate's clone doesn't run someone else's paths. In exchange, a clone has
  no Codex or OpenCode guards until its human runs `sdlc bind` or `sdlc repair`. CI's audit stays the guarantee.
- Under Codex a re-point always changes `hooks.json`, so Codex asks for a `/hooks` review. A reinstall at the same
  path and version doesn't (the unparsed package-manager write).
- An engine older than this ADR can't read the local ledger: roll back by unbinding with the newer engine first.
- `.codex/hooks.json` becomes local as a whole, the human's own hooks in it included.
