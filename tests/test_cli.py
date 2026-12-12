import json

from radar_vagas.cli import main
from radar_vagas.pipeline import project_root
from radar_vagas.store import connect


def test_load_sample_cli(tmp_path, capsys) -> None:
    root = project_root()
    db = tmp_path / "radar.db"
    code = main(
        [
            "--db",
            str(db),
            "--criteria",
            str(root / "config" / "criteria.yaml"),
            "load-sample",
            "--sample",
            str(root / "data" / "sample_jobs.json"),
        ]
    )
    assert code == 0
    output = capsys.readouterr().out
    assert "Duplicadas removidas no lote: 2" in output
    conn = connect(db)
    assert conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"] == 24
    conn.close()


def test_collect_cli_uses_injected_source(tmp_path, monkeypatch, capsys) -> None:
    root = project_root()
    db = tmp_path / "radar.db"

    def fake_fetch(**kwargs):
        assert kwargs["limit"] == 5
        return [
            {
                "id": 7,
                "title": "Junior Data Analyst",
                "company_name": "Example Co",
                "url": "https://remotive.com/remote-jobs/data/junior-data-analyst-7",
                "candidate_required_location": "LATAM",
                "description": "<p>Remote. SQL and Python.</p>",
                "salary": "$40k - $55k",
                "tags": ["sql"],
                "job_type": "full_time",
                "publication_date": "2026-12-01T00:00:00",
                "category": "Data",
            }
        ]

    monkeypatch.setattr("radar_vagas.pipeline.fetch_jobs", fake_fetch)
    code = main(
        [
            "--db",
            str(db),
            "--criteria",
            str(root / "config" / "criteria.yaml"),
            "collect",
            "--limit",
            "5",
        ]
    )
    assert code == 0
    assert "Remotive" in capsys.readouterr().out
    conn = connect(db)
    row = conn.execute("SELECT source, title, score FROM jobs").fetchone()
    assert row["source"] == "remotive"
    assert row["title"] == "Junior Data Analyst"
    assert row["score"] > 0
    conn.close()


def test_collect_cli_reports_source_error(tmp_path, monkeypatch, capsys) -> None:
    from radar_vagas.sources.remotive import SourceError

    def fail(**kwargs):
        raise SourceError("Remotive respondeu HTTP 429.")

    monkeypatch.setattr("radar_vagas.pipeline.fetch_jobs", fail)
    code = main(
        [
            "--db",
            str(tmp_path / "radar.db"),
            "--criteria",
            str(project_root() / "config" / "criteria.yaml"),
            "collect",
        ]
    )
    assert code == 1
    assert "429" in capsys.readouterr().err


def test_sample_file_is_json_list() -> None:
    raw = json.loads((project_root() / "data" / "sample_jobs.json").read_text(encoding="utf-8"))
    assert isinstance(raw, list)
    assert len(raw) == 26
