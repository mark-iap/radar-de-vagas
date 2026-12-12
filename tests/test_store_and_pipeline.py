import json

from radar_vagas.classify import classify
from radar_vagas.criteria import load_criteria
from radar_vagas.models import JobPosting
from radar_vagas.normalize import normalize_sample
from radar_vagas.pipeline import load_sample_file, prepare, project_root, save_sample
from radar_vagas.scoring import score_job
from radar_vagas.sources.remotive import fetch_jobs
from radar_vagas.store import JobQuery, connect, merge_jobs, query_jobs


def _criteria():
    return load_criteria(project_root() / "config" / "criteria.yaml")


def _job(external_id: str, title: str, company: str = "Acme", **overrides) -> JobPosting:
    raw = {
        "source": "sample",
        "external_id": external_id,
        "title": title,
        "company": company,
        "url": f"https://example.com/{external_id}",
        "location": "Remoto — Brasil",
        "description": "Python e SQL no anúncio.",
        "salary_text": "R$ 4.000",
        "job_type": "full_time",
        "published_at": "2026-12-01",
        "tags": ["python"],
    }
    raw.update(overrides)
    return normalize_sample(raw)


def test_sample_dataset_dedups_and_stays_in_range() -> None:
    root = project_root()
    jobs, removed, invalid = load_sample_file(root / "data" / "sample_jobs.json", _criteria())
    assert invalid == 0
    assert removed == 2
    assert len(jobs) == 24
    assert {job.posting.external_id for job in jobs}.isdisjoint({"s01b", "s17b"})
    models = {job.work_model for job in jobs}
    assert {"remote", "hybrid", "onsite"} <= models
    assert any(job.seniority in {"junior", "intern"} for job in jobs)
    for job in jobs:
        assert 0 <= job.score <= 100
        assert job.score == max(0, min(100, sum(job.breakdown.values())))
        assert job.posting.source == "sample"


def test_sql_filters_and_fingerprint_replace(tmp_path) -> None:
    criteria = _criteria()
    db = tmp_path / "radar.db"
    conn = connect(db)
    first, _ = prepare([_job("a", "Analista de Dados Júnior", company="Porto Dados")], criteria)
    merge_jobs(conn, first)

    found = query_jobs(conn, JobQuery(text="porto", areas=("data",), min_score=50))
    assert [row["external_id"] for row in found] == ["a"]
    assert query_jobs(conn, JobQuery(min_score=101)) == []
    assert query_jobs(conn, JobQuery(areas=("ai",))) == []

    weaker, _ = prepare(
        [
            _job(
                "b",
                "Analista de Dados Junior",
                company="Porto Dados",
                salary_text=None,
                url="",
                published_at="2026-01-01",
                description="SQL",
                tags=[],
            )
        ],
        criteria,
    )
    stats = merge_jobs(conn, weaker)
    assert stats.skipped == 1
    assert conn.execute("SELECT external_id FROM jobs").fetchone()["external_id"] == "a"

    stronger, _ = prepare(
        [
            _job(
                "c",
                "Analista de Dados Junior",
                company="Porto Dados",
                salary_text="R$ 5.000 - R$ 7.000",
                published_at="2026-12-10",
                description="SQL, pandas e um link completo.",
            )
        ],
        criteria,
    )
    stats = merge_jobs(conn, stronger)
    assert stats.replaced == 1
    row = conn.execute("SELECT external_id FROM jobs").fetchone()
    assert row["external_id"] == "c"
    areas = conn.execute("SELECT area FROM job_areas").fetchall()
    assert {item["area"] for item in areas} >= {"data"}
    conn.close()


def test_save_sample_roundtrip(tmp_path) -> None:
    root = project_root()
    db = tmp_path / "radar.db"
    result = save_sample(db, root / "data" / "sample_jobs.json", root / "config" / "criteria.yaml", reset=True)
    assert result.duplicates_removed == 2
    assert result.merge.inserted == 24
    conn = connect(db)
    rows = query_jobs(conn, JobQuery(work_model="onsite", salary_only=True))
    assert rows
    assert all(row["work_model"] == "onsite" and row["salary_min"] is not None for row in rows)
    conn.close()


def test_same_posting_updates_in_place(tmp_path) -> None:
    criteria = _criteria()
    conn = connect(tmp_path / "radar.db")
    original, _ = prepare([_job("a", "Desenvolvedor Python Júnior")], criteria)
    merge_jobs(conn, original)
    changed = score_job(
        classify(
            JobPosting(
                source="sample",
                external_id="a",
                title="Desenvolvedor Python Júnior",
                company="Acme",
                url="https://example.com/a",
                location="Remoto — Brasil",
                description="Agora com FastAPI.",
                salary_text="R$ 5.000",
                salary_min=5000,
                salary_max=5000,
                salary_currency="BRL",
                salary_period="month",
                job_type="full_time",
                published_at="2026-12-02",
                tags=("python", "fastapi"),
            ),
            criteria,
        ),
        criteria,
    )
    stats = merge_jobs(conn, [changed])
    assert stats.updated == 1
    assert conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"] == 1
    conn.close()


class _Body:
    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


def test_remotive_client_filters_locally_when_api_ignores_params() -> None:
    payload = {
        "jobs": [
            {"id": 1, "title": "Python Dev", "category": "Software Development", "description": "Django"},
            {"id": 2, "title": "Writer", "category": "Writing", "description": "Blog posts"},
            "lixo",
        ]
    }

    def opener(request, timeout=0):
        assert "category=software-dev" in request.full_url
        assert timeout == 20
        return _Body(payload)

    jobs = fetch_jobs(category="software-dev", search="django", limit=10, urlopen=opener)
    assert [job["id"] for job in jobs] == [1]
