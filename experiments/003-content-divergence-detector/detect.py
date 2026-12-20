import json
from pathlib import Path
import subprocess


GIT_TIMEOUT = 5


def git(*args):
    return subprocess.check_output(
        ["git", *args], text=True, stderr=subprocess.DEVNULL, timeout=GIT_TIMEOUT
    ).strip()


def compare_readme():
    filename = "README.md"
    try:
        git("rev-parse", "--show-toplevel")
    except subprocess.CalledProcessError:
        return error("invalid_repository", "Run from a Git working tree.")

    if not Path(filename).is_file():
        return error("missing_readme", "README.md is missing from the current directory.")

    try:
        committed = git("rev-parse", "--verify", "--quiet", f"HEAD:./{filename}")
    except subprocess.CalledProcessError as exc:
        if exc.returncode == 1:
            return error("missing_readme", "README.md could not be found in HEAD.")
        raise
    working = git("hash-object", filename)
    return {
        "filename": filename,
        "committed_hash": committed,
        "working_hash": working,
        "has_changed": committed != working,
    }


def error(code, message):
    return {"error": {"code": code, "message": message}}


def main():
    try:
        result = compare_readme()
    except FileNotFoundError:
        result = error("missing_git", "Git was not found on PATH.")
    except subprocess.TimeoutExpired:
        result = error("git_timeout", f"Git timed out after {GIT_TIMEOUT} seconds.")
    except (subprocess.CalledProcessError, OSError):
        result = error("git_failed", "Git could not complete the comparison.")

    print(json.dumps(result, indent=2))
    return 1 if "error" in result else 0


if __name__ == "__main__":
    raise SystemExit(main())
