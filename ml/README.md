# ml/ — Hamza

Contracts (`../contracts.md`) ke mutabiq yeh files banani hain:

- `skills.py` → `extract_skills(text) -> list[str]`
- `embed.py` → `embed_texts(texts) -> list[list[float]]` (384 numbers, `all-MiniLM-L6-v2`)
- `cv_parser.py` → `parse_cv(file_path) -> dict`
- `matcher.py` → `rank_jobs(profile, jobs, top_k=20) -> list[dict]`
- `skills.json` → skills ki list, synonyms ke saath

Pipeline `skills.py` aur `embed.py` ko khud dhoond leti hai: jaise hi yeh push hon, agle run se har job
ki skills aur embedding banne lagengi. Pehle `embed.py` dein (Wed dopahar tak).

Test: `pytest -q` (root se). Sample jobs: `../data/sample_jobs.csv`.
