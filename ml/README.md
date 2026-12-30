# ml/ : CV parsing and job matching

```python
from ml import parse_cv, extract_skills, embed_texts, rank_jobs, job_text, skill_label, CVReadError
```

## Install and check

```
pip install -r ml/requirements.txt
python -m ml.check
python -m pytest ml/tests
```

`ml.check` downloads the model (about 90 MB, once), checks it, and prints the top 10 jobs for a sample CV.
Run these from the folder that contains `ml/`.

## Albir: pipeline

```python
job["skills"] = job["skills"] or extract_skills(job["title"] + "\n" + job["description"])
vectors = embed_texts([job_text(job) for job in jobs])   # skills must be filled first
```

- Use `job_text(job)`, not the raw description. The model reads only about the first 200 words, and this
  puts the title and skills first.
- Pass many jobs in one `embed_texts` call. It is much faster than one at a time.
- Cache `~/.cache/huggingface` in GitHub Actions so the model is not downloaded on every run.

## Akmal: app

```python
try:
    profile = parse_cv(uploaded_file)      # Streamlit's uploaded file works directly, nothing is saved
except CVReadError as error:
    st.error(str(error))                   # scanned, damaged or wrong file type
results = rank_jobs(profile, jobs, top_k=10)
```

- `jobs` is the list of rows from Supabase, including `embedding`. Text embeddings are handled.
- Supabase returns 1,000 rows per request by default. Fetch in pages with `.range()` to get every job.
- Call `ml.load_model()` inside `st.cache_resource` so the first student does not wait.
- `education` and `projects` are lists of plain text, one line per item. See `sample_profile.json`.
- Keys in `courses.json` must be the names used in `skills.json`. Some names in the jobs table are shorter:
  `nlp` becomes `natural language processing`, `crm` becomes `customer relationship management`.
  `normalise_skills(["nlp"])` gives the right name.
- Use `skill_label("node.js")` to show "Node.js" on screen.

## How the score works

`score = 60% similarity + 40% skill overlap`, set at the top of `matcher.py`.

- Raw similarity never gets near 1.0, so the range 0.20 to 0.65 is stretched to 0 to 1. This range
  comes from 20 made-up CV-job pairs. Set it again from real ones with `python -m ml.evaluate`.
- With fewer than 3 detected job skills, the skill part counts less. A job with none can score 80% at most.
- Soft skills (communication, english, teamwork) and names that are not in `skills.json` can show as matched,
  but never change the score or show as missing.
- A skill can prove another: Django in the CV also matches a job that asks for Python (`implies` in `skills.json`).

## Evaluation (15 to 20 pairs)

Fill a CSV with `cv_file, job_id, label` (2 good, 1 partly, 0 not a match), then run:

```
python -m ml.evaluate pairs.csv jobs.csv cv_folder
```

It prints how often the better job is ranked higher, and suggests a similarity range and weights. The pairs in
`tests/data/eval_pairs.csv` are made up. Replace them before reporting a number.

## Adding a skill

Add one line to `skills.json`. Every name must be lowercase and used only once.
For words that are also normal English, add `careful`:

| Mode | Meaning | Example |
|---|---|---|
| `case` | This spelling counts anywhere, other spellings only in a list | SAP |
| `verb` | Same, but not before "in", "at", "as" or "to" | Excel |
| `team` | Not when it names a department, as in "the finance team" | Sales |
| `strict` | Only in a list, with another skill nearby | R, C, Go |

## Limits

- Scanned CVs are rejected with a message. There is no OCR.
- Skills that are not in `skills.json` are not found.
- Senior jobs are not filtered out for fresh graduates.
