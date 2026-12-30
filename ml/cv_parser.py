"""parse_cv(file_path): turn a PDF or DOCX CV into a profile."""
import re
from datetime import date
from pathlib import Path

from .skills import extract_skills


class CVReadError(ValueError):
    """The CV could not be read. The message is safe to show to the student."""


def parse_cv(file_path) -> dict:
    """Read a CV. file_path can also be Streamlit's uploaded file, so nothing is saved to disk."""
    text = read_text(file_path)
    sections = split_sections(text)
    return {
        "name": find_name(sections["top"]),
        "email": find_email(text),
        "skills": find_skills(sections),
        "education": find_education(sections["education"]),
        "experience_years": find_experience_years(sections["experience"], text),
        "projects": find_projects(sections["projects"]),
    }


# ---------- 1. File to text ----------

def read_text(file_path) -> str:
    name = str(getattr(file_path, "name", file_path)).lower()
    if hasattr(file_path, "seek"):
        file_path.seek(0)
    if not name.endswith((".pdf", ".docx")):
        raise CVReadError("Please upload a PDF or DOCX file.")
    try:
        text = _read_pdf(file_path) if name.endswith(".pdf") else _read_docx(file_path)
    except FileNotFoundError:
        raise
    except Exception as error:
        raise CVReadError("This file could not be opened. It may be damaged or password protected.") from error

    text = re.sub(r"\(cid:\d+\)", "•", text)
    text = text.replace("\u00a0", " ").replace("\u200b", "").replace("\ufb01", "fi").replace("\ufb02", "fl")
    text = "\n".join(_join_spaced_letters(line.strip()) for line in text.splitlines())
    if len(re.findall(r"[A-Za-z]", text)) < 50:
        raise CVReadError("No text found. This looks like a scanned CV. Please upload a text PDF or DOCX.")
    return text


def _read_docx(file) -> str:
    from docx import Document
    from docx.oxml.ns import qn

    document = Document(file)
    roots = [document.sections[0].header._element, document.element.body]
    lines = []
    for root in roots:
        # Every paragraph in reading order, including those in tables and text boxes.
        for paragraph in root.iter(qn("w:p")):
            if any(a.tag.endswith("}Fallback") for a in paragraph.iterancestors()):
                continue  # Word stores text boxes twice
            parts = []
            for node in paragraph.iter(qn("w:t"), qn("w:tab"), qn("w:br")):
                owner = next(a for a in node.iterancestors() if a.tag == qn("w:p"))
                if owner is not paragraph or node.getparent().tag == qn("w:tabs"):
                    continue
                parts.append(node.text or "" if node.tag == qn("w:t") else
                             "\n" if node.tag == qn("w:br") else "   ")
            bullet = "• " if paragraph.find(f"{qn('w:pPr')}/{qn('w:numPr')}") is not None else ""
            style = paragraph.find(f"{qn('w:pPr')}/{qn('w:pStyle')}")
            if style is not None and "list" in style.get(qn("w:val"), "").lower():
                bullet = "• "
            text = "".join(parts).strip()
            if text:
                lines.append(bullet + text)
    return "\n".join(lines)


def _read_pdf(file) -> str:
    import pdfplumber

    pages = []
    with pdfplumber.open(file) as pdf:
        for page in pdf.pages[:10]:
            words = page.extract_words(x_tolerance_ratio=0.15)
            pages.append(_words_to_text(words, float(page.width)))
    return "\n".join(pages)


def _words_to_text(words, width) -> str:
    """Join words into lines. A two-column page is read one column at a time."""
    rows = _group_rows(words)
    split = _find_column_gap(rows, words, width)
    if split is None:
        return "\n".join(_row_text(row) for row in rows)

    lines, left, right = [], [], []

    def flush():
        for side in (left, right):
            lines.extend(_row_text(row) for row in _group_rows(side))
            side.clear()

    for row in rows:
        if _crosses(row, split):  # full-width line, such as the name at the top
            flush()
            lines.append(_row_text(row))
        else:
            left.extend(w for w in row if w["x1"] <= split)
            right.extend(w for w in row if w["x1"] > split)
    flush()
    return "\n".join(lines)


def _group_rows(words):
    rows = []
    for word in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        if rows and abs(word["bottom"] - rows[-1][0]["bottom"]) <= 3:
            rows[-1].append(word)
        else:
            rows.append([word])
    return [sorted(row, key=lambda w: w["x0"]) for row in rows]


def _row_text(row) -> str:
    text = row[0]["text"]
    for before, word in zip(row, row[1:]):
        wide = word["x0"] - before["x1"] > 1.5 * (word["bottom"] - word["top"])
        text += ("   " if wide else " ") + word["text"]
    return text


def _crosses(row, x) -> bool:
    """True if the line runs through x without a clear gap there."""
    left = [w["x1"] for w in row if w["x0"] < x]
    right = [w["x0"] for w in row if w["x1"] > x]
    return bool(left and right) and min(right) - max(left) < 9


def _find_column_gap(rows, words, width):
    """The x position between two columns, or None for a one-column page."""
    best = None
    for percent in range(25, 76):
        x = width * percent / 100
        crossing = sum(_crosses(row, x) for row in rows) / max(len(rows), 1)
        on_left = sum(w["x1"] <= x for w in words) / max(len(words), 1)
        # Lines in a real right column start at the same place. Right-aligned dates do not.
        starts = [round(min(w["x0"] for w in row if w["x1"] > x)) for row in rows
                  if any(w["x1"] > x for w in row) and not _crosses(row, x)]
        aligned = max((sum(abs(s - t) <= 2 for t in starts) for s in set(starts)), default=0)
        if (crossing <= 0.2 and 0.15 <= on_left <= 0.85 and aligned >= max(6, len(starts) / 2)
                and (best is None or crossing < best[0])):
            best = (crossing, x)
    return best[1] if best else None


def _join_spaced_letters(line) -> str:
    """ "S K I L L S" -> "SKILLS" """
    if re.fullmatch(r"(?:[A-Z&] ){3,}[A-Z](?: {2,}(?:[A-Z&] )*[A-Z])*", line):
        return " ".join(part.replace(" ", "") for part in re.split(r" {2,}", line))
    return line


# ---------- 2. Text to sections ----------

HEADINGS = {
    "education": "education academics qualification qualifications academic-background academic-qualification "
                 "academic-qualifications educational-background educational-qualification "
                 "educational-qualifications education-background academic-history academic-record "
                 "education-and-training academic-details education-details",
    "experience": "experience experiences work-experience professional-experience employment employment-history "
                  "work-history internship internships internship-experience job-experience relevant-experience "
                  "career-history professional-background experience-and-internships work-experiences "
                  "industry-experience internships-and-experience professional-work-experience",
    "projects": "projects project academic-projects personal-projects key-projects final-year-project fyp "
                "university-projects selected-projects semester-projects projects-and-research notable-projects "
                "academic-and-personal-projects relevant-projects portfolio",
    "skills": "skills technical-skills key-skills core-skills professional-skills computer-skills it-skills "
              "skills-and-tools tools-and-technologies technologies technical-proficiency core-competencies "
              "competencies skill-set skills-and-expertise expertise areas-of-expertise technical-expertise "
              "tools software-skills hard-skills technical-skills-and-tools skills-summary programming-skills "
              "tools-and-frameworks skills-and-abilities additional-skills software-proficiency",
    "other": "summary professional-summary career-summary profile about about-me objective career-objective "
             "personal-statement certifications certificates certification courses trainings training "
             "courses-and-certifications certifications-and-courses licenses-and-certifications achievements "
             "awards honors honors-and-awards awards-and-achievements achievements-and-awards activities "
             "extracurricular-activities extra-curricular-activities co-curricular-activities volunteer "
             "volunteering volunteer-experience volunteer-work leadership publications workshops coursework "
             "relevant-coursework languages language soft-skills strengths trainings-and-certifications "
             "certifications-and-trainings executive-summary profile-summary",
    "ignore": "references reference interests hobbies hobbies-and-interests interests-and-hobbies contact "
              "contact-information contact-details contact-info contact-me personal-information "
              "personal-details personal-info personal-data declaration",
}
_HEADING = {name.replace("-", " "): section for section, names in HEADINGS.items() for name in names.split()}
_HEADING_NO_SPACES = {name.replace(" ", ""): section for name, section in _HEADING.items()}


def split_sections(text) -> dict[str, str]:
    """Cut the CV at its headings. Lines before the first heading go to "top"."""
    sections = {key: [] for key in ["top", *HEADINGS]}
    current = "top"
    for line in text.splitlines():
        section, rest = _read_heading(line)
        if section:
            current = section
            line = rest
        if line.strip():
            sections[current].append(line.strip())
    return {key: "\n".join(lines) for key, lines in sections.items()}


def _read_heading(line):
    def lookup(words):
        words = re.sub(r"\s*[&/+]\s*", " and ", words)
        words = " ".join(re.sub(r"[^A-Za-z ]", " ", words).lower().split())
        return _HEADING.get(words) or _HEADING_NO_SPACES.get(words)

    if re.match(r"\s*[•·●▪◦‣*-]\s*\S+.*[:,]", line):
        return None, line  # a bullet such as "• Tools: Git"
    if len(line) <= 45 and lookup(line) and not re.search(r"[,;]", line):
        letters = re.sub(r"[^A-Za-z]", "", line)
        if letters[0].isupper():
            return lookup(line), ""
    label, colon, rest = line.partition(":")
    if colon and len(label) <= 35 and label[:1].isupper() and rest.strip():
        # "Skills: Python, SQL" starts a section, but "Languages: Python" inside Skills does not.
        if lookup(label) in ("skills", "education", "experience", "projects") and label.lower().strip() not in (
                "tools", "technologies", "project", "training", "expertise"):
            return lookup(label), rest.strip()
    return None, line


# ---------- 3. Sections to profile ----------

_EMAIL = r"[A-Za-z0-9._%+\-]+\s?@\s?[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}"
_NOT_NAME = re.compile(
    r"\b(?:curriculum|vitae|resume|cv|profile|summary|engineer|developer|designer|analyst|student|graduate|"
    r"manager|accountant|intern|officer|executive|specialist|assistant|scientist|university|college|institute|"
    r"road|street|house|phase|block|sector|pakistan|karachi|lahore|islamabad|rawalpindi|faisalabad|peshawar|"
    r"multan|quetta|hyderabad|address|phone|mobile|email|linkedin|github|objective|marketer|writer|bachelor|"
    r"bachelors|master|masters|bs|bsc|bba|mba|contact|page)\b", re.I)


def find_email(text) -> str:
    match = re.search(_EMAIL, text)
    return re.sub(r"\s", "", match.group()).rstrip(".").lower() if match else ""


def find_name(top) -> str:
    for line in top.splitlines()[:12]:
        labelled = re.match(r"(?:full\s+)?name\s*[:\-]\s*(.+)", line, re.I)
        line = labelled.group(1) if labelled else line
        # "Ali Khan | Karachi" and "Ali Khan   0300..." keep only the name
        line = re.split(r"\s{3,}|[|•,]|\s[-–—]\s", line)[0].strip()
        words = line.split()
        if (2 <= len(words) <= 5 and re.fullmatch(r"[^\W\d_][^\W\d_.'’\- ]*(?:[ .'’\-]+[^\W\d_]*)*", line)
                and all(w[0].isupper() or w.lower() in ("bin", "ul", "ur", "al", "e") for w in words)
                and not _NOT_NAME.search(line) and not extract_skills(line)):
            return line.title() if line.isupper() or line.islower() else line
    return ""


def find_skills(sections) -> list[str]:
    """Skills section first, then the rest. Interests and references are left out."""
    order = ["skills", "projects", "experience", "other", "education", "top"]
    return list(dict.fromkeys(s for key in order for s in extract_skills(sections[key])))


_BULLET = re.compile(r"^\s*(?:[•·●▪◦‣*➢✓❖■□\uf0b7\uf0a7\uf0d8]|[-–—](?=\s)|o(?=\s))\s*")
_DEGREE = re.compile(
    r"\b(?:ph\.?\s?d|m\.?\s?phil|bachelor'?s?|master'?s?|b\.?s\.?c?s?|m\.?s\.?c?|b\.?\s?e|b\.?\s?tech|b\.?\s?com|m\.?\s?com|"
    r"b\.?b\.?a|m\.?b\.?a|b\.?\s?a|m\.?\s?a|b\.?\s?ed|bsse|bsit|bsai|bsds|mbbs|ll\.?b|pharm\.?\s?-?d|"
    r"acca|c\.?a|a\.?c\.?m\.?a|f\.?\s?sc|f\.?\s?a|i\.?\s?com|i\.?c\.?s|d\.?a\.?e|h\.?s\.?s\.?c|s\.?s\.?c|"
    r"intermediate|matric(?:ulation)?|[oa][\s\-]?levels?|diploma|associate degree|"
    r"higher secondary(?: school)?|secondary school)\b\.?", re.I)
_INSTITUTE = re.compile(
    r"\b(?:university|college|institute|school|academy|fast|nuces|nust|lums|iba|comsats|ned|uet|giki|szabist|"
    r"pieas|itu|board|campus|numl|bahria|iiu|qau|ucp|umt)\b", re.I)


def find_education(section) -> list[str]:
    """One line per degree, e.g. "BS Computer Science, NED University, 2021 - 2025"."""
    entries, current = [], []

    for line in section.splitlines():
        line = re.sub(r"\s{3,}", ", ", _BULLET.sub("", line)).strip(" ,|")
        degree = _DEGREE.search(line) and not _is_lowercase_word(_DEGREE.search(line).group())
        institute = _has_institute(line)
        if not line or re.match(r"(?:relevant )?(?:coursework|courses|subjects|thesis|activities)\b", line, re.I):
            continue
        if re.fullmatch(r"(?:(?:degree|institute|institution|year|cgpa|gpa|grade|board|passing|marks|"
                        r"university|/|&|,|and|of|percentage|qualification|session|program)\W*)+", line, re.I):
            continue  # table header
        if current and ((degree and any(map(_DEGREE.search, current))) or (institute and any(map(_has_institute, current)))):
            entries.append(current)
            current = []
        if degree or institute or re.search(r"\b(?:19|20)\d\d\b|gpa|grade|%|marks", line, re.I):
            current.append(line)
        elif len(current) == 1 and len(line.split()) <= 8:
            current.append(line)
    if current:
        entries.append(current)
    return [re.sub(r"([-–—]), ", r"\1 ", ", ".join(entry)) for entry in entries if len(entry) > 1 or _DEGREE.search(entry[0])
            or _has_institute(entry[0])][:6]


def _has_institute(line) -> bool:
    return bool(_INSTITUTE.search(_DEGREE.sub("", line)))  # "Higher Secondary School" is a degree


def _is_lowercase_word(word) -> bool:
    return word.islower() and len(word.strip(".")) <= 3  # "be", "a", "ms" inside a sentence


_MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1)}
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_POINT = rf"(?:(?:\d{{1,2}}\s+)?{_MONTH}[\s,'’\-]*(?:(?:19|20)\d\d|\d\d\b)|(?:\d{{1,2}}[/.\-])?\d{{1,2}}[/.\-](?:19|20)\d\d|(?:19|20)\d\d)"
_NOW = r"(?:present|current(?:ly)?|now|to\s?date|till\s?(?:date|now)|ongoing|continu\w+|date)"
_RANGE = re.compile(
    rf"(?P<start>{_POINT}|{_MONTH})\s*(?:-|–|—|\bto\b|\btill\b|\buntil\b)\s*(?P<end>{_POINT}|{_NOW})", re.I)


def find_experience_years(section, full_text="") -> float:
    """Add up the job dates in the experience section. Overlapping jobs count once."""
    months = set()
    today = date.today()
    now = today.year * 12 + today.month
    for match in _RANGE.finditer(section):
        end = _read_date(match["end"], is_end=True)
        end = min(end, now) if end else now
        start = _read_date(match["start"], is_end=False)
        if start is None:  # "Jun - Aug 2023"
            month = _MONTHS[match["start"][:3].lower()]
            year = (end - 1) // 12
            start = year * 12 + month
            if start > end:
                start -= 12
        if start <= end and end - start < 12 * 45:
            months.update(range(start, end + 1))
    for match in re.finditer(r"\(?\b(\d{1,2})[\s-]*(month|week)s?\b", section, re.I):
        if not months:
            months.update(range(int(match[1]) if match[2].lower() == "month" else max(1, int(match[1]) // 4)))
    if not months:
        said = re.search(r"\b(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b(?:\s+\w+){0,3}\s+experience", full_text, re.I)
        return float(said[1]) if said else 0.0
    return round(len(months) / 12, 1)


def _read_date(text, is_end):
    """A date as a count of months, or None for "present" and a month with no year."""
    text = text.lower()
    year = re.search(r"(?:19|20)\d\d", text)
    short = re.search(r"[a-z.\s,'’\-](\d\d)$", text)
    if not year and not short:
        return None
    year = int(year.group()) if year else 2000 + int(short[1])
    month = re.search(r"[a-z]{3}", text)
    numbers = re.findall(r"\d{1,2}(?=[/.\-])", text)
    if month:
        month = _MONTHS[month.group()]
    elif numbers and 1 <= int(numbers[-1]) <= 12:
        month = int(numbers[-1])
    else:
        # Only years: "2021 - 2023" counts as 2 years
        return year * 12 + (0 if is_end else 1)
    return year * 12 + month


def find_projects(section) -> list[str]:
    """One text per project: "Title: description"."""
    lines = section.splitlines()
    has_titles = any(not _BULLET.match(line) for line in lines) and any(_BULLET.match(line) for line in lines)
    starts_with_bullet = bool(lines) and bool(_BULLET.match(lines[0]))
    projects = []  # [title, description parts]
    for number, line in enumerate(lines):
        bullet = bool(_BULLET.match(line))
        text = re.sub(r"\s{2,}", " ", _BULLET.sub("", line)).strip()
        if not text:
            continue
        previous = lines[number - 1].rstrip() if number else ""
        if starts_with_bullet:
            new = bullet  # every bullet is a project
        elif bullet:
            new = False
        elif has_titles:
            new = _looks_like_title(text) and not previous.endswith((",", "and", "&"))
        else:
            new = ":" in text[:60] and _looks_like_title(text.rstrip(".")) \
                or _looks_like_title(text) and (previous.endswith((".", ")")) or _is_title_case(text))
        if new or not projects:
            projects.append([text, []])
        else:
            projects[-1][1].append(text)
    result = []
    for title, description in projects:
        joint = " " if title.endswith((".", ":", ";", ",")) or ":" in title else ": "
        text = joint.join([title, " ".join(description)]) if description else title
        result.append(text if len(text) <= 400 else text[:397].rsplit(" ", 1)[0] + "...")
    return result[:10]


def _is_title_case(text) -> bool:
    words = text.split()
    return 2 <= len(words) <= 7 and "," not in text and all(w[0].isupper() for w in words if len(w) > 3)


def _looks_like_title(text) -> bool:
    if re.match(r"(?:tools?|tech(?:nologies| stack)?|stack|github|link|role|duration|description)\b\s*(?:used)?\s*:", text, re.I):
        return False
    return (text[0].isupper() or text[0].isdigit()) and (len(text.split()) <= 14 or ":" in text[:60]) \
        and not text.endswith(".")
