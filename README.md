# ProofGate

**Evidence-based pull request review for GitHub repositories.**

ProofGate compares committed base and head revisions, replays tests in isolated environments, and produces an advisory report explaining whether a proposed change has supporting behavioral evidence. It helps maintainers review bug fixes, detect regressions, and spot gaps in test evidence regardless of who authored the code.

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white) ![License Apache 2.0](https://img.shields.io/badge/License-Apache--2.0-blue) ![Status advisory beta](https://img.shields.io/badge/Status-advisory%20beta-orange)

## Project status

ProofGate is available for controlled, report-only evaluation from this repository. The `0.2.1b1` candidate targets a Python/pytest beta. A synthetic Python replay was demonstrated on Linux/KVM. The latest local controller checks and remaining release gates are recorded in the [implementation status](docs/implementation-status.md).

| Capability | Readiness |
| --- | --- |
| Git comparison, classification, dry-run planning | Available on Windows and Linux |
| JSON and Markdown reports, strict and class-aware policies | Available |
| Python/pytest behavioral replay | Beta; approved disposable Linux/KVM worker required |
| JavaScript (Jest), TypeScript (Jest/Babel), Go | Experimental; live adapter validation remains open |
| GitHub Actions advisory reporting | Example workflow available; live fork PR validation pending |
| Historical PR benchmark | Tools available; historical pilot pending |

Use reports alongside normal CI and human review. Guest-generated evidence is untrusted. Required merge checks need an independently trusted evidence path and security validation.

## Quick start

**Requirements:** Git, Python 3.12+ and [uv](https://docs.astral.sh/uv/). Package dependencies must be accessible through an index or a compatible local cache. Use this project's checkout or its reviewed release assets because the `proofgate` name on PyPI belongs to a different project ([distribution details](docs/releasing.md)).

```sh
git clone https://github.com/Pavithran030/ProofGate.git
cd ProofGate
uv sync --locked --no-dev
uv run --no-sync proofgate --help
uv run --no-sync proofgate validate examples/observation.json
```

The last command validates a synthetic observation and prints `Valid observation (completed, 1 tests)`.

### Review a pull request

Use a standalone, operator-owned clone of the target repository containing the PR's full target and head commit IDs. Replace the paths and SHA placeholders with actual values. Run these commands from the ProofGate checkout.

```sh
uv run --no-sync proofgate classify --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --title "fix: handle empty input"
uv run --no-sync proofgate verify --dry-run --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --output plan.json
```

The classifier reads Git objects and identifies the type of change. The dry run records the resolved revisions, changed files, adapter, integrity flags, candidate paths and planned test runs. These steps work without a VM and exclude uncommitted changes.

For behavioral evidence, prepare an approved disposable Linux/KVM worker using the [worker setup guide](docs/sandbox.md). On that machine, run from the trusted ProofGate checkout:

```sh
uv run --no-sync proofgate doctor
uv run --no-sync proofgate verify --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --title "fix: handle empty input" --worker /trusted/proofgate-worker --output result.json
uv run --no-sync proofgate report result.json --format markdown
```

To identify a particular GitHub PR in its review and save a readable Markdown file, provide its repository and number. The PR identity is supplied metadata; the immutable comparison uses the target and head SHAs.

```sh
uv run --no-sync proofgate verify --repo /path/to/clone --base TARGET_SHA --head HEAD_SHA --repository OWNER/REPO --pr-number 42 --title "fix: handle empty input" --output pr-42.json
uv run --no-sync proofgate report pr-42.json --format markdown > pr-42-review.md
```

Add `--worker /trusted/proofgate-worker` on an approved worker to perform test replay. The [example structured review](examples/pr-review.md) illustrates the output using synthetic observations.

Without a worker, eligible documentation changes can receive an exemption. Changes requiring execution receive an inconclusive report and exit 3. The current backend executes locally on the Linux worker.

## How it works

```mermaid
flowchart LR
    A[Target and head Git SHAs] --> B[Diff and classification]
    B --> C[Replay plan]
    C --> D[Isolated test runs]
    D --> E[Normalize evidence]
    E --> F[Policy evaluation]
    F --> G[JSON and Markdown report]
```

ProofGate uses the merge base as the original revision and reconstructs four test/source combinations. Each required replay uses a fresh sandbox, normally across three repeats.

| Run | Source | Tests | Purpose |
| --- | --- | --- | --- |
| BB | Base | Base suite | Establish the original behavior |
| HH | Head | Head suite | Check the proposed change |
| BH | Base | Selected head tests | Check whether a candidate test exposes the old behavior |
| HB | Head | Original base suite | Detect regressions, including those masked by edited or deleted tests |

For example, a bug-fix test that consistently fails its assertion against the base and passes on the head demonstrates a behavioral transition. The original tests must also preserve their passing outcomes. A class-aware feature policy can additionally use candidate-test coverage of at least 60% of changed executable lines, a provisional threshold.

### Report verdicts

| Verdict | Meaning |
| --- | --- |
| `VERIFIED` | The recorded evidence satisfies the named policy |
| `CONTRADICTED` | The evidence conflicts with a policy requirement |
| `NO_EVIDENCE` | Required evidence is known to be missing |
| `INCONCLUSIVE` | Evidence is incomplete, ambiguous or unstable, or execution failed |
| `EXEMPT` | The change qualifies for a policy exemption |

Reports retain both policy decisions, immutable revisions, configuration digest, integrity flags, selected test identities and recorded outcomes. Exit code `0` indicates completed reporting, `2` indicates invalid input/configuration, and `3` indicates an operational failure. A Git comparison failure can prevent report creation.

## Configure your repository

Commit `.proofgate.yml` on the trusted target branch before reviewing PRs. The default configuration is report-only with the pytest adapter.

```yaml
schema_version: 1
mode: report
adapter: pytest
protected_paths:
  - "docs/security/**"
```

Additional protected globs extend the built-in restrictions. See the [configuration schema](schemas/config-v1.json) for accepted fields.

| Adapter | Supported scope |
| --- | --- |
| `pytest` | Conventional Python tests under `tests/`, candidate-line coverage and assertion transitions |
| `jest` | Experimental CommonJS `*.test.js` and `*.spec.js` suites with candidate statement coverage |
| `jest-ts` | Experimental TypeScript/TSX and JavaScript suites transpiled through Babel in Jest's Node environment. Type checking and transformed source-line coverage require separate support. |
| `go` | Experimental single-module projects with `*_test.go` suites. Generic test failures provide weak behavioral evidence; coverage is unavailable. |

Other recognized source languages receive the file inventory and manual review. Mixed-language changes, unsupported test layouts, test-helper edits and unsafe Git objects can also need review. See [worker profiles](docs/sandbox.md) for offline dependencies and setup.

## GitHub Actions integration

Use the [consumer workflow template](examples/github-workflow.yml) in another GitHub repository. Copy it to `.github/workflows/proofgate-report.yml` and replace `REVIEWED_FULL_COMMIT_SHA` with the full commit ID of a reviewed ProofGate revision containing the self-contained action. The SHA must exist in the ProofGate GitHub repository.

```yaml
name: ProofGate advisory
on: pull_request
permissions:
  contents: read
concurrency:
  group: proofgate-pr-${{ github.event.pull_request.number }}
  cancel-in-progress: true
jobs:
  report:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: Pavithran030/ProofGate@REVIEWED_FULL_COMMIT_SHA
```

The [composite action](action.yml) installs its pinned uv and locked controller in a private runner environment using ProofGate's own `pyproject.toml` and `uv.lock`. The consuming repository can use any language and does not need Python project metadata. The action uses the read-only job token to fetch the event's immutable target and PR head into a fresh temporary Git object store, including fork heads when the pull ref is available. It checks the fetched SHAs and deletes the temporary clone after verification. Contributor code is only executed inside an explicitly configured worker.

Commit an optional `.proofgate.yml` on the target branch to select the supported adapter and protected paths. Without one, the default pytest profile applies. The action works on GitHub.com `pull_request` events on Linux runners. Fork approval and repository Actions settings still apply.

To see a review after the workflow runs, open the pull request in GitHub, select its **Checks** tab, then open the **ProofGate advisory** workflow run and its **Summary**. Each review presents the repository and PR links, policy verdicts and reviewer actions, comparison SHAs and configuration, change classification and file inventory, the four replay cells, recorded test findings, candidate coverage and maintainer follow-up. Review comments are deterministic advisory text in the summary. Posting comments directly on the PR discussion requires the separately validated trusted publisher described in the source specification.

The `report` and `review` outputs point to local JSON and Markdown files for the job. The `verdict` and `exit-code` outputs retain the actual assessment and operational status. On a standard hosted runner without a worker, changes requiring test execution produce `INCONCLUSIVE` with `WORKER_UNAVAILABLE` and verification code 3, while the advisory action completes successfully. Setup failures, malformed input, failed Git acquisition and errors from a configured worker remain failed action steps with an explanatory job summary. Keep the advisory outside branch-protection requirements while hosted fork integration and evidence authenticity remain unvalidated.

For manually acquired objects or other events, supply `repo` (an absolute path to a standalone operator-owned clone), `base`, `head`, and optional `repository`, `pr-number` and `title`. Supply an absolute `worker` bundle path only on an approved disposable Linux/KVM runner. The [self-repository workflow](.github/workflows/proofgate-report.yml) uses the trusted base checkout and explicit inputs for compatibility with earlier ProofGate revisions. Consumer repositories use the external template above.

### Troubleshooting the action

| Symptom | Resolution |
| --- | --- |
| `No pyproject.toml found` during `uv sync` | Replace the copied self-repository workflow with the consumer template. The external action installs its own locked project. |
| Action revision unavailable | Confirm that the pinned full commit SHA is published in the ProofGate repository. |
| Controller setup failed | Check runner Python/venv, package-index access, and disk space; see the job summary. |
| Target or head fetch failed | Grant the job `contents: read`, check repository/fork access, and rerun the latest PR. |
| PR revisions changed | Run the latest event; the action rejects a pull ref that does not match the event SHA. |
| Invalid configuration | Check the target branch `.proofgate.yml` against the [schema](schemas/config-v1.json). |
| `WORKER_UNAVAILABLE` | Advisory classification is available. Configure the [approved worker](docs/sandbox.md) for behavioral replay. |

## Historical benchmark

ProofGate Bench supports deterministic stratified sampling, resumable SQLite replay and paired policy analysis. Use approved repositories and verify historical revision pairs before running a campaign.

```sh
uv run --no-sync proofgate bench collect --repository OWNER/REPO --start 2025-06-01 --end 2026-11-30 --out retrieved.json
uv run --no-sync proofgate bench sample --profile population.json --out manifest.jsonl
uv run --no-sync proofgate bench replay --manifest manifest.jsonl --repos /path/to/clones --db pilot.sqlite --resume
uv run --no-sync proofgate bench analyze --db pilot.sqlite --out results
```

The reviewed sample profile contains `seed`, `per_stratum` and a `candidates` array with repository, PR number, full target/head IDs, title and stratum. Store each clone under `/path/to/clones/OWNER/REPO`. Supply `--worker` on an approved worker for replay. Analysis exports paired verdicts, exclusions, uncertainty estimates and execution-time summaries. The historical study has no measured results yet; historical merge decisions are an imperfect proxy for correctness. See the [research codebook](docs/annotation-codebook.md).

## Repository structure

```text
ProofGate/
├── .github/workflows/   # CI, release and advisory reporting
├── src/proofgate/      # CLI, Git, planning, policy and benchmark
│   └── sandbox/        # Isolated execution backend
├── worker/             # Guest supervisor, runners and bundle builder
├── schemas/            # Versioned JSON contracts
├── tests/              # Controller and opt-in VM fixtures
├── examples/           # Synthetic observation
├── docs/               # Setup, architecture, research and release guides
├── action.yml          # GitHub composite action
├── PROJECT_SPEC.md     # Source design and research references
├── pyproject.toml      # Package metadata
└── uv.lock             # Dependency lock
```

## Development and documentation

```sh
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy src/proofgate
uv run pytest -q
```

Live VM tests are opt-in and require approved isolated infrastructure. See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines.

- [Worker setup and adapter profiles](docs/sandbox.md)
- [Implementation status and validation history](docs/implementation-status.md)
- [Illustrated project guide (historical snapshot)](docs/project-guide.md)
- [Source specification and research references](PROJECT_SPEC.md)
- [Research plans](docs/research/development-plan.md) and [research report](docs/research/deep-research-report.md)
- [Release runbook](docs/releasing.md) and [changelog](CHANGELOG.md)
- [Security policy](SECURITY.md)

## License

ProofGate is released under the [Apache License 2.0](LICENSE).
