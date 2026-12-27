"""Jobs ki pipeline: sources -> ek format -> dedup -> skills + embedding -> Supabase.

Misalein:
    python -m pipeline.fetch_jobs --dry-run                       # database ke baghair, data/last_run.csv mein
    python -m pipeline.fetch_jobs --sources rozee --rozee-max-items 1500 --rozee-since-days 30   # pehla bara run
    python -m pipeline.fetch_jobs                                 # roz ka run (GitHub Actions yehi chalata hai)
    python -m pipeline.fetch_jobs --backfill-embeddings           # purani jobs ki embeddings bharna
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
from collections import Counter
from pathlib import Path

from pipeline import config, enrich
from pipeline.models import Job, dedup

log = logging.getLogger("pipeline")
ALL_SOURCES = ["rozee", "jooble", "jobspy", "yc"]


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def run_source(name: str, args) -> list[Job]:
    if name == "jooble":
        from pipeline.sources import jooble
        return jooble.fetch(config.KEYWORDS, config.CITIES, _env("JOOBLE_API_KEY"),
                            host=_env("JOOBLE_HOST") or config.JOOBLE_HOST,
                            max_requests=args.jooble_max_requests)
    if name == "rozee":
        from pipeline.sources import rozee
        if args.rozee_from_run:
            return rozee.fetch_from_run(_env("APIFY_TOKEN"), args.rozee_from_run)
        return rozee.fetch(_env("APIFY_TOKEN"), config.KEYWORDS, config.CITIES, config.ROZEE_ACTOR,
                           max_items=args.rozee_max_items, max_per_query=config.ROZEE_MAX_PER_QUERY,
                           since_days=args.rozee_since_days)
    if name == "jobspy":
        from pipeline.sources import jobspy_source
        return jobspy_source.fetch(config.KEYWORDS, config.LINKEDIN_KEYWORDS, config.CITIES,
                                   results=config.JOBSPY_RESULTS_PER_SEARCH,
                                   linkedin_results=config.LINKEDIN_RESULTS_PER_SEARCH,
                                   hours_old=config.JOBSPY_HOURS_OLD, pause=config.JOBSPY_PAUSE_SECONDS,
                                   linkedin_pause=config.LINKEDIN_PAUSE_SECONDS,
                                   include_linkedin=not args.no_linkedin)
    if name == "yc":
        from pipeline.sources import yc
        return yc.fetch()
    raise ValueError(f"source '{name}' maloom nahi. In mein se chunein: {', '.join(ALL_SOURCES)}")


def write_csv(path: Path, jobs: list[Job]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(jobs[0].to_row().keys()) + ["has_embedding"] if jobs else ["job_id"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for job in jobs:
            row = job.to_row()
            row["skills"] = json.dumps(row["skills"])
            row["has_embedding"] = job.embedding is not None
            writer.writerow(row)


def write_summary(lines: list[str]) -> None:
    text = "\n".join(lines)
    print(text)
    summary_file = _env("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def backfill(db_url: str) -> int:
    from pipeline import db
    rows = db.jobs_missing_embeddings(db_url)
    if not rows:
        print("Sab jobs ki embeddings pehle se hain.")
        return 0
    texts = [enrich.job_text(t, c, s or [], d or "") for _, t, c, s, d in rows]
    vectors = enrich.embed_rows(texts)
    if vectors is None:
        print("ml/embed.py abhi nahi hai: backfill nahi ho saka.")
        return 1
    n = db.save_embeddings(db_url, [(row[0], vec) for row, vec in zip(rows, vectors)])
    print(f"{n} jobs ki embeddings bhar di gayin.")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Jobs fetch karke Supabase mein daalna")
    p.add_argument("--sources", default=",".join(ALL_SOURCES), help="comma se alag: rozee,jooble,jobspy,yc")
    p.add_argument("--dry-run", action="store_true", help="database mein na likho, sirf CSV")
    p.add_argument("--out", default="data/last_run.csv", help="dry-run ki CSV kahan likhni hai")
    p.add_argument("--no-linkedin", action="store_true", help="JobSpy mein sirf Indeed")
    p.add_argument("--no-ml", action="store_true", help="skills/embedding mat chalao")
    p.add_argument("--jooble-max-requests", type=int, default=config.JOOBLE_MAX_REQUESTS_PER_RUN)
    p.add_argument("--rozee-max-items", type=int, default=config.ROZEE_MAX_ITEMS_PER_RUN)
    p.add_argument("--rozee-since-days", type=int, default=config.ROZEE_SINCE_DAYS)
    p.add_argument("--rozee-from-run", default="", help="pehle se chale Apify run ki id: actor dobara chalaye baghair us ki jobs lo")
    p.add_argument("--backfill-embeddings", action="store_true")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    db_url = _env("SUPABASE_DB_URL")
    if args.backfill_embeddings:
        return backfill(db_url)

    if not args.dry_run and not db_url:
        # Scraping se pehle hi rok do, warna saari jobs nikal kar aakhir mein zaya hoti hain
        write_summary(["## Jobs pipeline run", "",
                       "- SUPABASE_DB_URL set nahi hai: database ke baghair jobs save nahi ho sakti.",
                       "- Local: .env mein daalein. GitHub: Settings > Secrets and variables > Actions.",
                       "- Sirf dekhna ho to --dry-run lagayein."])
        return 2

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    collected: list[Job] = []
    per_source: Counter = Counter()
    failed: list[str] = []
    for name in sources:
        try:
            found = run_source(name, args)
        except Exception as exc:  # ek source tootay to baqi chalte rahein
            log.error("%s fail: %s", name, exc)
            failed.append(f"{name} ({exc.__class__.__name__}: {exc})")
            continue
        per_source[name] = len(found)
        collected.extend(found)

    jobs, removed = dedup(collected)
    skills_done = embeds_done = 0
    if not args.no_ml and jobs:
        skills_done = enrich.add_skills(jobs)
        embeds_done = enrich.add_embeddings(jobs)

    lines = ["## Jobs pipeline run", ""]
    lines += [f"- {name}: {per_source.get(name, 0)} jobs" for name in sources]
    lines += [f"- Duplicates hataye: {removed}", f"- Bachi hui jobs: {len(jobs)}",
              f"- Skills nikaali: {skills_done}, embeddings: {embeds_done}"]
    if failed:
        lines.append("- Fail hue: " + "; ".join(failed))

    # CSV hamesha likho: dry run ka natija bhi, aur asal run ka backup bhi
    write_csv(Path(args.out), jobs)
    if args.dry_run:
        lines.append(f"- Dry run: database mein kuch nahi likha, CSV: {args.out}")
    else:
        from pipeline import db
        try:
            result = db.upsert_jobs(db_url, jobs)
        except Exception as exc:
            lines.append(f"- Database mein likhna fail: {exc.__class__.__name__}: {exc}")
            lines.append(f"- Jobs ka backup: {args.out}")
            write_summary(lines)
            return 1
        lines.append(f"- Database: {result['inserted']} nayi, {result['updated']} update")

    write_summary(lines)
    # Sab sources fail hon to run ko fail dikhao, taake GitHub email bheje
    return 1 if sources and len(failed) == len(sources) else 0


if __name__ == "__main__":
    sys.exit(main())
