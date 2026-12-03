from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from job_agent.api.routes import router
from job_agent.config import get_settings
from job_agent.db.session import create_database_engine, session_factory

_PACKAGE_DIR = Path(__file__).parent
_templates = Jinja2Templates(directory=str(_PACKAGE_DIR / "templates"))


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
    app.mount("/static", StaticFiles(directory=str(_PACKAGE_DIR / "static")), name="static")
    app.include_router(router)

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard(request: Request) -> HTMLResponse:
        return _templates.TemplateResponse(request, "dashboard.html")

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
