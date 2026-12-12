from radar_vagas.classify import classify
from radar_vagas.criteria import load_criteria
from radar_vagas.dedup import deduplicate, fingerprint
from radar_vagas.models import JobPosting
from radar_vagas.pipeline import project_root
from radar_vagas.scoring import score_job


def _scored(**overrides):
    data = dict(
        source="sample",
        external_id="1",
        title="Desenvolvedor Python Júnior",
        company="Nuvem Atlântica",
        url="https://example.com/1",
        location="Remoto — Brasil",
        description="Python e SQL.",
        salary_text="R$ 4.000",
        salary_min=4000.0,
        salary_max=4000.0,
        salary_currency="BRL",
        salary_period="month",
        job_type="full_time",
        published_at="2026-12-01",
        tags=("python",),
        implies_remote=False,
    )
    data.update(overrides)
    posting = JobPosting(**data)
    criteria = load_criteria(project_root() / "config" / "criteria.yaml")
    return score_job(classify(posting, criteria), criteria)


def test_fingerprint_ignores_accents_and_punctuation() -> None:
    assert fingerprint("Desenvolvedor Python Júnior", "Nuvem Atlântica") == fingerprint(
        "Desenvolvedor Python Junior", "Nuvem Atlantica"
    )
    assert fingerprint("Desenvolvedor Full-Stack Python", "API da Serra") == fingerprint(
        "Desenvolvedor Full Stack Python", "API da Serra"
    )
    assert fingerprint("Desenvolvedor Python Júnior", "Nuvem Atlântica") != fingerprint(
        "Pessoa Desenvolvedora Django Júnior", "Nuvem Atlântica"
    )


def test_dedup_keeps_the_more_complete_posting() -> None:
    rich = _scored(external_id="s01", published_at="2026-12-05", salary_min=4500.0)
    poor = _scored(
        external_id="s01b",
        title="Desenvolvedor Python Junior",
        published_at="2026-11-01",
        salary_text=None,
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        url="",
    )
    result = deduplicate([poor, rich])
    assert result.removed == 1
    assert result.jobs[0].posting.external_id == "s01"


def test_dedup_keeps_newer_when_completeness_ties() -> None:
    older = _scored(external_id="old", published_at="2026-01-01")
    newer = _scored(external_id="new", title="Desenvolvedor Python Junior", published_at="2026-06-01")
    result = deduplicate([older, newer])
    assert result.jobs[0].posting.external_id == "new"
