---
name: configure
description: Shows how zouj-ai-sdlc is set up in this repo (profile, team roles, installed files) and previews a profile change with the same safe flow as setup, then hands the human the one terminal command that applies it. Use when someone asks to reconfigure, change the profile or team roles, or check what the plugin installed.
argument-hint: "[solo|team]"
disable-model-invocation: true
---

# Reconfigure zouj-ai-sdlc

Arguments: `$ARGUMENTS` (the profile the human wants: `solo` or `team`).

A profile changes only **how** a human approval is proven, never whether a gate exists or who decides:
- `solo`: the typed phrase and its approval commit
- `team`: the same, plus a pull request review by a member of the gate's role (GitHub logins in `team.roles`),
  which CI reads from the forge

The profile and the team roles live in `.aiops/config.json`, which is human-owned. This skill only reads and previews.
The human applies the change: by typing `/zouj-ai-sdlc:setup <profile>` for a repo's first profile, in their own
terminal after that.

1. **Where things stand.** Run `sdlc list-installed` and `sdlc doctor`. Show the human:
   - the profile, from doctor's `profile:` row, and under `team` the roles in `.aiops/config.json`
   - any `✗` doctor row, with its fix
   - any installed file that is `missing`, `stale` or `modified`. Say that `sdlc repair` restores missing files and
     `sdlc upgrade` brings stale ones to this plugin version. Don't run either here.
2. **Pick the profile.** If `$ARGUMENTS` doesn't name one, ask with AskUserQuestion, offering the two profiles
   above. If the human picks the current one, say so and stop.
3. **Preview.** Run `sdlc setup --profile <profile> --dry-run`. Relay the Plan, the human steps it prints (for `team`,
   naming each role's GitHub logins) and the Gates summary, verbatim. Nothing is
   written.
4. **Hand over.** How the human applies it depends on what the preview's human steps say:
   - **No profile is set yet** (the step reads "Choose the profile"): ask them to type `/zouj-ai-sdlc:setup <profile>`
     (one of `/zouj-ai-sdlc:setup solo|team`) as their whole prompt, and wait for the `profile SET` reminder.
     Never type it for them.
   - **A profile is set:** give them the command to run in their own terminal, exactly:

     `<python> -I <plugin>/bin/sdlc setup --profile <profile>`

     That form works from a plugin install only. The preview's human steps hold the exact command for this engine:
     give that one, whole and unchanged (`sdlc where` prints it without `setup --profile <profile>`).

   Then ask them to commit `.aiops/config.json` and anything else that changed, through a reviewed PR. CI reads the
   config from the target branch.

| Red flag | Do instead |
|---|---|
| "I'll just edit `.aiops/config.json`" | It's human-owned, and a guard blocks you. Hand over the command. |
| Running setup without `--dry-run` to save a step | The human applies the change, in their own terminal. |
| Offering a profile without approvals, or `solo` to skip the reviews | There's no gateless profile. `solo` is the human's choice for one developer, never a shortcut you suggest. |
| Approving the pull request yourself (`gh pr review --approve`) | A role member reviews it in the forge; G-GATE-08 refuses yours. |
