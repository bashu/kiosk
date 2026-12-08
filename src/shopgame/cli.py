"""Command line interface of the game server."""

import argparse
import json
import logging
import sys

from .settings import Settings
from .storage.database import Database

logger = logging.getLogger(__name__)


def create_parser() -> argparse.ArgumentParser:
    """Build the argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="shopgame",
        description="From a kiosk to a retail chain: game server.",
        epilog="Environment: SHOPGAME_DATABASE (database file), SHOPGAME_HOST, SHOPGAME_PORT.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    serve_parser = subparsers.add_parser("serve", help="Run the game server.")
    serve_parser.add_argument("--host", help="Address to listen on (default: 127.0.0.1).")
    serve_parser.add_argument("--port", type=int, help="Port to listen on (default: 8000).")
    reset_parser = subparsers.add_parser("reset", help="Delete the saved game.")
    reset_parser.add_argument("--yes", action="store_true", help="Do not ask for confirmation.")
    subparsers.add_parser("openapi", help="Print the OpenAPI schema of the API as JSON.")

    return parser


def serve(settings: Settings, host: str | None, port: int | None) -> int:
    """Run the server in a single process: all game commands share one lock."""
    # Imported here so that help and reset do not load the web stack.
    import uvicorn

    from .api.app import create_app

    app = create_app(Database(settings.database_path))
    uvicorn.run(app, host=host or settings.host, port=port or settings.port, workers=1, log_level="info")

    return 0


def reset(settings: Settings, confirmed: bool) -> int:
    """Delete the database file of the saved game after confirmation."""
    path = settings.database_path
    candidates = (path, path.with_name(f"{path.name}-wal"), path.with_name(f"{path.name}-shm"))
    files = [candidate for candidate in candidates if candidate.exists()]

    if not files:
        print(f"No saved game at {path}.", file=sys.stderr)

        return 0

    if not confirmed:
        answer = input(f"Delete the saved game at {path}? [y/N] ")

        if answer.strip().lower() not in {"y", "yes"}:
            print("Cancelled.", file=sys.stderr)

            return 1

    for file_path in files:
        file_path.unlink()

    print(f"Deleted the saved game at {path}.", file=sys.stderr)

    return 0


def print_openapi(settings: Settings) -> int:
    """Write the API schema to stdout for generating client types."""
    # Imported here for the same reason as in serve().
    from .api.app import create_app

    schema = create_app(Database(settings.database_path), static_directory=None).openapi()
    json.dump(schema, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")

    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the command line interface and return the exit code."""
    arguments = create_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)

    try:
        settings = Settings.from_environment()

    except ValueError as error:
        print(f"Configuration error: {error}", file=sys.stderr)

        return 2

    if arguments.command == "serve":
        return serve(settings, arguments.host, arguments.port)

    elif arguments.command == "reset":
        return reset(settings, arguments.yes)

    return print_openapi(settings)
