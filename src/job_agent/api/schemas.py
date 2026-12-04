from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from job_agent.domain.models import ApplicationStatus, FactCategory


class ProfileFactCreate(BaseModel):
    category: FactCategory
    value: str = Field(min_length=1)
    source: str = Field(min_length=1)
    evidence: str = Field(min_length=1)


class ProfileFactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category: FactCategory
    value: str
    source: str
    evidence: str
    verified: bool


class ConfirmationRequest(BaseModel):
    confirmed: bool


class ResumeCandidateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    resume_id: UUID
    resume_filename: str
    category: FactCategory
    value: str
    evidence: str
    status: Literal["pending", "confirmed", "rejected"]
    user_edited: bool


class ResumeDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    extracted_characters: int
    created_at: datetime


class ResumeImportResponse(ResumeDocumentResponse):
    candidate_count: int
    candidates: list[ResumeCandidateResponse]


class ResumeCandidateUpdate(BaseModel):
    category: FactCategory
    value: str = Field(min_length=1, max_length=2000)
    evidence: str = Field(min_length=1, max_length=5000)


class CandidateReviewRequest(BaseModel):
    explicit_confirmation: bool


class JobPostingCreate(BaseModel):
    source: str = Field(min_length=1)
    external_id: str | None = None
    title: str = Field(min_length=1)
    company: str = Field(min_length=1)
    url: HttpUrl
    location: str = Field(min_length=1)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    remote: bool = False
    description: str = Field(min_length=1)
    required_skills: list[str] = Field(default_factory=list)


class JobPostingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source: str
    external_id: str | None
    title: str
    company: str
    url: HttpUrl
    location: str
    country: str | None
    remote: bool
    description: str
    required_skills: list[str]


class ApplicationCreate(BaseModel):
    job_id: UUID


class DraftUpdate(BaseModel):
    payload: dict[str, object]


class ApprovalRequest(BaseModel):
    explicit_confirmation: bool
    expected_digest: str = Field(pattern=r"^[a-f0-9]{64}$")


class ApplicationResponse(BaseModel):
    id: UUID
    job_id: UUID
    status: ApplicationStatus
    draft_payload: dict[str, object]
    draft_digest: str
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class StatusUpdate(BaseModel):
    status: ApplicationStatus
    notes: str | None = None


class ApplicationEventCreate(BaseModel):
    event_type: Literal["note", "follow_up_sent", "interview_scheduled", "rejection_received"]
    notes: str | None = None


class ApplicationEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    application_id: UUID
    event_type: str
    notes: str | None
    created_at: datetime
