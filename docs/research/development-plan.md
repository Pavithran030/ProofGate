# ProofGate — Full Development, Research Discussion and Real-World Deployment Plan

**Document status:** Proposed engineering roadmap, 17 December 2026. Existing implementation: 0.1.0a1, commit `b4ed3c9` (as described in ../project-guide.md). Target: 0.2 through 1.0.

## Conversation context and research conclusions

The original request was to investigate the novelty of ProofGate, compare existing tools, identify developer challenges, and propose the next stage of development. The follow-up asked whether the idea could become a major project. The conclusion was to proceed, but not to claim a fundamentally new testing algorithm or established market demand. The opportunity is combining independent cross-revision replay, original-test preservation, trusted policy, stable observations, and actionable PR feedback into a developer-facing verification product. Existing CI, mutation testing and software-engineering benchmarks provide substantial prior art.

The next request was: “based on the deep research,i want the next level of development with a real time usage plan with a free and opensource deployment.also give the comparsion details with the exisiting solution and how the proofgate differ from those.so that i can able to enable the user for the real time testing process.”

The answer below consolidates the development discussion, including the interactive examples in portable Markdown form. The separate Deep Research report is not reproduced verbatim; this document captures the discussion and proposed plan. The original project guide is included in the appendix for implementation context.

# 1. Product vision

**ProofGate — Independent behavioral evidence for every code change.**

Evolve the experimental pull-request verification engine into an open-source behavioral evidence platform for human and AI-generated software. Retain the four-way verification core; improve its reliability, accessibility and deployment rather than rebuilding it.

Objectives:
- Free usage without mandatory paid AI APIs or accounts.
- Local verification, automatic PR verification, and latest-target integration testing.
- Independent detection of regressions and insufficient test evidence.
- Secure execution of untrusted code, with explicit limitations.
- Easy installation, onboarding and actionable reports.
- Real-world comparison against existing testing solutions.
- Decentralized bring-your-own-compute deployment before considering hosted SaaS.

| Current 0.1 | Proposed 0.2–1.0 |
|---|---|
| Experimental verification engine | Developer-ready evidence platform |
| Primarily CLI | CLI, GitHub, MCP and IDE |
| Fixed repetitions | Adaptive verification |
| JSON and Markdown | Interactive HTML evidence reports |
| Limited execution environments | Reproducible isolated execution |
| PR verification | Development-to-integration verification |
| Provisional coverage policy | Behavioral and test-strength analysis |
| No real-world benchmark | Public reproducible benchmark |
| Experimental isolation | Independently reviewed isolation |

# 2. Real-world developer workflow

```mermaid
flowchart TD
 A[Developer or AI coding agent] --> B[Local CLI or MCP preflight]
 B --> C[Pull request verification]
 C --> D[Latest-target integration replay]
 D --> E{Evidence sufficient?}
 E -->|Yes| F[Human review and merge]
 E -->|No| G[Actionable feedback]
 G --> A
```

## Stage 1 — Local development

Proposed commands, not a claim of current package availability:

```bash
pipx install proofgate
proofgate init
proofgate doctor
proofgate preflight --base origin/main
proofgate verify --base origin/main
proofgate report --format html
```

| Command | Purpose |
|---|---|
| init | Generate project configuration |
| doctor | Check runtime and sandbox availability |
| preflight | Rapidly identify evidence gaps |
| verify | Perform isolated behavioral verification |
| report | Generate evidence report |
| explain | Explain failure and corrective action |
| serve | Local report viewer |
| mcp serve | Expose tools to coding agents |

## Stage 2 — GitHub pull requests

Inspect changes, reconstruct code/test combinations, execute verification and publish results in GitHub. Start with advisory reports; do not make checks mandatory until the security and pilot gates pass.

## Stage 3 — Integration verification

Test the candidate merge against the latest target branch separately from the original merge-base comparison. Record both target and head SHAs. Invalidate stale results when either changes. A passing PR against an old base does not guarantee successful integration.

# 3. Behavioral verification examples

B is the merge base; H is the proposed head. BB = original code/original tests; HH = proposed code/proposed tests; HB = proposed code/original tests; BH = original code/selected proposed tests.

| Scenario | BB | HH | HB | BH | Verdict |
|---|---|---|---|---|---|
| Hidden regression | 100/100 | 105/105 | 95/100 | Fail | CONTRADICTED |
| Weak bug-fix test | 100/100 | 101/101 | 100/100 | Pass | NO_EVIDENCE |
| Correct bug fix | 100/100 | 101/101 | 100/100 | Assertion failure | VERIFIED, subject to all policy requirements |
| Incompatible new test | 100/100 | 101/101 | 100/100 | Import error | INCONCLUSIVE |

All examples are synthetic, not measured results. In the first example, five original tests fail even though ordinary CI passes. In the second, the new test does not distinguish the patch. In the third, the new test reproduces the defect on old code and passes on new code while original tests pass. In the fourth, an import error is not evidence that the bug was reproduced.

Recommended actions: restore behavior or secure an authorized breaking-change exception; write a discriminating regression test; proceed to human review when evidence is sufficient; or provide compatible tests and request manual review.

# 4. Feature development priorities

| Priority | Feature | Purpose |
|---|---|---|
| P0 | Evidence integrity | Detect changed/deleted/weakened tests; weakening detection is heuristic unless supported by execution |
| P0 | Trusted policy | Read verification rules from trusted target, not contributor changes |
| P0 | Regression replay | Run preserved original tests against proposed code |
| P0 | Behavioral replay | Run selected candidate tests on old code |
| P0 | Stable test identity | Match test cases across revisions |
| P0 | Failure classification | Distinguish assertions from import, dependency and infrastructure failures |
| P0 | Breaking-change contract | Maintainer-authorized, scoped exceptions |
| P0 | Merge integration replay | Test candidate merge with latest target |
| P0 | Evidence provenance | Record revision hashes, environment and observations |
| P0 | Sandbox hardening | Isolate contributor-controlled execution |
| P1 | Smart preflight | Detect evidence gaps before expensive tests |
| P1 | Impact analysis | Identify changed symbols and affected tests |
| P1 | Adaptive repetition | Reduce unnecessary execution without skipping mandatory evidence |
| P1 | Evidence graph | Link code changes with test observations |
| P1 | Targeted mutation | Evaluate test strength using existing tools |
| P1 | Historical test intelligence | Identify unstable tests |
| P1 | Baseline caching | Reuse only equivalent, trustworthy observations |
| P1 | Interactive reports | Explain findings clearly |
| P1 | Reproduction commands | Reproduce supported findings locally |
| P2 | MCP and IDE integrations | Integrate with coding agents and editors |

## AI-agent verification loop

```mermaid
flowchart TD
 A[Developer requirement] --> B[Agent generates implementation and tests]
 B --> C[ProofGate isolated execution]
 C --> D{Evidence sufficient?}
 D -->|No| E[Structured evidence gaps]
 E --> B
 D -->|Yes| F[Human review]
```

Proposed MCP tools: `proofgate_plan`, `proofgate_preflight`, `proofgate_verify`, `proofgate_get_evidence`, `proofgate_explain_failure`, `proofgate_get_regressions`, `proofgate_get_test_gaps`. Bound retries, runtime and resource usage. Never let an agent override trusted policy or treat a passing verdict as proof of total correctness. No mandatory LLM in the core.

# 5. Comparison with existing solutions

| Solution | Primary functionality | ProofGate differentiation |
|---|---|---|
| [GitHub Actions](https://github.com/features/actions) | CI/CD automation | Predefined cross-revision behavioral protocol running within CI |
| [GitHub Copilot](https://github.com/features/copilot) | AI generation and review | Execution-based evidence rather than primarily AI reasoning |
| [CodeRabbit](https://www.coderabbit.ai/) | AI review and agentic testing | Original-test preservation and independent cross-revision policy |
| [Qodo](https://www.qodo.ai/) | AI review, governance and testing | Evaluates evidence supplied by tests |
| [SonarQube](https://www.sonarsource.com/) | Static analysis and quality gates | Runtime behavioral differences |
| [Codecov](https://about.codecov.io/) | Coverage measurement | Behavioral transitions beyond line execution |
| [SWE-bench](https://www.swebench.com/) | Software engineering agent evaluation | Applies fail-to-pass/pass-to-pass concepts to ordinary PR workflows |
| [Mutmut](https://github.com/boxed/mutmut) | Python mutation testing | Actual revisions rather than primarily synthetic faults |
| [PIT](https://pitest.org/) | Java mutation testing | PR evidence integrity rather than primarily test strength |
| [Develocity](https://gradle.com/develocity/) | Build/test optimization | What evidence establishes, rather than primarily execution efficiency |
| [Launchable](https://www.launchableinc.com/) | Predictive test selection | Behavioral evidence and original regression preservation |

CodeRabbit Verify is a particularly relevant competitor because it generates and executes test scenarios. SWE-bench is the closest conceptual precedent. Mutmut is a candidate integration, not something to reimplement unnecessarily.

## Feature matrix

C = core capability; P = partial, configurable or planned; — = not identified as a core capability in the discussion. ProofGate column represents the proposed architecture, not proven implementation. This is a qualitative positioning comparison, not an exhaustive current product audit.

| Capability | ProofGate 0.2+ | Actions | CodeRabbit | SonarQube | Codecov | SWE-bench | Mutmut |
|---|---|---|---|---|---|---|---|
| Automated test execution | C | C | C | — | — | C | C |
| Four-way replay | C | P | — | — | — | P | — |
| Original-test preservation | C | P | — | — | — | P | — |
| Fail-before/pass-after | C | P | — | — | — | C | — |
| Test-deletion integrity policy | C | P | — | — | — | — | — |
| Change-aware evidence policy | C | P | P | P | — | — | — |
| AI code review | — | P | C | — | — | — | — |
| Mutation testing | P | P | — | — | — | — | C |
| Static analysis | — | P | P | C | — | — | — |
| Coverage analysis | C | P | P | C | C | — | P |
| Adaptive repetition | P | P | — | — | — | — | — |
| PR integration | P | C | C | P | C | — | P |

## Unique selling proposition

AI reviewers ask what might be wrong; CI asks whether submitted tests pass; coverage asks how much code executed; mutation testing asks whether tests detect injected faults; test selection asks what to run first. ProofGate asks **what behavioral evidence supports this actual code change?**

The combination is promising, but neither absolute uniqueness nor superiority has been established. GitHub Actions can be configured to reproduce much of the protocol. ProofGate must win through ease of adoption, trustworthy isolation, standardized policies and measured incremental findings.

# 6. Free and open-source deployment

```mermaid
flowchart TD
 A[Public GitHub repository] --> B[PyPI and GitHub Releases]
 A --> C[GitHub Pages documentation and demo]
 B --> D[User-owned Linux compute]
 B --> E[Eligible CI environment]
 D --> F[Isolated ProofGate execution]
 E --> F
 F --> G[JSON HTML GitHub reports]
```

| Component | Solution | Initial software/hosting cost |
|---|---|---|
| Source | GitHub public repository | ₹0 |
| Docs and landing page | GitHub Pages + MkDocs | ₹0 |
| Python distribution | PyPI | ₹0 |
| Releases | GitHub Releases | ₹0 |
| CI | GitHub Actions standard eligible public runners | ₹0 subject to limits |
| Execution | User-owned Linux hardware | No software fee |
| Isolation | QEMU/KVM | ₹0 software fee |
| Storage | SQLite | ₹0 |
| Report viewer | Static HTML | ₹0 |
| Community | GitHub Issues and Discussions | ₹0 |
| Agent integration | Local MCP server | ₹0 software fee |
| AI API | Not required | ₹0 |

Potential fixed software and hosting expenditure: ₹0/month under eligible free tiers and existing hardware. Electricity, hardware, larger runners, storage, private-repo usage beyond allowances and network expenses are not inherently free. GitHub and PyPI are hosted services; free access does not mean their entire service stack is open source.

## Deployment options

A. Local-first: compatible Linux machine; first external testing release. Windows users can plan/report locally and use a compatible Linux worker for execution. Remote transport is future work.

B. GitHub Actions: start with metadata-only planning and advisory reports. Only enable execution on verified capable and isolated infrastructure.

C. Dedicated self-hosted worker: organization-owned isolated execution with a trusted controller dispatching bounded jobs. Implement authenticated transport before offering it.

D. ProofGate Cloud: managed service only after demand and funding are demonstrated.

## Infrastructure and security constraints

- Detect `/dev/kvm` access and validate actual VM startup. Do not assume nested virtualization is available on every hosted runner.
- If isolation is unavailable, report INCONCLUSIVE with an EXECUTION_UNAVAILABLE reason. Never silently execute contributor code on the host.
- Do not attach persistent self-hosted runners directly to untrusted public fork workflows.
- Never use a production HMS server or other sensitive host as a public execution worker.
- Keep trusted workflow, policy, credentials and report publishing separate from untrusted guest execution.
- No host mounts, guest credentials or guest network by default; bounded structured output; clean guest per run.
- Guest output may be fabricated. Hashes provide provenance, not proof of semantic truth. Independently review evidence boundaries and disclose limitations.

Reference documentation: [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions), [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use), [GitHub Pages](https://docs.github.com/en/pages), [QEMU](https://www.qemu.org/docs/master/), [PyPI trusted publishing](https://docs.pypi.org/trusted-publishers/). Verify current service limits and runner capabilities before deployment.

# 7. Technology stack

| Layer | Technology |
|---|---|
| Core | Python |
| CLI | Typer, Rich |
| Validation | Pydantic |
| Git | Git CLI |
| Testing | pytest |
| Coverage | coverage.py |
| Mutation | Mutmut |
| Static analysis | Python AST, Tree-sitter |
| Sandbox | QEMU/KVM; evaluate Firecracker and gVisor separately later |
| Dependencies | uv |
| Storage | SQLite |
| Reports | Jinja2, static HTML |
| Optional dashboard | React, TypeScript, Vite |
| Future API | FastAPI |
| Queue | SQLite initially; Valkey later |
| Monitoring | Prometheus, Grafana OSS later |
| AI integration | MCP Python SDK |
| Docs | MkDocs |
| Distribution | PyPI, GitHub Releases |
| CI/CD | GitHub Actions |
| Security tooling | Ruff, Bandit, pip-audit |

Avoid Kubernetes, Kafka, GPUs, mandatory paid LLMs, vector databases and complex microservices initially. Alternative sandboxes are not interchangeable security guarantees.

# 8. System architecture

```mermaid
flowchart TD
 A[CLI GitHub MCP] --> B[Verification orchestrator]
 B --> C[Git revision manager]
 B --> D[Trusted policy]
 C --> E[Snapshot builder]
 D --> F[Execution planner]
 E --> F
 F --> G[Sandbox manager]
 G --> H[BB]
 G --> I[HH]
 G --> J[HB]
 G --> K[BH]
 H --> L[Evidence collector]
 I --> L
 J --> L
 K --> L
 L --> M[Evidence integrity]
 M --> N[Behavioral comparison]
 N --> O[Policy evaluator]
 O --> P[Evidence report]
 P --> Q[CLI GitHub HTML MCP]
```

Proposed repository organization (adapt existing modules incrementally):

```text
proofgate/
  src/proofgate/
    cli/ core/ git/ planner/ policies/ evidence/ integrity/ execution/
    sandbox/qemu/
    sandbox/capabilities.py
    adapters/pytest/ adapters/jest/ adapters/golang/
    analysis/impact.py
    analysis/mutation.py
    analysis/flakiness.py
    cache/ reporting/ integrations/github/ mcp/ security/
  action/ worker/ dashboard/
  benchmarks/synthetic/ benchmarks/historical/ benchmarks/live_pilot/
  examples/
  tests/unit/ tests/integration/ tests/security/ tests/end_to_end/
  docs/ .github/workflows/
  pyproject.toml
  SECURITY.md
  CONTRIBUTING.md
  ROADMAP.md
  LICENSE
  README.md
```

# 9. Execution optimization

The present design can require up to 12 fresh VM starts (four cells × three repetitions). Proposed progressive evidence execution:

| Level | Operations |
|---|---|
| 0 | Git diff and trusted policy analysis |
| 1 | Static preflight and test-deletion checks |
| 2 | Initial applicable BB, HH, HB, BH |
| 3 | Repeat decisive observations according to policy |
| 4 | Targeted mutation analysis |
| 5 | Latest-target integration replay |

Early termination is appropriate when evidence is already decisively insufficient; mark skipped cells NOT_EXECUTED. Never issue VERIFIED by omitting mandatory evidence. Adaptive repetitions must be validated against the fixed baseline, and three passing observations do not prove absence of flakiness.

Compute estimator: `hours = PRs × average minutes per execution × executions per PR / 60`. For 100 PRs, 2 minutes per execution, 12 fixed executions = 40 runner hours; 6 progressive executions = 20 runner hours, a hypothetical 50% reduction. Excludes preparation, queueing, caching and reporting. Not a measured result.

Additional optimizations: immutable dependency cache, baseline caching keyed by exact revision/environment/policy/adapter, bounded parallelism, cancellation of stale jobs and changed-symbol prioritization. Never share writable guest state across untrusted jobs. Do not let PRs poison trusted caches.

# 10. Evidence report example

**Fix invoice discount calculation #42 — CONTRADICTED**

| Metric | Synthetic result |
|---|---|
| Submitted tests | 105/105 passed |
| Original tests | 98/100 passed |
| Regressions | 2 |
| Bug-fix evidence | Supported |
| BB | Passed |
| HH | Passed |
| HB | Failed |
| BH | Assertion failure observed |

Findings:
- `tests/test_invoice.py::test_discount_zero_quantity`: expected zero discount; proposed implementation returned nonzero.
- `tests/test_invoice.py::test_discount_max_limit`: maximum discount limit no longer preserved.
- Two original tests removed, recovered from base revision.

Action: restore behavior or obtain maintainer approval for an intentional breaking change. Include run ID, revision/environment hashes, cell status, per-test identity, repetitions, evidence limitations and reproduction commands in real reports. Escape untrusted HTML/log text. This is a synthetic report, not an executed result.

# 11. User onboarding

After implementing and publishing the proposed interfaces:

```bash
pipx install proofgate
cd my-project
proofgate init
proofgate doctor
proofgate verify --base origin/main
proofgate report --format html
```

Proposed `.proofgate.yml` schema, not currently guaranteed to work:

```yaml
version: 1
project:
  language: python
  adapter: pytest
verification:
  mode: advisory
  policy: class-aware
  preserve_original_tests: true
  require_bugfix_evidence: true
  integration_check: true
execution:
  backend: qemu-kvm
  timeout_seconds: 1800
  max_parallel_jobs: 2
stability:
  strategy: adaptive
  min_observations: 3
  max_observations: 10
security:
  network_access: false
  host_fallback: false
  trusted_policy: target
  expose_credentials: false
reporting:
  formats: [json, markdown, html]
```

Doctor checks: Git repository, Python runtime, pytest adapter, KVM, sandbox image, dependency manifest, trusted policy. Security restrictions are enforced by trusted controller, not merely a YAML preference.

| GitHub event | Action |
|---|---|
| PR opened | Advisory analysis |
| PR updated | Cancel stale run, analyze new head |
| PR reopened | Reevaluate |
| Target updated | Invalidate integration evidence |
| Maintainer rerun | Repeat verification |
| PR closed | Cancel pending jobs |

Start with job summaries and artifacts. Later implement authorized GitHub App check runs, annotations and rerun actions using the [Checks API](https://docs.github.com/en/rest/checks/runs). Never execute untrusted code in a privileged reporting workflow.

# 12. Public website and live demonstration

GitHub Pages + MkDocs, with Home, Quick Start, Playground, Comparison, Architecture, Integrations, Benchmark, Security, Roadmap, Documentation and Contribute pages.

The playground should replay predefined examples and controlled real reports: correct fix, hidden regression, deleted test, meaningless fix test, flaky test, incompatible test, intentional breaking change and insufficient feature coverage. Browser interaction can be a static simulator clearly labeled as such. Actual testing takes place on user-owned compatible compute. Do not expose anonymous arbitrary repository execution on your server initially.

# 13. Development roadmap

Proposed planning windows, not commitments; release only when exit gates pass.

| Workstream | Weeks | Release |
|---|---|---|
| Core hardening | 1–3 | 0.2 alpha |
| CLI and reproducibility | 3–5 | 0.2 beta |
| GitHub integration | 5–7 | 0.3 |
| Reporting and docs | 6–8 | 0.3 |
| Execution optimization | 8–11 | 0.4 |
| MCP and agent integration | 10–12 | 0.5 |
| Historical benchmark | 9–14 | Evaluation |
| Controlled external pilot | 12–16 | Public beta |

| Release | Deliverable | Exit requirement |
|---|---|---|
| 0.2.0 | Evidence integrity, sandbox hardening, pytest replay | Security and compatibility tests pass |
| 0.3.0 | CLI, GitHub, HTML reports | First external repository verified |
| 0.4.0 | Adaptive execution, caching, targeted mutation | Measured compute savings without unacceptable evidence loss |
| 0.5.0 | MCP and preflight | Useful structured agent feedback |
| 0.6.0 | Public beta, benchmark | Maintainers validate useful findings |
| 1.0.0 | Stable release | Security, reliability and adoption criteria satisfied |

# 14. Real-world evaluation

## A. Synthetic corpus

| Scenario | Proposed count |
|---|---:|
| Correct bug fixes | 20 |
| Hidden regressions | 20 |
| Deleted/weakened tests | 15 |
| Meaningless bug-fix tests | 15 |
| Flaky tests | 10 |
| Dependency/environment issues | 10 |
| Intentional breaking changes | 10 |
| Total | 100 |

Separate adversarial isolation fixtures. Maintain expected verdicts and record all attempted tests, not just successful execution.

## B. Historical repositories

Candidates: [Flask](https://github.com/pallets/flask), [Requests](https://github.com/psf/requests), [HTTPX](https://github.com/encode/httpx), [Click](https://github.com/pallets/click), [Jinja](https://github.com/pallets/jinja), [FastAPI](https://github.com/fastapi/fastapi), [Pydantic](https://github.com/pydantic/pydantic), [pytest](https://github.com/pytest-dev/pytest), [Rich](https://github.com/Textualize/rich), [ItsDangerous](https://github.com/pallets/itsdangerous).

Start with two compatible smaller Python repositories and 40–60 attempted historical PRs. Expand to 500 only after understanding environment preparation and compatibility. Record exclusions, timeouts, unavailable dependencies, inconclusive cases and repository selection criteria.

## C. Baseline comparisons

1. Conventional pytest CI.
2. CI + original regression tests.
3. CI + changed-line coverage.
4. Cross-revision testing without repeats.
5. ProofGate strict policy.
6. ProofGate class-aware policy.
7. ProofGate + targeted mutation.
8. ProofGate + progressive execution.

Use the same PRs and comparable environments. Independently adjudicate findings and report paired differences, latency, compute, false contradictions and uncertainty. Do not equate policy agreement with correctness.

## D. Live pilot

Recruit 5–10 consenting maintainers, evaluate at least 100 live PRs, record usefulness, remediation and continued usage. Keep advisory. Do not publish private source or logs without authorization. The first external release should be Python-first; additional adapter support is secondary.

# 15. Success metrics

Targets only, not achieved results:

| Metric | Target |
|---|---:|
| Synthetic classification accuracy | 100% on defined fixtures |
| Tested adversarial fixtures contained | 100% (not proof of universal security) |
| Replay compatibility on curated Python corpus | ≥95% |
| Confirmed false contradiction rate | <5% |
| Preflight on small supported projects | <30 seconds |
| Median pilot verification | <5 minutes |
| Compute reduction vs fixed execution | ≥40% |
| Historical PRs evaluated | 500+ |
| Live PRs evaluated | 100+ |
| Participating maintainers | 10+ |
| Mandatory external AI API calls | 0 |

Primary metric: additional actionable findings over conventional CI. If none are demonstrated, an attractive dashboard or faster engine does not establish value.

# 16. Open-source distribution

Recommend Apache-2.0 only if consistent with existing license, contributor rights and dependencies. Do not change license unilaterally. Channels: GitHub repository, PyPI, GitHub Actions Marketplace, GitHub Pages, Releases, MCP distribution and eventually VS Code Marketplace/Open VSX. Use PyPI Trusted Publishing, pinned release inputs, signed or attested artifacts where feasible, and clear security disclosure. Keep core usable without an account or subscription.

# 17. Product ecosystem

| Product | Purpose | Priority |
|---|---|---|
| Core | Behavioral engine | P0 |
| CLI | Local developer usage | P0 |
| CI | PR verification | P0 |
| Worker | Dedicated isolated execution | P0 |
| Studio | Evidence visualization | P1 |
| MCP | Agent integration | P1/P2 |
| IDE | Editor verification | P2 |
| Cloud | Managed service | Future |

All share one deterministic policy evaluation engine; test outcomes themselves may vary.

# 18. Implementation checklist

## Foundation
- [ ] Validate live QEMU/KVM isolation.
- [ ] Harden and document guest evidence boundary.
- [ ] Complete Python/pytest compatibility.
- [ ] Implement failure classification.
- [ ] Implement trusted compatibility and breaking-change policies.

## Developer experience
- [ ] Implement CLI init and doctor.
- [ ] Implement local preflight.
- [ ] Generate actionable HTML reports.
- [ ] Implement reproducible execution manifests.

## Deployment
- [ ] Publish TestPyPI then PyPI package after name/ownership verification.
- [ ] Deploy documentation to GitHub Pages.
- [ ] Release advisory GitHub integration.
- [ ] Create public demonstration repository.
- [ ] Publish security and contribution guidelines.

## Optimization
- [ ] Implement adaptive execution.
- [ ] Implement immutable caching.
- [ ] Add changed-symbol analysis.
- [ ] Integrate targeted mutation testing.

## Real-world validation
- [ ] Execute synthetic benchmark.
- [ ] Complete 40–60 historical PR pilot.
- [ ] Expand to 500 historical PRs.
- [ ] Recruit external maintainers.
- [ ] Evaluate 100 live PRs.
- [ ] Publish reproducible results.

# 19. Final evaluation

| Parameter | Assessment |
|---|---|
| Fundamental algorithm novelty | Limited; substantial prior art |
| Architectural differentiation | Promising |
| Developer problem relevance | High |
| Mandatory paid services | None required |
| Free local-first deployment | Feasible subject to hardware |
| Zero-cost public SaaS | Limited |
| Open-source adoption | Promising but unvalidated |
| Research paper | Potential with rigorous experiments |
| AI agent compatibility | Strong opportunity |
| Production readiness | Requires validation |
| Scalability | Depends on optimization |
| Commercial potential | Possible after demonstrated adoption |

**GO: controlled development and testing, not unrestricted production deployment.** First milestone: v0.2.0 Evidence Integrity Engine. Initial distribution: GitHub, PyPI, GitHub Pages, QEMU/KVM on user-owned compute, SQLite and future MCP. Estimated fixed software/hosting cost potentially ₹0 under stated assumptions.

Outstanding blockers: guest evidence fabrication, live isolation testing, fork workflow safety, replay compatibility and empirical evaluation. No deployment or new benchmark has been performed in preparing this plan. Product names, interfaces, version schedule, target metrics and stack are proposals, not confirmed capabilities.

Other tools help developers write, review and test code. ProofGate should help developers understand whether the available tests provide sufficient evidence to trust a change, within explicitly defined policy and threat-model limits.

# 20. Codex implementation handoff

Use this document and the original guide as planning inputs, not permission to rewrite the existing project blindly. Inspect the repository and actual tests first; map current capabilities to proposed ones. Preserve existing behavior and schemas unless a migration is documented. Work in small reviewable changes with tests. Implement P0 prerequisites before optional dashboard, MCP or remote execution. Record commands actually run, skipped checks, errors and unresolved risks. Require real Linux/KVM verification before claiming isolation. Do not publish packages or enable required checks without maintainer authorization. Do not fabricate benchmark results, security assurances or competitor comparisons.

# Appendix — Original project guide

The following is the supplied project guide, retained as baseline context. Where the roadmap differs, the roadmap is a proposal, not a description of the current implementation.

# ProofGate | From a pull request to an evidence report

**Current implementation** · Python package `0.1.0a1` · Reviewed at commit `b4ed3c9` on 17 December 2026

ProofGate helps a maintainer answer two questions about a pull request (PR).

1. **Does a test demonstrate the behavior the contributor says they changed?**
2. **Does the proposed code still pass the original tests, including tests the contributor edited or removed?**

A green run of the proposed test suite alone can leave both questions open. ProofGate combines code and tests from two Git revisions, compares individual test outcomes, and explains what the evidence supports. The maintainer decides whether to merge. ProofGate makes no judgment about who wrote the code.

**Today** you can inspect a committed change, plan the test comparisons, produce advisory reports and analyze saved results locally. Executing contributor tests requires an approved disposable Linux machine with a prepared virtual machine (VM) bundle. Live VM isolation, GitHub integration and the historical study are still awaiting validation.

## 1. A bug fix from the reviewer's perspective

Suppose a function returns `-1` for an empty list. A contributor submits **fix: return zero for empty input**, changes the function, and adds this test in `tests/test_total.py`.

```python
def test_empty():
    assert total([]) == 0
```

The test passes on the proposed code. To understand how much that tells us, ProofGate reconstructs the following comparisons. These are **illustrative outcomes** for a hypothetical PR.

| Run | Code under test | Tests used | Example observation |
| --- | --- | --- | --- |
| BB | Original | Original suite | All original tests pass. |
| HH | Proposed | Proposed suite | All tests pass, including `test_empty`. |
| HB | Proposed | Original suite | Every original test still passes. |
| BH | Original | Selected new or changed tests | `test_empty` fails its assertion because the result is `-1`. |

Read **BH → HH** to see whether the same test distinguishes the two versions. Read **BB → HB** to see whether previously passing tests still pass. Running the original suite on proposed code can expose a regression even when the contributor deletes the test that would have caught it.

If those observations agree across all three repeats, test identities match and no review flags remain, both policies return `VERIFIED` with reason `POLICY_SATISFIED`. The reviewer still needs to decide whether zero is the right product behavior.

Change one detail and the review changes too.

| What changes | Result for this bug fix | What the reviewer should do |
| --- | --- | --- |
| The new test passes on both versions. | `CONTRADICTED` · `NO_DISTINGUISHING_TEST` | Ask for a test that reproduces the bug. The patch may still be useful. |
| An original test consistently passes in BB and fails an assertion in HB. | `CONTRADICTED` · `ORIGINAL_TEST_REGRESSION` | Inspect the old behavior and discuss whether the break was intended. |
| Complete, passing suites contain no candidate test. | `NO_EVIDENCE` · `NO_CANDIDATE_TEST` | Add a focused test. |
| The same test alternates between passing and failing across repeats. | `INCONCLUSIVE` · `FLAKY_OUTCOME` when no stronger finding takes precedence | Investigate instability before relying on the comparison. |
| Execution is required and no worker was supplied. | `INCONCLUSIVE` · `WORKER_UNAVAILABLE` | Arrange an approved isolated replay. The controller never runs the tests itself. |

## 2. How a change moves through the current implementation

```mermaid
flowchart TD
    A[CLI or GitHub advisory job] --> B[Resolve target, head and merge base]
    B --> C[Read trusted profile and inventory changes]
    C --> D[Classify change and record review flags]
    D --> E{Plan test runs?}
    E -->|Eligible docs, mixed or unknown| I[Evaluate both policies]
    E -->|Supported change| F[Build snapshots and select tests]
    F --> G{Worker available?}
    G -->|No| H[Record missing evidence]
    G -->|Yes| J[Fresh offline VM per observation]
    J --> K[Validate results and retain failures]
    H --> I
    K --> I
    I --> L[JSON report and Markdown summary]
    L --> M[Maintainer review]
```

**Resolve the comparison.** The CLI takes a local, operator-owned Git clone and two full commit IDs. The argument named `--base` is the target commit **T**. The contributor's proposed commit is **H**. ProofGate computes their unique common ancestor **B** using Git's merge-base operation. The letters in the run table stand for **B** and **H**, with code first and tests second.

For example, if the target branch advanced after the contributor branched off, comparing **B** with **H** keeps unrelated target changes out of the PR inventory. The report records all three IDs. Integration with the latest target after merging remains a separate question. Uncommitted edits do not enter the comparison.

**Inspect committed files.** The controller reads Git objects without checking out the proposed code. It inspects both sides of renames, validates paths and file modes, and limits how much data it reads. Unsafe paths, case collisions, symlinks, submodules or ambiguous history can prevent a usable comparison. A Git failure can occur before any report exists.

**Choose trusted settings.** By default the controller reads `.proofgate.yml` from **T**. A missing profile selects report mode with pytest. An operator can supply an independently reviewed file to `verify --config`. Never point this option at a contributor-controlled file. A minimal target profile looks like this.

```yaml
schema_version: 1
mode: report
adapter: pytest
protected_paths:
  - "docs/security/**"
```

Additional patterns extend built-in protections for files such as `.proofgate.yml`, `conftest.py`, `pyproject.toml` and workflows under `.github/`. A PR cannot relax the policy used for its own review by editing the profile on **H**.

**Classify the change.** File paths, modes, documentation content and an optional title hint determine the class. Eligible source changes use the prefixes `fix:`, `feat:` or `refactor:`. Without a recognized prefix, an otherwise eligible source change can become `UNKNOWN`. A `docs:` title cannot exempt code. Even a Markdown file with code blocks or complex markup may fall outside the narrow plain-prose exemption.

**Prepare the test plan.** The planner reads bounded snapshots from **B** and **H**, identifies test files, and selects candidate files or individual Python test definitions. It records potential problems such as a deleted test file, changes to existing test lines, or modified helpers. These flags ask for review. They do not establish intent. Plans omit BH when no candidates exist. Documentation, unknown and mixed changes skip replay altogether.

**Collect observations.** For a full plan the controller schedules BB, HH, HB and BH, reverses the order on the second repeat, then returns to the original order. Four cells × three repeats means up to **12 fresh VM starts**. The controller reserves a 30-minute total budget and checks the worker timeout before starting each run. A timeout, invalid response or infrastructure failure interrupts replay. Previously collected observations remain visible.

**Decide and report.** The controller checks structured results against the adapter and exit status. The policy engine receives the same recorded observations twice, once for each policy. It does no Git access, test execution or publishing. This separation lets reviewers distinguish a difference in policy from a difference in test runs.

## 3. How to read the two decisions

Both policies check whether required observations are comparable, repeats agree, the suites are populated and passing, and original test identities survive. A stable original regression or qualifying head assertion failure can take precedence over incomplete evidence. Unresolved flags, missing runs and pre-existing failures can prevent verification. An import failure alone cannot demonstrate a bug fix.

**Strict policy** asks supported changes that need replay to supply a candidate assertion that fails on the original code and passes on the proposed code. **Class-aware policy** varies the requirement with the purpose of the change.

| Class | Current class-aware behavior |
| --- | --- |
| `BUGFIX` | Require at least one stable assertion failure on B followed by a pass on H. Other candidates must have comparable outcomes. |
| `FEATURE` | Require passing head candidates with matching identities across BH and HH, plus stable candidate coverage of at least 60% of changed executable lines. |
| `REFACTOR` | Require preservation of the original suite and a passing head suite. A new failing example is unnecessary. |
| `TEST_ONLY` | Require passing candidates on head and comparable candidate identities, subject to review flags. |
| `DEPENDENCY` | Even a clean suite leaves dependency provenance unresolved. Review the environment manually. |
| `DOCS` | Eligible plain documentation with no flags receives `EXEMPT` under both policies. |
| `MIXED`, `UNKNOWN` | Both policies return `INCONCLUSIVE` for manual classification. |

For example, a refactor that keeps every test passing and introduces no tests can receive **class-aware VERIFIED** and **strict NO_EVIDENCE**. Both decisions describe the same run. The difference is whether a behavior change was required.

For features, exercising 6 of 10 changed executable lines reaches the current 60% threshold. Exercising 5 yields `NO_EVIDENCE` for insufficient coverage. Missing or inconsistent coverage, or zero measurable lines, leaves this requirement `INCONCLUSIVE`. The threshold is provisional. Executing a line tells the reviewer little about the strength of the assertions.

### Report fields and process status

| Read this first | What it tells you |
| --- | --- |
| `revisions`, `config_digest`, `worker_digest`, `adapter` | Which commits, trusted settings and execution environment the report describes. |
| `classification`, `candidates`, `integrity_flags` | Why the change received its class, which tests were selected and what needs review. |
| `runs`, `required_repeats`, `operational_error` | What actually ran, where attempts stopped and which observations are available. |
| `class_aware` and `strict` | Each decision contains a verdict, reason and suggested remediation. |
| `trust_level` | The report marks execution evidence `untrusted`. A guest can fabricate plausible output. |

**Exit 0** means reporting completed, including when a policy found a contradiction. **Exit 2** indicates usage, input or configuration problems. **Exit 3** signals an operational failure. Check for a report even on exit 3. A missing worker can still leave a useful JSON explanation.

## 4. Try the local flow without executing contributor code

Use Python 3.12+, Git and uv from the trusted ProofGate checkout. Dependency installation requires a compatible cache or package index access. The first example validates a synthetic record included in the repository.

```sh
uv sync --locked --no-dev
uv run --no-sync python -m proofgate.cli validate examples/observation.json
```

Expected output is `Valid observation (completed, 1 tests)`. This checks the format of one observation. It does not verify a PR.

For a real comparison, replace `/path/to/clone`, `TARGET_SHA` and `HEAD_SHA` with the local clone and full commit IDs. Use the actual PR title. Choose fresh output paths for each comparison.

```sh
uv run --no-sync python -m proofgate.cli classify --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --title "fix: return zero for empty input"
uv run --no-sync python -m proofgate.cli verify --dry-run --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --title "fix: return zero for empty input" --output plan.json
uv run --no-sync python -m proofgate.cli verify --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --title "fix: return zero for empty input" --output result.json
uv run --no-sync python -m proofgate.cli report result.json --format markdown
```

Inspect `plan.json` before verification. It records the planned cells and selectors without opening a worker or issuing a verdict. The third command deliberately omits the worker. Expect exit 3 for a change requiring execution. Run the final command if `result.json` was created for this comparison.

## 5. Where tests run and what stays isolated

The current backend is **diskless QEMU/KVM**. The original design described Docker. The active controller has no Docker dependency, remote worker transport or host execution fallback. Windows can handle local planning, reporting and analysis. Live replay requires running the controller on an approved disposable x86-64 Linux KVM worker.

The operator supplies a reviewed kernel and an offline guest filesystem containing the runner, toolchain and dependencies. The bundle builder records boot artifact hashes. On that Linux machine, `proofgate doctor` checks prerequisites without booting a VM. Supplying `--worker /trusted/proofgate-worker` to the verification command selects a local prepared bundle.

Each observation gets a fresh guest with a read-only request, networking disabled and no host project mounts. The design limits CPU, memory, processes, workspace, time and output. The guest must receive no credentials or host sockets. The controller validates bounded structured responses. These controls still need live isolation and cleanup testing before use with hostile public workloads.

| Adapter | Supported scope | Important limit |
| --- | --- | --- |
| `pytest` | Default Python adapter, conventional tests under `tests/`, Python test definition comparison and candidate coverage | Some collection and import failures can surface as infrastructure failures. |
| `jest` | CommonJS `*.test.js` and `*.spec.js`, matcher failures and changed statement coverage | Existing test edits require review. Custom transforms, JSX and TypeScript are outside the supported layout. |
| `go` | Single-module projects with `*_test.go` and an offline toolchain | Generic failures lack assertion attribution. Changed-line coverage is unavailable. Bug-fix and feature verification are limited. |

## 6. How GitHub and ProofGate Bench fit in

**GitHub review.** The advisory workflow checks out the trusted target revision and fetches comparison objects. The composite action passes the commit IDs and PR title to the controller and writes Markdown to the job summary. It currently provisions no VM, so execution-dependent jobs can exit 3. The integration still needs a live fork test. Keep it outside required branch checks. There is no automatic merge, close, labeling or privileged comment publication.

**Historical research.** ProofGate Bench asks how often strict and class-aware policies would have requested more evidence for the same historically merged changes. A merge records a maintainer decision. It cannot establish correctness or whether a contributor used AI.

| Stage | Input and output |
| --- | --- |
| `bench collect` | Retrieve public PR metadata for an approved repository and date window. Preserve retrieval failures. |
| Review | Confirm historical target and head commits, record exclusions and prepare a population profile with a seed, sample size per stratum and reviewed candidates. Collection output needs this review before sampling. |
| `bench sample` | Draw a reproducible sample within repository and stratum. Save the selected rows as a JSON Lines manifest. |
| `bench replay` | Use local clones and the same verification flow. Store attempts in SQLite and resume interrupted work with `--resume`. Keep different worker or implementation profiles in separate campaigns. |
| `bench analyze` | Export paired verdicts to CSV and summaries to JSON. Inspect exclusions, pending attempts, uncertainty and timing alongside the counts. |
| Annotation | Generate blinded review sheets with `bench annotation-template` and compare independent and adjudicated labels with `bench score-annotations`. |

The proposed pilot covers two Python repositories and 40–60 attempted PRs, including changes without tests. For each policy, report all five verdict counts. The share receiving `NO_EVIDENCE` or `CONTRADICTED` among terminal results estimates apparent review burden. Show inconclusive cases separately and account for pending and excluded records. **No historical pilot results are available.**

## 7. Implementation map and remaining milestones

| Responsibility | Repository location |
| --- | --- |
| Commands and validated data contracts | `src/proofgate/cli.py`, `models.py`, `schemas/` |
| Git comparison, profile and classification | `src/proofgate/git.py`, `config.py`, `classifier.py` |
| Snapshot planning, replay orchestration and reporting | `src/proofgate/replay.py`, `verification.py` |
| VM lifecycle and guest runners | `src/proofgate/sandbox/`, `worker/` |
| Verdicts and suggested reviewer actions | `src/proofgate/policy.py` |
| Study data and analysis | `src/proofgate/metadata.py`, `bench.py`, `statistics.py`, `annotations.py` |
| GitHub automation | `action.yml`, `.github/workflows/` |

The repository contains code across phases P0–P8. Acceptance still depends on the following work, in order.

1. **Validate isolation and replay (P2–P4).** Start with synthetic fixtures on an approved disposable worker. Confirm offline operation, timeout cleanup, malformed-output handling, assertion transitions and coverage. Improve runner error reporting and check adapter parity.
2. **Exercise advisory CI (P5).** Test same-repository and fork PRs in a disposable GitHub repository. Verify permissions and behavior when execution is unavailable. Any future required check needs independently trusted evidence.
3. **Run the pilot (P6–P7).** Screen repositories, freeze the study rules, record actual failures and cost, and reproduce the analysis from saved observations before expanding the sample.
4. **Complete release review (P8).** Verify clean installation, security review and hosted release automation. Alpha packaging exists. Production readiness remains open.

**Local verification for this guide.** Ruff lint, formatting and mypy each exited 0. The Windows `uv run pytest -q` launcher exited 1 before collection. Running `.venv\Scripts\python.exe -m pytest -q` exited 0 with 64 passed, three live VM tests skipped and a cache-write warning. The example observation validated successfully. These checks cover local behavior only.

The [source specification and research references](../../PROJECT_SPEC.md), [phase log](../implementation-status.md), [worker setup](../sandbox.md) and [annotation codebook](../annotation-codebook.md) provide supporting detail.
