"""Rozee.pk via Apify actor memo23/rozee-scraper. Token: .env mein APIFY_TOKEN.

Qeemat: har job $0.001 + har run $0.005. maxItems ki had hamesha lagi rahe.
Rozee ki Terms of Service ki pabandi hamari zimmedari hai: yeh data demo/research ke liye hai.
"""
from __future__ import annotations

import logging

from pipeline.models import Job, norm_city, parse_date

log = logging.getLogger(__name__)


def _company_name(company) -> str | None:
    if isinstance(company, dict):
        if company.get("confidential"):
            return "Confidential"
        return company.get("name")
    return company


def _skills(raw) -> list[str]:
    out = []
    for s in raw or []:
        if isinstance(s, dict):
            s = s.get("name") or s.get("title") or s.get("label")
        if s:
            out.append(str(s))
    return out


def to_job(item: dict) -> Job:
    city = item.get("city")
    text_for_remote = f"{item.get('title', '')} {item.get('jobType', '')} {city or ''}".lower()
    return Job(
        source="rozee",
        source_job_id=str(item.get("jid") or item.get("url") or ""),
        title=item.get("title") or "",
        company=_company_name(item.get("company")),
        city=norm_city(city) or (city or None),
        description=item.get("description") or "",
        apply_url=item.get("applyUrl") or item.get("url") or "",
        is_remote="remote" in text_for_remote or "work from home" in text_for_remote,
        skills=_skills(item.get("skills")),
        date_posted=parse_date(item.get("datePosted")),
    )


def build_input(keywords: list[str], cities: list[str], max_items: int, max_per_query: int,
                since_days: int | None) -> dict:
    run_input = {
        "searchQueries": keywords,
        "locations": cities,
        "maxItemsPerQuery": max_per_query,
        "maxItems": max_items,
        "scrapeJobDetails": True,
        "compact": True,
        "excludeEmptyFields": True,
        "enrichEmails": False,      # band rakhein: har email $0.05
    }
    if since_days:
        run_input["sinceDays"] = since_days
    return run_input


def fetch(token: str, keywords: list[str], cities: list[str], actor: str, max_items: int,
          max_per_query: int, since_days: int | None) -> list[Job]:
    if not token:
        raise RuntimeError("APIFY_TOKEN set nahi hai")
    from apify_client import ApifyClient

    client = ApifyClient(token)
    run_input = build_input(keywords, cities, max_items, max_per_query, since_days)
    log.info("rozee: actor %s chal raha hai (maxItems=%d)", actor, max_items)
    run = client.actor(actor).call(run_input=run_input)
    if run is None:
        raise RuntimeError("Apify ne run ka koi jawab nahi diya")
    run_id = _run_field(run, "id")
    status = _run_field(run, "status")
    status = getattr(status, "value", status)
    log.info("rozee: Apify run %s, status %s", run_id, status)
    if status not in (None, "SUCCEEDED"):
        log.warning("rozee: run poora kamyab nahi (%s), jo jobs aayin woh le rahe hain", status)
    return _read_run(client, run_id)


def _run_field(run, name: str):
    """apify-client 1.x dict deta hai, 3.x ek object. Dono se field nikalo."""
    if isinstance(run, dict):
        return run.get(name)
    return getattr(run, name, None)


def _read_run(client, run_id: str) -> list[Job]:
    items = list(client.run(run_id).dataset().iterate_items())
    log.info("rozee: %d jobs aayin (run %s)", len(items), run_id)
    return [to_job(item) for item in items]


def fetch_from_run(token: str, run_id: str) -> list[Job]:
    """Pehle se chal chuke Apify run ki jobs dobara parhna (actor dobara nahi chalta, paise nahi lagte)."""
    if not token:
        raise RuntimeError("APIFY_TOKEN set nahi hai")
    from apify_client import ApifyClient

    return _read_run(ApifyClient(token), run_id)
