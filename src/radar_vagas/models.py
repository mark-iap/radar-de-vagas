"""Schema único de uma vaga, antes e depois da classificação."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class JobPosting:
    """Vaga já no formato interno, ainda sem nota."""

    source: str
    external_id: str
    title: str
    company: str
    url: str
    location: str
    description: str
    salary_text: str | None
    salary_min: float | None
    salary_max: float | None
    salary_currency: str | None
    salary_period: str | None
    job_type: str | None
    published_at: str | None
    tags: tuple[str, ...]
    implies_remote: bool = False

    @property
    def id(self) -> str:
        return f"{self.source}:{self.external_id}"


@dataclass(frozen=True)
class ClassifiedJob:
    posting: JobPosting
    work_model: str
    seniority: str
    areas: tuple[str, ...]
    location_match: bool
    area_points: int


@dataclass(frozen=True)
class ScoredJob:
    posting: JobPosting
    work_model: str
    seniority: str
    areas: tuple[str, ...]
    location_match: bool
    score: int
    breakdown: dict[str, int]
    fingerprint: str

    @property
    def id(self) -> str:
        return self.posting.id
