"""Run the reviewed Jest distribution inside a disposable guest."""

import json
import os
import subprocess
import sys
from pathlib import Path


def normalize(
    report: dict, root: Path, code: int, adapter: str = "jest"
) -> tuple[int, list[dict[str, str]]]:
    if (
        code not in (0, 1)
        or report["success"] is not (code == 0)
        or report["numRuntimeErrorTestSuites"]
    ):
        raise ValueError("incomplete Jest execution")
    outcomes = {}
    for suite in report["testResults"]:
        path = Path(suite["name"]).relative_to(root)
        extensions = ("js", "ts", "tsx") if adapter == "jest-ts" else ("js",)
        if ".." in path.parts or not path.name.endswith(
            tuple(f".{kind}.{ext}" for ext in extensions for kind in ("spec", "test"))
        ):
            raise ValueError("unexpected Jest suite")
        for case in suite["assertionResults"]:
            identity = f"{path.as_posix()}::{case['fullName']}"
            if identity in outcomes or not case["fullName"]:
                raise ValueError("ambiguous Jest test identity")
            if case["status"] == "failed":
                details = case.get("failureDetails") or []
                matcher = bool(details) and all(
                    isinstance(d, dict)
                    and isinstance(d.get("matcherResult"), dict)
                    and d["matcherResult"].get("pass") is False
                    for d in details
                )
                status = "ASSERTION_FAIL" if matcher else "RUNTIME_ERROR"
            else:
                status = {
                    "passed": "PASS",
                    "pending": "SKIP",
                    "todo": "SKIP",
                    "skipped": "SKIP",
                    "disabled": "SKIP",
                }[case["status"]]
            outcomes[identity] = status
    failures = sum(s in {"ASSERTION_FAIL", "RUNTIME_ERROR"} for s in outcomes.values())
    if (
        len(outcomes) != report["numTotalTests"]
        or failures != report["numFailedTests"]
        or (code == 1) != bool(failures)
    ):
        raise ValueError("Jest counts disagree")
    return code if outcomes else 5, [
        {"test_id": t, "status": s} for t, s in sorted(outcomes.items())
    ]


def read_json(path: Path) -> dict:
    with path.open("rb") as stream:
        data = stream.read((2 << 20) + 1)
    if len(data) > 2 << 20:
        raise ValueError("oversized Jest result")
    return json.loads(data)


def diff_coverage(
    root: Path, changed: dict, candidates: list, totals: dict, focused: dict
) -> dict | None:
    if set(focused["seen"]) != set(candidates):
        return None
    result = {}
    for file, lines in changed.items():
        entry = totals.get(str(root / file))
        if entry is None:
            return None
        executable = set(lines) & {
            s["start"]["line"] for s in entry["statementMap"].values()
        }
        hits = set(focused["hits"].get(file, []))
        if not hits <= executable:
            return None
        result[file] = [sorted(executable), sorted(hits)]
    return result


def main() -> int:
    root = Path.cwd()
    config = {
        "rootDir": str(root),
        "testEnvironment": "node",
        "transform": {},
        "testMatch": ["**/*.test.js", "**/*.spec.js"],
        "moduleDirectories": ["/opt/proofgate/node_modules"],
        "cacheDirectory": "/work/jest-cache",
    }
    output = Path("/work/jest-result.json")
    adapter = os.environ.get("PROOFGATE_ADAPTER", "jest")
    if adapter == "jest-ts":
        modules = "/opt/proofgate/node_modules"
        config["testMatch"] = ["**/*.test.{js,ts,tsx}", "**/*.spec.{js,ts,tsx}"]
        config["transform"] = {
            r"^.+\.tsx?$": [
                f"{modules}/babel-jest",
                {
                    "babelrc": False,
                    "configFile": False,
                    "presets": [
                        f"{modules}/@babel/preset-typescript",
                        [f"{modules}/@babel/preset-react", {"runtime": "automatic"}],
                    ],
                    "plugins": [f"{modules}/@babel/plugin-transform-modules-commonjs"],
                },
            ]
        }
    changed, candidates = json.loads(Path("/work/coverage-plan.json").read_bytes())
    if changed is not None and adapter != "jest-ts":
        config.update(
            collectCoverage=True,
            coverageProvider="babel",
            coverageReporters=["json"],
            coverageDirectory="/work/coverage",
            collectCoverageFrom=list(changed),
            reporters=["/opt/proofgate/jest_coverage.cjs"],
        )
    config_path = Path("/work/proofgate-jest-config.json")
    config_path.write_text(json.dumps(config), encoding="utf-8")
    args = [
        "/usr/bin/node",
        "/opt/proofgate/node_modules/jest/bin/jest.js",
        "--config",
        str(config_path),
        "--runInBand",
        "--ci",
        "--no-cache",
        "--passWithNoTests",
        "--json",
        "--outputFile",
        str(output),
    ]
    if sys.argv[1:]:
        args.extend(["--runTestsByPath", "--", *sys.argv[1:]])
    code = subprocess.run(args, check=False).returncode
    exit_code, tests = normalize(read_json(output), root, code, adapter)
    coverage = None
    if changed is not None and adapter != "jest-ts":
        try:
            coverage = diff_coverage(
                root,
                changed,
                candidates,
                read_json(Path("/work/coverage/coverage-final.json")),
                read_json(Path("/work/jest-candidate.json")),
            )
        except (OSError, ValueError, KeyError, TypeError):
            coverage = None
    Path("/work/outcomes.json").write_text(
        json.dumps({"adapter": adapter, "tests": tests, "coverage": coverage})
    )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
