"""Data layer: Hamza's ML functions and Albir's database, with stand-ins until ready."""
import csv
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent
sys.path.append(str(HERE.parent))  # lets us import the team's ml/ folder

# No fallback on purpose: if the ML code cannot be imported, the app must not start.
from ml import CVReadError, load_model, normalise_skills, parse_cv, rank_jobs, skill_label

_cache = {"at": 0.0, "value": None}


@lru_cache
def get_db():
    url, key = os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY")
    if not (url and key):
        return None
    from supabase import create_client
    return create_client(url, key)


def _db_jobs(db, recent_only=True):
    jobs, start = [], 0
    columns = ("job_id,source,title,company,city,is_remote,description,"
               "skills,apply_url,date_posted,embedding")
    # same 45-day cutoff as match_jobs() in the database schema
    cutoff = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
    while True:  # Supabase returns at most 1000 rows per request
        query = db.table("jobs").select(columns)
        if recent_only:
            query = query.gte("last_seen_at", cutoff)
        rows = query.order("job_id").range(start, start + 999).execute().data
        jobs += rows
        if len(rows) < 1000:
            break
        start += 1000
    for job in jobs:  # pgvector values arrive as text
        if isinstance(job.get("embedding"), str):
            job["embedding"] = json.loads(job["embedding"])
    return jobs


def load_jobs():
    """Returns (jobs, is_sample). Cached for one hour."""
    if _cache["value"] and time.time() - _cache["at"] < 3600:
        return _cache["value"]
    db = get_db()
    if db:
        try:
            try:
                jobs = _db_jobs(db)
            except Exception as error:
                if "last_seen_at" not in str(error):
                    raise
                jobs = _db_jobs(db, recent_only=False)  # the table has no such column
            if jobs:
                _cache.update(at=time.time(), value=(jobs, False))
                return jobs, False
        except Exception as error:
            print("Could not read jobs table:", error)
    with open(HERE / "sample_jobs.csv", newline="", encoding="utf-8-sig") as f:
        jobs = list(csv.DictReader(f))
    for job in jobs:
        job["skills"] = normalise_skills(job["skills"])
        job["is_remote"] = job["is_remote"] == "True"
    return jobs, True


@lru_cache
def load_courses():
    """courses.json, keyed by the skill names the ML uses (nodejs -> node.js)."""
    raw = json.loads((HERE / "courses.json").read_text(encoding="utf-8"))
    courses = {}
    for topic, links in raw.items():
        courses.setdefault(normalise_skills([topic])[0], []).extend(links)
    return courses


def save_application(session_id, job_id):
    db = get_db()
    if db:
        db.table("applications").insert({
            "session_id": session_id, "job_id": job_id,
            "applied_at": datetime.now(timezone.utc).isoformat()}).execute()


def delete_applications(session_id):
    db = get_db()
    if db:
        db.table("applications").delete().eq("session_id", session_id).execute()
