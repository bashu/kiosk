"""Objects shared by the route handlers."""

from typing import Annotated

from fastapi import Depends, Request

from ..service import GameService


def get_service(request: Request) -> GameService:
    """The game service created with the application."""
    return request.app.state.service


Service = Annotated[GameService, Depends(get_service)]
