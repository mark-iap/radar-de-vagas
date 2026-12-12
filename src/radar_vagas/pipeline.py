"""Liga normalização, nota, deduplicação e gravação."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from radar_vagas.classify import classify
from radar_vagas.criteria import Criteria, load_criteria
from radar_vagas.dedup import deduplicate
from radar_vagas.models import JobPosting, ScoredJob
from radar_vagas.normalize import InvalidPosting, normalize_remotive, normalize_sample
from radar_vagas.scoring import score_job
from radar_vagas.sources.remotive import fetch_jobs
from radar_vagas.store import MergeStats, connect, merge_jobs, reset_database


@dataclass(frozen=True)
class CollectResult:
    fetched: int
    invalid: int
    duplicates_removed: int
    merge: MergeStats


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "config" / "criteria.yaml").is_file():
            return parent
    raise FileNotFoundError("Não achei config/criteria.yaml a partir do pacote.")


def default_paths() -> tuple[Path, Path, Path]:
    root = project_root()
    return root / "config" / "criteria.yaml", root / "data" / "sample_jobs.json", root / "data" / "radar.db"


def prepare(postings: list[JobPosting], criteria: Criteria) -> tuple[list[ScoredJob], int]:
    scored = [score_job(classify(posting, criteria), criteria) for posting in postings]
    result = deduplicate(scored)
    return result.jobs, result.removed


def load_sample_file(path: Path, criteria: Criteria) -> tuple[list[ScoredJob], int, int]:
    raw_jobs = json.loads(path.read_text(encoding="utf-8"))
    postings, invalid = _normalize_many(raw_jobs, normalize_sample)
    ready, removed = prepare(postings, criteria)
    return ready, removed, invalid


def collect_remotive(
    conn: sqlite3.Connection,
    criteria: Criteria,
    *,
    category: str | None = None,
    search: str | None = None,
    limit: int | None = None,
) -> CollectResult:
    raw_jobs = fetch_jobs(
        category=category if category is not None else criteria.collect_category,
        search=search if search is not None else criteria.collect_search,
        limit=limit if limit is not None else criteria.collect_limit,
    )
    postings, invalid = _normalize_many(raw_jobs, normalize_remotive)
    ready, removed = prepare(postings, criteria)
    stats = merge_jobs(conn, ready)
    return CollectResult(
        fetched=len(raw_jobs),
        invalid=invalid,
        duplicates_removed=removed,
        merge=stats,
    )


def save_sample(db_path: Path, sample_path: Path, criteria_path: Path, *, reset: bool) -> CollectResult:
    criteria = load_criteria(criteria_path)
    jobs, removed, invalid = load_sample_file(sample_path, criteria)
    conn = reset_database(db_path) if reset else connect(db_path)
    try:
        stats = merge_jobs(conn, jobs)
    finally:
        conn.close()
    return CollectResult(fetched=len(jobs) + removed + invalid, invalid=invalid, duplicates_removed=removed, merge=stats)


def _normalize_many(raw_jobs: list[dict], normalizer) -> tuple[list[JobPosting], int]:
    postings: list[JobPosting] = []
    invalid = 0
    for raw in raw_jobs:
        try:
            postings.append(normalizer(raw))
        except InvalidPosting:
            invalid += 1
    return postings, invalid
