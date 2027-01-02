"""Classification profile from the target commit, with bounded YAML decoding."""

import hashlib
from typing import Annotated, Literal

import yaml  # type: ignore[import-untyped]
from pydantic import Field, StrictInt, field_validator

from proofgate.git import InventoryError, ObjectReader
from proofgate.models import Record

Glob = Annotated[
    str, Field(min_length=1, max_length=200, pattern=r"^[a-zA-Z0-9_.*?/-]+$")
]


class Profile(Record):
    schema_version: StrictInt = Field(ge=1, le=1)
    mode: Literal["report"] = "report"
    adapter: Literal["pytest", "jest", "go", "jest-ts"] = "pytest"
    protected_paths: Annotated[tuple[Glob, ...], Field(max_length=64)] = ()

    @field_validator("protected_paths")
    @classmethod
    def reject_unmatchable_globs(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        # "docs/" or "/src/**" can never match a repository path, so accepting them
        # would silently leave the intended files unprotected.
        if any(part in {"", ".", ".."} for glob in value for part in glob.split("/")):
            raise ValueError("protected path glob can never match")
        return value


class ProfileError(ValueError):
    """Trusted configuration does not conform to the profile schema."""


def load_profile(reader: ObjectReader, target: str) -> tuple[Profile, str]:
    entry = reader.git("ls-tree", "-z", target, "--", ".proofgate.yml", limit=1024)
    if not entry:
        profile = Profile(schema_version=1)
        raw = profile.model_dump_json().encode()
    else:
        if not entry.startswith(b"100644 blob "):
            raise InventoryError("unsupported trusted configuration file mode")
        raw = reader.git("cat-file", "blob", target + ":.proofgate.yml", limit=65536)
        profile = parse_profile(raw)
    return profile, "sha256:" + hashlib.sha256(raw).hexdigest()


def parse_profile(raw: bytes) -> Profile:
    if len(raw) > 65536:
        raise ValueError("oversized profile")
    nodes = 0
    depth = 0
    try:
        for event in yaml.parse(raw, Loader=yaml.SafeLoader):
            nodes += 1
            if (
                nodes > 512
                or getattr(event, "anchor", None)
                or getattr(event, "tag", None)
            ):
                raise ValueError("unsupported YAML structure")
            if isinstance(event, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
                depth += 1
            elif isinstance(event, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
                depth -= 1
            if depth > 3:
                raise ValueError("profile nested too deeply")
        root = yaml.compose(raw, Loader=yaml.SafeLoader)
        if not isinstance(root, yaml.MappingNode):
            raise ProfileError("expected a mapping")
        keys = set()
        for key, _ in root.value:
            if key.tag != "tag:yaml.org,2002:str" or key.value in keys:
                raise ValueError("invalid or duplicate profile key")
            keys.add(key.value)
        data = yaml.safe_load(raw)
    except yaml.YAMLError:
        raise ValueError("invalid profile YAML") from None
    if isinstance(data.get("protected_paths"), list):
        data["protected_paths"] = tuple(data["protected_paths"])
    return Profile.model_validate(data)
