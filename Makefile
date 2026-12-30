# zouj-ai-sdlc plugin development. Consumers get their own Makefile contract from templates/scaffold/ (sdlc init).

.DEFAULT_GOAL := help
.PHONY: help format lint typecheck test build check plugin canonical validate evals dev

PY := python3
RES := lib/sdlc_engine/resources
SHELLS := $(wildcard $(RES)/hooks/*.sh) $(RES)/bin/sdlc-worktree

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

format: ## Format Python with ruff when installed (no-op otherwise). Not bin/sdlc: its sh/python header must stay as is
	@if command -v ruff >/dev/null; then ruff format -q lib tests; fi

lint: ## bash -n + shellcheck (if installed) on hooks; ruff (if installed) on the engine
	@for f in $(SHELLS); do bash -n "$$f" || exit 1; done
	@if command -v shellcheck >/dev/null; then shellcheck -S warning $(SHELLS); fi
	@if command -v ruff >/dev/null; then ruff check -q lib tests $(RES)/bin/sdlc scripts/release.py scripts/smoke-install.py scripts/plugin-tree.py; fi
	@$(PY) -c 'import json,sys; [json.load(open(f)) for f in sys.argv[1:]]' $(RES)/hooks/hooks.json $(RES)/.claude-plugin/plugin.json $(RES)/schemas/*.json \
		.claude-plugin/marketplace.json

typecheck: ## Byte-compile the engine (stdlib only, Python >= 3.9) and the scaffold scripts (no __pycache__ there)
	@$(PY) -m compileall -q lib bin tests
	@$(PY) -c 'import sys; [compile(open(f).read(), f, "exec") for f in sys.argv[1:]]' $(RES)/templates/scaffold/scripts/*.py

test: ## Engine, guard and hook tests (stdlib unittest)
	@SDLC_AUDIT_LOG=off $(PY) -m unittest discover -s tests

build: validate ## Alias for validate

check: lint typecheck test ## lint + typecheck + test (the definition of done)

plugin: ## Generate the root plugin tree from lib/sdlc_engine/resources/ (0051; edit resources/ only)
	@$(PY) scripts/plugin-tree.py --write

canonical: plugin ## Alias for plugin (0036's name)

validate: ## claude plugin validate (manifest, layout, components)
	@if command -v claude >/dev/null; then claude plugin validate .; else echo "[validate] claude CLI not installed, skipped"; fi

evals: ## Behavioural evals against a live model (needs claude + ANTHROPIC_API_KEY)
	claude plugin eval . --scaffold --trust-plugin --allow-tools Bash Write Edit --no-publish

dev: ## Start Claude Code with this checkout loaded as the plugin
	ZOUJ_SDLC_DEV="$(CURDIR)" claude --plugin-dir .
