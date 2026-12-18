.PHONY: demo build test check pace-deps pace-build pace-demo default-demo
FORGE ?= $(if $(wildcard $(HOME)/.foundry/bin/forge),$(HOME)/.foundry/bin/forge,forge)
PY = uv run --locked python

demo: build
	$(PY) -m scripts.demo

default-demo: cache/lean-sphincs-e03316d.py
	$(PY) -m default_account

cache/lean-sphincs-e03316d.py:
	mkdir -p cache
	curl --fail --silent --show-error --location https://raw.githubusercontent.com/ethereum/lean-sphincs/e03316dff00781c6e11a9ddaba15d3f6b63a87d5/evm/sphincs.py -o $@.tmp
	mv $@.tmp $@

build:
	$(FORGE) build --quiet

pace-deps:
	git submodule update --init --depth 1 lib/pace
	git -C lib/pace submodule update --init --depth 1 --jobs 2 lib/openzeppelin-contracts lib/account-abstraction

pace-build: pace-deps
	FOUNDRY_PROFILE=pace $(FORGE) build --quiet

pace-demo: pace-build
	$(PY) -m pace.demo

test: pace-build build
	$(FORGE) test
	uv run --locked pytest -q

check: test default-demo
	$(FORGE) fmt --check contracts test pace/contracts pace/test
	uv run --locked ruff check wallet scripts tests pace default_account
	uv run --locked ruff format --check wallet scripts tests pace default_account
	node scripts/check-vectors.cjs
