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
scenario in sequence before moving to the next, making five calls per run.

```sh
python3 evaluate.py
python3 evaluate.py --runs 3 --output three-runs.json
```

The first command makes five calls and the second makes fifteen. Each prints
JSON to stdout and replaces the selected report file (default `report.json`
in the current directory).

Each call starts in an empty temporary directory with the same prompt.
Only the evidence from `cases.json` goes to stdin. Python checks the returned
JSON for an allowed classification and a nonempty reasoning string, then
compares the classification with the local answer key.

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

## Learning

Three identical wrong answers give consistency of 1 and a pass rate of 0%.
Repeated runs help distinguish a predictable mistake from a changing answer.
The harness checks that reasoning is present but does not judge its quality.
