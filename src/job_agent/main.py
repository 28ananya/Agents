from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from job_agent.api.routes import router
from job_agent.config import get_settings
from job_agent.db.session import create_database_engine, session_factory


def create_app(*, database_url: str | None = None) -> FastAPI:
    resolved_database_url = database_url or get_settings().database_url
    engine = create_database_engine(resolved_database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="Personal AI Job Application Agent",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.database_engine = engine
    app.state.session_factory = session_factory(engine)
    app.include_router(router)

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
