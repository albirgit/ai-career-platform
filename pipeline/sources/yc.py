"""YC jobs: Albir ka purana scraper yahan judta hai.

Apna scraper `pipeline/sources/yc_scraper.py` mein rakhein, jis mein ek function ho:

    def scrape_yc() -> list[dict]:
        ...  # har job ek dict

`to_job()` neeche aam field names khud pehchan leta hai (title / company_name / location /
description / url ...). Agar aap ke scraper ke naam alag hain to `_FIELDS` mein add kar dein.
Scraper login karke data nikalta ho to use mat chalayein (account ban ho sakta hai).
"""
from __future__ import annotations

import logging

from pipeline.models import Job, in_pakistan, norm_city, parse_date

log = logging.getLogger(__name__)

_FIELDS = {
    "id": ["id", "job_id", "slug"],
    "title": ["title", "job_title", "role", "position"],
    "company": ["company", "company_name", "startup", "companyName"],
    "location": ["location", "locations", "city", "job_location"],
    "description": ["description", "job_description", "details", "summary"],
    "url": ["apply_url", "url", "link", "job_url"],
    "date": ["date_posted", "posted_at", "created_at", "date"],
    "remote": ["remote", "is_remote"],
    "skills": ["skills", "tags"],
}


def _pick(item: dict, name: str):
    for key in _FIELDS[name]:
        value = item.get(key)
        if value not in (None, "", []):
            return value
    return None


def to_job(item: dict) -> Job:
    location = _pick(item, "location")
    if isinstance(location, (list, tuple)):
        location = ", ".join(map(str, location))
    company = _pick(item, "company")
    if isinstance(company, dict):
        company = company.get("name")
    skills = _pick(item, "skills") or []
    if isinstance(skills, str):
        skills = skills.split(",")
    remote_flag = _pick(item, "remote")
    remote = bool(remote_flag) or "remote" in str(location or "").lower()
    # Sirf Pakistan ki location ko shehar do ("Hyderabad, India" Pakistan wala Hyderabad nahi)
    city = norm_city(location) if in_pakistan(location) else None
    description = _pick(item, "description") or ""
    if location and not city:  # the city column is only for Pakistan, so keep the real place in the text
        description = f"{description}\nLocation: {location}".strip()
    return Job(
        source="yc",
        source_job_id=str(_pick(item, "id") or _pick(item, "url") or ""),
        title=_pick(item, "title") or "",
        company=company,
        city=city or ("Remote" if remote else None),
        description=description,
        apply_url=_pick(item, "url") or "",
        is_remote=remote,
        skills=list(skills),
        date_posted=parse_date(_pick(item, "date")),
    )


def fetch() -> list[Job]:
    try:
        from pipeline.sources.yc_scraper import scrape_yc
    except ImportError:
        log.info("yc: yc_scraper.py abhi repo mein nahi, skip")
        return []
    items = scrape_yc() or []
    log.info("yc: %d jobs aayin", len(items))
    return [to_job(item) for item in items]
