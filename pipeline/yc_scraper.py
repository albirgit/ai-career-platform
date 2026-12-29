"""YC jobs sirf public pages se: na login, na password, na browser.

1. Hiring companies ki list: yc-oss (public YC directory ka mirror)
2. Har company ka ycombinator.com/companies/<slug>/jobs page, jis ke data-page JSON mein jobs hoti hain

Test ke liye: YC_MAX_COMPANIES=20
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import time

import requests

log = logging.getLogger(__name__)

HIRING_URL = "https://yc-oss.github.io/api/companies/hiring.json"
BASE = "https://www.ycombinator.com"
PAUSE_SECONDS = 1.0
MAX_FAILS_IN_ROW = 15  # itne lagataar fail = block ya page badal gaya, ruk jao
_DATA_PAGE = re.compile(r'data-page="([^"]*)"')


def parse_jobs(page: str, company: dict) -> list[dict]:
    match = _DATA_PAGE.search(page)
    if not match:
        raise ValueError("data-page nahi mila (page ki shakal badal gayi?)")
    props = json.loads(html.unescape(match.group(1))).get("props", {})
    if "jobPostings" not in props:
        raise ValueError(f"jobPostings nahi mila, props: {sorted(props)}")
    jobs = []
    for p in props["jobPostings"] or []:
        url = p.get("url") or ""
        if url.startswith("/"):
            url = BASE + url
        skills = [s.get("name") if isinstance(s, dict) else s for s in p.get("skills") or []]
        details = [
            company.get("one_liner"),
            p.get("roleSpecificType") or p.get("prettyRole") or p.get("role"),
            p.get("type"),
            p.get("minExperience"),
            p.get("salaryRange"),
            p.get("visa"),
            company.get("long_description"),
        ]
        jobs.append({
            "id": p.get("id"),
            "title": p.get("title"),
            "company_name": company.get("name"),
            "location": p.get("location"),
            "description": "\n".join(str(d) for d in details if d),
            "url": url,
            "skills": [s for s in skills if s],
        })
    return jobs


def scrape_yc() -> list[dict]:
    session = requests.Session()
    session.headers["User-Agent"] = "ai-career-platform (student project)"
    resp = session.get(HIRING_URL, timeout=60)
    resp.raise_for_status()
    companies = resp.json()
    limit = int(os.environ.get("YC_MAX_COMPANIES") or 0)
    if limit:
        companies = companies[:limit]

    jobs: list[dict] = []
    failed = in_a_row = 0
    for i, company in enumerate(companies, 1):
        try:
            r = session.get(f"{BASE}/companies/{company['slug']}/jobs", timeout=30)
            r.raise_for_status()
            jobs.extend(parse_jobs(r.text, company))
            in_a_row = 0
        except Exception as exc:  # ek company tootay to baqi chalti rahein
            failed += 1
            in_a_row += 1
            log.warning("yc: %s fail: %s", company.get("slug"), exc)
            if in_a_row >= MAX_FAILS_IN_ROW:
                log.error("yc: %d lagataar fail, ruk raha hoon", in_a_row)
                break
        if i % 100 == 0:
            log.info("yc: %d/%d companies, %d jobs", i, len(companies), len(jobs))
        time.sleep(PAUSE_SECONDS)
    if companies and not jobs:
        raise RuntimeError(f"ek bhi job nahi mili ({failed} companies fail)")
    log.info("yc: %d companies fail", failed)
    return jobs
