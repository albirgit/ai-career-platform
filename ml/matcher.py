"""rank_jobs(profile, jobs): compare one CV with all jobs."""
import json
from functools import lru_cache

import numpy as np

from .embeddings import embed_texts, job_text, profile_text
from .job_requirements import read_requirements
from .skills import add_implied, clean_text, extract_skills, is_scored, normalise_skills, skill_label

# Tune these with: python -m ml.evaluate
SIMILARITY_WEIGHT = 0.60
SKILLS_WEIGHT = 0.40
# Raw similarity between a CV and a job never gets near 1.0, so this range is stretched to 0-1.
SIMILARITY_LOW = 0.20
SIMILARITY_HIGH = 0.65
# A job with fewer detected skills than this relies more on similarity.
FULL_SKILL_COUNT = 3
SHOWN_IN_REASON = 4
# Score reductions. Jobs are ranked lower, never hidden, because the text rules can be wrong.
REQUIRED_PENALTY = 0.30        # when every required skill is missing
PENALTY_PER_YEAR = 0.12        # for each year of experience short
MAX_EXPERIENCE_PENALTY = 0.50
PREFERRED_WEIGHT = 0.5         # a preferred skill counts half as much as a normal one


def rank_jobs(profile: dict, jobs, top_k: int = 20) -> list[dict]:
    """Best jobs first. jobs is a list of rows from the jobs table (or a DataFrame)."""
    if hasattr(jobs, "to_dict"):
        jobs = jobs.to_dict("records")
    jobs = list(jobs)
    if not jobs or top_k <= 0:
        return []

    similarity = similarities(profile, jobs)
    cv_skills = add_implied(normalise_skills(profile.get("skills")))
    results = []
    for job, cosine in zip(jobs, similarity):
        check = check_job(profile, cv_skills, job)
        matched, missing = check["matched"], check["missing"]
        score = blend(float(cosine), check["overlap_matched"], check["wanted"]) * check["factor"]
        reason = make_reason(matched, missing)
        if check["required_missing"]:
            reason += " · Required but missing: " + ", ".join(map(skill_label, check["required_missing"]))
        years, have = check["years"], profile.get("experience_years") or 0
        if years > have:
            reason += f" · Asks for {years}+ years of experience, your CV shows {have:g}"
        results.append({
            "job_id": job["job_id"],
            "score": round(score, 2),
            "matched_skills": matched,
            "missing_skills": missing,
            "required_missing": check["required_missing"],
            "min_experience_years": years,
            "reason": reason,
        })
    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:top_k]


def check_job(profile, cv_skills, job) -> dict:
    """Skills and experience of one CV against one job."""
    description = job.get("description")
    required, preferred, years = read_requirements(description if isinstance(description, str) else "")
    wanted = list(dict.fromkeys([*job_skills(job), *required, *preferred]))
    matched, missing = compare_skills(cv_skills, wanted)
    scored = [s for s in matched if is_scored(s)]

    def weight(skills):
        return sum(PREFERRED_WEIGHT if s in preferred else 1 for s in skills)

    total = len(scored) + len(missing)
    overlap = total * weight(scored) / weight(scored + missing) if total else 0
    required_missing = [s for s in missing if s in required]
    short = max(years - float(profile.get("experience_years") or 0), 0)
    factor = 1 - min(short * PENALTY_PER_YEAR, MAX_EXPERIENCE_PENALTY)
    if required_missing:
        factor *= 1 - REQUIRED_PENALTY * len(required_missing) / len(required)
    return {"matched": matched, "missing": missing, "required_missing": required_missing,
            "years": years, "wanted": total, "overlap_matched": overlap, "factor": factor}


def blend(cosine, matched, wanted, skills_weight=None, low=None, high=None) -> float:
    """Mix similarity and skill overlap into one score from 0 to 1."""
    if skills_weight is None:
        skills_weight = SKILLS_WEIGHT / (SKILLS_WEIGHT + SIMILARITY_WEIGHT)
    low = SIMILARITY_LOW if low is None else low
    high = SIMILARITY_HIGH if high is None else high
    similarity = min(max((cosine - low) / max(high - low, 1e-6), 0.0), 1.0)
    overlap = matched / wanted if wanted else 0.0
    trust = min(wanted / FULL_SKILL_COUNT, 1.0)
    # With few or no skills to compare, half of the similarity stands in for the skill part,
    # so a vague job can still appear but cannot reach 100%.
    skill_part = trust * overlap + (1 - trust) * similarity / 2
    return round((1 - skills_weight) * similarity + skills_weight * skill_part, 2)


def compare_skills(cv_skills, wanted) -> tuple[list[str], list[str]]:
    """Matched and missing skills. Soft skills (communication, english) and names that are not in
    skills.json can match, but are never called missing, because a CV rarely proves them."""
    matched = [s for s in wanted if s in cv_skills]
    missing = [s for s in wanted if s not in cv_skills and is_scored(s)]
    return matched, missing


def job_skills(job) -> list[str]:
    """The job's saved skills. If none of them can be scored, also those found in its text."""
    saved = normalise_skills(job.get("skills"))
    if any(map(is_scored, saved)):
        return saved
    text = f"{clean_text(job.get('title'))}\n{clean_text(job.get('description'))}"
    return list(dict.fromkeys(saved + list(_skills_in(text))))


@lru_cache(maxsize=10_000)
def _skills_in(text) -> tuple:
    """Remembered for the same reason as read_requirements()."""
    return tuple(extract_skills(text))


def similarities(profile, jobs) -> np.ndarray:
    """Cosine similarity of the CV with every job."""
    vectors = [_read_vector(job.get("embedding")) for job in jobs]
    without = [i for i, v in enumerate(vectors) if v is None]
    for i, vector in zip(without, _embed_jobs(tuple(job_text(jobs[i]) for i in without))):
        vectors[i] = vector
    matrix = np.asarray(vectors, dtype=np.float32)
    cv = np.asarray(embed_texts([profile_text(profile)])[0], dtype=np.float32)
    lengths = np.linalg.norm(matrix, axis=1) * np.linalg.norm(cv)
    return matrix @ cv / np.maximum(lengths, 1e-9)


@lru_cache(maxsize=2)
def _embed_jobs(texts: tuple) -> list[list[float]]:
    """Jobs with no saved embedding. Remembered, because the app ranks again on every click."""
    return embed_texts(list(texts))


def _read_vector(value):
    """Supabase returns a vector column as text like "[0.1,0.2]"."""
    if isinstance(value, str) and value.strip():
        value = json.loads(value)
    return value if hasattr(value, "__len__") and len(value) else None


def make_reason(matched, missing) -> str:
    def names(skills):
        text = ", ".join(skill_label(s) for s in skills[:SHOWN_IN_REASON])
        extra = len(skills) - SHOWN_IN_REASON
        return f"{text} +{extra}" if extra > 0 else text

    if not matched and not missing:
        return "No skills listed for this job · score is based on how similar it is to your CV"
    left = f"{names(matched)} matched" if matched else "No skills matched"
    right = f"{names(missing)} missing" if missing else "nothing missing"
    return f"{left} · {right}"
