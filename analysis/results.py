"""Reading of the JSON files exported by YCSB (JSONArrayMeasurementsExporter).

Also usable from the command line, to check that a YCSB phase went well:

    python3 analysis/results.py check <file.json> [--expect INSERT=100000]

It prints the result of every operation and exits with status 1 if some
operations did not succeed, or if an expected count does not match.
"""

import argparse
import json
import sys

# Metrics that are not database operations.
_NOT_OPERATIONS = ("OVERALL", "CLEANUP")


def load_metrics(path):
    """Returns {metric: {measurement: value}} for a YCSB JSON export."""
    with open(path, encoding="utf-8") as f:
        rows = json.load(f)
    metrics = {}
    for row in rows:
        metrics.setdefault(row["metric"], {})[row["measurement"]] = row["value"]
    return metrics


def throughput(metrics):
    """Returns the overall throughput, in operations per second."""
    return metrics["OVERALL"]["Throughput(ops/sec)"]


def operations(metrics):
    """Returns the names of the measured operations (READ, UPDATE, ...).

    Failed operations are measured separately by YCSB (READ-FAILED, ...),
    they are not returned here.
    """
    return sorted(
        name for name in metrics
        if name not in _NOT_OPERATIONS
        and not name.startswith("TOTAL_GC")
        and not name.endswith("-FAILED"))


def return_codes(metrics, operation):
    """Returns {status: count} for an operation, e.g. {"OK": 498, "CONFLICT": 2}."""
    return {
        measurement[len("Return="):]: value
        for measurement, value in metrics.get(operation, {}).items()
        if measurement.startswith("Return=")
    }


def failures(metrics):
    """Returns {operation: {status: count}} for the operations that did not succeed."""
    result = {}
    for operation in operations(metrics):
        failed = {status: count for status, count in return_codes(metrics, operation).items()
                  if status != "OK"}
        if failed:
            result[operation] = failed
    return result


def _check(args):
    metrics = load_metrics(args.file)
    ok = True

    for operation in operations(metrics):
        codes = return_codes(metrics, operation)
        if codes:
            summary = ", ".join(f"{count} {status}" for status, count in sorted(codes.items()))
            print(f"  {operation}: {summary}")

    if failures(metrics):
        ok = False

    for expectation in args.expect:
        operation, expected = expectation.split("=")
        succeeded = return_codes(metrics, operation).get("OK", 0)
        if succeeded != int(expected):
            print(f"  expected {expected} successful {operation}, got {succeeded}")
            ok = False

    return 0 if ok else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check the result of a YCSB phase")
    check.add_argument("file", help="JSON file exported by YCSB")
    check.add_argument("--expect", action="append", default=[], metavar="OPERATION=COUNT",
                       help="number of successful operations expected")
    args = parser.parse_args()
    sys.exit(_check(args))


if __name__ == "__main__":
    main()
