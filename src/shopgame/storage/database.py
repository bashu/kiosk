"""SQLite connection, schema creation and sessions."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.orm import Session, sessionmaker

from .models import Base

logger = logging.getLogger(__name__)

BUSY_TIMEOUT_MS = 5000


def _apply_pragmas(dbapi_connection: object, _connection_record: object) -> None:
    """Configure every new SQLite connection."""
    cursor = dbapi_connection.cursor()

    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA synchronous=NORMAL")

    finally:
        cursor.close()


class Database:
    """The game database file. Nothing touches the disk until prepare() is called."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.engine: Engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
        event.listen(self.engine, "connect", _apply_pragmas)
        self._session_factory = sessionmaker(self.engine, expire_on_commit=False)

    def prepare(self) -> None:
        """Create the database directory and the missing tables; replace a schema of an older version.

        Until the game is published there are no migrations: a saved game of an older version is discarded.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)

        if self.is_schema_outdated():
            logger.warning("Saved game at %s has an older schema; it is discarded", self.path)
            self.recreate_schema()
        else:
            Base.metadata.create_all(self.engine)

        logger.info("Database ready at %s", self.path)

    def is_schema_outdated(self) -> bool:
        """Whether an existing table has columns other than the model expects."""
        inspector = inspect(self.engine)
        existing_tables = set(inspector.get_table_names())

        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue

            columns = {column["name"] for column in inspector.get_columns(table.name)}

            if columns != set(table.columns.keys()):
                return True

        return False

    def recreate_schema(self) -> None:
        """Drop all tables and create them again; used when a new game starts.

        Until the game is published there are no migrations, so a new game also picks up schema changes.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)

        with self.engine.begin() as connection:
            Base.metadata.drop_all(connection)
            Base.metadata.create_all(connection)

    @contextmanager
    def begin(self) -> Iterator[Session]:
        """Open a session in a transaction that commits on success and rolls back on error."""

        with self._session_factory() as session, session.begin():
            yield session

    def dispose(self) -> None:
        """Close all pooled connections."""
        self.engine.dispose()
