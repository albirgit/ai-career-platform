"""Jooble official REST API. Key: .env mein JOOBLE_API_KEY. Limit: roz 100 requests."""
from __future__ import annotations

import logging

import requests

from pipeline.models import Job, norm_city, parse_date

log = logging.getLogger(__name__)


def to_job(item: dict, query_city: str | None = None) -> Job:
    location = item.get("location") or ""
    title = item.get("title") or ""
    city = norm_city(location) or norm_city(query_city)
    return Job(
        source="jooble",
        source_job_id=str(item.get("id") or item.get("link") or ""),
        title=title,
        company=item.get("company"),
        city=city,
        description=item.get("snippet") or "",
        apply_url=item.get("link") or "",
        is_remote="remote" in f"{title} {location} {item.get('type', '')}".lower(),
        date_posted=parse_date(item.get("updated")),
    )


def fetch(keywords: list[str], cities: list[str], api_key: str, host: str = "jooble.org",
          max_requests: int = 40, session: requests.Session | None = None, timeout: int = 20) -> list[Job]:
    if not api_key:
        raise RuntimeError("JOOBLE_API_KEY set nahi hai")
    http = session or requests.Session()
    url = f"https://{host}/api/{api_key}"
    jobs: list[Job] = []
    used = 0
    for keyword in keywords:
        for city in cities:
            if used >= max_requests:
                log.info("jooble: %d requests ki had poori, baqi searches agle run mein", max_requests)
                return jobs
            used += 1
            try:
                resp = http.post(url, json={"keywords": keyword, "location": city, "page": 1}, timeout=timeout)
                resp.raise_for_status()
                items = resp.json().get("jobs", [])
            except Exception as exc:  # ek search fail ho to baqi chalti rahein
                log.warning("jooble: '%s' / %s fail: %s", keyword, city, exc)
                continue
            jobs.extend(to_job(item, city) for item in items)
            log.info("jooble: '%s' / %s -> %d", keyword, city, len(items))
    return jobs
