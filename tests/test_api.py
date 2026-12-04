from io import BytesIO
from uuid import UUID

from docx import Document
from fastapi.testclient import TestClient


def _job_payload() -> dict[str, object]:
    return {
        "source": "manual",
        "external_id": "job-1",
        "title": "Backend Engineer",
        "company": "Example",
        "url": "https://example.com/jobs/1",
        "location": "Remote",
        "country": "us",
        "remote": True,
        "description": "Build backend systems.",
        "required_skills": ["Python", "Rust"],
    }


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_local_dashboard_and_static_assets_are_served(client: TestClient) -> None:
    dashboard = client.get("/")
    stylesheet = client.get("/static/app.css")
    script = client.get("/static/app.js")
    favicon = client.get("/static/favicon.svg")

    assert dashboard.status_code == 200
    assert "Job Application Workspace" in dashboard.text
    assert 'id="fact-form"' in dashboard.text
    assert 'id="applications-list"' in dashboard.text
    assert stylesheet.status_code == 200
    assert "workspace-section" in stylesheet.text
    assert script.status_code == 200
    assert 'const api = "/api/v1";' in script.text
    assert favicon.status_code == 200
    assert "Extract reviewable facts" in dashboard.text


def _docx_resume() -> bytes:
    document = Document()
    document.add_paragraph("Skills")
    document.add_paragraph("Python, SQL")
    document.add_paragraph("Experience")
    document.add_paragraph("Built services using Python.")
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def test_resume_import_requires_review_before_profile_confirmation(client: TestClient) -> None:
    uploaded = client.post(
        "/api/v1/resumes",
        files={
            "file": (
                "resume.docx",
                _docx_resume(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )

    assert uploaded.status_code == 201
    result = uploaded.json()
    assert result["filename"] == "resume.docx"
    assert result["candidate_count"] == 3
    assert all(candidate["status"] == "pending" for candidate in result["candidates"])
    assert all(candidate["resume_filename"] == "resume.docx" for candidate in result["candidates"])
    assert result["candidates"][0]["value"] == "Python"
    assert result["candidates"][0]["evidence"] == "Python, SQL"

    resume_records = client.get("/api/v1/resumes")
    assert resume_records.status_code == 200
    assert resume_records.json()[0]["filename"] == "resume.docx"
    assert "content_sha256" not in resume_records.json()[0]

    facts_before_confirmation = client.get("/api/v1/profile/facts")
    assert facts_before_confirmation.json() == []

    candidate = result["candidates"][0]
    edited = client.patch(
        f"/api/v1/resume-candidates/{candidate['id']}",
        json={
            "category": "skill",
            "value": "Python programming",
            "evidence": "Python, SQL",
        },
    )
    assert edited.status_code == 200
    assert edited.json()["user_edited"] is True
    assert edited.json()["resume_filename"] == "resume.docx"

    fact = client.post(
        f"/api/v1/resume-candidates/{candidate['id']}/confirm",
        json={"explicit_confirmation": True},
    )
    assert fact.status_code == 200
    assert fact.json()["value"] == "Python programming"
    assert fact.json()["source"] == "Resume: resume.docx (user-reviewed)"
    assert fact.json()["verified"] is True

    facts_after_confirmation = client.get("/api/v1/profile/facts")
    assert len(facts_after_confirmation.json()) == 1
    job_payload = _job_payload()
    job_payload["required_skills"] = ["Python programming"]
    job = client.post("/api/v1/jobs", json=job_payload)
    match = client.get(f"/api/v1/jobs/{job.json()['id']}/match")
    assert match.status_code == 200
    assert match.json()["score"] == 100
    assert match.json()["evidence"][0]["source"] == "Resume: resume.docx (user-reviewed)"
    assert client.get("/api/v1/resume-candidates?status=pending").json() == [
        result["candidates"][1],
        result["candidates"][2],
    ]
    duplicate_confirmation = client.post(
        f"/api/v1/resume-candidates/{candidate['id']}/confirm",
        json={"explicit_confirmation": True},
    )
    assert duplicate_confirmation.status_code == 409


def test_resume_candidates_can_be_rejected_and_invalid_uploads_fail(client: TestClient) -> None:
    uploaded = client.post(
        "/api/v1/resumes",
        files={"file": ("resume.docx", _docx_resume(), "application/octet-stream")},
    )
    candidate_id = uploaded.json()["candidates"][0]["id"]
    missing_confirmation = client.post(
        f"/api/v1/resume-candidates/{candidate_id}/reject",
        json={"explicit_confirmation": False},
    )
    assert missing_confirmation.status_code == 400
    rejected = client.post(
        f"/api/v1/resume-candidates/{candidate_id}/reject",
        json={"explicit_confirmation": True},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    not_confirmed = client.post(
        f"/api/v1/resume-candidates/{candidate_id}/confirm",
        json={"explicit_confirmation": True},
    )
    assert not_confirmed.status_code == 409
    assert client.get("/api/v1/profile/facts").json() == []

    unsupported = client.post(
        "/api/v1/resumes",
        files={"file": ("resume.txt", b"resume", "text/plain")},
    )
    assert unsupported.status_code == 415

    invalid_docx = client.post(
        "/api/v1/resumes",
        files={"file": ("resume.docx", b"not a docx", "application/octet-stream")},
    )
    assert invalid_docx.status_code == 422

    malformed_pdf = client.post(
        "/api/v1/resumes",
        files={"file": ("resume.pdf", b"%PDF-not a valid PDF", "application/pdf")},
    )
    assert malformed_pdf.status_code == 422

    oversized = client.post(
        "/api/v1/resumes",
        files={
            "file": (
                "resume.docx",
                b"x" * (5 * 1024 * 1024 + 1),
                "application/octet-stream",
            )
        },
    )
    assert oversized.status_code == 413


def test_profile_confirmation_and_match_are_evidence_backed(client: TestClient) -> None:
    fact_response = client.post(
        "/api/v1/profile/facts",
        json={
            "category": "skill",
            "value": "Python",
            "source": "resume.pdf",
            "evidence": "Experience section, paragraph 2",
        },
    )
    assert fact_response.status_code == 201
    fact = fact_response.json()
    assert fact["verified"] is False

    not_confirmed = client.post(
        f"/api/v1/profile/facts/{fact['id']}/confirm",
        json={"confirmed": False},
    )
    assert not_confirmed.status_code == 400

    confirmed = client.post(
        f"/api/v1/profile/facts/{fact['id']}/confirm",
        json={"confirmed": True},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["verified"] is True

    job_response = client.post("/api/v1/jobs", json=_job_payload())
    assert job_response.status_code == 201
    match = client.get(f"/api/v1/jobs/{job_response.json()['id']}/match")

    assert match.status_code == 200
    assert match.json()["score"] == 50
    assert match.json()["matched_skills"] == ["Python"]
    assert match.json()["missing_skills"] == ["Rust"]
    assert match.json()["evidence"] == [
        {
            "required_skill": "Python",
            "fact_id": fact["id"],
            "source": "resume.pdf",
            "excerpt": "Experience section, paragraph 2",
        }
    ]


def test_application_approval_is_bound_to_draft_and_submission_is_manual(
    client: TestClient,
) -> None:
    job_response = client.post("/api/v1/jobs", json=_job_payload())
    application_response = client.post(
        "/api/v1/applications",
        json={"job_id": job_response.json()["id"]},
    )
    application = application_response.json()
    assert application_response.status_code == 201
    assert application["status"] == "saved"

    draft_response = client.put(
        f"/api/v1/applications/{application['id']}/draft",
        json={"payload": {"cover_letter": "Evidence-backed draft", "resume_version": "v1"}},
    )
    draft = draft_response.json()
    assert draft["status"] == "ready_for_review"

    rejected_approval = client.post(
        f"/api/v1/applications/{application['id']}/approve",
        json={
            "explicit_confirmation": False,
            "expected_digest": draft["draft_digest"],
        },
    )
    assert rejected_approval.status_code == 409

    approved = client.post(
        f"/api/v1/applications/{application['id']}/approve",
        json={
            "explicit_confirmation": True,
            "expected_digest": draft["draft_digest"],
        },
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["approved_at"] is not None

    edited = client.put(
        f"/api/v1/applications/{application['id']}/draft",
        json={"payload": {"cover_letter": "Edited draft", "resume_version": "v1"}},
    )
    assert edited.json()["status"] == "ready_for_review"
    assert edited.json()["approved_at"] is None

    cannot_record_submission = client.post(
        f"/api/v1/applications/{application['id']}/status",
        json={"status": "submitted"},
    )
    assert cannot_record_submission.status_code == 409


def test_duplicate_jobs_are_rejected_and_followups_are_tracked(client: TestClient) -> None:
    job_response = client.post("/api/v1/jobs", json=_job_payload())
    assert job_response.status_code == 201
    duplicate = client.post("/api/v1/jobs", json=_job_payload())
    assert duplicate.status_code == 409

    application_response = client.post(
        "/api/v1/applications",
        json={"job_id": job_response.json()["id"]},
    )
    application_id = application_response.json()["id"]
    event_response = client.post(
        f"/api/v1/applications/{application_id}/events",
        json={"event_type": "follow_up_sent", "notes": "Sent a follow-up email."},
    )

    assert event_response.status_code == 201
    events = client.get(f"/api/v1/applications/{application_id}/events")
    assert events.status_code == 200
    assert events.json()[-1]["event_type"] == "follow_up_sent"
    assert UUID(events.json()[-1]["application_id"]) == UUID(application_id)
