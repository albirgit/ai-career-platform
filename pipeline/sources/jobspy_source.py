"""Indeed Pakistan + LinkedIn via the open-source JobSpy library (scraping, no API key).

LinkedIn bina login ke chalta hai aur jaldi block karta hai: block ho to ruk jao,
proxy ghuma kar bypass mat karo. LinkedIn ka data sirf prototype ke liye hai.
"""
from __future__ import annotations

import logging
import math
import time

from pipeline.models import Job, in_pakistan, norm_city, parse_date

log = logging.getLogger(__name__)


def _blank(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value)) or str(value) in {"", "nan", "NaT", "None"}


def _val(rec: dict, key: str):
    value = rec.get(key)
    return None if _blank(value) else value


def _skills(raw) -> list[str]:
    if _blank(raw):
        return []
    if isinstance(raw, (list, tuple)):
        return [str(s) for s in raw]
    return [s for s in str(raw).split(",")]


def to_job(rec: dict) -> Job:
    site = _val(rec, "site") or "unknown"
    location = _val(rec, "location")
    is_remote = bool(_val(rec, "is_remote")) or "remote" in str(location or "").lower()
    return Job(
        source=f"jobspy_{site}",
        source_job_id=str(_val(rec, "id") or _val(rec, "job_url") or ""),
        title=_val(rec, "title") or "",
        company=_val(rec, "company"),
        city=norm_city(location),
        description=_val(rec, "description") or "",
        apply_url=_val(rec, "job_url_direct") or _val(rec, "job_url") or "",
        is_remote=is_remote,
        skills=_skills(_val(rec, "skills")),
        date_posted=parse_date(_val(rec, "date_posted")),
    )


def _search(site: str, keyword: str, city: str, results: int, hours_old: int, with_description: bool):
    from jobspy import scrape_jobs

    return scrape_jobs(
        site_name=[site],
        search_term=keyword,
        location=f"{city}, Pakistan",
        country_indeed="Pakistan",
        results_wanted=results,
        hours_old=hours_old,
        linkedin_fetch_description=with_description,
        description_format="markdown",
        verbose=0,
    )


def fetch(keywords: list[str], linkedin_keywords: list[str], cities: list[str], *, results: int,
          linkedin_results: int, hours_old: int, pause: float, include_linkedin: bool = True,
          linkedin_pause: float | None = None) -> list[Job]:
    jobs: list[Job] = []
    plan = [("indeed", keywords, results, pause)]
    if include_linkedin:
        plan.append(("linkedin", linkedin_keywords, linkedin_results,
                     pause if linkedin_pause is None else linkedin_pause))

    for site, site_keywords, n, wait in plan:
        failures = 0
        for keyword in site_keywords:
            for city in cities:
                try:
                    df = _search(site, keyword, city, n, hours_old, with_description=(site == "linkedin"))
                    records = df.to_dict("records")
                    found = [to_job(r) for r in records if in_pakistan(_val(r, "location"))]
                    jobs.extend(found)
                    log.info("jobspy %s: '%s' / %s -> %d, Pakistan ki %d", site, keyword, city, len(records), len(found))
                    failures = 0
                except Exception as exc:
                    failures += 1
                    log.warning("jobspy %s: '%s' / %s fail: %s", site, keyword, city, exc)
                    if failures >= 3:  # lagataar 3 fail = shayad block. Is site ko chhor do.
                        log.warning("jobspy %s: lagataar fail, is run mein %s band", site, site)
                        break
                time.sleep(wait)
            else:
                continue
            break
    return jobs
