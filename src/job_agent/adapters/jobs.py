from collections.abc import Sequence
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from job_agent.domain.models import JobPosting


class SearchQuery(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    keywords: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=lambda: ["US", "DE", "NL", "IN", "CA", "GB"])
    remote_worldwide: bool = True


class JobSource(Protocol):
    name: str

    async def discover(self, query: SearchQuery) -> Sequence[JobPosting]:
        """Return normalized jobs from a permitted source interface."""
