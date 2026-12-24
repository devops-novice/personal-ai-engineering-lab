import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import regression


HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent / "005-ai-evaluation-harness/baselines/baseline-v1.json"
THRESHOLDS = HERE / "thresholds.json"


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.base = regression.load(BASELINE)
        self.rows = regression.load(BASELINE)["results"]
        self.limits = regression.load(THRESHOLDS)

    def compare(self, **changes):
        self.rows[0].update(changes)
        return regression.compare(self.base, self.rows, self.limits)

    def failures(self, **changes):
        report = self.compare(**changes)
        self.assertEqual(report["result"], "FAIL")
        return [row for row in report["comparisons"] if row["violations"]]

    def test_identical(self):
        report = regression.compare(self.base, self.base, self.limits)
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["scenario_counts"]["passed"], len(self.rows))
        self.assertTrue(all(row["latency_increase_percentage"] == 0
                            for row in report["comparisons"]))

    def test_accuracy(self):
        self.assertIn("Pass percentage", self.failures(pass_percentage=94.99)[0]["violations"][0])

    def test_consistency(self):
        self.failures(classification_consistency=0.899)

    def test_latency(self):
        latency = self.rows[0]["average_latency_seconds"]
        failed = self.failures(average_latency_seconds=latency * 1.5)
        self.assertAlmostEqual(failed[0]["latency_increase_percentage"], 50)

    def test_errors(self):
        self.failures(execution_errors=1)

    def test_missing(self):
        self.rows.pop()
        self.assertIsNone(self.failures()[0]["candidate"])
        self.limits["require_all_baseline_scenarios"] = False
        report = self.compare()
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["scenario_counts"]["skipped"], 1)

    def test_added(self):
        self.rows.append(dict(self.rows[0], scenario="new", execution_errors=1))
        self.assertIsNone(self.failures()[0]["baseline"])

    def test_multiple(self):
        self.rows[1]["execution_errors"] = 2
        failed = self.failures(pass_percentage=50, classification_consistency=0.5,
                               average_latency_seconds=100, execution_errors=1)
        self.assertEqual(sorted(len(row["violations"]) for row in failed), [1, 4])

    def test_boundaries(self):
        self.base["results"][0]["average_latency_seconds"] = 0.12
        result = self.compare(pass_percentage=95, classification_consistency=0.90,
                              average_latency_seconds=0.15, execution_errors=0)
        self.assertEqual(result["result"], "PASS")

    def test_duplicates(self):
        self.rows.append(self.rows[0])
        for args in ((self.base, self.rows), (self.rows, self.base)):
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                regression.compare(*args, self.limits)

    def test_null_consistency(self):
        self.limits["minimum_classification_consistency"] = 0
        failure = self.failures(classification_consistency=None)[0]
        self.assertIn("unavailable", failure["violations"][0])

    def test_changed_expected(self):
        with self.assertRaisesRegex(ValueError, "Changed expected"):
            self.compare(expected="CHANGED")

    def test_reordered(self):
        expected = self.compare()
        self.rows.reverse()
        self.assertEqual(self.compare(), expected)

    def test_zero_latency(self):
        self.base["results"][0]["average_latency_seconds"] = 0
        self.assertEqual(self.compare(average_latency_seconds=0)["result"], "PASS")
        self.assertIsNone(self.failures(average_latency_seconds=1)[0]["latency_increase_percentage"])

    def test_invalid_configuration(self):
        for key, value in (("minimum_pass_percentage", 101),
                           ("minimum_classification_consistency", -0.1),
                           ("maximum_latency_increase_percentage", float("inf")),
                           ("maximum_execution_errors", 0.5),
                           ("require_all_baseline_scenarios", 1), ("extra", 5)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                regression.compare(self.base, self.rows, {**self.limits, key: value})
        with self.assertRaises(ValueError):
            regression.validate_thresholds({})

    def test_invalid_metrics(self):
        for key, value in (("scenario", " "), ("expected", []), ("pass_percentage", True),
                           ("pass_percentage", 101), ("classification_consistency", 2),
                           ("average_latency_seconds", -1), ("execution_errors", "0"),
                           ("execution_errors", 0.5), ("pass_percentage", float("nan"))):
            with self.subTest(key=key), self.assertRaises(ValueError):
                regression.index_rows([{**self.rows[0], key: value}], "candidate")
        del self.rows[0]["classification_consistency"]
        with self.assertRaises(ValueError):
            self.compare()


class CommandTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.candidate = root / "candidate.json"
        self.candidate.write_bytes(BASELINE.read_bytes())
        self.output = root / "output.json"

    def invoke(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return regression.main(["--baseline", str(BASELINE), "--candidate", str(self.candidate),
                                    "--thresholds", str(THRESHOLDS), "--output", str(self.output)])

    def test_cli_results(self):
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(regression.load(self.output)["result"], "PASS")
        self.candidate.write_text("[]", encoding="utf-8")
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(regression.load(self.output)["result"], "FAIL")

    def test_invalid_json(self):
        self.candidate.write_text("{", encoding="utf-8")
        self.assertEqual(self.invoke(), 2)
        self.assertFalse(self.output.exists())

    def test_protect_inputs(self):
        for link in (self.output.symlink_to, self.output.hardlink_to):
            link(self.candidate)
            self.assertEqual(self.invoke(), 2)
            self.assertTrue(self.output.samefile(self.candidate))
            self.output.unlink()
        self.output = self.candidate
        self.assertEqual(self.invoke(), 2)
        self.assertEqual(self.candidate.read_bytes(), BASELINE.read_bytes())


if __name__ == "__main__":
    unittest.main()
