"""Game constants: catalog, stages, demand model and adaptation limits.

All money values are in kopecks. Balance numbers live here so they can be tuned in one place.
"""

from dataclasses import dataclass
from enum import StrEnum


class Stage(StrEnum):
    """Business development stage."""

    KIOSK = "kiosk"
    SHOP = "shop"
    CHAIN = "chain"


STAGE_ORDER: tuple[Stage, ...] = (Stage.KIOSK, Stage.SHOP, Stage.CHAIN)

STAGE_TITLES: dict[Stage, str] = {
    Stage.KIOSK: "Ларёк",
    Stage.SHOP: "Магазин",
    Stage.CHAIN: "Сеть",
}


@dataclass(frozen=True, slots=True)
class Product:
    """A product the supplier sells at a fixed purchase price."""

    code: str
    name: str
    purchase_price: int
    popularity: float
    min_stage: Stage

    @property
    def market_price(self) -> int:
        """Reference sell price the demand model compares the player's price with."""
        return round(self.purchase_price * MARKET_MARKUP)


@dataclass(frozen=True, slots=True)
class StageProfile:
    """What a stage gives and costs for every store."""

    base_customers: int
    capacity: int
    daily_expenses: tuple[tuple[str, int], ...]
    max_stores: int
    automation: bool

    @property
    def daily_expenses_total(self) -> int:
        """Sum of the daily expenses of one store."""
        return sum(amount for _title, amount in self.daily_expenses)


@dataclass(frozen=True, slots=True)
class Transition:
    """Conditions and price of moving to the next stage."""

    target: Stage
    min_cash: int
    min_profitable_streak: int
    cost: int


MARKET_MARKUP = 1.5
MIN_PRICE_RATIO = 1
MAX_PRICE_RATIO = 3
PRICE_ELASTICITY = 1.5

INITIAL_CASH = 5_000_00
FIRST_STORE_NAME = "Ларёк на Садовой"
STORE_OPENING_COST = 20_000_00

PRODUCTS: tuple[Product, ...] = (
    Product("water", "Вода", 30_00, 1.2, Stage.KIOSK),
    Product("bread", "Хлеб", 35_00, 1.1, Stage.KIOSK),
    Product("milk", "Молоко", 60_00, 1.0, Stage.KIOSK),
    Product("chips", "Чипсы", 70_00, 0.8, Stage.KIOSK),
    Product("chocolate", "Шоколад", 80_00, 0.7, Stage.KIOSK),
    Product("eggs", "Яйца", 90_00, 0.9, Stage.SHOP),
    Product("pasta", "Макароны", 60_00, 0.7, Stage.SHOP),
    Product("apples", "Яблоки", 100_00, 0.8, Stage.SHOP),
    Product("juice", "Сок", 110_00, 0.6, Stage.SHOP),
    Product("cookies", "Печенье", 90_00, 0.6, Stage.SHOP),
    Product("cheese", "Сыр", 250_00, 0.5, Stage.SHOP),
    Product("coffee", "Кофе", 300_00, 0.4, Stage.SHOP),
)

PRODUCTS_BY_CODE: dict[str, Product] = {product.code: product for product in PRODUCTS}

STAGE_PROFILES: dict[Stage, StageProfile] = {
    Stage.KIOSK: StageProfile(
        base_customers=40,
        capacity=30,
        daily_expenses=(("Аренда", 300_00),),
        max_stores=1,
        automation=False,
    ),
    Stage.SHOP: StageProfile(
        base_customers=80,
        capacity=100,
        daily_expenses=(("Аренда", 700_00), ("Зарплата продавца", 600_00)),
        max_stores=1,
        automation=True,
    ),
    Stage.CHAIN: StageProfile(
        base_customers=80,
        capacity=100,
        daily_expenses=(("Аренда", 700_00), ("Зарплата продавца", 600_00)),
        max_stores=4,
        automation=True,
    ),
}

TRANSITIONS: dict[Stage, Transition] = {
    Stage.KIOSK: Transition(target=Stage.SHOP, min_cash=20_000_00, min_profitable_streak=5, cost=8_000_00),
    Stage.SHOP: Transition(target=Stage.CHAIN, min_cash=40_000_00, min_profitable_streak=7, cost=15_000_00),
}

TRAFFIC_NOISE = 0.15
CUSTOMER_QUANTITY_WEIGHTS: tuple[tuple[int, float], ...] = ((1, 0.7), (2, 0.25), (3, 0.05))

DEMAND_INITIAL = 1.0
DEMAND_MIN = 0.5
DEMAND_MAX = 2.0
DEMAND_GAIN = 0.2
DEMAND_TARGET_SHARE = 0.9
DEMAND_MAX_STEP = 0.05

MAX_RUN_DAYS = 365
DAY_LENGTH_MS = 60_000
GAME_SPEEDS: tuple[int, ...] = (1, 2, 4)
MAX_CLOCK_GAP_MS = 3_000
BANKRUPTCY_DEBT_DAYS = 3
MAX_STORE_NAME_LENGTH = 40


def get_stage_products(stage: Stage) -> tuple[Product, ...]:
    """Return the products available at the given stage."""
    stage_index = STAGE_ORDER.index(stage)

    return tuple(product for product in PRODUCTS if STAGE_ORDER.index(product.min_stage) <= stage_index)
