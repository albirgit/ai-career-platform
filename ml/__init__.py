"""ML part of the AI Career Platform.

    from ml import parse_cv, extract_skills, embed_texts, rank_jobs
"""
from .cv_parser import CVReadError, parse_cv
from .embeddings import embed_texts, job_text, load_model, profile_text
from .matcher import rank_jobs
from .skills import extract_skills, normalise_skills, skill_label

__all__ = ["parse_cv", "extract_skills", "embed_texts", "rank_jobs",
           "job_text", "profile_text", "load_model", "skill_label",
           "normalise_skills", "CVReadError"]
