---
name: xmodel-workflow
description: Use xflow to initialize projects, dispatch tasks to Codex, Gemini via Antigravity or Claude, run cross-family reviews, record evidence and evolve routing from local results. Also recognizes the legacy xmodel-workflow name.
---

# xflow coordinator guide

The current session, normally Claude Code, coordinates. Read §0–§4, §8 and §9 in the adjacent `RULES.md` before the first dispatch. Use English between models and the user's language for reports.

The command examples below omit the prefix `python3 "$XMODEL_HOME/scripts/xflow.py"`. On Windows use `python "$env:XMODEL_HOME\scripts\xflow.py"` or the existing scripts, for example `& "$env:XMODEL_HOME\scripts\init-project.ps1" -Path "<project>"`. Quote paths with spaces. The skill retains the compatibility name `xmodel-workflow`.

## Setup check

When the user command is on PATH, run `xflow doctor` and `xflow models list` offline. Run `xflow models check` only when catalog access is intended. User model choices in `~/.xflow/models.json` take precedence over bundled IDs. Never use `models update --apply` without explicit user approval.

Use `xflow init` once at the intended project root. Use `xflow status` to verify the detected root before dispatch. Use `xflow dispatch <family:role> --task-id <id> --prompt-file <path>` for execution and `xflow review <family:role> --author <family:role> --task-id <id>-review --prompt-file <path>` for cross-family review. Keep the low-level commands below for explicit advanced options and the documented L2 exception. Use `xflow stats` or `xflow evolve` to inspect local evidence.

Ensure `XMODEL_HOME` points to the skill directory containing `scripts/models.json`. Install from the checkout with `install.ps1` on Windows or `python3 skill/scripts/xflow.py install` on POSIX and export the reported path. Check available CLIs (`codex`, `claude`, `agy`). Respect `CLAUDE_EXE` and `AGY_EXE` overrides. Never handle credentials or login yourself.

## 1. Init

Run `init-project --path "<project>"`. The command copies missing templates, adds missing `CLAUDE.md` and `GEMINI.md` pointers, creates `.agents/runs/` and ignores it and `.agents/USAGE.md`. It inserts or refreshes the rules between whole-line `<!-- xmodel:begin -->` and `<!-- xmodel:end -->` markers in `AGENTS.md`. Use `--update` for the rules block alone. Both Git and non-Git projects are supported.

## 2. Dispatch

1. Choose L1, L2 or L3 and eligible seats under §§2–4 and §9. Account for scheduled tasks and available quota. Record scope, ownership, acceptance tests and dependencies in `.agents/TASKS.md`.
2. Fill `.agents/prompts/_task.template.md` in English. Include concrete counterexamples, tests that fail on old code, runtime-data exclusions, separate worktrees for concurrent work and measurable completion criteria.
3. Run a bounded background task and wait for notification without polling. For example, use `invoke-codex --project "<project>" --work-dir "<work>" --task-id example --role sol --prompt-file ".agents/prompts/example.md" --timeout-sec 1800`.
   - Codex seats are sol and astra. Gemini seats use `invoke-gemini` with neon, carbon or reviewer. Add `--read-only` for a planning challenge. Never dispatch hydrogen. Claude seats use `invoke-claude` with architect, reviewer or fixer.
   - Use the project root, never its `.agents` directory, for logs. Relative prompt files resolve there. Keep Gemini read-only prompts inside the work directory and use absolute paths for separate worktrees.
   - Default effort comes from the seat configuration. Use `--effort` for an approved override and `--allow-xhigh` only after sign-off for xhigh or max.
4. Read the exit code under §4. Stop on violations. Never auto-revert. If login is required, ask the user to sign in separately.
5. Before requesting review, verify real test output, the changed file list, source fidelity and untouched runtime data using local checks.

## 3. Review

Choose another family under §§0.2 and 9.3. The sole L2 backend Sol → Astra exception requires passing deterministic coverage, fresh context and adversarial diff-only review. Use a different family for every L3 review.

Fill every placeholder in `.agents/prompts/_review.template.md`. Inline the diff, list changed files, state what the coordinator already verified and specify numbered checkpoints and a word cap. Forbid Git commands, tests and writes. Record the verdict and `Categories:` line in `.agents/REVIEWS.md`.

On FAIL, forward findings verbatim. Re-review only failed items and the relevant fixes. After two unsuccessful repairs mark BLOCKED and ask the user.

## 4. Record

Scripts append `.agents/USAGE.md` automatically. Never edit it by hand. Keep executor evidence in `HANDOFF.md`, verdicts in `REVIEWS.md` and decisions in `DECISIONS.md` under `.agents/`. Use `<id>-fix1`, `<id>-fix2`, `<id>-review`, `<id>-rereview` and `<id>-challenge` consistently.

## 5. Evolve

Monthly or on request, run `firstpass --usage "<project>/.agents/USAGE.md"` with optional `--since YYYY-MM-DD`. This costs no model tokens. Compare the no-repair rates, successful-call token averages, failures and quota hits with recent review categories.

Draft changes to §9 and model IDs from local evidence. Have another family challenge the draft once under §8.2 and seek user approval. After approved changes, update linked checkouts or refresh copied installations manually and run `init-project --path "<project>" --update` on active projects.

Never trade, deploy, push, publish or delete anything without explicit user approval. Never commit credentials, tokens, usage logs or runs.
