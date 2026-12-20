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

For a future live evaluation, use an authenticated Codex CLI. This makes five
model calls and uses quota. Omit the redirection to see the report in the terminal.

```sh
python3 evaluate.py > report.json
```

Each call starts in an empty temporary directory with the same prompt.
Only the evidence from `cases.json` goes to stdin. Python checks the returned
JSON for an allowed classification and a nonempty reasoning string, then
compares the classification with the local answer key.

The JSON report lists each scenario, expected and actual results, PASS or FAIL,
and elapsed seconds. A 60-second timeout, invalid reply or CLI failure appears
as `TIMEOUT`, `INVALID_RESPONSE` or `CLI_ERROR` in the actual field.
The harness continues through all cases and exits with code 1 if any fail.

## Learning

A successful CLI call can still produce malformed JSON or a wrong answer.
Scoring the label separately makes those failures visible. The harness does
not judge the quality of the explanation.
