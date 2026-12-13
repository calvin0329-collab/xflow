# xflow roadmap

## v0.2 · Use xflow from any project

The coordinator owns planning, approval and acceptance. The command line handles deterministic checks. Work proceeds in isolated worktrees, with one owner for each area.

| Owner | Deliverable | Acceptance check |
|---|---|---|
| Launcher | User-local command and compatible installer | Invoke from a different directory containing spaces. Preserve unrelated files and shell profiles. |
| Diagnostics | Offline doctor | Detect missing CLIs, invalid seat configuration and unsafe Git logging without initiating a model session. |
| Model catalog | Discover available IDs and preview seat changes | Use real catalog formats with fake binaries. Require explicit application and support resetting an override. |
| Coordinator | Project lookup, command shortcuts and integration | Respect nested repositories, enforce read-only cross-family reviews, keep legacy commands working and update the public guide. |
| Review | Independent inspection of the integrated diff | Check privacy, shell quoting, read-only boundaries, account isolation and compatibility. Resolve blocking defects before release. |

Run offline tests on Windows, macOS and Linux with Python 3.11 and 3.12. A passing local suite is only one step. Publication requires separate approval.

## Subsequent milestones

- **v0.3 — Measurements.** Associate reviews with attempts. Distinguish failure, missing evidence and verified first-pass success. Keep any cross-project SQLite aggregation opt-in and exclude prompts, paths and source.
- **v0.4 — Scheduling.** Propose assignments using measured outcomes and quota. Keep coordinator approval, bounded retries and isolated worktrees.
- **v0.5 — Containment.** Add per-task budgets, cancellation, stronger isolation and recovery. Test interrupted and partially completed work.
- **v1.0 — Stable interfaces.** Document migration, supported CLI versions and release criteria. Verify upgrades with existing projects.

These milestones describe planned work. They do not enable background jobs, account access or automatic publication.
