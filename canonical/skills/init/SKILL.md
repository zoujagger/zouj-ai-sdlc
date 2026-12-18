---
id: init
description: Activates zouj-ai-sdlc in the current repo by scaffolding .aiops/, the Makefile contract, REVIEW.md, {{sdlc:guidance-file}} guidance and the CI gate audit, without overwriting existing files. Use once per repo, or when someone asks to set up or install the workflow here.
arguments: [--stack auto|none|python|node|go|java|react|angular]
invocation: user
---

# Initialise this repo

Prefer **`{{sdlc:command:setup}}`**: it does the same scaffold with prerequisite checks, a profile (`solo` or `team`),
a preview, and the human steps. Use `init` directly only when the human asks for the bare scaffold.

1. Explain in two lines what will happen. The safety guards (secrets, force-push, deploys) already run in every repo, but the SDLC gates wait for `.aiops/`. After init, code is read-only until an intent's plan is approved.
2. Run `sdlc init {{sdlc:args}}`. It copies the core scaffold from `templates/scaffold/` and keeps any file that already exists. The opt-in parts (`review`, `maintain`, `deploy`, `governance`, `issues`, `dsl`) are added with `--with <part>`, only when the human asks for one; the output names the parts left out. `--with all` installs every part but `dsl`, which adds the `## Domain DSL` requirement to every later spec and is installed only by name (`--with all,dsl`).
3. Relay the **Stack** block: the stack init detected (`--stack auto`, the default) and each Makefile target's command, or why it found nothing. Run by you, init **never wires**: relay the terminal command the block names, and say that the commands run the repo's own scripts, so the human reviews them before wiring them. If the human says the guess is wrong, rerun on a fresh scaffold with `--stack <name>`, or `--stack none` to keep the stubs.
4. For each **kept** file (for example an existing `Makefile` or `{{sdlc:guidance-file}}`), show the human what the scaffold version adds, and offer to merge the relevant parts. A Makefile must expose `format lint typecheck test build check`.
5. Run `sdlc doctor` and relay what needs fixing. Under `team`, the human names each gate's approvers (GitHub logins)
   in `team.roles` in `.aiops/config.json` (see `.aiops/README.md`). Never write that file yourself: it's human-owned.
   The profile is the human's too: they type `{{sdlc:command:setup}} solo|team` as their whole prompt (the state card
   says so while none is chosen).
6. Offer the optional allow-rules for unattended execution in state 4 (listed in `.aiops/README.md`). The human adds them to `{{sdlc:settings-file}}` themselves, because guardrail config is human-owned.
7. Suggest committing the scaffold (`chore: adopt zouj-ai-sdlc`), then starting with `{{sdlc:command:intent}} "<first need>"`.
