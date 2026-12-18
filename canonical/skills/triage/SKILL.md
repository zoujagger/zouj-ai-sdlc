---
id: triage
description: Maintain stage. Turns an alert (control-band breach), ticket, or channel message into a read-only diagnosis and a draft intent.md that re-enters the SDLC. Use when monitoring fires or a support ticket arrives.
arguments: <alert:<metric> | #issue | message text>
---

# {{sdlc:command:triage}}: close the loop

Trigger: `{{sdlc:args}}`

1. For metric alerts, run `python3 scripts/check-bands.py --metric <metric>` to confirm the band level deterministically. If `scripts/check-bands.py` or `ops/bands.yaml` is missing, the `maintain` part isn't installed: say so, name `sdlc setup --with maintain`, and go on with a read-only diagnosis of what was reported.
   - **Band 1 (1σ):** just log it. Reply with the reading and stop.
   - **Band 2 (2σ):** read-only diagnosis (continue below).
   - **Band 3 (3σ):** diagnosis, plus either propose a fix PR or recommend the **pre-approved runbook** listed in `ops/bands.yaml` (e.g. rollback). A human runs it via the workflow.
2. Delegate to the **diagnostician** {{sdlc:delegate}}. It writes a draft `.aiops/NNNN-*/intent.md`.
3. Present the hypotheses and the recommendation. The **service owner** decides: fix now (→ `{{sdlc:command:spec}}`), schedule, or close.
4. For a SEV1 or SEV2 ongoing incident, switch to `{{sdlc:command:incident}}` instead.
