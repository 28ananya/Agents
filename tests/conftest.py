from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from job_agent.db import models  # noqa: F401
from job_agent.db.base import Base
from job_agent.main import create_app


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    app = create_app(database_url="sqlite:///:memory:")
    Base.metadata.create_all(app.state.database_engine)
    with TestClient(app) as test_client:
        yield test_client
