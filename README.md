# Personal AI Job Application Agent

A local-first Python application for discovering jobs, evaluating fit against a verified career profile, preparing grounded application drafts, and tracking applications. The system is designed to assist rather than apply autonomously.

## Safety guarantees

- Resume-derived profile facts start unverified and must be reviewed before they can support matching or generated claims.
- Match explanations use explicit skill coverage and list missing requirements.
- Draft approval is bound to the exact serialized payload. Changing the payload invalidates prior approval.
- This project does not submit applications. Any future submission adapter must enforce a fresh approval for that exact application.
- Job sources must use permitted APIs, feeds, or public pages; no authentication or anti-bot controls are bypassed.

## Local development

Requires Python 3.12+.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
alembic upgrade head
uvicorn job_agent.main:app --reload --app-dir src
```

The default SQLite database is `./data/job-agent.sqlite3`. Set `JOB_AGENT_DATABASE_URL` to use another SQLAlchemy database URL. Keep credentials in environment variables; never commit them.

The local dashboard is available at `http://127.0.0.1:8000/` and API documentation at
`http://127.0.0.1:8000/docs`. The dashboard supports:

- Creating profile facts as unverified, then explicitly confirming them after checking their evidence.
- Adding jobs manually and seeing match results with missing requirements and profile evidence.
- Creating applications, editing drafts, approving the exact current payload, and recording status/follow-up events.

There is deliberately no application-submission endpoint. Recording an application as submitted is a separate manual status update, only allowed after approval of the unchanged draft.

## Current scope and limitations

This is an early increment, not yet the complete agent. Job postings are entered manually; no LinkedIn, Wellfound, YC, or company-site connectors are active. Resume file parsing and concrete AI providers are also pending. The app has no authentication and must only be run on a trusted local machine; do not expose it on a public or shared network.

Run checks:

```sh
pytest
ruff check .
mypy src
```

## Initial implementation

The current increment provides the local dashboard over the migration-backed API, evidence-aware profile facts, deterministic matching, application tracking, and an approval gate. External job connectors, AI providers, and resume parsing are intentionally not enabled yet.
