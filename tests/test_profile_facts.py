import pytest
from pydantic import ValidationError

from job_agent.domain.models import FactCategory, ProfileFactCandidate


def test_extraction_candidate_cannot_be_marked_verified() -> None:
    with pytest.raises(ValidationError):
        ProfileFactCandidate(
            category=FactCategory.SKILL,
            value="Python",
            source="resume.pdf",
            evidence="Skills section",
            verified=True,
        )
