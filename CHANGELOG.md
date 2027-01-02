# Changelog

All notable changes to ProofGate are documented here. This project follows semantic versioning. Versions before `1.0.0` are beta/preview releases and keep `mode: report` as the default.

## Unreleased advisory workflow fixes

Workerless PR reports skip replay snapshots. Configured workers batch immutable blob reads. The policy distinguishes runtime regressions and inherited optional tests. Workflow diagnostics and copyable templates have been updated.

- Treat `setup.py`, `setup.cfg`, Pipfiles and requirements/constraints variants as protected dependency files. Variants under `docs/` previously qualified for the documentation exemption.
- Reject `protected_paths` globs that can never match, such as `docs/` or `/src/**`. Existing configurations using them now fail with exit 2; write `docs/**` or `src/**`.
- Report changed symlinks, submodules, type changes, case-only renames and unusual file names in workerless action runs. Replay still refuses them.
- Record unmet `pytest.raises` and `pytest.fail` expectations as assertion failures. Rebuild worker bundles to pick this up.
- Accept plain test methods added to existing `Test*` classes. Flag more Jest selection forms, `__mocks__` and Go `testdata` changes.
- Show the operational cause when a protected path is also present, write redirected output as UTF-8, and check the output directory before replay.
- Allow a feature to verify when its candidate tests cannot import a new symbol on the base, provided head passes, original tests are preserved and candidate coverage is sufficient. Bug fixes and the strict policy still require a base assertion failure.
- Exclude import, function and class declaration lines from Python candidate coverage, since they run at import time. Results are not comparable with earlier feature verdicts.
- Support Python tests in `tests/` or `test/` directories at any depth and in root-level `test_*.py` files. Rebuild worker bundles.
- Report criss-cross histories as inconclusive in workerless runs, and let one Git fetch use the whole acquisition budget.
- Validate a benchmark worker bundle before starting a campaign, record invalid configuration separately, and remove duplicate PRs from collected metadata.

## [0.2.1b1] - Unreleased (advisory beta candidate)

- Add repository and PR identity, structured Markdown reviews, replay progress, test findings and reviewer actions to advisory reports.
- Add experimental TypeScript/TSX support through the `jest-ts` adapter and record the Git file inventory for supported comparisons.
- Align package, lockfile, report version and result schema with the intended `v0.2.1-beta.1` tag. Existing report versions remain readable.

The `v0.2.1-beta` build failed because its package metadata still declared `0.1.0`. The new candidate retains report-only scope. Hosted fork validation and updated Linux/KVM acceptance remain open.

## [0.1.0] - Unreleased (Python-only beta preparation)

Prepared locally on branch `release/v0.1.0-prep`; not yet tagged or published. Live QEMU/KVM isolation validation, GitHub fork PR integration testing, and the historical PR benchmark pilot remain open gates.

### Fixed (production-readiness review, 23 December 2026)
- Policy: a `DEPENDENCY` change no longer reports `CONTRADICTED / HEAD_ASSERTION_FAILED` for a test that already failed stably on the merge base. Inherited failures now yield `INCONCLUSIVE`, matching the specification's rule against treating pre-existing failures as new regressions.
- Classifier: conventional titles with a scope (`fix(parser): ...`, `feat(api): ...`) are now recognized. Breaking-change titles (`fix!: ...`) and malformed scopes still require manual classification.
- `action.yml`: new optional `worker` input passes an absolute bundle path to `--worker` through the environment. Previously the action could never execute tests.

### Added
- Governance and release documentation: `LICENSE` (Apache-2.0), `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`.
- Complete PEP 621 package metadata in `pyproject.toml` (`readme`, `license`, `authors`, `keywords`, `classifiers`, `[project.urls]`).
- Wheel bundling of `worker/` (`proofgate/worker`) and `schemas/` (`proofgate/schemas`), plus sdist exclusions for internal drafts and duplicate specs.
- Opt-in TestPyPI and PyPI Trusted Publishing (OIDC) jobs in `.github/workflows/release.yml` (disabled until repository variable `ENABLE_PYPI_PUBLISH` is set to `'true'`).
- Regression tests in `tests/test_release_prep.py` covering version compatibility, schema parity, dotted repository validation, `guest.py` empty candidate replies, `pytest_runner.py` adapter emission, and `build_bundle.py` assembly.
- CI checks in `.github/workflows/ci.yml` for Python 3.12/3.13, schema parity, worker syntax, package build, and clean-venv wheel smoke test.

### Changed
- Package version bumped from `0.1.0a1` to `0.1.0` (Python/`pytest` beta scope; `jest` and `go` adapters are explicitly documented as **experimental**).
- `Report.tool_version` accepts `"0.1.0.dev0"`, `"0.1.0a1"`, and `"0.1.0"` (default `"0.1.0"`); `schemas/result-v1.json` updated to match.
- `.github/workflows/release.yml` triggers on semantic version tags (`v[0-9]+.[0-9]+.[0-9]+*`), checks tag/package version parity, derives artifact filenames dynamically, and marks hyphenated tags as GitHub prereleases.

### Fixed
- `action.yml` now guards `proofgate report` on a non-empty report file so early `verify` errors (e.g., Git `InventoryError` exit 3) are reported cleanly instead of masked as exit 2.
- `src/proofgate/bench.py` (`Candidate.repository`) and `schemas/benchmark-v1.json` now align with `metadata.collect` by allowing dotted repository names while explicitly rejecting `.` and `..` path segments.
- `worker/guest.py` now includes `"adapter"` in empty `candidate_only` replies and checks `st_nlink == 1` before reading `/work/outcomes.json`.
- `worker/pytest_runner.py` now emits `"adapter": "pytest"` explicitly, guards `call.excinfo` safely, and falls back to `coverage: null` if `coverage.py` raises `CoverageException`.
- `worker/init` cleanly powers off the guest if `guest.py` exits non-zero (still fail-closed with no result frame).

## [0.1.0a1] - 2026-12-17

First alpha preview of the report-only ProofGate CLI (`v0.1.0-alpha.1` tag).

- Immutable Git object inventory, safe path checks, trusted `.proofgate.yml` loading, and deterministic change classification.
- Bounded 4-way snapshot planning (`BB`, `HH`, `HB`, `BH`), `verify --dry-run`, pure strict/class-aware policy evaluator, and Markdown/JSON reporting.
- Diskless QEMU/KVM sandbox backend, `doctor`, and bundle builder (`worker/build_bundle.py`).
- Guest runners for `pytest` (with module-level import/collection taxonomy), `jest`, and single-module `go`.
- Historical benchmark CLI (`bench collect`, `sample`, `replay`, `analyze`, `annotation-template`, `score-annotations`).
- Advisory `pull_request` GitHub Actions workflow and composite action.
