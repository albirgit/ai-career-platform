-- AI Career Platform: Supabase schema
-- Supabase dashboard > SQL Editor mein yeh poori file ek dafa chalayein.

create extension if not exists vector;

-- ---------------------------------------------------------------------------
-- jobs: Albir ki pipeline likhti hai, Hamza aur Akmal parhte hain
-- ---------------------------------------------------------------------------
create table if not exists jobs (
    job_id        text primary key,          -- title + company + city ka hash (dedup isi se hota hai)
    source        text not null,             -- rozee | jooble | jobspy_indeed | jobspy_linkedin | yc | sample
    source_job_id text,
    title         text not null,
    company       text,
    city          text,                      -- Lahore, Karachi, Islamabad ... ya Remote
    is_remote     boolean not null default false,
    description   text not null default '',
    skills        jsonb not null default '[]'::jsonb,   -- ["python", "sql"]
    apply_url     text not null,
    date_posted   date,
    fetched_at    timestamptz not null default now(),  -- pehli dafa kab aayi
    last_seen_at  timestamptz not null default now(),  -- aakhri dafa kis run mein nazar aayi
    embedding     vector(384)                          -- all-MiniLM-L6-v2
);

create index if not exists jobs_last_seen_idx on jobs (last_seen_at desc);
create index if not exists jobs_city_idx on jobs (city);
create index if not exists jobs_embedding_idx on jobs
    using hnsw (embedding vector_cosine_ops);

-- ---------------------------------------------------------------------------
-- applications: Akmal ki app likhti hai
-- ---------------------------------------------------------------------------
create table if not exists applications (
    id          bigserial primary key,
    session_id  text not null,
    job_id      text not null references jobs (job_id) on delete cascade,
    applied_at  timestamptz not null default now(),
    unique (session_id, job_id)
);

-- ---------------------------------------------------------------------------
-- match_jobs: CV ki embedding de kar sab se qareeb jobs lena (Hamza / Akmal)
-- supabase.rpc("match_jobs", {"query_embedding": [...384 numbers], "match_count": 50})
-- ---------------------------------------------------------------------------
create or replace function match_jobs(query_embedding vector(384), match_count int default 50)
returns table (
    job_id text, source text, title text, company text, city text, is_remote boolean,
    description text, skills jsonb, apply_url text, date_posted date, similarity float
)
language sql stable
as $$
    select j.job_id, j.source, j.title, j.company, j.city, j.is_remote,
           j.description, j.skills, j.apply_url, j.date_posted,
           1 - (j.embedding <=> query_embedding) as similarity
    from jobs j
    where j.embedding is not null
      and j.last_seen_at > now() - interval '45 days'
    order by j.embedding <=> query_embedding
    limit match_count;
$$;

-- ---------------------------------------------------------------------------
-- Row Level Security: app (anon key) sirf jobs parh sakti hai aur applications
-- mein entry/delete kar sakti hai. Pipeline direct DB connection se likhti hai.
-- ---------------------------------------------------------------------------
alter table jobs enable row level security;
alter table applications enable row level security;

drop policy if exists "jobs are public to read" on jobs;
create policy "jobs are public to read" on jobs for select using (true);

drop policy if exists "app can add applications" on applications;
create policy "app can add applications" on applications for insert with check (true);

drop policy if exists "app can read applications" on applications;
create policy "app can read applications" on applications for select using (true);

drop policy if exists "app can delete applications" on applications;
create policy "app can delete applications" on applications for delete using (true);
