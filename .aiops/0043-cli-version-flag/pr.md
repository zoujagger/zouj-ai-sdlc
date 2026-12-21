<!-- PR description for intent 0043, generated in state 5. `gh pr create --body-file` it. -->
## feat(0043): add --version (-V) flag to the sdlc CLI

**Intent:** `.aiops/0043-cli-version-flag/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 97/100 at `de6008a`

### What and why
`sdlc --version` and `sdlc -V` used to be rejected as unknown commands (exit 1 and the whole usage text), so there
was no way to ask the CLI which version it is. As the first argument, they now print `zouj-ai-sdlc <version>` and
exit 0, the version read by the existing `cli.plugin_version()` from the packaged `plugin.json`, so the plugin, the
PyPI package and a clone's `bin/sdlc` answer the same. It needs no repository and writes nothing; an unreadable
version is one stderr line and exit 1. `sdlc --help` lists the flag, the public command count stays 23, and README,
the adoption guide, the quick reference and the roadmap name it. No hook, guard or scaffold file changes.

### Acceptance criteria
- [x] AC-1: `--version` and `-V` print exactly `zouj-ai-sdlc <version>` and exit 0 (`tests/test_cli.py`
  `CliSurface::test_version_flag`, `test_version_unreadable`)
- [x] AC-2: the same outside a git repository and in a repo without `.aiops/`, with nothing created
  (`CliSurface::test_version_outside_a_repo`)
- [x] AC-3: the wheel's console script in a clean environment prints what the clone prints (`tests/test_packaging.py`
  `PackageBuild::test_installed_console_script_prints_the_version`)
- [x] AC-4: `--help` lists `--version, -V`, 23 public commands remain, other commands unchanged
  (`CliSurface::test_help_lists_the_version_flag`, `test_registry_0034`, `test_registry_0035`; `tests/test_docs.py`
  `VersionFlagDocs::test_docs_name_the_version_flag`)

### Deviations from plan
- S3: the docs say "releases after 0.7.0" with `X.Y.Z` rather than the spec's `uvx --from zouj-ai-sdlc==0.7.0 sdlc
  --version` example: PyPI's 0.7.0 predates the flag, so that command would print "unknown command".

### Risks and rollback
Low risk: one exact first-argument check in `cli.main`, ahead of hook dispatch but with no route into it (hooks call
`sdlc hook <event>`). Ships with the other 0.7.x items. Rollback: revert the commits; nothing is stored or migrated,
and no hook, scaffold or installed repo depends on the flag.

Follow-ups noted in review.md: two LOW test-strength findings, the "21 commands" sentence in
`COMMANDS-QUICK-REF.md`, and the CHANGELOG entry at the 0.7.x release.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
