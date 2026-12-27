# AI Career Platform

Fresh graduates ke liye: CV daalo, Pakistan ki munasib jobs wajah aur missing skills ke saath pao.

| Folder | Kis ka | Kya hai |
| --- | --- | --- |
| `pipeline/` | Albir | Jobs fetch karna, dedup, skills + embedding, Supabase mein save |
| `ml/` | Hamza | CV parsing, skills, embeddings, matching |
| `app/` | Akmal | Streamlit app |
| `supabase/schema.sql` | Albir | Database tables aur `match_jobs` function |
| `data/sample_jobs.csv` | sab | 20 **jaali** jobs, sirf UI aur testing ke liye |
| `contracts.md` | sab | Har hisse ki shakal. Badalne se pehle group mein batayein |

## Setup (ek dafa)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # phir .env mein keys bharein
pytest -q                                              # sab tests pass hone chahiye
```

### Supabase

1. supabase.com par naya project banayein (region: Singapore ya Mumbai, Pakistan ke qareeb).
2. **SQL Editor** mein `supabase/schema.sql` poori chalayein.
3. **Project Settings → Database → Connection string → Session pooler** wala URI copy karke `.env` mein `SUPABASE_DB_URL` mein daalein (password bhi us mein bharein).
4. **Project Settings → API** se `SUPABASE_URL` aur `anon` key Akmal ko private message mein dein.

## Pipeline chalana

```bash
# 1. Pehle bina database ke dekhein (data/last_run.csv banegi)
python -m pipeline.fetch_jobs --sources jooble --dry-run

# 2. Pehla bara Rozee run (~1,500 jobs, taqreeban $1.50 Apify credit)
python -m pipeline.fetch_jobs --sources rozee --rozee-max-items 1500 --rozee-since-days 30

# 3. Sab sources (roz ka run)
python -m pipeline.fetch_jobs

# 4. Hamza ka ml/embed.py aane ke baad purani jobs ki embeddings
python -m pipeline.fetch_jobs --backfill-embeddings
```

Har source alag chalta hai: ek fail ho (jaise LinkedIn block) to baqi chalte rehte hain.
Hamza ke `ml/skills.py` aur `ml/embed.py` abhi na hon to pipeline unhein skip kar deti hai.

## Roz ka khud chalne wala run (GitHub Actions)

`.github/workflows/fetch_jobs.yml` roz **8:17 subah aur 5:17 shaam** (Pakistan) chalti hai. GitHub kabhi run ko ek do ghante der se chalata hai.
GitHub repo → **Settings → Secrets and variables → Actions** mein yeh secrets daalein:

- `JOOBLE_API_KEY`
- `APIFY_TOKEN`
- `SUPABASE_DB_URL`

(Pakistan wali Jooble key ho to **Variables** tab mein `JOOBLE_HOST = pk.jooble.org`.)
Haath se chalana ho: **Actions → Fetch jobs → Run workflow**. Har run ka khulasa us run ke Summary mein aata hai.

## Kharcha aur hadein

| Source | Had | Hamari setting |
| --- | --- | --- |
| Jooble | 100 requests roz | har run mein zyada se zyada 40 |
| Rozee (Apify) | har job $0.001 + har run $0.005 | sirf subah ka run, zyada se zyada 150 jobs (~$0.16 roz) |
| JobSpy | koi key nahi, lekin LinkedIn block karta hai | LinkedIn par 4 keywords × 3 shehar × 10 jobs; 3 dafa fail = us run mein band |

Keywords aur shehar `pipeline/config.py` mein badlein.

## Data ke bare mein

LinkedIn aur Rozee ka data sirf is prototype/demo ke liye hai. Commercial launch se pehle un ki ijazat
leni hogi. LinkedIn block kare to proxy ghuma kar bypass na karein.
