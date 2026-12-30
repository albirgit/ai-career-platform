# App (Akmal) - FastAPI version

## Run on your computer (from inside this folder)
    pip install -r requirements.txt
    python3 -m uvicorn main:app --reload
Open http://localhost:8000

## Put it online on Render (from the repository root)
- Build command: pip install -r app/requirements.txt
- Start command: uvicorn main:app --app-dir app --host 0.0.0.0 --port $PORT
- Environment variables: SUPABASE_URL, SUPABASE_KEY (never commit them)
- Leave "Root Directory" empty so the app can import the team's ml/ folder.

Use the Supabase secret (server) key only as a Render environment variable.
The browser never receives it.

## Still to do
- Albir: create the applications table (session_id, job_id, applied_at).
- Hamza: confirm parse_cv and rank_jobs import from ml; add his packages to requirements.txt.
- Replace the YouTube search links in courses.json with real courses.

## Course data
courses.json holds free courses by topic. Most links come from EbookFoundation/free-programming-books
(CC BY 4.0, keep this credit); the business ones were added from official sites.
skills.json is the skill list used by the stand-in matcher.
The links have not been opened one by one.
