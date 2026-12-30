"""extract_skills(text): find the skills from skills.json in any text."""
import html
import json
import re
from functools import lru_cache
from pathlib import Path

MAX_CHARS = 30_000  # longer than any real CV or job post
SKILLS_FILE = Path(__file__).with_name("skills.json")

# What may stand next to a "careful" word (R, Go, Excel...) for it to count as a list item.
_BEFORE = re.compile(
    r"(?:^|[,;:/|•·●▪◦‣*(\[\n&]|\s[-–—]"
    r"|\b(?:and|or|in|using|with|of|like|including|knowledge|know|advanced|basic|ms|core))\s*$",
    re.I)
_AFTER = re.compile(
    r"\s*(?:$|[,;:/|•·●▪◦‣)\]\n&]|\.(?:\s|$)|\s[-–—(]"
    r"|(?:and|or|with|for|using|programming|language|developer|development|engineer|framework|skills)\b)",
    re.I)
# Around a "team" word (sales, finance...), these mean a department, not a skill: "the finance team".
_TEAM_BEFORE = re.compile(r"(?<!responsible )\b(?:for|the|our|by|to|from|across|between|their|with)\s+$", re.I)
_TEAM_AFTER = re.compile(
    r"\s+(?:(?:and|&)\s+\w+\s+)?(?:teams?|departments?|dept|data|reports?|figures|staff|division|records|numbers)\b", re.I)
_NEARBY = 100  # a "strict" word needs another skill within this many characters


@lru_cache(maxsize=1)
def load_skills() -> dict:
    return json.loads(SKILLS_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _index():
    names, careful = {}, {}
    for key, info in load_skills().items():
        for name in [key, *info["aliases"]]:
            names[name] = key
        for form, mode in info.get("careful", {}).items():
            careful[form.lower()] = (form, mode)

    def to_regex(name):
        # "machine learning" also matches "machine-learning" and a line break
        return r"[\s\-]+".join(re.escape(part) for part in name.split())

    longest_first = sorted(names, key=len, reverse=True)
    pattern = re.compile(
        r"(?<![A-Za-z0-9_])(?:" + "|".join(map(to_regex, longest_first)) + r")(?![A-Za-z0-9_+#])",
        re.I)
    lookup = {re.sub(r"[\s\-]+", " ", name): key for name, key in names.items()}
    return pattern, lookup, careful


def clean_text(text) -> str:
    """Remove HTML, links and emails, which would otherwise give false skills."""
    if not isinstance(text, str):
        return ""
    text = html.unescape(text[:MAX_CHARS])
    text = re.sub(r"<(?:br|/p|/li|/div|/h\d)\b[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"</?[a-zA-Z][^<>]{0,300}>", " ", text)
    text = re.sub(r"\S+@\S+\.\w+", " ", text)
    text = re.sub(r"(?:https?://|www\.)\S+|\b(?:github|linkedin|gitlab)\.(?:com|io)\S*", " ", text, flags=re.I)
    return text.replace("\u00a0", " ").replace("\u200b", "")


def extract_skills(text: str) -> list[str]:
    """Return the skills found in the text, in the order they appear, e.g. ["python", "sql"]."""
    text = clean_text(text)
    pattern, lookup, careful = _index()

    found, strict = [], []  # (position, skill)
    for match in pattern.finditer(text):
        written = match.group()
        name = re.sub(r"[\s\-]+", " ", written.lower())
        skill = lookup[name]
        form, mode = careful.get(name, (None, None))
        if mode is None:
            found.append((match.start(), skill))
            continue
        in_list = _is_list_item(text, match.start(), match.end())
        if mode == "team":
            before = text[max(0, match.start() - 25):match.start()]
            if not _TEAM_BEFORE.search(before) and not _TEAM_AFTER.match(text[match.end():match.end() + 40]):
                found.append((match.start(), skill))
            continue
        if mode == "strict":
            commas = re.search(r"[,;/|•]\s*$", text[:match.start()]) or re.match(r"\s*[,;/|•]", text[match.end():])
            if in_list and (written in (form, form.upper()) or commas):
                strict.append((match.start(), skill))
        elif in_list or (written == form and not (
                mode == "verb" and re.match(r"\s+(?:in|at|as|to)\b", text[match.end():]))):
            found.append((match.start(), skill))

    sure = [position for position, _ in found]
    found += [(p, s) for p, s in strict if any(abs(p - q) <= _NEARBY for q in sure)]
    return list(dict.fromkeys(skill for _, skill in sorted(found)))


def _is_list_item(text, start, end) -> bool:
    if re.match(r"-\w|\s?&\s?D\b", text[end:]):  # Go-to-market, R&D
        return False
    return bool(_BEFORE.search(text[max(0, start - 15):start]) and _AFTER.match(text[end:end + 15]))


def skill_label(skill: str) -> str:
    """How a skill is written on screen: "javascript" -> "JavaScript"."""
    info = load_skills().get(skill.lower())
    return info["label"] if info else skill.title()


def is_scored(skill: str) -> bool:
    """Soft skills and names that are not in skills.json do not change the score."""
    info = load_skills().get(skill)
    return info is not None and info["group"] != "soft"


def add_implied(skills) -> set[str]:
    """Add skills that the given ones prove: Django also means Python."""
    known = load_skills()
    result, queue = set(), [s.lower().strip() for s in skills]
    while queue:
        skill = queue.pop()
        if skill not in result:
            result.add(skill)
            queue += known.get(skill, {}).get("implies", [])
    return result


def normalise_skills(value) -> list[str]:
    """Read a skills column, whether it is a list or JSON text, into skills.json names."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = value.split(",")
    if not hasattr(value, "__iter__"):
        return []
    lookup = _index()[1]
    names = [re.sub(r"[\s\-]+", " ", str(v).strip().lower()) for v in value]
    return list(dict.fromkeys(lookup.get(n, n) for n in names if n))
