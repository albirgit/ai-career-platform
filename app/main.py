import json
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import backend

HERE = Path(__file__).parent
MAX_BYTES = 5 * 1024 * 1024
FIELDS = ("job_id", "source", "title", "company", "city", "is_remote",
          "description", "apply_url", "date_posted")

@asynccontextmanager
async def lifespan(_):
    backend.load_model()  # load at startup so the first student does not wait
    yield


app = FastAPI(title="AI Career Platform", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


def results(profile):
    jobs, is_sample = backend.load_jobs()
    by_id = {j["job_id"]: j for j in jobs}
    matches = []
    for r in backend.rank_jobs(profile, jobs, top_k=10):
        job = by_id[r["job_id"]]
        matches.append({**{k: job.get(k) for k in FIELDS},
                        "score": float(r["score"]), "reason": r["reason"],
                        "matched": r["matched_skills"], "missing": r["missing_skills"],
                        "required_missing": r.get("required_missing", []),
                        "min_years": r.get("min_experience_years", 0)})
    courses = backend.load_courses()
    wanted = {s: courses.get(s, [])[:3] for m in matches for s in m["missing"]}
    names = set(profile.get("skills") or [])
    for m in matches:
        names.update(m["matched"], m["missing"])
    labels = {s: backend.skill_label(s) for s in names}
    return {"profile": profile, "jobs": matches, "courses": wanted,
            "labels": labels, "is_sample": is_sample}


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
