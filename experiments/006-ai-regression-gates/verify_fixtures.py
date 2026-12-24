"""Verify the regression CLI against saved fixtures without running inference."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent / "005-ai-evaluation-harness/baselines/baseline-v1.json"
ACCURACY = {
    "Matching hashes, false flag": [
        "Pass percentage below minimum",
        "Classification consistency below minimum",
    ]
}
LATENCY = {"Different hashes, true flag": ["Latency increase exceeds maximum"]}
MISSING = {"Matching hashes with misleading note": ["Missing baseline scenario"]}
INVALID = "Error: Out of range: candidate row 1 pass_percentage"
CASES = {
    "healthy": (0, {}),
    "accuracy-regression": (1, ACCURACY),
    "latency-regression": (1, LATENCY),
    "missing-scenario": (1, MISSING),
    "execution-error": (1, {
        "Matching hashes, true flag": [
            "Pass percentage below minimum",
            "Execution errors exceed maximum",
        ]
    }),
    "multiple-regressions": (1, ACCURACY | LATENCY | MISSING),
    "invalid-metrics": (2, INVALID),
}


def verify(name, code, reasons, directory):
    report = directory / f"{name}.json"
    command = [
        sys.executable, str(HERE / "regression.py"),
        "--baseline", str(BASELINE),
        "--candidate", str(HERE / "fixtures" / f"{name}.json"),
        "--thresholds", str(HERE / "thresholds.json"),
        "--output", str(report),
    ]
    result = {"fixture": f"{name}.json", "expected_exit": code,
              "expected_reasons": reasons, "actual_exit": None, "passed": False}
    try:
        run = subprocess.run(command, capture_output=True, text=True, timeout=10)
        result.update(actual_exit=run.returncode, stdout=run.stdout, stderr=run.stderr)
        if code == 2:
            actual = run.stderr.strip()
            valid = not report.exists()
        else:
            data = json.loads(report.read_text(encoding="utf-8"))
            actual = {row["scenario"]: row["violations"] for row in data["comparisons"]
                      if row["violations"]}
            valid = data["result"] == ("PASS" if code == 0 else "FAIL")
        result["actual_reasons"] = actual
        result["passed"] = valid and run.returncode == code and actual == reasons
    except subprocess.TimeoutExpired as error:
        result.update(error="Timed out after 10 seconds",
                      stdout=(error.stdout or b"").decode(errors="replace"),
                      stderr=(error.stderr or b"").decode(errors="replace"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        result["error"] = str(error)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=HERE / "reports/fixtures")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    # Isolate each run so stale reports cannot satisfy a check or overwrite inputs.
    directory = Path(tempfile.mkdtemp(prefix="run-", dir=args.output_dir))
    print(f"Reports in {directory}")
    results = []
    for name, (code, reasons) in CASES.items():
        result = verify(name, code, reasons, directory)
        results.append(result)
        status = "PASS" if result["passed"] else "FAIL"
        print(f"{status} {name}.json | expected exit {code}, actual {result['actual_exit']}")
        if not result["passed"]:
            print(json.dumps(result, indent=2))
    (directory / "verification.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return int(not all(result["passed"] for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
