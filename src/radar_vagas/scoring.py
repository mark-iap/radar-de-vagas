"""Soma a nota de 0 a 100. Cada parte fica registrada para explicar a vaga."""

from __future__ import annotations

from radar_vagas.criteria import Criteria
from radar_vagas.dedup import fingerprint
from radar_vagas.models import ClassifiedJob, ScoredJob


def score_job(classified: ClassifiedJob, criteria: Criteria) -> ScoredJob:
    posting = classified.posting
    work_points = criteria.work_model_points.get(classified.work_model, 0)
    seniority_points = criteria.seniority_points.get(classified.seniority, 0)
    salary_points = criteria.salary_points if posting.salary_min is not None else 0
    location_points = criteria.location_points if classified.location_match else 0
    breakdown = {
        "areas": classified.area_points,
        "work_model": work_points,
        "seniority": seniority_points,
        "salary": salary_points,
        "location": location_points,
    }
    total = sum(breakdown.values())
    return ScoredJob(
        posting=posting,
        work_model=classified.work_model,
        seniority=classified.seniority,
        areas=classified.areas,
        location_match=classified.location_match,
        score=max(0, min(100, total)),
        breakdown=breakdown,
        fingerprint=fingerprint(posting.title, posting.company),
    )
