"""Converte o JSON da Remotive, ou a amostra, para o schema único."""

from __future__ import annotations

import html
import re

from radar_vagas.models import JobPosting
from radar_vagas.salary import parse_salary

_MAX_DESCRIPTION = 5000


class InvalidPosting(ValueError):
    """O anúncio não tem título ou empresa, então não entra no banco."""


def normalize_remotive(raw: dict) -> JobPosting:
    return _build(
        source="remotive",
        external_id=str(raw.get("id") or "").strip(),
        title=_clean(raw.get("title")),
        company=_clean(raw.get("company_name")),
        url=_clean(raw.get("url")),
        location=_clean(raw.get("candidate_required_location")),
        description=html_to_text(str(raw.get("description") or "")),
        salary_text=raw.get("salary"),
        job_type=_optional(raw.get("job_type")),
        published_at=_optional(raw.get("publication_date")),
        tags=_tags(raw.get("tags"), raw.get("category")),
        implies_remote=True,
    )


def normalize_sample(raw: dict) -> JobPosting:
    return _build(
        source=str(raw.get("source") or "sample"),
        external_id=str(raw.get("external_id") or "").strip(),
        title=_clean(raw.get("title")),
        company=_clean(raw.get("company")),
        url=_clean(raw.get("url")),
        location=_clean(raw.get("location")),
        description=html_to_text(str(raw.get("description") or "")),
        salary_text=raw.get("salary_text"),
        job_type=_optional(raw.get("job_type")),
        published_at=_optional(raw.get("published_at")),
        tags=_tags(raw.get("tags"), None),
        implies_remote=False,
    )


def html_to_text(value: str) -> str:
    text = re.sub(r"(?is)<script.*?>.*?</script>", " ", value)
    text = re.sub(r"(?is)<style.*?>.*?</style>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:_MAX_DESCRIPTION]


def _build(
    *,
    source: str,
    external_id: str,
    title: str,
    company: str,
    url: str,
    location: str,
    description: str,
    salary_text: object,
    job_type: str | None,
    published_at: str | None,
    tags: tuple[str, ...],
    implies_remote: bool,
) -> JobPosting:
    if not title or not company or not external_id:
        raise InvalidPosting("vaga sem título, empresa ou id")
    parsed = parse_salary(str(salary_text) if salary_text else None)
    return JobPosting(
        source=source,
        external_id=external_id,
        title=title,
        company=company,
        url=url,
        location=location,
        description=description,
        salary_text=parsed.text,
        salary_min=parsed.min_value,
        salary_max=parsed.max_value,
        salary_currency=parsed.currency,
        salary_period=parsed.period,
        job_type=job_type,
        published_at=published_at,
        tags=tags,
        implies_remote=implies_remote,
    )


def _clean(value: object) -> str:
    return str(value or "").strip()


def _optional(value: object) -> str | None:
    text = _clean(value)
    return text or None


def _tags(values: object, category: object) -> tuple[str, ...]:
    found: list[str] = []
    if isinstance(values, list):
        found.extend(str(item).strip() for item in values if str(item).strip())
    category_text = _clean(category)
    if category_text and category_text not in found:
        found.append(category_text)
    return tuple(found)
