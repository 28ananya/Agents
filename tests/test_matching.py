from job_agent.domain.matching import score_job
from job_agent.domain.models import FactCategory, JobPosting, ProfileFact


def _job(required_skills: list[str]) -> JobPosting:
    return JobPosting(
        source="test",
        title="Backend Engineer",
        company="Example",
        url="https://example.com/jobs/1",
        location="Remote",
        description="Build services.",
        required_skills=required_skills,
    )


def _fact(
    value: str, *, verified: bool = True, category: FactCategory = FactCategory.SKILL
) -> ProfileFact:
    return ProfileFact(
        category=category,
        value=value,
        source="resume.pdf",
        evidence=f"Resume evidence for {value}",
        verified=verified,
    )


def test_score_uses_only_verified_skills_and_explains_gaps() -> None:
    result = score_job(
        _job(["Python", "PostgreSQL", "Kubernetes"]),
        [
            _fact("  python "),
            _fact("PostgreSQL", verified=False),
            _fact("FastAPI", category=FactCategory.PROJECT),
        ],
    )

    assert result.score == 33
    assert result.matched_skills == ["Python"]
    assert result.missing_skills == ["PostgreSQL", "Kubernetes"]
    assert "PostgreSQL, Kubernetes" in result.reasons[1]
    assert result.evidence[0].source == "resume.pdf"
    assert result.evidence[0].excerpt == "Resume evidence for   python"


def test_score_is_unavailable_without_job_requirements() -> None:
    result = score_job(_job([]), [_fact("Python")])

    assert result.score is None
    assert result.reasons == [
        "No extracted job skill requirements are available; a score cannot be calculated."
    ]
