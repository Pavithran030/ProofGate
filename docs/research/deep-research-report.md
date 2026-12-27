# ProofGate Deep Research Report: Novelty, Prior Art, Developer Need, Risks, and Next-Stage Roadmap

## Executive assessment

This report treats the uploaded `../project-guide.md` as the authoritative description of **ProofGate 0.1.0a1 at commit `b4ed3c9`, dated December 17, 2026**, but **not** as evidence that the implementation is production-ready. According to the guide, ProofGate reconstructs four code/test combinations—BB, HH, HB, and BH—between the merge base and PR head; repeats observations three times; tracks per-test identities and assertion transitions; retains original tests even when a contributor edits or deletes them; applies strict and class-aware policies; uses provisional changed-line coverage for features; records integrity/review flags; reads policy configuration from a trusted target revision; produces advisory JSON/Markdown; and is designed to execute contributor code inside fresh, offline, diskless QEMU/KVM guests. The guide explicitly says that live isolation, GitHub fork integration, the historical pilot, and release review remain unvalidated, and that guest-produced evidence is currently considered untrusted. fileciteturn0file0

My central conclusion is that **ProofGate's individual mechanisms are mostly not novel in isolation**. Cross-version execution, regression testing, progression testing, test transplantation, fail-to-pass/pass-to-pass evaluation, repeated execution for flakiness, patch coverage, isolated CI execution, test selection, and policy gates all have substantial prior art. In particular, a 2007 ESEC/FSE paper on *Differential Testing* explicitly argued that testing a modified system with the old suite is insufficient and that the old system should also be tested with a suite characterizing the new system—the conceptual foundation of ProofGate's HB and BH directions. citeturn157232view0 SWE-bench likewise formalized `FAIL_TO_PASS` tests as evidence that a patch resolves a problem and `PASS_TO_PASS` tests as evidence that it preserves expected behavior. citeturn157232view2turn970630search23

The more promising novelty lies in the **particular integration and review semantics**: taking contributor-authored PR tests, preserving the target's original suite independently of contributor edits or deletions, comparing identifiable tests across four revision combinations, requiring stable assertion-level behavioral transitions, interpreting evidence differently for bug fixes/features/refactors/test-only changes, anchoring policy/configuration to the trusted target, and packaging all of this as an adversarially-aware PR evidence gate rather than as a benchmark or test-generation system. I found substantial adjacent work, but I did **not** find a directly equivalent published or mainstream commercial system combining all of these elements in the same PR-verification workflow. That is evidence of product/research differentiation, **not evidence that ProofGate is the first system of its kind**, and it is not enough to establish patentability.

The highest-value next step is therefore **not adding more review features indiscriminately**. ProofGate should become a narrowly defined **behavioral evidence layer for pull requests**: “show me that the submitted tests distinguish the proposed behavior from the previous behavior, while independently proving that preserved behavior still works.” That role is complementary to AI reviewers, coverage services, mutation testing, static analysis, and predictive test selection rather than a replacement for them.

A successful next stage should concentrate on three outcomes: making the evidence trustworthy, reducing the current worst-case 12-fresh-VM cost, and validating whether ProofGate catches materially useful problems at an acceptable false-positive and latency rate. Until those are demonstrated, the project's strongest claims should remain “experimental evidence gate” rather than “verification system.”

## Prior art, competitors, and feature-level novelty

### The conceptual foundation is established prior art

ProofGate's central 2×2 reasoning has deep precedent. The 2007 differential-testing work describes two software versions, \(S\) and \(S'\), and two corresponding test suites, and explicitly argues for both regression testing—old tests against the new version—and “progression” testing—new-version tests against the old version. The paper classifies old tests that no longer pass as regressed behavior and new-version tests that fail on the old system as progressed behavior. That maps closely to ProofGate's conceptual use of **HB** and **BH**, although ProofGate applies contributor-maintained PR tests rather than primarily automatically generated characterization tests. citeturn157232view0

Test transplantation is also established. Research on JavaScript engines defined test transplantation as executing one implementation's regression suite against another implementation and found real defects with it. citeturn993862search8 More recent regression research transplanted bug-fix regression tests backward through repository history and explicitly identified “transplanted test compilability” and “runnability” as practical barriers. That work found test compatibility degrades as tests are moved farther across history because APIs, dependencies, and project structure evolve. citeturn157232view1 These findings are directly relevant to ProofGate's BH cell: a BH import or compile failure is not equivalent to behavioral contradiction, because incompatibility can simply mean the new test cannot execute against the older program structure.

SWE-bench provides another very close conceptual neighbor. Its evaluation separates tests that should move from failure to pass (`FAIL_TO_PASS`) from previously passing tests that should continue passing (`PASS_TO_PASS`), and considers a task solved only when both sets pass on the proposed solution. citeturn157232view2turn970630search23 ProofGate's bug-fix policy is therefore best positioned as a **review-time generalization and integrity-hardening of this evidence structure**, not as the invention of fail-to-pass validation.

Cross-version regression testing itself is well established. An ISSTA study tested consecutive Java-library versions and found behavioral backward incompatibilities by replaying tests across versions, while Microsoft's differential regression testing for REST APIs compares versions to detect breaking changes in both specifications and services. citeturn993862search3turn993862search4

### Feature comparison matrix

Status terminology in this table is deliberately conservative: **Confirmed** means directly documented by the cited source; **Absent** means the source's documented model materially differs; **Unknown** means I did not find primary documentation sufficient to establish the capability; **Inferred** means the conclusion follows from documented architecture but is not explicitly claimed.

| Capability | ProofGate | Closest prior art / products | Assessment |
|---|---|---|---|
| Old code + old tests baseline, BB | **Confirmed** in guide. fileciteturn0file0 | Conventional regression baseline; SWE-bench derives baseline test status. citeturn157232view2 | **Not novel individually.** |
| New code + new tests, HH | **Confirmed.** fileciteturn0file0 | Normal CI behavior; essentially universal. | **Not novel.** |
| New code + original tests, HB | **Confirmed.** fileciteturn0file0 | Traditional regression testing and differential testing explicitly cover old tests on new code. citeturn157232view0 | **Not novel.** |
| Original code + new/changed tests, BH | **Confirmed.** fileciteturn0file0 | 2007 “progression” testing; SWE-bench fail-to-pass concept; test transplantation research. citeturn157232view0turn157232view1turn157232view2 | **Not novel as a concept; differentiated as contributor-test PR evidence.** |
| Four-cell BB/HH/HB/BH PR evidence model | **Confirmed.** fileciteturn0file0 | Differential testing conceptually has both directions, though its original implementation emphasized generated characterization suites. citeturn157232view0 | **Moderate integration differentiation; weak claim to fundamental algorithmic novelty.** |
| Per-test identity across revisions | **Confirmed.** fileciteturn0file0 | SWE-bench grades named tests; modern test tooling tracks test identities. citeturn970630search23 | **Not novel alone.** Potentially useful combined with integrity semantics. |
| Stable assertion-fail → pass transition | **Confirmed for bug-fix evidence.** fileciteturn0file0 | Fail-to-pass evaluation is established in SWE-bench. citeturn970630search4turn157232view2 | **Not novel alone.** Assertion-type filtering is a narrower product distinction. |
| Original-test regression detection despite test deletion/edit | **Confirmed.** fileciteturn0file0 | HB regression testing naturally permits this if the old suite is retained; test-deletion research shows deletion is common and can reduce coverage/mutation quality. citeturn926784search6 | **Strong product differentiation; underlying mechanism is prior art.** |
| Detection of test edits/helpers/deletions as integrity flags | **Confirmed.** fileciteturn0file0 | General review tools analyze changed tests; I found no strong primary evidence of a mainstream tool enforcing ProofGate-equivalent cross-revision integrity semantics. | **Potentially differentiated combination.** |
| Three execution repeats | **Confirmed.** fileciteturn0file0 | Rerun-based flaky-test detection is standard and can require many more than three executions. citeturn926784search4turn970630search27 | **Not novel; three is a pragmatic heuristic, not strong statistical assurance.** |
| Alternating execution order between repeats | **Confirmed.** fileciteturn0file0 | Flaky-test research explicitly studies order dependence and techniques such as iDFlakies alter execution orders. citeturn926784search4 | **Not novel; good defensive engineering.** |
| Class-aware BUGFIX / FEATURE / REFACTOR / TEST_ONLY policies | **Confirmed.** fileciteturn0file0 | General quality gates are configurable; Sonar distinguishes conditions on new code. citeturn948316search1turn948316search17 | **Potential research/product differentiation in semantic evidence requirements.** |
| Strict alternative policy evaluated on identical observations | **Confirmed.** fileciteturn0file0 | A/B policy comparisons are common in research; no direct equivalent found among reviewed PR products. | **Moderately differentiated methodology.** |
| 60% changed executable line coverage for features | **Confirmed and explicitly provisional.** fileciteturn0file0 | Codecov exposes patch coverage; Sonar quality gates commonly gate new-code coverage and has documented an 80% AI-code example. citeturn948316search47turn948316search9 | **Not novel. Threshold currently weakly justified.** |
| Trusted config taken from target rather than PR head | **Confirmed.** fileciteturn0file0 | Supply-chain guidance recommends keeping mandatory pipeline definitions outside contributor control and avoiding privileged execution of untrusted PR code. citeturn970630search0turn113370search2 | **Not novel security practice; highly important differentiation from head-controlled review instructions.** |
| Fresh offline VM per observation | **Design confirmed; live validation pending.** fileciteturn0file0 | Ephemeral execution is established CI-security practice; Firecracker and gVisor are designed for isolated/untrusted workloads. citeturn113370search0turn113370search6turn113370search10 | **Not novel; current QEMU implementation may trade performance for broad compatibility.** |
| Guest evidence explicitly marked untrusted | **Confirmed.** fileciteturn0file0 | Security models generally assume untrusted workloads may lie or be compromised; sandboxing protects the host rather than proving semantic truth. | **Good threat-model clarity; not a standalone innovation.** |
| Historical paired benchmark comparing policies | **Implemented/planned; no pilot results.** fileciteturn0file0 | Policy benchmark methodology is standard empirical SE practice. | **Research contribution depends entirely on study design/results.** |
| Automated test generation | **Absent from guide's core design.** fileciteturn0file0 | Qodo can generate tests; ICSE 2026 ChaCo generates tests targeted at uncovered PR lines. citeturn976678search3turn157232view3 | **Correctly absent from MVP.** |
| AI semantic code review | **Absent.** fileciteturn0file0 | GitHub Copilot, CodeRabbit and Qodo provide AI PR analysis. citeturn736346search0turn976678search17turn976678search25 | **Do not compete directly.** |
| Predictive regression-test selection | **Absent.** | Develocity and Launchable select tests using change/history models to shorten feedback cycles. citeturn948316search0turn948316search5 | **Important future optimization layer.** |
| Mutation-based semantic-strength measurement | **Absent.** | PIT and the mutation-testing literature measure whether tests detect injected faults. citeturn736346search13turn926784search0 | **High-value future addition.** |

The largest novelty risk is therefore conceptual overclaiming. “We run old and new tests against old and new code” is **not** a defensible novelty statement because prior differential-testing work explicitly covers both directions. citeturn157232view0 “We require a failing test before a bug fix and require previously passing behavior to remain passing” is also established by modern benchmark practice. citeturn157232view2

A more defensible research claim would be:

> **ProofGate studies whether pull-request tests can serve as tamper-resistant behavioral evidence when evaluated bidirectionally across revisions, with preserved original-suite evidence, per-test comparability, repeated observations, and change-class-specific acceptance policies.**

That formulation emphasizes the **review protocol** rather than claiming invention of differential regression testing.

### Direct and adjacent commercial competition

ProofGate's most important commercial competitors are not exact equivalents; they compete for the same **PR quality-gate budget and reviewer attention**.

GitHub Copilot code review performs automatic or requested PR review, can vary review effort, can use repository instructions, skills and MCP context, and can now be configured to produce approving reviews. GitHub explicitly advises human review of Copilot-generated changes. citeturn736346search0turn736346search1turn736346search4 Importantly for ProofGate's positioning, Copilot's code-review instructions and skills can come from the **head branch** being reviewed. citeturn736346search6 ProofGate's target-controlled policy is therefore meaningfully different: the proposed change cannot redefine its own verification policy according to the guide. fileciteturn0file0

Qodo focuses on context-aware, multi-agent PR review, organizational review standards, cross-repository context, missing-test analysis and test generation. citeturn976678search0turn976678search25turn976678search3 CodeRabbit similarly provides AI PR review and, as of late 2026, has moved toward **agentic application testing**: its new Verify product derives scenarios from PR commits, source code, tests and documentation and runs a PR application test workflow. citeturn976678search33turn976678search35 This development matters strategically: “AI reviewer plus sandboxed execution” is becoming commercially crowded. ProofGate should not position itself merely as “a safer AI PR reviewer.”

Codecov and SonarQube already occupy the changed-code coverage/quality-gate space. Codecov exposes patch-specific coverage status, while Sonar applies quality conditions to new code. citeturn948316search36turn948316search47turn948316search1 A 60% feature-line threshold therefore cannot be the differentiator.

Develocity and Launchable address a different but highly relevant pain point: reducing regression-test cost. Develocity's Predictive Test Selection uses code-change and historical test data, always selects recently new/changed/failed/flaky tests, exposes fast/standard/conservative profiles, and recommends running remaining tests later to retain comprehensive validation. citeturn948316search0 Launchable similarly predicts which tests are likely to fail and selects subsets to shorten feedback. citeturn948316search5turn948316search15 ProofGate's current up-to-12-fresh-VM design should eventually borrow this **progressive evidence** philosophy while preserving correctness-critical cells.

Mutation-testing systems such as PIT attack another weakness in ProofGate's current feature policy: execution coverage says a line ran, not that an assertion meaningfully constrained it. PIT explicitly treats mutation testing as a stronger test-quality technique, although it is computationally expensive. citeturn736346search13turn736346search14 Research has likewise found stronger fault revelation from mutation criteria than ordinary statement/branch coverage in controlled experiments. citeturn926784search0turn926784search1

### Novelty verdict

| Claim | Evidence-based verdict |
|---|---|
| Four revision/test execution cells are fundamentally new | **No. Prior art substantially anticipates the concept.** citeturn157232view0 |
| Fail-before/pass-after evidence for bug fixes is new | **No. Closely aligned with SWE-bench and regression-test practice.** citeturn157232view2 |
| Replaying old tests on new code to catch regressions despite changed/deleted tests is new | **No as a mechanism; potentially differentiated as an explicit PR-integrity policy.** |
| Repeating tests three times to detect flakiness is new | **No.** Rerun-based flaky detection is an established field. citeturn926784search4 |
| Patch/changed-line coverage gate is new | **No.** citeturn948316search47turn948316search1 |
| Disposable VM isolation for untrusted CI is new | **No.** citeturn113370search6turn113370search10 |
| Target-controlled policy that the PR cannot weaken is new | **Probably not as a security principle**, but it is a strong product-design choice. |
| Combining trusted policy, bidirectional behavioral evidence, original-test preservation, test identity, repeated observations and class-aware verdict semantics | **Potentially distinctive. I found no direct equivalent in the researched tools, but absence of discovery is not proof of novelty.** |
| Patentability | **Unknown.** Patentability depends on jurisdiction, claim construction, prior patents, filing history and obviousness analysis. This research is not a patent search or legal opinion. |
| Publishable research novelty | **Plausible if framed around evidence integrity and validated empirically; weak if framed simply as four-way test execution.** |

## Developer problems ProofGate can realistically solve

The opportunity is real because software teams increasingly produce more code while continuing to struggle with trust, testing cost, flaky signals and review burden. Stack Overflow's 2025 survey received more than 49,000 responses, and its analysis reported that developers increasingly use AI development tools while still expressing substantial concern about output reliability. citeturn277732search2 Its developer-productivity analysis reports that 66% identify “almost right, but not quite” AI output as a major frustration and 45% say debugging AI-generated code can take longer than writing it themselves. citeturn277732search3

DORA's research likewise describes a trust problem. Its 2025 reporting found near-universal AI use among surveyed technology professionals while only a minority expressed high trust; DORA argues that fast, high-quality feedback loops and automated testing become more important as AI increases code-generation throughput. citeturn277732search5 Earlier DORA work found that increased AI adoption could improve individual productivity while simultaneously harming delivery stability when larger volumes of code reached the delivery pipeline without equivalent improvements in safeguards. citeturn277732search4

ProofGate is therefore most valuable where the reviewer's question is **not “does CI pass?” but “what does this passing CI actually prove?”**

| Developer constituency | Important pain | ProofGate relevance | Priority |
|---|---|---|---|
| Individual contributor | Fast feedback; knowing whether a test actually reproduces the issue; avoiding CI round trips | BH can show “your new test does/doesn't distinguish the old implementation.” | **Very high** |
| Maintainer | Detect deleted/rewritten regression tests; understand whether a patch preserves old behavior | HB using the trusted original suite is directly valuable. | **Very high** |
| AI-agent user | Generated code and generated tests may mutually agree while both misunderstand requirements | Cross-revision evidence reduces one form of self-consistent false confidence. It does **not** prove requirements correctness. | **Very high** |
| Team lead | Standardize review evidence without relying entirely on reviewer intuition | Class-aware policy and structured reports can provide a consistent vocabulary. | **High** |
| CI/platform team | Feedback latency and compute cost | Current 12-VM worst case is a concern; execution optimization is mandatory before scale. | **High** |
| Security team | Running untrusted fork code without leaking secrets or poisoning runners | Offline fresh guests and target-owned configuration fit current CI-security guidance. citeturn113370search2turn970630search0 | **Very high if isolation validates** |
| Large monorepo team | Regression-suite duration | Current architecture lacks predictive selection / cache reuse. Develocity and Launchable show the competitive baseline for this problem. citeturn948316search0turn948316search5 | **Current weakness** |
| Reviewer | Understanding intended breaking changes | Current “original regression = contradiction” can overstate problems unless explicit compatibility contracts exist. | **Critical policy gap** |

The strongest workflow optimization opportunity is to turn ProofGate from a **post-hoc gate** into an **evidence feedback loop**. Before opening a PR—or immediately after the first push—the contributor should be able to learn:

**Bug fix:** “Your new test passes on both revisions; it doesn't demonstrate the claimed bug.”  
**Feature:** “Your new tests execute these changed behaviors, but these three changed branches remain behaviorally unconstrained.”  
**Refactor:** “Original behavioral evidence remains stable; no new distinguishing test is required.”  
**Breaking change:** “Three original tests fail, but the PR declares these APIs intentionally incompatible; reviewer approval is required.”  
**Flaky evidence:** “The decisive test produced 2 pass / 1 fail under identical revision inputs; do not use it as merge evidence.”

That is a much more useful developer product than a final `VERIFIED/CONTRADICTED` badge.

## Technical limitations and failure modes

### The semantic-oracle problem remains unsolved

ProofGate can establish that a test distinguishes revisions. It cannot establish that the **new behavior is correct**. A contributor can write:

```python
assert calculate_tax(...) == 123456
```

and, if that arbitrary value happens to fail before and pass after, BH→HH can look excellent. The guide correctly acknowledges that a reviewer must still determine whether the new behavior is actually desirable. fileciteturn0file0

This is the deepest limitation and must remain visible in product language. ProofGate verifies **behavioral evidence consistency**, not specification correctness.

Coverage has the same limitation. Research has repeatedly questioned simple statement coverage as a proxy for test strength; mutation-based measures generally provide stronger evidence of fault revelation than raw statement or branch coverage. citeturn926784search0turn926784search1 This makes the current 60% changed-line feature threshold suitable only as a temporary heuristic, exactly as the guide currently labels it. fileciteturn0file0

### Three repeats are useful but statistically weak

Three repetitions can catch obvious nondeterminism, but absence of variation over three runs says little about a test whose failure probability is 1%, 5% or even 10%. Flaky-test literature reports that some flakes require hundreds or thousands of reruns to manifest, making exhaustive rerunning prohibitively expensive. citeturn926784search4

ProofGate should therefore interpret “three consistent repeats” as **observed stability**, not “non-flaky.” A future report should say something like `STABLE_IN_3_OBSERVATIONS`, preserving the number and environment fingerprint.

A better policy is adaptive repetition: run the decisive candidate three times initially, increase to 10 or 20 only when there are historical flaky signals, timing variance, order sensitivity or conflicting evidence. This minimizes cost without overstating certainty.

### Test transplantation can fail for structural reasons

BH may fail because the head test references an API, fixture, helper or dependency introduced by the PR, not because the old implementation lacks the intended behavior. Regression-transplant research specifically identifies test compilability and runnability as major limitations when tests are moved across revisions. citeturn157232view1

ProofGate therefore needs a more expressive BH taxonomy:

`ASSERTION_DIFFERENCE` should count as behavioral evidence.

`SYMBOL_MISSING`, `IMPORT_INCOMPATIBLE`, `FIXTURE_UNAVAILABLE`, `DEPENDENCY_INCOMPATIBLE`, `TEST_HARNESS_CHANGED`, and `ENVIRONMENT_FAILURE` should be explicitly separated and normally remain **inconclusive**, not treated as a distinguishing behavioral failure.

### Intended breaking changes require first-class support

An original test failing in HB is often a regression, but sometimes it is precisely the goal: API removal, migration, security hardening, changed validation rules, changed serialization semantics, dependency upgrades or major-version behavior changes.

ProofGate needs an explicit **compatibility contract** rather than inferring intent from title prefixes alone. This should be target-owned policy with contributor declarations:

```yaml
compatibility:
  default: preserve
  allow_breaking_change:
    requires:
      - owner_approval
      - migration_note
      - changelog_entry
```

The contributor can propose that a failure is intentional, but cannot self-authorize the exception.

### Merge-base evidence is not integration evidence

The current guide intentionally compares merge base \(B\) with head \(H\), which isolates the PR's own changes. fileciteturn0file0 That is useful for causal attribution, but it does **not** establish that the PR works against the latest target revision when the target branch has advanced.

The correct next architecture should distinguish two questions:

**Change evidence:** \(B \leftrightarrow H\), answering “what did this PR itself change?”

**Integration evidence:** \(T_{\text{latest}} + \text{PR}\), answering “does this exact candidate merge cleanly and behave correctly against today's target?”

Those should be separate report sections, not silently conflated.

### Dependency and environment drift can invalidate comparison

If BB, BH, HB and HH are not run against sufficiently equivalent dependency/toolchain environments, behavioral differences can come from environment drift rather than source changes. Reproducibility research and test-transplant work both identify dependency/build reproducibility as a practical obstacle to historical execution. citeturn157232view1

ProofGate should include a **reproducibility envelope** in every observation: guest image digest, kernel digest, package lock digest, runtime version, locale/timezone, CPU architecture, environment-variable allowlist, random seed, and relevant test-runner version.

### Evidence fabrication is currently a major security boundary

The guide explicitly marks guest evidence as untrusted because the guest can fabricate plausible structured results. fileciteturn0file0 That is an important unresolved problem. VM isolation protects the **host** from malicious code; it does not automatically protect the **verifier** from a malicious guest claiming tests passed.

This should become the most important P0 architecture issue.

The controller, not guest code, should own as much evidence generation as possible. At minimum:

1. The host/controller creates immutable snapshots and manifests.
2. The guest receives only data and an execution request.
3. The controller owns wall-clock timing, exit status and guest lifecycle.
4. Test results are transported over a narrow, authenticated channel.
5. The guest cannot choose its own adapter schema.
6. Result records bind revision digest, test-manifest digest, config digest, guest-image digest and invocation nonce.
7. Where feasible, the trusted harness executes outside the contributor workspace and parses raw test-runner output itself.
8. Contributor code must not be able to rewrite the runner, adapter or result transport.

Fresh disposable isolation is consistent with GitHub's guidance, which warns that persistent self-hosted runners executing untrusted code can be compromised and recommends ephemeral designs. citeturn113370search0turn113370search2 Firecracker's design is specifically optimized for fast, minimal microVM isolation, while gVisor provides a different sandboxing tradeoff for untrusted workloads. citeturn113370search6turn113370search10 ProofGate should benchmark QEMU/KVM against Firecracker and gVisor instead of assuming one backend is universally optimal.

## Recommended next-stage product and architecture

### Product definition

The next release should be positioned as:

> **ProofGate is an independent behavioral-evidence gate for pull requests. It checks whether changed tests actually distinguish the proposed behavior, whether the trusted original suite still works, and whether the evidence is stable and reviewable.**

Do **not** position it as:

“AI code reviewer,”  
“formal verification,”  
“proof that the implementation is correct,”  
“replacement for CI,”  
“replacement for mutation testing,” or  
“automatic merge authority.”

Those markets either create inaccurate expectations or put the project directly against much larger platforms.

### P0: make the evidence trustworthy and usable

P0 should be the smallest release that can support a real public pilot.

| P0 deliverable | Required behavior | Acceptance criterion |
|---|---|---|
| Live isolation validation | Host survives malicious/timeout/OOM/fork-bomb/output-flood fixtures; no network or credential access | 100% synthetic adversarial fixtures contained; teardown verified; no residual guest state |
| Trusted runner/result boundary | Contributor cannot replace adapter, report writer or result schema | Red-team fixture attempting result forgery is detected or prevented |
| GitHub fork workflow | Fork PR can be analyzed without privileged token exposure | End-to-end fork test in disposable repository; read-only/no-secret execution confirmed |
| Python/pytest production path | Clearly defined supported subset | ≥95% successful replay on a curated compatibility corpus of representative pytest projects |
| Evidence taxonomy | Distinguish assertion failure from import/build/harness failure | 100% classification accuracy on hand-labeled synthetic cases |
| Integration evidence | Add latest-target replay alongside merge-base causal replay | Report independently labels PR-change evidence and current-target integration evidence |
| Explicit breaking-change contract | Allow policy-mediated intentional incompatibility | No HB regression can be silently ignored; authorized break is visible in report |
| Adaptive execution | Avoid 12 VM boots when evidence is already decisive | Median verification cost substantially below fixed 12-run baseline without reducing decisive-case detection in benchmark |
| Human-readable PR summary | Reviewer understands “why” in seconds | User study: ≥80% of reviewers correctly interpret verdict/reason without reading raw JSON |

P0 should remain **Python + pytest only** for production claims. Jest and Go support should remain experimental until parity is measured rather than merely implemented. The guide already documents material limitations for both adapters. fileciteturn0file0

### P1: make ProofGate useful to developers before merge

P1 should improve test quality, debugging and speed rather than expand into generic AI review.

**Evidence graph.** For each decisive test, show:

`test → changed symbol → changed lines/branches → B outcome → H outcome → stability → policy implication`.

This turns ProofGate from a verdict engine into a debugging instrument.

**Failure minimization.** When BH distinguishes behavior, attempt safe selector reduction or test isolation so the reviewer sees the minimal failing candidate. Do not rewrite the test automatically in P1.

**Historical flake intelligence.** Use previous runs to assign a flake-risk score. Develocity already demonstrates the value of tracking recently flaky tests and adjusting test selection accordingly. citeturn948316search0

**Semantic-strength probe.** For feature changes, replace “60% line coverage = enough” with a staged measure:

`changed-line coverage` + `branch coverage where available` + `targeted mutation probe`.

Mutation should only affect changed or directly dependent code to avoid PIT-style full-suite cost. PIT's own documentation warns that mutation testing can be computationally expensive. citeturn736346search14

**Developer preflight.** `proofgate preflight` should run locally or in an ordinary trusted CI context and answer whether a PR *appears capable* of satisfying the evidence policy before expensive isolation is launched.

**Test-debt recommendations.** If a feature has uncovered changed behavior, point to the uncovered branch/symbol rather than simply rejecting the PR. ICSE 2026's ChaCo demonstrates the practical value of targeting exactly the changed PR lines left uncovered and shows that PR-specific test augmentation can produce developer-acceptable tests. citeturn157232view3 ProofGate should initially recommend the gap and allow external agents/tools to generate the test rather than becoming a test generator itself.

### P2: scale and research differentiation

P2 is where broader language and enterprise support belongs.

Add adapter contracts based on a common protocol:

```text
discover()
stable_identity()
execute(selector, revision)
classify_failure()
coverage()
dependency_fingerprint()
```

Then validate adapters independently for pytest, Jest/Vitest, Go, JUnit, and eventually Rust/Cargo.

Introduce a backend abstraction for QEMU/KVM, Firecracker and gVisor, measuring boot latency, isolation strength, compatibility and cost. Firecracker is explicitly designed to combine VM isolation with lower overhead than traditional VM designs, while gVisor targets secure execution of untrusted applications through an application-kernel architecture. citeturn113370search6turn113370search31

Add selective execution only after establishing a full-suite oracle. Develocity's approach offers a useful product lesson: optimize early feedback by selecting relevant tests, but still execute the remainder later in the lifecycle for comprehensive validation. citeturn948316search0 ProofGate can similarly have a **fast evidence pass** and **full evidence pass**.

Do not make an LLM mandatory for verdict generation. AI can explain a result, map a failure to a requirement, or suggest a test, but the core verdict should remain deterministic and reproducible. That is one of ProofGate's strongest potential differentiators in a market increasingly dominated by probabilistic AI reviewers.

## Validation, benchmark design, milestones, and go/no-go criteria

### Benchmark strategy

The existing planned historical pilot of two Python repositories and roughly 40–60 attempted PRs is useful as a smoke test, but far too small for strong product or research conclusions. The guide correctly says no historical pilot results currently exist. fileciteturn0file0

The validation program should have four datasets.

| Dataset | Purpose | Suggested scale |
|---|---|---:|
| Synthetic adversarial fixtures | Validate policy semantics, guest attacks, edited/deleted tests, flaky tests, dependency changes | 100–200 cases |
| Curated known bug-fix corpus | Measure fail-to-pass detection and regression preservation | 200–500 changes |
| Historical real PRs | Estimate review burden and false-positive categories | ≥500 PRs across ≥10 repositories |
| Prospective maintainer pilot | Measure actual usefulness, latency and reviewer actions | ≥100 live PRs |

The benchmark must compare ProofGate against meaningful baselines:

**Baseline A:** normal `HH` CI only.  
**Baseline B:** `HH + HB`.  
**Baseline C:** patch-coverage gate.  
**Baseline D:** `HH + HB + BH`, no repeats.  
**Baseline E:** full ProofGate policy.  
**Baseline F:** targeted mutation-on-diff where feasible.

The key research question is not “How often does ProofGate reject a PR?” It is:

> **What additional actionable defects or evidence gaps does each incremental mechanism detect relative to its compute cost and reviewer burden?**

Report:

| Metric | Why it matters |
|---|---|
| Additional actionable findings over HH | Primary benefit |
| Confirmed regressions caught by HB | Value of original-suite preservation |
| Valid behavioral distinctions caught by BH | Value of progression evidence |
| BH incompatibility rate | Practical transplantation limitation |
| False contradiction rate | Reviewer trust |
| Inconclusive rate | Usability |
| Flake-induced verdict changes | Stability |
| Median / p95 wall time | Developer feedback speed |
| VM boots per PR | Compute efficiency |
| CPU-minutes / PR | Infrastructure cost |
| Reviewer override rate | Policy calibration |
| Maintainer “useful finding” rate | Product value |
| Test-strength improvement after feedback | Developer-quality impact |
| Escape defects | Long-term outcome |

Regression-test selection research has repeatedly emphasized the trade-off between execution savings and fault detection, and CI research highlights both cloud cost and the trust damage caused by flaky failures. citeturn970630search60turn970630search1 ProofGate's optimization benchmark should use the same framing.

### Small-team milestones

A realistic small-team roadmap is approximately:

| Stage | Scope | Exit condition |
|---|---|---|
| **P0-A** | Sandbox + evidence-channel hardening | Adversarial isolation suite passes |
| **P0-B** | Pytest replay taxonomy + fork CI | First external repo runs end-to-end |
| **P0-C** | Integration replay + breaking-change semantics | Review report handles current-target conflicts correctly |
| **P1-A** | Evidence graph + preflight | Developers can diagnose failed evidence without raw logs |
| **P1-B** | Adaptive repeats + changed-code mutation probe | Compute substantially reduced while detection remains stable |
| **P1-C** | ≥500-PR retrospective benchmark | Statistically useful comparison versus HH/HB baselines |
| **P2-A** | Prospective pilot | Maintainers voluntarily keep ProofGate enabled |
| **P2-B** | Additional adapters/backends | Only after Python results justify expansion |

For a genuinely small engineering/research team, these should be treated as **sequential evidence gates**, not calendar promises. Expansion should stop if the preceding stage does not demonstrate sufficient benefit.

### Go/no-go criteria

A **go** decision for a broader beta would require all of the following:

1. Live untrusted-code isolation is independently reviewed and passes adversarial fixtures.
2. Evidence fabrication from the guest cannot trivially cause `VERIFIED`.
3. A real GitHub fork workflow works without privileged secrets in the untrusted execution context, consistent with current GitHub and OWASP guidance. citeturn970630search12turn970630search0
4. On historical or prospective PRs, ProofGate detects a meaningful class of actionable issues that HH CI alone misses.
5. Reviewer false-positive burden is low enough that maintainers do not routinely bypass the system.
6. Median latency is compatible with ordinary PR feedback loops.
7. A clearly reproducible benchmark demonstrates exactly which part of the four-cell/repeat/policy stack contributes value.
8. “Inconclusive” outcomes are diagnostically useful rather than dead ends.
9. The product consistently distinguishes behavioral contradiction from transplantation/environment failure.

A **no-go or major pivot** should occur if full ProofGate adds very few actionable findings beyond `HH + HB`, if most BH cases are unusable because tests cannot run on the base revision, if repeated VM execution makes feedback prohibitively slow, if developers routinely disable the gate because of noisy contradictions, or if the guest/result trust boundary cannot be made defensible without excessive complexity.

### Research contribution

A strong research paper should not be titled or framed around “a four-way test technique.” That ground is too close to prior differential and regression-testing work. citeturn157232view0

A stronger contribution would be something like:

**“Behavioral Evidence Integrity for Pull Requests: Evaluating Contributor Tests Across Software Revisions.”**

The paper could investigate:

**RQ1 — Evidence validity:** How often do newly added or modified PR tests actually distinguish the merge-base behavior from the proposed behavior?

**RQ2 — Regression concealment:** How often would relying on head-suite CI miss regressions because original tests were edited or deleted?

**RQ3 — Test transplantability:** How frequently can PR tests execute meaningfully against the merge base, and why do they fail to transplant?

**RQ4 — Stability:** How frequently does repeated execution change the behavioral-evidence conclusion?

**RQ5 — Policy semantics:** How do strict versus class-aware policies differ in reviewer burden and confirmed useful findings?

**RQ6 — Cost:** What incremental compute/latency does each evidence cell add per actionable finding?

This would connect directly to prior differential testing, test transplantation, SWE-bench evaluation, regression test selection and flaky-test research rather than pretending those areas do not exist. citeturn157232view0turn157232view1turn157232view2turn926784search4

## Final verdict

**ProofGate is worth advancing, but its defensible innovation is narrower and more interesting than “four combinations of code and tests.”** That primitive has clear prior art. Differential testing described bidirectional old/new-version test execution nearly two decades ago; test transplantation has been researched directly; fail-to-pass/pass-to-pass evaluation is central to SWE-bench; patch coverage, repeated flaky-test execution, quality gates and disposable CI isolation all have established implementations and literature. citeturn157232view0turn157232view1turn157232view2turn948316search47turn926784search4turn113370search6

What looks genuinely differentiated is the **review evidence protocol**:

**trusted target-owned policy**  
+ **preserved original tests even when the PR modifies/deletes them**  
+ **bidirectional old/new test evidence**  
+ **per-test identity and assertion-transition semantics**  
+ **repeat stability requirements**  
+ **change-class-specific interpretation**  
+ **adversarial execution model**  
+ **maintainer-facing explanation instead of automatic semantic judgment**.

I found adjacent systems implementing subsets of that stack, but no primary-source evidence of a mainstream academic, open-source or commercial system implementing the same complete combination. That should be described as **“a potentially distinctive combination requiring empirical validation,” not “the first such system.”**

The biggest immediate technical risks are also clear from the guide itself: live isolation is still unvalidated; the guest can fabricate evidence; GitHub fork execution has not been demonstrated; the historical study has not run; Jest/Go support is restricted; merge-base analysis does not answer latest-target integration; and the feature policy currently relies on a weak semantic proxy—60% changed-line execution coverage. fileciteturn0file0 These are not minor release-polish issues. They determine whether the central promise—**independent evidence**—is credible.

The highest-value evolution is consequently **ProofGate 0.2 as an Evidence Integrity Engine**, not a larger AI review platform. P0 should harden execution and evidence provenance, classify BH incompatibility correctly, add latest-target integration evidence and intentional-breaking-change contracts, and validate one language deeply. P1 should make evidence actionable through an evidence graph, adaptive flaky-test handling, developer preflight and targeted mutation strength. P2 should address scale with selective execution, alternative sandbox backends and additional language adapters only after empirical value is demonstrated.

Commercially, ProofGate should sit **beside** Copilot/CodeRabbit/Qodo rather than compete with their generative review capabilities. Those products tell reviewers what may be wrong; Codecov/Sonar tell them what code is covered; Develocity/Launchable tell CI which tests are economical to run; mutation tools estimate whether tests can detect faults. citeturn736346search0turn976678search33turn976678search25turn948316search47turn948316search0turn736346search13 ProofGate's differentiated question should remain:

> **“What independently reproducible behavioral evidence does this PR actually provide?”**

That is especially relevant in an AI-heavy development environment where code and tests may increasingly be generated together and therefore can be mutually consistent without being correct. Developer surveys already show high AI adoption coexisting with substantial distrust and debugging burden, reinforcing the need for fast, deterministic feedback that is independent of the producing agent. citeturn277732search3turn277732search5

**Overall assessment:** **GO to the next validation stage, but not to production positioning.** Research novelty is **low for the primitive mechanisms, moderate-to-promising for the integrated evidence-integrity protocol, and currently unproven empirically**. Product differentiation is **stronger than fundamental algorithmic novelty**, particularly if ProofGate remains deterministic, target-trusted and adversarially aware while AI review products become increasingly agentic. Patentability is **unknown and requires a dedicated patent/prior-art search by qualified counsel**. Production readiness is **not established by the available evidence**, and no result in this report should be interpreted as validation of repository implementation beyond the claims contained in the uploaded guide.