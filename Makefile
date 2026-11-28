# Shortcuts for `uv run bench <command>`, for those who have make. The
# command itself works without make, on Linux, Windows and macOS: see
# `uv run bench --help` and the README.
#
#   make setup | data | load | status | analyze | test
#   make test-run          uv run bench run test
#   make normal-run        uv run bench run normal
#   make custom-run        uv run bench run custom (custom.toml)
#   make scaling-run       the four sizes of the scaling series, one after the other
#   make scaling           series.csv, fits.csv and scaling.png of the runs of the series

.PHONY: setup data load status analyze test test-run normal-run custom-run scaling-run scaling

setup data load status analyze test:
	uv run bench $@

test-run:
	uv run bench run test

normal-run:
	uv run bench run normal

custom-run:
	uv run bench run custom

# The points are sequential: each one replaces the DBLP sample database.
scaling-run:
	@for size in 1k 10k 100k 1m; do \
		uv run bench run custom --config bench/presets/sizes/$$size.toml --yes && \
		uv run bench postgres --config bench/presets/sizes/$$size.toml \
			--run-dir "$$(ls -dt results/*_dblp | head -1)"; \
	done

scaling:
	uv run python3 analysis/scaling.py
