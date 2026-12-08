"""The web application: JSON API under /api and the built client at /."""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from ..domain.errors import ActionRefusedError, GameError, InvalidInputError, NotFoundError
from ..service import GameService, read_clock_ms
from ..storage.database import Database
from .routes import automation, day, game, journal, stores
from .schemas import ErrorResponse

logger = logging.getLogger(__name__)

STATIC_DIRECTORY = Path(__file__).resolve().parent.parent / "static"

ERROR_STATUSES: tuple[tuple[type[GameError], int], ...] = (
    (NotFoundError, status.HTTP_404_NOT_FOUND),
    (InvalidInputError, status.HTTP_422_UNPROCESSABLE_CONTENT),
    (ActionRefusedError, status.HTTP_409_CONFLICT),
)


def build_error(code: str, message: str, status_code: int, details: dict | None = None) -> JSONResponse:
    """JSON error response in the common envelope."""
    body = {"error": {"code": code, "message": message, "details": details or {}}}

    return JSONResponse(status_code=status_code, content=body)


async def handle_game_error(_request: Request, error: GameError) -> JSONResponse:
    """Refusals and invalid input explained in the player's terms."""
    status_code = next(
        (code for error_type, code in ERROR_STATUSES if isinstance(error, error_type)),
        status.HTTP_400_BAD_REQUEST,
    )
    details = {key: value for key, value in error.details.items() if isinstance(value, str | int | float | bool | list)}

    return build_error(error.code, error.message, status_code, details)


async def handle_validation_error(_request: Request, error: RequestValidationError) -> JSONResponse:
    """Malformed request: name the fields without echoing the input back."""
    fields = sorted({".".join(str(part) for part in issue["loc"][1:]) for issue in error.errors()})

    return build_error(
        "invalid_request",
        "Некорректный запрос: проверьте поля " + ", ".join(fields) + ".",
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        {"fields": fields},
    )


async def handle_unexpected_error(_request: Request, error: Exception) -> JSONResponse:
    """Any other failure: log it, show a generic message without internals."""
    logger.exception("Unexpected error while handling a request", exc_info=error)

    return build_error("internal_error", "Внутренняя ошибка сервера. Попробуйте ещё раз.", status.HTTP_500_INTERNAL_SERVER_ERROR)


def create_app(
    database: Database,
    static_directory: Path | None = STATIC_DIRECTORY,
    clock: Callable[[], int] = read_clock_ms,
) -> FastAPI:
    """Build the application; the database is prepared when the application starts."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        database.prepare()

        yield

        database.dispose()

    app = FastAPI(
        title="Shopgame",
        description="От ларька до торговой сети: API игры. Денежные суммы — в копейках.",
        version="0.1.0",
        lifespan=lifespan,
        responses={
            status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
            status.HTTP_409_CONFLICT: {"model": ErrorResponse},
            status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        },
    )
    app.state.service = GameService(database, clock)
    app.add_exception_handler(GameError, handle_game_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)

    for module in (game, day, stores, journal, automation):
        app.include_router(module.router, prefix="/api")

    if static_directory is not None and (static_directory / "index.html").is_file():
        app.mount("/", StaticFiles(directory=static_directory, html=True), name="client")

    else:

        @app.get("/", include_in_schema=False)
        def explain_missing_client() -> PlainTextResponse:
            return PlainTextResponse("The web client is not built. Run `npm run build` in the web directory.")

    return app
