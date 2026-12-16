import json
from pathlib import Path

import pytest

from proofgate.cli import MAX_BYTES, main


def record() -> dict[str, object]:
    return {
        "schema_version": "1",
        "revisions": dict.fromkeys(
            ("target_sha", "head_sha", "merge_base_sha"), "a" * 40
        ),
        "cell": "BH",
        "repeat_index": 0,
        "image_digest": "sha256:" + "b" * 64,
        "config_digest": "sha256:" + "c" * 64,
        "adapter_version": "fixture",
        "trust_level": "untrusted",
        "state": "completed",
        "tests": [
            {"test_id": "tests/test_count.py::test_empty", "status": "ASSERTION_FAIL"}
        ],
    }


@pytest.mark.parametrize("state", ["completed", "infrastructure_failure"])
def test_observation(tmp_path: Path, state: str) -> None:
    path = tmp_path / "observation.json"
    value = record()
    value["state"] = state
    if state == "infrastructure_failure":
        value["tests"] = []
    path.write_text(json.dumps(value))
    assert main(["validate", str(path)]) == 0


@pytest.mark.parametrize(
    "mutation", ["missing", "duplicate", "extra", "large", "malformed", "ref"]
)
def test_invalid(tmp_path: Path, mutation: str) -> None:
    value = record()
    if mutation == "missing":
        del value["tests"]
    elif mutation == "duplicate":
        value["tests"] = [{"test_id": "t", "status": "PASS"}] * 2
    elif mutation == "extra":
        value["verdict"] = "VERIFIED"
    elif mutation == "ref":
        value["revisions"] = dict.fromkeys(
            ("target_sha", "head_sha", "merge_base_sha"), "main"
        )
    payload = json.dumps(value)
    if mutation == "large":
        payload += " " * MAX_BYTES
    if mutation == "malformed":
        payload = "{"
    path = tmp_path / "bad.json"
    path.write_text(payload)
    with pytest.raises(SystemExit) as error:
        main(["validate", str(path)])
    assert error.value.code == 2


def test_duplicate_nested_fields(tmp_path: Path) -> None:
    data = json.dumps(record()).replace('"status":', '"status": "PASS", "status":')
    path = tmp_path / "ambiguous.json"
    path.write_text(data)
    with pytest.raises(SystemExit) as error:
        main(["validate", str(path)])
    assert error.value.code == 2


def test_public_schema(capsys: pytest.CaptureFixture[str]) -> None:
    root = Path(__file__).resolve().parents[1]
    assert main(["schema"]) == 0
    schema = json.loads((root / "schemas/observation-v1.json").read_bytes())
    assert json.loads(capsys.readouterr().out) == schema
    assert main(["validate", str(root / "examples/observation.json")]) == 0
