"""Read from a job post what it insists on: required skills and years of experience.

Simple wording rules, not language understanding: unusual phrasing will be missed.
"""
import re

from .skills import clean_text, extract_skills, is_scored

_OPTIONAL = re.compile(r"\b(?:preferred|preferably|nice[\s-]to[\s-]have|good[\s-]to[\s-]have|a plus|is a bonus|"
                       r"optional|desirable|advantage|not (?:required|mandatory|necessary))\b", re.I)
_REQUIRED = re.compile(r"\b(?:must|required|requirements?|mandatory|essential|compulsory)\b", re.I)

_NUMBER = r"(\d{1,2})(?:\.\d)?\s*\+?\s*(?:(?:-|–|to)\s*\d{1,2}(?:\.\d)?\s*\+?\s*)?(?:years?|yrs?)\b"
_EXPERIENCE = re.compile(
    rf"(?:{_NUMBER}[^.\n;]{{0,40}}?\bexperience\b)"
    rf"|(?:\bexperience\b\s*(?:required)?\s*(?::|-|–|of)?\s*(?:(?:minimum|at least)\s*(?:of\s*)?)?{_NUMBER})"
    rf"|(?:\b(?:minimum|at least)\b\s*(?:of\s*)?{_NUMBER})", re.I)
_ABOUT_COMPANY = re.compile(r"\b(?:we|our|company|founded|established|serving|in business)\b", re.I)


def _lines(description):
    """(sentence, "required" / "optional" / None), following headings such as "Nice to have:"."""
    heading = None
    for line in clean_text(description).split("\n"):
        line = line.strip(" \t•*-–·")
        if not line:
            continue
        kind = "optional" if _OPTIONAL.search(line) else "required" if _REQUIRED.search(line) else None
        words = len(line.split())
        if line.endswith(":") and words <= 6 or kind and words <= 3 and not extract_skills(line):
            heading = kind
            continue
        for sentence in re.split(r"(?<=[.;!?])\s+", line):
            own = ("optional" if _OPTIONAL.search(sentence)
                   else "required" if _REQUIRED.search(sentence) else heading)
            yield sentence, own


def skill_requirements(description) -> tuple[list[str], list[str]]:
    """(required skills, preferred skills) named in the description."""
    required, optional = {}, {}
    for sentence, kind in _lines(description):
        if kind:
            found = required if kind == "required" else optional
            found.update(dict.fromkeys(s for s in extract_skills(sentence) if is_scored(s)))
    return list(required), [s for s in optional if s not in required]


def required_experience(description) -> int:
    """Minimum years of experience the post asks for, 0 if it asks for none."""
    years = 0
    for sentence, kind in _lines(description):
        if kind == "optional" or _ABOUT_COMPANY.search(sentence):
            continue
        for match in _EXPERIENCE.finditer(sentence):
            value = int(next(g for g in match.groups() if g))
            # "at least 2 years" alone may be about a degree or contract
            if match.group(3) and not re.search("experience", sentence, re.I):
                continue
            if value <= 20:
                years = max(years, value)
    return years
