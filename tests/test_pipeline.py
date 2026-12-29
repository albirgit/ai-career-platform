"""Internet ke baghair tests: har source ka jaali jawab -> common format."""
import json
import sys
import types

import pandas as pd
import pytest

from pipeline import db, enrich, fetch_jobs
from pipeline.models import Job, clean_text, dedup, in_pakistan, norm_city, parse_date
from pipeline.sources import jobspy_source, jooble, rozee, yc


# ---------------------------------------------------------------- models
def test_norm_city():
    assert norm_city("Lahore, Punjab, Pakistan") == "Lahore"
    assert norm_city("ISB") == "Islamabad"
    assert norm_city("Remote") == "Remote"
    assert norm_city("Dubai") is None
    assert norm_city(None) is None


def test_parse_date():
    assert parse_date("2026-12-20T10:00:00.000") == "2026-12-20"
    assert parse_date("Dec 18, 2026") == "2026-12-18"
    assert parse_date("nan") is None
    assert parse_date("3 days ago") is not None


def test_clean_text_strips_html():
    assert clean_text("<b>Python</b>&nbsp;developer<br>Lahore") == "Python developer\nLahore"


def test_same_job_from_two_sources_has_same_id():
    a = Job("rozee", "1", "Junior Python Developer", "ABC (Pvt) Ltd", "Lahore", "long description " * 10, "https://a")
    b = Job("jooble", "x", "junior python developer", "ABC Private Limited", "Lahore, Pakistan", "short", "https://b")
    b.city = norm_city(b.city)
    assert a.job_id == b.job_id


def test_dedup_keeps_longer_description_and_merges_skills():
    a = Job("jooble", "1", "Data Analyst", "XYZ", "Karachi", "short", "https://a", skills=["excel"])
    b = Job("rozee", "2", "Data Analyst", "XYZ", "Karachi", "much longer description here", "https://b", skills=["sql"])
    c = Job("rozee", "3", "", "XYZ", "Karachi", "no title", "https://c")
    kept, removed = dedup([a, b, c])
    assert len(kept) == 1 and removed == 2
    assert kept[0].source == "rozee" and kept[0].skills == ["excel", "sql"]


# ---------------------------------------------------------------- sources
def test_jooble_mapping_and_request_budget():
    class FakeResp:
        def raise_for_status(self): pass
        def json(self):
            return {"totalCount": 1, "jobs": [{
                "title": "Junior <b>Python</b> Developer", "location": "Lahore, Pakistan",
                "snippet": "&nbsp;Build APIs...", "salary": "", "source": "x.pk", "type": "Full-time",
                "link": "https://jooble.org/desc/123", "company": "ABC", "updated": "2026-12-20T10:00:00.000",
                "id": 123}]}

    class FakeSession:
        calls = 0
        def post(self, url, json, timeout):
            FakeSession.calls += 1
            assert url.endswith("/api/KEY") and "keywords" in json
            return FakeResp()

    jobs = jooble.fetch(["intern", "trainee"], ["Lahore", "Karachi"], "KEY", max_requests=3, session=FakeSession(),
                       sleep=lambda s: None)
    assert FakeSession.calls == 3
    j = jobs[0]
    assert (j.source, j.title, j.city, j.date_posted) == ("jooble", "Junior Python Developer", "Lahore", "2026-12-20")


def test_rozee_mapping():
    item = {"jid": 1858582, "url": "https://www.rozee.pk/x-jobs-1858582", "title": "Data Analyst",
            "company": {"name": "Demo Pvt Ltd", "confidential": False}, "city": "Karachi",
            "description": "Analyse data", "skills": ["SQL", "Excel", {"name": "Power BI"}],
            "datePosted": "2026-12-19", "applyUrl": "https://www.rozee.pk/apply/1858582", "jobType": "Full Time"}
    j = rozee.to_job(item)
    assert j.company == "Demo Pvt Ltd" and j.city == "Karachi"
    assert j.skills == ["excel", "power bi", "sql"]
    assert j.apply_url.endswith("1858582")


def test_rozee_input_never_enriches_emails():
    inp = rozee.build_input(["intern"], ["Lahore"], 100, 25, 2)
    assert inp["enrichEmails"] is False and inp["maxItems"] == 100 and inp["sinceDays"] == 2


def test_jobspy_mapping_handles_nan():
    df = pd.DataFrame([{
        "id": "in-abc", "site": "indeed", "job_url": "https://pk.indeed.com/viewjob?jk=abc",
        "job_url_direct": float("nan"), "title": "Graduate Trainee", "company": "Mock Co",
        "location": "Islamabad, ICT, PK", "date_posted": pd.Timestamp("2026-12-19"), "is_remote": False,
        "description": "Rotational program", "skills": float("nan")}])
    j = jobspy_source.to_job(df.to_dict("records")[0])
    assert j.source == "jobspy_indeed" and j.city == "Islamabad"
    assert j.apply_url.startswith("https://pk.indeed.com") and j.date_posted == "2026-12-19" and j.skills == []


def test_jobspy_stops_site_after_repeated_failures(monkeypatch):
    calls = []

    def fake_search(site, *a, **k):
        calls.append(site)
        if site == "linkedin":
            raise RuntimeError("429 blocked")
        return pd.DataFrame([])

    monkeypatch.setattr(jobspy_source, "_search", fake_search)
    jobspy_source.fetch(["a", "b"], ["a", "b"], ["Lahore", "Karachi"], results=5, linkedin_results=5,
                        hours_old=72, pause=0)
    assert calls.count("indeed") == 4 and calls.count("linkedin") == 3


def test_yc_mapping_flexible_names():
    j = yc.to_job({"job_title": "Backend Engineer", "company_name": "Startup", "locations": ["Remote"],
                   "job_description": "Go and Postgres", "link": "https://ycombinator.com/jobs/1", "tags": ["go"]})
    assert j.is_remote and j.city == "Remote" and j.skills == ["go"]


# ---------------------------------------------------------------- enrich + db
def test_enrich_uses_hamza_functions_when_present(monkeypatch):
    skills_mod = types.ModuleType("ml.skills")
    skills_mod.extract_skills = lambda text: ["Python"] if "python" in text.lower() else []
    embed_mod = types.ModuleType("ml.embed")
    embed_mod.embed_texts = lambda texts: [[0.1] * 384 for _ in texts]
    ml_pkg = types.ModuleType("ml")
    monkeypatch.setitem(sys.modules, "ml", ml_pkg)
    monkeypatch.setitem(sys.modules, "ml.skills", skills_mod)
    monkeypatch.setitem(sys.modules, "ml.embed", embed_mod)
    jobs = [Job("jooble", "1", "Python Intern", "A", "Lahore", "desc", "https://a")]
    assert enrich.add_skills(jobs) == 1 and jobs[0].skills == ["python"]
    assert enrich.add_embeddings(jobs) == 1 and len(jobs[0].embedding) == 384


def test_enrich_skips_without_ml(monkeypatch):
    monkeypatch.setitem(sys.modules, "ml.skills", None)
    monkeypatch.setitem(sys.modules, "ml.embed", None)
    jobs = [Job("jooble", "1", "Python Intern", "A", "Lahore", "desc", "https://a")]
    assert enrich.add_skills(jobs) == 0 and enrich.add_embeddings(jobs) == 0


def test_db_params_shape():
    j = Job("rozee", "1", "X", "Y", "Lahore", "d", "https://a", skills=["sql"], embedding=[0.5, 0.25])
    params = db.row_params(j, "2026-12-21T00:00:00+00:00")
    sql = db.upsert_sql()
    assert sql.count("%s") == len(params) == 14
    assert json.loads(params[8]) == ["sql"] and params[13] == "[0.500000,0.250000]"
    assert "on conflict (job_id)" in sql and "returning (xmax = 0)" in sql


# ---------------------------------------------------------------- end to end (dry run)
def test_dry_run_end_to_end(monkeypatch, tmp_path):
    def fake_run_source(name, args):
        if name == "jobspy":
            raise RuntimeError("blocked")
        return [Job(name, "1", "Data Analyst", "XYZ", "Karachi", f"{name} desc", f"https://{name}")]

    monkeypatch.setattr(fetch_jobs, "run_source", fake_run_source)
    monkeypatch.setitem(sys.modules, "ml.skills", None)
    monkeypatch.setitem(sys.modules, "ml.embed", None)
    out = tmp_path / "run.csv"
    code = fetch_jobs.main(["--sources", "rozee,jooble,jobspy", "--dry-run", "--out", str(out)])
    assert code == 0
    rows = pd.read_csv(out)
    assert len(rows) == 1  # rozee aur jooble ki same job ek ho gayi


def test_stops_before_scraping_without_db_url(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(fetch_jobs, "run_source", lambda name, args: called.append(name) or [])
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    code = fetch_jobs.main(["--sources", "jooble", "--out", str(tmp_path / "x.csv")])
    assert code == 2 and called == []


def test_db_failure_keeps_csv_backup(monkeypatch, tmp_path):
    from pipeline import db as db_module
    monkeypatch.setenv("SUPABASE_DB_URL", "postgresql://example")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(fetch_jobs, "run_source",
                        lambda name, args: [Job(name, "1", "Data Analyst", "XYZ", "Karachi", "d", "https://a")])
    monkeypatch.setitem(sys.modules, "ml.skills", None)
    monkeypatch.setitem(sys.modules, "ml.embed", None)

    def boom(url, jobs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(db_module, "upsert_jobs", boom)
    out = tmp_path / "backup.csv"
    assert fetch_jobs.main(["--sources", "jooble", "--out", str(out)]) == 1
    assert len(pd.read_csv(out)) == 1


def test_jooble_retries_once_on_empty_answer():
    answers = [[], [{"title": "Intern", "link": "https://j/1", "id": 1, "location": "Karachi, Pakistan"}]]

    class Resp:
        def __init__(self, jobs): self._jobs = jobs
        def raise_for_status(self): pass
        def json(self): return {"totalCount": len(self._jobs), "jobs": self._jobs}

    class Session:
        calls = 0
        def post(self, url, json, timeout):
            Session.calls += 1
            return Resp(answers.pop(0))

    waits = []
    jobs = jooble.fetch(["intern"], ["Karachi"], "KEY", max_requests=5, session=Session(), sleep=waits.append)
    assert Session.calls == 2 and len(jobs) == 1 and waits == [4.0]


class _FakeDataset:
    def iterate_items(self):
        yield {"jid": 1, "title": "Intern", "company": {"name": "A"}, "city": "Lahore",
               "description": "d", "url": "https://www.rozee.pk/x-1"}


class _FakeRunClient:
    def dataset(self):
        return _FakeDataset()


@pytest.mark.parametrize("run_shape", ["dict", "object"])
def test_rozee_reads_both_apify_client_versions(monkeypatch, run_shape):
    class Status:
        value = "SUCCEEDED"

    class RunObj:
        id = "RUN1"
        status = Status()

    run = {"id": "RUN1", "status": "SUCCEEDED"} if run_shape == "dict" else RunObj()

    class FakeActor:
        def call(self, run_input):
            assert run_input["maxItems"] == 100
            return run

    class FakeClient:
        def __init__(self, token): pass
        def actor(self, name): return FakeActor()
        def run(self, run_id):
            assert run_id == "RUN1"
            return _FakeRunClient()

    import apify_client
    monkeypatch.setattr(apify_client, "ApifyClient", FakeClient)
    jobs = rozee.fetch("tok", ["intern"], ["Lahore"], "memo23/rozee-scraper", 100, 25, 2)
    assert [j.title for j in jobs] == ["Intern"]
    again = rozee.fetch_from_run("tok", "RUN1")
    assert len(again) == 1


def test_in_pakistan():
    assert in_pakistan("Lahore, Punjab, Pakistan")
    assert in_pakistan("Karachi")
    assert in_pakistan("Pakistan")
    assert in_pakistan("Islamabad, ICT, PK")
    assert not in_pakistan("Hyderabad, Telangana, India")
    assert not in_pakistan("Austin, TX")
    assert not in_pakistan("Remote")
    assert not in_pakistan("New York, NY 10001")
    assert not in_pakistan(None)


def test_jooble_drops_foreign_jobs_and_never_borrows_search_city():
    class Resp:
        def raise_for_status(self): pass
        def json(self):
            return {"totalCount": 2, "jobs": [
                {"title": "Pharmacy Intern", "company": "Walgreens", "location": "Chicago, IL", "link": "https://j/us", "id": 1},
                {"title": "Data Analyst", "company": "XYZ", "location": "Lahore, Pakistan", "link": "https://j/pk", "id": 2}]}

    class Session:
        def post(self, url, json, timeout):
            assert json["location"] == "Lahore, Pakistan"
            return Resp()

    jobs = jooble.fetch(["intern"], ["Lahore"], "KEY", max_requests=1, session=Session(), sleep=lambda s: None)
    assert [j.company for j in jobs] == ["XYZ"] and jobs[0].city == "Lahore"
    assert jooble.to_job({"title": "X", "location": "Chicago, IL", "link": "l"}).city is None
