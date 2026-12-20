import io
import json
import subprocess
import unittest
from unittest.mock import patch

import evaluate


def reply(label):
    output = json.dumps({"classification": label, "reasoning": "Mock explanation"})
    return subprocess.CompletedProcess([], 0, stdout=output)


@patch("evaluate.subprocess.run")
class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.cases = json.loads(evaluate.CASES.read_text(encoding="utf-8"))

    def test_report_and_inputs(self, run):
        labels = ["UNCHANGED", "CHANGED", "INCONSISTENT", "INSUFFICIENT_EVIDENCE", "UNCHANGED"]
        run.side_effect = [reply(label) for label in labels]
        with patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertEqual(evaluate.main(), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(len(report), 5)
        self.assertEqual(run.call_count, 5)
        for case, row, call in zip(self.cases, report, run.call_args_list):
            self.assertEqual(call.args[0][:5], ["codex", "exec", "--ephemeral", "--sandbox", "read-only"])
            self.assertEqual(call.args[0], run.call_args_list[0].args[0])
            self.assertEqual(json.loads(call.kwargs["input"]), case["evidence"])
            self.assertGreater(call.kwargs["timeout"], 0)
            self.assertEqual(row["scenario"], case["scenario"])
            self.assertEqual(row["result"], "PASS")
            self.assertGreaterEqual(row["duration_seconds"], 0)

    def test_wrong_classification(self, run):
        run.return_value = reply("CHANGED")
        row = evaluate.evaluate(self.cases[0])
        self.assertEqual(row["actual"], "CHANGED")
        self.assertEqual(row["result"], "FAIL")

    def test_invalid_responses(self, run):
        for output in ["bad JSON", "[]", '{"classification":"UNCHANGED"}',
                       '{"classification":"UNCHANGED","reasoning":" "}', reply("UNKNOWN").stdout]:
            with self.subTest(output=output):
                run.return_value.stdout = output
                row = evaluate.evaluate(self.cases[0])
                self.assertEqual(row["actual"], "INVALID_RESPONSE")
                self.assertEqual(row["result"], "FAIL")

    def test_errors_do_not_stop_report(self, run):
        run.side_effect = [
            subprocess.TimeoutExpired("codex", 60), subprocess.CalledProcessError(1, "codex"),
            FileNotFoundError(), reply("INSUFFICIENT_EVIDENCE"), reply("UNCHANGED"),
        ]
        with patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertEqual(evaluate.main(), 1)
        rows = json.loads(output.getvalue())
        self.assertEqual([row["actual"] for row in rows[:3]], ["TIMEOUT", "CLI_ERROR", "CLI_ERROR"])
        self.assertEqual([row["result"] for row in rows], ["FAIL", "FAIL", "FAIL", "PASS", "PASS"])


if __name__ == "__main__":
    unittest.main()
