# ProofGate Package Audit & Report Workflow Failure Analysis

**Repository:** `E:/Projects/ProofGate`  
**Audited revision:** `334a817` (tag `v1.0.1`)  
**Scope:** Full read of all 18 modules under `src/proofgate/`, all 8 files under `worker/`, all 4 schemas under `schemas/`, all 11 test files under `tests/`, `action.yml`, all workflows under `.github/workflows/`, `examples/`, `pyproject.toml`, `uv.lock` metadata, and core docs/spec (`PROJECT_SPEC.md`, `README.md`, `SECURITY.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, `docs/implementation-status.md`, `docs/sandbox.md`, `docs/releasing.md`, `docs/annotation-codebook.md`, `docs/architecture-decision.md`, `docs/architecture-and-completion-guide.md`).

> **Scope note:** No repository files were modified. Live QEMU/KVM tests (`tests/test_live_replay.py`) and live GitHub Actions / PyPI runs were not executed (Windows host without Linux/QEMU/KVM).

---

## 1. Executive Summary

ProofGate has a solid, disciplined architectural foundation (strict Pydantic v2 models, pure policy evaluation, immutable Git object reads with `argv`-only subprocesses, diskless offline QEMU/KVM design, zero secrets in guest execution, and clean lint/type/unit checks). However, **using the package and its GitHub report workflow on real repositories will hit frequent failures, false `INCONCLUSIVE` verdicts, and trust/integrity blind spots**:

| Severity | Count | Headline Themes |
| --- | :---: | --- |
| **Critical** | 2 | Forgeable guest evidence (documented, architectural); `SNAPSHOT_UNAVAILABLE` hard-fails the advisory report workflow even with no worker configured |
| **High** | 11 | Whole-tree `safe_path()` aborts before reporting; `fetch_comparison` SHA-256 mismatch & 90s full-history fetch; 45s per-blob `cat-file` storm; `pytest` `xfail(strict=True)` `XPASS` crashes runs as `INVALID_TEST_RESULTS`; any pre-existing `SKIP`/`XFAIL` blocks `VERIFIED` repo-wide; module-level injection bypasses AST/subsequence test-edit detection; non-assertion regressions downgraded to `INCONCLUSIVE`; `DOCS` regex rejects normal Markdown & CRLF; plain PR titles skip replay entirely; `jest-ts` & `go` cannot verify `FEATURE`/`BUGFIX`; `.proofgate.yml` diverges from `PROJECT_SPEC.md` §10 |
| **Medium** | 14 | `action.yml` `hatch-vcs`/no-`.git` & unpinned build deps; `fnmatchcase` globstar (`**/`) bug & missing protected/dependency files; `flags[0]` & `BH` collection failure masking root causes; `coverage` import-time & fixture-context gaps; opaque guest failures & 512 KiB unchecked output cap; duplicate-key JSON inconsistency; `release.yml` `SHA256SUMS` upload & undeclared `packaging`; `bench.py` error swallowing & digest gaps; `metadata.py` unauthenticated 60 req/hr API; `git.py` rejects worktrees/bare repos; ignored pytest/jest configs; `process.py` pipe/diagnostic gaps; `worker/init` uncompressed `.ko` assumption |
| **Low** | 9 | Stale `proofgate-report.yml` pin & massive version/doc drift; `annotations.py` accepts PR `<= 0` & case mismatch; `markdown()` unreadable HTML-entity escaping; `--dry-run` ignores `--worker`; `action.yml` `verify` missing `set -eu` & `$bootstrap` cleanup; `PG_TITLE` whitespace override; `PG_GITHUB_TOKEN` passed when `repo` is manual; `github_action.py` unhandled `KeyError` without GH env vars; `pull_request` trigger misses title edits |

---

## 2. Baseline Verification Results

Commands executed on Windows (Python 3.12 via `.venv`), read-only:

| Command | Exit | Observed Result |
| --- | :---: | --- |
| `uv run --no-sync ruff check .` | `0` | All checks passed |
| `uv run --no-sync ruff format --check .` | `0` | 34 files already formatted |
| `uv run --no-sync mypy src/proofgate` | `0` | Success: no issues found in 18 source files |
| `uv run --no-sync pytest -q` | `0` | 119 passed, 5 skipped (4 opt-in live VM tests + 1 POSIX-only test), 1 `PytestCacheWarning` (permission denied on `.pytest_cache`) |
| `uv lock --check --offline` | `0` | Resolved 19 packages in 43ms |
| `uv run --no-sync python -m py_compile worker/*.py` | `0` | All 5 worker Python files compiled |
| `sh.exe -n worker/init` (Git Bash) | `0` | Valid POSIX shell syntax |
| `bash -n` on both `action.yml` `run:` scripts | `0` | Valid Bash syntax (`setup` and `verify`) |
| `uv run --no-sync proofgate doctor` | `3` | `linux: false`, `unprivileged_user: false`, `qemu_x86_64: false`, `kvm: false` |

ProofGate's own repository tree currently passes its internal limits (`68` files, `0.61 MiB` total in `HEAD`, largest file `uv.lock` at `129,148` bytes, all `100644 blob`, zero `safe_path()` rejections). That explains why self-testing didn't surface the real-world tree/path/size failures below.

---

## 3. What Causes the Report Workflow to Fail

This section traces [proofgate-report.yml](file:///E:/Projects/ProofGate/.github/workflows/proofgate-report.yml), [examples/github-workflow.yml](file:///E:/Projects/ProofGate/examples/github-workflow.yml), [action.yml](file:///E:/Projects/ProofGate/action.yml), [github_action.py](file:///E:/Projects/ProofGate/src/proofgate/github_action.py), [verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py), [git.py](file:///E:/Projects/ProofGate/src/proofgate/git.py), and [replay.py](file:///E:/Projects/ProofGate/src/proofgate/replay.py).

### WF-1 [Critical]: `SNAPSHOT_UNAVAILABLE` hard-fails the advisory workflow (exit 3) even with no worker

- **Where:** [github_action.py](file:///E:/Projects/ProofGate/src/proofgate/github_action.py#L217-L229), [verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L222), [verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L253), [verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L267), [replay.py](file:///E:/Projects/ProofGate/src/proofgate/replay.py#L31-L38)
- **Mechanism:** `github_action.py` returns exit `0` for advisory runs only when:
  ```python
  advisory_only = worker is None and "WORKER_UNAVAILABLE" in report.integrity_flags
  ```
  When `prepare()` classifies a PR as executable (e.g., `BUGFIX`, `FEATURE`, `REFACTOR`, `DEPENDENCY`, `TEST_ONLY`), it calls `snapshot()` on the **entire** `merge_base` and `head` trees. If `snapshot()` raises `InventoryError`, `requests` remains `{}`, `flags` receives `("SNAPSHOT_UNAVAILABLE",)`, and `operational` becomes `True`. Then in `verify()`, `if requests and backend is None:` is **false**, so `"WORKER_UNAVAILABLE"` is never added, `advisory_only` is `False`, and the workflow exits **`3` (red X)** even though no worker was ever configured.
- **Real-world triggers (even if the PR changes a single line of Python):**
  - Repository has `>= 4096` tracked files (`len(files) >= 4096`)
  - Total tracked tree exceeds `16 MiB` (`total > 16 << 20`)
  - **Any** single tracked file exceeds `2 MiB` (`int(size) > 2 << 20`) — e.g., fixture DB, image, bundled asset, huge lockfile
  - **Any** symlink (`120000`), git submodule (`160000`), or Git LFS pointer anywhere in `base` or `head` — even unmodified ones
  - `ObjectReader`'s 45s deadline expires during blob reading (see WF-5)
- **Reproduced via probe:** Unmodified symlink, unmodified submodule, and unmodified `> 2 MiB` file each produced `integrity_flags=('SNAPSHOT_UNAVAILABLE',)`, `"WORKER_UNAVAILABLE" in flags == False`, and `operational_error=True`.

### WF-2 [High]: `safe_path()` validates every path in the entire repository and aborts before producing any report

- **Where:** [git.py](file:///E:/Projects/ProofGate/src/proofgate/git.py#L17), [git.py](file:///E:/Projects/ProofGate/src/proofgate/git.py#L34-L50), [git.py](file:///E:/Projects/ProofGate/src/proofgate/git.py#L99-L135), [github_action.py](file:///E:/Projects/ProofGate/src/proofgate/github_action.py#L186-L190)
- **Mechanism:** `reader.inventory()` runs `safe_path()` over `git ls-tree -r -t --name-only -z` for both `merge_base` and `head` before classification or report creation. Any hit throws `InventoryError`, so `github_action.py` exits **`3` ("Comparison unavailable")** with **no JSON report, no review Markdown, and `verdict=INCONCLUSIVE`**.
- **Triggers:**
  - Any non-ASCII filename anywhere in the repo (Unicode, accents, emoji)
  - Any character outside `[a-zA-Z0-9_. -]`, including `(`, `)`, `[`, `]`, `@`, `+`, `&`, `=`, `,`, `'`, `!`, `~`, `$` — immediately breaks Next.js App Router `(group)/page.tsx` and `[id]/page.tsx`, scoped `@types`/`@org` dirs, C++ filenames (`foo+bar`), etc.
  - Trailing space or trailing dot on any segment; path segment > 255 chars; total path > 1024 chars
  - Windows reserved basenames (`CON`, `AUX`, `NUL`, `PRN`, `COM0-9`, `LPT0-9` with any extension, e.g., `con.py`, `nul.txt`)
  - Case collisions (`Makefile` vs `makefile`, `README.md` vs `readme.md`)
  - `ls-tree` or `diff-tree` output exceeding `4 MiB` (`MAX_OUTPUT`)
  - Any changed symlink (`120000`), submodule (`160000`), or type-change (`T`) (`status[0] not in "ADMR"`)
  - Criss-cross merges (multiple merge bases from `merge-base --all`) or orphan/unrelated histories (0 merge bases)
- **Reproduced via probe:** Unmodified `[id].ts` raised `InventoryError: unsupported or unsafe repository path`; criss-cross merge raised `InventoryError: comparison needs a unique merge base`.

### WF-3 [High]: Unbounded full-history `git fetch` with 90s timeout, disabled redirects, and no retries

- **Where:** [github_action.py](file:///E:/Projects/ProofGate/src/proofgate/github_action.py#L63-L90)
- **Triggers:**
  - Fetches full commit history (no `--depth`, no `--filter=blob:none`) for `base` and `head` into a fresh empty repo with `timeout=90` per call. Medium/large repositories easily exceed 90s or runner disk.
  - For fork PRs, it unconditionally attempts `<head>:refs/proofgate/head` on the base repository first (wasting a network round trip before falling back to `refs/pull/{number}/head`).
  - `-c http.followRedirects=false` fails if a repository was transferred/renamed on GitHub.
  - Force-push/update race between event dispatch and fetch causes `rev-parse` SHA mismatch (exit `3` — safe fail-closed, but common on active PRs).
  - Zero retry/backoff on transient HTTP 429/5xx/TLS glitches.

### WF-4 [High]: SHA-256 GitHub repositories fail despite passing `review_inputs()`

- **Where:** [github_action.py](file:///E:/Projects/ProofGate/src/proofgate/github_action.py#L32), [github_action.py](file:///E:/Projects/ProofGate/src/proofgate/github_action.py#L78) vs `review_inputs()` (`OID.fullmatch` accepts 40- or 64-hex SHAs) and [git.py](file:///E:/Projects/ProofGate/src/proofgate/git.py#L16)
- **Mechanism:** `review_inputs()` accepted 64-char SHA-256 `PG_EVENT_BASE`/`PG_EVENT_HEAD` in our probe, after which `fetch_comparison()` hard-rejects non-40-hex SHAs with exit `2` (`"GitHub comparison requires full 40-character commit IDs."`) and hardcodes `--object-format=sha1`.

### WF-5 [High]: 45-second `ObjectReader` deadline + one `git cat-file` subprocess per blob

- **Where:** [git.py](file:///E:/Projects/ProofGate/src/proofgate/git.py#L59), [git.py](file:///E:/Projects/ProofGate/src/proofgate/git.py#L61-L86), [replay.py](file:///E:/Projects/ProofGate/src/proofgate/replay.py#L34)
- **Mechanism:** `snapshot()` executes one `git cat-file blob` subprocess per unique file (up to 4,095 in `base` plus changed files in `head`) against a single 45s cumulative deadline (`15s` per call) instead of streaming via `git cat-file --batch`. Repositories with ~1,000–4,095 small files can time out into `SNAPSHOT_UNAVAILABLE`, which then cascades into **WF-1** (workflow exit `3`).

### WF-6 [High]: `.proofgate.yml` following `PROJECT_SPEC.md` §10 fails the workflow with exit 2

- **Where:** [config.py](file:///E:/Projects/ProofGate/src/proofgate/config.py#L12-L22), [config.py](file:///E:/Projects/ProofGate/src/proofgate/config.py#L47-L69), [github_action.py](file:///E:/Projects/ProofGate/src/proofgate/github_action.py#L191-L195)
- **Mechanism:** `Profile` inherits `Record` (`extra="forbid"`) and accepts only `schema_version: 1`, `mode: "report"`, `adapter`, and `protected_paths`. Any repo using documented spec keys (`sandbox`, `tests`, `policy`, `comparison`), `mode: label` / `require`, YAML anchors/aliases, empty/null files, `protected_paths: null`, multi-document YAML (`---`), or `protected_paths` globs containing `[`, `]`, `!`, or spaces fails the workflow with exit `2`.
- **Reproduced via probe:** `b""`, `b"null"`, `b"[]"`, `protected_paths: null`, `protected_paths: 'abc'`, `protected_paths: ["!a"]`, and `protected_paths: ["a[0]"]` all raised validation errors.

### WF-7 [Medium]: `action.yml` packaging, environment, and runtime failure traps

- **No `.git` in external action tarball + `hatch-vcs`:** At `HEAD` (`334a817` / `v1.0.1`), [pyproject.toml](file:///E:/Projects/ProofGate/pyproject.toml#L1-L46) switched to `hatch-vcs` (`dynamic = ["version"]`, `fallback-version = "0.0.0.dev0"`). GitHub downloads external composite actions without `.git`, so every report loses its real version and degrades to `0.0.0.dev0` (and `[tool.uv] cache-keys = [{ git = { commit = true, tags = true } }]` should be tested on a live GitHub action tarball).
- **Unpinned build backend:** `hatch-vcs` / `setuptools-scm` are not locked in `uv.lock`; every `uv sync --no-editable` resolves them live from PyPI (reproducibility/supply-chain exposure and upstream breakage risk).
- **Network/index & Python requirements:** [action.yml](file:///E:/Projects/ProofGate/action.yml#L59-L62) runs `python3 -m venv`, `pip install uv==0.11.8` (no `--require-hashes`), and `uv sync --locked --no-dev --no-editable --python 3.12`. Fails on offline/air-gapped/proxied runners, minimal images lacking `python3-venv`/`ensurepip`, or runners without Python 3.12 if `python-build-standalone` downloads are blocked. (Offline sync failure was previously observed in [docs/implementation-status.md](file:///E:/Projects/ProofGate/docs/implementation-status.md#L17).)
- **Linux-only gate:** [action.yml](file:///E:/Projects/ProofGate/action.yml#L54) exits `3` immediately on `windows-latest` / `macos-latest`.
- **Event & server restriction:** [github_action.py](file:///E:/Projects/ProofGate/src/proofgate/github_action.py#L118) rejects non-`pull_request` events (`workflow_dispatch`, `push`, `merge_group`) and GitHub Enterprise Server (`GITHUB_SERVER_URL != "https://github.com"`) with exit `2`.
- **Configured `worker` failure fails the job:** When `inputs.worker` is set, any timeout, output limit, invalid/corrupt bundle, `XPASS(strict=True)`, or `pytest` exit `3`/`4` sets `advisory_only=False` and exits `3`. On standard GitHub-hosted `ubuntu-latest` runners, QEMU and `/dev/kvm` are generally unavailable anyway.
- **Template & pin traps:** [proofgate-report.yml](file:///E:/Projects/ProofGate/.github/workflows/proofgate-report.yml#L13) pins `2c218cd1ba891dd3d4c71ea587b4c50db113b27e` (behind `v1.0.0` and `v1.0.1`). [examples/github-workflow.yml](file:///E:/Projects/ProofGate/examples/github-workflow.yml#L16) contains literal `REVIEWED_FULL_COMMIT_SHA` which fails if copied without replacement.
- **Minor shell/env bugs in `action.yml` & `github_action.py`:**
  - `verify` step ([action.yml](file:///E:/Projects/ProofGate/action.yml#L80-L82)) has no `set -eu`; if `cd "$GITHUB_ACTION_PATH"` fails, Python is still invoked.
  - `$bootstrap` temp dir ([action.yml](file:///E:/Projects/ProofGate/action.yml#L58)) is never cleaned up (leaks disk on persistent runners).
  - `PG_GITHUB_TOKEN` ([action.yml](file:///E:/Projects/ProofGate/action.yml#L79)) is injected even when `inputs.repo` is supplied manually (unnecessary token exposure).
  - `title = env.get("PG_TITLE") or env.get("PG_EVENT_TITLE", "")` ([github_action.py](file:///E:/Projects/ProofGate/src/proofgate/github_action.py#L142)) allows whitespace-only `PG_TITLE` (`"   "`) to override the PR event title (reproduced via probe).
  - `github_action.py:177-179` raises unhandled `KeyError` if `GITHUB_STEP_SUMMARY`, `GITHUB_OUTPUT`, or `RUNNER_TEMP` is unset outside Actions.
  - `summary.open("a")` appends without guaranteeing a leading newline; `report`/`review` outputs remain empty on error paths.
  - Default `on: pull_request` trigger skips `edited` events, so changing a PR title from `"Handle empty input"` to `"fix: handle empty input"` leaves a stale `UNKNOWN` report.

### WF-8 [Medium]: Release workflow (`release.yml`) & CI (`ci.yml`) gaps

- **PyPI publish artifact bug:** [release.yml](file:///E:/Projects/ProofGate/.github/workflows/release.yml#L101-L128) downloads the `distributions` artifact (which contains `SHA256SUMS`) into `dist/` and runs `pypa/gh-action-pypi-publish` with default `dist/`, which fails/chokes on non-distribution files (also warned in [docs/releasing.md](file:///E:/Projects/ProofGate/docs/releasing.md#L34)). Also the `proofgate` name on PyPI belongs to an unrelated package.
- **Undeclared dependency:** [release.yml](file:///E:/Projects/ProofGate/.github/workflows/release.yml#L26) runs `from packaging.version import Version`, relying on `packaging` being pulled in transitively by `pytest` (not declared in `pyproject.toml`).
- **CI blind spots:** [ci.yml](file:///E:/Projects/ProofGate/.github/workflows/ci.yml) runs `pytest` only on Windows (no `ruff`/`mypy`), never exercises `action.yml` end-to-end, doesn't run `uv lock --check`, and runs none of the security scanners proposed in `PROJECT_SPEC.md` §4 (`Bandit`, `pip-audit`, `zizmor`, `CodeQL`, SBOM).

---

## 4. Security Loopholes & Trust-Boundary Gaps

### SEC-1 [Critical — Architectural, Documented]: Guest execution evidence is completely forgeable

- **Where:** [worker/guest.py](file:///E:/Projects/ProofGate/worker/guest.py#L17-L30), [worker/guest.py](file:///E:/Projects/ProofGate/worker/guest.py#L122-L133), [worker/pytest_runner.py](file:///E:/Projects/ProofGate/worker/pytest_runner.py#L98), [worker/jest_runner.py](file:///E:/Projects/ProofGate/worker/jest_runner.py#L157), [worker/go_runner.py](file:///E:/Projects/ProofGate/worker/go_runner.py#L105)
- **Impact:** Contributor tests execute as UID `65532` inside the same process and filesystem namespace as the runner, and `/work` is `mode=1777`. `guest.py`'s checks (`O_NOFOLLOW`, `S_ISREG`, `st_nlink == 1`, `st_uid == 65532`) only confirm UID `65532` wrote `/work/outcomes.json` — **which the untrusted test itself runs as**. A hostile test can:
  - Read `/work/coverage-plan.json` (world-readable) to discover exact candidate IDs and target changed lines.
  - Overwrite `/work/outcomes.json`, `/work/jest-candidate.json`, or `/work/go-events.jsonl` to forge `PASS`/`ASSERTION_FAIL`/coverage.
  - Monkeypatch `Recorder` or `sys.exit()` in-process in pytest/Jest.
- **Note:** Properly marked `trust_level: "untrusted"`, so this is a documented boundary rather than a silent regression — it remains the hard blocker against using ProofGate as a required merge check.

### SEC-2 [High]: Module-level & helper injection in existing pytest files bypasses candidate selection and `EXISTING_TEST_EDITED`

- **Where:** [replay.py](file:///E:/Projects/ProofGate/src/proofgate/replay.py#L96-L112), [replay.py](file:///E:/Projects/ProofGate/src/proofgate/replay.py#L169-L171)
- **Mechanism:**
  - `_test_definitions()` only AST-hashes top-level `FunctionDef`/`AsyncFunctionDef` starting with `test` and direct methods on `Test*` classes starting with `test`.
  - `EXISTING_TEST_EDITED` only checks whether every base line appears somewhere in order in the head file (`all(old in remaining for old in base_lines)`).
- **Reproduced via probe:**
  - Inserting module-level `VAL = 2` (or monkeypatching `calc.f = ...`, overriding `test_orig = lambda: None`, or adding an `autouse=True` fixture / side-effecting import) while keeping the original lines verbatim produced **zero candidates and zero integrity flags** (`() ()`).
  - Adding `class MyTests:` (name doesn't start with `Test`) produced **zero candidates and zero flags** (`() ()`).
  - Decorators, nested classes, and module-level `@pytest.mark.parametrize` changes aren't tracked.
- **Note:** Editing a helper function *in place* was caught as `EXISTING_TEST_EDITED` (since the old line disappeared).

### SEC-3 [Medium]: `fnmatchcase` globstar bug and incomplete protected/dependency path coverage

- **Where:** [classifier.py](file:///E:/Projects/ProofGate/src/proofgate/classifier.py#L64-L92)
- **Findings (verified via probe):**
  - `fnmatchcase("sub/a.py", "sub/**/*.py")` is **`False`** and `fnmatchcase("a.md", "**/*.md")` is **`False`** (no globstar zero-directory matching), so users writing `protected_paths: ["src/**/*.py"]` or `["**/*.pem"]` silently miss files directly inside the root directory.
  - Conversely, `fnmatchcase("docs/sub/a.md", "docs/*.md")` is **`True`** because `fnmatch` `*` matches `/`.
  - `uv.lock`, `requirements.txt`, and `poetry.lock` are NOT in `protected` (only in `dependency`), and nested/variant files (`sub/uv.lock`, `sub/requirements.txt`, `requirements-dev.txt`, `Pipfile.lock`, `setup.py`, `setup.cfg`, `MANIFEST.in`, `tox.ini`, `hatch.toml`, `Dockerfile`, `Makefile`) are not treated as dependency or protected files. `sub/uv.lock` was classified as `unknown` (probe #14b).
  - `sub/.github/workflows/...` is not matched (`path.startswith(".github/")`), whereas `sub/pyproject.toml` is matched (uses `name`). Case variants (`CONFTEST.PY`, `PyProject.toml`) bypass exact-case `name in {...}` checks.
  - When a `jest` PR contains `src/__tests__/a.js` (without `.test.`/`.spec.`), classification returns `UNKNOWN`, `plan()` is skipped, and `UNSUPPORTED_JEST_TEST_LAYOUT` is never even emitted (reproduced via probe).

### SEC-4 [Medium]: Duplicate JSON keys accepted across multiple trust boundaries

- **Where:** `verification.py:observe()`, `sandbox/qemu.py:load()`, `bench.py:128, 231, 263, 327`, `annotations.py`, `metadata.py`, and all `worker/*.py` JSON reads.
- **Inconsistency:** [cli.py](file:///E:/Projects/ProofGate/src/proofgate/cli.py) (`validate`, `report`) and [config.py](file:///E:/Projects/ProofGate/src/proofgate/config.py) reject duplicate keys, while `observe()` and `bench.py` use raw `model_validate_json()`.
- **Reproduced via probe:**
  - `observe()` accepted `{"adapter":"pytest","tests":[{"test_id":"tests/t.py::test_a","status":"ASSERTION_FAIL","status":"PASS"}]}` as `completed` with status `PASS`.
  - `ManifestRow.model_validate_json()` accepted `{"number":1,"number":2,...}` as `number=2`.

### SEC-5 [Medium]: Guest VM & host process isolation hardening gaps

- **No `RLIMIT_AS` or `RLIMIT_FSIZE`; potential rootfs tmpfs exhaustion:** [worker/guest.py](file:///E:/Projects/ProofGate/worker/guest.py#L45-L47) sets `RLIMIT_NPROC`, `RLIMIT_NOFILE`, and `RLIMIT_CORE`, not `RLIMIT_AS`/`RLIMIT_FSIZE`. If the operator's base initramfs has a world-writable `/tmp` or `/dev/shm`, a test ignoring `TMPDIR=/work` can fill the unbounded initramfs tmpfs until OOM.
- **Host CPU exposure:** [qemu.py](file:///E:/Projects/ProofGate/src/proofgate/sandbox/qemu.py) uses `-cpu host`, exposing full host CPU flags/microarchitecture fingerprint.
- **Pipe/child hang risk in `run_emulator`:** [process.py](file:///E:/Projects/ProofGate/src/proofgate/sandbox/process.py#L30-L56) calls `reader.join()` with no timeout before `proc.wait()`. QEMU uses `-run-with exit-with-parent=on`, so QEMU itself mitigates this, but any child inheriting stdout/stderr in another caller hangs `reader.join()` indefinitely.
- **Discarded diagnostics & hardcoded emulator path:** `process.py` discards all `stderr`; `worker/guest.py:122` discards runner `stdout`/`stderr` and drops `/usr/local/bin` from `PATH` (contrast `worker/init:3`); `worker/init:16` swallows `guest.py` crashes with `|| true`; `qemu.py:16` hardcodes `/usr/bin/qemu-system-x86_64` (no `x86_64`/ARM64/prefix flexibility).
- **`worker/build_bundle.py` provenance & hygiene gaps:** Doesn't validate input file types/sizes, appends raw uncompressed `newc` cpio directly after `--base-initramfs` (hardcoded inodes `1..6, 10..16` — works via kernel multi-cpio concatenation but risks inode collisions on uncompressed bases), marks all files `0o100755` (even non-executable data/modules), and records zero ProofGate version or adapter-version metadata in `worker.json`.
- **`worker/init:10` compressed kernel module:** Loads only uncompressed `/lib/modules/qemu_fw_cfg.ko`; stock distros frequently ship `.ko.xz`/`.ko.zst`.
- **`worker/guest.py` file/dir collision:** If `request["files"]` contains both `"a"` and `"a/b"`, extraction crashes with `FileExistsError`/`NotADirectoryError` and powers off silently.
- **`worker/guest.py` missing `outcomes.json` on failure:** Calls `read_outcomes()` even when the runner exits abnormally (e.g., pytest exit 3/4, OOM, missing dep), converting every crash into an opaque `invalid_artifact_or_result`.

### SEC-6 [Low]: Unchecked `--config` / `report` / `validate` file types

- `cli.py` `report`, `validate`, and `verification.py:prepare` (`--config`) open user-supplied paths without verifying `is_file()` / rejecting FIFOs or devices, which could block reads.

---

## 5. Package Loopholes, Functional Bugs & Adapter Gaps

### BUG-1 [High]: `observe()` rejects valid `pytest` runs containing `@pytest.mark.xfail(strict=True)` `XPASS`

- **Where:** [verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L132-L146), [worker/pytest_runner.py](file:///E:/Projects/ProofGate/worker/pytest_runner.py#L50)
- **Mechanism:** When a `strict=True` xfail test passes, `pytest` exits `1` and `pytest_runner.py` records status `"XPASS"`. `observe()`'s `failure` set only contains `ASSERTION_FAIL`, `RUNTIME_ERROR`, `IMPORT_ERROR`, `COLLECTION_ERROR`, `BUILD_ERROR` — omitting `"XPASS"`. Thus `(raw.exit_code == 1) != failure` is `True != False`, rejecting the valid run as `infrastructure_failure` / `INVALID_TEST_RESULTS` (exit `3`).
- **Reproduced via probe:** `pytest xfail(strict=True) XPASS exit=1: infrastructure_failure ()`.

### BUG-2 [High]: Any pre-existing `SKIP`, `XFAIL`, or `XPASS` test prevents `VERIFIED` across the entire repo

- **Where:** [policy.py](file:///E:/Projects/ProofGate/src/proofgate/policy.py#L141)
- **Mechanism:** `any(s != "PASS" for table in (bb, hb, hh) for s in table.values())` returns `INCONCLUSIVE / BASELINE_OR_HEAD_INCOMPLETE`. Real-world repositories virtually always have platform-conditional `@pytest.mark.skipif`, `t.Skip()`, or `test.skip`/`test.todo` tests.
- **Reproduced via probe:** Adding one pre-existing `SKIP` test identically in `BB`, `HB`, and `HH` turned a passing `BUGFIX` into `INCONCLUSIVE / BASELINE_OR_HEAD_INCOMPLETE`.

### BUG-3 [High]: Non-assertion regressions & head failures are downgraded to `INCONCLUSIVE`

- **Where:** [policy.py](file:///E:/Projects/ProofGate/src/proofgate/policy.py#L89), [policy.py](file:///E:/Projects/ProofGate/src/proofgate/policy.py#L102)
- **Mechanism:** `HB` and `HH` checks only match `status == "ASSERTION_FAIL"`. Introducing a `ZeroDivisionError`, `TypeError`, `KeyError`, or `RuntimeError` (`RUNTIME_ERROR`) in an originally passing test returns `INCONCLUSIVE / BASELINE_OR_HEAD_INCOMPLETE` instead of `CONTRADICTED`.
- **Reproduced via probe:** `HB RUNTIME_ERROR regression: verdict='INCONCLUSIVE' reason='BASELINE_OR_HEAD_INCOMPLETE'`.

### BUG-4 [High]: `DOCS` exemption rejects normal Markdown, CRLF line endings, and non-`docs/` documentation files

- **Where:** [classifier.py](file:///E:/Projects/ProofGate/src/proofgate/classifier.py#L106-L115)
- **Mechanism:** The plain-prose regex `r"[#A-Za-z0-9 .,?'!-]*"` rejects links `[a](b)`, backticks `` ` ``, colons `:`, underscores `_`, slashes `/`, parens `()`, bold `**`, tables `|`, quotes `"`, non-ASCII characters, 4-space indentation, and `\r\n` (CRLF). It also only checks `docs/` and `README.md` (not `CHANGELOG.md`, `CONTRIBUTING.md`, `SECURITY.md`, `LICENSE`, `*.rst`).
- **Reproduced via probe:** Plain `docs/guide.md` (`\n`) → `DOCS` / `EXEMPT`; CRLF `docs/guide.md` (`\r\n`) → `UNKNOWN` / `INCONCLUSIVE`; Markdown link + backtick `docs/guide.md` → `UNKNOWN` / `INCONCLUSIVE`; plain `CHANGELOG.md` → `unknown`.

### BUG-5 [High]: Non-Conventional-Commit PR titles skip replay completely

- **Where:** [classifier.py](file:///E:/Projects/ProofGate/src/proofgate/classifier.py#L137-L143), [verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L194)
- **Mechanism:** Source + test PRs without `feat:`, `fix:`, or `refactor:` prefixes become `UNKNOWN`, causing `prepare()` to skip `snapshot()`, `plan()`, and all replay runs — zero evidence gathered, even when a worker is available.
- **Reproduced via probe:** `a.py` + new test in `tests/test_a.py` with title `"Handle empty input"` → `UNKNOWN`, `cells=()`.

### BUG-6 [High]: Adapter capability gaps prevent `VERIFIED` on `jest-ts` `FEATURE` and all `go` `BUGFIX`/`FEATURE` PRs

- **`pytest`:**
  - `test_file()` ([replay.py](file:///E:/Projects/ProofGate/src/proofgate/replay.py#L50-L60)) only recognizes `tests/**/test_*.py` and `tests/**/*_test.py`. Root `test_foo.py` and nested `src/pkg/tests/test_a.py` are misclassified as production `source` (reproduced via probes).
  - `tests/helper.py` alone is classified as `UNKNOWN` (reproduced via probe).
  - Test files `> 64 KiB` skip AST analysis and emit `TEST_IDENTITY_UNRESOLVED` ([replay.py](file:///E:/Projects/ProofGate/src/proofgate/replay.py#L97)).
  - Runs `pytest -c /dev/null --rootdir=.` with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` ([worker/pytest_runner.py](file:///E:/Projects/ProofGate/worker/pytest_runner.py#L62), [worker/guest.py](file:///E:/Projects/ProofGate/worker/guest.py#L125)), breaking repos needing `pytest-asyncio`, `pytest-django`, `pytest-mock`, `pythonpath`, `markers`, or `filterwarnings`.
  - Candidate coverage context ([worker/pytest_runner.py](file:///E:/Projects/ProofGate/worker/pytest_runner.py#L30-L33), [L88-L92](file:///E:/Projects/ProofGate/worker/pytest_runner.py#L88-L92)) is switched only inside `pytest_runtest_protocol`. Module-level lines executed at import/collection time (`def`, `class`, decorators, constants) execute under context `""` and are excluded from candidate coverage; session/module fixtures execute under whichever test runs first (possibly non-candidate).
- **`jest` / `jest-ts`:**
  - `jest-ts` disables coverage completely (`adapter != "jest-ts"` at [worker/jest_runner.py](file:///E:/Projects/ProofGate/worker/jest_runner.py#L119), [L146](file:///E:/Projects/ProofGate/worker/jest_runner.py#L146)), so **no `jest-ts` `FEATURE` PR can ever be `VERIFIED`** (`INCONCLUSIVE / COVERAGE_UNAVAILABLE`).
  - `jest` `diff_coverage()` returns `None` if any changed file is absent from `coverage-final.json` (e.g., empty or comment-only `.js` file).
  - `jest` sets `transform: {}` (breaks ESM/JSX) and `jest-ts` only transforms `^.+\.tsx?$` (misses `.js`, `.jsx`, `.mjs`, `.mts`, `.cts`); `testMatch` omits `.mts`/`.cts`/`.jsx`; `testEnvironment: "node"` breaks DOM/jsdom tests; repo `jest.config.*` is ignored; `node:assert` / `AssertionError` failures are mapped to `RUNTIME_ERROR` instead of `ASSERTION_FAIL`.
  - `--config json.dumps(config)` puts `collectCoverageFrom: list(changed)` on argv ([worker/jest_runner.py](file:///E:/Projects/ProofGate/worker/jest_runner.py#L131)) — large PRs risk Linux `MAX_ARG_STRLEN` (`Errno 7: Argument list too long`).
- **`go`:**
  - Always emits `RUNTIME_ERROR` on test failures ([worker/go_runner.py](file:///E:/Projects/ProofGate/worker/go_runner.py#L45)) and collects no coverage — so **neither `BUGFIX` nor `FEATURE` PRs can ever be `VERIFIED` in Go**.
  - `build-fail` raises `ValueError` ([worker/go_runner.py](file:///E:/Projects/ProofGate/worker/go_runner.py#L22)) with no `/work/outcomes.json`, producing opaque `invalid_artifact_or_result` even on `BH` where a new exported API causes an expected base compile failure.
  - `index[directory][test.partition("/")[0]]` ([worker/go_runner.py](file:///E:/Projects/ProofGate/worker/go_runner.py#L41)) risks `KeyError` on unexpected test names.
  - `index_tests.go` ignores Go build tags, so two files defining `TestFoo` for `//go:build linux` and `//go:build windows` fail indexing as ambiguous; `TestMain` is rejected entirely.
- **All adapters:**
  - `MAX_RESULT_BYTES = 512 * 1024` ([worker/guest.py](file:///E:/Projects/ProofGate/worker/guest.py#L14)) is never checked before writing `/work/outcomes.json` in `pytest_runner.py`, `jest_runner.py`, or `go_runner.py`, even though `Observation.tests` permits up to `10,000` tests (`models.py:57`). Large suites fail opaquely as `invalid_artifact_or_result`.
  - `Identifier` (`models.py:11-13`) rejects control chars (`\n`, `\t`, ANSI `\x1b`) and IDs `> 1024` chars; any pytest parametrized ID or Jest `it("a\nb")` containing those invalidates the entire run as `INVALID_TEST_RESULTS` (reproduced via probe).
  - No dependency-installation isolation or base-vs-head dependency delta tracking (`PROJECT_SPEC.md` §7.2).

### BUG-7 [Medium]: `flags[0]` and `BH` collection-failure precedence mask true root causes

- **Where:** [policy.py](file:///E:/Projects/ProofGate/src/proofgate/policy.py#L69), [policy.py](file:///E:/Projects/ProofGate/src/proofgate/policy.py#L115-L133), [verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L191-L222), [verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L267-L295)
- **Mechanism:**
  - `Decision.reason` is a single string (`flags[0]`), not a list of reason codes. When `PROTECTED_PATH` is present (always prepended first), it completely masks `WORKER_UNAVAILABLE`, `SNAPSHOT_UNAVAILABLE`, `TEST_FILE_REMOVED`, `INVALID_TEST_RESULTS`, `execution_deadline`, and `FLAKY_OUTCOME` (reproduced via probe: `pyproject.toml`-only edit with no worker reported `reason='PROTECTED_PATH'` even though `WORKER_UNAVAILABLE` was in `flags` and `operational_error=True`).
  - In `policy.py:69`, if one repeat of `BH` has `IMPORT_ERROR`/`COLLECTION_ERROR` and another repeat times out or is flaky/missing, `failed_collection_cells.append(cell); continue` skips the repeat-count/state check and reports only `CANDIDATE_COLLECTION_FAILED_ON_BASE` (reproduced via probe).
  - In `verify()` ([verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L290-L295)), the first non-completed run breaks out immediately, so a failure in `BB`/`HH` on repeat 0 prevents `HB` regression detection from ever running.
  - `HB` missing *all* tests returns `NO_EVIDENCE / EMPTY_SUITE`, while `HB` missing *one* test returns `INCONCLUSIVE / BASELINE_OR_HEAD_INCOMPLETE` (reproduced via probe).

### BUG-8 [Medium]: `git.py` rejects valid Git layouts

- **Where:** [git.py](file:///E:/Projects/ProofGate/src/proofgate/git.py#L160-L161)
- **Mechanism:** `open_objects()` requires `(repo / ".git" / "objects").is_dir()` with no `info/alternates`. It rejects Git worktrees (`.git` is a file), bare repositories (no `.git/` subdir), and clones using alternates/promisors.
- Also `diff-tree` uses `-l256` ([git.py](file:///E:/Projects/ProofGate/src/proofgate/git.py#L118)), silently disabling rename detection when more than 256 files are renamed/added/deleted (falls back to `D` + `A`).

### BUG-9 [Medium]: Benchmark, metadata, and annotation gaps

- **`bench.py` campaign digest omits non-`src/` files:** [bench.py](file:///E:/Projects/ProofGate/src/proofgate/bench.py#L147) hashes only `src/proofgate/**/*.py` (plus `worker/worker.json` if `--worker` is passed). Changes to `schemas/*.json` or un-rebuilt `worker/*` scripts (when `--worker` is omitted or stale) aren't tracked in the campaign digest.
- **`bench.py` swallows distinct failure types:** [bench.py](file:///E:/Projects/ProofGate/src/proofgate/bench.py#L196) maps every `(ValueError, OSError)` — including a corrupt `--worker` bundle, invalid `.proofgate.yml`, or disk full — to `"INPUT_OR_REVISION_UNAVAILABLE"`.
- **`metadata.py` unauthenticated API & missing cohort fields:** Sends no `Authorization` header (60 req/hr unauthenticated GitHub limit), has no retry/backoff or rate-limit handling, creates a fresh TLS connection per page, records `observed_target: item.base.sha` (retrieval-time base ref, not guaranteed event-time SHA), and omits `author_category`, `labels`, and `merge_commit_sha` required by `PROJECT_SPEC.md` §13.2/§13.6.
- **`annotations.py` validation mismatches:** Accepts PR numbers `<= 0` (`0` and `-5` reproduced via probe) and treats `repository` case-sensitively (whereas `bench.py` deduplicates using `repository.lower()`). `kappa()` returns `None` on single-class unanimous agreement (expected mathematically; callers must handle `null`).
- **Missing `bench` capabilities vs spec §4/§13.6:** No Parquet/DuckDB export, no plots, no `by_repository` instability warning in JSON, and `repeat_sensitivity` reuses full-run `integrity_flags` rather than prefix-scoped flags (mitigated partially by skipping `r.operational_error`).

### BUG-10 [Low]: CLI, reporting, and policy configurability gaps

- **`markdown()` HTML-entity escaping harms plain-text readability:** [verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L320-L327) converts `-`, `_`, `/`, `:` into `&#45;`, `&#95;`, `&#47;`, `&#58;` (e.g., `POLICY&#95;SATISFIED`, `tests&#47;test&#95;new.py` in [examples/pr-review.md](file:///E:/Projects/ProofGate/examples/pr-review.md)). Renders in GFM HTML, unreadable in terminals/raw Markdown.
- **`--dry-run` silently ignores `--worker`:** `proofgate verify --dry-run --worker /missing` exits `0` without checking or warning about the invalid bundle (even relied upon in [test_verification.py](file:///E:/Projects/ProofGate/tests/test_verification.py#L173)).
- **Hardcoded policy parameters:** `required_repeats: Literal[3] = 3` ([verification.py](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L172)), `deadline = monotonic() + 1800` ([L264](file:///E:/Projects/ProofGate/src/proofgate/verification.py#L264)), and `min_diff_coverage = 0.6` cannot be configured via `.proofgate.yml` or CLI.
- **Dependency PRs can never verify:** `policy.py:203` unconditionally returns `INCONCLUSIVE / DEPENDENCY_PROVENANCE` even when every test passes stably.
- **Other `PROJECT_SPEC.md` gaps not yet implemented:** CLI `--json` error mode, synthetic merge-ref testing (`merge_sha`), `author_category`, trusted publisher/comment/label mode (`mode: label`), cryptographic signing/evidence envelope, `Hypothesis` property tests, and historical pilot data (0 measured PRs).

---

## 6. Version, Pin, and Documentation Drift

| Location | Says | Actual State |
| --- | --- | --- |
| [proofgate-report.yml](file:///E:/Projects/ProofGate/.github/workflows/proofgate-report.yml#L13) | Pins `2c218cd1ba891dd3d4c71ea587b4c50db113b27e` | Pre-`v1.0.0` / pre-`v1.0.1` (`pyproject.toml` there is still static `0.2.1b1`) |
| [README.md](file:///E:/Projects/ProofGate/README.md#L11), [CHANGELOG.md](file:///E:/Projects/ProofGate/CHANGELOG.md#L5), [docs/releasing.md](file:///E:/Projects/ProofGate/docs/releasing.md#L9) | `0.2.1b1` / `v0.2.1-beta.1` candidate | Git tags `v1.0.0` (`0e50b27`) and `v1.0.1` (`334a817`, `HEAD`) already exist; `.venv` reports `1.0.1.dev0+g0e50b2722.d20261230` |
| [SECURITY.md](file:///E:/Projects/ProofGate/SECURITY.md#L9) | Supported version: `0.1.0` | Does not state support status for `0.2.x`, `1.0.0`, or `1.0.1` |
| [docs/implementation-status.md](file:///E:/Projects/ProofGate/docs/implementation-status.md) | Mixes `v1.0.1`, `0.2.1b1`, and historical Docker P2 notes | Needs clear current-vs-archive separation |
| [pyproject.toml](file:///E:/Projects/ProofGate/pyproject.toml#L38) / [uv.lock](file:///E:/Projects/ProofGate/uv.lock) | `dev = ["ruff", "mypy", "pytest"]` unbounded; `hatch-vcs` not in `uv.lock` | `action.yml` resolves `hatch-vcs` unpinned from PyPI on each run |

---

## 7. Prioritized Remediation Roadmap

1. **Immediate (fixes real-world report workflow failures):**
   - Treat `SNAPSHOT_UNAVAILABLE` as advisory exit `0` when `worker is None` (or explicitly distinguish advisory-mode degraded reports from configured-worker failures).
   - Change `safe_path()` and `snapshot()` scoping or degrade gracefully: emit a structured `INCONCLUSIVE` report (exit `0` advisory) instead of crashing before reporting on non-ASCII / `(group)` / `[id]` / symlink / `> 2 MiB` / `>= 4096`-file / criss-cross repos; switch `snapshot()` to `git cat-file --batch` to remove the 4,095-subprocess storm.
   - Align `fetch_comparison()` with SHA-256 repos (or explicitly reject them in `review_inputs()`), add shallow/partial fetch or higher timeout + transient retries, skip the wasted direct-head fetch for cross-repo forks, and reconsider `pull_request` `types: [opened, synchronize, reopened, edited]`.
   - Fix `action.yml` `hatch-vcs` behavior (pin a version/metadata file or pass version without relying on `.git`, or verify tarball behavior in live CI), add `set -eu` to `verify`, clean up `$bootstrap`, and only expose `PG_GITHUB_TOKEN` when `repo` is empty.
   - Fix `release.yml` so `SHA256SUMS` is excluded from `pypa/gh-action-pypi-publish`'s upload directory, and declare `packaging` or remove the import.
2. **Short-term (fixes correctness & false `INCONCLUSIVE` verdicts):**
   - Add `"XPASS"` to `observe()`'s exit-code-`1` failure set for strict xfails.
   - Stop blocking `VERIFIED` on identical pre-existing `SKIP`/`XFAIL` tests across `BB`/`HB`/`HH` (track separately as non-passing baseline count).
   - Return `CONTRADICTED` (not `INCONCLUSIVE`) on stable `RUNTIME_ERROR` regressions in `HB` and head failures in `HH`.
   - Return structured `reasons: tuple[str, ...]` (or prioritize operational/worker flags properly) so `PROTECTED_PATH` and `BH` collection failures don't hide `WORKER_UNAVAILABLE`, timeouts, or flakes.
   - Relax `DOCS` markdown validation (allow CRLF, standard Markdown links/inline code/tables while still rejecting executable blocks/directives/HTML/protected paths) and expand `test_file()`/`protected_paths` with real globstar (`**`) matching and `uv.lock`/nested dependency handling.
   - Harden `replay.py` test-edit detection to AST-diff the *entire* test module (imports, module assignments, helpers, classes, decorators), not just top-level `test*` function bodies.
   - Enforce duplicate-key rejection in `observe()`, `qemu.py:load()`, `bench.py`, and `worker/*.py`; add `is_file()` checks in `cli.py`.
3. **Medium-term (adapters, diagnostics & benchmark):**
   - Return bounded diagnostic stderr/reason codes from `worker/init`, `worker/guest.py`, and runners instead of discarding output; check `MAX_RESULT_BYTES` inside runners; sanitize/truncate oversized test IDs explicitly.
   - Track import-time & fixture coverage separately in `pytest_runner.py`, support optional trusted runner config overrides (`pytest` plugins/ini, `jest` transforms/env), pass Jest `--config` via file instead of argv, enable `jest-ts` source-mapped coverage, and classify Go `build-fail` and `node:assert` failures properly.
   - Add auth/rate-limit/retry and missing cohort fields (`author_category`, `labels`, `merge_commit_sha`) to `metadata.py`, fix `bench.py` exception classification and `annotations.py` validation, and support worktrees/bare repos in `open_objects()`.
4. **Long-term (trust boundary & docs):**
   - Separate untrusted test execution from the evidence collector/observer if required merge checks are ever pursued, and add signed evidence envelopes.
   - Reconcile `README.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/releasing.md`, `docs/implementation-status.md`, and `.github/workflows/proofgate-report.yml` with `v1.0.1` (`334a817`).
   - Add `action.yml` integration test, `uv lock --check`, `Bandit`/`pip-audit`/`zizmor`/CodeQL, and `Hypothesis` property tests to CI.
