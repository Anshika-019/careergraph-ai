"""Deterministic, no-API-key extraction of resumes and job descriptions.

The vocabulary (technology / skill names and aliases) is read from the Relate
graph, so the extractor recognises whatever the knowledge layer contains.
Extraction is rule-based on purpose: results are reproducible for judges and
every extracted entity can be traced back to the line it came from.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Iterable

# --------------------------------------------------------------------------- #
# Data classes
# --------------------------------------------------------------------------- #


@dataclass
class ExperienceEntry:
    title: str
    company: str
    start: str | None
    end: str | None
    years: float
    techs: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    highlights: list[str] = field(default_factory=list)


@dataclass
class ProjectEntry:
    name: str
    description: str
    techs: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)


@dataclass
class TechEvidence:
    key: str
    sources: list[str]          # skills | experience | project | summary | other
    mentions: int
    years: float                # years of experience using it (from dated roles)


@dataclass
class CandidateProfile:
    id: str
    name: str
    headline: str
    total_years: float
    technologies: list[TechEvidence]
    skills: list[TechEvidence]
    experiences: list[ExperienceEntry]
    projects: list[ProjectEntry]
    sections_found: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Requirement:
    id: str
    text: str
    importance: str             # required | preferred
    mode: str                   # all | any
    targets: list[tuple[str, str]]  # (kind, key) where kind in {Technology, Skill}
    min_years: float | None = None


@dataclass
class JobPosting:
    id: str
    title: str
    company: str
    seniority: str
    min_years: float | None
    requirements: list[Requirement]
    unrecognized: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Vocabulary matcher
# --------------------------------------------------------------------------- #


class Vocabulary:
    """Alias matcher built from graph rows ``{key, kind, name, aliases}``."""

    def __init__(self, rows: Iterable[dict[str, Any]]) -> None:
        self.kind: dict[str, str] = {}
        self.name: dict[str, str] = {}
        patterns: list[tuple[re.Pattern[str], str]] = []
        for r in rows:
            key = r["key"]
            self.kind[key] = r["kind"]
            self.name[key] = r["name"]
            aliases = {a.lower() for a in (r.get("aliases") or [])} | {r["name"].lower()}
            for alias in sorted(aliases, key=len, reverse=True):
                pat = re.compile(r"(?<![A-Za-z0-9.])" + re.escape(alias) + r"(?![A-Za-z0-9])", re.IGNORECASE)
                patterns.append((pat, key))
        self._patterns = patterns

    @classmethod
    def from_taxonomy(cls) -> "Vocabulary":
        """Offline vocabulary (used by unit tests and before a store exists)."""
        from . import taxonomy

        rows = [{"key": k, "kind": "Skill", "name": v["name"], "aliases": v["aliases"]} for k, v in taxonomy.SKILLS.items()]
        rows += [{"key": k, "kind": "Technology", "name": v["name"], "aliases": v["aliases"]}
                 for k, v in taxonomy.TECHNOLOGIES.items()]
        return cls(rows)

    def find(self, text: str) -> dict[str, int]:
        """Return ``{key: mention_count}`` for every vocabulary term in ``text``.

        Longest match wins: "GitHub Actions" counts as GitHub Actions only, not
        also as Git; "Node.js" is not also JavaScript.
        """
        hits: list[tuple[int, int, str]] = []
        for pat, key in self._patterns:
            hits.extend((m.start(), m.end(), key) for m in pat.finditer(text))
        hits.sort(key=lambda h: (-(h[1] - h[0]), h[0]))
        taken: list[tuple[int, int]] = []
        counts: dict[str, int] = {}
        for start, end, key in hits:
            if any(start < e and end > s for s, e in taken):
                continue
            taken.append((start, end))
            counts[key] = counts.get(key, 0) + 1
        return counts

    def split(self, keys: Iterable[str]) -> tuple[list[str], list[str]]:
        techs = sorted(k for k in keys if self.kind.get(k) == "Technology")
        skills = sorted(k for k in keys if self.kind.get(k) == "Skill")
        return techs, skills


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

_SECTION_HEADERS: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "professional summary", "profile", "about", "about me", "objective", "career objective"),
    "skills": ("skills", "technical skills", "core skills", "key skills", "tech stack", "technologies", "competencies", "skills & tools", "skills and tools"),
    "experience": ("experience", "work experience", "professional experience", "employment", "employment history", "work history", "career history"),
    "projects": ("projects", "personal projects", "key projects", "academic projects", "selected projects", "side projects"),
    "education": ("education", "academics", "qualifications", "academic background"),
    "certifications": ("certifications", "certificates", "courses", "training", "licenses & certifications"),
    "other": ("achievements", "awards", "languages", "interests", "hobbies", "publications", "volunteering"),
}
_HEADER_LOOKUP = {h: sec for sec, hs in _SECTION_HEADERS.items() for h in hs}

_JD_REQUIRED = ("requirements", "required", "required skills", "must have", "must-have", "must haves", "what you need",
                "what you'll need", "what we're looking for", "what we are looking for", "qualifications",
                "minimum qualifications", "you have", "who you are", "responsibilities", "what you'll do",
                "what you will do", "key responsibilities", "the role", "skills")
_JD_PREFERRED = ("nice to have", "nice-to-have", "preferred", "preferred qualifications", "bonus", "bonus points",
                 "good to have", "pluses", "desirable", "plus")
_JD_IGNORE = ("about us", "about the company", "benefits", "perks", "what we offer", "compensation", "how to apply",
              "equal opportunity", "location")

_BULLET = re.compile(r"^\s*(?:[-*•▪◦●–·]|o\s|\d+[.)])\s*")
_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_MONTH_RE = r"(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)?"
_RANGE_RE = re.compile(
    _MONTH_RE + r"((?:19|20)\d{2})\s*(?:-|–|—|to)\s*" + _MONTH_RE + r"((?:19|20)\d{2}|present|current|now|today)",
    re.IGNORECASE)
_YEARS_RE = re.compile(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years|yrs)", re.IGNORECASE)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "x"


def stable_id(prefix: str, label: str, text: str) -> str:
    """Deterministic id: the same document always maps to the same node."""
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{_slug(label)}-{digest}"


def _header_of(line: str, lookup: Iterable[str]) -> str | None:
    clean = re.sub(r"^[#\s]+|[:\s]+$", "", line).strip().lower()
    if not clean or len(clean) > 40:
        return None
    return clean if clean in lookup else None


def _is_bullet(line: str) -> bool:
    return bool(_BULLET.match(line))


def _strip_bullet(line: str) -> str:
    return _BULLET.sub("", line).strip()


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in lines:
        h = _header_of(line, _HEADER_LOOKUP)
        if h:
            current = _HEADER_LOOKUP[h]
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _parse_range(text: str, today: date) -> tuple[str | None, str | None, float]:
    m = _RANGE_RE.search(text)
    if not m:
        return None, None, 0.0
    sm, sy, em, ey = m.groups()
    start_y, start_m = int(sy), _MONTHS.get((sm or "jan")[:3].lower(), 1)
    if ey.lower() in ("present", "current", "now", "today"):
        end_y, end_m, end_label = today.year, today.month, "Present"
    else:
        end_y, end_m, end_label = int(ey), _MONTHS.get((em or "jan")[:3].lower(), 1), ey
    months = max(0, (end_y * 12 + end_m) - (start_y * 12 + start_m))
    return sy, end_label, round(months / 12, 1)


def _blocks(lines: list[str]) -> list[tuple[list[str], list[str]]]:
    """Group a section into (header_lines, bullet_lines) entries."""
    blocks: list[tuple[list[str], list[str]]] = []
    heads: list[str] = []
    bullets: list[str] = []
    for line in lines:
        if not line.strip():
            continue
        if _is_bullet(line):
            bullets.append(_strip_bullet(line))
        else:
            if bullets:  # a non-bullet after bullets starts a new entry
                blocks.append((heads, bullets))
                heads, bullets = [], []
            heads.append(line.strip())
    if heads or bullets:
        blocks.append((heads, bullets))
    return blocks


def _split_title_company(line: str) -> tuple[str, str]:
    line = _RANGE_RE.sub("", line)
    line = re.sub(r"[(\[]\s*[)\]]", "", line)
    parts = [p.strip(" ,|–—-") for p in re.split(r"\s*\|\s*|\s+at\s+|\s+@\s+|\s+—\s+|\s+–\s+|\s+-\s+|,\s+", line) if p.strip(" ,|–—-")]
    if not parts:
        return "Role", ""
    return parts[0][:80], (parts[1][:80] if len(parts) > 1 else "")


# --------------------------------------------------------------------------- #
# Resume extraction
# --------------------------------------------------------------------------- #


def extract_resume(text: str, vocab: Vocabulary, display_name: str | None = None,
                   today: date | None = None) -> CandidateProfile:
    today = today or date.today()
    lines = [l.rstrip() for l in text.split("\n")]
    sections = _split_sections(lines)

    header_lines = [l.strip() for l in sections.get("header", []) if l.strip()]
    name = display_name.strip() if display_name and display_name.strip() else _guess_name(header_lines)
    headline = ""
    for l in header_lines[1:4]:
        if "@" not in l and not re.search(r"\d{5,}|\+\d", l):
            headline = re.split(r"\s*\|\s*", l)[0][:100]
            break

    # Experience entries
    experiences: list[ExperienceEntry] = []
    for heads, bullets in _blocks(sections.get("experience", [])):
        if not heads:
            continue
        head_text = " | ".join(heads)
        start, end, years = _parse_range(head_text, today)
        title, company = _split_title_company(heads[0])
        if not company and len(heads) > 1:
            company = _split_title_company(heads[1])[0]
        body = head_text + "\n" + "\n".join(bullets)
        techs, skills = vocab.split(vocab.find(body))
        experiences.append(ExperienceEntry(title, company, start, end, years, techs, skills, bullets[:4]))

    # Project entries
    projects: list[ProjectEntry] = []
    for heads, bullets in _blocks(sections.get("projects", [])):
        if not heads and not bullets:
            continue
        first = heads[0] if heads else bullets[0]
        name_part = re.split(r"\s+[—–-]\s+|:\s+|\s*\|\s*|\s*\(", first)[0].strip()[:80] or "Project"
        body = "\n".join(heads + bullets)
        techs, skills = vocab.split(vocab.find(body))
        desc = " ".join(bullets)[:240] if bullets else " ".join(heads[1:])[:240]
        projects.append(ProjectEntry(name_part, desc, techs, skills))

    # Evidence per technology/skill
    source_texts: dict[str, str] = {
        "skills": "\n".join(sections.get("skills", [])),
        "summary": "\n".join(sections.get("summary", []) + header_lines[1:3]),
        "other": "\n".join(sections.get("education", []) + sections.get("certifications", []) + sections.get("other", [])),
    }
    if len(sections) == 1:  # no recognised headers at all: treat whole text as "other"
        source_texts["other"] = text
    evidence: dict[str, dict[str, Any]] = {}

    def add(key: str, source: str, n: int, years: float = 0.0) -> None:
        e = evidence.setdefault(key, {"sources": set(), "mentions": 0, "years": 0.0})
        e["sources"].add(source)
        e["mentions"] += n
        e["years"] += years

    for source, body in source_texts.items():
        for key, n in vocab.find(body).items():
            add(key, source, n)
    for exp in experiences:
        for key in exp.techs + exp.skills:
            add(key, "experience", 1, exp.years)
    for proj in projects:
        for key in proj.techs + proj.skills:
            add(key, "project", 1)

    total_years = _total_years(sections, experiences)
    techs_ev, skills_ev = [], []
    for key, e in sorted(evidence.items()):
        item = TechEvidence(key, sorted(e["sources"]), e["mentions"], round(min(e["years"], total_years or e["years"]), 1))
        (techs_ev if vocab.kind.get(key) == "Technology" else skills_ev).append(item)

    return CandidateProfile(
        id=stable_id("cand", name, text), name=name, headline=headline, total_years=total_years,
        technologies=techs_ev, skills=skills_ev, experiences=experiences, projects=projects,
        sections_found=sorted(k for k in sections if k != "header"),
    )


def _guess_name(header_lines: list[str]) -> str:
    for l in header_lines[:3]:
        words = l.split()
        if 1 < len(words) <= 4 and all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", w) for w in words):
            return l
    return "Candidate"


def _total_years(sections: dict[str, list[str]], experiences: list[ExperienceEntry]) -> float:
    intro = "\n".join(sections.get("summary", []) + sections.get("header", []))
    explicit = [float(m) for m in _YEARS_RE.findall(intro) if float(m) <= 45]
    if explicit:
        return max(explicit)
    return round(sum(e.years for e in experiences), 1)


# --------------------------------------------------------------------------- #
# Job description extraction
# --------------------------------------------------------------------------- #


def extract_job(text: str, vocab: Vocabulary) -> JobPosting:
    lines = [l.strip() for l in text.split("\n")]
    non_empty = [l for l in lines if l]
    title_line = non_empty[0] if non_empty else "Job"
    company = ""
    for l in non_empty[:6]:
        m = re.match(r"(?i)company\s*:\s*(.+)", l)
        if m:
            company = m.group(1).strip()
    title, comp2 = _split_title_company(title_line)
    company = company or comp2
    seniority = _seniority(title_line)
    job_id = stable_id("job", f"{title}-{company}", text)

    # Section-aware walk over lines
    importance: str | None = None
    has_headers = any(_header_of(l, _JD_REQUIRED + _JD_PREFERRED) for l in lines)
    candidates: list[tuple[str, str]] = []  # (line, importance)
    for l in lines[1:]:
        if not l:
            continue
        if _header_of(l, _JD_PREFERRED):
            importance = "preferred"
            continue
        if _header_of(l, _JD_REQUIRED):
            importance = "required"
            continue
        if _header_of(l, _JD_IGNORE):
            importance = None
            continue
        if has_headers:
            if importance:
                candidates.append((_strip_bullet(l), importance))
        else:
            for sentence in re.split(r"(?<=[.;])\s+", _strip_bullet(l)):
                imp = "preferred" if re.search(r"(?i)nice to have|preferred|bonus|a plus|good to have", sentence) else "required"
                candidates.append((sentence, imp))

    requirements: list[Requirement] = []
    unrecognized: list[str] = []
    seen: set[str] = set()
    # Required lines first so a target mentioned twice keeps its higher importance
    ordered = [c for c in candidates if c[1] == "required"] + [c for c in candidates if c[1] == "preferred"]
    for line, imp in ordered:
        found = vocab.find(line)
        keys = [k for k in found if k not in seen]
        # A skill that is fully implied by a technology on the same line adds noise; keep both
        # only when the line mentions the skill explicitly (it does, since it was found).
        if not keys:
            if not found and len(line) > 15:
                unrecognized.append(line)
            continue
        seen.update(keys)
        mode = "any" if re.search(r"(?i)\bor\b|\beither\b|\bone of\b", line) else "all"
        yrs = [float(y) for y in _YEARS_RE.findall(line)]
        targets = [(vocab.kind[k], k) for k in sorted(keys)]
        requirements.append(Requirement(
            id=f"{job_id}:r{len(requirements) + 1}", text=line[:300], importance=imp, mode=mode,
            targets=targets, min_years=max(yrs) if yrs else None))

    all_years = [r.min_years for r in requirements if r.min_years] + [float(y) for y in _YEARS_RE.findall(title_line)]
    return JobPosting(id=job_id, title=title, company=company, seniority=seniority,
                      min_years=max(all_years) if all_years else None,
                      requirements=requirements, unrecognized=unrecognized[:15])


def _seniority(title: str) -> str:
    t = title.lower()
    for word, level in (("intern", "Intern"), ("junior", "Junior"), ("jr", "Junior"), ("principal", "Principal"),
                        ("staff", "Staff"), ("lead", "Lead"), ("senior", "Senior"), ("sr", "Senior")):
        if re.search(rf"\b{word}\b", t):
            return level
    return "Mid"
