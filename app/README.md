# app/ — Akmal

Streamlit app. Contracts: `../contracts.md`.

- Pehle `../data/sample_jobs.csv` aur jaali functions se UI banayein.
- Supabase se jobs: `SUPABASE_URL` + `SUPABASE_ANON_KEY` (Streamlit Secrets), table `jobs`, function `match_jobs`.
- Apply: `applications` table mein `session_id, job_id`.
