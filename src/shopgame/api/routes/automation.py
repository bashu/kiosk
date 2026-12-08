"""Restock rules and demand adaptation."""

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from ...domain.demand import reset_coefficients
from ...rules import DEMAND_INITIAL
from ...domain.state import GameState
from ...storage.repositories import EventQueries, JournalQueries
from ..dependencies import Service
from ..schemas import (
    CommandResult,
    DemandChangeView,
    DemandHistoryView,
    EventView,
    GameView,
    RuleCreateRequest,
    RuleUpdateRequest,
    RuleView,
)

router = APIRouter(tags=["automation"])


@router.post("/rules")
def create_rule(request: RuleCreateRequest, service: Service) -> RuleView:
    """Add a restock rule."""
    rule = service.create_rule(
        store_id=request.store_id,
        product_code=request.product_code,
        threshold=request.threshold,
        target_level=request.target_level,
    )

    return RuleView.from_rule(rule)


@router.put("/rules/{rule_id}")
def update_rule(rule_id: int, request: RuleUpdateRequest, service: Service) -> RuleView:
    """Change a restock rule."""
    rule = service.update_rule(
        rule_id, threshold=request.threshold, target_level=request.target_level, enabled=request.enabled
    )

    return RuleView.from_rule(rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: int, service: Service) -> Response:
    """Delete a restock rule; its history stays in the journal."""
    service.delete_rule(rule_id)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/demand/{store_id}/{product_code}")
def read_demand_history(
    store_id: int,
    product_code: str,
    service: Service,
    limit: Annotated[int, Query(ge=1, le=365)] = 30,
) -> DemandHistoryView:
    """Demand coefficient of a product in a store and the changes that led to it."""

    def build_history(state: GameState, queries: JournalQueries) -> DemandHistoryView:
        item = state.get_store(store_id).get_item(product_code)
        changes = EventQueries(queries.session).list_demand_changes(store_id, product_code, limit)

        return DemandHistoryView(
            store_id=store_id,
            product_code=product_code,
            coefficient=item.demand_coefficient,
            initial=DEMAND_INITIAL,
            changes=[DemandChangeView.from_change(change) for change in changes],
        )

    return service.read(build_history)


@router.post("/demand/reset")
def reset_demand(service: Service) -> CommandResult:
    """Return all demand coefficients to their initial value; past operations stay as they are."""
    _changes, state, journal = service.execute(reset_coefficients)

    return CommandResult(game=GameView.from_state(state), events=[EventView.from_event(event) for event in journal.events])
