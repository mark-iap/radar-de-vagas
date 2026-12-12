"""Junta anúncios que são a mesma vaga com título escrito de outro jeito."""

from __future__ import annotations

import re
from dataclasses import dataclass

from radar_vagas.models import ScoredJob
from radar_vagas.textutil import fold


@dataclass(frozen=True)
class DedupResult:
    jobs: list[ScoredJob]
    removed: int


def fingerprint(title: str, company: str) -> str:
    return f"{_norm(company)}::{_norm(title)}"


def rank_key(
    *,
    salary_min: float | None,
    url: str | None,
    location: str | None,
    description: str | None,
    tags: tuple[str, ...] | list[str],
    published_at: str | None,
    score: int,
) -> tuple[int, str, int]:
    """Quanto maior, mais vale a pena ficar com este anúncio.

    Completude vem primeiro (salário, link, local, texto, tags),
    depois a data de publicação e, por último, a nota.
    """
    richness = sum(
        [
            salary_min is not None,
            bool(url),
            bool(location),
            bool(description),
            bool(tags),
        ]
    )
    return (richness, published_at or "", score)


def rank_job(job: ScoredJob) -> tuple[int, str, int]:
    posting = job.posting
    return rank_key(
        salary_min=posting.salary_min,
        url=posting.url,
        location=posting.location,
        description=posting.description,
        tags=posting.tags,
        published_at=posting.published_at,
        score=job.score,
    )


def deduplicate(jobs: list[ScoredJob]) -> DedupResult:
    best: dict[str, ScoredJob] = {}
    order: list[str] = []
    removed = 0
    for job in jobs:
        current = best.get(job.fingerprint)
        if current is None:
            best[job.fingerprint] = job
            order.append(job.fingerprint)
            continue
        removed += 1
        if rank_job(job) >= rank_job(current):
            best[job.fingerprint] = job
    return DedupResult(jobs=[best[key] for key in order], removed=removed)


def _norm(value: str) -> str:
    folded = fold(value)
    collapsed = re.sub(r"[^a-z0-9]+", " ", folded).strip()
    return re.sub(r"\s+", " ", collapsed)
