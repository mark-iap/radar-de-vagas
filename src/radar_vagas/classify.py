"""Descobre modelo de trabalho, senioridade e áreas a partir do texto."""

from __future__ import annotations

from radar_vagas.criteria import Criteria
from radar_vagas.models import ClassifiedJob, JobPosting
from radar_vagas.textutil import contains_any, contains_keyword, fold


def classify(posting: JobPosting, criteria: Criteria) -> ClassifiedJob:
    areas: list[str] = []
    area_points = 0
    for rule in criteria.areas:
        if _area_matches(posting, rule.keywords, criteria):
            areas.append(rule.key)
            area_points += rule.points
    area_points = min(area_points, criteria.area_cap)

    return ClassifiedJob(
        posting=posting,
        work_model=_work_model(posting, criteria),
        seniority=_seniority(posting.title, criteria),
        areas=tuple(areas),
        location_match=contains_any(posting.location, criteria.location_keywords),
        area_points=area_points,
    )


def _area_matches(posting: JobPosting, keywords: tuple[str, ...], criteria: Criteria) -> bool:
    title_and_tags = " ".join([posting.title, " ".join(posting.tags)])
    allowed_short = {fold(word) for word in criteria.description_short_allow}
    for keyword in keywords:
        if contains_keyword(title_and_tags, keyword):
            return True
        folded = fold(keyword)
        specific = " " in folded or len(folded) >= criteria.description_min_length or folded in allowed_short
        if specific and contains_keyword(posting.description, keyword):
            return True
    return False


def _work_model(posting: JobPosting, criteria: Criteria) -> str:
    blob = " ".join([posting.title, posting.location, posting.description])
    keywords = criteria.work_model_keywords
    hybrid = contains_any(blob, keywords.get("hybrid", ()))
    onsite = contains_any(blob, keywords.get("onsite", ()))
    remote = contains_any(blob, keywords.get("remote", ()))
    if hybrid or (remote and onsite):
        return "hybrid"
    if onsite:
        return "onsite"
    if remote or posting.implies_remote:
        return "remote"
    return "unknown"


def _seniority(title: str, criteria: Criteria) -> str:
    for level in criteria.seniority_order:
        words = criteria.seniority_keywords.get(level, ())
        if contains_any(title, words):
            return level
    return "unknown"
