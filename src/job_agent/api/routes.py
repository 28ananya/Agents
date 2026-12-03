from collections.abc import Generator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from job_agent.api.schemas import (
    ApplicationCreate,
    ApplicationEventCreate,
    ApplicationEventResponse,
    ApplicationResponse,
    ApprovalRequest,
    ConfirmationRequest,
    DraftUpdate,
    JobPostingCreate,
    JobPostingResponse,
    ProfileFactCreate,
    ProfileFactResponse,
    StatusUpdate,
)
from job_agent.db.models import (
    ApplicationEventRecord,
    ApplicationRecord,
    JobPostingRecord,
    ProfileFactRecord,
)
from job_agent.domain.approval import ApplicationDraft, ApprovalError, payload_digest
from job_agent.domain.matching import score_job
from job_agent.domain.models import ApplicationStatus, JobPosting, ProfileFact

router = APIRouter(prefix="/api/v1")

_ALLOWED_TRANSITIONS: dict[ApplicationStatus, set[ApplicationStatus]] = {
    ApplicationStatus.SAVED: {ApplicationStatus.DRAFTING, ApplicationStatus.WITHDRAWN},
    ApplicationStatus.DRAFTING: {
        ApplicationStatus.SAVED,
        ApplicationStatus.READY_FOR_REVIEW,
        ApplicationStatus.WITHDRAWN,
    },
    ApplicationStatus.READY_FOR_REVIEW: {
        ApplicationStatus.DRAFTING,
        ApplicationStatus.WITHDRAWN,
    },
    ApplicationStatus.APPROVED: {
        ApplicationStatus.SUBMITTED,
        ApplicationStatus.WITHDRAWN,
    },
    ApplicationStatus.SUBMITTED: {
        ApplicationStatus.INTERVIEWING,
        ApplicationStatus.REJECTED,
        ApplicationStatus.WITHDRAWN,
    },
    ApplicationStatus.INTERVIEWING: {
        ApplicationStatus.REJECTED,
        ApplicationStatus.WITHDRAWN,
    },
    ApplicationStatus.REJECTED: set(),
    ApplicationStatus.WITHDRAWN: set(),
}


def get_session(request: Request) -> Generator[Session, None, None]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory() as session:
        yield session


DatabaseSession = Annotated[Session, Depends(get_session)]


@router.post(
    "/profile/facts",
    response_model=ProfileFactResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_profile_fact(
    body: ProfileFactCreate,
    session: DatabaseSession,
) -> ProfileFactRecord:
    record = ProfileFactRecord(
        category=body.category.value,
        value=body.value,
        source=body.source,
        evidence=body.evidence,
        verified=False,
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return record


@router.get("/profile/facts", response_model=list[ProfileFactResponse])
def list_profile_facts(session: DatabaseSession) -> list[ProfileFactRecord]:
    return list(session.scalars(select(ProfileFactRecord).order_by(ProfileFactRecord.created_at)))


@router.post("/profile/facts/{fact_id}/confirm", response_model=ProfileFactResponse)
def confirm_profile_fact(
    fact_id: UUID,
    body: ConfirmationRequest,
    session: DatabaseSession,
) -> ProfileFactRecord:
    record = session.get(ProfileFactRecord, str(fact_id))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile fact not found.")
    if not body.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation is required to verify a profile fact.",
        )
    record.verified = True
    session.commit()
    session.refresh(record)
    return record


@router.post(
    "/jobs",
    response_model=JobPostingResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_job(
    body: JobPostingCreate,
    session: DatabaseSession,
) -> JobPostingRecord:
    record = JobPostingRecord(
        source=body.source,
        external_id=body.external_id,
        title=body.title,
        company=body.company,
        url=str(body.url),
        location=body.location,
        country=body.country.upper() if body.country else None,
        remote=body.remote,
        description=body.description,
        required_skills=body.required_skills,
    )
    session.add(record)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A job with this source identifier or URL already exists.",
        ) from error
    session.refresh(record)
    return record


@router.get("/jobs", response_model=list[JobPostingResponse])
def list_jobs(session: DatabaseSession) -> list[JobPostingRecord]:
    return list(
        session.scalars(select(JobPostingRecord).order_by(JobPostingRecord.retrieved_at.desc()))
    )


@router.get("/jobs/{job_id}/match")
def match_job(job_id: UUID, session: DatabaseSession) -> dict[str, object]:
    record = session.get(JobPostingRecord, str(job_id))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job posting not found.")
    profile_records = session.scalars(
        select(ProfileFactRecord).where(ProfileFactRecord.verified.is_(True))
    )
    profile_facts = [
        ProfileFact(
            id=UUID(fact.id),
            category=fact.category,
            value=fact.value,
            source=fact.source,
            evidence=fact.evidence,
            verified=True,
        )
        for fact in profile_records
    ]
    job = JobPosting(
        id=UUID(record.id),
        source=record.source,
        external_id=record.external_id,
        title=record.title,
        company=record.company,
        url=record.url,
        location=record.location,
        country=record.country,
        remote=record.remote,
        description=record.description,
        required_skills=record.required_skills,
    )
    return score_job(job, profile_facts).model_dump(mode="json")


@router.post(
    "/applications",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_application(
    body: ApplicationCreate,
    session: DatabaseSession,
) -> ApplicationResponse:
    job = session.get(JobPostingRecord, str(body.job_id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job posting not found.")
    record = ApplicationRecord(job_id=job.id)
    session.add(record)
    session.flush()
    session.add(
        ApplicationEventRecord(
            application_id=record.id,
            event_type="status_changed",
            notes="Application saved.",
        )
    )
    session.commit()
    session.refresh(record)
    return _application_response(record)


@router.get("/applications", response_model=list[ApplicationResponse])
def list_applications(session: DatabaseSession) -> list[ApplicationResponse]:
    records = session.scalars(
        select(ApplicationRecord).order_by(ApplicationRecord.created_at.desc())
    )
    return [_application_response(record) for record in records]


@router.put("/applications/{application_id}/draft", response_model=ApplicationResponse)
def update_application_draft(
    application_id: UUID,
    body: DraftUpdate,
    session: DatabaseSession,
) -> ApplicationResponse:
    record = _get_application(session, application_id)
    if ApplicationStatus(record.status) in {
        ApplicationStatus.SUBMITTED,
        ApplicationStatus.INTERVIEWING,
        ApplicationStatus.REJECTED,
        ApplicationStatus.WITHDRAWN,
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A submitted or closed application cannot be edited.",
        )
    record.draft_payload = body.payload
    record.approved_payload_digest = None
    record.approved_at = None
    record.status = ApplicationStatus.READY_FOR_REVIEW.value
    _add_event(session, record.id, "draft_updated", "Application draft updated.")
    session.commit()
    session.refresh(record)
    return _application_response(record)


@router.post("/applications/{application_id}/approve", response_model=ApplicationResponse)
def approve_application(
    application_id: UUID,
    body: ApprovalRequest,
    session: DatabaseSession,
) -> ApplicationResponse:
    record = _get_application(session, application_id)
    if record.status != ApplicationStatus.READY_FOR_REVIEW.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The application must be ready for review before approval.",
        )
    draft = ApplicationDraft(payload=record.draft_payload)
    try:
        draft.approve(
            explicit_confirmation=body.explicit_confirmation,
            expected_digest=body.expected_digest,
        )
    except ApprovalError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    record.approved_payload_digest = draft.approved_digest
    record.approved_at = draft.approved_at
    record.status = ApplicationStatus.APPROVED.value
    _add_event(session, record.id, "approved", "User approved the exact current draft.")
    session.commit()
    session.refresh(record)
    return _application_response(record)


@router.post("/applications/{application_id}/status", response_model=ApplicationResponse)
def update_application_status(
    application_id: UUID,
    body: StatusUpdate,
    session: DatabaseSession,
) -> ApplicationResponse:
    record = _get_application(session, application_id)
    current = ApplicationStatus(record.status)
    if body.status not in _ALLOWED_TRANSITIONS[current]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot move an application from {current.value} to {body.status.value}.",
        )
    if body.status == ApplicationStatus.SUBMITTED:
        draft = ApplicationDraft(
            payload=record.draft_payload,
            approved_digest=record.approved_payload_digest,
            approved_at=record.approved_at,
        )
        if not draft.is_approved():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A current explicit approval is required before recording submission.",
            )
    record.status = body.status.value
    _add_event(session, record.id, "status_changed", body.notes or body.status.value)
    session.commit()
    session.refresh(record)
    return _application_response(record)


@router.post(
    "/applications/{application_id}/events",
    response_model=ApplicationEventResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_application_event(
    application_id: UUID,
    body: ApplicationEventCreate,
    session: DatabaseSession,
) -> ApplicationEventRecord:
    record = _get_application(session, application_id)
    event = ApplicationEventRecord(
        application_id=record.id,
        event_type=body.event_type,
        notes=body.notes,
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    return event


@router.get(
    "/applications/{application_id}/events",
    response_model=list[ApplicationEventResponse],
)
def list_application_events(
    application_id: UUID,
    session: DatabaseSession,
) -> list[ApplicationEventRecord]:
    _get_application(session, application_id)
    return list(
        session.scalars(
            select(ApplicationEventRecord)
            .where(ApplicationEventRecord.application_id == str(application_id))
            .order_by(ApplicationEventRecord.created_at)
        )
    )


def _get_application(session: Session, application_id: UUID) -> ApplicationRecord:
    record = session.get(ApplicationRecord, str(application_id))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    return record


def _add_event(session: Session, application_id: str, event_type: str, notes: str) -> None:
    session.add(
        ApplicationEventRecord(
            application_id=application_id,
            event_type=event_type,
            notes=notes,
        )
    )


def _application_response(record: ApplicationRecord) -> ApplicationResponse:
    return ApplicationResponse(
        id=UUID(record.id),
        job_id=UUID(record.job_id),
        status=ApplicationStatus(record.status),
        draft_payload=record.draft_payload,
        draft_digest=payload_digest(record.draft_payload),
        approved_at=record.approved_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
