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

The [source specification and research references](PROJECT_SPEC.md), [phase log](docs/implementation-status.md), [worker setup](docs/sandbox.md) and [annotation codebook](docs/annotation-codebook.md) provide supporting detail.
