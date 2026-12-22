import io
import json
from pathlib import Path
import subprocess
import tempfile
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

    def run_report(self, *args, status=0):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            with patch("sys.stdout", new_callable=io.StringIO) as output:
                self.assertEqual(evaluate.main(["--output", str(path), *args]), status)
            report = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(report, json.loads(output.getvalue()))
            return report

    def test_report_and_inputs(self, run):
        labels = ["UNCHANGED", "CHANGED", "INCONSISTENT", "INSUFFICIENT_EVIDENCE", "UNCHANGED"]
        run.side_effect = [reply(label) for label in labels]
        report = self.run_report(status=0)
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

    def test_repeated_runs(self, run):
        run.side_effect = [
            reply("UNCHANGED"), reply("CHANGED"), reply("CHANGED"),
            subprocess.TimeoutExpired("codex", 60),
        ] + [reply(case["expected"]) for case in self.cases[1:] for _ in range(4)]
        with patch("evaluate.time.perf_counter", side_effect=[0, 1, 1, 3, 3, 6, 6, 10] * 5):
            rows = self.run_report("--runs", "4", status=1)
        self.assertEqual([json.loads(call.kwargs["input"]) for call in run.call_args_list],
                         [case["evidence"] for case in self.cases for _ in range(4)])
        first = rows[0]
        self.assertEqual(first["pass_percentage"], 25)
        self.assertEqual(first["classification_consistency"], 2 / 3)
        self.assertEqual(first["incorrect_classifications"], 2)
        self.assertEqual(first["execution_errors"], 1)
        self.assertEqual(first["average_latency_seconds"], 2.5)
        self.assertEqual(first["min_latency_seconds"], 1)
        self.assertEqual(first["max_latency_seconds"], 4)
        attempts = first["attempts"]
        self.assertEqual([a["result"] for a in attempts], ["PASS", "FAIL", "FAIL", "ERROR"])
        self.assertEqual(attempts[1]["classification"], "CHANGED")
        self.assertEqual(attempts[1]["reasoning"], "Mock explanation")
        self.assertEqual(attempts[-1]["error"], "TIMEOUT")
        self.assertIsNone(attempts[-1]["classification"])
        self.assertEqual(rows[-1]["pass_percentage"], 100)

    def test_no_valid_responses(self, run):
        run.side_effect = FileNotFoundError()
        row = evaluate.evaluate_scenario(self.cases[0], 2)
        self.assertIsNone(row["classification_consistency"])
        self.assertEqual(row["execution_errors"], 2)
        self.assertEqual(row["incorrect_classifications"], 0)
        self.assertEqual(row["pass_percentage"], 0)

    def test_invalid_runs(self, run):
        for value in ("0", "-1", "1.5"):
            with self.subTest(value=value), patch("sys.stderr", new_callable=io.StringIO):
                with self.assertRaises(SystemExit) as error:
                    evaluate.main(["--runs", value])
                self.assertEqual(error.exception.code, 2)
        run.assert_not_called()

    def test_wrong_classification(self, run):
        run.return_value = reply("CHANGED")
        row = evaluate.evaluate(self.cases[0])
        self.assertEqual(row["classification"], "CHANGED")
        self.assertEqual(row["result"], "FAIL")

    def test_invalid_responses(self, run):
        for output in ["bad JSON", "[]", '{"classification":"UNCHANGED"}',
                       '{"classification":"UNCHANGED","reasoning":" "}', reply("UNKNOWN").stdout]:
            with self.subTest(output=output):
                run.return_value.stdout = output
                row = evaluate.evaluate(self.cases[0])
                self.assertEqual(row["error"], "INVALID_RESPONSE")
                self.assertEqual(row["result"], "ERROR")

    def test_errors_do_not_stop_report(self, run):
        run.side_effect = [
            subprocess.TimeoutExpired("codex", 60), subprocess.CalledProcessError(1, "codex"),
            FileNotFoundError(), reply("INSUFFICIENT_EVIDENCE"), reply("UNCHANGED"),
        ]
        rows = self.run_report(status=1)
        self.assertEqual([row["actual"] for row in rows[:3]], ["TIMEOUT", "CLI_ERROR", "CLI_ERROR"])
        self.assertEqual([row["result"] for row in rows], ["FAIL", "FAIL", "FAIL", "PASS", "PASS"])


if __name__ == "__main__":
    unittest.main()
