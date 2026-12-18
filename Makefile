.PHONY: demo build test check pace-deps pace-build pace-demo pace-lean-demo
FORGE ?= $(if $(wildcard $(HOME)/.foundry/bin/forge),$(HOME)/.foundry/bin/forge,forge)
PY = uv run --locked python

demo: build
	$(PY) -m scripts.demo

build:
	$(FORGE) build --quiet

pace-deps:
	git submodule update --init --depth 1 lib/pace
	git -C lib/pace submodule update --init --depth 1 --jobs 2 lib/openzeppelin-contracts lib/account-abstraction lib/lean-sphincs

pace-build: pace-deps
	FOUNDRY_PROFILE=pace $(FORGE) build --quiet

pace-lean-demo: pace-build
	$(PY) -m pace.lean

pace-demo: pace-build
	$(PY) -m pace.demo

test: pace-build build
	$(FORGE) test
	uv run --locked pytest -q

check: test pace-lean-demo
	$(FORGE) fmt --check contracts test pace/contracts pace/test
	uv run --locked ruff check wallet scripts tests pace
	uv run --locked ruff format --check wallet scripts tests pace
	node scripts/check-vectors.cjs
