"""Run with: python -m pytest ml/tests     (no internet or model needed)"""
import csv
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pytest

import ml
from ml import embeddings, matcher
from ml.cv_parser import find_experience_years
from ml.skills import load_skills

HERE = Path(__file__).parent
CVS = HERE / "cvs"


class FakeModel:
    """Stands in for the real model: texts that share words get similar numbers."""

    def encode(self, texts, **_):
        out = np.zeros((len(texts), 384))
        for row, text in zip(out, texts):
            for word in text.lower().replace(",", " ").replace(".", " ").split():
                row[int(hashlib.md5(word.encode()).hexdigest(), 16) % 384] += 1
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    monkeypatch.setattr(embeddings, "load_model", FakeModel)


@pytest.fixture
def jobs():
    with open(HERE / "data/sample_jobs.csv", encoding="utf-8") as file:
        return list(csv.DictReader(file))


# ---------- skills ----------

@pytest.mark.parametrize("text, expected", [
    ("js, JavaScript and javascript", ["javascript"]),
    ("Node.js/React.js/Next.js", ["node.js", "react", "next.js"]),
    ("C/C++ and C# required", ["c", "c++", "c#"]),
    ("Must have: Python, R, Go and C.", ["python", "r", "go", "c"]),
    ("Go-to-market plan. We go above. R&D team, Section C, grade C.", []),
    ("Excel in a fast-paced role and react quickly.", []),
    ("proficient in excel, word and powerpoint", ["excel", "ms word", "powerpoint"]),
    ("<p>Need <b>Docker</b> &amp; Kubernetes</p>", ["docker", "kubernetes"]),
    ("Machine\nLearning, machine-learning", ["machine learning"]),
    ("Send your CV to jobs@python.org or www.docker.com", []),
    ("Node.js and Express with MongoDB", ["node.js", "express", "mongodb"]),
    ("Built dashboards for sales and inventory. Reports for the finance team.", ["data visualization"]),
    ("Clean sales data for the marketing department", []),
    ("Skills: Sales, Marketing, Finance", ["sales", "marketing", "finance"]),
    ("Sales Executive responsible for sales in Lahore", ["sales"]),
    ("BBA (Marketing). BS Accounting and Finance", ["marketing", "accounting", "finance"]),
    ("", []), (None, []),
])
def test_extract_skills(text, expected):
    assert ml.extract_skills(text) == expected


def test_skills_file():
    skills = load_skills()
    assert 300 <= len(skills) <= 500
    names = [n for key, info in skills.items() for n in [key, *info["aliases"]]]
    assert len(names) == len(set(names)), "the same name is used for two skills"
    assert all(n == n.lower() for n in names)
    assert all(i in skills for info in skills.values() for i in info.get("implies", []))


# ---------- CV ----------

EXPECTED = json.loads((HERE / "data/expected_profiles.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("file", EXPECTED)
def test_parse_cv(file):
    profile, expected = ml.parse_cv(CVS / file), EXPECTED[file]
    assert list(profile) == ["name", "email", "skills", "education", "experience_years", "projects"]
    assert profile["name"] == expected["name"]
    assert profile["email"] == expected["email"]
    assert set(expected["skills"]) <= set(profile["skills"])
    assert not set(expected["not_skills"]) & set(profile["skills"])
    assert len(profile["education"]) == expected["education_count"]
    assert len(profile["projects"]) == expected["projects_count"]
    if expected["experience_years"] is not None:
        assert profile["experience_years"] == expected["experience_years"]


def test_parse_uploaded_file_without_saving_it():
    upload = io.BytesIO((CVS / "1_software_one_column.pdf").read_bytes())
    upload.name = "My CV.PDF"
    assert ml.parse_cv(upload)["name"] == "Bilal Ahmed Siddiqui"


@pytest.mark.parametrize("name", ["cv.pdf", "cv.docx", "cv.doc", "cv.png"])
def test_unreadable_cv_gives_clear_error(name):
    upload = io.BytesIO(b"not a real file")
    upload.name = name
    with pytest.raises(ml.CVReadError):
        ml.parse_cv(upload)


@pytest.mark.parametrize("text, years", [
    ("Jan 2022 - Dec 2022", 1.0), ("01/2022 – 06/2022", 0.5), ("Jun – Aug 2023", 0.2),
    ("2021 - 2023", 2.0), ("Jan 2022 - Dec 2022\nJun 2022 - Dec 2022", 1.0), ("", 0.0),
])
def test_experience_years(text, years):
    assert find_experience_years(text) == years


# ---------- ranking ----------

@pytest.mark.parametrize("file, best", [
    ("1_software_one_column.pdf", "sample-01"), ("2_data_two_column.pdf", "sample-05"),
    ("3_accounts_word_tables.docx", "sample-08"), ("4_marketing_word_plain.docx", "sample-11"),
    ("5_electrical_spaced_headings.pdf", "sample-14"),
])
def test_right_job_is_near_the_top(jobs, file, best):
    results = ml.rank_jobs(ml.parse_cv(CVS / file), jobs, top_k=10)
    assert len(results) == 10
    assert best in [r["job_id"] for r in results[:3]]


def test_result_shape(jobs):
    result = ml.rank_jobs(ml.parse_cv(CVS / "1_software_one_column.pdf"), jobs)
    assert len(result) == 20
    assert list(result[0]) == ["job_id", "score", "matched_skills", "missing_skills",
                               "required_missing", "min_experience_years", "reason"]
    assert [r["score"] for r in result] == sorted((r["score"] for r in result), reverse=True)
    json.dumps(result)


def test_reason_and_implied_skills():
    job = {"job_id": "x", "title": "", "description": "", "skills": '["Python", "SQL", "docker"]'}
    result = ml.rank_jobs({"skills": ["django", "mysql"]}, [job])[0]
    assert result["matched_skills"] == ["python", "sql"]
    assert result["missing_skills"] == ["docker"]
    assert result["reason"] == "Python, SQL matched · Docker missing"
    assert matcher.make_reason(["sql"], []) == "SQL matched · nothing missing"
    assert matcher.make_reason([], ["sql"]) == "No skills matched · SQL missing"


def test_soft_and_unknown_skills_are_never_missing():
    job = {"job_id": "x", "title": "", "description": "", "embedding": [1.0] * 384,
           "skills": ["communication", "english", "juggling", "excel"]}
    result = ml.rank_jobs({"skills": ["excel", "communication"]}, [job])[0]
    assert result["matched_skills"] == ["communication", "excel"]
    assert result["missing_skills"] == []
    alone = ml.rank_jobs({"skills": ["excel"]}, [job])[0]
    assert alone["score"] == ml.rank_jobs({"skills": ["excel"]}, [{**job, "skills": ["excel"]}])[0]["score"]


@pytest.mark.parametrize("file, best", [
    ("1_software_one_column.pdf", "Junior Python Developer"), ("2_data_two_column.pdf", "Data Analyst Intern"),
    ("3_accounts_word_tables.docx", "Accountant (Entry Level)"), ("4_marketing_word_plain.docx", "Marketing Executive"),
    ("5_electrical_spaced_headings.pdf", "Graduate Trainee Engineer"),
])
def test_team_sample_jobs(file, best):
    with open(HERE / "data/team_sample_jobs.csv", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    titles = {row["job_id"]: row["title"] for row in rows}
    results = ml.rank_jobs(ml.parse_cv(CVS / file), rows, top_k=3)
    assert best in [titles[r["job_id"]] for r in results]


def test_embedding_formats_give_the_same_score(jobs):
    vector = ml.embed_texts([ml.job_text(jobs[0])])[0]
    versions = [vector, json.dumps(vector), np.array(vector)]
    rows = [{**jobs[0], "job_id": str(i), "embedding": v} for i, v in enumerate(versions)]
    assert len({r["score"] for r in ml.rank_jobs({"skills": ["python"]}, rows)}) == 1


def test_few_skills_count_less():
    assert matcher.blend(0.1, 1, 1) < matcher.blend(0.1, 3, 3)
    assert matcher.blend(9, 3, 3) == 1.0 and matcher.blend(9, 0, 0) == 0.8 and matcher.blend(-1, 0, 0) == 0.0


def test_installed_tokenizers_version_works(tmp_path):
    from tokenizers import Tokenizer, models, pre_tokenizers
    tokenizer = Tokenizer(models.WordLevel({"[PAD]": 0, "[UNK]": 1, "python": 2}, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
    tokenizer.save(str(tmp_path / "tokenizer.json"))
    long, short = embeddings.load_tokenizer(tmp_path / "tokenizer.json").encode_batch(["python " * 500, "python"])
    assert len(long.ids) == len(short.ids) == embeddings.MAX_TOKENS
    assert sum(short.attention_mask) == 1


def test_empty_inputs(jobs):
    assert ml.embed_texts([]) == []
    assert ml.rank_jobs({"skills": []}, []) == []
    assert len(ml.rank_jobs({}, jobs, top_k=5)) == 5
    with pytest.raises(TypeError):
        ml.embed_texts("one text")
