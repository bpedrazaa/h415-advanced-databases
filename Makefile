# Shortcuts for `uv run bench <command>`, for those who have make. The
# command itself works without make, on Linux, Windows and macOS: see
# `uv run bench --help` and the README.
#
#   make setup | data | load | status | analyze | test
#   make test-run          uv run bench run test
#   make normal-run        uv run bench run normal
#   make custom-run        uv run bench run custom (custom.toml)

.PHONY: setup data load status analyze test test-run normal-run custom-run

setup data load status analyze test:
	uv run bench $@

test-run:
	uv run bench run test

normal-run:
	uv run bench run normal

custom-run:
	uv run bench run custom
