import json
import os
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import backend

HERE = Path(__file__).parent
MAX_BYTES = 5 * 1024 * 1024
MATCH_MIN_SCORE = 0.60  # a job counts as "matched" from this score (0.60 = 60%)
TOP_JOBS = 10           # the best jobs: always sent, and used for the skill plan and courses
FIELDS = ("job_id", "source", "title", "company", "city", "is_remote",
          "description", "apply_url", "date_posted")

@asynccontextmanager
async def lifespan(_):
    backend.load_model()  # load at startup so the first student does not wait
    threading.Thread(target=backend.warm_up, daemon=True).start()  # the page opens meanwhile
    yield


app = FastAPI(title="AI Career Platform", lifespan=lifespan)
app.add_middleware(GZipMiddleware)  # the job list can be long
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


def merge_repeats(ranked, by_id):
    """One entry per job. The same title and company saved twice, once without a city, is one job.
    Two different cities stay two jobs. ranked is best first, so the best score is kept."""
    kept, groups = [], {}
    for r in ranked:
        job = dict(by_id[r["job_id"]])
        title, company, city = (" ".join(str(job.get(k) or "").casefold().split())
                                for k in ("title", "company", "city"))
        same = groups.setdefault((title, company), {}) if title and company else {}
        if city in same or (same and not city):
            continue
        if "" in same:  # the better copy has no city, so give it this one
            first = same[city] = same.pop("")
            first["city"], first["is_remote"] = job["city"], job.get("is_remote")
            continue
        same[city] = job
        kept.append((r, job))
    return kept


def results(profile):
    jobs, is_sample = backend.load_jobs()
    jobs = [j for j in jobs if backend.can_apply(j)]
    by_id = {j["job_id"]: j for j in jobs}
    matches = []
    ranked = backend.rank_jobs(profile, jobs, top_k=len(jobs))  # best first
    ranked = merge_repeats(ranked, by_id)
    total = sum(r["score"] >= MATCH_MIN_SCORE for r, _ in ranked)
    for r, job in ranked[:max(total, TOP_JOBS)]:
        matches.append({**{k: job.get(k) for k in FIELDS},
                        "location": backend.job_location(job),
                        "score": float(r["score"]), "reason": r["reason"],
                        "matched": r["matched_skills"], "missing": r["missing_skills"],
                        "required_missing": r.get("required_missing", []),
                        "min_years": r.get("min_experience_years", 0)})
    wanted = {s: backend.courses_for(s)[:3] for m in matches[:TOP_JOBS] for s in m["missing"]}
    names = set(profile.get("skills") or [])
    for m in matches:
        names.update(m["matched"], m["missing"])
    labels = {s: backend.skill_label(s) for s in names}
    return {"profile": profile, "jobs": matches, "courses": wanted,
            "labels": labels, "is_sample": is_sample,
            "matched_total": total, "match_percent": round(MATCH_MIN_SCORE * 100),
            "top_jobs": TOP_JOBS}


@app.get("/")
def home():
    return FileResponse(HERE / "static" / "index.html")


@app.get("/api/courses")
def all_courses():
    return backend.load_courses()


@app.get("/api/sample")
def sample():
    return results(json.loads((HERE / "sample_profile.json").read_text(encoding="utf-8")))


@app.post("/api/match")
def match(cv: UploadFile):
    suffix = Path(cv.filename or "").suffix.lower()
    if suffix not in (".pdf", ".docx"):
        raise HTTPException(400, "Please upload a PDF or DOCX file.")
    data = cv.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 5 MB.")
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(data)
    try:
        profile = backend.parse_cv(tmp.name)
    except backend.CVReadError as error:
        raise HTTPException(400, str(error))  # safe to show to the student
    except Exception as error:
        print("CV error:", type(error).__name__)
        raise HTTPException(400, "Could not read this file. Try another one.")
    finally:
        os.remove(tmp.name)
    return results(profile)


class Application(BaseModel):
    session_id: UUID
    job_id: str


@app.post("/api/apply")
def apply(item: Application):
    try:
        backend.save_application(str(item.session_id), item.job_id)
    except Exception as error:
        print("Could not save application:", error)
        return {"saved": False}
    return {"saved": True}


@app.delete("/api/data/{session_id}")
def delete_data(session_id: UUID):
    try:
        backend.delete_applications(str(session_id))
    except Exception as error:
        print("Could not delete applications:", error)
        raise HTTPException(500, "Could not delete saved applications.")
    return {"deleted": True}
