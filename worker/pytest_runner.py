"""Guest-only pytest adapter. Outcome records are advisory evidence."""

import json
import re
import sys
from pathlib import Path

import pytest


class Recorder:
    def __init__(self, collector) -> None:
        self.outcomes: dict[str, str] = {}
        self.collector = collector

    def pytest_exception_interact(self, node, call, report):
        if not isinstance(report, pytest.CollectReport) or not report.failed:
            return
        error = call.excinfo.value if call.excinfo else None
        is_import_error = isinstance(error, ImportError) or isinstance(
            getattr(error, "__cause__", None), ImportError
        )
        self.outcomes[report.nodeid or "."] = (
            "IMPORT_ERROR" if is_import_error else "COLLECTION_ERROR"
        )

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_protocol(self, item, nextitem):
        if self.collector:
            self.collector.switch_context(item.nodeid)
        yield
        if self.collector:
            self.collector.switch_context("")

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        result = yield
        report = result.get_result()
        if report.failed and str(report.longrepr).startswith("[XPASS(strict)]"):
            status = "XPASS"
        elif report.failed:
            error = call.excinfo.value if call.excinfo else None
            # pytest.raises and pytest.fail raise Failed for an unmet expectation.
            # pytest's own usage errors use the same type without a traceback.
            unmet = isinstance(error, AssertionError) or (
                isinstance(error, pytest.fail.Exception) and error.pytrace
            )
            status = (
                "ASSERTION_FAIL" if call.when == "call" and unmet else "RUNTIME_ERROR"
            )
        elif report.skipped:
            status = "XFAIL" if hasattr(report, "wasxfail") else "SKIP"
        elif report.when == "call":
            status = "XPASS" if hasattr(report, "wasxfail") else "PASS"
        else:
            return
        self.outcomes[item.nodeid] = status


def full_suite(root):
    """Topmost test directories plus root-level test modules, as the planner sees them."""
    found = {path.name for path in root.glob("test_*.py")}
    for name in ("test", "tests"):
        for path in root.rglob(name):
            parts = path.relative_to(root).parts
            if path.is_dir() and {"test", "tests"}.isdisjoint(parts[:-1]):
                found.add("/".join(parts))
    return sorted(found)


def run_pytest(recorder, selected):
    if not selected:
        selected = full_suite(Path("."))
        if not selected:
            return pytest.ExitCode.NO_TESTS_COLLECTED
    return pytest.main(
        ["-q", "-c", "/dev/null", "--rootdir=.", "--", *selected],
        plugins=[recorder],
    )


if __name__ == "__main__":
    lines, candidates = json.loads(Path("/work/coverage-plan.json").read_text())
    collector = None
    if lines is not None:
        import coverage

        collector = coverage.Coverage(data_file=None, config_file=False)
        collector.start()
    recorder = Recorder(collector)
    sys.path.insert(0, str(Path.cwd()))
    if Path("src").is_dir():
        sys.path.insert(0, str(Path("src").resolve()))
    code = run_pytest(recorder, sys.argv[1:])
    coverage_map = None
    if collector:
        collector.stop()
    if collector and code != pytest.ExitCode.INTERRUPTED:
        try:
            coverage_map = {}
            data = collector.get_data()
            data.set_query_contexts(
                ["^" + re.escape(p) + r"(?:$|::|\[)" for p in candidates]
            )
            for path, changed in lines.items():
                _, statements, excluded, _, _ = collector.analysis2(path)
                executable = (set(statements) - set(excluded)) & set(changed)
                covered = executable & set(data.lines(str(Path(path).resolve())) or ())
                coverage_map[path] = [sorted(executable), sorted(covered)]
        except coverage.CoverageException:
            coverage_map = None
    Path("/work/outcomes.json").write_text(
        json.dumps(
            {
                "adapter": "pytest",
                "coverage": coverage_map,
                "tests": [
                    {"test_id": t, "status": s}
                    for t, s in sorted(recorder.outcomes.items())
                ],
            }
        )
    )
    raise SystemExit(code)
