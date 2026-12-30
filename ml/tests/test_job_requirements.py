import pytest

from ml import matcher
from ml.job_requirements import required_experience, skill_requirements


@pytest.mark.parametrize("text, years", [
    ("3+ years of experience in Python", 3), ("2-4 years experience", 2),
    ("Experience: 5 years", 5), ("Minimum 2 years of relevant experience", 2),
    ("Fresh graduates welcome. 0-1 years experience", 0),
    ("We have 15 years of experience in this industry.", 0),
    ("3 years experience preferred", 0), ("A 4 year degree", 0), ("", 0),
    ("Sales\nFull-time\n3+ years\n$160K - $185K", 3), ("Backend\n2-4 years\nWill sponsor", 2),
    ("Contract\n2 years", 0), ("Full-time\nAny (new grads ok)", 0),
])
def test_experience(text, years):
    assert required_experience(text) == years


def test_required_and_preferred_skills():
    required, preferred = skill_requirements("Python is required. Docker is a plus.")
    assert required == ["python"] and preferred == ["docker"]


def test_headings():
    text = "Requirements:\n- SQL\n- Excel\nNice to have:\n- Tableau"
    assert skill_requirements(text) == (["sql", "excel"], ["tableau"])


def test_penalties():
    job = {"job_id": "1", "title": "Developer", "skills": ["python"],
           "description": "Docker is mandatory. 3+ years of experience."}
    junior = matcher.check_job({"experience_years": 0}, {"python"}, job)
    senior = matcher.check_job({"experience_years": 5}, {"python", "docker"}, job)
    assert junior["required_missing"] == ["docker"] and junior["years"] == 3
    assert junior["factor"] < 1 == senior["factor"]
