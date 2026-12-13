# xflow

xflow is a portable workflow for teams using more than one coding assistant. Claude Code coordinates work. Codex, Gemini through Antigravity and Claude take named roles called seats. The coordinator assigns work, checks real command output and asks a different model family to review the diff.

A fresh session can lose an author's assumptions while retaining the same model's blind spots. Cross-family review adds an independent check. Tests still decide questions that can be answered deterministically.

## Requirements

- Windows, macOS or Linux with Python 3.11+ on PATH. The core uses only the standard library.
- Git for Git projects and for the test suite.
- For dispatch, install the CLIs you use and sign in yourself. xflow looks for `codex`, `claude` and `agy` on PATH, including Windows launchers such as `codex.cmd`, `claude.exe` and `agy.exe`. Set `CLAUDE_EXE` or `AGY_EXE` to an executable path to override discovery. Missing CLIs remove their seats. Plan for at least two families for independent review.
- Verify model availability and effort settings in [models.json](skill/scripts/models.json) against your accounts. No account is needed for initialization, local statistics or tests.

## Install

Run from the root of a local xflow checkout. Keep the checkout in place.

### Windows PowerShell

```powershell
.\install.ps1
& "$env:XMODEL_HOME\scripts\init-project.ps1" -Path "$HOME\Sample Project"
```

The PowerShell installer sets `XMODEL_HOME`. You can also run the Python commands directly with `python` and the path to `skill/scripts/xflow.py`.

### macOS and Linux

```sh
python3 skill/scripts/xflow.py install
export XMODEL_HOME="$PWD/skill"
python3 "$XMODEL_HOME/scripts/xflow.py" init-project --path "$HOME/Sample Project"
```

To reuse the variable in new shells, set it to the absolute skill path in your shell profile. From the checkout, `sh xflow.sh` accepts the same subcommands.

The installer reports available CLIs and links the skill into `~/.claude/skills/` and into the corresponding skills directories for existing `~/.codex/` and `~/.gemini/` homes. It uses Windows junctions or POSIX symlinks. If linking fails, it attempts a copy. Linked installs follow checkout updates. Move an outdated copy or conflicting installation aside yourself before reinstalling.

**Compatibility.** The installed skill name and directory remain `xmodel-workflow`. Existing `XMODEL_HOME`, PowerShell entry points, `xmodel:begin` and `xmodel:end` markers and usage rows remain usable. The old `-AllowTrackedLogs` bypass is removed.

## Quick start

Open your initialized project in Claude Code and try this request.

> Use xmodel-workflow to plan a small backend change. Write acceptance tests, assign Sol to implement it, and have Gemini reviewer check the diff. Show me the evidence before committing.

Initialization creates missing templates and pointers, manages a single rules block in `AGENTS.md`, and adds log paths to `.gitignore`. Existing pointers and task files stay intact. Fill in `.agents/PROJECT.md` with the goal and test command. Before dispatch, check what material the vendor will receive and confirm you are comfortable with the quota cost.

## Five actions

| Action | What happens |
|---|---|
| **Init** | Run `init-project --path <directory>`. Use `--update` (PowerShell `-Update`) for the rules block alone. |
| **Dispatch** | The coordinator records scope and ownership in `.agents/TASKS.md`, fills a task prompt and runs `invoke-codex`, `invoke-gemini` or `invoke-claude`. |
| **Review** | Verify tests and file scope first. Give a read-only reviewer the diff and specific checks. Allow two targeted repair rounds, then block. |
| **Record** | Scripts append usage automatically. Record evidence in `HANDOFF.md`, verdicts in `REVIEWS.md` and decisions in `DECISIONS.md` under `.agents/`. |
| **Evolve** | Run `firstpass` locally and compare recurring review findings. Have another family challenge proposed routing changes and obtain user approval before applying them. |

For a manual dispatch, first prepare the task and review files from the templates. Run these commands at the project root, **one step at a time**. The first two call paid or quota-limited services.

```sh
runner="$XMODEL_HOME/scripts/xflow.py"
python3 "$runner" invoke-codex --project . --task-id example --role sol --prompt-file .agents/prompts/example.md
# Check the tests and include the actual diff in the review prompt before continuing.
python3 "$runner" invoke-gemini --project . --task-id example-review --role reviewer --prompt-file .agents/prompts/example-review.md
python3 "$runner" firstpass --usage .agents/USAGE.md
```

Use `--work-dir` for a separate checkout. Relative prompt paths resolve from `--project`, where logs are stored. Keep Gemini review prompts inside the work directory. Use `--timeout-sec` for a hard deadline. See [the coordinator guide](skill/SKILL.md) and [full rules](skill/RULES.md) for role selection, levels, quota fallback and review prompts.

L1 changes need only deterministic checks. The sole same-family review exception is L2 backend Sol → Astra with passing coverage, a fresh context and an adversarial diff-only review. L3 always needs another family.

## Dispatch exit codes

| Code | Meaning and response |
|---|---|
| 0 | Completed. Verify the result independently. |
| 2 | Timeout. Check partial work before retrying. |
| 3 | Error, failed preflight or denied action. Inspect diagnostics. |
| 4 | Model or effort mismatch, including missing required Codex evidence. |
| 5 | Usage limit. Record the reset time and switch seats if eligible. |
| 6 | Read-only violation. Stop, inspect and obtain approval before reverting. |
| 7 | Login required. Sign in separately. |

## Security and limitations

- Use trusted projects and prompts. Vendors may send project content to external services. xflow never manages login or credentials. Review permissions before running a writer. Gemini writers use `--sandbox` with `--dangerously-skip-permissions`, which auto-approves tool requests.
- In Git projects, dispatch refuses unsafe usage or run logs. Never commit credentials, tokens, `.agents/USAGE.md` or `.agents/runs/`. Inspect prompts, diffs, handoffs and copied answers before sharing.
- Read-only checks compare files before and after a run. They can miss temporary changes or writes outside monitored directories. Concurrent writers can cause false alarms. Use isolated worktrees. xflow never auto-reverts.
- The coordinator must obtain explicit user approval before trading, deploying, pushing, publishing or deleting anything. These are workflow rules. A vendor's own sandbox determines what its tools can do.
- CLI output and model names vary. Missing telemetry appears as `?` or `n/a`. Windows batch launchers can reject special characters in arguments. Use a native executable or simpler paths.
- **Routing depends on your own usage data.** First pass means no logged repair suffix for a task in the selected window. The first eligible executor gets credit, excluding review, quota and login rows. Even a failed task can count as a first pass if no repair is logged. Incomplete history can inflate rates. The command reports calls, tasks, first-pass rate, average tokens on successful calls (missing counts treated as zero for compatibility), failures and quota hits. Use `--since YYYY-MM-DD` to limit the window. There is no automatic rerouting.

### Vendor compatibility

Local help checks during the port covered the following interfaces. Recheck them when changing CLI versions.

| Local command | Evidence |
|---|---|
| `codex exec --help` and `codex features list` | Standard input via `-`, `-m`, `--sandbox`, `--cd`, `--add-dir`, `-o`, `--color`, `--skip-git-repo-check`, `--ignore-user-config` and `--disable`. The feature list includes plugins, guardian_approval, multi_agent and multi_agent_v2. The CLI marks `-c` and multi_agent deprecated. |
| `claude --help` | Print mode, JSON output, model, effort, allowed and disallowed tools, permission mode, session persistence, strict MCP configuration, slash command controls and setting sources. |
| `agy --help` | `-p`, JSON output, model, print timeout, plan and accept-edits modes, sandbox, permission skipping and extra directories. xflow retains the existing model-name effort suffix. |

Help does not guarantee output schemas, feature behavior or account-specific model access. The parsers retain the existing Codex stderr and Claude and Antigravity JSON conventions. Optional model and effort fields are interpreted when present. Tests simulate those formats without making live model calls. The Windows Codex sandbox configuration is inherited from the previous scripts.

Timeouts use a Windows Job Object or a POSIX process group, with no extra grace period. Detached processes that leave a POSIX group can escape it. Read-only checks fingerprint the work directory and extra directories, including ignored files, and compare staged Git entries. They skip Git internals, redirected directory contents and the run's own output files. A large tree can make checks expensive. Failed preflight checks do not launch a seat or write a usage row. If log paths become unsafe mid-run, xflow refuses to append.

## Contributing and license

Run `python -m unittest discover -v` from the checkout with Python 3.11+ (use `python3` where needed). See [CONTRIBUTING.md](CONTRIBUTING.md) for offline tests and [SECURITY.md](SECURITY.md) for responsible reporting.

Licensed under the [Apache License, Version 2.0](LICENSE).
