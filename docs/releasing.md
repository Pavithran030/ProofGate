# Releasing ProofGate

On revisions using Hatch VCS, push a fresh version tag on the reviewed commit. For example, use `v1.0.1` for a stable patch or `v1.1.0-beta.1` for a beta. The build derives the Python package version from Git, verifies the installed wheel, and uses its metadata for new reports. No version edits are required. Rerunning an existing tag uses its original workflow. Preserve failed tags and tag the corrected commit with a new version.

## Historical 0.2.1 beta.1 release procedure

**Recommended first distribution:** a GitHub Release marked **Pre-release**, with a downloadable wheel for a controlled Python/pytest advisory beta. Keep registry publishing disabled. Reserve production enforcement for a separate security decision.

The `v0.2.1-beta` tag encountered a version mismatch during its build. The corrected candidate uses package version `0.2.1b1` and Git tag `v0.2.1-beta.1`. Check the remote tags before creating the new tag and preserve existing tag history.

## 1. Decide what users receive

| Component | What the beta delivers | What a user needs |
| --- | --- | --- |
| Controller | Git revision comparison, change classification, dry-run planning, strict and class-aware decisions, JSON and Markdown reports | Python 3.12+ and Git. Planning and reporting work on Windows. |
| Worker | Scripts to assemble the guest and replay base/head combinations with pytest | An approved disposable Linux/KVM worker, reviewed kernel, guest filesystem and offline dependencies. The wheel includes scripts and schemas. Operators supply the boot artifacts. |
| GitHub integration | Composite action and advisory PR summary | The supplied workflow has no worker configured. A source change that needs execution can yield an inconclusive report and exit 3. |
| Benchmark and other adapters | Sampling, replay and analysis tools. JavaScript/Jest, TypeScript and Go adapters are experimental. | Report historical results only after running and documenting the study. |

A maintainer may use the report to review a change. Guest code can fabricate its own test results. Keep the advisory job outside required branch checks. See the [security policy](../SECURITY.md) and [worker guide](sandbox.md).

## 2. Open one release-finalization PR against main

Use a short-lived branch from up-to-date `main`. Review these items together before choosing the final commit.

1. **Check tag and package version parity.** `v0.2.1-beta.1` normalizes to `0.2.1b1` under Python version parsing. The package metadata, lockfile, and report default use that version. The workflow recognizes the hyphenated tag as a GitHub prerelease.
2. **Choose the distribution channel.** In repository Actions variables, verify that `ENABLE_PYPI_PUBLISH` is unset or false. Both registry jobs use that switch. For a plain version tag, enabling it schedules TestPyPI and then PyPI. The GitHub Release job runs independently once the build succeeds.
3. **Finalize the changelog.** Replace the unreleased heading with the approved date. Describe the user-visible fixes, supported platforms, worker prerequisites, experimental adapters and remaining limitations. Link to the exact hosted CI and live validation runs when available.
4. **Review the release contents.** Confirm package metadata, lockfile, report version compatibility, schema parity, Apache-2.0 license, disclosure instructions, wheel contents and sdist exclusions. Record the dependency audit and software bill of materials called for by the source specification. The current tag workflow builds the wheel, sdist and checksum file; it does not generate those audit records.

### Why the registry switch stays off

PyPI already lists a different product under the distribution name `proofgate`. Installing that name from the index can select the unrelated project. Give beta users the exact wheel asset from this repository. For a later PyPI release, approve and verify an available distribution name, then update the package metadata, lockfile, artifact examples, registry links and installation instructions. The import package and CLI can retain their existing names in a dedicated environment. [Existing PyPI listing](https://pypi.org/project/proofgate/)

Before enabling either registry, stage only the wheel and sdist in the publisher input directory. The current workflow also places `SHA256SUMS` in `dist/`; keep it as a GitHub asset. Configure a trusted publisher for the approved distribution, repository, `release.yml` and matching GitHub environment on each index. Protect the production environment with owner approval so a successful test upload cannot silently promote the package. [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/adding-a-publisher/) · [Publisher action](https://github.com/pypa/gh-action-pypi-publish)

## 3. Qualify the exact release candidate

Run the following from a clean checkout of the reviewed candidate. Use a fresh output directory for each build.

```sh
uv sync --locked --python 3.12
uv lock --check
uv run ruff check .
uv run ruff format --check .
uv run mypy src/proofgate
uv run pytest -q
uv build --out-dir dist-candidate
```

| Gate | Evidence to retain |
| --- | --- |
| Controller and package | Green hosted Ubuntu 3.12/3.13 jobs and Windows controller job on the final commit. Record pass and skip counts. The Linux build job installs the wheel in a clean environment, validates the example and checks for bundled resources. |
| Python replay | Rebuild the bundle from the candidate using the worker guide. On the approved disposable worker run `proofgate doctor`, then `PROOFGATE_TEST_VM_BUNDLE=/trusted/bundle uv run --locked pytest -q tests/test_live_replay.py -k pytest`. Require an executed pass. Record the commit, boot artifact digests and run output. |
| Advisory integration | Use an approved disposable fork PR. Verify that its report names the actual target and head SHAs, that the job uses read-only permissions and that missing execution produces the documented diagnostic. Link the run. |
| Security and research | Record the independent isolation review and outstanding worker tests. Keep public hostile workloads outside the supported scope until the relevant security gates pass. Record the historical pilot separately, with actual failures and exclusions. |

The December Linux proof of concept and the Windows suite are evidence for their recorded revisions and environments. Associate each new result with its own commit. Use the [phase log](implementation-status.md) for existing results and the [release workflow](../.github/workflows/release.yml) for exact build commands.

## 4. Tag only after the owner approves publication

Merge the finalization PR. Select the **full reviewed merge SHA that passed the gates**. Check the remote once more. The commands below illustrate PowerShell; replace the placeholder before use.

```powershell
git fetch origin main --tags
git ls-remote --tags origin refs/tags/v0.2.1-beta.1
git log -1 --format="%H %s" origin/main
git status --short --branch
```

Stop if the tag exists, if a Git command fails, or if the commit differs from the approved candidate. Once the release owner authorizes this exact SHA and channel, create and push only the release tag.

```powershell
$releaseCommit = 'REPLACE_WITH_APPROVED_FULL_MERGE_SHA'
git tag -a v0.2.1-beta.1 $releaseCommit -m "ProofGate 0.2.1 beta.1 advisory release"
if ($LASTEXITCODE -ne 0) { throw 'Tag creation failed' }
git push origin refs/tags/v0.2.1-beta.1
```

The tag push triggers **Release ProofGate**. Watch the build, clean-install smoke test, upload and GitHub release jobs. Confirm that both registry jobs are skipped for this release. Record the workflow URL, tag SHA target and release URL.

## 5. Verify what a user downloads

The GitHub release should display **Pre-release** and contain `proofgate-0.2.1b1-py3-none-any.whl`, `proofgate-0.2.1b1.tar.gz` and `SHA256SUMS`. From a fresh directory, download all three assets from the approved release. With Python 3.12 and uv on Windows:

```powershell
Get-Content .\SHA256SUMS
Get-FileHash -Algorithm SHA256 .\proofgate-0.2.1b1-py3-none-any.whl, .\proofgate-0.2.1b1.tar.gz
```

Compare each digest with the matching filename in the manifest. On Linux, use `sha256sum --check SHA256SUMS`. After both match, smoke-test the downloaded wheel with the example from the tagged source checkout.

```powershell
uv venv --python 3.12 .release-smoke
uv pip install --python .\.release-smoke\Scripts\python.exe .\proofgate-0.2.1b1-py3-none-any.whl
& .\.release-smoke\Scripts\proofgate.exe --help
& .\.release-smoke\Scripts\proofgate.exe validate C:\path\to\tagged-checkout\examples\observation.json
```

Expected sample output is `Valid observation (completed, 1 tests)`. Include the wheel link, this installation path, worker setup, known limitations and issue-reporting link in the release notes.

## 6. Handle a failed or defective release

| Situation | Maintainer action |
| --- | --- |
| Build fails before assets are published | Inspect the first failed job. Retry a transient infrastructure failure against the same SHA. A source fix goes through review and a new version/tag. |
| A publish job fails after another channel succeeded | Inspect each destination and its artifact digests first. Retry only the missing approved operation. Preserve the artifacts already published. |
| Users receive a defective release | Mark the affected release prominently, point users to the last known usable version for their workload, and publish a patch with a new tag. Preserve tag history. Follow the private disclosure procedure for a security issue. |

**Release record to keep:** owner, approved scope, full commit SHA, tag, CI and worker run links, skipped checks, artifact digests, publication destinations, fresh-install result and known limitations. This record gives the next maintainer enough information to reproduce or withdraw a release.
