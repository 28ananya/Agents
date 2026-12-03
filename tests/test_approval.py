import pytest

from job_agent.domain.approval import ApplicationDraft, ApprovalError, payload_digest


def test_approval_is_bound_to_exact_payload() -> None:
    draft = ApplicationDraft({"cover_letter": "Grounded draft", "resume_version": "v1"})
    digest = payload_digest(draft.payload)

    draft.approve(explicit_confirmation=True, expected_digest=digest)

    assert draft.is_approved()
    draft.replace_payload({"cover_letter": "Edited draft", "resume_version": "v1"})
    assert not draft.is_approved()
    with pytest.raises(ApprovalError, match="review the current draft"):
        draft.approve(explicit_confirmation=True, expected_digest=digest)


def test_approval_requires_explicit_confirmation() -> None:
    draft = ApplicationDraft({"answers": {"why_us": "Evidence-backed answer"}})

    with pytest.raises(ApprovalError, match="Explicit user confirmation"):
        draft.approve(
            explicit_confirmation=False,
            expected_digest=payload_digest(draft.payload),
        )

    assert not draft.is_approved()
