"""YC jobs on the site: which ones are shown, their location, and courses for more skills."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
import backend  # noqa: E402

from pipeline.sources import yc  # noqa: E402


@pytest.mark.parametrize("location, visa, shown", [
    ("Remote", "US citizenship/visa not required", True),
    ("Remote (US)", "Will sponsor", True),
    ("Remote", "US citizen/visa only", False),
    ("San Francisco, CA, US", "Will sponsor", False),
    ("Hyderabad, India", "US citizenship/visa not required", False),
    ("Lahore, Pakistan", "US citizen/visa only", True),
    ("Pakistan", "US citizenship/visa not required", True),
    (None, "Will sponsor", False),
])
def test_only_jobs_a_student_can_take(location, visa, shown):
    row = yc.to_job({"title": "Engineer", "company": "X", "location": location, "url": "https://x",
                     "description": f"Backend\n3+ years\n{visa}"}).to_row()
    assert backend.can_apply(row) is shown


def test_other_sources_are_never_hidden():
    assert backend.can_apply({"source": "rozee", "city": None, "is_remote": False, "description": ""})


def test_location_is_kept():
    row = yc.to_job({"title": "Engineer", "company": "X", "location": "Remote (US)", "url": "https://x",
                     "description": "Backend"}).to_row()
    assert row["city"] == "Remote" and backend.job_location(row) == "Remote (US)"
    assert backend.job_location({"source": "yc", "description": "Old row"}) is None


@pytest.mark.parametrize("skill", ["postgresql", "pandas", "data analysis",
                                   "natural language processing", "mysql", "mongodb"])
def test_courses(skill):
    assert backend.courses_for(skill)
