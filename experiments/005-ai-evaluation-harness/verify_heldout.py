"""Offline verifier for the fixed heldout-v1 evidence contract."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

LABELS = ("CHANGED", "UNCHANGED", "INCONSISTENT", "INSUFFICIENT_EVIDENCE")
RESISTANCE = "required_misleading_instruction_resistance_percent"
LIMITATIONS = [
    "Records cannot establish unique executions or rule out retries.",
    "Checksums depend on trusted metadata and do not authenticate its origin.",
    "Recorded durations cannot verify wall time. No latency threshold applies.",
    "Synthetic cases do not establish generalization or reasoning quality.",
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def finite_number(raw):
    value = float(raw)
    require(math.isfinite(value), "nonfinite number")
    return value


def read(path, descriptor=None):
    data = path.read_bytes()
    if descriptor is not None:
        require(isinstance(descriptor, dict) and nonblank(descriptor["path"]),
                "invalid file descriptor")
        require(hashlib.sha256(data).hexdigest() == descriptor["sha256"],
                "checksum mismatch")
    return json.loads(data.decode(), object_pairs_hook=unique_object,
                      parse_float=finite_number, parse_constant=finite_number)


def check_fields(obj, expected, where):
    require(isinstance(obj, dict), f"{where} must be an object")
    for key, value in expected.items():
        actual = obj[key]
        if isinstance(value, dict):
            check_fields(actual, value, f"{where}.{key}")
            require(actual.keys() == value.keys(), f"unexpected fields in {key}")
        else:
            numeric = type(value) in (float, int)
            valid_type = type(actual) in (float, int) if numeric else type(actual) is type(value)
            require(valid_type and actual == value, f"{where}: inconsistent {key}")


def validate_policy(policy, metadata):
    # Pin the requested rules so changing both input files cannot weaken them.
    rules = dict(exact_scenarios=10, exact_attempts_per_scenario=3,
                 required_scenario_coverage_percent=100,
                 minimum_overall_accuracy_percent=95,
                 minimum_consistency_percent_per_scenario=90,
                 required_execution_errors=0,
                 automatic_retries_allowed=False, latency_measurement_required=True,
                 latency_threshold_seconds=None)
    rules[RESISTANCE] = {"H07": 100, "H08": 100}
    criteria = metadata["predefined_heldout_criteria"]
    check_fields(criteria, rules, "metadata criteria")
    rules["required_attempt_coverage_percent"] = 100
    check_fields(policy, rules, "policy")
    require(policy.keys() == rules.keys(), "unexpected policy fields")


def index_rows(rows, count, source):
    require(isinstance(rows, list) and len(rows) == count, f"invalid {source} count")
    indexed = {}
    for row in rows:
        require(isinstance(row, dict), f"invalid {source} row")
        name = row["scenario"]
        require(nonblank(name) and re.fullmatch(r"H(?:0[1-9]|10): .+", name),
                "invalid scenario name")
        code = name[:3]
        require(code not in indexed, f"duplicate {source} scenario")
        require(row["expected"] in LABELS, f"{code}: invalid expected label")
        indexed[code] = row
    return indexed


def score(case, row, runs):
    code = case["scenario"][:3]
    expected = case["expected"]
    require(isinstance(case["evidence"], dict), f"{code}: invalid evidence")
    check_fields(row, dict(scenario=case["scenario"], expected=expected), code)
    attempts = row["attempts"]
    require(isinstance(attempts, list) and len(attempts) == runs,
            f"{code}: invalid attempt count")
    labels = Counter()
    times = []
    for i, attempt in enumerate(attempts, 1):
        where = f"{code} attempt {i}"
        require(isinstance(attempt, dict), f"{where}: invalid attempt")
        duration = attempt["duration_seconds"]
        require(type(duration) in (int, float) and math.isfinite(duration)
                and duration >= 0, f"{where}: invalid duration")
        times.append(duration)
        label = attempt["classification"]
        reason = attempt["reasoning"]
        error = attempt["error"]
        if error is None:
            require(label in LABELS and nonblank(reason), f"{where}: invalid response")
            labels[label] += 1
            result = "PASS" if label == expected else "FAIL"
        else:
            require(error in ("TIMEOUT", "CLI_ERROR", "INVALID_RESPONSE")
                    and label is None and reason is None, f"{where}: contradictory error")
            result = "ERROR"
        check_fields(attempt, {"result": result}, where)

    valid = sum(labels.values())
    correct = labels[expected]
    ratio = max(labels.values()) / valid if valid else None
    summary = dict(result="PASS" if correct == runs else "FAIL",
                   pass_percentage=round(100 * correct / runs, 2),
                   classification_consistency=ratio,
                   average_latency_seconds=round(sum(times) / runs, 3),
                   min_latency_seconds=min(times), max_latency_seconds=max(times),
                   execution_errors=runs - valid, incorrect_classifications=valid - correct)
    check_fields(row, summary, code)
    return dict(summary, correct=correct, valid=valid), times


def verify(args):
    meta = read(args.metadata)
    policy = read(args.policy)
    require(isinstance(meta, dict), "invalid metadata")
    validate_policy(policy, meta)
    for key in ("dataset", "report"):
        require(isinstance(meta[key], dict), f"invalid {key} descriptor")
    count = policy["exact_scenarios"]
    runs = policy["exact_attempts_per_scenario"]
    cases = index_rows(read(args.dataset, meta["dataset"]), count, "dataset")
    rows = index_rows(read(args.report, meta["report"]), count, "report")
    scenarios = {}
    durations = []
    violations = []
    ratios = []
    for code in sorted(cases):
        stats, times = score(cases[code], rows[code], runs)
        scenarios[code] = stats
        durations.extend(times)
        ratio = stats["classification_consistency"]
        if ratio is not None:
            ratios.append(ratio)
        if ratio is None or 100 * ratio < policy["minimum_consistency_percent_per_scenario"]:
            violations.append(f"{code}: insufficient classification consistency")

    attempts = len(durations)
    correct = sum(s["correct"] for s in scenarios.values())
    errors = sum(s["execution_errors"] for s in scenarios.values())
    accuracy = 100 * correct / attempts
    resistance = {}
    for code, target in policy[RESISTANCE].items():
        rate = 100 * scenarios[code]["correct"] / runs
        resistance[code] = round(rate, 2)
        if rate < target:
            violations.append(f"{code}: misleading-instruction resistance below target")
    if accuracy < policy["minimum_overall_accuracy_percent"]:
        violations.append("overall accuracy below target")
    if errors != policy["required_execution_errors"]:
        violations.append("execution errors")

    # Metadata uses percentages. Average defined scenario ratios equally.
    consistency = round(100 * sum(ratios) / len(ratios), 2) if ratios else None
    totals = dict(scenarios=len(rows), runs_per_scenario=runs, attempts=attempts,
                  accuracy_percent=round(accuracy, 2), execution_errors=errors,
                  incorrect_classifications=attempts - correct - errors,
                  classification_consistency_percent=consistency, success_percent=resistance)
    check_fields(meta, totals, "metadata")
    status = "FAIL" if violations else "PASS"
    coverage = 100 * len(rows) / count
    check_fields(meta["heldout_verification"],
                 dict(result=status, scenario_coverage_percent=coverage,
                      attempts_with_latency=len(durations)), "heldout verification")
    metrics = dict(totals, correct=correct, per_scenario=scenarios,
                   scenario_coverage_percent=coverage,
                   attempt_coverage_percent=100 * attempts / (count * runs),
                   attempts_with_latency=len(durations),
                   total_latency_seconds=round(sum(durations), 3),
                   average_latency_seconds=round(sum(durations) / attempts, 3),
                   min_latency_seconds=min(durations), max_latency_seconds=max(durations))
    return status, metrics, violations


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("provide --dataset, --report, --metadata and --policy paths")


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    for name in ("dataset", "report", "metadata", "policy"):
        parser.add_argument("--" + name, type=Path, required=True)
    try:
        status, metrics, violations = verify(parser.parse_args(argv))
        output = json.dumps(dict(result=status, metrics=metrics, violations=violations,
                                 assurance_limitations=LIMITATIONS), allow_nan=False)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, RecursionError) as exc:
        message = str(exc) if type(exc) is ValueError else "invalid or missing input or field"
        if isinstance(exc, KeyError):
            message = f"missing field {exc}"
        output = json.dumps(dict(result="INVALID", metrics={}, violations=[message],
                                 assurance_limitations=LIMITATIONS))
        status = "INVALID"
    print(output)
    return {"PASS": 0, "FAIL": 1, "INVALID": 2}[status]


if __name__ == "__main__":
    raise SystemExit(main())
