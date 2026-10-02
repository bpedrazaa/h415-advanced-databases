# Benchmark of MongoDB and CouchDB: one command per step (see README).
#
#   make setup        databases, YCSB build, benchmark client image, Python environment
#   make data         dblp.xml -> dblp.jsonl in DBLP_DIR (once)
#   make load         DBLP data into both databases (only what is missing), verified
#   make bench-ycsb   part A (YCSB)
#   make bench-dblp   part B (DBLP)
#   make bench        both parts (several hours)
#   make report       statistics and charts of the latest runs (RUNS="results/<run> ..." to choose)
#   make sample       the whole chain on reduced data, in a few minutes
#   make test         unit tests
#
# Options of the runner go in ARGS, e.g. make bench-dblp ARGS="--drop-caches"
# (python3 -m bench.run <ycsb|dblp|load> --help lists them).

PYTHON ?= .venv/bin/python
DBLP_DIR ?= $(abspath ..)
COMPOSE = docker compose -f docker/docker-compose.yml
VENV_STAMP = .venv/.requirements
ARGS ?=
RUNS ?=
STAMP := $(shell date +%Y-%m-%d_%H-%M-%S)

export DBLP_DIR

.PHONY: help setup data load bench-ycsb bench-dblp bench report sample test

help:
	@sed -n 's/^#   //p' Makefile

setup: docker/.env $(VENV_STAMP)
	scripts/setup.sh
	$(COMPOSE) --profile client build client

docker/.env:
	@echo "docker/.env is missing: cp docker/.env.example docker/.env, then set the credentials" >&2
	@exit 1

# The virtual environment, (re)installed when requirements.txt changes.
$(VENV_STAMP): requirements.txt
	@test -x .venv/bin/python || { command -v uv >/dev/null && uv venv .venv; } || python3 -m venv .venv
	@if command -v uv >/dev/null; then uv pip install --python .venv/bin/python -r requirements.txt; \
	 else .venv/bin/pip install -r requirements.txt; fi
	@touch $@

data: $(VENV_STAMP)
	@if [ -f "$(DBLP_DIR)/dblp.jsonl" ]; then echo "$(DBLP_DIR)/dblp.jsonl exists"; \
	 else $(PYTHON) dblp/dblp_to_jsonl.py; fi

load: $(VENV_STAMP)
	$(PYTHON) -m bench.run load $(ARGS)

bench-ycsb: $(VENV_STAMP)
	$(PYTHON) -m bench.run ycsb $(ARGS)

bench-dblp: $(VENV_STAMP)
	$(PYTHON) -m bench.run dblp $(ARGS)

bench: bench-ycsb bench-dblp

report: $(VENV_STAMP)
	$(PYTHON) -m bench.run report $(RUNS)

# Development runs: results/dev-* (ignored by git), reported at once.
sample: $(VENV_STAMP)
	$(PYTHON) -m bench.run load --sample
	$(PYTHON) -m bench.run ycsb --sample --output results/dev-$(STAMP)_ycsb $(ARGS)
	$(PYTHON) -m bench.run dblp --sample --output results/dev-$(STAMP)_dblp $(ARGS)
	$(PYTHON) -m bench.run report results/dev-$(STAMP)_ycsb results/dev-$(STAMP)_dblp

test: $(VENV_STAMP)
	$(PYTHON) -m pytest -q bench/tests dblp/tests
