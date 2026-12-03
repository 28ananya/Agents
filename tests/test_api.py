from uuid import UUID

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
