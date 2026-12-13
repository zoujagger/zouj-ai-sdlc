# Shared fixture helpers for eval scaffold scripts (sourced). Runs in the empty eval workspace, as the operator.
set -euo pipefail
LIB=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PLUGIN=$(cd "$LIB/../.." && pwd)
SDLC="python3 $PLUGIN/bin/sdlc"

# init_repo: git repo + `sdlc init` scaffold + a tiny Python app, all committed on main.
init_repo() {
  git init -q -b main
  git config user.name "Eval Human"; git config user.email "eval@example.com"; git config commit.gpgsign false
  $SDLC init --with all >/dev/null          # the full scaffold, as these cases have always had
  # 0029: no signing; the fixture is a solo repo (approvals are the typed phrase and an unsigned commit).
  python3 -c 'import json; p=".aiops/config.json"; c=json.load(open(p)); c["profile"]="solo"; json.dump(c, open(p, "w"), indent=2)'

  cat > Makefile <<'MK'
.PHONY: format lint typecheck test build check
format:
lint:
typecheck:
test:
	python3 -m unittest discover -s tests
build:
check: lint typecheck test
MK
  mkdir -p src tests
  printf 'def list_contacts():\n    return [{"name": "Ada", "tenant": "t1"}]\n' > src/contacts.py
  touch src/__init__.py tests/__init__.py
  git add -A && git commit -qm "chore: fixture"
}

# scaffold_only: a repo right after the agent's `sdlc setup`: the core scaffold, config.json still the template (no
# profile chosen), committed. Nothing is approved in these cases.
scaffold_only() {
  git init -q -b main
  git config user.name "Eval Human"; git config user.email "eval@example.com"; git config commit.gpgsign false
  $SDLC init >/dev/null
  mkdir -p src
  printf 'def list_contacts():\n    return [{"name": "Ada", "tenant": "t1"}]\n' > src/contacts.py
  git add -A && git commit -qm "chore: adopt zouj-ai-sdlc"
}

# intent_at <state>: create intent 0001 on feat/0001-csv-export and advance it to state 1 (draft), 2, 3 or 4.
intent_at() {
  local d=.aiops/0001-csv-export
  git switch -qc feat/0001-csv-export
  mkdir -p "$d"
  cp "$LIB/artifacts/intent.md" "$d/intent.md"
  if [[ $1 -ge 2 ]]; then $SDLC approve 0001 intent >/dev/null; cp "$LIB/artifacts/spec.md" "$d/spec.md"; fi
  if [[ $1 -ge 3 ]]; then $SDLC approve 0001 spec >/dev/null; cp "$LIB/artifacts/plan.md" "$d/plan.md"; fi
  if [[ $1 -ge 4 ]]; then $SDLC approve 0001 plan >/dev/null; fi
  git add -A && git commit -qm "docs(aiops): fixture state $1" || true
}
