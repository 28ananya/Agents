import stat

from job_agent.db.session import create_database_engine


def test_sqlite_database_and_new_parent_directory_are_private(tmp_path) -> None:
    database_path = tmp_path / "private" / "agent.sqlite3"
    engine = create_database_engine(f"sqlite:///{database_path}")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
    finally:
        engine.dispose()

    assert stat.S_IMODE(database_path.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(database_path.stat().st_mode) == 0o600
