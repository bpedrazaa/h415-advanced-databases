"""Settings of a run: the test and normal modes, or a custom TOML file.

  normal   bench/presets/normal.toml: the complete benchmark (every key is
           described there)
  test     normal, with bench/presets/test.toml on top: every step on reduced
           data, to check that everything works
  custom   normal, with a file of yours on top (custom.toml by default, see
           custom.example.toml)
"""

import tomllib
from pathlib import Path

from dblp import common

PRESETS = Path(__file__).resolve().parent / "presets"
MODES = ("test", "normal", "custom")
DEFAULT_CUSTOM = common.ROOT_DIR / "custom.toml"
EXAMPLE_CUSTOM = common.ROOT_DIR / "custom.example.toml"

CHOICES = {
    ("run", "parts"): {"ycsb", "dblp"},
    ("run", "databases"): {"mongodb", "couchdb", "postgres"},
    ("ycsb", "cache"): {"warm", "cold", "both"},
    ("dblp", "dataset"): {"full", "sample"},
    ("dblp", "queries"): {"point_read", "author_search", "year_type_filter", "per_year",
                          "top_venues", "top_authors", "coauthors"},
    ("dblp", "steps"): {"prepare", "noindex", "build", "index", "cold"},
}
POSITIVE = {("ycsb", "records"), ("ycsb", "operations"), ("ycsb", "threads"),
            ("dblp", "sample_size"), ("dblp", "warmup"), ("dblp", "write_batch")}


class ConfigError(Exception):
    pass


def read(path):
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from None


def merge(base, override, path):
    """base with the values of override; unknown sections or keys are errors."""
    merged = {section: dict(values) for section, values in base.items()}
    for section, values in override.items():
        if section not in base or not isinstance(values, dict):
            raise ConfigError(f"{path}: unknown section [{section}] "
                              f"(expected one of {', '.join(f'[{s}]' for s in base)})")
        for key, value in values.items():
            if key not in base[section]:
                raise ConfigError(f"{path}: unknown key {key!r} in [{section}] "
                                  f"(expected one of {', '.join(base[section])})")
            if type(value) is not type(base[section][key]):
                raise ConfigError(f"{path}: [{section}] {key} must be a "
                                  f"{type(base[section][key]).__name__}, not {value!r}")
            merged[section][key] = value
    return merged


def validate(config, path):
    for (section, key), allowed in CHOICES.items():
        value = config[section][key]
        values = value if isinstance(value, list) else [value]
        wrong = [v for v in values if v not in allowed]
        if wrong:
            raise ConfigError(f"{path}: [{section}] {key}: {wrong} not among {sorted(allowed)}")
    if not config["run"]["parts"] or not config["run"]["databases"]:
        raise ConfigError(f"{path}: [run] parts and databases cannot be empty")
    for section, values in config.items():
        for key, value in values.items():
            if isinstance(value, int) and not isinstance(value, bool):
                if value < 0 or ((section, key) in POSITIVE and value == 0):
                    raise ConfigError(f"{path}: [{section}] {key} must be "
                                      f"{'positive' if (section, key) in POSITIVE else '>= 0'}")
    if not config["ycsb"]["workloads"]:
        raise ConfigError(f"{path}: [ycsb] workloads cannot be empty")


def load(mode, path=None):
    """The settings of a mode (and of its file for custom)."""
    if mode not in MODES:
        raise ConfigError(f"unknown mode {mode!r} (expected one of {', '.join(MODES)})")
    normal = read(PRESETS / "normal.toml")
    if mode == "normal":
        config, source = normal, PRESETS / "normal.toml"
    elif mode == "test":
        source = PRESETS / "test.toml"
        config = merge(normal, read(source), source)
    else:
        source = Path(path) if path else DEFAULT_CUSTOM
        if not source.is_file():
            raise ConfigError(f"{source} not found: copy {EXAMPLE_CUSTOM.name} to "
                              f"{DEFAULT_CUSTOM.name}, edit it, or give --config FILE")
        config = merge(normal, read(source), source)
    validate(config, source)
    config["mode"] = mode
    source = Path(source).resolve()
    config["source"] = (source.relative_to(common.ROOT_DIR).as_posix()
                        if common.ROOT_DIR in source.parents else str(source))
    return config
