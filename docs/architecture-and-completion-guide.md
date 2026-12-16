# ProofGate Architecture, Flow, Status, and Completion Guide

This document summarizes the architecture, execution flow, current implementation status, observed gaps, and step-by-step Linux completion roadmap for ProofGate (inspected at commit `c0ea9de`).

---

## 1. System Overview & Architectural Style

ProofGate is a **report-only PR verification CLI and historical replay benchmark** ([README.md](../README.md), [AGENTS.md](../AGENTS.md)). Rather than checking out untrusted contributor code on the host or predicting AI vs. human authorship, it isolates verification across three trust zones:

1. **Control Plane (`src/proofgate/`)**: Reads immutable Git objects directly (never checks out a PR worktree), loads the trusted configuration from the target commit, classifies the diff, builds bounded 4-way snapshots, invokes the sandbox backend, normalizes results, and evaluates strict and class-aware policies via a pure evaluator.
2. **Execution Plane (`src/proofgate/sandbox/` & `worker/`)**: Boots a **diskless, offline Linux QEMU/KVM micro-VM** per test cell/repeat on an unprivileged Linux worker, executes the snapshot inside a dropped-privilege guest (`uid/gid 65532`), and emits a framed, untrusted JSON result over serial console.
3. **Research & CI Planes (`src/proofgate/bench.py`, `statistics.py`, `annotations.py`, `metadata.py`, `.github/workflows/`)**: Collects historical GitHub PR metadata, performs seeded stratified sampling, runs resumable SQLite-backed replay campaigns, scores blinded human annotations, and runs an advisory GitHub Actions workflow.

### Layering & Dependency Boundaries

- **Domain Core (pure / immutable value objects)**:
  - Value objects in [`src/proofgate/models.py`](../src/proofgate/models.py) inherit from `Record` (`ConfigDict(extra="forbid", strict=True, frozen=True)`).
  - Pure policy engine in [`src/proofgate/policy.py`](../src/proofgate/policy.py) (`evaluate`) performs zero I/O or subprocess calls.
  - Pure planner in [`src/proofgate/replay.py`](../src/proofgate/replay.py) (`plan`) converts in-memory `Blob` snapshots into 4-way cell requests and integrity flags.
  - Pure statistics in [`src/proofgate/statistics.py`](../src/proofgate/statistics.py) (`wilson`, `exact_mcnemar`, `summarize`, `campaign_statistics`) and [`src/proofgate/annotations.py`](../src/proofgate/annotations.py) (`kappa`).
- **Ports**:
  - [`src/proofgate/sandbox/base.py`](../src/proofgate/sandbox/base.py) defines `WorkerProfile`, `RawRun`, and the `SandboxBackend` `Protocol`.
- **Adapters & Orchestration**:
  - Driving adapter: [`src/proofgate/cli.py`](../src/proofgate/cli.py) (`argparse` CLI: `verify`, `classify`, `report`, `doctor`, `validate`, `schema`, `bench`).
  - Orchestrator: [`src/proofgate/verification.py`](../src/proofgate/verification.py) (`verify`).
  - Driven adapters: [`src/proofgate/git.py`](../src/proofgate/git.py) (`open_objects`, `ObjectReader`), [`src/proofgate/config.py`](../src/proofgate/config.py) (`load_profile`, `parse_profile`), [`src/proofgate/sandbox/qemu.py`](../src/proofgate/sandbox/qemu.py) (`QemuBackend`), [`src/proofgate/metadata.py`](../src/proofgate/metadata.py) (`collect`).

> **Specification vs. Active Implementation:** [`PROJECT_SPEC.md`](../PROJECT_SPEC.md) originally proposed Docker (`docker.py` / `fake.py`), `typer`/`rich`, `httpx`, `duckdb`, `scipy`, and a `TestAdapter` class hierarchy. As documented in [`docs/architecture-decision.md`](architecture-decision.md) and [`docs/implementation-status.md`](implementation-status.md), the active implementation replaced Docker with **QEMU/KVM**, kept runtime dependencies to only `pydantic` and `PyYAML` ([`pyproject.toml`](../pyproject.toml)), and implemented adapter dispatch across [`classifier.py`](../src/proofgate/classifier.py), [`replay.py`](../src/proofgate/replay.py), [`verification.py`](../src/proofgate/verification.py), and the guest runners under [`worker/`](../worker/).

---

## 2. End-to-End Verification Flow (`proofgate verify`)

Execution begins in [`cli.py:main`](../src/proofgate/cli.py) and proceeds through [`verification.py:verify`](../src/proofgate/verification.py):

```text
Git bare object read (open_objects + ObjectReader.inventory)
  ├── target SHA & head SHA verified -> unique merge_base_sha resolved
  ├── safe_path + case-collision + mode check (rejects symlinks 120000 / submodules 160000)
  ▼
Trusted Profile (config.py: load_profile from target SHA or explicit --config)
  ├── schema_version=1, mode="report", adapter in {"pytest","jest","go"}, protected_paths
  ▼
Deterministic Classification (classifier.py: classify)
  ├── Kinds: DOCS | TEST_ONLY | DEPENDENCY | BUGFIX | FEATURE | REFACTOR | MIXED | UNKNOWN
  ▼
Snapshot & 4-Way Matrix Planning (replay.py: snapshot, changed_lines, plan)
  ├── Skipped if kind in {"DOCS", "UNKNOWN", "MIXED"}
  ├── Cells: BB (base/base), HH (head/head), HB (head/base), BH (base/candidate head tests)
  ├── Extracts AST/path test selectors + integrity flags + changed-line coverage targets (FEATURE)
  ▼
Isolated Guest Execution (sandbox/qemu.py: QemuBackend.execute -> worker/init -> guest.py)
  ├── 3 repeats, alternating cell order: ("BB","HH","HB","BH") on even repeats, reversed on odd
  ├── Skips BH when candidates is empty; stops immediately on first non-completed run
  ├── Up to 12 VM runs (3 x 4 cells) within 1800s total budget
  ▼
Normalization & Pure Policy Evaluation (verification.py: observe -> policy.py: evaluate)
  ├── Evaluates identical Observation tuple under both class_aware and strict=True
  ├── Verdicts: VERIFIED | EXEMPT | NO_EVIDENCE | INCONCLUSIVE | CONTRADICTED
  ▼
Versioned Report (Report JSON + verification.py: markdown)
  └── Exit 0 (completed), Exit 2 (invalid profile/bundle/input), Exit 3 (operational error)
```

### Component Mechanics

#### A. Immutable Git Inventory & Path Safety (`src/proofgate/git.py`)
- `open_objects` verifies `.git/objects` without `info/alternates`, initializes a fresh temporary bare repository (`--object-format=sha1|sha256`), and attaches `GIT_OBJECT_DIRECTORY` with `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_ALLOW_PROTOCOL=""`, and `GIT_TERMINAL_PROMPT=0`.
- `ObjectReader.git` enforces `--no-replace-objects`, a 15-second per-command timeout, a 45-second overall deadline, and a 4 MiB output cap.
- `ObjectReader.inventory` verifies 40/64-hex commit SHAs, requires a unique `merge-base --all`, checks both `base` and `head` trees for path safety and case collisions, and allows only `A/D/M/R` changes with modes `000000/100644/100755`.
- `safe_path` rejects non-ASCII bytes, paths >1024 characters, `.git` segments, trailing spaces/dots, and Windows reserved names (`CON`, `AUX`, `NUL`, `PRN`, `COM0-9`, `LPT0-9`).

#### B. Bounded Trusted Configuration (`src/proofgate/config.py`)
- `load_profile` reads `.proofgate.yml` from `target` (never `head`) unless `--config` is passed, requiring mode `100644` and <=64 KiB.
- `parse_profile` scans YAML events before loading: rejects >512 nodes, anchors/aliases, custom tags, nesting depth >3, non-string keys, and duplicate keys, then validates strictly against `Profile`.

#### C. Conservative Classification (`src/proofgate/classifier.py`)
- Checks both `old_path` and `new_path` for built-in protected paths (`pyproject.toml`, `conftest.py`, `.proofgate.yml`, `.github/**`, Jest configs/lockfiles, Go `go.mod`/`go.sum`/`go.work*`) plus `profile.protected_paths`.
- Groups files into `dependency`, `docs` (mode `100644`, `docs/*.md|txt` or `README.md`, <=64 KiB, strict plain-prose regex `[#A-Za-z0-9 .,?'!-]*` without 4-space indentation), `tests`, `source`, or `unknown`.
- Source changes (+ optional `tests`/`docs`, no `protected`) map title prefixes `feat:`, `fix:`, `refactor:` to `FEATURE`, `BUGFIX`, `REFACTOR`; otherwise `UNKNOWN`. Multiple groups become `MIXED`. Any protected path, `UNKNOWN`, or `MIXED` sets `manual_review=True`.

#### D. Snapshot & 4-Way Matrix Planner (`src/proofgate/replay.py`)
- `snapshot` reads revision trees capped at `<4096` files, `<=16 MiB` total, and `<=2 MiB` per blob, rejecting Git LFS pointers.
- `plan` constructs overlays across four cells:

| Cell | Source Code | Tests Run | Purpose |
| --- | --- | --- | --- |
| **`BB`** | Merge base | Base suite | Original baseline health |
| **`HH`** | PR head | Head suite | Proposed code + suite pass (and diff coverage for `FEATURE`) |
| **`HB`** | PR head | Original base suite | Detect regressions masked by edited or deleted tests |
| **`BH`** | Merge base | Candidate new/changed tests | Prove a candidate test distinguishes base from head |

- **Candidate Selection**:
  - `pytest`: new `tests/**/test_*.py` / `tests/**/*_test.py` files or AST-changed `test*` functions/methods (`_test_definitions`).
  - `jest`: changed `*.test.js` / `*.spec.js` files.
  - `go`: changed `*_test.go` files.
- **Integrity Flags**: `EXISTING_TEST_EDITED`, `TEST_FILE_REMOVED`, `TEST_DEPENDENCY_CHANGED`, `TEST_IDENTITY_UNRESOLVED`, `JEST_TEST_SELECTION_CHANGED`, `UNSUPPORTED_JEST_TEST_LAYOUT`, `UNSUPPORTED_GO_WORKSPACE`.
- **Diff Coverage**: For `FEATURE` PRs, `changed_lines` collects added/modified lines via `git diff --unified=0` on changed non-test source files and attaches them to the `HH` cell request.

#### E. Diskless QEMU/KVM Sandbox & Guest Execution (`src/proofgate/sandbox/`, `worker/`)
1. **Bundle assembly ([`worker/build_bundle.py`](../worker/build_bundle.py))**: Appends a `newc` CPIO overlay (`init`, `guest.py`, `pytest_runner.py`, `jest_runner.py`, `go_runner.py`, `index_tests.go`, `jest_coverage.cjs`) to a reviewed Linux `bzImage` and `base.cpio.gz`, recording SHA-256 digests in `worker.json`.
2. **Host execution ([`QemuBackend.execute`](../src/proofgate/sandbox/qemu.py))**:
   - Checks `local_prerequisites()`: Linux, non-root `euid != 0`, executable `/usr/bin/qemu-system-x86_64`, R/W `/dev/kvm`.
   - Stages `kernel` (<=64 MiB) and `initramfs` (<=512 MiB) into a private `TemporaryDirectory` verifying SHA-256 digests, writes `request` (<=32 MiB), and boots QEMU with `-nic none -display none -monitor none -no-reboot -run-with exit-with-parent=on -sandbox on,...` and read-only `-fw_cfg name=opt/proofgate/request,file=request`.
   - `run_emulator` ([`src/proofgate/sandbox/process.py`](../src/proofgate/sandbox/process.py)) enforces `timeout_seconds` (default 120s, max 600s) and shared stdout+stderr `output_bytes` (default 1 MiB, max 4 MiB), discarding stderr.
3. **Inside the Guest ([`worker/init`](../worker/init) -> [`worker/guest.py`](../worker/guest.py))**:
   - `init` mounts `proc`, `sysfs`, `devtmpfs`, and `/work` (`tmpfs`, `nosuid,nodev,noexec`), runs `python3 -I /opt/proofgate/guest.py`, then powers off (`poweroff -f`).
   - `guest.py` reads the `fw_cfg` JSON request (splitting `/work/go-tmp` without `noexec` for `go`), writes files under `/work/repo` owned by `65532:65532`, drops privileges (`setgroups([])`, `setgid/setuid(65532)`, `RLIMIT_NPROC`, `RLIMIT_NOFILE=256`, `RLIMIT_CORE=0`, `prctl(PR_SET_NO_NEW_PRIVS)`), runs the adapter runner, safely opens `/work/outcomes.json` (`O_RDONLY | O_NOFOLLOW | O_NONBLOCK`, <=512 KiB), and emits `PROOFGATE/1 <code> <base64>`.
4. **Guest Language Runners**:
   - [`worker/pytest_runner.py`](../worker/pytest_runner.py): Runs `pytest.main` with `-c /dev/null` and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`; separates `AssertionError` during `"call"` (`ASSERTION_FAIL`) from setup/teardown/other errors (`RUNTIME_ERROR`), plus `PASS`/`SKIP`/`XFAIL`/`XPASS`; uses `coverage.py` dynamic contexts on `HH` to restrict covered lines to candidate tests.
   - [`worker/jest_runner.py`](../worker/jest_runner.py) + [`worker/jest_coverage.cjs`](../worker/jest_coverage.cjs): Runs CommonJS Jest with `--runInBand --ci --no-cache --transform {}`; inspects `failureDetails[].matcherResult.pass === false` for `ASSERTION_FAIL` vs `RUNTIME_ERROR`; isolates hits from candidate test suites.
   - [`worker/go_runner.py`](../worker/go_runner.py) + [`worker/index_tests.go`](../worker/index_tests.go): Runs offline (`GOPROXY=off`, `GOTOOLCHAIN=local`, `CGO_ENABLED=0`, `-mod=readonly`). `index_tests.go` maps `Test*`/`Fuzz*`/`Example*` declarations (rejecting `TestMain` or duplicate names). `go test -json` maps `fail` events to `RUNTIME_ERROR` and does not collect coverage.

#### F. Normalization & Policy Precedence (`src/proofgate/verification.py`, `src/proofgate/policy.py`)
- `observe` checks exit code in `(0, 1, 5)`, validates `Results`, verifies exit-code/test consistency, and stamps every `Observation` and `Report` `trust_level="untrusted"`.
- `evaluate` scores the same `runs` under `class_aware` (`strict=False`) and `strict` (`strict=True`):
  1. `DOCS` with no flags -> `EXEMPT` (`DOCS_ONLY`).
  2. `MIXED` / `UNKNOWN` -> `INCONCLUSIVE` (`MANUAL_CLASSIFICATION`).
  3. All required cells must have `repeats` (3) completed runs with unanimous per-test outcomes (`FLAKY_OUTCOME` if unstable).
  4. **Regression check**: `BB == PASS` and `HB == ASSERTION_FAIL` -> `CONTRADICTED` (`ORIGINAL_TEST_REGRESSION`), even if an unrelated test was flaky.
  5. **Head failure**: `HH == ASSERTION_FAIL` for a candidate, passing baseline test, or any test in `DEPENDENCY` -> `CONTRADICTED` (`HEAD_ASSERTION_FAILED`).
  6. **Uncertainty / Integrity flags**: any incomplete cell, flake, or integrity flag -> `INCONCLUSIVE`.
  7. **Suite completeness**: empty `BB`/`HH`/`HB` -> `NO_EVIDENCE` (`EMPTY_SUITE`); pre-existing baseline failures, `BB != HB`, or missing base tests in `HH` -> `INCONCLUSIVE` (`BASELINE_OR_HEAD_INCOMPLETE`).
  8. **Candidate checks** (`strict=True` or `BUGFIX`/`FEATURE`/`TEST_ONLY`): missing candidate -> `NO_EVIDENCE` (`NO_CANDIDATE_TEST`); `HH` vs `BH` identity mismatch -> `INCONCLUSIVE` (`CANDIDATE_IDENTITY_MISMATCH`). For `strict=True` or `BUGFIX`: all `BH == PASS` -> `CONTRADICTED` (`NO_DISTINGUISHING_TEST`); non-`PASS`/`ASSERTION_FAIL` or missing `ASSERTION_FAIL` in `BH` -> `INCONCLUSIVE` (`WEAK_BASE_OUTCOME`).
  9. **Feature coverage** (`FEATURE` and `not strict`): unanimous `HH` coverage with `hit / total >= 0.6` (`min_diff_coverage`), else `NO_EVIDENCE` (`INSUFFICIENT_DIFF_COVERAGE`) or `INCONCLUSIVE`.
  10. **Dependency**: `INCONCLUSIVE` (`DEPENDENCY_PROVENANCE`) for dependency review.
  11. Otherwise -> `VERIFIED` (`POLICY_SATISFIED`).

#### G. Benchmark, Statistics, Annotations & GitHub Integration
- `proofgate bench collect` ([`metadata.py`](../src/proofgate/metadata.py)): Queries GitHub REST `/repos/{owner}/{repo}/pulls` over `http.client.HTTPSConnection` (8 MiB/page cap, 1–100 pages).
- `proofgate bench sample` ([`bench.py`](../src/proofgate/bench.py)): Stratified sampling per `(repository, stratum)` with seed `20261215`.
- `proofgate bench replay`: Resumable SQLite replay bound to manifest + `worker.json` + `src/proofgate/*.py` SHA-256 digest.
- `proofgate bench analyze` ([`bench.py`](../src/proofgate/bench.py), [`statistics.py`](../src/proofgate/statistics.py)): Exports `outcomes.csv` and `summary.json` (IPW acceptance proxies, 95% Wilson intervals, exact McNemar p-values, 2000-draw repo-cluster bootstrap CIs, coverage threshold sensitivity, repeat-prefix sensitivity).
- `proofgate bench annotation-template` / `score-annotations` ([`annotations.py`](../src/proofgate/annotations.py)): Blinded review sheets, Cohen's kappa, confusion matrix, per-class F1, and macro-F1.
- GitHub Actions ([`.github/workflows/proofgate-report.yml`](../.github/workflows/proofgate-report.yml), [`action.yml`](../action.yml)): Triggers on `pull_request` (avoiding `pull_request_target`), checks out `base.sha` with `persist-credentials: false`, verifies `refs/pull/$PR_NUMBER/head == HEAD`, and posts the advisory Markdown report to `$GITHUB_STEP_SUMMARY`.

---

## 3. Current Project Status & Baseline Checks

### Summary State
ProofGate is at an **MVP-complete controller prototype** (commit `c0ea9de`). Controller commands (`validate`, `schema`, `classify`, `verify`, `report`, `bench`) work locally on Windows without a VM. Live KVM execution, GitHub integration, and the historical benchmark study remain unverified/unrun.

### Checks Observed on Windows (2026-12-16)

| Command | Result |
| --- | --- |
| `uv lock --check --offline` | Exit 0 (`Resolved 19 packages`) |
| `uv run --no-sync ruff check .` | Exit 0 (`All checks passed!`) |
| `uv run --no-sync ruff format --check .` | Exit 0 (`30 files already formatted`) |
| `uv run --no-sync pytest -q` | Exit 0 (`64 passed, 3 skipped` — live VM tests in `tests/test_live_replay.py` skipped) |
| `uv run --no-sync proofgate validate examples/observation.json` | Exit 0 (`Valid observation (completed, 1 tests)`) |
| `uv run --no-sync proofgate doctor` | Exit 3 (`linux`, `unprivileged_user`, `qemu_x86_64`, `kvm` all `false`) |
| `uv run --no-sync mypy src/proofgate` | Exit 2 (`mypy` binary missing in offline cache for Python 3.12 Windows) |

---

## 4. Observed Code Gaps & Implementation Findings

1. **Hardcoded `QemuBackend` in orchestrator ([`verification.py`](../src/proofgate/verification.py))**: `verify()` calls `QemuBackend.load(bundle)` directly instead of accepting an injected `SandboxBackend`, forcing tests ([`tests/test_jest.py`](../tests/test_jest.py)) to monkeypatch `QemuBackend.execute`.
2. **Markdown mojibake ([`verification.py`](../src/proofgate/verification.py))**: `markdown()` emits `"Report-only Â· untrusted execution evidence"` (UTF-8/CP1252 double-encoded `·`).
3. **Failure-status & exit-code mismatches**:
   - `Outcome.status` defines `IMPORT_ERROR`, `COLLECTION_ERROR`, and `BUILD_ERROR`, but none of the three guest runners emit them.
   - Pytest collection/import errors exit with code `2`, which `observe()` rejects (`raw.exit_code not in (0, 1, 5)`) as `infrastructure_failure`.
   - `worker/pytest_runner.py` omits `"adapter": "pytest"` in `/work/outcomes.json` (relying on the default in `Results`).
   - `worker/go_runner.py` raises `ValueError("package build failed")` on `build-fail` (causing `emulator_failed`) and maps test failures to `RUNTIME_ERROR`, so Go bugfixes evaluate to `INCONCLUSIVE` ([`tests/test_live_replay.py`](../tests/test_live_replay.py)).
4. **Repo-name regex mismatch**: `metadata.collect` ([`metadata.py`](../src/proofgate/metadata.py)) permits dots `.` in `owner/repo`, while `bench.Candidate` ([`bench.py`](../src/proofgate/bench.py), [`schemas/benchmark-v1.json`](../schemas/benchmark-v1.json)) rejects dots.
5. **Repo hygiene / leftover scaffolding**: `tests/fixtures/worker` is an empty directory left over from the superseded Docker design; `ProofGate-Codex-Development-Specification.md` duplicates `PROJECT_SPEC.md`; and release governance files (`LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`) are not yet present.

---

## 5. Step-by-Step Guide to Complete the Project on Dual-Boot Linux

### Why Switching to Dual-Boot Linux Helps (and Safety Rules)
- Bare-metal x86-64 Linux provides `sys.platform == "linux"`, `/usr/bin/qemu-system-x86_64`, and hardware `/dev/kvm` required by `proofgate doctor` and live VM runs, plus clean `uv sync --locked --python 3.12` resolution including `mypy`.
- **Safety rules**: Never test untrusted public PR code under your personal developer account or package your home directory into the initramfs. Use a dedicated unprivileged account (in the `kvm` group), synthetic fixtures first, and offline guest images.

### Step 1 — Baseline Linux Verification
1. Install Python 3.12+, `uv`, `git`, and `qemu-system-x86_64` (with seccomp and `exit-with-parent`), and verify `/dev/kvm` permissions for a non-root user.
2. Run all four checks + `doctor`:
   ```bash
   uv sync --locked --python 3.12
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy src/proofgate
   uv run pytest -q
   uv run proofgate doctor
   ```

### Step 2 — Build a Guest Bundle & Run Live VM Acceptance Tests (P2–P3 Gate)
1. Prepare reviewed, credential-free artifacts per [`docs/sandbox.md`](sandbox.md):
   - **Kernel (`bzImage`)**: x86-64 KVM-bootable kernel with serial console (`ttyS0`), initramfs, procfs, sysfs, devtmpfs, tmpfs, and `CONFIG_FW_CFG_SYSFS` built in.
   - **Base initramfs (`base.cpio.gz`)**: `/bin/busybox`, `/dev/console`, `/usr/bin/python3`, `pytest`, `coverage.py`, plus target offline dependencies (and optionally Node + Jest or Go toolchain + offline module cache).
2. Assemble the bundle:
   ```bash
   python3 worker/build_bundle.py --kernel /trusted/bzImage --base-initramfs /trusted/base.cpio.gz --out /trusted/proofgate-worker
   ```
3. Run the live VM acceptance tests:
   ```bash
   PROOFGATE_TEST_VM_BUNDLE=/trusted/proofgate-worker uv run --locked pytest -q tests/test_live_replay.py
   ```
   (Optionally set `PROOFGATE_TEST_JEST_VM_BUNDLE` / `PROOFGATE_TEST_GO_VM_BUNDLE` for JS/Go.)
4. Audit the security matrix in `PROJECT_SPEC.md` Section 11.3: verify offline network denial, timeout cleanup, output truncation, and absence of host secrets.

### Step 3 — Fix Known Code & Adapter Gaps
- Fix the `Â·` mojibake in `verification.py:markdown()`.
- Align `pytest_runner.py` (emit `"adapter": "pytest"`, map collection/import failures cleanly) and `observe()` handling of exit code 2.
- Decide Go adapter parity scope (assertion attribution / coverage vs. keeping Go advisory-only).
- Align `metadata.collect` and `bench.Candidate` repo-name validation if benchmarking dotted repository names.
- Optionally inject `SandboxBackend` into `verify()` and remove empty `tests/fixtures/worker`.

### Step 4 — Validate GitHub Actions Integration (P5 Gate)
- Run `.github/workflows/ci.yml` on GitHub Actions.
- Test `.github/workflows/proofgate-report.yml` on a disposable repo (remembering standard hosted runners lack `--worker` and exit 3 on code PRs unless backed by an approved isolated KVM worker; never check out or run PR code in a privileged workflow).

### Step 5 — Execute the Historical Benchmark & Annotation Study (P6–P7 Gate)
1. Screen and clone target repositories (keeping chronological development and held-out splits separate per [`docs/annotation-codebook.md`](annotation-codebook.md)), packaging each repo's offline dependencies into its guest `base.cpio.gz`.
2. Run:
   - `proofgate bench collect`
   - `proofgate bench sample`
   - `proofgate bench replay --worker /trusted/proofgate-worker --resume` (start with 40–60 pilot PRs)
   - `proofgate bench analyze`
3. Run `proofgate bench annotation-template` and `proofgate bench score-annotations` with independent raters to measure classifier macro-F1 and Cohen's kappa.

### Step 6 — Release Readiness (P8 Gate)
- Run `pip-audit` against `uv.lock`, check GitHub workflow security, and test a clean wheel/sdist install in a fresh Python 3.12 virtualenv.
- Add `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, and `CHANGELOG.md` before tagging `v0.1.0` or publishing packages (keeping `mode: report` default).

---

### Pre-Flight Checklist Before Switching to Linux
- Confirm your dual-boot Linux setup runs on **x86-64** with CPU virtualization enabled in BIOS so `/dev/kvm` is available.
- Decide whether you are targeting a **Python-only `v0.1.0` release** first or also executing the **multi-language / historical PR benchmark study**.
- Prepare or source the minimal reviewed Linux kernel (`bzImage`) and offline base initramfs (`base.cpio.gz`) containing target-repo dependencies, since QEMU runs without network access (`-nic none`).
