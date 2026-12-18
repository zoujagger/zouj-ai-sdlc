---
id: incident
description: Guides live incident response with triage, runbook lookup, recent-change correlation, mitigation, and timeline. Use when something is broken in production.
arguments: <symptom description>
---

# {{sdlc:command:incident}}: respond

Symptom: `{{sdlc:args}}`

1. Delegate to the **incident-responder** {{sdlc:delegate}}.
2. Keep a UTC timeline in the conversation, and update it as the user reports actions.
3. Always recommend the safest mitigation first (rollback, or flag off). Never execute production changes. Provide the commands instead.
4. When it's resolved, offer `{{sdlc:command:postmortem}}`.
