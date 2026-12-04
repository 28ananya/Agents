from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from job_agent.domain.models import FactCategory


class ResumeFactCandidate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    category: FactCategory
    value: str = Field(min_length=1, max_length=2000)
    evidence: str = Field(min_length=1, max_length=5000)


_SECTION_CATEGORIES: dict[str, FactCategory | None] = {
    "skill": FactCategory.SKILL,
    "skills": FactCategory.SKILL,
    "technical skill": FactCategory.SKILL,
    "technical skills": FactCategory.SKILL,
    "core competencies": FactCategory.SKILL,
    "technologies": FactCategory.SKILL,
    "technology": FactCategory.SKILL,
    "experience": FactCategory.EXPERIENCE,
    "work experience": FactCategory.EXPERIENCE,
    "professional experience": FactCategory.EXPERIENCE,
    "employment": FactCategory.EXPERIENCE,
    "education": FactCategory.EDUCATION,
    "projects": FactCategory.PROJECT,
    "project experience": FactCategory.PROJECT,
    "selected projects": FactCategory.PROJECT,
}
_NON_FACT_SECTIONS = {
    "summary",
    "professional summary",
    "profile",
    "objective",
    "career objective",
    "certifications",
    "certificates",
    "languages",
    "interests",
    "references",
    "volunteer",
    "volunteer experience",
    "awards",
    "honors",
    "publications",
    "leadership",
    "additional information",
}


def extract_candidates(text: str, *, limit: int = 100) -> Sequence[ResumeFactCandidate]:
    """Suggest facts only from recognizable resume sections, retaining literal source lines."""
    if limit <= 0:
        return []
    candidates: list[ResumeFactCandidate] = []
    current_category: FactCategory | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        heading = _normalize_heading(line)
        if heading in _SECTION_CATEGORIES:
            current_category = _SECTION_CATEGORIES[heading]
            continue
        if heading in _NON_FACT_SECTIONS:
            current_category = None
            continue
        if _is_unknown_heading(line):
            current_category = None
            continue
        if current_category is None:
            continue

        if current_category == FactCategory.SKILL:
            values = _split_skills(line)
        else:
            value = _remove_bullet(line)
            values = [value] if value and not _looks_like_contact_info(value) else []

        for value in values:
            cleaned = value.strip()
            if not cleaned or len(cleaned) > 2000:
                continue
            candidates.append(
                ResumeFactCandidate(
                    category=current_category,
                    value=cleaned,
                    evidence=line[:5000],
                )
            )
            if len(candidates) >= limit:
                return candidates

    return candidates


def _normalize_heading(line: str) -> str:
    return line.strip().rstrip(":").strip().casefold()


def _is_unknown_heading(line: str) -> bool:
    return line.strip().endswith(":")


def _split_skills(line: str) -> list[str]:
    cleaned = _remove_bullet(line)
    if not cleaned:
        return []
    for separator in ("|", ";", ","):
        cleaned = cleaned.replace(separator, "\n")
    return [part.strip(" \t•-") for part in cleaned.splitlines() if part.strip(" \t•-")]


def _remove_bullet(line: str) -> str:
    return line.strip().lstrip("•*-–— \t").strip()


def _looks_like_contact_info(value: str) -> bool:
    lowered = value.casefold()
    return "@" in value or lowered.startswith(("phone:", "email:", "linkedin:", "github:"))
