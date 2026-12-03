from collections.abc import Sequence

from job_agent.domain.models import (
    FactCategory,
    JobPosting,
    MatchEvidence,
    MatchResult,
    ProfileFact,
)


def score_job(job: JobPosting, profile_facts: Sequence[ProfileFact]) -> MatchResult:
    """Score only verified skill facts; keep missing evidence visible in the result."""
    verified_skills = {
        _normalize(fact.value): fact
        for fact in profile_facts
        if fact.category == FactCategory.SKILL and fact.verified
    }
    matched = [skill for skill in job.required_skills if _normalize(skill) in verified_skills]
    missing = [skill for skill in job.required_skills if _normalize(skill) not in verified_skills]
    evidence = [
        MatchEvidence(
            required_skill=skill,
            fact_id=verified_skills[_normalize(skill)].id,
            source=verified_skills[_normalize(skill)].source,
            excerpt=verified_skills[_normalize(skill)].evidence,
        )
        for skill in matched
    ]

    if not job.required_skills:
        return MatchResult(
            job_id=job.id,
            score=None,
            matched_skills=[],
            missing_skills=[],
            reasons=[
                "No extracted job skill requirements are available; a score cannot be calculated."
            ],
        )

    score = round(100 * len(matched) / len(job.required_skills))
    reasons = [
        f"Verified profile skills match {len(matched)} of "
        f"{len(job.required_skills)} extracted requirements."
    ]
    if missing:
        reasons.append(f"Profile evidence is missing for: {', '.join(missing)}.")
    if not verified_skills:
        reasons.append("No verified skill facts are available yet.")

    return MatchResult(
        job_id=job.id,
        score=score,
        matched_skills=matched,
        missing_skills=missing,
        reasons=reasons,
        evidence=evidence,
    )


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())
