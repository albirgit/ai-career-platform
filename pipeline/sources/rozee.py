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
    if not run or run.get("status") not in (None, "SUCCEEDED"):
        log.warning("rozee: run ka status %s", run and run.get("status"))
    items = list(client.dataset(run["defaultDatasetId"]).iterate_items())
    log.info("rozee: %d jobs aayin", len(items))
    return [to_job(item) for item in items]
