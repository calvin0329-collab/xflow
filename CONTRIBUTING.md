# Contributing to xflow

Keep workflow logic in the Python 3.11+ standard library core. Shell and PowerShell entry points should only forward arguments and exit codes. Keep model IDs in `skill/scripts/models.json`. Document any compatibility change and verify vendor arguments with local help before changing them.

1. Work on a local branch. Describe the expected behavior and a concrete counterexample.
2. Add focused `unittest` cases. Run them against the previous implementation and record the expected failures.
3. Run `python -m unittest discover -v` from the repository root (or use `python3`). Use temporary projects, fake executables and synthetic output only. Tests must work offline without accounts, API keys or paid calls.
4. Include changed files, real test results, platform coverage and known limitations in your change description. For routing changes, include anonymized aggregate evidence and an independent review.
5. Inspect the diff and untracked files for private paths, identifiers, prompts and credentials. Never include real usage logs, run artifacts or tokens. Follow [SECURITY.md](SECURITY.md) for sensitive reports.

CI runs on Windows, macOS and Linux with Python 3.11 and 3.12. Keep public documentation and inter-model prompts in English.
