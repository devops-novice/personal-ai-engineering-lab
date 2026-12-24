"""Compare saved Experiment 005 metrics without invoking the evaluator."""

import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile


LABELS = ("UNCHANGED", "CHANGED", "INCONSISTENT", "INSUFFICIENT_EVIDENCE")
LIMITS = {
    "minimum_pass_percentage": 100,
    "minimum_classification_consistency": 1,
    "maximum_latency_increase_percentage": None,
    "maximum_execution_errors": None,
}


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"Invalid JSON in {path}") from error


def number(value, field, maximum=None, integer=False):
    if type(value) not in (int, float) or (integer and type(value) is not int):
        raise ValueError(f"Missing or invalid number for {field}")
    if not math.isfinite(value) or value < 0 or (maximum is not None and value > maximum):
        raise ValueError(f"Out of range: {field}")
    return value


def validate_thresholds(data):
    flag = "require_all_baseline_scenarios"
    if not isinstance(data, dict) or set(data) != set(LIMITS) | {flag}:
        raise ValueError("Missing or unknown threshold keys")
    if type(data[flag]) is not bool:
        raise ValueError(f"{flag} must be boolean")
    for key, maximum in LIMITS.items():
        number(data[key], key, maximum, integer=key == "maximum_execution_errors")


def index_rows(data, source):
    rows = data.get("results") if isinstance(data, dict) else data
    if not isinstance(rows, list) or (source == "baseline" and not rows):
        raise ValueError(f"Invalid {source} scenario list")
    indexed = {}
    for position, row in enumerate(rows):
        context = f"{source} row {position + 1}"
        if not isinstance(row, dict):
            raise ValueError(f"Expected object in {context}")
        name = row.get("scenario")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Invalid scenario name in {context}")
        if name in indexed:
            raise ValueError(f"Duplicate scenario in {context}")
        if row.get("expected") not in LABELS:
            raise ValueError(f"Invalid expected classification in {context}")
        metrics = {"expected": row["expected"]}
        for key, maximum in (("pass_percentage", 100), ("classification_consistency", 1),
                             ("average_latency_seconds", None), ("execution_errors", None)):
            if key == "classification_consistency" and key in row and row[key] is None:
                metrics[key] = None
            else:
                metrics[key] = number(row.get(key), f"{context} {key}", maximum,
                                      integer=key == "execution_errors")
        indexed[name] = metrics
    return indexed


def check_latency(before, after, maximum, violations):
    if before == 0:
        if after == 0:
            return 0
        violations.append("Positive latency from a zero baseline")
        return None
    # Compare decimal measurements exactly at the inclusive boundary.
    increase = 100 * (Fraction(str(after)) / Fraction(str(before)) - 1)
    if increase > Fraction(str(maximum)):
        violations.append("Latency increase exceeds maximum")
    return float(increase)


def compare(baseline, candidate, thresholds):
    validate_thresholds(thresholds)
    previous = index_rows(baseline, "baseline")
    current = index_rows(candidate, "candidate")
    comparisons = []
    for name in sorted(previous.keys() | current.keys()):
        before, after = previous.get(name), current.get(name)
        violations = []
        increase = None
        if after is None:
            if thresholds["require_all_baseline_scenarios"]:
                violations.append("Missing baseline scenario")
        else:
            if before is not None:
                if before["expected"] != after["expected"]:
                    raise ValueError(f"Changed expected classification for {name}")
                increase = check_latency(
                    before["average_latency_seconds"], after["average_latency_seconds"],
                    thresholds["maximum_latency_increase_percentage"], violations)
            if after["pass_percentage"] < thresholds["minimum_pass_percentage"]:
                violations.append("Pass percentage below minimum")
            consistency = after["classification_consistency"]
            if consistency is None:
                violations.append("Classification consistency unavailable")
            elif consistency < thresholds["minimum_classification_consistency"]:
                violations.append("Classification consistency below minimum")
            if after["execution_errors"] > thresholds["maximum_execution_errors"]:
                violations.append("Execution errors exceed maximum")
        result = "FAIL" if violations else ("SKIP" if after is None else "PASS")
        comparisons.append({
            "scenario": name, "result": result, "baseline": before, "candidate": after,
            "latency_increase_percentage": increase, "violations": violations,
        })

    counts = {
        "baseline": len(previous), "candidate": len(current),
        "matched": len(previous.keys() & current.keys()),
        "missing": len(previous.keys() - current.keys()),
        "added": len(current.keys() - previous.keys()),
        "passed": sum(row["result"] == "PASS" for row in comparisons),
        "failed": sum(row["result"] == "FAIL" for row in comparisons),
        "skipped": sum(row["result"] == "SKIP" for row in comparisons),
    }
    return {
        "result": "FAIL" if counts["failed"] else "PASS",
        "scenario_counts": counts, "thresholds": thresholds, "comparisons": comparisons,
    }


def write_report(output, inputs, report):
    if output.exists() and any(output.samefile(path) for path in inputs):
        raise ValueError("Output must differ from all input files")
    with NamedTemporaryFile(dir=output.parent, delete=False) as temporary:
        path = Path(temporary.name)
    try:
        path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        path.replace(output)
    finally:
        path.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("baseline", "candidate", "thresholds", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = (args.baseline, args.candidate, args.thresholds)
    try:
        report = compare(*(load(path) for path in inputs))
        write_report(args.output, inputs, report)
    except (OSError, ValueError, OverflowError, RecursionError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    counts = report["scenario_counts"]
    print(f"{report['result']} | {counts['passed']} passed, {counts['failed']} failed, "
          f"{counts['missing']} missing, {counts['added']} added")
    for row in report["comparisons"]:
        if row["violations"]:
            print(f"- {row['scenario']}: {', '.join(row['violations'])}")
    return int(report["result"] == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
