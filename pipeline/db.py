"""Supabase (Postgres) mein jobs likhna. Connection string: .env mein SUPABASE_DB_URL.

Upsert ka qaida: same job_id dobara aaye to `last_seen_at` hamesha naya ho jata hai,
aur baqi fields sirf tab badalte hain jab nayi description pehli se lambi ho.
"""
from __future__ import annotations

import json
import logging

from pipeline.models import Job, utc_now

log = logging.getLogger(__name__)

_COLS = ["job_id", "source", "source_job_id", "title", "company", "city", "is_remote",
         "description", "skills", "apply_url", "date_posted", "fetched_at", "last_seen_at", "embedding"]
_REPLACEABLE = ["source", "source_job_id", "title", "company", "city", "is_remote",
                "description", "apply_url", "date_posted"]
_BETTER = "length(excluded.description) > length(jobs.description)"


def upsert_sql() -> str:
    placeholders = ", ".join(
        "%s::jsonb" if c == "skills" else "%s::vector" if c == "embedding" else "%s" for c in _COLS
    )
    sets = [f"{c} = case when {_BETTER} then excluded.{c} else jobs.{c} end" for c in _REPLACEABLE]
    sets.append(
        "skills = (select coalesce(jsonb_agg(distinct s order by s), '[]'::jsonb) from jsonb_array_elements_text("
        "jobs.skills || excluded.skills) as s)"
    )
    sets.append(
        f"embedding = case when {_BETTER} and excluded.embedding is not null then excluded.embedding "
        "else coalesce(jobs.embedding, excluded.embedding) end"
    )
    sets.append("last_seen_at = excluded.last_seen_at")
    return (
        f"insert into jobs ({', '.join(_COLS)}) values ({placeholders}) "
        f"on conflict (job_id) do update set {', '.join(sets)} "
        "returning (xmax = 0) as inserted"
    )


def _vector(vec: list[float] | None) -> str | None:
    return None if vec is None else "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


def row_params(job: Job, seen_at: str) -> tuple:
    r = job.to_row()
    return (r["job_id"], r["source"], r["source_job_id"], r["title"], r["company"], r["city"],
            r["is_remote"], r["description"], json.dumps(r["skills"]), r["apply_url"], r["date_posted"],
            r["fetched_at"], seen_at, _vector(job.embedding))


def connect(db_url: str):
    if not db_url:
        raise RuntimeError("SUPABASE_DB_URL set nahi hai")
    import psycopg

    return psycopg.connect(db_url, autocommit=False, prepare_threshold=None)


def upsert_jobs(db_url: str, jobs: list[Job]) -> dict:
    if not jobs:
        return {"inserted": 0, "updated": 0}
    seen_at = utc_now()
    inserted = updated = 0
    with connect(db_url) as conn, conn.cursor() as cur:
        cur.executemany(upsert_sql(), [row_params(j, seen_at) for j in jobs], returning=True)
        while True:
            row = cur.fetchone()
            if row is not None:
                inserted += 1 if row[0] else 0
                updated += 0 if row[0] else 1
            if not cur.nextset():
                break
        conn.commit()
    return {"inserted": inserted, "updated": updated}


def jobs_missing_embeddings(db_url: str, limit: int = 5000) -> list[tuple]:
    with connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            "select job_id, title, company, skills, description from jobs "
            "where embedding is null order by last_seen_at desc limit %s",
            (limit,),
        )
        return cur.fetchall()


def save_embeddings(db_url: str, pairs: list[tuple[str, list[float]]]) -> int:
    with connect(db_url) as conn, conn.cursor() as cur:
        cur.executemany(
            "update jobs set embedding = %s::vector where job_id = %s",
            [(_vector(vec), job_id) for job_id, vec in pairs],
        )
        conn.commit()
    return len(pairs)
