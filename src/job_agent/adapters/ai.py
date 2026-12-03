from collections.abc import Mapping, Sequence
from typing import Protocol

from job_agent.domain.models import ProfileFact, ProfileFactCandidate


class AIProvider(Protocol):
    async def extract_profile_facts(self, resume_text: str) -> Sequence[ProfileFactCandidate]:
        """Extract reviewable, unverified facts while retaining source evidence."""

    async def generate_grounded_draft(
        self,
        *,
        verified_facts: Sequence[ProfileFact],
        job_description: str,
        requested_fields: Sequence[str],
    ) -> Mapping[str, str | None]:
        """Generate drafts only from supplied verified facts; None means user input is needed."""
