"""Demand model: how many customers come, what they want, and how demand adapts to past days.

Randomness is derived from a key (seed, purpose, day, store, customer number) instead of one shared generator.
Serving customers one by one or all at once therefore gives the same result, and nothing about the
generator has to be saved between server restarts.
"""

import hashlib
import random
from dataclasses import dataclass

from ..rules import (
    CUSTOMER_QUANTITY_WEIGHTS,
    DEMAND_GAIN,
    DEMAND_INITIAL,
    DEMAND_MAX,
    DEMAND_MAX_STEP,
    DEMAND_MIN,
    DEMAND_TARGET_SHARE,
    MAX_PRICE_RATIO,
    MIN_PRICE_RATIO,
    PRICE_ELASTICITY,
    PRODUCTS_BY_CODE,
    TRAFFIC_NOISE,
)
from .errors import InvalidInputError
from .money import format_amount
from .state import DemandChange, Event, EventKind, GameState, Journal, Store, StoreItem

COEFFICIENT_DIGITS = 4


def derive_random(seed: int, *key: object) -> random.Random:
    """Return a generator that depends only on the seed and the key."""
    material = repr((seed, *key)).encode()
    digest = hashlib.blake2b(material, digest_size=8).digest()

    return random.Random(int.from_bytes(digest, "big"))


def calculate_price_factor(item: StoreItem) -> float:
    """How the player's price changes the appeal of a product: above 1 when cheaper than market, below when dearer."""
    return (item.product.market_price / item.sell_price) ** PRICE_ELASTICITY


def calculate_weight(item: StoreItem) -> float:
    """Relative chance that a customer wants this product."""
    return item.product.popularity * item.demand_coefficient * calculate_price_factor(item)


def calculate_traffic_index(store: Store) -> float:
    """How attractive the store is compared with a store with market prices and neutral demand."""
    base_weight = sum(item.product.popularity for item in store.items.values())

    return sum(calculate_weight(item) for item in store.items.values()) / base_weight


def plan_customers(state: GameState, store: Store) -> int:
    """Number of customers the store expects on the current day."""
    generator = derive_random(state.seed, "traffic", state.day, store.id)
    noise = generator.uniform(1 - TRAFFIC_NOISE, 1 + TRAFFIC_NOISE)

    return max(round(state.profile.base_customers * calculate_traffic_index(store) * noise), 0)


@dataclass(frozen=True, slots=True)
class Wish:
    """What one customer wants to buy."""

    product_code: str
    quantity: int


QUANTITIES = [quantity for quantity, _weight in CUSTOMER_QUANTITY_WEIGHTS]
QUANTITY_WEIGHTS = [weight for _quantity, weight in CUSTOMER_QUANTITY_WEIGHTS]


def choose_wish(state: GameState, store: Store, customer_number: int) -> Wish:
    """Pick the product and quantity a customer wants, weighted by popularity, demand and price."""
    generator = derive_random(state.seed, "customer", state.day, store.id, customer_number)
    items = sorted(store.items.values(), key=lambda item: item.product_code)
    chosen = generator.choices(items, weights=[calculate_weight(item) for item in items])[0]
    quantity = generator.choices(QUANTITIES, weights=QUANTITY_WEIGHTS)[0]

    return Wish(product_code=chosen.product_code, quantity=quantity)


def get_price_limits(product_code: str) -> tuple[int, int]:
    """Lowest and highest sell price allowed for a product."""
    purchase_price = PRODUCTS_BY_CODE[product_code].purchase_price

    return purchase_price * MIN_PRICE_RATIO, purchase_price * MAX_PRICE_RATIO


def set_sell_price(state: GameState, store_id: int, product_code: str, price: int) -> StoreItem:
    """Set the sell price of a product in a store within the allowed range."""
    item = state.get_store(store_id).get_item(product_code)
    lowest, highest = get_price_limits(product_code)

    if isinstance(price, bool) or not isinstance(price, int) or not lowest <= price <= highest:
        raise InvalidInputError(
            f"Цена «{item.product.name}» должна быть от {format_amount(lowest)} до {format_amount(highest)}.",
            lowest=lowest,
            highest=highest,
        )

    item.sell_price = price

    return item


def adapt_coefficient(coefficient: float, sold: int, lost: int) -> float:
    """New demand coefficient after a day with the given served and lost customers.

    Serving more than the target share of customers raises demand, losing them lowers it. The change per day
    is limited, and the coefficient stays within its bounds.
    """
    served_share = sold / (sold + lost)
    step = DEMAND_GAIN * (served_share - DEMAND_TARGET_SHARE)
    step = min(max(step, -DEMAND_MAX_STEP), DEMAND_MAX_STEP)

    return round(min(max(coefficient + step, DEMAND_MIN), DEMAND_MAX), COEFFICIENT_DIGITS)


def update_coefficients(state: GameState, journal: Journal) -> list[DemandChange]:
    """Adapt demand of every product that had customers today and record what caused each change."""
    changes: list[DemandChange] = []

    for store in state.stores.values():
        store_changes: list[DemandChange] = []

        for item in store.items.values():
            if item.sold_today + item.lost_today == 0:
                continue

            old_value = item.demand_coefficient
            item.demand_coefficient = adapt_coefficient(old_value, item.sold_today, item.lost_today)
            store_changes.append(
                DemandChange(
                    day=state.day,
                    store_id=store.id,
                    product_code=item.product_code,
                    old_value=old_value,
                    new_value=item.demand_coefficient,
                    sold=item.sold_today,
                    lost=item.lost_today,
                    reason="day",
                )
            )

        if store_changes:
            journal.add_event(
                Event(
                    kind=EventKind.DEMAND_CHANGED,
                    day=state.day,
                    store_id=store.id,
                    details={"changes": [_describe_change(change) for change in store_changes]},
                )
            )

        changes.extend(store_changes)

    journal.demand_changes.extend(changes)

    return changes


def reset_coefficients(state: GameState, journal: Journal) -> list[DemandChange]:
    """Return every demand coefficient to its initial value; past operations stay as they are."""
    changes: list[DemandChange] = []

    for store in state.stores.values():
        for item in store.items.values():
            if item.demand_coefficient == DEMAND_INITIAL:
                continue

            changes.append(
                DemandChange(
                    day=state.day,
                    store_id=store.id,
                    product_code=item.product_code,
                    old_value=item.demand_coefficient,
                    new_value=DEMAND_INITIAL,
                    sold=0,
                    lost=0,
                    reason="reset",
                )
            )
            item.demand_coefficient = DEMAND_INITIAL

    journal.demand_changes.extend(changes)
    journal.add_event(Event(kind=EventKind.DEMAND_RESET, day=state.day, details={"changed": len(changes)}))

    return changes


def _describe_change(change: DemandChange) -> dict[str, object]:
    """Short description of a change for the event feed."""
    return {
        "product_code": change.product_code,
        "old": change.old_value,
        "new": change.new_value,
        "sold": change.sold,
        "lost": change.lost,
    }
