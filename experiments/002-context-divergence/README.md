# 002 · Which README did the agent read?

Compare the file on GitHub with an unstaged edit in Codespaces. The test passes if the workspace agent reports the extra line and the remote reader still sees the original file.

## Reproduce in a disposable checkout

Start with a clean README on the same revision as GitHub. From the repository root run these commands once.

```bash
git rev-parse HEAD:README.md
echo 'Experiment: Testing content divergence' >> README.md
git diff -- README.md
git hash-object README.md
```

Ask Copilot to inspect the working file and report its last non-empty line, Git status and blob ID without changing anything. Ask a remote reader to inspect README.md on GitHub main. Record both sources before comparing the answers.

Only after confirming the marker is the sole unstaged change, remove it with `git restore --worktree -- README.md`.

## Learning

A branch can be up to date while the working file differs. Check the exact input each agent read before diagnosing conflicting answers. See [observations](observations.md).
