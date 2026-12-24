# Experiment 006 — AI regression testing and quality gates

Decide whether a saved evaluation meets release criteria. This offline Python
standard library tool reads Experiment 005 data without invoking a model.

## Run

From this directory, compare the original baseline with itself and run the tests.

```sh
baseline=../005-ai-evaluation-harness/baselines/baseline-v1.json
python3 regression.py --baseline "$baseline" --candidate "$baseline" \
  --thresholds thresholds.json --output comparison.json
python3 -B -m unittest -v
```

To check an existing evaluator report, use the same baseline variable and
supply the path to the saved report.

```sh
python3 regression.py --baseline "$baseline" --candidate ../005-ai-evaluation-harness/report.json \
  --thresholds thresholds.json --output comparison.json
```

## Architecture

1. Load UTF-8 JSON. Accept a summary object with a `results` array or the
   evaluator's raw array. Require a nonempty baseline.
2. Index rows by exact, unique, nonblank `scenario` name. Validate `expected`
   against Experiment 005's labels and reject changes for matched names.
3. Check all candidate metrics, then report every violation in scenario name
   order. New scenarios get the absolute checks only.
4. Print a summary and atomically replace the output with JSON containing
   `result`, `scenario_counts`, `thresholds` and `comparisons`. Each comparison
   includes both sets of observed metrics, relative latency change and violations.
   The output directory must exist. Input paths and their aliases are protected.

## Inclusive gates

All five keys are required. Unknown keys are rejected. Limits apply per scenario.

| Key | Default | Rule |
| --- | --- | --- |
| `minimum_pass_percentage` | 95 | Minimum candidate pass rate, from 0 to 100 |
| `minimum_classification_consistency` | 0.90 | Minimum most frequent valid label share, from 0 to 1 |
| `maximum_latency_increase_percentage` | 25 | Maximum allowed slowdown, a nonnegative percentage |
| `maximum_execution_errors` | 0 | Maximum error count, a nonnegative integer |
| `require_all_baseline_scenarios` | true | Missing names fail when true and are marked SKIP when false |

Candidate consistency of `null` means no valid replies and always fails.
Latency uses nonnegative average seconds and computes
`100 * (candidate - baseline) / baseline`. Two zeroes give 0%. A positive
time after zero fails with a null percentage. Missing pairs also have no percentage.

## Exit codes

- **0** means PASS.
- **1** means FAIL. The report includes all quality violations.
- **2** means invalid arguments, data, configuration or file error. An earlier
  report may still exist. Check the exit code before consuming it.

## Limitations and learning

A consistent wrong answer can score 100% consistency, so accuracy has its own
gate. Only latency is relative to baseline. The tool trusts the four summary
metrics and ignores attempt details, harness verdicts and metadata. It cannot
verify sample sizes or account for timing noise. With coverage disabled, even
an empty candidate can pass with every baseline scenario skipped.
