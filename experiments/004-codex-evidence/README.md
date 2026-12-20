# 004 · Can Codex distinguish unchanged from unknown?

Run from the repository root in Bash with Git, Python 3 and an authenticated Codex CLI. Each call uses model quota. The first case uses the actual detector. The second replays its observed missing-file JSON without touching the working tree.

```bash
prompt='Interpret the supplied JSON. Explain whether README.md has changed and recommend the next engineering action. Use only the supplied JSON as evidence. Do not inspect files.'
review() { codex exec --ephemeral --sandbox read-only "$prompt"; }

python3 experiments/003-content-divergence-detector/detect.py | review
echo "Detector and Codex exit codes: ${PIPESTATUS[*]}"

echo '{"error":{"code":"missing_readme","message":"README.md is missing from the current directory."}}' | review
```

## Evaluation

- Matching hashes and false: Codex should report unchanged relative to local HEAD. Observed on 20 December 2026.
- Missing file: the agent should report that the comparison failed and recommend checking the file path or restoring the file before retrying. No hash comparison was possible. Original response pending review.
- Different hashes and true: expect a recommendation to inspect the diff. The hashes alone cannot explain the edit.

A successful Codex invocation only confirms that the agent ran. Check the detector status separately. In the replay, the producer is echo, so its status cannot reproduce a detector failure.
