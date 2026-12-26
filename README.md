# ProofGate

ProofGate is a report-only CLI for reviewing pull requests. It compares immutable Git revisions, records the available test evidence, and evaluates strict and class-aware policies against the same observations. Release `0.1.0` targets a Python/`pytest` beta scope; the `jest` and `go` adapters remain **experimental**. The controller and benchmark tools work on Windows without installing a VM. Running contributor tests requires a separate Linux KVM worker. A Linux/KVM proof of concept exercised Python replay on synthetic changes. Independent worker review and a live fork PR workflow test remain open.

## Install and try it

Use Python 3.12+ and uv from the repository root. Installing the locked runtime dependencies requires package index access or a compatible local cache.

```sh
uv sync --locked --no-dev
uv run --no-sync proofgate --help
uv run --no-sync proofgate validate examples/observation.json
```

The example is synthetic. Expected output is `Valid observation (completed, 1 tests)`. This command checks one run record. The following commands produce a PR-level report:

```sh
uv run --no-sync proofgate classify --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --title "fix: handle empty input"
uv run --no-sync proofgate verify --dry-run --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --title "fix: handle empty input"
uv run --no-sync proofgate verify --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --title "fix: handle empty input" --output result.json
uv run --no-sync proofgate report result.json --format markdown
```

The dry run prints the resolved revisions, adapter, candidate paths, integrity flags, replay cells and repeat count as JSON. Add `--output plan.json` to save the plan. Planning reads Git objects locally and requires no worker. A verdict is produced by the subsequent verification step.

Supply full commit IDs from a standalone, operator-owned clone. `--base` is the target commit recorded for the PR. Local changes in the working tree do not enter the comparison. Without a worker, eligible documentation changes can be exempted and unknown changes can be referred to review. A source change requiring execution produces an inconclusive JSON report and exit 3.

## Follow a change through verification

1. Git resolves a unique merge base and inventories portable paths, blob IDs, renames and file modes. Symlinks, submodules, ambiguous histories and unsafe paths can make a comparison unavailable.
2. The classifier reads optional configuration from the target commit. File content, paths and an optional title hint determine the initial class. A protected change goes to review.
3. The planner reads bounded Git blobs and constructs four independent snapshots. The Python adapter supports conventional tests under `tests/`. Test deletions, edits to existing test lines and changes to test helpers can require review.
4. With `--worker /path/to/bundle`, the controller boots a fresh diskless QEMU guest for each required observation. The prototype alternates execution order across three repeats. A failed infrastructure attempt stops further execution and remains in the report.
5. The policy compares test identities and outcomes, checks baseline preservation, and evaluates strict and class-aware requirements. Feature verification also requires stable candidate-test coverage of at least 60% of changed executable lines. The JSON report retains the line sets and outcomes used in the decision.

| Cell | Source | Tests | Question |
| --- | --- | --- | --- |
| BB | Merge base | Base suite | What was passing previously? |
| HH | Head | Head suite | What passes with the proposed change? |
| BH | Merge base | Selected new or changed head tests | Does a candidate expose the old behavior? |
| HB | Head | Original base suite | Did the change regress an original test? |

`VERIFIED` means the recorded observations satisfy the named policy. `CONTRADICTED` identifies conflicting evidence, `NO_EVIDENCE` identifies a known gap, `INCONCLUSIVE` calls for further investigation, and `EXEMPT` records a policy exemption. Guest-generated evidence is advisory. Exit 0 means reporting completed, exit 2 identifies malformed input or configuration, and exit 3 identifies an operational failure. An unavailable Git comparison can prevent a report from being created.

If pytest cannot collect candidate tests on the merge base, look for `CANDIDATE_COLLECTION_FAILED_ON_BASE` and the module-level `IMPORT_ERROR` or `COLLECTION_ERROR` in the JSON report. Rebuild older VM bundles to collect these diagnostics.

## Configure the trusted target

```yaml
schema_version: 1
mode: report
protected_paths: ["docs/security/**"]
```

Additional globs extend built-in protection. The configuration digest appears in the report. The worker bundle is a separate trusted input. See the [worker guide](docs/sandbox.md) for its prerequisites and build procedure.

For a CommonJS project (**experimental**), set `adapter: jest` in the trusted profile and prepare a guest with Node.js and Jest. The adapter selects `*.test.js` and `*.spec.js`, uses structured matcher failures for bug-fix evidence, and measures changed statement lines exercised by candidate suites. Edits to existing test files require review. JSX, TypeScript, custom transforms and other Jest layouts are outside this adapter's supported scope. The default adapter remains `pytest`.

The development version also offers an experimental **TypeScript** profile. Set `adapter: jest-ts` in the application's trusted target-branch `.proofgate.yml` and prepare the [TypeScript worker](docs/sandbox.md). It supports Node-environment Jest suites named `*.test.ts`, `*.spec.ts`, their TSX equivalents, and existing JS suites. It transpiles TypeScript with Babel. Keep your normal compiler check for type errors. Feature coverage, browser environments, custom transforms and project-specific module aliases require further adapter work. TypeScript live replay still needs validation.

Reports include the Git file inventory (including both paths of a rename) for any supported Git comparison. They label common source extensions including Java, Kotlin, C, C++, C#, Rust, Swift, Ruby, PHP, Dart, Scala, shell and SQL. For those languages, reviewers get the change inventory and manual review status. Automated behavioral verification requires an implemented runner. Each trusted profile selects one runner; PRs mixing recognized source with uncovered languages go to manual review. Consumers pinned to v0.1.0 receive these changes only after upgrading to a revision that includes them.

Single-module Go projects (**experimental**) can select `adapter: go` to replay `*_test.go` files with an offline guest toolchain. Go reports distinguish test failures from package build failures. Assertion attribution and changed-line coverage remain unavailable for this adapter.

Installed wheels bundle the guest scripts under `proofgate/worker` and the JSON Schemas under `proofgate/schemas` alongside the source checkout paths `worker/` and `schemas/`.

## Run a historical benchmark

`bench collect` queries public GitHub metadata. Select an approved repository and date range. Inspect the page-budget flag, screen candidates, and verify the historical target/head pairs before replay. Preserve retrieval timestamps and exclusion reasons.

```sh
proofgate bench collect --repository OWNER/REPO --start 2025-06-01 --end 2026-11-30 --out retrieved.json
proofgate bench sample --profile population.json --out manifest.jsonl
proofgate bench replay --manifest manifest.jsonl --repos /path/to/clones --db pilot.sqlite --resume
proofgate bench analyze --db pilot.sqlite --out results
```

The sample profile is JSON with `seed`, `per_stratum` and a `candidates` array. Each reviewed candidate supplies `repository`, numeric `number`, full `target` and `head` commit IDs, `title` and `stratum`. Put each clone at `/path/to/clones/OWNER/REPO`. Add `--worker /path/to/bundle` for execution. Without it the campaign records unavailable execution. Start a separate database when comparing a different worker profile or implementation.

Sampling uses the supplied seed within each repository and stratum. The SQLite campaign stores the input rows and transactional results. Analysis exports paired verdicts to CSV and counts, exclusions, pending attempts and unweighted uncertainty bounds to JSON. An interrupted run can resume. A historical merge is an observed maintainer decision, not a ground-truth correctness label. No historical pilot results are claimed.

## Review and analyze the pilot

For an annotated study, `bench annotation-template` generates blinded review sheets and `bench score-annotations` compares independent labels with adjudicated intent. The benchmark summary includes per-class and per-repository results, weighted acceptance estimates, paired policy comparisons and observed execution times. See the [annotation codebook and statistical definitions](docs/annotation-codebook.md).

## GitHub integration

The advisory workflow uses a pinned checkout action at the target SHA and fetches comparison objects. The local composite action renders its report in the job summary. The example targets public repositories and does not provision a VM. A missing worker can leave the job with exit 3. Keep the advisory outside branch-protection requirements. The integration is untested on GitHub.

[Implementation status and actual checks](docs/implementation-status.md) · [Source specification and research references](PROJECT_SPEC.md) · [Security policy](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [License (Apache-2.0)](LICENSE)
