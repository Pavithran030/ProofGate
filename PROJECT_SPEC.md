# ProofGate — Research, Architecture and Codex Implementation Specification

**Version:** 1.0 (proposed design)  
**Research snapshot:** 15 December 2026  
**Status:** Design specification; implementation and experimental results pending  
**Audience:** Developers, open-source maintainers, researchers, and Codex

## 1. Executive summary

ProofGate evaluates pull requests using reproducible, machine-checkable evidence rather than inferring whether a human or an AI authored them. The system classifies a proposed change, evaluates relevant tests in isolated base/head environments, checks for regressions and evidence-quality problems, and returns a policy-aware verdict with an explanation. A second deliverable, ProofGate Bench, quantifies the burden imposed by different policies on historically merged contributions.

The uploaded `proofgate-problem-and-project-plan.md` is the starting point. This specification retains its research-first direction, five verdicts, class-aware policies, CLI and GitHub integration, and replay benchmark. The additional design decisions below are recommendations, not claims that a product has been implemented or a benchmark run.

**Positioning:** ProofGate is an evidence gate, not a correctness oracle, plagiarism detector, AI detector, or substitute for code review. A verified change satisfies a stated test policy under a recorded environment; it is not proven universally correct.

## 2. Research and competitive landscape

| Source / system | Observed capabilities | Implication for ProofGate |
|---|---|---|
| gitbills [R1] | Contributor preflight, base/head regression test verification, policy checks and GitHub integration | Fail-to-pass alone is not novel. Compare evidence quality and policy burden. |
| proofcheck-ai [R2] | Changed-test replay, issue reproducer, claims, diff evidence, optional generated tests, separated trust zones | Closest competitor. Do not claim invention of evidence ladders, worktree replay or isolated reporting. |
| pr-witness [R3] | Original tests against changed code, regression and test-integrity analysis, signed evidence | Four-way cross-run is a useful integration of complementary checks, not necessarily novel. |
| SWE-bench [R4, R5] | Evaluation of issue resolution using fail-to-pass and pass-to-pass tests | Useful engineering reference; selected issue tasks are not representative of all merged PRs. |
| AIDev [R6] | Versioned corpus of agent-authored PRs | Secondary cohort for assessing policy outcomes by observed author category. |
| R4P [R7] | Reasoning-based software patch evaluation | Alternative verification signal; not execution evidence. |
| Test co-evolution [R8] | Empirical analysis of production/test changes across projects | Supports studying how tests accompany changes. |

### 2.1 Evidence from published studies

- Dipongkor et al. report that only 49.6% of 4,882 qualifying agent PRs changing code under test include test changes. Their analysis covers Java and Python; the statistic is not a human-PR rate or a proof-gate rejection rate [R9].
- Epoch AI's 2025 analysis identifies a strong bug-fix skew in SWE-bench Verified (87% in its categorization), so a test-filtered benchmark should not stand in for all PR classes [R10].
- The original plan's estimate of roughly 28% of qualified historical Python PRs containing corresponding tests is attributed to R4P. The accessible abstract did not establish the exact numerator, denominator and filtering criteria; do not quote this number as confirmed until the original full text is checked [R7].
- A separate MSR study investigates inclusion of test code in agent PRs [R11]. It is related, not evidence of ProofGate's effectiveness.
- GitHub's December 2, 2026 enforcement restricts `pull_request_target` by default in affected public repositories [R12]. Design without reliance on that event.

### 2.2 Research gap and defensible contribution

The targeted review establishes substantial overlap with existing products. It did not establish that no prior class-aware historical replay study exists. The proposed contribution is a reproducible comparison of strict versus class-aware evidence policies, with uncertainty, resource cost, class-specific outcomes and an explicit threat model. Before publication, conduct a systematic literature review in ACM DL, IEEE Xplore, Google Scholar and arXiv, recording search dates, queries, inclusion criteria and screening counts. Suggested terms: `pull request evidence verification`, `test co-evolution`, `fail-to-pass pull request`, `regression test transplantation`, `agentic PR testing`, `historical CI replay`, `merge gate false rejection`, `test tampering`.

**Go/no-go criterion:** if a competing benchmark already answers the same questions, reproduce it and extend it to new ecosystems or contribute the policy module upstream. Do not present a duplicate implementation as a new research method.

## 3. Requirements and scope

### 3.1 Users and workflows

- Maintainer: configures policy on the trusted branch; gets actionable evidence and manual review paths.
- Contributor: runs local preflight against a chosen base; receives test identifiers, reason codes and remediation.
- Researcher: samples historical PRs, replays pinned revisions and compares policies without changing collected evidence.
- Administrator: controls sandbox resources, trusted images, permissions, retention and cost ceilings.

### 3.2 MVP requirements

| ID | Requirement | Acceptance criterion |
|---|---|---|
| F01 | CLI and versioned configuration | `proofgate verify`, `classify`, `doctor`, `bench` work with documented arguments. |
| F02 | Immutable revision resolution | Record target SHA, head SHA, merge base SHA and chosen comparison basis. |
| F03 | Safe diff inventory | Added, modified, deleted, renamed files identified with path validation. |
| F04 | Classifier | Deterministic class, reasons, conflict flag and manual review state. |
| F05 | Evidence replay | Run four-way test/source combinations where supported. |
| F06 | Test outcomes | Distinguish pass, assertion fail, import/collection/build failure, skip, timeout and missing tests. |
| F07 | Repeated runs | Stable, inconsistent and infrastructure-error outcomes kept separate. |
| F08 | Policy evaluator | Pure function; strict and class-aware policies consume same evidence. |
| F09 | Coverage | Changed executable-line coverage with explicit unknown and N/A. |
| F10 | Security | No credentials in untrusted execution; bounded execution; no host fallback. |
| F11 | Reporting | Versioned JSON, human-readable Markdown and CLI exit codes. |
| F12 | GitHub CI | Report-only workflow and optional trusted publisher; no automatic PR closing. |
| F13 | Benchmark | Resumable replay, provenance, exclusions, statistics and export. |

Non-functional requirements: deterministic policy decisions for identical evidence; testability without Docker for pure functions; no silent fallback; bounded artifacts; reproducible dependencies; documented Linux-first execution. Windows development through WSL2 or Docker Desktop with explicit limitations. Median replay under five minutes is an aspirational target, not measured performance.

### 3.3 Out of MVP

Dashboard, SaaS multi-tenancy, billing, automatic merge/close, LLM-generated tests, arbitrary plugin installation, full semantic assertion analysis, formal verification, enterprise SSO, universal language support. Add only after benchmark and security review.

## 4. Technology stack and rationale

| Area | Recommended technology | Usage / priority |
|---|---|---|
| Language | Python 3.12+ | Core and benchmark; test 3.12/3.13 initially |
| CLI | Typer, Rich | Commands, accessible terminal output |
| Models | Pydantic v2 | Strict schemas and serialization |
| Config | PyYAML safe loader | YAML validated against models |
| Build | uv, Hatchling, pyproject.toml | Lockfile, build wheels and sdist |
| VCS | Git CLI | Immutable refs, worktrees, NUL-safe diffs |
| API | HTTPX | GitHub REST calls, retry/rate limits |
| Isolation | Docker Engine; gVisor or disposable VM | Local/prototype and hardened backend respectively |
| Python adapter | pytest, pytest-cov, coverage.py | First supported ecosystem |
| JS adapter | Jest or Vitest | Stage 2; structured reports; one runner first |
| Go adapter | go test -json | Stage 2 or 3 |
| Rust adapter | cargo test | Stage 3; adapter limitations documented |
| Coverage | coverage.py JSON, diff-cover (comparison) | Map changed executable lines to coverage |
| Syntax analysis | stdlib ast, optional Tree-sitter | Heuristics for changed tests, assertions and classes |
| Data | SQLite, Parquet, PyArrow | Local job state and immutable analysis exports |
| Query | DuckDB, pandas | Large dataset streaming/filtering and analysis |
| Statistics | SciPy, statsmodels, NumPy | Intervals and paired comparisons |
| Plots | Matplotlib | Research figures |
| Tests | pytest, Hypothesis | Unit, property, integration and adversarial fixture tests |
| Quality | Ruff, mypy | Lint, format, type checks |
| Security | Bandit, pip-audit, zizmor, CodeQL | Static/dependency/workflow scanning |
| Docs | MkDocs Material (optional) | Maintainer/user guides |
| CI | GitHub Actions | Package checks and report-only verification |
| Release | PyPI, GitHub Releases, Marketplace | Versioned distribution; trusted publishing where available |
| Agent | Codex with AGENTS.md | Phased implementation and test-driven development |
| Licence | Apache-2.0 proposed | Confirm owner preference and dependency compatibility |

Do not hard-code unverified latest version numbers. Resolve compatible versions, commit `uv.lock`, pin container images by digest and Actions by full commit SHA. Review project/package name availability and trademarks before release. No FastAPI, PostgreSQL, Redis, Kubernetes, frontend or external LLM required for v0.1.

## 5. System architecture

```mermaid
flowchart TD
    A[CLI or GitHub event] --> B[Trusted orchestrator]
    B --> C[Resolve commits and trusted config]
    C --> D[Diff and class inference]
    D --> E[Evidence planner]
    E --> F[Isolated execution backend]
    F --> G[Normalize test outcomes and coverage]
    G --> H[Flake aggregation and integrity checks]
    H --> I[Pure policy engine]
    I --> J[JSON evidence and Markdown report]
    J --> K[Optional trusted publisher]
    J --> L[Benchmark storage and analysis]
```

Control plane resolves immutable metadata, validates configuration, schedules runs and evaluates policy. Execution plane runs untrusted snapshots and writes bounded evidence. Publishing plane has narrowly scoped write permissions and never executes submitted code. Research plane reuses the same engine and stores provenance. Do not put an API token in the execution plane. The trusted controller must not import project modules or invoke arbitrary PR tooling outside isolation.

## 6. Repository layout

```text
proofgate/
  AGENTS.md
  README.md
  LICENSE
  SECURITY.md
  CONTRIBUTING.md
  CHANGELOG.md
  pyproject.toml
  uv.lock
  .proofgate.yml
  src/proofgate/
    __init__.py
    cli.py
    config.py
    models.py
    errors.py
    git.py
    diff.py
    classifier.py
    planner.py
    orchestrator.py
    sandbox/
      base.py
      docker.py
      fake.py
    adapters/
      base.py
      pytest.py
      jest.py
      go.py
    evidence/
      normalize.py
      flake.py
      integrity.py
      coverage.py
    policy/
      engine.py
      presets.py
    reporting/
      json_report.py
      markdown.py
    github/
      client.py
      metadata.py
      publisher.py
    bench/
      sampling.py
      manifest.py
      replay.py
      storage.py
      metrics.py
      analysis.py
  schemas/
    config-v1.json
    result-v1.json
    benchmark-v1.json
  tests/
    unit/
    integration/
    security/
    fixtures/repos/
    golden/
  benchmark/
    manifests/
    profiles/
    notebooks/
  docs/
    architecture.md
    threat-model.md
    configuration.md
    research-protocol.md
    limitations.md
  .github/workflows/
    ci.yml
    proofgate-report.yml
    proofgate-publish.yml
    release.yml
  action.yml
```

Each module has one responsibility. Avoid circular imports; adapters do not decide verdicts; policy does not invoke Git, Docker or GitHub. `fake.py` is for tests only, never a production fallback.

## 7. Revision and evidence design

### 7.1 Revision semantics

Let T = target branch SHA at event time, H = contributor head SHA, B = merge-base(T,H). The default attribution comparison is B vs H. Record all three. Test merge integration separately using a synthetic merge snapshot of T and H, when available. Do not confuse GitHub's synthetic merge ref with the PR head. For historical replay use recorded base/head pairs where available; never assume a current target branch or squash merge parent exactly reconstructs the original PR. Mark ambiguous history and unavailable refs as explicit exclusions/inconclusive.

Use argv-only subprocesses, full immutable hashes, NUL-delimited git output, strict path handling, no hooks, no automatic submodule initialization, no execution of repository filters or custom diff tools. Reject or explicitly support symlinks, submodules, LFS pointers, unusual filenames and case collisions. Never copy arbitrary paths out of a worktree. Treat changes to test helpers, fixtures and runner configuration as explicit evidence dependencies.

### 7.2 Four-way execution matrix

| Run | Production source | Tests | Purpose |
|---|---|---|---|
| BB | B | B | Establish original baseline |
| HH | H | H | Check proposed suite and change |
| BH | B | H changed/new tests | Test whether new behavior distinguishes B and H |
| HB | H | B tests | Detect regressions masked by changed/deleted tests |

BH and HH must execute the same selected candidate tests with compatible fixtures and trusted runner settings. HB and BB must compare the same original test identities. For each cell, use a fresh snapshot and sandbox, never reuse mutated files. The overlay includes only approved test paths and necessary test fixtures; ambiguity about helpers is inconclusive. Inline tests in Rust/Go or tests entangled with production code require explicit adapter support; do not silently transplant production code. Dependency changes may require separately pinned base/head environments; record environment asymmetry and avoid attributing behavior changes solely to code if dependency sets differ.

### 7.3 Per-test outcomes and transitions

`PASS`, `ASSERTION_FAIL`, `IMPORT_ERROR`, `COLLECTION_ERROR`, `BUILD_ERROR`, `RUNTIME_ERROR`, `SKIP`, `XFAIL`, `XPASS`, `TIMEOUT`, `NOT_RUN`, `INFRA_ERROR`.

| Base | Head | Interpretation |
|---|---|---|
| Assertion failure | Pass | Strong behavioral change evidence, not necessarily issue correctness |
| Pass | Pass | No distinguishing evidence for this particular test |
| Pass | Assertion failure | Regression candidate for the same original test |
| Import/build failure | Pass | Compatibility/new-symbol evidence, weak for bug fix |
| Any | Assertion failure | Candidate evidence fails on head |
| Missing/skip/timeout/infra error | Any | Insufficient comparison; never count as strong proof |

Require stable identities including parameterization, module and adapter-specific name. A zero-test run is never success evidence. Do not infer assertion failure from process exit alone; use structured results and classify ambiguous failures conservatively. pytest exit codes are documented in [R13]. A JUnit file is not automatically trustworthy and may not distinguish every failure type; normalize using runner-specific data and cap size/complexity. For pytest use a trusted plugin or harness where feasible, recognizing that arbitrary code in the same interpreter can forge output. A hostile test can fabricate evidence; isolation alone does not establish semantic integrity.

### 7.4 Flakiness

Default three independent runs per required comparison for research, with a cheaper report profile optionally using one run explicitly marked single-run. Record seed, environment, timeout and outcome of each. Stable outcome requires unanimous valid repeats; any meaningful disagreement becomes `FLAKY_OUTCOME`. Infrastructure failures are not flakes. Do not rerun until green or discard failed attempts. Interleave base/head order using a recorded seed, use fresh environments and record cache conditions. Three trials cannot establish absence of flakiness; if independent per-run failure chance is 0.1, three trials miss it with probability 0.9^3 = 0.729. Study sensitivity at 1, 3 and 5 repeats. Budget exhaustion returns inconclusive.

## 8. PR classification

Classes: `BUGFIX`, `FEATURE`, `REFACTOR`, `DEPENDENCY`, `DOCS`, `TEST_ONLY`, `MIXED`, `UNKNOWN`. Test-only is a recommended extension to the original taxonomy. Metadata is a hint, not authority. Labels supplied by contributors do not bypass evidence requirements.

Rules (ordered):
1. Inspect trusted maintainer override, bound to current SHA and authorized actor; record override separately from automatic classification.
2. If only allowlisted non-executable docs changed and no protected paths or executable docs examples changed, DOCS.
3. If only test/fixture paths changed, TEST_ONLY.
4. If only known dependency manifests/lockfiles/tooling paths changed, DEPENDENCY, with protected path flags.
5. Source changes plus trustworthy issue context, title prefix, symbol additions/removals and file patterns generate scores/reasons for bugfix, feature and refactor.
6. Conflicting strong signals become MIXED; insufficient signals UNKNOWN. Neither automatically passes or blocks as verified.

Use deterministic scores, e.g. title prefix 2, authorized label 3, compatible structural signals 1. These are proposed starting weights, not calibrated probabilities. Require minimum score 3 and lead 2 for an inferred class; tune only on development data. Record reasons and conflicts; compare to human annotations. A `docs:` title cannot exempt code changes.

## 9. Policy specification

| Class | Required positive evidence | Additional conditions |
|---|---|---|
| BUGFIX | >=1 stable assertion-fail to pass candidate | All selected candidates pass on head; no stable new baseline regression |
| FEATURE | New/changed tests pass; relevant changed executable lines covered | Default exploratory threshold 60%; regression checks; new API errors are weak evidence |
| REFACTOR | Stable original suite remains passing | Test deletion/weakening flags; behavioral equivalence not guaranteed |
| DEPENDENCY | Head suite passes and no new regression | Dependency provenance and protected paths reviewed; no guarantee against malicious packages |
| DOCS | None | Exempt only under strict path rules; optional docs build |
| TEST_ONLY | New/changed tests run successfully | No silent deletion or broad weakening; review when uncertain |
| MIXED / UNKNOWN | Manual decision | Inconclusive by default |

Five canonical verdicts:
- `VERIFIED`: requirements met with no unresolved mandatory checks.
- `NO_EVIDENCE`: required candidate evidence absent (not a finding of incorrectness).
- `CONTRADICTED`: a mandatory check is stably contradicted, e.g. regression or all candidate tests pass on both revisions under strict bugfix policy; distinguish reason codes so non-distinguishing evidence is not misrepresented as a wrong patch.
- `INCONCLUSIVE`: missing environment, unknown class, unresolved integrity flag, flaky test, timeout, incomplete coverage or unsupported comparison.
- `EXEMPT`: no evidence required by the selected policy.

Priority: independently reliable mandatory contradiction > unresolved mandatory uncertainty > missing required evidence > verified; docs exemption only after scope/integrity validation. Never treat a failing pre-existing baseline test as a new regression without evidence. A pre-existing failure may prevent full-suite certification. A weak optional signal must not override a successful mandatory check. Every verdict has reason codes and a suggested remediation. `NO_EVIDENCE` differs from `INCONCLUSIVE` (known absent versus unknown/unavailable).

```python
# conceptual pure function, not implemented
result = evaluate(policy, classification, evidence)
```

Modes: report (default v0.1), label (opt-in trusted publisher), require (future gated rollout). In report mode evidence verdicts do not fail CI. Technical errors must be distinguishable. Proposed CLI codes: 0 completed report/allowed policy; 1 policy denied in enforcement; 2 configuration/usage error; 3 incomplete execution in enforcement or operational failure. Explicitly document branch-protection behavior and maintainers' override path before enabling require. Do not equate a neutral/skipped check with a mandatory block.

### 9.1 Coverage

D = added/modified executable head lines, excluding comments, blank lines and non-executable lines as reported by trusted instrumentation. C = covered subset of D. Diff coverage = |C| / |D|. If D=0 return N/A; if instrumentation missing return UNKNOWN, never 100%. Store counts and file mapping, not just percentage. Prefer coverage from new/changed tests and report whole-suite coverage separately. Coverage means execution, not adequate assertions. Threshold 0.6 is provisional; benchmark 0, 0.4, 0.6, 0.8, 1.0 without tuning on held-out data.

### 9.2 Integrity checks

Detect removed test identities, assertion count reductions, added skip/xfail/only markers, changed expected literals, modified conftest/runner scripts, workflow/config changes, path misclassification, empty reports, broad exception suppression. These are review signals, not proof of malicious intent. Legitimate test rewrites and dependency upgrades can trigger them. Use AST for Python, later parser adapters for others. Flag suspicious report mismatches and keep provenance. Do not claim complete adversarial detection; stronger future assurance may use independent trusted reproducer tests and external observers.

## 10. Configuration contract

Example trusted `.proofgate.yml` (proposed schema):

```yaml
schema_version: 1
mode: report
comparison: merge_base
adapter: pytest
sandbox:
  backend: docker
  image: "python:3.12-slim" # development example only; require digest in hardened mode
  network: none
  cpu: 2
  memory_mb: 2048
  pids_limit: 128
  timeout_seconds: 300
  max_output_bytes: 1048576
  total_budget_seconds: 1800
tests:
  globs: ["tests/**", "**/test_*.py", "**/*_test.py"]
  fixture_globs: ["tests/fixtures/**"]
  targeted_argv: ["python", "-m", "pytest", "-q", "{test_files}"]
  full_argv: ["python", "-m", "pytest", "-q"]
  repeats: 3
  min_collected: 1
policy:
  bugfix: {require: fail_to_pass}
  feature: {require: changed_tests_and_coverage, min_diff_coverage: 0.6}
  refactor: {require: baseline_preserved, integrity_review: true}
  dependency: {require: suite_passes}
  docs: {require: none}
  test_only: {require: changed_tests_pass}
  unknown: {require: manual_review}
protected_paths: [".github/**", ".proofgate.yml", "conftest.py", "pyproject.toml"]
```

`{test_files}` expands to individual argv elements, not shell text; reject unrecognized placeholders, leading-option filenames unless safely separated, unbounded values and unknown keys. Use safe YAML loading, reject duplicate keys and alias abuse, cap input bytes. Load config from trusted target commit or separately reviewed profile, not H. In benchmark use historical trusted config or a frozen research profile. Do not permit PR-controlled image names, environment passthrough, arbitrary mounts or network overrides. Installation profile is a separate trusted input; all project build hooks run isolated.

## 11. Sandbox and security architecture

**Threat model:** arbitrary contributor code, malicious tests/build hooks, credential theft, resource exhaustion, forged evidence, path traversal, artifact poisoning, vulnerable dependencies, compromised runner and stale result publishing. Out of scope for MVP: guaranteeing security against host kernel zero-days or proving correctness of malicious code. Docker shares the host kernel; use it as a constrained prototype, not the sole trust boundary for hostile public workloads. Use ephemeral VM workers or a reviewed stronger runtime such as gVisor [R14].

### 11.1 Required isolation

- Fresh disposable worker/sandbox per execution; do not use a persistent self-hosted runner for untrusted public PRs.
- No Docker socket, SSH agent, home directory, host credentials, privileged mode, host network or sensitive mounts in workload. Never run project code on controller.
- Non-root user, dropped capabilities, no-new-privileges, default or stricter seccomp, read-only root filesystem where supported, dedicated writable temp workspace, bounded disk, CPU, memory, PID, output and time budgets.
- Deny network for test execution; prepare dependencies in a separate restricted build stage. Prefer pre-approved immutable images and hash-locked offline wheel/npm caches; installation executes untrusted hooks and also needs isolation. Never make a trusted cache writable by untrusted jobs.
- On timeout kill whole container/process tree, record timeout and clean resources; crash recovery cleans orphaned jobs by owned identifiers only.
- No automatic insecure fallback if Docker or hardened backend is unavailable.

Illustrative command shape for a trusted prepared image (not a complete production security recipe):

```bash
docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --user 65532:65532 \
  --cpus 2 --memory 2g --pids-limit 128 \
  --tmpfs /tmp:rw,nosuid,nodev,size=256m \
  --mount type=bind,src=/trusted/staged-snapshot,dst=/input,readonly \
  TRUSTED_IMAGE_DIGEST /opt/proofgate/run-tests
```

The controller must generate and validate arguments and paths; the trusted entrypoint creates a private writable workspace and copies staged input. Resource controls include host-level deadlines and storage quotas. Use no shared writable result location across jobs. Docker flags reference [R15].

### 11.2 GitHub trust boundaries

Phase A: report-only on `pull_request`; use minimum permissions, no secrets, disable persisted checkout credentials, pin actions, no untrusted workflow interpolation in shell. Same-repo PRs may have different token/secret exposure than fork PRs: explicitly constrain them. Fork approval policies and compute quotas still apply.

Phase B: optional privileged reporting. GitHub documents the separate `workflow_run` pattern but warns about unsafe artifacts [R16, R17]. A split alone does NOT guarantee result authenticity: the PR can change its workflow and generate a fabricated result. Therefore an untrusted Actions artifact may only produce an advisory, explicitly untrusted report. A security-sensitive required status must come from an independently trusted workflow/controller or GitHub App with isolated workers and a trusted evidence envelope. Do not implement require mode on the basis of untrusted artifacts.

Publisher must validate workflow identity, repository, triggering event, run ID/attempt, artifact bounds and exact current PR head SHA against GitHub metadata; resolve PR association using API (fork event lists may be empty or ambiguous); reject ambiguity, stale results and duplicates. Use strict schema, bounded strings and allowlisted fields. Do not execute artifact scripts, import code, extract arbitrary archive paths, trust PR IDs in artifacts, restore untrusted caches or checkout H. Render comments from trusted templates; escape Markdown/HTML, neutralize mentions and workflow commands; no model evaluation or templating of PR text. Idempotency key = repo + PR + head SHA + policy digest + report version. Cancel superseded runs where possible; re-check SHA immediately before publication. Avoid `pull_request_target`, including because of current enforcement [R12].

For future required checks use dedicated GitHub App permission scope and verified trusted workers; examine actual Checks API auth requirements [R18]. No broad PAT. Prefer native Actions status for report-only MVP; comment/label via narrowly scoped publisher after security review. Never use status success alone to claim evidence is trustworthy.

### 11.3 Security test matrix

| Scenario | Expected outcome |
|---|---|
| Fixture attempts to access dummy host secret | Secret unavailable; no real secrets used in test |
| Outbound connection during test | Denied in offline sandbox |
| Symlink escaping staged directory | Rejected before execution |
| Oversized XML/JSON or archive traversal | Rejected by validator |
| Test collects zero cases | Not verified |
| PR changes policy/workflow | Trusted config used; protected change reported |
| Timeout/large output | Terminated/truncated; inconclusive |
| Fake report from untrusted workflow | Advisory only, cannot satisfy required check |
| Stale SHA or mismatched artifact | No publication |
| Duplicate publisher event | Existing comment updated, no duplicate |
| Dependency preparation fails | Inconclusive, no host installation |

## 12. Data models and interfaces

Use strict Pydantic models, schema version 1, UTC timestamps and immutable revision identifiers. Suggested models:

- `RevisionSet(target_sha, merge_base_sha, head_sha, merge_sha?)`
- `PullRequestRef(repo, number, url, title, labels, author_category, revisions)`
- `FileChange(old_path, new_path, status, added_lines, deleted_lines, kind)`
- `Classification(kind, reasons, scores, confidence_kind, override)`
- `RunSpec(cell, test_ids, argv, image_digest, timeout, repeat_index, seed)`
- `TestOutcome(test_id, status, failure_kind, duration_ms, diagnostic)`
- `RunResult(run_id, cell, repeat, exit_code, state, tests, resources, report_digest)`
- `EvidenceBundle(revisions, config_digest, adapter_version, runs, coverage, integrity_flags)`
- `PolicyResult(policy_id, verdict, reasons, required_checks, remediation)`
- `VerificationReport(schema_version, tool_version, provenance, classification, evidence, policies)`

Example output (illustrative fixture, not benchmark data):

```json
{
  "schema_version": 1,
  "classification": {"kind": "BUGFIX", "reasons": ["fix_title", "source_change"]},
  "evidence": {
    "candidate_test": "tests/test_calc.py::test_empty",
    "base_outcomes": ["ASSERTION_FAIL", "ASSERTION_FAIL", "ASSERTION_FAIL"],
    "head_outcomes": ["PASS", "PASS", "PASS"],
    "baseline_regressions": 0,
    "integrity_flags": []
  },
  "policy_result": {"policy_id": "class-aware-v1", "verdict": "VERIFIED", "reasons": ["STABLE_FAIL_TO_PASS"]}
}
```

Actual schema must include revisions, environment provenance, full required check coverage and trust level; reject reports lacking those. Proposed interfaces:

```python
class SandboxBackend(Protocol):
    def execute(self, spec: RunSpec) -> RunResult: ...

class TestAdapter(Protocol):
    def discover(self, diff: DiffInventory) -> EvidencePlan: ...
    def prepare(self, spec: RunSpec) -> PreparedRun: ...
    def parse(self, raw: RawRunResult) -> RunResult: ...
```

Define all referenced types before implementation, use dependency injection, avoid importing target project. Serialize enums as strings; normalize path separators; use stable ordering. Report digests are integrity aids, not authentication without a trusted signer.

### 12.1 CLI contract

```bash
proofgate doctor
proofgate classify --repo . --base <sha> --head <sha>
proofgate verify --repo . --base <sha> --head <sha> --config .proofgate.yml --output result.json
proofgate report result.json --format markdown
proofgate bench sample --profile benchmark/profiles/pilot.yml --out manifest.jsonl
proofgate bench replay --manifest manifest.jsonl --db benchmark.sqlite --resume
proofgate bench analyze --db benchmark.sqlite --out results/
```

All commands proposed. Local `--config` is explicitly user-trusted; CI config must be loaded from trusted revision, not user head. `doctor` checks Git, Docker, image availability and platform. CLI should provide machine-readable errors with `--json` and a dry-run plan that does not execute code.

### 12.2 GitHub API integration

Use REST PR metadata and paginated list/files endpoints [R19]; retrieve exact commit objects via Git when API files are capped/truncated. Handle rate limits, retry transient failures with backoff and jitter, do not retry non-idempotent writes blindly. Native check/job summary in v0.1. Optional issue comments and labels via trusted publisher; read API endpoints for required permissions before coding. Never expose tokens in logs. No custom web server needed initially.

## 13. Research benchmark protocol

### 13.1 Research questions and hypotheses

RQ1: What fraction of historical merged PRs meets strict vs class-aware evidence policies?  
RQ2: How often would each policy adversely classify historically accepted PRs?  
RQ3: How do results vary by PR class, repository, language and change size?  
RQ4: What proportion is inconclusive due to environment drift or unstable tests?  
RQ5: What time and compute cost is required?  
RQ6 (secondary): Do evidence outcomes differ across observed agent-authored and other PR cohorts?

Hypotheses, not results: class-aware policy reduces apparent rejection burden; repeat checks increase detected instability and cost; regression preservation adds information beyond fail-to-pass. Policy differences may reflect weaker requirements rather than better discrimination, so evaluate synthetic negatives and reviewed real negatives separately.

### 13.2 Sampling design

Pilot: 2 Python repos, 20-30 PRs each, covering all available classes. Candidate repos: pallets/flask, psf/requests, pytest-dev/pytest, pypa/packaging, encode/httpx; screening required. Expansion: expressjs/express (JS), gin-gonic/gin (Go), sharkdp/fd (Rust) only after adapter readiness. Choose 5-8 repositories based on predefined criteria (public source, license, available historical SHA, documented tests, reproducible builds, sufficient PRs, bounded runtime); publish rejected repo reasons. Do not assume they meet criteria today.

Proposed fixed time window: 2025-06-01 through 2026-11-30 UTC. Query merged PR metadata before filtering on test presence. Include docs, features, refactors and dependency changes; stratify by repo and class, include unknown/mixed. Sample using fixed seed 20261215; record sampling probabilities and population counts for weighted estimates. Target 500-1000 PRs after pilot, contingent on compute feasibility; avoid promises of completed runs. Report raw counts, eligible population and retrieval/replay failures.

Human-origin label: public author metadata cannot reliably prove no AI assistance. Use `known_agent`, `known_bot`, `non_bot_unconfirmed`, `unknown`; main cohort historically merged non-bot PRs, not confirmed human-authored. If investigating human authorship, manual evidence-based labels with uncertainty. AIDev secondary dataset: pin version (v3 for replication of R9, v5 for separate expanded cohort), record hashes and dataset caveats [R6]; inspect schema and license; query Parquet with DuckDB/PyArrow, avoid loading large full tables into RAM. No inference of private contributor identity.

### 13.3 Annotation protocol

Independent two-rater annotation of a stratified subset (target 50/repo if available), blinded to automated verdict. Label PR intent, evidence plausibility and ambiguity using codebook. Adjudicate disagreements, record inter-rater Cohen's kappa and per-class confusion matrix/macro-F1 for classifier. Use chronological development and held-out slices; freeze rules/coverage thresholds after development. Add leave-one-repository-out sensitivity to generalization. Do not revise thresholds on held-out results.

### 13.4 Baselines and ablations

B0 existing suite-only CI; B1 test-presence heuristic; B2 strict fail-to-pass for all non-doc source changes; B3 class-aware without coverage; B4 class-aware with coverage; B5 B4 plus original-test cross-run and integrity flags; B6 B5 plus repeat aggregation. Keep exemption rules and denominator comparisons explicit. Evaluate published tools on identical compatible subset and pinned versions where feasible (gitbills, proofcheck, pr-witness); respect intended scope and avoid forcing tools into unsupported environments. Record incompatibility instead of treating it as failure.

### 13.5 Metrics and statistical analysis

Let N be all sampled merged PRs, V verified, E exempt, M no evidence, C contradicted, I inconclusive. N = V+E+M+C+I for terminal results; unprocessed jobs separately tracked and ultimately classified or excluded with explicit reason.

- Verified fraction = V/N; exemption fraction = E/N.
- Policy acceptance proxy = (V+E)/N (if policy allows exemptions).
- Apparent rejection burden = (M+C)/N. This is not a true false-rejection rate because merged is an imperfect quality proxy and actual enforcement is optional.
- Conditional adverse rate among determinate non-exempt cases = (M+C)/(V+M+C).
- Inconclusive fraction = I/N. Report worst-case sensitivity bounds [(M+C)/N, (M+C+I)/N] if uncertain cases might ultimately be rejected.
- Report per-class and per-repo outcomes, test presence, transitions, flakiness, exclusion reasons, median/p95 wall-time and CPU time, peak memory and total compute.
- Wilson intervals for simple unweighted proportions; cluster bootstrap by repository or hierarchical/stratified analysis for dependence and weighted designs. With only a few repositories, intervals are unstable; explicitly report per-repo results. Paired McNemar comparison on aligned determinate binary outcomes plus paired bootstrap differences and uncertainty sensitivity. Do not treat repeated test runs as independent PR observations.
- Synthetic negative set: curated no-op patch, regression-inducing patch, test weakening, zero tests, intentionally insufficient evidence and flaky fixtures. Validate intended defect independently. Measure sensitivity only on labeled negative cohort; synthetic positives/negatives are not representative of real-world prevalence. Real rejected PRs may be rejected for reasons other than quality; manually adjudicate subset before estimating discrimination.

Compute planning example: 500 PRs × 4 cells × 3 repeats × 60 seconds = 6,000 minutes = 100 worker-hours, excluding environment preparation. With 4 workers ideal execution time 25 hours before overhead. At 5 minutes per cell, 500 worker-hours. Set per-PR and campaign budgets, stop/resume, and measure actual rates. These are arithmetic scenarios, not measured costs or cloud quotes.

### 13.6 Benchmark schema and reproducibility

Manifest row: repo, PR ID, merge time, target/base/head SHA, author category, sampling stratum, inclusion probability, annotation labels, profile digest, metadata retrieval time. Replay row: manifest ID, tool version, image digest, dependency fingerprint, run cell/repeat, test outcome summaries, durations, resource measurements, exclusion reason, artifact digest. Policy row: replay ID, policy digest, class, verdict, reasons. SQLite tables `prs`, `runs`, `outcomes`, `policy_results`, `exclusions`, `annotations`; unique keys for resume, transactional writes, schema migrations and atomic exports. Export Parquet/CSV with data dictionary and codebook; retain bounded logs separately. Store no secrets or unnecessary personal data; public repo identifiers and metadata only, license review before redistribution.

Publish experiment scripts, sample manifest, environment profiles, raw outcome summaries, figures and exact tool commit. Record dataset revision, acquisition date, seed, hardware/OS and unavailable commits. Threats to validity: survivorship bias, human-origin uncertainty, historical environment drift, class imbalance, benchmark selection, non-independent repos, annotation error, incomplete replay, test manipulation, merge acceptance not quality ground truth. No results section may contain invented measurements.

## 14. Implementation roadmap and acceptance gates

Six weeks is an indicative original-plan scope, not a deadline guarantee. For one developer, favor a stable Python-only pilot before ecosystem expansion. Implement in dependency order; each phase ends with tests and documentation.

| Phase | Tasks | Exit gate |
|---|---|---|
| P0: scaffold | Create package, uv lock, models, schema, CI, AGENTS.md, ADRs | Install, CLI help, lint/type/unit tests pass |
| P1: Git and classification | Immutable refs, path-safe diff, classifier, trusted config | Fixtures cover additions/deletions/renames, conflicts and docs bypass attempts |
| P2: sandbox | Backend protocol, Docker execution, resource limits, cleanup, doctor | Offline fixture run, timeout cleanup, no host fallback |
| P3: pytest replay | BB/HH/BH/HB, selected test identity, normalized results | Synthetic bugfix verified; regression detected; import error not strong proof |
| P4: policy and reporting | Flake aggregator, coverage, integrity, JSON/Markdown | Golden verdict matrix and property tests; zero-test not verified |
| P5: GitHub | Report-only composite action/workflow, trusted config, docs | Sandbox integration in test repo; no secrets/write token in untrusted workload |
| P6: benchmark pilot | Metadata fetch, stratified sample, profiles, SQLite resume | 40-60 attempted PRs with honest failure counts, reproducible reanalysis |
| P7: expansion | JS/Go adapters as capacity allows, full experiment, compare competitors | Frozen protocol, held-out results, limitations published |
| P8: release | Docs, security review, packaging, reproducibility, feedback | v0.1 tagged only after gates; enforcement disabled unless separately validated |

Indicative week allocation: W1 P0-P1; W2 P2-P3; W3 P4-P5; W4 P6; W5 P7 pilot expansion; W6 P8. Full multi-language study may require additional weeks. Do not skip security checks to satisfy timeline.

### 14.1 Test plan

Unit: strict YAML, path checks, git parsing, classification, transition matrix, policy precedence, coverage denominator, rerun aggregation, Markdown escaping. Property tests: missing evidence never verified; incomplete mandatory checks cannot produce verified; changing order of equivalent runs does not change verdict; unsafe path never accepted. Integration: tiny Git repositories for each class, snapshots, fixture overlays, baseline failures, missing refs, sandbox unavailable. Security: matrix in section 11.3. End-to-end: report-only fork-like PR, artifact stale head and duplicate publishing; test in disposable repo. Benchmark: deterministic sampling, resume after interruption, denominator reconciliation, fixed policy hashes, no train/test leakage. Run lint/type checks and unit tests in ordinary CI; mark Docker tests and run them in approved isolated jobs.

### 14.2 Example fixture cases

A: buggy `sum_values([])` raises; changed test asserts zero; B assertion fails, H passes (ensure assertion-type failure is actually observed rather than exception), original suite preserved -> VERIFIED if policy conditions met. B: test asserts existing constant on both -> CONTRADICTED with `NO_DISTINGUISHING_TEST`. C: feature introduces symbol; base import fails, H passes, coverage sufficient and no regression -> feature may verify, bugfix does not. D: H removes old test and breaks behavior, HB fails -> CONTRADICTED. E: one run intermittently fails -> INCONCLUSIVE. F: docs-only allowed paths -> EXEMPT. G: no test collected -> NO_EVIDENCE if known absent, INCONCLUSIVE if discovery malfunction. H: PR changes config to disable checks -> flag, trusted policy remains active.

## 15. Codex development instructions

Copy this file into repository root as `PROJECT_SPEC.md`. Copy the companion `AGENTS.md` into root. Start Codex from the repository with its normal project sandbox. Do not grant unrestricted access just to run tests; Docker access is powerful, and untrusted workloads must use a separate approved disposable environment. Codex is a development tool, not an application dependency. OpenAI documents project instructions in AGENTS.md [R20].

Suggested bootstrap (after creating the repo and copying files):

```bash
git init
uv init --lib --name proofgate
uv add typer rich pydantic pyyaml httpx
uv add --dev pytest pytest-cov hypothesis ruff mypy bandit pip-audit
# Add hatchling build configuration and benchmark optional dependencies in pyproject.toml.
uv sync
codex
```

These are proposed commands, not executed. Check `uv init` behavior for existing files; Codex should preserve supplied docs, and bootstrap may instead create pyproject.toml manually. Lock dependencies after resolution. Install Docker and Git separately using official platform docs. No production tokens required for the initial phases.

### Master prompt (paste into Codex)

```text
Read AGENTS.md and PROJECT_SPEC.md completely. You are implementing ProofGate, a research-first evidence-based PR verification CLI and benchmark. Preserve the proposed security boundaries and distinguish evidence from correctness. Inspect the existing repository first. Work on Phase P0 only unless instructed otherwise. Create an implementation plan, list concrete files, implement the phase with tests, run relevant checks, and update docs/implementation-status.md. Do not fabricate results, do not install or execute untrusted target repositories on the host, do not enable privileged workflows or automatic merge/close. If a dependency, Docker permission, external API or sandbox is unavailable, report the blocker and keep the implementation fail-closed. Stop at the phase acceptance gate and summarize changed files, actual command results, outstanding risks, and the next phase.
```

### Subsequent Codex tasks (one phase per turn)

1. P1: Implement Git revision resolution, path-safe diff inventory, trusted config and deterministic classifier. Create temporary fixture repos and tests for rename, symlink, mixed classes and protected paths. No execution yet.
2. P2: Implement sandbox backend interface, fake test backend and constrained Docker backend. Add bounded outputs, timeout cleanup, doctor and security fixtures. No host fallback. Ask before invoking privileged infrastructure.
3. P3: Implement pytest adapter and four-way planner/replay. Normalize per-test outcomes, distinguish collection failures and assertion failures, and test overlay integrity. Use synthetic repos only.
4. P4: Implement pure policy evaluation, flake aggregation, coverage and integrity flags. Golden test all five verdicts. Generate JSON schemas and deterministic Markdown.
5. P5: Implement report-only GitHub workflow and action with pinned trusted dependencies. Document fork restrictions, artifact authenticity limitations and future publisher requirements. Do not enable require mode.
6. P6: Implement GitHub metadata collection, reproducible stratified sampling, SQLite resume, replay profiles and analysis. Pilot on approved repositories only, log actual failures and costs. Never fabricate data.
7. P7: Add one adapter at a time with parity fixtures; freeze research protocol before full held-out evaluation; compare policies on identical evidence and record unsupported competitor configurations.
8. P8: Audit security and docs, build distribution, validate clean install, prepare release notes and reproducibility package. Do not publish to PyPI or GitHub without explicit owner approval.

Standard phase completion report: implemented requirements, files changed, test commands and actual results, unmet acceptance gates, risks, next task. Keep commits small; separate refactors from feature changes. Avoid auto-approval for actions involving credentials, network access or executing historical code.

## 16. Release and operational plan

Version v0.1.0 Python-only beta; v0.2 adapters and benchmark improvements; v0.3 trusted publishing after security review. Version config and output schemas separately; preserve backwards compatibility or provide migrations. Use package build, clean venv smoke test, SBOM and dependency audit, signed/provenance-aware release where supported. Pin actions by commit SHA, release tags immutable by policy. Provide README quickstart, example fixture repo, policy reference, threat model, limits, responsible disclosure, contributor guide and changelog. Report-only by default, label mode optional; enforcement only after independently trusted architecture and maintainer opt-in. No server required for initial release. Future hosted architecture may use API, queue, isolated workers and object storage, but requires separate design and privacy/security review.

## 17. Decision register and unresolved items

- Python chosen over Go to share research tooling; later adapters remain language independent.
- Report default instead of original label default reduces trust and workflow risk; label mode remains planned.
- Four-way matrix added to catch masked regressions; expense must be measured.
- Three repeats and 60% coverage provisional, not validated thresholds.
- Docker only prototype boundary; hardened public execution requires reviewed isolation.
- A standalone GitHub App deferred; required-check authenticity unresolved until trusted workers exist.
- The 28% historical statistic remains unverified; global novelty not established.
- Repository selection, licenses, name availability, exact package versions and actual runtime/cost require implementation-stage verification.
- No competitors installed, no code executed, no historical PR benchmark conducted as part of this research document. All figures labeled proposed, illustrative or source-reported.

## 18. Sources and technical references

Research references verified through web search on 15 December 2026; source capabilities may change. Vendor/package descriptions are self-reported, not independent security audits.

- [R1] gitbills package: https://pypi.org/project/gitbills/
- [R2] proofcheck-ai package: https://pypi.org/project/proofcheck-ai/
- [R3] pr-witness package: https://pypi.org/project/pr-witness/
- [R4] SWE-bench evaluation harness: https://github.com/SWE-bench/SWE-bench/blob/main/docs/reference/harness.md
- [R5] OpenAI, Introducing SWE-bench Verified: https://openai.com/index/introducing-swe-bench-verified/
- [R6] AIDev dataset and version notes: https://huggingface.co/datasets/hao-li/AIDev ; MSR challenge: https://2026.msrconf.org/track/msr-2026-Mining-Challenge
- [R7] Scalable Supervision for Software Agents via Patch Reasoning: https://arxiv.org/abs/2510.22775 ; proceedings: https://aclanthology.org/2026.findings-emnlp.1069/
- [R8] Test Co-Evolution in Software Projects: A Large-Scale Empirical Study: https://onlinelibrary.wiley.com/doi/10.1002/smr.70035
- [R9] Dipongkor et al., Test Coverage Analysis of Agentic Pull Requests (2026): https://arxiv.org/abs/2607.18057
- [R10] Epoch AI, What skills does SWE-bench Verified evaluate?: https://epoch.ai/publications/what-skills-does-swe-bench-verified-evaluate
- [R11] Do Autonomous Agents Contribute Test Code?: https://arxiv.org/abs/2601.03556
- [R12] GitHub, pull_request_target enforcement begins December 2 (2026): https://blog.github.com/changelog/2026-12-02-github-actions-will-block-pull-request-target-by-default-in-affected-public-repo/
- [R13] pytest exit codes: https://www.pytest.org/en/latest/reference/exit-codes.html
- [R14] gVisor rootless guidance: https://gvisor.dev/docs/user_guide/rootless/
- [R15] Docker command reference (upstream documentation link for implementation): https://docs.docker.com/reference/cli/docker/container/run/
- [R16] GitHub Actions secure use: https://docs.github.com/en/actions/reference/security/secure-use
- [R17] GitHub Security Lab, Preventing pwn requests: https://securitylab.github.com/resources/github-actions-preventing-pwn-requests/ ; OWASP Actions Security Cheat Sheet: https://github.com/OWASP/CheatSheetSeries/blob/master/cheatsheets/GitHub_Actions_Security_Cheat_Sheet.md
- [R18] GitHub Checks integration: https://docs.github.com/en/rest/guides/using-the-rest-api-to-interact-with-checks
- [R19] GitHub REST PR endpoints: https://docs.github.com/en/rest/pulls/pulls
- [R20] OpenAI, custom instructions with AGENTS.md: https://learn.chatgpt.com/docs/agent-configuration/agents-md

Additional implementation documentation to consult during development (not independently version-audited in this review): https://docs.astral.sh/uv/ ; https://docs.pydantic.dev/ ; https://typer.tiangolo.com/ ; https://coverage.readthedocs.io/ ; https://duckdb.org/docs/ ; https://docs.github.com/en/actions .

## 19. Definition of done

A maintainer can install the package, configure a supported Python repo, obtain a reproducible and clearly scoped report without granting secrets to PR code, and understand exactly what was verified or why evidence was missing. A researcher can rerun a pinned sample and recompute policy outcomes from recorded evidence with explicit uncertainty. The project is successful even if the study finds that strict evidence gates are impractical, provided the results are reproducible and honestly reported.
