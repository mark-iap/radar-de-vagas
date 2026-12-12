from radar_vagas.classify import classify
from radar_vagas.criteria import load_criteria
from radar_vagas.models import JobPosting
from radar_vagas.normalize import normalize_remotive
from radar_vagas.pipeline import project_root
from radar_vagas.scoring import score_job
from radar_vagas.textutil import contains_keyword


def _posting(**overrides) -> JobPosting:
    data = dict(
        source="sample",
        external_id="1",
        title="Pessoa desenvolvedora",
        company="Exemplo",
        url="https://example.com/vaga",
        location="Cidade",
        description="",
        salary_text=None,
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        job_type="full_time",
        published_at="2026-12-01",
        tags=(),
        implies_remote=False,
    )
    data.update(overrides)
    return JobPosting(**data)


def test_keyword_respects_word_boundaries() -> None:
    assert contains_keyword("banco de dados", "dados")
    assert not contains_keyword("database administrator", "data")
    assert not contains_keyword("mande um email", "ai")
    assert contains_keyword("vaga de IA generativa", "ia")
    assert contains_keyword("generative ai product", "ai")


def test_work_model_hybrid_when_remote_and_onsite() -> None:
    criteria = load_criteria(project_root() / "config" / "criteria.yaml")
    job = classify(
        _posting(title="Analista", description="Pode ser remote ou presencial."),
        criteria,
    )
    assert job.work_model == "hybrid"


def test_remotive_job_defaults_to_remote_without_contrary_signal() -> None:
    criteria = load_criteria(project_root() / "config" / "criteria.yaml")
    posting = normalize_remotive(
        {
            "id": 99,
            "title": "Backend Engineer",
            "company_name": "Example",
            "url": "https://remotive.com/remote-jobs/software-dev/backend-engineer-99",
            "candidate_required_location": "Europe",
            "description": "Build APIs.",
            "salary": "",
            "tags": [],
            "job_type": "full_time",
            "publication_date": "2026-12-01T00:00:00",
        }
    )
    assert classify(posting, criteria).work_model == "remote"


def test_seniority_uses_title_and_lead_wins() -> None:
    criteria = load_criteria(project_root() / "config" / "criteria.yaml")
    assert classify(_posting(title="Estágio em Dados"), criteria).seniority == "intern"
    assert classify(_posting(title="Analista Python Júnior"), criteria).seniority == "junior"
    assert classify(_posting(title="Engenheira de Dados Pleno"), criteria).seniority == "mid"
    assert classify(_posting(title="Tech Lead de Dados"), criteria).seniority == "lead"
    assert classify(_posting(title="Desenvolvedor Python"), criteria).seniority == "unknown"


def test_short_keywords_in_the_description_do_not_create_an_area() -> None:
    criteria = load_criteria(project_root() / "config" / "criteria.yaml")
    job = classify(
        _posting(
            title="Freelance Copywriter",
            description="Unlimited phone, text, and data. Review AI-generated briefs for the client.",
            tags=(),
        ),
        criteria,
    )
    assert job.areas == ()


def test_sql_in_the_description_still_counts_as_data() -> None:
    criteria = load_criteria(project_root() / "config" / "criteria.yaml")
    job = classify(
        _posting(title="Backend Engineer", description="You will write SQL queries.", tags=()),
        criteria,
    )
    assert job.areas == ("data",)


def test_area_points_are_capped() -> None:
    criteria = load_criteria(project_root() / "config" / "criteria.yaml")
    job = classify(
        _posting(
            title="Estágio em Data Science",
            description="Python, pandas, SQL e machine learning.",
        ),
        criteria,
    )
    assert set(job.areas) == {"python", "data", "ai"}
    assert job.area_points == criteria.area_cap


def test_canonical_junior_python_job_scores_92() -> None:
    criteria = load_criteria(project_root() / "config" / "criteria.yaml")
    posting = normalize_remotive(
        {
            "id": 1,
            "url": "https://remotive.com/remote-jobs/software-dev/example-1",
            "title": "Junior Python Developer",
            "company_name": "Example Co",
            "category": "Software Development",
            "tags": ["python"],
            "job_type": "full_time",
            "publication_date": "2026-12-01T00:00:00",
            "candidate_required_location": "Worldwide",
            "salary": "$60k - $75k",
            "description": "<p>Remote role. Python and SQL.</p>",
        }
    )
    scored = score_job(classify(posting, criteria), criteria)
    assert scored.areas == ("python", "data")
    assert scored.work_model == "remote"
    assert scored.seniority == "junior"
    assert scored.location_match is True
    assert scored.breakdown == {
        "areas": 28,
        "work_model": 20,
        "seniority": 24,
        "salary": 10,
        "location": 10,
    }
    assert scored.score == 92
    assert scored.posting.salary_min == 60_000
    assert "Python and SQL" in scored.posting.description
    assert "<p>" not in scored.posting.description
