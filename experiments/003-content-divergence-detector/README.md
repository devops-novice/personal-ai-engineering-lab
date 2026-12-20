# 003 · Content divergence detector

Compare the current directory’s `README.md` with the same path in local `HEAD`.
The file must exist on disk and in that commit. Run from the repository root
with Python 3 and Git.

```sh
python3 experiments/003-content-divergence-detector/detect.py
python3 experiments/003-content-divergence-detector/test_detect.py -v
```

On success the detector exits with status 0 and prints JSON with the filename,
both Git blob IDs and a boolean `has_changed`. A content difference is a success.

Each Git command has a five-second timeout. On failure the detector exits with
status 1 and prints one JSON object to stdout. Renaming the working file gives

```json
{"error": {"code": "missing_readme", "message": "README.md is missing from the current directory."}}
```

`missing_readme` also covers a file absent from HEAD. The message identifies
which copy is missing. Other codes are `missing_git`, `invalid_repository`,
`git_timeout` and `git_failed` for other Git failures.

Tests use disposable repositories. On POSIX the timeout test runs a temporary
Git substitute that sleeps until the detector stops it after five seconds.

## Learning

`git rev-parse` reads the committed blob ID. `git hash-object` computes the
working file’s ID without storing it. Staging an edit leaves both IDs unchanged,
so the detector still reports the difference until the two versions match.
