# Security

Report vulnerabilities privately through the repository's security advisory channel if enabled, or request a private contact from a maintainer without disclosing details publicly. Include affected versions, platform, impact and a minimal synthetic reproduction. Never attach credentials, real prompts or raw run logs.

Use trusted checkouts and vendor executables. Run untrusted changes in a disposable, isolated environment. Read-only checks detect some writes after execution and cannot prevent disclosure or undo side effects. Treat `.agents/USAGE.md`, `.agents/runs/` and copied results as sensitive. Git ignore rules do not protect files already tracked or force-added.
