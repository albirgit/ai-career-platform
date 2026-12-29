"""Common job format that every source is converted into (see contracts.md)."""
from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

CITIES = [
    "Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad", "Multan",
    "Peshawar", "Quetta", "Sialkot", "Gujranwala", "Hyderabad", "Abbottabad",
    "Bahawalpur", "Sargodha", "Sukkur",
]
_CITY_ALIASES = {"isb": "Islamabad", "khi": "Karachi", "lhr": "Lahore", "pindi": "Rawalpindi"}
_COMPANY_NOISE = re.compile(
    r"\b(pvt|private|ltd|limited|llc|inc|co|company|smc|the|\(pvt\.?\)|\(private\))\b\.?", re.I
)
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"[ \t\r\f\v]+")
_BLANK_LINES = re.compile(r"\n\s*\n+")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_text(value) -> str:
    """HTML tags hatao, entities theek karo, faltu spaces kam karo."""
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"<\s*(br|/p|/li|/div)\s*/?>", "\n", text, flags=re.I)
    text = html.unescape(_TAG.sub(" ", text)).replace("\xa0", " ")
    text = _SPACE.sub(" ", text)
    text = _BLANK_LINES.sub("\n\n", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def norm_city(location) -> str | None:
    """'Lahore, Punjab, Pakistan' -> 'Lahore'. Remote -> 'Remote'. Na mile to None."""
    if not location:
        return None
    text = str(location).lower()
    for city in CITIES:
        if city.lower() in text:
            return city
    for alias, city in _CITY_ALIASES.items():
        if re.search(rf"\b{alias}\b", text):
            return city
    if "remote" in text or "work from home" in text:
        return "Remote"
    return None


_FOREIGN = re.compile(
    r"\b(india|telangana|sindh, india|united states|usa|u\.s\.|united kingdom|uk|england|canada|australia|"
    r"uae|dubai|saudi|qatar|germany|remote, us)\b|,\s*[A-Z]{2}\s*(\d{5})?$"
)


def in_pakistan(location) -> bool:
    """Kya yeh location Pakistan ki hai? 'Lahore, Pakistan' haan; 'Remote, US' ya 'Hyderabad, India' nahi."""
    if not location:
        return False
    text = str(location)
    low = text.lower()
    if "pakistan" in low or re.search(r"\bpk\b", low):
        return True
    if _FOREIGN.search(low) or re.search(r",\s*[A-Z]{2}(\s+\d{5})?\s*$", text):
        return False  # doosra mulk, ya US jaisa "City, ST"
    city = norm_city(text)
    return city is not None and city != "Remote"


def parse_date(value) -> str | None:
    """Har shakal ki date ko 'YYYY-MM-DD' banao. Na samajh aaye to None."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    if not text or text.lower() in {"nan", "nat", "none"}:
        return None
    rel = re.match(r"(\d+)\s*(day|days|hour|hours)\s*ago", text, re.I)
    if rel:
        n, unit = int(rel.group(1)), rel.group(2).lower()
        delta = timedelta(days=n) if unit.startswith("day") else timedelta(hours=n)
        return (datetime.now(timezone.utc) - delta).date().isoformat()
    if text.lower() in {"today", "just now"}:
        return datetime.now(timezone.utc).date().isoformat()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", text)
    if m:
        return m.group(1)
    for fmt in ("%b %d, %Y", "%d %b %Y", "%B %d, %Y", "%d %B %Y", "%m/%d/%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _key_part(value: str | None) -> str:
    text = _COMPANY_NOISE.sub(" ", (value or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


@dataclass
class Job:
    source: str
    source_job_id: str
    title: str
    company: str | None
    city: str | None
    description: str
    apply_url: str
    is_remote: bool = False
    skills: list[str] = field(default_factory=list)
    date_posted: str | None = None
    fetched_at: str = field(default_factory=utc_now)
    embedding: list[float] | None = None

    def __post_init__(self):
        self.title = clean_text(self.title)
        self.company = clean_text(self.company) or None
        self.description = clean_text(self.description)
        self.skills = sorted({s.strip().lower() for s in self.skills if s and str(s).strip()})
        if self.city == "Remote":
            self.is_remote = True

    @property
    def dedup_key(self) -> str:
        """Ek hi job do sources se aaye to dono ka key same hoga."""
        return "|".join([_key_part(self.title), _key_part(self.company), _key_part(self.city)])

    @property
    def job_id(self) -> str:
        return hashlib.sha1(self.dedup_key.encode("utf-8")).hexdigest()[:16]

    def is_valid(self) -> bool:
        return bool(self.title and self.apply_url)

    def to_row(self) -> dict:
        return {
            "job_id": self.job_id,
            "source": self.source,
            "source_job_id": self.source_job_id,
            "title": self.title,
            "company": self.company,
            "city": self.city,
            "is_remote": self.is_remote,
            "description": self.description,
            "skills": self.skills,
            "apply_url": self.apply_url,
            "date_posted": self.date_posted,
            "fetched_at": self.fetched_at,
        }


def dedup(jobs: list[Job]) -> tuple[list[Job], int]:
    """Same job_id wali jobs mein se lambi description wali rakho, skills mila do."""
    best: dict[str, Job] = {}
    for job in jobs:
        if not job.is_valid():
            continue
        current = best.get(job.job_id)
        if current is None:
            best[job.job_id] = job
            continue
        keep, other = (job, current) if len(job.description) > len(current.description) else (current, job)
        keep.skills = sorted(set(keep.skills) | set(other.skills))
        best[job.job_id] = keep
    removed = len(jobs) - len(best)
    return list(best.values()), removed
