"""Stores: deliveries, prices, opening new stores, growth, owner's withdrawals."""

from fastapi import APIRouter

from ...domain.demand import set_sell_price
from ...domain.growth import advance_stage, open_store
from ...domain.ledger import Ledger
from ...domain.reports import list_store_items
from ...domain.state import GameState, Journal
from ..dependencies import Service
from ..schemas import (
    CommandResult,
    DeliveryRequest,
    EventView,
    GameView,
    ItemView,
    OpenStoreRequest,
    PriceRequest,
    WithdrawalRequest,
)

router = APIRouter(tags=["stores"])


def build_result(state: GameState, journal: Journal) -> CommandResult:
    """Command result from the state and the journal of a command."""
    return CommandResult(game=GameView.from_state(state), events=[EventView.from_event(event) for event in journal.events])


@router.get("/items")
def list_items(service: Service, store_id: int | None = None, search: str = "") -> list[ItemView]:
    """Products of one or all stores, filtered by a part of the name."""
    rows = service.read(lambda state, _queries: list_store_items(state, store_id, search[:64]))

    return [ItemView.from_row(row) for row in rows]


@router.post("/stores/{store_id}/deliveries")
def deliver(store_id: int, request: DeliveryRequest, service: Service) -> CommandResult:
    """Order goods from the supplier; they arrive at once and are paid at once."""
    lines = [(line.product_code, None if line.fill else line.quantity) for line in request.lines]
    _operation, state, journal = service.execute(lambda state, journal: Ledger(state, journal).order(store_id, lines))

    return build_result(state, journal)


@router.put("/stores/{store_id}/prices/{product_code}")
def change_price(store_id: int, product_code: str, request: PriceRequest, service: Service) -> CommandResult:
    """Set the sell price of a product in a store."""
    _item, state, journal = service.execute(
        lambda state, _journal: set_sell_price(state, store_id, product_code, request.price)
    )

    return build_result(state, journal)


@router.post("/stores")
def create_store(request: OpenStoreRequest, service: Service) -> CommandResult:
    """Open a new store of the chain."""
    _store, state, journal = service.execute(lambda state, journal: open_store(state, journal, request.name))

    return build_result(state, journal)


@router.post("/growth/advance")
def advance(service: Service) -> CommandResult:
    """Move the business to the next stage."""
    _outlook, state, journal = service.execute(advance_stage)

    return build_result(state, journal)


@router.post("/owner/withdrawals")
def withdraw(request: WithdrawalRequest, service: Service) -> CommandResult:
    """Take money out of the company into the owner's wallet."""
    _operation, state, journal = service.execute(lambda state, journal: Ledger(state, journal).withdraw(request.amount))

    return build_result(state, journal)
