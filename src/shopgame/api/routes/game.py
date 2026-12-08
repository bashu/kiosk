"""Game state, new game, demo preset, catalog."""

from fastapi import APIRouter

from ..dependencies import Service
from ..schemas import GameView, NewGameRequest, ProductView, build_catalog

router = APIRouter(prefix="/game", tags=["game"])


@router.get("")
def read_game(service: Service) -> GameView:
    """Current state of the game."""
    return service.read(lambda state, _queries: GameView.from_state(state))


@router.post("")
def start_game(request: NewGameRequest, service: Service) -> GameView:
    """Delete the current game and start a new one."""
    return GameView.from_state(service.start_game(request.seed))


@router.post("/demo")
def start_demo(service: Service) -> GameView:
    """Start the demo preset: a game played by a scripted player up to a chain of stores."""
    return GameView.from_state(service.start_demo())


@router.get("/catalog")
def read_catalog() -> list[ProductView]:
    """All products with purchase prices and allowed sell prices."""
    return build_catalog()
