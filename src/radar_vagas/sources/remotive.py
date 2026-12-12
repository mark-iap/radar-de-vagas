"""Cliente da API pública da Remotive.

Documentação e termos: https://github.com/remotive-com/remote-jobs-api
Não exige chave. É preciso citar a Remotive e apontar para a URL original
de cada vaga. A própria documentação pede no máximo cerca de 4 consultas por dia
e bloqueia mais de 2 por minuto.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable

from radar_vagas.textutil import fold

API_URL = "https://remotive.com/api/remote-jobs"
USER_AGENT = "radar-de-vagas/0.1 (portfolio educacional; fonte creditada no painel)"

# Alguns slugs da documentação não batem com o nome da categoria no JSON.
CATEGORY_SLUGS = {
    "software-dev": "software development",
    "software-development": "software development",
    "data": "data and analytics",
    "customer-support": "customer service",
    "devops": "devops sysadmin",
}


class SourceError(RuntimeError):
    """A fonte não respondeu ou devolveu algo que não é uma lista de vagas."""


def fetch_jobs(
    *,
    category: str | None = None,
    search: str | None = None,
    limit: int | None = None,
    timeout: float = 20,
    urlopen: Callable[..., object] | None = None,
) -> list[dict]:
    params: dict[str, str] = {}
    if category:
        params["category"] = category
    if search:
        params["search"] = search
    if limit:
        params["limit"] = str(limit)
    url = API_URL if not params else f"{API_URL}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    opener = urlopen or urllib.request.urlopen
    try:
        with opener(request, timeout=timeout) as response:  # type: ignore[operator]
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise SourceError(f"Remotive respondeu HTTP {exc.code}.") from exc
    except urllib.error.URLError as exc:
        raise SourceError(f"Não foi possível falar com a Remotive: {exc.reason}.") from exc
    except TimeoutError as exc:
        raise SourceError("A Remotive demorou demais para responder.") from exc
    except json.JSONDecodeError as exc:
        raise SourceError("A Remotive não devolveu JSON.") from exc

    jobs = payload.get("jobs") if isinstance(payload, dict) else None
    if not isinstance(jobs, list):
        raise SourceError("Resposta da Remotive sem a lista 'jobs'.")

    filtered = [job for job in jobs if isinstance(job, dict)]
    if category:
        filtered = [job for job in filtered if _category_matches(job, category)]
    if search:
        needle = fold(search)
        filtered = [
            job
            for job in filtered
            if needle in fold(f"{job.get('title', '')} {job.get('description', '')}")
        ]
    if limit is not None:
        filtered = filtered[:limit]
    return filtered


def _category_matches(job: dict, category: str) -> bool:
    wanted = fold(category)
    target = CATEGORY_SLUGS.get(wanted, wanted)
    got = fold(str(job.get("category") or ""))
    return bool(got) and (wanted in got or target in got or got in target)
