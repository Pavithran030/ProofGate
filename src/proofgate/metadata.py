"""Read public GitHub pull metadata for subsequent historical screening."""

import json
import re
from datetime import UTC, date, datetime
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlencode

from pydantic import BaseModel, Field, TypeAdapter

from proofgate.models import GitSHA


class _Ref(BaseModel):
    sha: GitSHA


class _Pull(BaseModel):
    number: int = Field(gt=0)
    title: str = Field(max_length=1024)
    merged_at: str | None
    updated_at: str
    base: _Ref
    head: _Ref


def collect(repository: str, start: date, end: date, max_pages: int) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository) or any(
        p in {".", ".."} for p in repository.split("/")
    ):
        raise ValueError("invalid repository")
    if start > end or not 1 <= max_pages <= 100:
        raise ValueError("invalid sampling window or page budget")
    population: dict[int, dict[str, object]] = {}
    exhausted = False
    for page in range(1, max_pages + 1):
        query = urlencode(
            {
                "state": "closed",
                "sort": "updated",
                "direction": "desc",
                "per_page": 100,
                "page": page,
            }
        )
        connection = HTTPSConnection("api.github.com", timeout=20)
        try:
            connection.request(
                "GET",
                f"/repos/{repository}/pulls?{query}",
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "ProofGate-research",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            response = connection.getresponse()
            if response.status != 200:
                raise OSError(f"metadata endpoint returned HTTP {response.status}")
            raw = response.read((8 << 20) + 1)
            if len(raw) > 8 << 20:
                raise ValueError("oversized metadata page")
            items = TypeAdapter(list[_Pull]).validate_json(raw, strict=True)
            for item in items:
                merged = item.merged_at
                if merged and start <= date.fromisoformat(merged[:10]) <= end:
                    # Activity during retrieval can move a PR onto a later page.
                    population.setdefault(
                        item.number,
                        {
                            "repository": repository,
                            "number": item.number,
                            "title": item.title,
                            "merged_at": merged,
                            "observed_target": item.base.sha,
                            "observed_head": item.head.sha,
                        },
                    )
            if (
                len(items) < 100
                or date.fromisoformat(items[-1].updated_at[:10]) < start
            ):
                exhausted = True
                break
        except HTTPException:
            raise OSError("incomplete metadata response") from None
        finally:
            connection.close()
    return json.dumps(
        {
            "schema_version": 1,
            "repository": repository,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "retrieved_at": datetime.now(UTC).isoformat(),
            "page_budget_exhausted": not exhausted,
            "rows": list(population.values()),
        },
        indent=2,
    ).encode()
