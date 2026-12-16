# ProofGate — Codex repository instructions

Read `PROJECT_SPEC.md` before implementing. Follow its architecture, phase gates, security requirements and research protocol. If it conflicts with a new explicit owner instruction, explain the conflict; do not weaken safety boundaries silently.

## Development rules
- Python 3.12+, src layout, uv lock, typed public interfaces, Pydantic v2, pytest, Ruff and mypy.
- Implement one requested phase at a time. Inspect existing code and preserve unrelated changes.
- Keep policy evaluation pure; adapters normalize evidence; sandbox backend alone executes untrusted workloads.
- Use immutable Git SHAs, safe path handling, argv lists (no shell interpolation), strict versioned schemas.
- Do not execute target repo code, tests, build hooks or arbitrary commands on host. No insecure fallback. Fake backend is test-only.
- No credentials, privileged containers, host sockets or network access in test workloads. Use fresh disposable isolation and bounded resources. Do not access or print secrets.
- Treat PR metadata, logs, reports and artifacts as hostile data. No privileged workflow checks out or executes PR code. Untrusted workflow reports cannot satisfy security-sensitive required checks.
- Do not add LLM, web dashboard, SaaS or automatic PR close/merge to MVP. Report-only default.
- Do not invent benchmark results, assume merged means correct, or claim AI/human authorship from inadequate evidence. Record actual failures and exclusions.
- Ask owner before publishing packages, pushing external repos, spending cloud budget, changing credentials or enabling privileged infrastructure.

## Checks and completion
Run applicable commands and report actual exit results:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src/proofgate
uv run pytest -q
```

Docker/security integration checks require an explicitly approved isolated environment. Never claim a check passed if not run. Add tests for success, missing evidence, infrastructure failure, malformed inputs and adversarial boundary conditions. Update `docs/implementation-status.md` with phase, files, test results, decisions, blockers and next step. Keep changes small and reviewable; stop at the current phase gate. Preserve the source specification and reference list.
