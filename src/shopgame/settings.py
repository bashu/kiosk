"""Server settings read from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

DATABASE_ENV = "SHOPGAME_DATABASE"
HOST_ENV = "SHOPGAME_HOST"
PORT_ENV = "SHOPGAME_PORT"


def get_default_database_path() -> Path:
    """Return the default database location in the user's data directory."""
    data_home = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"

    return Path(data_home) / "shopgame" / "game.sqlite3"


@dataclass(frozen=True, slots=True)
class Settings:
    """Where the game is stored and where the server listens."""

    database_path: Path
    host: str = "127.0.0.1"
    port: int = 8000

    @classmethod
    def from_environment(cls) -> "Settings":
        """Build settings from environment variables, using defaults for missing ones."""
        database_value = os.environ.get(DATABASE_ENV)
        database_path = Path(database_value).expanduser() if database_value else get_default_database_path()
        port_value = os.environ.get(PORT_ENV, "8000")

        try:
            port = int(port_value)

        except ValueError as error:
            raise ValueError(f"{PORT_ENV} must be an integer, got {port_value!r}") from error

        if not 0 < port < 65536:
            raise ValueError(f"{PORT_ENV} must be between 1 and 65535, got {port}")

        return cls(database_path=database_path, host=os.environ.get(HOST_ENV, "127.0.0.1"), port=port)
