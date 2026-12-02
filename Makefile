# Shortcuts for `uv run bench <command>`, for those who have make. The
# command itself works without make, on Linux, Windows and macOS: see
# `uv run bench --help` and the README.
#
#   make setup | data | load | status | analyze | test
#   make test-run          uv run bench run test
#   make normal-run        uv run bench run normal
#   make custom-run        uv run bench run custom (custom.toml)
#   make scaling-run       the four sizes, filed under results/$(MACHINE), then the analysis
#   make scaling           series.csv, fits.csv and scaling.png of one machine

# Host name, lowercased: each machine files its runs under its own name.
MACHINE ?= $(shell uv run python -c "import socket; print(socket.gethostname().lower())")

.PHONY: setup data load status analyze test test-run normal-run custom-run scaling-run scaling

setup data load status analyze test:
	uv run bench $@

test-run:
	uv run bench run test

normal-run:
	uv run bench run normal

custom-run:
	uv run bench run custom

# The points are sequential: each one replaces the DBLP sample database and is
# filed into results/$(MACHINE) once it ends.
scaling-run:
	@mkdir -p "results/$(MACHINE)"
	@for size in 1k 10k 100k 1m; do \
		uv run bench run custom --config bench/presets/sizes/$$size.toml --yes || exit 1; \
		dblp=$$(ls -dt results/*_dblp | head -1); \
		uv run bench postgres --config bench/presets/sizes/$$size.toml \
			--run-dir "$$dblp" || exit 1; \
		stamp=$$(basename "$$dblp" _dblp); \
		mv "results/$${stamp}_ycsb" "results/$${stamp}_dblp" "results/$${stamp}_report" \
			"results/$(MACHINE)/" || exit 1; \
	done
	uv run python3 analysis/scaling.py --results "results/$(MACHINE)"

scaling:
	uv run python3 analysis/scaling.py --results "results/$(MACHINE)"
