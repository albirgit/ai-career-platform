# Contracts

Har hissa dusre se sirf in shaklon ke zariye jurta hai. Kuch badalna ho to **pehle group mein batayein**, phir yeh file update karein.

## Supabase `jobs` table (Albir likhta hai, sab parhte hain)

Poori definition: `supabase/schema.sql`

| Column | Type | Matlab |
| --- | --- | --- |
| `job_id` | text | title + company + city ka hash. Ek hi job do sources se aaye to id same |
| `source` | text | `rozee`, `jooble`, `jobspy_indeed`, `jobspy_linkedin`, `yc`, `sample` |
| `source_job_id` | text | source ki apni id |
| `title`, `company` | text | |
| `city` | text | `Lahore`, `Karachi`, `Islamabad`, ... ya `Remote` (na pata ho to null) |
| `is_remote` | boolean | |
| `description` | text | saaf text, HTML ke baghair. Jooble mein sirf chhota snippet hota hai |
| `skills` | jsonb | chhote huroof mein list: `["python", "sql"]` |
| `apply_url` | text | original job ka link |
| `date_posted` | date | |
| `fetched_at` / `last_seen_at` | timestamptz | pehli dafa / aakhri dafa kab nazar aayi |
| `embedding` | vector(384) | `all-MiniLM-L6-v2`. Hamza ka `embed_texts()` banata hai |

Sab se qareeb jobs lene ke liye database function: `match_jobs(query_embedding, match_count)`
(sirf pichle 45 din mein nazar aayi jobs, `similarity` 0 se 1).

## Hamza ke functions (ML) — file names bhi fixed hain

Pipeline aur app inhein isi raaste se import karti hain:

| File | Function |
| --- | --- |
| `ml/skills.py` | `extract_skills(text: str) -> list[str]` (CV aur job description dono) |
| `ml/embeddings.py` (`ml` package se export) | `embed_texts(texts: list[str]) -> list[list[float]]` (har text ke 384 numbers) |
| `ml/cv_parser.py` | `parse_cv(file_path) -> dict` |
| `ml/matcher.py` | `rank_jobs(profile, jobs, top_k=20) -> list[dict]` |

```python
parse_cv(file_path) -> {"name": "", "email": "", "skills": ["python", "sql"],
                        "education": [...], "experience_years": 0, "projects": [...]}

rank_jobs(profile, jobs, top_k=20) -> [{"job_id": "", "score": 0.82,
                                        "matched_skills": ["python"], "missing_skills": ["docker"],
                                        "reason": "Python match hua · Docker missing"}]
```

Job ki embedding kis text se banti hai: `pipeline/enrich.py` ka `job_text()` (title, company, skills,
description ke pehle 2000 characters). Hamza chahe to yeh badal sakta hai, phir sab jobs ki embedding
dobara banani hogi: `python -m pipeline.fetch_jobs --backfill-embeddings` (pehle `embedding` khaali karein).

## `courses.json` (Akmal)

```json
{"python": [{"title": "", "url": "", "platform": "YouTube", "free": true}]}
```

## `applications` table (Akmal)

`session_id, job_id, applied_at` — definition `supabase/schema.sql` mein.

## Keys

| Naam | Kis ke liye | Kahan rakhna hai |
| --- | --- | --- |
| `JOOBLE_API_KEY`, `APIFY_TOKEN` | pipeline | `.env` + GitHub Secrets |
| `SUPABASE_DB_URL` | pipeline (likhne ke liye) | `.env` + GitHub Secrets |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | app (sirf parhne + applications) | `.streamlit/secrets.toml` + Streamlit Cloud Secrets |

Keys kabhi code, GitHub ya group chat mein nahi.
