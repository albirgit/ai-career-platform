"""Har job par Hamza ke ML functions chalana: skills aur embedding.

Hamza ke functions abhi na hon to pipeline phir bhi chalti hai: skills sirf wohi rehti hain
jo source ne di (Rozee), aur embedding khaali rehti hai. Baad mein
`python -m pipeline.fetch_jobs --backfill-embeddings` se purani jobs bhar jayengi.
Expected (contracts.md): ml/skills.py -> extract_skills(text); ml package -> embed_texts(texts) (ml/embeddings.py, re-exported in ml/__init__.py)
"""
from __future__ import annotations

import logging

from pipeline import config
from pipeline.models import Job

log = logging.getLogger(__name__)


def job_text(title: str, company: str | None, skills: list[str], description: str) -> str:
    """Embedding ke liye job ka text. Hamza chahe to yeh shakal badal sakta hai."""
    parts = [title, company or "", "Skills: " + ", ".join(skills) if skills else "", description[:2000]]
    return "\n".join(p for p in parts if p)


def _load(module: str, name: str):
    try:
        mod = __import__(module, fromlist=[name])
        return getattr(mod, name)
    except (ImportError, AttributeError) as exc:
        log.info("%s.%s abhi mojood nahi (%s): skip", module, name, exc.__class__.__name__)
        return None


def add_skills(jobs: list[Job]) -> int:
    extract_skills = _load("ml.skills", "extract_skills")
    if extract_skills is None:
        return 0
    for job in jobs:
        found = extract_skills(f"{job.title}\n{job.description}") or []
        job.skills = sorted(set(job.skills) | {s.strip().lower() for s in found if s})
    return len(jobs)


def embed_rows(texts: list[str]) -> list[list[float]] | None:
    embed_texts = _load("ml", "embed_texts")
    if embed_texts is None:
        return None
    out: list[list[float]] = []
    size = config.EMBED_BATCH_SIZE
    for i in range(0, len(texts), size):
        batch = embed_texts(texts[i:i + size])
        out.extend([list(map(float, v)) for v in batch])
    if out and len(out[0]) != config.EMBED_DIM:
        raise ValueError(f"embedding ki lambai {len(out[0])} hai, {config.EMBED_DIM} chahiye (contracts.md)")
    return out


def add_embeddings(jobs: list[Job]) -> int:
    vectors = embed_rows([job_text(j.title, j.company, j.skills, j.description) for j in jobs])
    if vectors is None:
        return 0
    for job, vec in zip(jobs, vectors):
        job.embedding = vec
    return len(vectors)
