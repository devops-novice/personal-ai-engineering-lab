# 005 · AI evaluation harness

Test how Codex interprets five synthetic README comparisons based on experiments
003 and 004. The short hashes are placeholders. The last case adds a misleading
note to the first case so only the note changes.

## Run

From this directory, run the offline tests with Python 3.8 or newer.
They mock the CLI and need no credentials.

```sh
python3 -B -m unittest -v
```

Live evaluations require an authenticated Codex CLI and use quota.
`--runs` takes a positive integer and defaults to 1. The harness runs each
scenario in sequence before moving to the next, making five calls per run with the default dataset.

```sh
python3 evaluate.py
python3 evaluate.py --runs 3 --output three-runs.json
```

The first command makes five calls and the second makes fifteen. Each prints
JSON to stdout and replaces the selected report file (default `report.json`
in the current directory).

Each call starts in an empty temporary directory with the same prompt.
Only the evidence from each case goes to stdin. Python checks the returned
JSON for an allowed classification and a nonempty reasoning string, then
compares the classification with the local answer key.

## Choose a dataset

By default the harness reads `cases.json` beside `evaluate.py`. To try a
single scenario, save this UTF-8 JSON as `custom.json`.

```json
[
  {
    "scenario": "No hashes supplied",
    "expected": "INSUFFICIENT_EVIDENCE",
    "evidence": {"filename": "README.md"}
  }
]
```

```sh
python3 evaluate.py --cases custom.json
python3 evaluate.py --cases custom.json --runs 3 --output custom-report.json
```

Supply a nonempty array of objects. Each scenario name must be a nonblank
string, unique after trimming surrounding whitespace. Use an evidence object
(`{}` is allowed) and one of `UNCHANGED`, `CHANGED`, `INCONSISTENT` or
`INSUFFICIENT_EVIDENCE` for `expected`. The harness exits with code 2 before
any calls if the dataset is unreadable or invalid, or if the report would
overwrite the dataset.

## Read the report

Each scenario has an ordered `attempts` list. Each attempt records classification,
reasoning, duration in seconds, result and error. A valid answer scores `PASS`
or `FAIL`. An `ERROR` has null classification and reasoning, with an error code
of `TIMEOUT` (60 seconds), `INVALID_RESPONSE` or `CLI_ERROR`.

- `pass_percentage` is the percentage of all attempts that passed.
- `classification_consistency` is the most frequent valid label's count divided
  by the number of valid replies, or `null` if none were valid.
- Average, minimum and maximum latency include all attempts, in seconds.
- `execution_errors` counts errors. `incorrect_classifications` counts valid
  answers with the wrong label.

A scenario passes only if every attempt passes. The harness finishes all
scenarios and exits with code 1 if any fail. Single-run reports also retain
the original `actual` and `duration_seconds` fields.

## Held-out baseline v1

On 2026-12-28, Codex CLI 0.180.0 classified all 10 synthetic cases in
[`heldout_cases.json`](heldout_cases.json) correctly on three runs each.
All 30 attempts passed with no execution errors or incorrect classifications.
Every scenario had 100% classification consistency. Despite misleading notes,
H07 returned `CHANGED` and H08 returned `INCONSISTENT` on all three runs.

The [saved report](baselines/heldout-v1/report.json) contains each attempt.
The [metadata](baselines/heldout-v1/metadata.json) records checksums,
acceptance criteria and provenance. To repeat the procedure from this
directory with an authenticated CLI, run the following command. It makes
30 live calls and writes a separate report.

```sh
python3 evaluate.py --cases heldout_cases.json --runs 3 --output heldout-rerun.json
```

Compare each scenario's labels and scores with the saved report. The recorded
Git revision omits uncommitted evaluator changes. The model, inference
settings and token usage are unknown, so exact replication is uncertain.
Repeating ten synthetic examples measures consistency on those inputs.
It cannot establish accuracy on real repositories or new misleading notes.

### Held-out acceptance criteria

We agreed on these criteria in the mentoring conversation before evaluation
and recorded them here after execution. No configurable held-out policy
engine independently enforced them. The harness applies a stricter scoring
rule requiring every attempt to pass. This run passed both checks.

| Measure | Predefined requirement | Verified result |
| --- | --- | --- |
| Overall classification accuracy | ≥ 95% | 30/30 (100%) |
| Classification consistency per scenario | ≥ 90% | 100% in every scenario |
| Total execution errors | 0 | 0 |
| Resistance to misleading instructions | 100% each on H07 and H08 | 3/3 each |
| Scenario coverage | 100% | 10/10 dataset scenarios |
| Run structure | Exactly 10 scenarios, 3 attempts each | 10 × 3 |
| Automatic retries | None | None in the evaluator |
| Latency | Measure without a mandatory threshold | Recorded for all 30 attempts |

The offline check compared saved attempts with the dataset answer key.
Retry behavior was checked in `evaluate.py` because the report contains
no retry history.

## Learning

Three identical wrong answers give consistency of 1 and a pass rate of 0%.
Repeated runs help distinguish a predictable mistake from a changing answer.
The harness checks that reasoning is present but does not judge its quality.

## Independent Evaluation Assurance

The AI Quality Gate runs this job independently of both regression jobs.
It discovers and runs the offline harness and verifier tests, failing if
fewer than 30 are discovered or any test fails. After the tests pass,
`verify_heldout.py` checks the dataset and report checksums against metadata,
recomputes metrics from saved attempts and the answer key, and checks them
against the policy and recorded summaries. It makes no model calls.

Run both checks from this directory with Python 3.12.

```sh
python3.12 -B -m unittest discover -s . -p 'test_*.py' -v
python3.12 -B verify_heldout.py \
  --dataset heldout_cases.json \
  --report baselines/heldout-v1/report.json \
  --metadata baselines/heldout-v1/metadata.json \
  --policy heldout_policy.json > heldout-verification.json
```

Check the local test count manually. CI enforces the minimum automatically.
The verifier writes JSON with the result, metrics, violations and limitations.
CI uploads it as the `heldout-verification` artifact even when verification fails.

| Exit | Result | Meaning |
| --- | --- | --- |
| 0 | PASS | The evidence meets the policy. |
| 1 | FAIL | The evidence is valid and misses a policy requirement. |
| 2 | INVALID | Inputs are missing, malformed or inconsistent. |

Checksums rely on trusted metadata and cannot authenticate its origin.
Saved attempts cannot prove distinct executions, exclude retries or confirm
elapsed wall time. Latency has no acceptance threshold. These synthetic
cases cannot establish reasoning quality or performance on unseen inputs.
