"""SQLite: uma tabela de vagas e uma tabela de áreas (N para N)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from radar_vagas.dedup import rank_job, rank_key
from radar_vagas.models import ScoredJob
from radar_vagas.textutil import fold

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    url TEXT,
    location TEXT,
    description TEXT,
    search_text TEXT NOT NULL,
    salary_text TEXT,
    salary_min REAL,
    salary_max REAL,
    salary_currency TEXT,
    salary_period TEXT,
    job_type TEXT,
    published_at TEXT,
    tags_json TEXT NOT NULL,
    work_model TEXT NOT NULL,
    seniority TEXT NOT NULL,
    areas_json TEXT NOT NULL,
    location_match INTEGER NOT NULL,
    score INTEGER NOT NULL,
    breakdown_json TEXT NOT NULL,
    collected_at TEXT NOT NULL,
    UNIQUE (source, external_id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_fingerprint ON jobs (fingerprint);
CREATE INDEX IF NOT EXISTS idx_jobs_score ON jobs (score DESC);

CREATE TABLE IF NOT EXISTS job_areas (
    job_id TEXT NOT NULL,
    area TEXT NOT NULL,
    PRIMARY KEY (job_id, area),
    FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE
);
"""


@dataclass(frozen=True)
class JobQuery:
    text: str = ""
    areas: tuple[str, ...] = ()
    work_model: str | None = None
    seniority: str | None = None
    min_score: int = 0
    salary_only: bool = False
    source: str | None = None


@dataclass(frozen=True)
class MergeStats:
    inserted: int
    updated: int
    replaced: int
    skipped: int


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def reset_database(path: Path) -> sqlite3.Connection:
    if path.exists():
        path.unlink()
    return connect(path)


def merge_jobs(conn: sqlite3.Connection, jobs: list[ScoredJob]) -> MergeStats:
    inserted = updated = replaced = skipped = 0
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    for job in jobs:
        by_fingerprint = conn.execute(
            "SELECT * FROM jobs WHERE fingerprint = ?",
            (job.fingerprint,),
        ).fetchone()
        same_id = conn.execute("SELECT id FROM jobs WHERE id = ?", (job.id,)).fetchone()

        if by_fingerprint is None and same_id is None:
            _insert(conn, job, now)
            inserted += 1
            continue

        if by_fingerprint is not None and by_fingerprint["id"] != job.id:
            existing_rank = rank_key(
                salary_min=by_fingerprint["salary_min"],
                url=by_fingerprint["url"],
                location=by_fingerprint["location"],
                description=by_fingerprint["description"],
                tags=tuple(json.loads(by_fingerprint["tags_json"])),
                published_at=by_fingerprint["published_at"],
                score=int(by_fingerprint["score"]),
            )
            if rank_job(job) >= existing_rank:
                _delete(conn, by_fingerprint["id"])
                _insert(conn, job, now)
                replaced += 1
            else:
                skipped += 1
            continue

        _delete(conn, job.id)
        _insert(conn, job, now)
        updated += 1

    conn.commit()
    return MergeStats(inserted=inserted, updated=updated, replaced=replaced, skipped=skipped)


def query_jobs(conn: sqlite3.Connection, filters: JobQuery | None = None) -> list[sqlite3.Row]:
    filters = filters or JobQuery()
    clauses = ["j.score >= :min_score"]
    params: dict[str, object] = {"min_score": filters.min_score}
    if filters.work_model:
        clauses.append("j.work_model = :work_model")
        params["work_model"] = filters.work_model
    if filters.seniority:
        clauses.append("j.seniority = :seniority")
        params["seniority"] = filters.seniority
    if filters.salary_only:
        clauses.append("j.salary_min IS NOT NULL")
    if filters.source:
        clauses.append("j.source = :source")
        params["source"] = filters.source
    if filters.text.strip():
        safe = fold(filters.text).strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses.append("j.search_text LIKE :text ESCAPE '\\'")
        params["text"] = f"%{safe}%"

    join = ""
    if filters.areas:
        keys = []
        for index, area in enumerate(filters.areas):
            key = f"area_{index}"
            keys.append(f":{key}")
            params[key] = area
        join = "JOIN job_areas ja ON ja.job_id = j.id"
        clauses.append(f"ja.area IN ({', '.join(keys)})")

    sql = f"""
        SELECT DISTINCT j.*
        FROM jobs j
        {join}
        WHERE {" AND ".join(clauses)}
        ORDER BY j.score DESC, j.published_at DESC, j.title COLLATE NOCASE ASC
    """
    return list(conn.execute(sql, params))


def count_jobs(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS total FROM jobs").fetchone()
    return int(row["total"])


def _insert(conn: sqlite3.Connection, job: ScoredJob, collected_at: str) -> None:
    posting = job.posting
    search_text = fold(
        " ".join(
            [
                posting.title,
                posting.company,
                posting.location,
                posting.description,
                " ".join(posting.tags),
                " ".join(job.areas),
            ]
        )
    )
    conn.execute(
        """
        INSERT INTO jobs (
            id, source, external_id, fingerprint, title, company, url, location,
            description, search_text, salary_text, salary_min, salary_max,
            salary_currency, salary_period, job_type, published_at, tags_json,
            work_model, seniority, areas_json, location_match, score,
            breakdown_json, collected_at
        ) VALUES (
            :id, :source, :external_id, :fingerprint, :title, :company, :url, :location,
            :description, :search_text, :salary_text, :salary_min, :salary_max,
            :salary_currency, :salary_period, :job_type, :published_at, :tags_json,
            :work_model, :seniority, :areas_json, :location_match, :score,
            :breakdown_json, :collected_at
        )
        """,
        {
            "id": job.id,
            "source": posting.source,
            "external_id": posting.external_id,
            "fingerprint": job.fingerprint,
            "title": posting.title,
            "company": posting.company,
            "url": posting.url or None,
            "location": posting.location or None,
            "description": posting.description or None,
            "search_text": search_text,
            "salary_text": posting.salary_text,
            "salary_min": posting.salary_min,
            "salary_max": posting.salary_max,
            "salary_currency": posting.salary_currency,
            "salary_period": posting.salary_period,
            "job_type": posting.job_type,
            "published_at": posting.published_at,
            "tags_json": json.dumps(list(posting.tags), ensure_ascii=False),
            "work_model": job.work_model,
            "seniority": job.seniority,
            "areas_json": json.dumps(list(job.areas), ensure_ascii=False),
            "location_match": int(job.location_match),
            "score": job.score,
            "breakdown_json": json.dumps(job.breakdown, ensure_ascii=False),
            "collected_at": collected_at,
        },
    )
    conn.executemany(
        "INSERT INTO job_areas (job_id, area) VALUES (?, ?)",
        [(job.id, area) for area in job.areas],
    )


def _delete(conn: sqlite3.Connection, job_id: str) -> None:
    conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
