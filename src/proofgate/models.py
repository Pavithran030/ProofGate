"""Portable records for individual observations. Policy decisions come later."""

import json
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

COLLECTION_FAILURES = frozenset({"IMPORT_ERROR", "COLLECTION_ERROR"})

GitSHA = Annotated[str, Field(pattern=r"^([0-9a-f]{40}|[0-9a-f]{64})$")]
Digest = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
Identifier = Annotated[
    str, Field(min_length=1, max_length=1024, pattern=r"^[^\x00-\x1f\x7f]+$")
]


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def checked_json(data: str | bytes) -> str | bytes:
    try:
        json.loads(data, object_pairs_hook=unique_fields)
    except RecursionError:
        raise ValueError("JSON nested too deeply") from None
    return data


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Revisions(Record):
    target_sha: GitSHA
    merge_base_sha: GitSHA
    head_sha: GitSHA


class Outcome(Record):
    test_id: Identifier
    status: Literal[
        "PASS",
        "ASSERTION_FAIL",
        "IMPORT_ERROR",
        "COLLECTION_ERROR",
        "BUILD_ERROR",
        "RUNTIME_ERROR",
        "SKIP",
        "XFAIL",
        "XPASS",
        "TIMEOUT",
        "NOT_RUN",
        "INFRA_ERROR",
    ]


class Observation(Record):
    """An untrusted run record, including incomplete attempts."""

    schema_version: Literal["1"]
    revisions: Revisions
    cell: Literal["BB", "HH", "BH", "HB"]
    repeat_index: Annotated[int, Field(ge=0)]
    image_digest: Digest
    config_digest: Digest
    adapter_version: Identifier
    trust_level: Literal["untrusted"]
    state: Literal["completed", "infrastructure_failure", "timeout"]
    tests: Annotated[tuple[Outcome, ...], Field(max_length=10000)]
    wall_ms: Annotated[int, Field(ge=0)] | None = None
    exit_code: Annotated[int, Field(ge=0, le=255)] | None = None
    output_digest: Digest | None = None
    # Each value contains (changed executable lines, covered changed lines).
    coverage: dict[Identifier, tuple[tuple[int, ...], tuple[int, ...]]] | None = None

    @model_validator(mode="after")
    def distinct_test_ids(self) -> Self:
        if len({test.test_id for test in self.tests}) != len(self.tests):
            raise ValueError("duplicate test identity")
        for executable, covered in (self.coverage or {}).values():
            if (
                any(n <= 0 for n in executable)
                or tuple(sorted(set(executable))) != executable
                or tuple(sorted(set(covered))) != covered
                or not set(covered) <= set(executable)
            ):
                raise ValueError("invalid coverage lines")
        return self
