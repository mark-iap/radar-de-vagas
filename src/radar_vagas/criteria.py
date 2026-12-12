"""Carrega config/criteria.yaml para um objeto fácil de testar."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class AreaRule:
    key: str
    label: str
    points: int
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Criteria:
    areas: tuple[AreaRule, ...]
    area_cap: int
    work_model_points: dict[str, int]
    work_model_keywords: dict[str, tuple[str, ...]]
    seniority_points: dict[str, int]
    seniority_keywords: dict[str, tuple[str, ...]]
    seniority_order: tuple[str, ...]
    salary_points: int
    location_points: int
    location_keywords: tuple[str, ...]
    description_min_length: int
    description_short_allow: tuple[str, ...]
    collect_category: str | None
    collect_search: str | None
    collect_limit: int | None


def load_criteria(path: Path) -> Criteria:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Config inválida: {path}")

    areas: list[AreaRule] = []
    for key, spec in (raw.get("areas") or {}).items():
        areas.append(
            AreaRule(
                key=str(key),
                label=str(spec.get("label") or key),
                points=int(spec["points"]),
                keywords=tuple(str(item) for item in spec.get("keywords") or []),
            )
        )

    collect = raw.get("collect") or {}
    limit = collect.get("limit")
    return Criteria(
        areas=tuple(areas),
        area_cap=int(raw["area_cap"]),
        work_model_points={str(k): int(v) for k, v in raw["work_model_points"].items()},
        work_model_keywords=_keyword_map(raw["work_model_keywords"]),
        seniority_points={str(k): int(v) for k, v in raw["seniority_points"].items()},
        seniority_keywords=_keyword_map(raw["seniority_keywords"]),
        seniority_order=("lead", "senior", "mid", "junior", "intern"),
        salary_points=int(raw["salary_points"]),
        location_points=int(raw["location_points"]),
        location_keywords=tuple(str(item) for item in raw["location_keywords"]),
        description_min_length=int(raw["description_min_length"]),
        description_short_allow=tuple(str(item) for item in raw["description_short_allow"]),
        collect_category=_optional_str(collect.get("category")),
        collect_search=_optional_str(collect.get("search")),
        collect_limit=int(limit) if limit not in (None, "") else None,
    )


def _keyword_map(raw: dict) -> dict[str, tuple[str, ...]]:
    return {str(key): tuple(str(item) for item in values) for key, values in raw.items()}


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
