# Contributing to ProofGate

Thank you for contributing to ProofGate. Please follow these engineering and safety practices when opening a pull request.

## Development setup

Requires Python `3.12+`, Git, and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --locked --python 3.12
```

## Required local checks

Run all four checks before opening a PR and report actual exit codes:

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src/proofgate
uv run --locked pytest -q
```

If you edit a Pydantic contract model, regenerate the matching JSON Schema under `schemas/` and verify `worker/*.py` compiles and `sh -n worker/init` passes.

## Design and safety rules

- **Pure policy evaluation.** `src/proofgate/policy.py` must perform no Git, filesystem, subprocess, or network I/O.
- **No untrusted execution on host.** Target repo code, tests, and build hooks must never execute directly on the controller host. There is no insecure host fallback.
- **Immutable revisions and safe paths.** Use full 40/64-hex Git SHAs, argv lists (no shell interpolation), bounded reads, and strict Pydantic v2 models.
- **Adversarial tests.** Cover success, missing evidence, infrastructure failure, malformed inputs, and boundary conditions. Use synthetic fixtures only.
- **Do not fabricate evidence.** Never invent benchmark metrics, assume merged PRs equal ground-truth correctness, or claim a test passed unless it actually ran.
- **Report-only default.** Keep `mode: report` as the default. Do not add LLMs, dashboards, SaaS infrastructure, or automatic PR merge/close actions to the core MVP.
- **Live VM tests.** The opt-in tests in `tests/test_live_replay.py` require an explicitly approved, disposable, unprivileged Linux/KVM worker with reviewed guest boot artifacts (see [docs/sandbox.md](docs/sandbox.md)).

## Preparing a release

Release maintainers can find the candidate checks, approval sequence, publication commands and recovery procedure in the [release runbook](docs/releasing.md).

## Licensing

By submitting a contribution, you agree that your contribution will be licensed under the Apache License, Version 2.0 (see [LICENSE](LICENSE)).
