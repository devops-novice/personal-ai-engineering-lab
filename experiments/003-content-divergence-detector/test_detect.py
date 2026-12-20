import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().with_name("detect.py")


class DetectorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.git("init", "-q")
        self.readme = self.repo / "README.md"
        self.readme.write_text("Original\n")
        self.git("add", "README.md")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "Initial README", "--no-gpg-sign")
        self.original = self.git("rev-parse", "HEAD:README.md")

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, text=True, timeout=5
        ).strip()

    def detect(self):
        return json.loads(subprocess.check_output([sys.executable, SCRIPT], cwd=self.repo))

    def assert_failure(self, code, **options):
        process = subprocess.run(
            [sys.executable, SCRIPT], cwd=self.repo, capture_output=True,
            text=True, timeout=10, **options
        )
        self.assertEqual(process.returncode, 1)
        self.assertEqual(process.stderr, "")
        error = json.loads(process.stdout)["error"]
        self.assertEqual(error["code"], code)
        self.assertTrue(error["message"])

    def test_renamed_readme(self):
        self.readme.rename(self.repo / "renamed.md")
        self.assert_failure("missing_readme")

    def test_uncommitted_readme(self):
        self.repo = self.repo / "subdirectory"
        self.repo.mkdir()
        (self.repo / "README.md").write_text("New file")
        self.assert_failure("missing_readme")

    def test_invalid_repository(self):
        (self.repo / ".git").rename(self.repo / "saved-git")
        self.assert_failure("invalid_repository")

    def test_missing_git(self):
        self.assert_failure("missing_git", env={**os.environ, "PATH": str(self.repo)})

    @unittest.skipUnless(os.name == "posix", "Uses a POSIX executable script")
    def test_git_timeout(self):
        fake_git = self.repo / "git"
        fake_git.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(15)\n")
        fake_git.chmod(0o755)
        self.assert_failure("git_timeout", env={**os.environ, "PATH": str(self.repo)})

    def test_unchanged(self):
        self.assertEqual(self.detect(), {
            "filename": "README.md",
            "committed_hash": self.original,
            "working_hash": self.original,
            "has_changed": False,
        })

    def test_modified(self):
        self.readme.write_text("Edited\n")
        result = self.detect()
        self.assertEqual(result["committed_hash"], self.original)
        self.assertNotEqual(result["working_hash"], self.original)
        self.assertIs(result["has_changed"], True)
        self.git("add", "README.md")
        self.assertEqual(result["working_hash"], self.git("rev-parse", ":README.md"))
        self.assertEqual(self.detect(), result)


if __name__ == "__main__":
    unittest.main()
