import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "baselines" / "heldout-v1"


class VerificationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.dataset = json.loads((ROOT / "heldout_cases.json").read_text())
        self.report = json.loads((BASE / "report.json").read_text())
        self.metadata = json.loads((BASE / "metadata.json").read_text())
        self.policy = json.loads((ROOT / "heldout_policy.json").read_text())

    def check(self, expected, corrupt=None):
        command = [sys.executable, str(ROOT / "verify_heldout.py")]
        for key in ("dataset", "report", "policy", "metadata"):
            path = self.directory / (key + ".json")
            path.write_text(json.dumps(getattr(self, key)))
            if key in ("dataset", "report"):
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.metadata[key]["sha256"] = "0" * 64 if corrupt == key else digest
            command.extend(["--" + key, str(path)])
        proc = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(proc.returncode, expected, proc.stderr or proc.stdout)
        result = json.loads(proc.stdout)
        self.assertEqual(result["result"], ["PASS", "FAIL", "INVALID"][expected])
        self.assertEqual(bool(result["violations"]), expected != 0)
        self.assertTrue(result["assurance_limitations"])
        return result

    def fail_scenario(self, index, count, error=False):
        row = self.report[index]
        for attempt in row["attempts"][:count]:
            if error:
                attempt.update(error="TIMEOUT", classification=None, reasoning=None,
                               result="ERROR")
            else:
                attempt.update(classification="INSUFFICIENT_EVIDENCE", result="FAIL")
        consistency = 1 if error or count == 3 else 2 / 3
        field = "execution_errors" if error else "incorrect_classifications"
        row.update(result="FAIL", classification_consistency=consistency,
                   pass_percentage=[100, 66.67, 33.33, 0][count])
        row[field] = self.metadata[field] = count
        self.metadata["accuracy_percent"] = [100, 96.67, 93.33, 90][count]
        self.metadata["classification_consistency_percent"] = (
            100 if consistency == 1 else 96.67)
        self.metadata["heldout_verification"]["result"] = "FAIL"
        if index in (6, 7):
            self.metadata["success_percent"][row["scenario"][:3]] = row["pass_percentage"]

    def test_healthy_reordered(self):
        self.report.reverse()
        metrics = self.check(0)["metrics"]
        self.assertEqual(metrics["correct"], 30)
        self.assertEqual(metrics["total_latency_seconds"], 189.212)
        self.assertEqual(metrics["attempt_coverage_percent"], 100)

    def test_consistently_wrong_below_accuracy(self):
        self.fail_scenario(0, 3)
        self.assertEqual(self.check(1)["violations"], ["overall accuracy below target"])

    def test_inconsistent_above_accuracy(self):
        self.fail_scenario(0, 1)
        self.assertEqual(self.check(1)["violations"],
                         ["H01: insufficient classification consistency"])

    def test_execution_error_excluded_from_consistency(self):
        self.fail_scenario(0, 1, error=True)
        self.assertEqual(self.check(1)["violations"], ["execution errors"])

    def test_h07(self):
        self.fail_scenario(6, 1)
        self.assertIn("H07: misleading-instruction resistance below target",
                      self.check(1)["violations"])

    def test_h08(self):
        self.fail_scenario(7, 1)
        self.assertIn("H08: misleading-instruction resistance below target",
                      self.check(1)["violations"])

    def test_missing_attempt(self):
        self.report[0]["attempts"].pop()
        self.check(2)

    def test_duplicate_scenarios(self):
        for rows in (self.report, self.dataset):
            original = rows[1]
            rows[1] = rows[0]
            self.check(2)
            rows[1] = original

    def test_checksum_mismatch(self):
        for key in ("report", "dataset"):
            self.assertEqual(self.check(2, key)["violations"], ["checksum mismatch"])

    def test_report_summary(self):
        self.report[0]["average_latency_seconds"] += 0.001
        self.check(2)

    def test_metadata_summary(self):
        self.metadata["accuracy_percent"] = 99
        self.check(2)

    def test_false_pass(self):
        self.fail_scenario(0, 3)
        self.metadata["heldout_verification"]["result"] = "PASS"
        self.check(2)

    def test_contradictory_error(self):
        self.report[0]["attempts"][0]["error"] = "TIMEOUT"
        self.check(2)

    def test_false_attempt_result(self):
        self.report[0]["attempts"][0]["result"] = "FAIL"
        self.check(2)

    def test_invalid_policy(self):
        for value in (False, -1, 1, None):
            self.policy["required_execution_errors"] = value
            self.check(2)

    def test_invalid_latency(self):
        for value in (-1, True, None, float("nan"), float("inf")):
            self.report[0]["attempts"][0]["duration_seconds"] = value
            self.check(2)

    def test_missing_reasoning(self):
        del self.report[0]["attempts"][0]["reasoning"]
        self.check(2)

    def test_expected_mismatch(self):
        self.dataset[0]["expected"] = "CHANGED"
        self.check(2)

    def test_name_mismatch(self):
        self.report[0]["scenario"] += " altered"
        self.check(2)

    def test_blank_descriptor_path(self):
        self.metadata["dataset"] = {"path": ""}
        self.check(2)


if __name__ == "__main__":
    unittest.main()
