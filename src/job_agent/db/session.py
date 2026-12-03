from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def create_database_engine(database_url: str) -> Engine:
    url = make_url(database_url)
    connect_args: dict[str, object] = {}
    if url.get_backend_name() == "sqlite":
        connect_args["check_same_thread"] = False
        if url.database == ":memory:":
            return create_engine(
                database_url,
                connect_args=connect_args,
                poolclass=StaticPool,
                pool_pre_ping=True,
            )
        elif url.database and not url.database.startswith("file:"):
            database_file = Path(url.database)
            database_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)

            @event.listens_for(engine, "connect")
            def restrict_database_file_permissions(
                _connection: object,
                _record: object,
            ) -> None:
                if database_file.exists():
                    database_file.chmod(0o600)

            return engine
    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)


def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session(factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with factory() as session:
        yield session
