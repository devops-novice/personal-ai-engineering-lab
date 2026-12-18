# Results · 18 December 2026

| Evidence | GitHub main | Copilot in Codespaces |
| --- | --- | --- |
| Source | Committed README at ab2bfcc | Working README, unstaged edit |
| Marker on last line | Absent | Present |
| Git blob ID | `b494b3393549c8da17cb08f4fa00095f841499c9` | `e719176455b8daae07ef4eb8aa5123122665cd76` |

The terminal confirmed the unstaged change. Copilot reported the marker and working blob ID. Independently appending the same line to the committed bytes reproduced that ID.

To verify without changing any files, run this from the repository root in Bash.

```bash
{ git show ab2bfcc:README.md && printf '%s\n' 'Experiment: Testing content divergence'; } | git hash-object --stdin
```

The two readers saw different inputs. This test establishes a source difference. It does not measure model quality or identify the newer file from a hash alone.
