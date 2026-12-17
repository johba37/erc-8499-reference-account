.PHONY: demo build test check
FORGE ?= $(if $(wildcard $(HOME)/.foundry/bin/forge),$(HOME)/.foundry/bin/forge,forge)
PY = uv run --locked python

demo: build
	$(PY) -m scripts.demo

build:
	$(FORGE) build --quiet

test: build
	$(FORGE) test
	uv run --locked pytest -q

check: test
	$(FORGE) fmt --check
	uv run --locked ruff check wallet scripts tests
	uv run --locked ruff format --check wallet scripts tests
	node scripts/check-vectors.cjs
