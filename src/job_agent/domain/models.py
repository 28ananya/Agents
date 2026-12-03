from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class FactCategory(StrEnum):
    SKILL = "skill"
    EXPERIENCE = "experience"
    EDUCATION = "education"
    PROJECT = "project"
    ACHIEVEMENT = "achievement"
    PREFERENCE = "preference"


class ProfileFact(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    id: UUID = Field(default_factory=uuid4)
    category: FactCategory
    value: str = Field(min_length=1)
    source: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    verified: bool = False


class ProfileFactCandidate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    category: FactCategory
    value: str = Field(min_length=1)
    source: str = Field(min_length=1)
    evidence: str = Field(min_length=1)


class JobPosting(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    id: UUID = Field(default_factory=uuid4)
    source: str = Field(min_length=1)
    external_id: str | None = None
    title: str = Field(min_length=1)
    company: str = Field(min_length=1)
    url: HttpUrl
    location: str = Field(min_length=1)
    country: str | None = None
    remote: bool = False
    description: str = Field(min_length=1)
    required_skills: list[str] = Field(default_factory=list)


class MatchEvidence(BaseModel):
    required_skill: str
    fact_id: UUID
    source: str
    excerpt: str


class MatchResult(BaseModel):
    job_id: UUID
    score: int | None
    matched_skills: list[str]
    missing_skills: list[str]
    reasons: list[str]
    evidence: list[MatchEvidence] = Field(default_factory=list)


class ApplicationStatus(StrEnum):
    SAVED = "saved"
    DRAFTING = "drafting"
    READY_FOR_REVIEW = "ready_for_review"
    APPROVED = "approved"
    SUBMITTED = "submitted"
    INTERVIEWING = "interviewing"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
