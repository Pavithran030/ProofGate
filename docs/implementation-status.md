# Implementation status

## 2027-01-02 full source review

Read the controller, worker, workflows, schemas and tests, and reproduced each defect below before changing it. Phase: P8 maintenance, report-only.

| Area | Change |
| --- | --- |
| `classifier.py`, `config.py` | Dependency file variants no longer qualify as documentation. Globs that cannot match are rejected. |
| `git.py` | Workerless reports list changes and names that replay does not support. Materialization rules are unchanged. |
| `replay.py`, `policy.py` | Plain methods added to existing test classes are supported. Further Jest and Go fixture changes are flagged. Backend failure reasons take priority over review flags. |
| `worker/pytest_runner.py` | Unmet `pytest.raises` and `pytest.fail` expectations count as assertion failures. Existing bundles need a rebuild. |
| `cli.py`, `bench.py`, `metadata.py` | UTF-8 redirected output, early output directory check, upfront bundle validation, separate `CONFIGURATION_INVALID` exclusion, duplicate removal across metadata pages. |

Regression cases are in `tests/test_hardening.py`. Windows results: Ruff lint and format, mypy, `uv lock --check`, worker syntax and the wheel/sdist build exited 0; pytest reported 175 passed and 5 skipped (four opt-in VM tests, one POSIX-only), run as three parallel groups covering all 12 files.

The owner then asked for remaining adoption gaps to be closed. Features may now verify when candidates hit an import error on the base (spec section 14.2, case C). Python declaration lines no longer count toward candidate coverage, which changes the section 9.1 denominator. Nested `tests/` and `test/` directories and root-level `test_*.py` files are replayed. Criss-cross histories are reported without replay. The pytest runner was exercised on the controller with a synthetic new-module feature, outside a VM. Guest evidence remains forgeable by the tests it observes. Blockers: no live QEMU/KVM replay or hosted PR was run for this change. Next step: rebuild the bundle and run the opt-in replay on an approved worker, then check a hosted fork PR.

## Consumer workflow updates from upstream main

The report workflow and example now resolve the public upstream main branch once per run, display its SHA, and check out the controller at that SHA. Existing fixed-SHA workflows need one replacement. README and release-prep tests cover the setup. The resolver reached GitHub and recorded 334a81743a14b77a5e6c22ecf7375d1aaf24c09f. Ruff lint/format, mypy and pytest exited 0 (128 passed, 5 skipped, one cache warning). A hosted consumer PR remains the integration gate.

## 2027-01-01 advisory workflow maintenance

Reviewed the 24 findings in the audit of 334a817. The owner subsequently selected automatic upstream main tracking for consumer installs.

| Findings | Disposition |
| --- | --- |
| WF-1, WF-2 | Workerless action reads the diff without snapshotting entire trees. Common bracketed and Unicode names are accepted as metadata. Failures to establish a comparison return a diagnostic JSON and Markdown when output files are writable. Unsafe materialization and ambiguous histories remain blocked. |
| WF-3, WF-4, WF-5 | Bounded acquisition deadline and retries on unsuccessful base or fallback fetch, matched SHA formats, bounded batch blob reads. Full history is retained for accurate merge bases. Large downloads and live SHA-256 hosting remain unverified. |
| WF-6 | Current strict report-mode config remains authoritative. Section 10 of the spec describes a proposed schema. |
| WF-7, WF-8 | Templates handle title edits, token scope follows acquisition mode, temporary environments are cleaned on ordinary exits, pinned archives identify their SHA, build backends are pinned. Registry staging contains only distributions. CI includes lock validation and a synthetic action smoke test on push. Hosted CI and scanner/SBOM qualification remain open. |
| SEC-1, SEC-5 | Guest evidence remains untrusted. Independent observation and VM/process hardening require separate worker implementation and approved isolation testing. |
| SEC-2, SEC-3 | Compare existing pytest module structure, flag helper/import changes, use segment-aware protected globs and recognize nested dependency files. |
| SEC-4, SEC-6 | Controller evidence, bundle profiles and campaign models reject duplicate fields. CLI report, validate and config paths check file type. Guest-side parsers and filesystem races remain open. |
| BUG-1, BUG-2, BUG-3 | Handle strict and non-strict XPASS, inherited optional tests and stable runtime regressions. BH assertion evidence is still required for bugfix verification. |
| BUG-4, BUG-5 | More conservative Markdown forms and CRLF supported. Source and test diffs can gather evidence with ordinary titles while classification remains manual. |
| BUG-6 | Jest passes generated config by file. Broader pytest discovery, coverage attribution, Go and TypeScript adapter parity remain open. |
| BUG-7, BUG-8 | Collection diagnostics account for repeat completeness and stability. Operational flags receive higher priority. Standalone clone restrictions and early execution cutoff remain. Worktree/bare support remains open. |
| BUG-9, BUG-10 | Annotation keys normalize repository case and require positive PR numbers. Metadata rate limiting, campaign provenance, exports, configurable policy and further reporting refinements remain open. |

Changed files include the action and workflows, pyproject and lock, controller acquisition, classification, verification, policy and replay, CLI and campaign parsing, pytest/Jest adapters, regression tests and documentation. Windows checks exited 0 for Ruff lint and format, mypy, pytest (128 passed, 5 skipped, one cache-permission warning), lock check, workflow YAML and shell syntax, worker Python syntax, wheel/sdist build and clean Python 3.12 wheel installation with CLI validation. Next gates are a hosted fork PR and approved disposable Linux/KVM replay.


## P5 self-contained consumer action, 28 December 2026

An external PR workflow reported successful uv installation followed by `No pyproject.toml found`. The self-repository workflow had been reused in a consuming repository, so its `uv sync` targeted that repository and its local `./` action path. The new consumer template (`examples/github-workflow.yml`) invokes the external action pinned to a reviewed full SHA. The composite action (`action.yml`) creates its own runner environment, installs pinned uv, and syncs the locked ProofGate project using its action directory. The consumer needs no checkout or Python package metadata. The self-repository workflow retains the trusted base checkout and explicit inputs for compatibility with earlier base revisions.

`src/proofgate/github_action.py` adds automatic GitHub.com `pull_request` acquisition into a fresh temporary object store. It validates metadata, fetches immutable target/head objects with bounded Git commands, supports a pull-ref fallback for fork commits, checks the fetched SHAs, and keeps the read-only job token only in the Git acquisition environment. It removes the temporary clone and uses the existing verifier and renderer. The manual local-clone inputs remain supported. The action emits local JSON/Markdown, verdict and verification code. Expected missing-worker evidence produces an `INCONCLUSIVE` advisory summary with code 3 and a successful action step; genuine setup, input, acquisition and configured-worker failures retain their failure status and diagnostic summary. No target code is executed outside the existing sandbox. The README documents the consumer template, pinning and troubleshooting.

| Check | Result |
| --- | --- |
| `uv run ruff check .` | Exit 0 |
| `uv run ruff format --check .` | Exit 0, 34 files formatted |
| `uv run mypy src/proofgate` | Exit 0, 18 source files checked |
| `uv run pytest -q` | Exit 0, 119 passed, 5 skipped |
| Workflow YAML parse and Bash `-n` | Exit 0 |
| Fresh environment outside the ProofGate checkout, synthetic consumer without `pyproject.toml` | Offline attempt exit 1, missing locked `pydantic-core` wheel; approved package-index retry exit 0, installed seven runtime packages and rendered the advisory review from the isolated controller |

Regression cases in `tests/test_github_action.py` and `tests/test_release_prep.py` cover non-Python-repository setup, local clones, missing worker, invalid profile, unavailable worker or revision, malformed event inputs, fork fallback, stale SHA rejection, acquisition timeout and safe action inputs. The fetch calls were mocked or used test-owned local Git fixtures; no live GitHub PR, external repository checkout, VM or publication occurred. Next gate: publish the reviewed action commit after owner approval, pin its full SHA in the external template and verify a disposable same-repository and fork PR on GitHub. Security-sensitive required checks remain outside the advisory scope.

## P8 beta release version correction, 27 December 2026

The user reported that the GitHub release job for `v0.2.1-beta` failed its tag/package parity assertion. That tag points to `4d826a3`, whose package version is `0.1.0`. The corrected local candidate uses PEP 440 version `0.2.1b1`, matching the new proposed tag `v0.2.1-beta.1`. Updated `pyproject.toml`, `uv.lock`, `src/proofgate/verification.py`, `schemas/result-v1.json`, `tests/test_release_prep.py`, `README.md`, `CHANGELOG.md` and `docs/releasing.md`. Existing report versions remain accepted. A regression test checks the package, lockfile and report version against one another. Existing Git tags were preserved and no new tag, push or publication occurred.

| Check (offline Windows environment) | Result |
| --- | --- |
| `uv lock --check --offline` | Exit 0, 19 packages resolved |
| Tag parity check from `.github/workflows/release.yml` with `TAG_NAME=v0.2.1-beta.1` | Exit 0, verified `0.2.1-beta.1 == 0.2.1b1` |
| `uv run ruff check .` | Exit 0 |
| `uv run ruff format --check .` | Exit 0, 32 files formatted |
| `uv run mypy src/proofgate` | Exit 0, 17 source files checked |
| `uv run pytest -q` | Exit 0, 105 passed, 5 skipped |
| `uv build --offline --out-dir dist` | Exit 0, `proofgate-0.2.1b1` wheel and sdist built |
| Installed distribution/version, bundled wheel schema and worker resource check | Exit 0 |
| Installed CLI validation of `examples/observation.json` | Exit 0 |

Next step: review the corrected candidate, qualify it in hosted CI and the approved isolated worker/fork environments, then create the new tag on the approved revision. Keep registry publishing disabled. The tag assertion fix does not complete the independent isolation, updated worker, hosted integration or historical pilot gates.

## P4/P5 advisory PR review presentation, 27 December 2026

The verifier and dry-run planner now accept optional GitHub repository and PR identity metadata. Historical replay attaches its existing manifest identity to each report. The version-1 result schema adds optional review context and planned cells, and existing reports still load without these fields. `proofgate report` renders a structured reviewer summary covering repository and PR links, policy decisions, revision/configuration provenance, classification and candidate selection, BB/HH/BH/HB completion and outcomes, individual non-pass test identities, coverage and maintainer follow-up. The existing composite action carries metadata through environment variables and writes a Markdown job summary and local review file. The workflow retains read-only repository permissions. `examples/pr-review.md` is generated from labeled synthetic fixture observations.

Files: `src/proofgate/verification.py`, `cli.py`, `bench.py`, `schemas/result-v1.json`, `action.yml`, `.github/workflows/proofgate-report.yml`, `tests/test_verification.py`, `tests/test_release_prep.py`, `README.md`, and `examples/pr-review.md`.

All four prescribed checks exited 0 with the existing offline uv cache. Ruff formatting reports 32 formatted files, mypy reports 17 checked source files, and pytest reports 104 passed and five skipped. Tests cover repository identity validation, Markdown escaping, complete and missing replay, policy findings, backward-compatible result parsing and action input handling. No live GitHub PR, VM or external publication occurred.

Automatic approval review rejected adding GitHub artifact upload because the JSON and Markdown may contain private repository and test evidence. The local files and existing advisory job summary are available through the controller and action. Artifact storage requires explicit authorization. The next operational gate remains a live disposable fork PR workflow and updated-worker acceptance on an approved Linux/KVM environment. Direct PR comment publication remains subject to the source specification's trusted-publisher requirements.

## Repository readiness and organization, 27 December 2026

Reviewed the current P7/P8 advisory beta scope against the source specification and release runbook. Local classification, dry-run planning, reporting and controlled Python replay are available. The example GitHub workflow has no configured VM and live fork validation is pending. Production enforcement, independent isolation review, updated-bundle acceptance and the historical campaign remain open.

Reorganized the README, relocated historical guides, research plans and the social draft under `docs/`, removed the SHA-256-identical duplicate specification, and updated the source distribution exclusions in `pyproject.toml`. The source specification and research references remain intact. Removed generated build outputs and disposable tool caches. The development environment and offline dependency cache are retained for local development.

| Check (Windows, offline uv cache) | Result |
| --- | --- |
| `uv run ruff check .` | Exit 0 |
| `uv run ruff format --check .` | Exit 0, 32 files formatted |
| `uv run mypy src/proofgate` | Exit 0, 17 source files checked |
| `uv run pytest -q` | Exit 0, 98 passed, 5 skipped |
| `uv lock --check --offline` | Exit 0, 19 packages resolved |
| `uv build --offline --out-dir dist` | Exit 0, wheel and source distribution built; bundled worker/schema resources and research/archive exclusions verified |
| `uv run --no-sync proofgate validate examples/observation.json` | Exit 0, one synthetic observation validated |
| `uv run --no-sync proofgate doctor` | Exit 3, Linux/QEMU/KVM prerequisites unavailable |

Initial uv checks exited 2 because the sandbox denied access to a cache marker. The successful checks used approved cache access. The skips include four opt-in live VM fixtures and one POSIX-only test. No new live VM, hosted GitHub or historical replay was performed. Next gate: validate the current Python bundle and security boundaries on an approved disposable worker, then exercise a disposable GitHub fork PR.

## P7 language coverage development, 26 December 2026

The classifier identifies common languages by file extension. Replay plans and JSON reports carry the Git change inventory, and Markdown lists up to twenty changed files. The experimental `jest-ts` profile connects TypeScript and TSX test selection to the existing four-way Jest replay, guest dispatch and structured matcher outcomes. Configuration and report schemas include the new profile. Older reports can omit the inventory. The fixed Babel configuration performs transpilation inside the worker. Type checking and TypeScript source-line coverage remain outside this profile.

Changes span the classifier, config, replay planner, verification reports, schemas, guest supervisor and Jest runner. The README and worker guide document setup and supported scope. Synthetic Git and adapter tests cover TypeScript planning, missing infrastructure, TSX result normalization and mixed-language review. All four prescribed checks exited 0 on Windows. Pytest reported 98 passed and five skipped, including the new opt-in TypeScript VM fixture. No TypeScript guest run was performed. The next gate is a rebuilt, reviewed offline bundle and live fixture execution on an approved Linux/KVM worker. Additional languages currently receive file inventory and manual review.

## Release guidance, 24 December 2026

The release preparation branch reached main in PR #1 at `34aea51`. The new [release runbook](releasing.md), linked from CONTRIBUTING.md, recommends a GitHub-only advisory beta. The current PyPI name identifies an unrelated project. The next release PR should address GitHub prerelease labeling and finalize the changelog. Hosted CI evidence, the updated worker validation, independent isolation review and fork PR validation remain open.

Local offline lock validation, Ruff lint, Ruff format, mypy and pytest each exited 0 on Windows. Pytest reported 96 passed and four skipped. No publication was performed.

## Production-readiness review, 23 December 2026

The review compared the code against `PROJECT_SPEC.md` and fixed three defects on `release/v0.1.0-prep`, each with a regression test that failed before the fix:

- `policy.py`: for `DEPENDENCY` changes, a head assertion failure now contradicts only when the test was not already failing on the merge base (`tests/test_verification.py::test_dependency_inherited_failure_is_not_a_contradiction`).
- `classifier.py`: conventional title prefixes accept an optional scope. Breaking-change `!` titles remain manual because breaking-change semantics are unresolved (`tests/test_classify.py`, five new cases).
- `action.yml`: optional absolute `worker` input passed through the environment (`tests/test_release_prep.py::test_action_passes_untrusted_inputs_only_through_environment`).

The four prescribed uv commands each exited 0. Pytest reported 96 passed and four skipped (three live VM fixtures and one POSIX-only test). No live VM, GitHub or historical run occurred.

Assessment: the controller is suitable for advisory, report-only review by a maintainer on a trusted Linux/KVM worker. It is not a merge gate. Guest evidence remains forgeable by contributor tests (`trust_level: untrusted`). Open gates are unchanged: rebuilt-bundle live validation on a disposable KVM worker, independent isolation review, hosted CI and fork PR runs, the historical pilot, and owner approval to push, tag and publish. Without a `worker` input, the bundled `proofgate-report.yml` workflow exits 3 for any source change requiring execution.

## Release preparation follow-up on Windows, 23 December 2026

On `release/v0.1.0-prep`, the three guest empty-candidate fixtures now run on Windows. The tests substitute Linux-only ownership operations and compare paths portably. The guest imports its resource-limit module when dropping privileges. Full pytest runs with an absent supported tests directory return an empty collection, while explicitly selected tests still use normal pytest discovery. The guest supervisor checks the result file descriptor for a regular, single-link file owned by the runner UID and enforces its byte limit. File metadata establishes who could write the record. Contributor tests can still supply arbitrary content. Changes cover `worker/guest.py`, `worker/pytest_runner.py`, the release and collection tests, the Windows CI job and worker documentation.

Ruff lint, Ruff format, mypy and pytest each exited 0 using the four prescribed uv commands. Pytest reported 89 passed and four skipped (three live VM fixtures and the POSIX file-metadata test). Cache access required approval. Reinstalling the locked pytest package repaired the local Windows launcher. A wheel and source distribution built successfully, and the wheel-installed CLI validated the example observation in a fresh Python 3.12.13 environment (exit 0).

The local worker diagnostic reported Windows with no QEMU or KVM, and WSL was unavailable. The earlier Linux proof of concept used an older worker bundle. The next gate requires a rebuilt bundle on an approved disposable Linux/KVM worker, independent isolation validation and a disposable GitHub fork PR run. Hosted CI, the historical pilot and resistance to fabricated guest evidence remain open. The current release scope is advisory Python review.

## v0.1.0 Phase A release preparation (local branch `release/v0.1.0-prep`)

Prepared Python/`pytest`-only beta release metadata, packaging, governance docs, CI/release workflows, and surgical bug fixes on local branch `release/v0.1.0-prep` without pushing, tagging, installing QEMU, or publishing. The `jest` and `go` adapters are explicitly labeled **experimental**.

Files added or updated:
- Governance: `LICENSE` (canonical Apache-2.0 copied from `/usr/share/common-licenses/Apache-2.0`), `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `README.md`.
- Packaging and version: `pyproject.toml` (version `0.1.0`, PEP 621/639 metadata without deprecated `License ::` classifier, wheel `force-include` for `proofgate/worker` and `proofgate/schemas`, sdist exclusions for `/final_plan`, `/docs/linkedin-post.md`, `/ProofGate-Codex-Development-Specification.md`), `uv.lock`, `src/proofgate/verification.py` (`tool_version` accepts `0.1.0.dev0`, `0.1.0a1`, `0.1.0`), `schemas/result-v1.json`.
- Fixes: `action.yml` guards `proofgate report` on a non-empty output file to preserve early `verify` exit codes; `src/proofgate/bench.py` and `schemas/benchmark-v1.json` align `Candidate.repository` with `metadata.collect` (allowing dots while rejecting `.` and `..` segments); `worker/guest.py` includes `"adapter"` in empty `candidate_only` replies, uses `WORK / "go-tmp"`, and enforces `st_nlink == 1` on `/work/outcomes.json`; `worker/pytest_runner.py` explicitly emits `"adapter": "pytest"`, guards `call.excinfo`, and falls back to `coverage: null` on `CoverageException`; `worker/init` cleanly powers off if `guest.py` fails.
- Automation and tests: `.github/workflows/ci.yml` (Python 3.12/3.13 matrix, worker syntax, wheel bundle check), `.github/workflows/release.yml` (tag/version parity, dynamic artifact names, automatic prerelease flag, opt-in TestPyPI/PyPI Trusted Publishing gated on `ENABLE_PYPI_PUBLISH == 'true'`), `tests/test_release_prep.py`.

| Check (Kali Linux x86-64, Python 3.14.8, `uv 0.13.15`) | Outcome |
| --- | --- |
| `uv lock --check --offline` | Exit 0, 19 packages |
| `uv run --no-sync ruff check .` | Exit 0 |
| `uv run --no-sync ruff format --check .` | Exit 0, 32 files formatted |
| `uv run --no-sync mypy src/proofgate` | Exit 0, 17 source files clean |
| `uv run --no-sync pytest -q` | Exit 0, 88 passed, 3 live VM tests skipped |
| `py_compile worker/*.py` and `sh -n worker/init` | Exit 0 (`node` and `go` not installed) |
| `uv build --offline` | Exit 0, wheel bundles `proofgate/worker/*`, `proofgate/schemas/*`, and `licenses/LICENSE`; sdist excludes internal drafts |
| `uv run --no-sync proofgate doctor` | Exit 3 (`linux: true`, `unprivileged_user: true`, `kvm: true`, `qemu_x86_64: false`) |
| `uv pip install --offline` in fresh venv | Exit 1 (`pydantic` metadata unavailable offline) |

### Live QEMU/KVM PoC validation (2026-12-22, same Kali Linux host after QEMU 11.1.4 install)

Installed `qemu-system-x86` (`11.1.4`, Debian `1:11.1.4+ds-1`). Confirmed `proofgate doctor` exited `0` (`linux`, `unprivileged_user`, `qemu_x86_64`, `kvm` all `true`) and QEMU supports both `-sandbox on,...` and `-run-with exit-with-parent=on`.

Host Kali kernels (`6.18.12`, `6.19.11`, `7.1.5`) compile `CONFIG_FW_CFG_SYSFS=m` as a module. Added a minimal 3-line pre-execution fallback in `worker/init` that loads `/lib/modules/qemu_fw_cfg.ko` if `/sys/firmware/qemu_fw_cfg` is absent (documented in `docs/sandbox.md`). Assembled a credential-free scratch bundle (`80.1 MiB` uncompressed `base.cpio` from local `busybox`, `python3.14`, system `pytest`, Kali-signed `qemu_fw_cfg.ko`, plus `coverage==7.18.0`; no `/home` or credentials) with host kernel `/boot/vmlinuz-7.1.5+kali-amd64` (`kernel_sha256: 83de73a4...`, `initramfs_sha256: 6a195ebb...`).

| Live check | Exit | Wall time | Runs | Result |
| --- | --- | --- | --- | --- |
| `tests/test_live_replay.py -k pytest` | 0 | 16.53s | 12 | `1 passed` (all `BH` runs `ASSERTION_FAIL`, `VERIFIED`) |
| `good_fix` | 0 | 16.60s | 12 | `VERIFIED / POLICY_SATISFIED` (both policies) |
| `weak_fix` | 0 | 18.15s | 12 | `CONTRADICTED / NO_DISTINGUISHING_TEST` (both policies) |
| `hidden_regression` (deleted `test_orig.py`) | 0 | 16.51s | 12 | `CONTRADICTED / ORIGINAL_TEST_REGRESSION` (`TEST_FILE_REMOVED`) |
| `feat_import_error` | 0 | 16.71s | 12 | `INCONCLUSIVE / CANDIDATE_COLLECTION_FAILED_ON_BASE` |
| `feat_cov_100` (3/4 executable lines = 75%) | 0 | 16.54s | 12 | Class-aware `VERIFIED / POLICY_SATISFIED`; strict `INCONCLUSIVE / WEAK_BASE_OUTCOME` |
| `feat_cov_50` (2/9 executable lines = 22.2%) | 0 | 16.73s | 12 | Class-aware `NO_EVIDENCE / INSUFFICIENT_DIFF_COVERAGE`; strict `INCONCLUSIVE / WEAK_BASE_OUTCOME` |
| `docs_only` | 0 | 0.19s | 0 | `EXEMPT / DOCS_ONLY` |
| `protected_config_tamper` | 0 | 0.18s | 0 | `INCONCLUSIVE / MANUAL_CLASSIFICATION` (`PROTECTED_PATH`) |
| `sec_isolation_and_flood` (`uid/gid 65532`, `NoNewPrivs=1`, no dummy host secret, no `/etc/shadow`, offline socket denied, `5 MiB` stdout flood) | 0 | 16.24s | 12 | All isolation assertions passed inside both `BH` and `HH` guests |
| `sec_timeout_kill` (`timeout_seconds: 5`, `sleep(60)`) | 3 | 6.72s | 2 | `INCONCLUSIVE / execution_deadline`; `pgrep qemu-system-x86_64` empty |
| `sec_tampered_bundle` (1-byte flip in `initramfs`) | 3 | 0.27s | 1 | `INCONCLUSIVE / invalid_artifact_or_result` before QEMU launch |
| `zero_tests_collected` (no `tests/` directory) | 3 | 1.34s | 1 | **Finding:** `INCONCLUSIVE / INVALID_TEST_RESULTS` (`pytest` exits `4` when `tests/` is absent) |

Remaining open gates before unrestricted production use: dedicated unprivileged worker account (current PoC ran as local user `redhat` on synthetic fixtures only), custom minimal kernel with `CONFIG_NET` disabled (recommended hardening), hardlink/fork-bomb/OOM live tests, `jest`/`go` live VM parity, online Python `3.12`/`3.13` CI run, disposable GitHub fork PR test, historical PR pilot, PyPI name verification, and explicit owner approval to push/tag/publish.

Decisions: Apache-2.0 license, Python-only `v0.1.0` beta scope, wheel bundling for `worker/` and `schemas/`, GitHub Releases active now with TestPyPI/PyPI Trusted Publishing opt-in, no push/tag/QEMU install yet.

Remaining gates before production use: live QEMU/KVM bundle assembly and acceptance tests, adversarial security matrix (`PROJECT_SPEC.md` §11.3), clean online Python 3.12/3.13 CI runs, disposable GitHub fork PR workflow test, historical PR pilot, PyPI package name verification, and explicit owner approval to push/tag/publish.

Next step: owner reviews `release/v0.1.0-prep`, commits and runs CI on GitHub, then executes Phase B (live disposable Linux/KVM validation) before cutting `v0.1.0rc1` / `v0.1.0`.

## Evidence Integrity Engine development gate

The two final plans put the Python/pytest evidence path and live isolation validation first. This change implements their pytest collection taxonomy using the existing observation schema. The guest recorder in `worker/pytest_runner.py` emits module-level import and collection outcomes and omits coverage for interrupted collection. The controller in `verification.py` accepts pytest exit 2 only with a nonempty, collection-only result and no coverage. Older bundles that emit no structured diagnosis still report an operational error. Rebuild the bundle to pick up the new runner. The pure policy in `policy.py` treats a candidate that cannot collect on the merge base as inconclusive and preserves precedence for independently observed stable contradictions. `models.py` shares the collection status set, and `tests/test_pytest_collection.py` covers the runner hook with test-owned fixtures, both policies and malformed result records.

| Check | Outcome |
| --- | --- |
| `uv run ruff check .` | Exit 0 |
| `uv run ruff format --check .` | Exit 0, 31 files formatted |
| `uv run mypy src/proofgate` | Exit 0, 17 source files checked |
| `uv run pytest -q` | Exit 1 before collection, Windows uv launcher could not canonicalize the script path |
| `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` | Exit 0, 74 passed and three live VM tests skipped |

The prescribed checks initially hit a sandbox cache access error. The recorded Ruff and mypy passes used the existing project cache with offline uv and approved access.

The earliest open release gate is live VM isolation and evidence integrity. This Windows checkout has no approved disposable Linux/KVM worker. Guest output remains advisory, and the runner shares an interpreter with contributor code. The new taxonomy improves diagnostics without authenticating those results. A disposable worker and reviewed boot artifacts are needed for real VM replay and isolation checks. An independently trusted evidence path and a live disposable GitHub fork test remain release gates. Current-target integration, authorized breaking-change semantics, replay compatibility measurement and the historical pilot remain open.

The final plans propose optimization, HTML reports, MCP, dashboards, hosting and distribution in later milestones. Those proposals follow the evidence gate. The existing MVP defaults to advisory reporting and excludes a dashboard and SaaS. The specification also defines a completed pass/pass bug-fix comparison as `CONTRADICTED` with `NO_DISTINGUISHING_TEST`; the development plan's weak-test example calls it `NO_EVIDENCE`. This change preserves the existing specification and distinguishes pass/pass from a missing candidate.

## Alpha release automation

P8 preview packaging uses Python version `0.1.0a1` in the package and lockfile. The report writer uses this version and the updated report model and schema accept earlier `0.1.0.dev0` reports. Pushing the tag `v0.1.0-alpha.1` triggers the GitHub release workflow. A read-only job checks the tagged source, builds distributions, installs the wheel in a clean environment and generates SHA-256 checksums. A separate job publishes the artifacts to a GitHub prerelease once those steps succeed.

Local lock validation, lint, formatting, package build and the installed wheel example check exited 0. Pytest exited 0 with 64 passes and three live VM skips. Local mypy and clean-environment installation each exited 1 during offline dependency resolution. The release workflow requires both checks on GitHub. The first hosted workflow run is pending the owner's tag push.

## Local planning and reporting update

The CLI and verification module now share replay preparation. `verify --dry-run` reads the trusted profile and immutable Git revisions, then emits a versioned plan without opening a worker bundle. Markdown reports show all three revisions, both policy decisions and reviewer actions, integrity flags, candidate paths, and a run table. The README includes the planning command. The verification fixtures cover documentation-only plans, source-change plans, and a missing worker bundle.

After reinstalling the local package, Ruff lint and formatting each exited 0 using the installed environment. Pytest exited 0 with 64 passes and three live VM skips. The wheel and source distribution build exited 0. The prescribed mypy command exited 1 during offline dependency sync, before type checking. Worker integration remains deferred at the owner's request.

## Current Docker-free build

The Python report-only controller is usable locally. Live workload isolation and production readiness remain unverified. The owner requested that infrastructure-dependent testing be skipped. No Docker runtime, Dockerfile or Docker-dependent test remains in the active implementation. The original specification and the historical phase log below retain the earlier design.

| Area | Implemented | Remaining evidence or scope |
| --- | --- | --- |
| P0-P1 | Locked package, strict schemas, immutable Git inventory, trusted YAML profile, classification and CLI | Standard dev dependency sync on this disconnected machine lacks the Python 3.12 Windows mypy wheel |
| P2 | Diskless QEMU/KVM executor, pinned guest boot artifacts, bounded output/timeout handling, bundle builder and doctor | Real VM boot, isolation audit and cleanup after worker failure |
| P3-P4 | Python snapshot overlays, pytest normalization, three-repeat matrix, candidate-line coverage, integrity flags, independent strict/class-aware evaluation, JSON and Markdown | Live transitions and coverage instrumentation in the guest; dependency-environment changes require review |
| P5 | Read-only public-PR advisory workflow and composite action using the trusted base checkout | Live GitHub and fork integration; privileged publication and enforcement are disabled |
| P6 | Public metadata collector, seeded stratified sampling, persisted manifest, resumable local-clone replay, paired verdict export and uncertainty bounds | Historical sample selection, live API validation and the 40-60 PR pilot; zero historical attempts |
| P7 | Python, CommonJS/Jest and single-module Go adapter implementations, candidate-suite coverage and adapter-aware reports | Live adapter parity, Go coverage, held-out campaign, annotation and competitor comparisons |
| P8 | Usage guide, reproducible worker assembly procedure, wheel and source distribution | Independent security review and validated release; no tagging or publication |

The installed CLI exercised real synthetic Git objects for report generation, Markdown rendering and benchmark resume/analysis. QEMU lifecycle tests use a test-owned substitute for the emulator. The pipe-cap test uses a fixed trusted local helper. None of these supply real guest isolation evidence.

| Check | Result |
| --- | --- |
| uv lock --check (offline) | Exit 0, 19 packages |
| uv run --no-sync ruff check . and ruff format --check . | Exit 0 each |
| uv run --no-sync pytest -q | Exit 0, 64 passed and 3 opt-in live VM tests skipped |
| Cached mypy targeting the installed Python 3.12 interpreter | Exit 0, 17 source files |
| Prescribed uv run commands with automatic dev sync | Exit 1 each during dependency synchronization |
| Installed proofgate doctor | Exit 3 on this Windows host |
| Wheel and sdist build; offline wheel installation smoke test on clean Python 3.12 | Exit 0, sample observation validated |

No source commit, external push, package publication, cloud spend or privileged infrastructure change occurred. The next operational gate is the opt-in disposable-worker test documented in the worker guide. The owner deferred it. The unrun historical study cannot support efficacy or performance claims.

## Benchmark and policy verification update

The installed analysis command now exports repository and class breakdowns, inverse-probability-weighted acceptance estimates, unweighted Wilson intervals, paired exact McNemar tests, repository bootstrap intervals, execution-time summaries, feature coverage threshold sensitivity and repeat-prefix sensitivity. Counts of pending and excluded PRs remain separate. The annotation commands generate blinded stratified sheets, measure agreement, and compare the classifier with adjudicated intent. See [the codebook](annotation-codebook.md) for denominators, limits and commands.

Policy evaluation now distinguishes pre-existing baseline failures from new contradictions and retains stable regression evidence when a different test is flaky. Tests cover inherited failures, unrelated flakes, threshold changes, sampling, annotation and paired analysis. All local verification above used synthetic evidence. No historical PR or human annotation result is represented as measured.

## Jest adapter gate

Controller fixtures exercised all twelve planned observations for a synthetic JavaScript bug fix using scripted guest replies. Tests cover matcher failures, runtime failures, coverage denominators, edits to existing tests and focused-test markers. The JavaScript reporter passed Node syntax checking. The two VM acceptance fixtures remain unrun. The worker builder includes both guest adapters in the initramfs overlay.

## Go adapter gate

The trusted profile, classifier, planner, guest supervisor, result schema and bundle builder now support single-module Go. Local fixtures checked selection from Git objects, missing infrastructure, subtest identities and package failure handling. The Linux Go toolchain and disposable guest were unavailable; neither compilation nor live test replay is verified. Generic failures do not establish an assertion transition.

## Historical phase log


P0 scaffold implemented in part. The acceptance gate remains open. The initial repository contained the specification and AGENTS.md. PROJECT_SPEC.md is a copy of the supplied specification.

| Deliverable | Files |
| --- | --- |
| Package and CLI | pyproject.toml, src/proofgate |
| Run contract and synthetic input | schemas/observation-v1.json, examples/observation.json |
| Checks | tests/test_contract.py, .github/workflows/ci.yml |
| Usage and design | README.md, docs/architecture-decision.md |
| Post draft | docs/linkedin-post.md |

## Verification

| Command | Exit | Observation |
| --- | --- | --- |
| uv lock | 2 | Registry connection denied |
| uv lock --offline | 1 | Available metadata insufficient for dependency resolution |
| uv run ruff check . | 2 | Dependency resolution failed before lint |
| uv run ruff format --check . | 2 | Dependency resolution failed before format check |
| uv run mypy src/proofgate | 2 | Dependency resolution failed before type checking |
| uv run pytest -q | 2 | Dependency resolution failed before tests |

Supplemental checks used the cached Ruff binary and Python 3.11 with locally available packages. Ruff lint and format checks returned 0. Eight pytest cases passed (exit 0). CLI help and validation of the documented example returned 0. The separate cached mypy invocation exited 1 with an internal error. These checks leave installation and validation on the supported Python version outstanding.

The push/manual CI workflow requires a resolved lockfile. It has not run. Next gate work is to resolve the lockfile with the package index available, exercise a fresh install and pass all four checks on Python 3.12+. P1 through P8 remain pending. The benchmark has zero attempts. No commits, external publication or Docker execution were performed.

## Offline installation and verification update

The repository now includes uv.lock. uv resolved 18 packages using the cached package index and dependency declarations read from locally cached distributions. The temporary resolver metadata was removed from the lock manifest. Standard uv lock --check --offline accepted the resulting lock (exit 0).

ProofGate built and installed into a fresh Python 3.12.13 virtual environment. For this local installation, dependencies came from wheels repacked from extracted cache entries after checking each file against its wheel RECORD. This verifies the local package build and CLI entry point. A fresh registry-backed sync remains outstanding.

The validator now rejects duplicate JSON object keys at every depth. Tests also check that the installed CLI emits the published schema and accepts the documented example.

| Check | Exit | Observed outcome |
| --- | --- | --- |
| Installed proofgate --help | 0 | Both scaffold commands listed |
| Installed proofgate validate examples/observation.json | 0 | One completed synthetic observation |
| uv run --no-sync ruff check . | 0 | Passed |
| uv run --no-sync ruff format --check . | 0 | Four files formatted |
| uv run --no-sync pytest -q | 0 | Ten tests passed on Python 3.12.13 |
| mypy with Python 3.12 target and project interpreter | 0 | Three source files checked using the Python 3.11 build of the locked checker |
| uv run ruff check . | 1 | Offline dev dependency sync failed |
| uv run ruff format --check . | 1 | Offline dev dependency sync failed |
| uv run mypy src/proofgate | 1 | Offline dev dependency sync failed |
| uv run pytest -q | 1 | Offline dev dependency sync failed |

The cache lacks the Python 3.12 Windows wheel for mypy 2.4.1. The standard dev sync and CI workflow remain unverified. P1 through P8 and all historical replay work remain open.

## P1 Git inventory and classification

The installed classify command reads target and head commit objects from a standalone, operator-owned clone. It uses a temporary bare Git directory and compares the unique merge base with head. Reads have per-command output and time limits and a comparison deadline. It inventories both sides of renames, checks portable paths and case collisions, and rejects changed symlinks and submodules. It never checks out a target worktree.

The classification profile is read from the target revision. Missing configuration selects a report profile. Its initial YAML contract covers version, mode and additional protected globs. Future replay settings require schema work. Classification uses changed paths, file modes, conservative prose checks and an optional conventional title. Mixed changes expose a conflict indicator. Classification alone cannot produce a verification verdict.

Files added include src/proofgate/git.py, classifier.py, config.py, tests/test_classify.py and schemas/config-v1.json. The CLI, dependency declarations and lock, usage guide and LinkedIn draft were updated.

Verification on the installed Python 3.12.13 package:

| Check | Exit | Result |
| --- | --- | --- |
| uv lock --check (offline) | 0 | 19 packages resolved |
| uv run --no-sync ruff check . | 0 | Passed |
| uv run --no-sync ruff format --check . | 0 | Eight files formatted |
| uv run --no-sync pytest -q | 0 | 33 tests passed, including actual Git add/delete/rename, diverged history, protected configuration, mixed changes, missing commits, invalid paths, symlink and docs bypass fixtures |
| Cached mypy targeting the 3.12 environment | 0 | Six source files checked |
| Four prescribed uv run commands with default sync | 1 each | Offline sync still lacks the Windows Python 3.12 mypy wheel |

The next phase is the sandbox backend. Docker integration requires an explicitly approved disposable environment. Production replay, policy reports, GitHub integration, pilot, expansion and release remain outstanding. No target workload or Docker job ran. No workspace commits were created.

## P2 sandbox backend and diagnostic command

Implemented the typed backend interface and Linux Docker client in src/proofgate/sandbox, added doctor to the installed CLI, and documented the offline smoke test in docs/sandbox.md. Tests include scripted lifecycle cases, a real pipe-reader boundary test using a fixed test-owned program, and an opt-in Docker fixture under tests/fixtures/worker.

The backend supplies bounded stdin to the pinned image entrypoint, without host filesystem mounts. It shares an output budget across stdout and stderr and discards stderr. It checks daemon capabilities and image volumes before container creation, records timeout, checks exit state and OOM status, and confirms job-scoped removal. A supervisor may record the UUID before creation for recovery. An ambiguous ownership query prevents removal. Disposable worker provisioning and teardown remain operator responsibilities.

| Check | Exit | Outcome |
| --- | --- | --- |
| Installed doctor | 3 | Linux, executable and local socket prerequisites absent on this Windows controller. Daemon was never contacted |
| uv run --no-sync ruff check . | 0 | Passed |
| uv run --no-sync ruff format --check . | 0 | Fourteen files formatted |
| uv run --no-sync pytest -q | 0 | 54 passed, one isolated Docker integration test skipped |
| Cached mypy targeting the project Python 3.12 interpreter | 0 | Nine source files checked |
| Four prescribed uv run commands with default dependency sync | 1 each | Missing offline Windows Python 3.12 mypy distribution |

The P2 live exit gate remains open. No approved disposable Linux worker has been identified. Live fixture execution, resource isolation and timeout cleanup on a real Docker daemon remain unverified. The next gate action is the documented integration check on the approved worker. P3 through P8 remain outstanding. No sandbox infrastructure was enabled and no commits were created.

### P5 maintenance — copy-ready PR workflow

The repository workflow now calls the external action at the locally recorded origin/main SHA. README documents direct copying and tests/test_release_prep.py checks the external pin and read-only permissions. Ruff lint and format, mypy and pytest exited 0. The suite reported 119 passed and 5 skipped before the new regression test, which passed separately. A hosted consumer PR remains the next validation step.

### Production release qualification — controller at 7939ddcf4a32f322a3fff9364ce5564c8e360493

On Windows, lock check, Ruff lint and format, mypy and pytest exited 0 (120 passed, 5 skipped). The wheel and source archive built at the existing 0.2.1b1 version. Only this status file changed. Hosted consumer PR validation, candidate-specific Linux/KVM evidence and independent isolation review require separate qualification. Next step is the hosted consumer PR and hosted CI for the chosen release scope. Production publication remains pending.

### Release maintenance — Git-derived package version

Updated pyproject.toml, uv.lock, the release workflow, Report.tool_version, its schema and compatibility tests, and the release guide. Hatch VCS obtains the version from Git and report creation reads installed distribution metadata. Source trees without Git or sdist metadata use 0.0.0.dev0. Temporary local tags v1.0.1 and v1.1.0-beta.1 produced sdists and wheels with verified wheel versions 1.0.1 and 1.1.0b1. Lock checks, Ruff lint/format, mypy and pytest exited 0 (119 passed, 5 skipped, one pytest cache permission warning). Next step is to merge and qualify the corrected commit before pushing a fresh release tag. No hosted release was run.
