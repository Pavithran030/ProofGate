"""GitHub advisory entry point; acquire immutable objects without a checkout."""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from contextlib import nullcontext
from pathlib import Path
from time import monotonic, sleep

from proofgate.git import OID, InventoryError
from proofgate.verification import ReviewContext, atomic_write, markdown, verify


class ActionError(ValueError):
    """A bounded, user-facing integration diagnostic."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def fetch_comparison(
    repo: Path, repository: str, number: int, base: str, head: str, token: str
) -> None:
    # Validate all URL and ref components before invoking Git, including when called
    # independently of the action entry point.
    ReviewContext(repository=repository, number=number)
    if not all(OID.fullmatch(sha) for sha in (base, head)) or len(base) != len(head):
        raise ActionError(
            2, "GitHub comparison requires full commit IDs of the same format."
        )
    git = shutil.which("git")
    if git is None:
        raise ActionError(3, "Git is unavailable on the runner.")

    env = {
        key: os.environ[key]
        for key in ("PATH", "SystemRoot", "WINDIR")
        if key in os.environ
    }
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="https",
        LC_ALL="C",
    )
    if token:
        # Scope the read-only job credential to GitHub. Keep it out of argv, the
        # Git config on disk, and the controller/guest environment after fetching.
        auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env.update(
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0="http.https://github.com/.extraHeader",
            GIT_CONFIG_VALUE_0=f"AUTHORIZATION: basic {auth}",
        )

    deadline = monotonic() + 300

    def run(*args: str, capture: bool = False) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(
                [git, "-c", "http.followRedirects=false", "-C", str(repo), *args],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=max(0.01, deadline - monotonic()),
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise ActionError(
                3, "Git acquisition timed out. Retry on an available runner."
            ) from None
        except OSError:
            raise ActionError(3, "The runner could not start Git.") from None

    fmt = "sha256" if len(base) == 64 else "sha1"
    if run("init", "--template=", f"--object-format={fmt}", ".").returncode:
        raise ActionError(3, "Could not initialize the temporary Git object store.")
    url = f"https://github.com/{repository}.git"
    fetch = ("fetch", "--no-tags", "--no-recurse-submodules", "--no-auto-gc", url)

    def fetch_ref(ref: str, *, retry: bool = False) -> bool:
        if run(*fetch, ref).returncode == 0:
            return True
        if retry and monotonic() + 2 < deadline:
            sleep(1)
            return run(*fetch, ref).returncode == 0
        return False

    if not fetch_ref(f"{base}:refs/proofgate/base", retry=True):
        raise ActionError(
            3,
            "Could not fetch the target commit. Check repository access and the event SHA.",
        )
    # Some fork heads are available only through the base repository's pull ref.
    if not fetch_ref(f"{head}:refs/proofgate/head") and not fetch_ref(
        f"refs/pull/{number}/head:refs/proofgate/head", retry=True
    ):
        raise ActionError(
            3,
            "Could not fetch the pull request head. Check repository access and retry the current PR.",
        )
    for name, expected in (("base", base), ("head", head)):
        result = run(
            "rev-parse", "--verify", f"refs/proofgate/{name}^{{commit}}", capture=True
        )
        if result.returncode or result.stdout.strip() != expected.encode():
            raise ActionError(
                3,
                "Fetched revisions do not match the event. The PR may have changed; review the latest run.",
            )


def review_inputs(
    env: Mapping[str, str],
) -> tuple[Path | None, str, str, str, ReviewContext | None, Path | None]:
    repo = Path(env["PG_REPO"]) if env.get("PG_REPO") else None
    worker = Path(env["PG_WORKER"]) if env.get("PG_WORKER") else None
    if (repo is not None and not repo.is_absolute()) or (
        worker is not None and not worker.is_absolute()
    ):
        raise ActionError(2, "The repo and worker inputs must be absolute paths.")
    if repo is None:
        if (
            env.get("GITHUB_EVENT_NAME") != "pull_request"
            or env.get("GITHUB_SERVER_URL") != "https://github.com"
        ):
            raise ActionError(
                2,
                "Automatic acquisition supports GitHub.com pull_request events. For other events, supply a local clone and both commit IDs.",
            )
        base, head = env.get("PG_EVENT_BASE", ""), env.get("PG_EVENT_HEAD", "")
        repository, number = (
            env.get("GITHUB_REPOSITORY", ""),
            env.get("PG_EVENT_NUMBER", ""),
        )
        if any(
            env.get(key) and env[key] != value
            for key, value in (
                ("PG_BASE", base),
                ("PG_HEAD", head),
                ("PG_REPOSITORY", repository),
                ("PG_NUMBER", number),
            )
        ):
            raise ActionError(
                2, "Explicit comparison inputs conflict with the pull request event."
            )
        title = env.get("PG_TITLE", "").strip() or env.get("PG_EVENT_TITLE", "")
        if not repository or not number:
            raise ActionError(2, "Pull request identity is missing from the event.")
    else:
        base, head = env.get("PG_BASE", ""), env.get("PG_HEAD", "")
        repository, number, title = (
            env.get("PG_REPOSITORY", ""),
            env.get("PG_NUMBER", ""),
            env.get("PG_TITLE", ""),
        )
    if not OID.fullmatch(base) or not OID.fullmatch(head) or len(base) != len(head):
        raise ActionError(
            2, "Both comparison inputs must be full commit IDs of the same format."
        )
    if number and (not repository or not re.fullmatch(r"[1-9][0-9]{0,11}", number)):
        raise ActionError(2, "A positive PR number requires an OWNER/REPO identity.")
    try:
        review = (
            ReviewContext(
                repository=repository,
                number=int(number) if number else None,
                title=title,
            )
            if repository
            else None
        )
    except ValueError:
        raise ActionError(2, "Invalid repository identity or PR title.") from None
    return repo, base, head, title, review, worker


def main() -> int:
    # The credential is used only during the controlled Git fetch. Remove it before
    # using any verification or sandbox code.
    token = os.environ.pop("PG_GITHUB_TOKEN", "")
    if not all(
        os.environ.get(key)
        for key in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT", "RUNNER_TEMP")
    ):
        print(
            "Missing GitHub Actions output or temporary directory environment.",
            file=sys.stderr,
        )
        return 2
    summary = Path(os.environ["GITHUB_STEP_SUMMARY"])
    output = Path(os.environ["GITHUB_OUTPUT"])
    temp = Path(os.environ["RUNNER_TEMP"])
    try:
        repo, base, head, title, review, worker = review_inputs(os.environ)
        with (
            tempfile.TemporaryDirectory(prefix="proofgate-objects-", dir=temp)
            if repo is None
            else nullcontext(str(repo))
        ) as path:
            clone = Path(path)
            if repo is None:
                assert review is not None and review.number is not None
                fetch_comparison(
                    clone, review.repository, review.number, base, head, token
                )
            # No credentials or Git acquisition environment are passed to verify.
            del token
            try:
                report = verify(
                    clone, base, head, title, worker, review=review, advisory=True
                )
            except InventoryError:
                raise ActionError(
                    3,
                    "Comparison unavailable. Check commit history, supported paths and the local clone.",
                ) from None
            except ValueError:
                raise ActionError(
                    2,
                    "The trusted .proofgate.yml or worker bundle is invalid. Review the configuration and worker setup guide.",
                ) from None
            except OSError:
                raise ActionError(
                    3,
                    "The comparison or worker bundle is unavailable. Check paths and runner resources.",
                ) from None
        directory = Path(tempfile.mkdtemp(prefix="proofgate-report-", dir=temp))
        result, review_file = directory / "result.json", directory / "review.md"
        atomic_write(result, (report.model_dump_json(indent=2) + "\n").encode())
        text = markdown(report)
        code = 3 if report.operational_error else 0
        advisory_only = (
            worker is None and "WORKER_UNAVAILABLE" in report.integrity_flags
        )
        if advisory_only:
            text += "\n**Advisory run completed:** No worker was configured. Execution evidence is unavailable; use an approved Linux/KVM worker for behavioral verification.\n"
        atomic_write(review_file, text.encode())
        with summary.open("a", encoding="utf-8") as stream:
            stream.write("\n" + text)
        with output.open("a", encoding="utf-8") as stream:
            stream.write(
                f"report={result}\nreview={review_file}\nverdict={report.class_aware.verdict}\nexit-code={code}\n"
            )
        return 0 if advisory_only else code
    except (ActionError, OSError) as exc:
        code = exc.code if isinstance(exc, ActionError) else 3
        message = (
            str(exc)
            if isinstance(exc, ActionError)
            else "Could not create comparison or report files. Check runner disk space and permissions."
        )
        text = f"## ProofGate advisory review\n\n**INCONCLUSIVE — integration error (exit {code})**\n\n{message}\n"
        print(message, file=sys.stderr)
        try:
            directory = Path(tempfile.mkdtemp(prefix="proofgate-diagnostic-", dir=temp))
            diagnostic = directory / "diagnostic.json"
            review_file = directory / "review.md"
            atomic_write(
                diagnostic,
                json.dumps(
                    {
                        "schema_version": 1,
                        "verdict": "INCONCLUSIVE",
                        "exit_code": code,
                        "message": message,
                    }
                ).encode(),
            )
            atomic_write(review_file, text.encode())
            with output.open("a", encoding="utf-8") as stream:
                stream.write(f"diagnostic={diagnostic}\nreview={review_file}\n")
        except OSError:
            pass
        try:
            with summary.open("a", encoding="utf-8") as stream:
                stream.write("\n" + text)
            with output.open("a", encoding="utf-8") as stream:
                stream.write(f"verdict=INCONCLUSIVE\nexit-code={code}\n")
        except OSError:
            pass
        return code


if __name__ == "__main__":
    raise SystemExit(main())
