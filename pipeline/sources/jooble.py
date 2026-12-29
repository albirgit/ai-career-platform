"""Jooble official REST API. Key: .env mein JOOBLE_API_KEY. Limit: roz 100 requests."""
from __future__ import annotations

import logging
import time

import requests

from pipeline.models import Job, in_pakistan, norm_city, parse_date

log = logging.getLogger(__name__)


def to_job(item: dict) -> Job:
    location = item.get("location") or ""
    title = item.get("title") or ""
    city = norm_city(location)  # sirf job ki apni location se, search wale shehar se kabhi nahi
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
          max_requests: int = 40, session: requests.Session | None = None, timeout: int = 20,
          pause: float = 2.0, sleep=time.sleep) -> list[Job]:
    """Jooble tez requests ko khaali jawab deta hai, is liye har request ke beech `pause` second.
    Khaali jawab aaye to ek dafa ruk kar dobara try (yeh bhi requests ki had mein ginta hai)."""
    if not api_key:
        raise RuntimeError("JOOBLE_API_KEY set nahi hai")
    http = session or requests.Session()
    url = f"https://{host}/api/{api_key}"
    jobs: list[Job] = []
    used = 0

    def call(keyword: str, city: str) -> tuple[list[dict], int | None]:
        resp = http.post(url, json={"keywords": keyword, "location": f"{city}, Pakistan", "page": 1},
                         timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        return data.get("jobs", []) or [], data.get("totalCount")

    for keyword in keywords:
        for city in cities:
            if used >= max_requests:
                log.info("jooble: %d requests ki had poori, baqi searches agle run mein", max_requests)
                return jobs
            if used:
                sleep(pause)
            used += 1
            try:
                items, total = call(keyword, city)
                if not items and used < max_requests:
                    sleep(pause * 2)
                    used += 1
                    items, total = call(keyword, city)
            except Exception as exc:  # ek search fail ho to baqi chalti rahein
                log.warning("jooble: '%s' / %s fail: %s", keyword, city, exc)
                continue
            kept = [to_job(item) for item in items if in_pakistan(item.get("location"))]
            jobs.extend(kept)
            log.info("jooble: '%s' / %s -> %d, Pakistan ki %d (totalCount=%s)",
                     keyword, city, len(items), len(kept), total)
    return jobs
